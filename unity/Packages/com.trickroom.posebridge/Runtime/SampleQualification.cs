using System;
using System.IO;
using UnityEngine;
using UnityEngine.Rendering;

namespace TrickRoom.Bridge
{
    // Explicit, bounded synthetic player qualification. Never installed for ordinary sample use.
    [DefaultExecutionOrder(200)]
    public sealed class SampleQualification : MonoBehaviour
    {
        [Serializable] sealed class Report
        {
            public string mode = "native-unity-synthetic-player", unityVersion, graphics;
            public int snapshots, cameraSteps, changedAvatarPixels, errors, visibleRenderers, meshVertices, scenePixels;
            public bool cameraIndependent = true, lossCleared, nativeRenderingQualified;
            public bool sensorLatencyMeasured, rawPixelsSaved, poseSamplesSaved;
            public bool upperBodyVisible, shouldersVisible, headOnlyVisible, faceLossArmVisible;
            public bool partialHeadMoved, partialExpressionsApplied;
            public int upperBodyPixels, shoulderPixels, headOnlyPixels, faceLossArmPixels;
            public float elapsedSeconds;
        }
        AvatarDriver driver;
        IndependentFlyCamera cameraControl;
        Camera cameraView;
        string output;
        float started;
        ulong sequence;
        readonly Report report = new Report();
        bool finished, compared, partial;
        bool hasPartialHead;
        Quaternion previousPartialHead;

        public static void TryEnable(AvatarDriver driver, Camera camera)
        {
            var args = Environment.GetCommandLineArgs();
            int index = Array.IndexOf(args, "--trickroom-qualification");
            if (index < 0) return;
            if (index + 1 >= args.Length) throw new ArgumentException("Qualification needs a new report path.");
            var test = driver.gameObject.AddComponent<SampleQualification>();
            test.driver = driver;
            test.cameraView = camera;
            test.cameraControl = camera.GetComponent<IndependentFlyCamera>();
            test.output = args[index + 1];
            test.partial = Array.IndexOf(args, "--trickroom-partial-qualification") >= 0;
            test.started = Time.realtimeSinceStartup;
            test.report.unityVersion = Application.unityVersion;
            test.report.graphics = SystemInfo.graphicsDeviceType.ToString();
            Application.logMessageReceived += test.Log;
        }
        void Log(string message, string stack, LogType type)
        {
            if (type == LogType.Error || type == LogType.Exception || type == LogType.Assert) report.errors++;
        }
        void LateUpdate()
        {
            if (finished) return;
            report.elapsedSeconds = Time.realtimeSinceStartup - started;
            var packet = driver.Current;
            if (packet != null)
            {
                if (packet.SourceKind != 1) { Finish(false); return; }
                if (packet.Sequence != sequence) { sequence = packet.Sequence; report.snapshots++; }
                var before = new Quaternion[driver.nodes.Length];
                for (int i = 0; i < before.Length; i++) before[i] = driver.nodes[i].rotation;
                var rootPosition = driver.transform.position;
                if (report.cameraSteps == 0)
                {
                    var cameraPosition = cameraView.transform.position;
                    var cameraRotation = cameraView.transform.rotation;
                    cameraControl.Step(Vector3.right, new Vector2(30, 0), .05f);
                    report.cameraSteps++;
                    for (int i = 0; i < before.Length; i++)
                        report.cameraIndependent &= Quaternion.Angle(before[i], driver.nodes[i].rotation) < .001f;
                    report.cameraIndependent &= rootPosition == driver.transform.position;
                    cameraControl.enabled = false;
                    cameraView.transform.SetPositionAndRotation(cameraPosition, cameraRotation);
                }
                if (!compared && report.snapshots >= 5
                    && SystemInfo.graphicsDeviceType != GraphicsDeviceType.Null)
                {
                    compared = true;
                    report.changedAvatarPixels = CompareAvatarPixels();
                    report.nativeRenderingQualified = report.changedAvatarPixels > 20;
                }
                if (partial && !packet.Valid[0] && SystemInfo.graphicsDeviceType != GraphicsDeviceType.Null)
                    CheckPartial(packet);
            }
            else if (report.snapshots > 10 && driver.receiver.Snapshot == null)
            {
                report.lossCleared = true;
                foreach (var region in driver.regions) report.lossCleared &= !region.renderer.enabled;
                Finish(report.lossCleared && report.cameraIndependent && report.nativeRenderingQualified
                    && report.errors == 0 && (!partial || (report.upperBodyVisible && report.shouldersVisible
                        && report.headOnlyVisible && report.faceLossArmVisible
                        && report.partialHeadMoved && report.partialExpressionsApplied)));
                return;
            }
            if (report.elapsedSeconds > 25) Finish(false);
        }
        bool RegionVisible(string name)
        {
            foreach (var region in driver.regions)
                if (region.renderer.name == name) return region.renderer.enabled;
            throw new InvalidOperationException("Missing sample region " + name);
        }
        float Weight(PosePacket p, string name)
        {
            for (int i = 0; i < driver.Manifest.morphs.Length; i++)
                if (driver.Manifest.morphs[i].name == name) return p.Morphs[i];
            throw new InvalidOperationException("Missing sample expression " + name);
        }
        void CheckPartial(PosePacket p)
        {
            if (driver.IsAvailable(4))
            {
                var headRotation = driver.nodes[4].rotation;
                report.partialHeadMoved |= hasPartialHead
                    && Quaternion.Angle(previousPartialHead, headRotation) > .1f;
                hasPartialHead = true;
                previousPartialHead = headRotation;
                var face = driver.GetComponent<SampleExpressions>();
                report.partialExpressionsApplied |= p.FaceValid && Weight(p, "TR_Jaw_Open") > .01f
                    && Math.Abs(face.mouth.transform.localScale.y - (.008f + Weight(p, "TR_Jaw_Open") * .06f)) < .00001f
                    && Math.Abs(face.leftEye.transform.localScale.y - Mathf.Lerp(.045f, .003f, Weight(p, "TR_Blink_L"))) < .00001f;
            }
            foreach (int i in new[] { 0, 1, 2, 11, 12, 13, 14, 15, 16, 17, 18 })
                if (driver.IsAvailable(i)) throw new InvalidOperationException("Partial input fabricated torso/leg eligibility.");
            foreach (var region in driver.regions)
            {
                string name = region.renderer.name;
                if ((name.StartsWith("hips") || name.StartsWith("spine") || name.StartsWith("chest")
                    || name.Contains("leg_") || name.StartsWith("foot_") || name.StartsWith("toes_"))
                    && region.renderer.enabled)
                    throw new InvalidOperationException("Partial input displayed an unavailable body region.");
            }
            bool head = RegionVisible("head");
            bool shoulders = RegionVisible("upper_arm_left") && RegionVisible("upper_arm_right");
            if (p.Valid[3] && p.Valid[5] && p.Valid[8] && !report.upperBodyVisible)
            {
                report.upperBodyPixels = CompareAvatarPixels("upper-body");
                report.upperBodyVisible = head && shoulders && RegionVisible("upper_arm_left segment")
                    && RegionVisible("lower_arm_right segment") && report.upperBodyPixels > 20;
            }
            else if (p.Valid[3] && !p.Valid[5] && !p.Valid[8] && !report.shouldersVisible)
            {
                report.shoulderPixels = CompareAvatarPixels("shoulders");
                report.shouldersVisible = head && shoulders && !RegionVisible("upper_arm_left segment")
                    && !RegionVisible("upper_arm_right segment") && report.shoulderPixels > 20;
            }
            else if (!p.Valid[3] && p.Valid[4] && !p.Valid[5] && !report.headOnlyVisible)
            {
                report.headOnlyPixels = CompareAvatarPixels("head-only");
                report.headOnlyVisible = head && !shoulders && p.FaceValid
                    && RegionVisible("Expression mouth") && report.headOnlyPixels > 20;
            }
            else if (!p.Valid[4] && p.Valid[5] && !p.FaceValid && !report.faceLossArmVisible)
            {
                report.faceLossArmPixels = CompareAvatarPixels("face-loss-arm");
                report.faceLossArmVisible = !head && RegionVisible("upper_arm_left segment")
                    && !RegionVisible("Expression mouth") && report.faceLossArmPixels > 20;
            }
        }
        int CompareAvatarPixels(string suffix = null)
        {
            var target = new RenderTexture(256, 256, 24);
            var pixels = new Texture2D(256, 256, TextureFormat.RGB24, false);
            var oldTarget = cameraView.targetTexture;
            var oldActive = RenderTexture.active;
            var renderers = driver.GetComponentsInChildren<Renderer>(true);
            var enabled = new bool[renderers.Length];
            try
            {
                cameraView.targetTexture = target;
                cameraView.Render();
                RenderTexture.active = target;
                pixels.ReadPixels(new Rect(0, 0, 256, 256), 0, 0);
                pixels.Apply();
                var shown = pixels.GetPixels32();
                if (suffix == null)
                {
                    foreach (var renderer in renderers) if (renderer.enabled) report.visibleRenderers++;
                    foreach (var filter in driver.GetComponentsInChildren<MeshFilter>())
                        if (filter.sharedMesh != null) report.meshVertices += filter.sharedMesh.vertexCount;
                    foreach (var pixel in shown)
                        if (pixel.r + pixel.g + pixel.b > 30) report.scenePixels++;
                }
                var args = Environment.GetCommandLineArgs();
                int preview = Array.IndexOf(args, "--trickroom-synthetic-preview");
                if (preview >= 0)
                {
                    string path = suffix == null ? args[preview + 1] : Path.ChangeExtension(args[preview + 1], suffix + ".png");
                    using (var file = new FileStream(path, FileMode.CreateNew, FileAccess.Write))
                    {
                        var png = pixels.EncodeToPNG();
                        file.Write(png, 0, png.Length);
                    }
                }
                for (int i = 0; i < renderers.Length; i++)
                { enabled[i] = renderers[i].enabled; renderers[i].enabled = false; }
                cameraView.Render();
                pixels.ReadPixels(new Rect(0, 0, 256, 256), 0, 0);
                pixels.Apply();
                var hidden = pixels.GetPixels32();
                int changed = 0;
                for (int i = 0; i < shown.Length; i++)
                    if (Math.Abs(shown[i].r - hidden[i].r) + Math.Abs(shown[i].g - hidden[i].g)
                        + Math.Abs(shown[i].b - hidden[i].b) > 15) changed++;
                return changed;
            }
            finally
            {
                for (int i = 0; i < renderers.Length; i++) renderers[i].enabled = enabled[i];
                cameraView.targetTexture = oldTarget;
                RenderTexture.active = oldActive;
                target.Release();
                Destroy(target);
                Destroy(pixels);
            }
        }
        void Finish(bool passed)
        {
            finished = true;
            Application.logMessageReceived -= Log;
            using (var file = new FileStream(output, FileMode.CreateNew, FileAccess.Write))
            using (var writer = new StreamWriter(file)) writer.WriteLine(JsonUtility.ToJson(report, true));
            Application.Quit(passed ? 0 : 2);
        }
        void OnDestroy() => Application.logMessageReceived -= Log;
    }
}
