using System;
using System.Collections.Generic;
using UnityEngine;

namespace TrickRoom.Bridge
{
    public sealed class SampleStudio : MonoBehaviour
    {
        public int port = 39570;
        readonly List<Material> materials = new List<Material>();

        void Awake()
        {
            var args = Environment.GetCommandLineArgs();
            int index = Array.IndexOf(args, "--trickroom-pose-port");
            if (index >= 0)
            {
                if (index + 1 >= args.Length || !int.TryParse(args[index + 1], out port)
                    || port < 1 || port > 65535)
                    throw new ArgumentException("Pose port must be 1..65535.");
            }
            Build();
            var driver = GetComponentInChildren<AvatarDriver>();
            var camera = GetComponentInChildren<Camera>();
            if (driver == null || driver.receiver == null || camera == null)
                throw new InvalidOperationException("The saved studio is incomplete.");
            // Serialized receivers can enable before their parent finishes Awake.
            driver.receiver.enabled = false;
            driver.receiver.port = port;
            driver.receiver.enabled = true;
            SampleQualification.TryEnable(driver, camera);
        }

        Material Material(Color color)
        {
            // A Resources asset survives player shader stripping without project-specific settings.
            var shader = Resources.Load<Shader>("TrickRoomSample");
            if (shader == null) throw new InvalidOperationException("The sample shader resource is missing.");
            var material = new Material(shader) { color = color };
            materials.Add(material);
            return material;
        }

        static Renderer Shape(string name, Transform parent, PrimitiveType type,
            Vector3 position, Vector3 scale, Material material)
        {
            var obj = GameObject.CreatePrimitive(type);
            obj.name = name;
            obj.transform.SetParent(parent, false);
            obj.transform.localPosition = position;
            obj.transform.localScale = scale;
            var collider = obj.GetComponent<Collider>();
            if (collider != null)
            {
                if (Application.isPlaying) UnityEngine.Object.Destroy(collider);
                else UnityEngine.Object.DestroyImmediate(collider);
            }
            // Explicit concrete component references are required by CreatePrimitive in stripped players.
            if (obj.GetComponent<MeshFilter>()?.sharedMesh == null)
                throw new InvalidOperationException("The sample primitive mesh is missing.");
            var renderer = obj.GetComponent<MeshRenderer>();
            renderer.sharedMaterial = material;
            return renderer;
        }

        public void Build()
        {
            if (transform.Find("Generated Studio") != null)
            {
                ConfigurePartialRegions(GetComponentInChildren<AvatarDriver>());
                return;
            }
            var generated = new GameObject("Generated Studio").transform;
            generated.SetParent(transform, false);
            var floor = Material(new Color(.025f, .06f, .045f));
            var grid = Material(new Color(.04f, .6f, .3f));
            var body = Material(new Color(.22f, .35f, .45f));
            var left = Material(new Color(.15f, .65f, .7f));
            var right = Material(new Color(.9f, .45f, .22f));
            var skin = Material(new Color(.85f, .72f, .5f));
            var dark = Material(new Color(.02f, .025f, .03f));
            Shape("Floor (authored, not measured)", generated, PrimitiveType.Cube,
                new Vector3(0, -.07f, 0), new Vector3(7, .1f, 7), floor);
            Shape("Back wall", generated, PrimitiveType.Cube,
                new Vector3(0, 1.5f, -3.5f), new Vector3(7, 3, .1f), floor);
            Shape("Side wall", generated, PrimitiveType.Cube,
                new Vector3(-3.5f, 1.5f, 0), new Vector3(.1f, 3, 7), floor);
            for (int i = -6; i <= 6; i++)
            {
                Shape("Grid X", generated, PrimitiveType.Cube,
                    new Vector3(i * .5f, -.012f, 0), new Vector3(.012f, .01f, 7), grid);
                Shape("Grid Z", generated, PrimitiveType.Cube,
                    new Vector3(0, -.012f, i * .5f), new Vector3(7, .01f, .012f), grid);
            }
            Shape("Depth reference plinth", generated, PrimitiveType.Cube,
                new Vector3(1.3f, .3f, -.6f), new Vector3(.5f, .6f, .5f), grid);
            Shape("Perspective reference sphere", generated, PrimitiveType.Sphere,
                new Vector3(-1.3f, .3f, 1.1f), Vector3.one * .6f, right);
            Shape("Occlusion reference column", generated, PrimitiveType.Cylinder,
                new Vector3(.7f, .7f, -1.6f), new Vector3(.35f, .7f, .35f), left);

            var text = Resources.Load<TextAsset>("TrickRoomSampleRig");
            if (text == null) throw new InvalidOperationException("Sample rig manifest missing.");
            var document = JsonUtility.FromJson<RigDocument>(text.text);
            if (!PoseProtocol.VerifyDefinition(document.definition, document.rig))
                throw new InvalidOperationException("Sample rig digest mismatch.");
            var manifest = JsonUtility.FromJson<RigManifest>(document.definition);
            var actor = new GameObject("Actor - fixed presentation root (not calibrated)").transform;
            actor.SetParent(generated, false);
            var nodes = new Transform[manifest.nodes.Length];
            var visible = new List<VisibleRegion>();
            var byRole = new Dictionary<string, int>();
            for (int i = 0; i < nodes.Length; i++)
            {
                var n = manifest.nodes[i];
                nodes[i] = new GameObject(n.name).transform;
                nodes[i].SetParent(n.parent < 0 ? actor : nodes[n.parent], false);
                nodes[i].localPosition = AvatarDriver.Vector(n.position);
                nodes[i].localRotation = AvatarDriver.Rotation(n.rotation);
                nodes[i].localScale = AvatarDriver.Vector(n.scale);
                byRole[n.role] = i;
            }
            Renderer eyeLeft = null, eyeRight = null;
            for (int i = 0; i < nodes.Length; i++)
            {
                string role = manifest.nodes[i].role;
                bool eye = role.StartsWith("eye_");
                var mat = role.Contains("left") ? left : role.Contains("right") ? right :
                    role == "head" ? skin : body;
                Vector3 scale = role == "head" ? new Vector3(.22f, .25f, .2f) :
                    eye ? Vector3.one * .045f : Vector3.one * .1f;
                var part = Shape(role, nodes[i], PrimitiveType.Sphere, Vector3.zero, scale, eye ? dark : mat);
                visible.Add(new VisibleRegion { renderer = part, requiredNodes = new[] { i }, requiresFace = eye });
                if (role == "eye_left") eyeLeft = part;
                if (role == "eye_right") eyeRight = part;
                if (role == "head" || eye || role.StartsWith("toes_")) continue;
                for (int j = i + 1; j < nodes.Length; j++)
                {
                    if (manifest.nodes[j].parent != i || manifest.nodes[j].role.StartsWith("eye_")) continue;
                    var end = nodes[j].localPosition;
                    var segment = Shape(role + " segment", nodes[i], PrimitiveType.Cube,
                        end * .5f, new Vector3(.075f, end.magnitude, .075f), mat);
                    segment.transform.localRotation = Quaternion.FromToRotation(Vector3.up, end.normalized);
                    visible.Add(new VisibleRegion { renderer = segment, requiredNodes = new[] { i, j } });
                }
            }
            int head = byRole["head"];
            var mouth = Shape("Expression mouth", nodes[head], PrimitiveType.Cube,
                new Vector3(0, -.035f, .102f), new Vector3(.07f, .01f, .015f), dark);
            var browLeft = Shape("Left brow", nodes[head], PrimitiveType.Cube,
                new Vector3(-.045f, .10f, .09f), new Vector3(.06f, .012f, .015f), dark);
            var browRight = Shape("Right brow", nodes[head], PrimitiveType.Cube,
                new Vector3(.045f, .10f, .09f), new Vector3(.06f, .012f, .015f), dark);
            foreach (var face in new[] { mouth, browLeft, browRight })
                visible.Add(new VisibleRegion { renderer = face, requiredNodes = new[] { head }, requiresFace = true });
            var driver = actor.gameObject.AddComponent<AvatarDriver>();
            driver.manifestJson = text;
            driver.nodes = nodes;
            driver.regions = visible.ToArray();
            ConfigurePartialRegions(driver);
            var expressions = actor.gameObject.AddComponent<SampleExpressions>();
            expressions.driver = driver;
            expressions.leftEye = eyeLeft;
            expressions.rightEye = eyeRight;
            expressions.mouth = mouth;
            expressions.browLeft = browLeft;
            expressions.browRight = browRight;
            var receiverObject = new GameObject("Loopback receiver");
            receiverObject.transform.SetParent(generated, false);
            receiverObject.SetActive(false);
            var receiver = receiverObject.AddComponent<PoseReceiver>();
            receiver.port = port;
            receiverObject.SetActive(true);
            driver.receiver = receiver;
            var diagnostics = generated.gameObject.AddComponent<BridgeDiagnostics>();
            diagnostics.driver = driver;
            diagnostics.receiver = receiver;
            var cameraObject = new GameObject("Independent cinematographer camera");
            cameraObject.transform.SetParent(generated, false);
            cameraObject.transform.position = new Vector3(2.4f, 1.8f, 3.1f);
            cameraObject.transform.LookAt(new Vector3(0, 1, 0));
            var camera = cameraObject.AddComponent<Camera>();
            camera.nearClipPlane = .03f;
            camera.farClipPlane = 100;
            camera.clearFlags = CameraClearFlags.SolidColor;
            camera.backgroundColor = new Color(.015f, .025f, .02f);
            cameraObject.AddComponent<IndependentFlyCamera>();
            var light = new GameObject("Studio key light").AddComponent<Light>();
            light.transform.SetParent(generated, false);
            light.type = LightType.Directional;
            light.intensity = 1.3f;
            light.transform.rotation = Quaternion.Euler(40, -30, 0);
        }

        static void ConfigurePartialRegions(AvatarDriver driver)
        {
            if (driver == null) throw new InvalidOperationException("Saved sample mannequin missing.");
            int neck = Array.FindIndex(driver.nodes, n => n != null && n.name == "neck");
            if (neck < 0) throw new InvalidOperationException("Sample neck binding missing.");
            driver.independentRegions = true;
            foreach (var region in driver.regions)
            {
                string name = region.renderer.name;
                if (name != "upper_arm_left" && name != "upper_arm_right") continue;
                int shoulder = Array.IndexOf(driver.nodes, region.renderer.transform.parent);
                if (shoulder < 0) throw new InvalidOperationException("Sample shoulder binding missing.");
                // Neck eligibility proves both shoulders and nose are current, even without elbows.
                region.requiredNodes = Array.Empty<int>();
                region.anyRequiredNodes = new[] { shoulder, neck };
            }
        }

        public void PreserveAuthoredMaterials() => materials.Clear();

        void OnDestroy()
        {
            foreach (var material in materials) if (material != null)
            {
                if (Application.isPlaying) Destroy(material);
                else DestroyImmediate(material);
            }
        }
    }
}
