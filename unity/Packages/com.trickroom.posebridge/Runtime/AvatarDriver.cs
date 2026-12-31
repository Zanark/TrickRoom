using System;
using UnityEngine;

namespace TrickRoom.Bridge
{
    [Serializable] public sealed class RigNode
    {
        public string name, role;
        public int parent;
        public float[] position, rotation, scale;
    }
    [Serializable] public sealed class RigMorph { public int node; public string name; }
    [Serializable] public sealed class RigDocument
    {
        public string rig, definition;
    }
    [Serializable] public sealed class RigManifest
    {
        public int schemaVersion;
        public string rig, coordinates;
        public RigNode[] nodes;
        public RigMorph[] morphs;
    }
    [Serializable] public sealed class VisibleRegion
    {
        public Renderer renderer;
        public int[] requiredNodes;
        public int[] anyRequiredNodes = Array.Empty<int>();
        public bool requiresFace;
    }
    [Serializable] public sealed class ExpressionBinding
    {
        public int channel;
        public SkinnedMeshRenderer renderer;
        public string blendShape;
        [NonSerialized] public int index = -1;
    }

    // This component is the only avatar writer, on Unity's main thread. The camera is not an input.
    public sealed class AvatarDriver : MonoBehaviour
    {
        public PoseReceiver receiver;
        public TextAsset manifestJson;
        public Transform[] nodes;
        [Tooltip("Segmented regions only: missing ancestors are invisible, untracked rest anchors.")]
        public bool independentRegions;
        public VisibleRegion[] regions = Array.Empty<VisibleRegion>();
        public ExpressionBinding[] expressions = Array.Empty<ExpressionBinding>();
        public RigManifest Manifest { get; private set; }
        public PosePacket Current { get; private set; }
        public string Diagnostic { get; private set; } = "WAITING / UNAVAILABLE";
        public double DecodeAgeBound { get; private set; }
        public double RoundTrip { get; private set; }
        public bool IsAvailable(int index) => Current != null && available[index];
        bool configured;
        Renderer[] allRenderers = Array.Empty<Renderer>();
        bool[] available;

        public static Vector3 Vector(float[] a) => new Vector3(a[0], a[1], a[2]);
        public static Quaternion Rotation(float[] a) => new Quaternion(a[0], a[1], a[2], a[3]);
        static bool Close(Vector3 a, Vector3 b) => (a - b).sqrMagnitude <= .00000001f;
        static bool Finite(float[] values)
        {
            if (values == null) return false;
            foreach (float value in values)
                if (float.IsNaN(value) || float.IsInfinity(value)) return false;
            return true;
        }

        void Start()
        {
            try { Configure(); }
            catch (Exception error) when (error is ArgumentException || error is NullReferenceException || error is IndexOutOfRangeException)
            { Diagnostic = "BINDING REJECTED: " + error.Message; Clear(); }
        }

        public void Configure()
        {
            configured = false;
            allRenderers = GetComponentsInChildren<Renderer>(true);
            Clear();
            if (manifestJson == null) throw new ArgumentException("Assign the static rig manifest.");
            if (manifestJson.text.Length > 524288) throw new ArgumentException("Manifest exceeds size limit.");
            var document = JsonUtility.FromJson<RigDocument>(manifestJson.text);
            if (document == null || !PoseProtocol.VerifyDefinition(document.definition, document.rig))
                throw new ArgumentException("Rest contract digest mismatch.");
            Manifest = JsonUtility.FromJson<RigManifest>(document.definition);
            if (Manifest == null || Manifest.schemaVersion != 1
                || Manifest.coordinates != "unity-x-reflected-local-metres"
                || Manifest.morphs == null
                || Manifest.nodes == null || Manifest.nodes.Length < 1 || Manifest.nodes.Length > PoseProtocol.MaxNodes
                || Manifest.morphs.Length > PoseProtocol.MaxMorphs || nodes == null || nodes.Length != Manifest.nodes.Length)
                throw new ArgumentException("Unsupported rig manifest.");
            Manifest.rig = document.rig;
            if (!Close(transform.lossyScale, Vector3.one))
                throw new ArgumentException("Actor root and ancestors must have unit world scale.");
            available = new bool[nodes.Length];
            for (int i = 0; i < nodes.Length; i++)
            {
                var n = Manifest.nodes[i];
                if (n == null || nodes[i] == null || n.parent < -1 || n.parent >= i
                    || n.position?.Length != 3 || n.rotation?.Length != 4 || n.scale?.Length != 3
                    || !Finite(n.position) || !Finite(n.rotation) || !Finite(n.scale)
                    || n.scale[0] <= 0 || !Close(Vector(n.scale), Vector3.one * n.scale[0])
                    || Math.Abs(Quaternion.Dot(Rotation(n.rotation), Rotation(n.rotation)) - 1) > .002f
                    || (n.parent >= 0 ? nodes[i].parent != nodes[n.parent] : nodes[i].parent != transform)
                    || !Close(nodes[i].localPosition, Vector(n.position)) || !Close(nodes[i].localScale, Vector(n.scale))
                    || Quaternion.Angle(nodes[i].localRotation, Rotation(n.rotation)) > .05f)
                    throw new ArgumentException("Exact parent/rest binding mismatch at node " + i);
                for (int j = 0; j < i; j++)
                    if (nodes[j] == nodes[i]) throw new ArgumentException("Duplicate transform binding.");
            }
            foreach (var region in regions)
            {
                if (region == null || region.renderer == null || !region.renderer.transform.IsChildOf(transform)
                    || region.requiredNodes == null || region.anyRequiredNodes == null
                    || region.requiredNodes.Length + region.anyRequiredNodes.Length == 0)
                    throw new ArgumentException("Every visible region needs explicit validity dependencies.");
                foreach (int i in region.requiredNodes)
                    if (i < 0 || i >= nodes.Length) throw new ArgumentException("Invalid visibility node.");
                foreach (int i in region.anyRequiredNodes)
                    if (i < 0 || i >= nodes.Length) throw new ArgumentException("Invalid alternative visibility node.");
            }
            // Unregistered renderers would evade strict loss hiding.
            foreach (var renderer in allRenderers)
                if (!Array.Exists(regions, r => r.renderer == renderer))
                    throw new ArgumentException("Unregistered avatar renderer.");
            foreach (var expression in expressions)
            {
                if (expression == null || expression.renderer == null || expression.renderer.sharedMesh == null
                    || !expression.renderer.transform.IsChildOf(transform)
                    || expression.channel < 0 || expression.channel >= Manifest.morphs.Length)
                    throw new ArgumentException("Invalid expression binding.");
                expression.index = expression.renderer.sharedMesh.GetBlendShapeIndex(expression.blendShape);
                if (expression.index < 0) throw new ArgumentException("Blend shape not present.");
            }
            foreach (var morph in Manifest.morphs)
                if (morph == null || morph.node < 0 || morph.node >= nodes.Length || string.IsNullOrEmpty(morph.name))
                    throw new ArgumentException("Invalid expression contract.");
            configured = true;
            Clear();
        }

        void Update()
        {
            if (configured) Apply(receiver != null ? receiver.Snapshot : null, PoseClient.Now);
        }

        public void Apply(PoseSnapshot snapshot, double now)
        {
            Clear();
            if (!configured) return;
            if (snapshot == null) { Diagnostic = "DISCONNECTED / UNAVAILABLE"; return; }
            var p = snapshot.Packet;
            DecodeAgeBound = snapshot.Age(now);
            RoundTrip = snapshot.RoundTrip;
            if (DecodeAgeBound > PoseProtocol.StaleSeconds)
            { Diagnostic = "STALE / ALL REGIONS UNAVAILABLE"; return; }
            if (p.Rig != Manifest.rig || p.Rotations.Length != nodes.Length || p.Morphs.Length != Manifest.morphs.Length)
            { Diagnostic = "RIG CONTRACT MISMATCH / UNAVAILABLE"; return; }
            Current = p;
            int count = 0;
            for (int i = 0; i < nodes.Length; i++)
            {
                nodes[i].localRotation = Rotation(p.Valid[i] ? p.Rotations[i] : Manifest.nodes[i].rotation);
                int parent = Manifest.nodes[i].parent;
                available[i] = p.Valid[i] && (independentRegions || parent < 0 || available[parent]);
                if (available[i]) count++;
            }
            foreach (var region in regions)
            {
                bool visible = !region.requiresFace || p.FaceValid;
                foreach (int index in region.requiredNodes)
                    visible &= available[index];
                if (region.anyRequiredNodes.Length > 0)
                    visible &= Array.Exists(region.anyRequiredNodes, index => available[index]);
                region.renderer.enabled = visible;
            }
            foreach (var e in expressions)
                e.renderer.SetBlendShapeWeight(e.index,
                    p.FaceValid && available[Manifest.morphs[e.channel].node] ? p.Morphs[e.channel] * 100 : 0);
            Diagnostic = (p.SourceKind == 1 ? "SYNTHETIC DEMO - NOT CAMERA TRACKING" :
                p.SourceKind == 2 ? "REFERENCE REPLAY - NOT LIVE" : "EXPLICIT LIVE INPUT")
                + $"\nAvailable nodes {count}/{nodes.Length}; face {(p.FaceValid ? "AVAILABLE" : "UNAVAILABLE")}"
                + (independentRegions && count > 0 && count < nodes.Length
                    ? "\nPARTIAL RIG / missing ancestors: invisible, untracked rest anchors" : "");
        }

        void Clear()
        {
            Current = null;
            foreach (var renderer in allRenderers) if (renderer != null) renderer.enabled = false;
            if (regions != null)
                foreach (var region in regions) if (region?.renderer != null) region.renderer.enabled = false;
            if (expressions != null)
                foreach (var e in expressions)
                    if (e?.renderer != null && e.renderer.sharedMesh != null
                        && e.index >= 0 && e.index < e.renderer.sharedMesh.blendShapeCount)
                        e.renderer.SetBlendShapeWeight(e.index, 0);
        }

        void OnDisable() => Clear();
    }
}
