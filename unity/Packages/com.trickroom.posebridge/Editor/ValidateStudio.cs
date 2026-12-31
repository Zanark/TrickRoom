using System;
using System.IO;
using UnityEditor;
using UnityEditor.Build.Reporting;
using UnityEditor.SceneManagement;
using UnityEngine;

namespace TrickRoom.Bridge.Editor
{
    public static class ValidateStudio
    {
        [Serializable] sealed class Report
        {
            public string unityVersion, buildResult;
            public int nativeAssertions;
            public bool cameraIndependent, lossCleared, restRejected, standaloneBuilt;
            public bool authoredSceneReloaded, persistentMaterials, buildIdempotent;
            public bool partialRegionsQualified, headOnlyQualified, shoulderOnlyQualified;
        }
        static int assertions;
        static void Check(bool condition, string message)
        {
            assertions++;
            if (!condition) throw new InvalidOperationException(message);
        }
        static string Arg(string key)
        {
            var args = Environment.GetCommandLineArgs();
            int i = Array.IndexOf(args, key);
            if (i < 0 || i + 1 >= args.Length) throw new ArgumentException("Missing " + key);
            return args[i + 1];
        }
        public static void Run()
        {
            var report = new Report { unityVersion = Application.unityVersion };
            try
            {
                string output = Arg("--trickroom-editor-report"), player = Arg("--trickroom-build");
                CreateStudio.AuthorDemo();
                const string scenePath = "Assets/TrickRoomDemo.unity"; // Unity asset identifier.
                EditorSceneManager.OpenScene(scenePath, OpenSceneMode.Single);
                var studio = UnityEngine.Object.FindFirstObjectByType<SampleStudio>();
                Check(studio != null, "Saved bootstrap missing.");
                var root = studio.gameObject;
                var driver = root.GetComponentInChildren<AvatarDriver>();
                Check(driver != null && driver.nodes.Length == 21, "Saved mannequin missing after reload.");
                Check(root.GetComponentInChildren<Camera>() != null, "Saved camera missing after reload.");
                Check(root.transform.Find("Generated Studio/Floor (authored, not measured)") != null,
                    "Saved room missing after reload.");
                foreach (var renderer in root.GetComponentsInChildren<Renderer>(true))
                {
                    Check(renderer.enabled, "Edit Mode rest preview hidden.");
                    Check(renderer.sharedMaterial != null && AssetDatabase.Contains(renderer.sharedMaterial),
                        "A generated material did not survive reload as an asset.");
                }
                report.authoredSceneReloaded = report.persistentMaterials = true;
                int objectCount = root.GetComponentsInChildren<Transform>(true).Length;
                studio.Build();
                Check(root.GetComponentsInChildren<Transform>(true).Length == objectCount,
                    "Play would duplicate an authored room.");
                report.buildIdempotent = true;
                driver.Configure();
                foreach (var region in driver.regions)
                    Check(!region.renderer.enabled, "Untracked rest preview survived runtime configuration.");
                var p = new PosePacket {
                    Rig = driver.Manifest.rig, Rotations = new float[driver.nodes.Length][],
                    Valid = new bool[driver.nodes.Length], Morphs = new float[driver.Manifest.morphs.Length],
                    FaceValid = true, SourceKind = 1, SourceAge = .01f
                };
                for (int i = 0; i < p.Valid.Length; i++)
                { p.Valid[i] = true; p.Rotations[i] = new[] { 0f, 0f, 0f, 1f }; }
                p.Rotations[4] = new[] { 0f, .258819f, 0f, .9659258f };
                driver.Apply(new PoseSnapshot(p, 10, .02), 10.01);
                Check(driver.regions[0].renderer.enabled, "Available avatar hidden.");
                var before = new Quaternion[driver.nodes.Length];
                for (int i = 0; i < before.Length; i++) before[i] = driver.nodes[i].rotation;
                var camera = root.GetComponentInChildren<IndependentFlyCamera>();
                var cameraBefore = camera.transform.position;
                for (int i = 0; i < 20; i++) camera.Step(Vector3.right, new Vector2(30, -10), .03f);
                Check((camera.transform.position - cameraBefore).sqrMagnitude > .1f, "Camera did not move.");
                for (int i = 0; i < before.Length; i++)
                    Check(Quaternion.Angle(before[i], driver.nodes[i].rotation) < .001f, "Camera changed avatar.");
                report.cameraIndependent = true;
                p.FaceValid = false;
                driver.Apply(new PoseSnapshot(p, 10, .02), 10.01);
                foreach (var region in driver.regions)
                    if (region.requiresFace) Check(!region.renderer.enabled, "Face loss not hidden.");
                p.Valid[0] = false;
                driver.independentRegions = false;
                driver.Apply(new PoseSnapshot(p, 10, .02), 10.01);
                foreach (var region in driver.regions) Check(!region.renderer.enabled, "Ancestor loss escaped.");
                driver.independentRegions = true;
                Array.Clear(p.Valid, 0, p.Valid.Length);
                p.FaceValid = true;
                foreach (int i in new[] { 3, 4, 5, 6, 7, 8, 9, 10, 19, 20 }) p.Valid[i] = true;
                // An unavailable parent's packet rotation must not steer the tracked islands.
                p.Rotations[0] = new[] { 0f, .7071068f, 0f, .7071068f };
                driver.Apply(new PoseSnapshot(p, 10, .02), 10.01);
                Check(!driver.IsAvailable(0) && !driver.IsAvailable(1) && !driver.IsAvailable(2),
                    "Partial torso counted as tracked.");
                Check(Quaternion.Angle(driver.nodes[0].localRotation,
                    AvatarDriver.Rotation(driver.Manifest.nodes[0].rotation)) < .001f,
                    "Unavailable parent rotation influenced partial presentation.");
                Check(Quaternion.Angle(driver.nodes[4].rotation, AvatarDriver.Rotation(p.Rotations[4])) < .001f,
                    "Rest anchors changed independent head rotation.");
                foreach (var region in driver.regions)
                {
                    string name = region.renderer.name;
                    if (name == "head" || name == "upper_arm_left" || name == "upper_arm_right"
                        || name == "upper_arm_left segment" || name == "lower_arm_right segment")
                        Check(region.renderer.enabled, "Eligible upper-body region hidden: " + name);
                    if (name.StartsWith("hips") || name.StartsWith("spine") || name.StartsWith("chest")
                        || name.Contains("leg_") || name.StartsWith("foot_") || name.StartsWith("toes_"))
                        Check(!region.renderer.enabled, "Unavailable region displayed: " + name);
                }
                report.partialRegionsQualified = true;
                for (int i = 5; i <= 10; i++) p.Valid[i] = false;
                driver.Apply(new PoseSnapshot(p, 10, .02), 10.01);
                foreach (var region in driver.regions)
                {
                    string name = region.renderer.name;
                    if (name == "upper_arm_left" || name == "upper_arm_right")
                        Check(region.renderer.enabled, "Detected shoulder hidden without an elbow.");
                    if (name.Contains("arm_") && name.Contains("segment"))
                        Check(!region.renderer.enabled, "Untracked arm segment shown in shoulder-only input.");
                }
                Check(!driver.IsAvailable(5) && !driver.IsAvailable(8),
                    "Shoulder marker fabricated upper-arm direction eligibility.");
                report.shoulderOnlyQualified = true;
                p.Valid[3] = false;
                driver.Apply(new PoseSnapshot(p, 10, .02), 10.01);
                foreach (var region in driver.regions)
                    Check(region.renderer.enabled == (region.renderer.name == "head" || region.requiresFace),
                        "Face-only region eligibility mismatch: " + region.renderer.name);
                report.headOnlyQualified = true;
                p.FaceValid = false;
                Array.Clear(p.Valid, 0, p.Valid.Length);
                p.Valid[5] = p.Valid[6] = p.Valid[7] = true;
                driver.Apply(new PoseSnapshot(p, 10, .02), 10.01);
                Check(driver.IsAvailable(5) && !driver.IsAvailable(4), "Face loss also removed an eligible arm.");
                foreach (var region in driver.regions)
                    if (region.requiresFace || region.renderer.name == "head")
                        Check(!region.renderer.enabled, "Face loss retained head or expression geometry.");
                p.Valid[0] = true;
                driver.Apply(new PoseSnapshot(p, 10, .02), 11);
                foreach (var region in driver.regions) Check(!region.renderer.enabled, "Stale avatar still visible.");
                driver.Apply(null, 11);
                Check(driver.Current == null, "Disconnect retained current pose.");
                report.lossCleared = true;
                driver.nodes[4].localPosition += Vector3.up;
                bool rejected = false;
                try { driver.Configure(); } catch (ArgumentException) { rejected = true; }
                Check(rejected, "Changed rest accepted.");
                foreach (var region in driver.regions) Check(!region.renderer.enabled, "Rejected rig not hidden.");
                report.restRejected = true;
                // Discard validation-only mutations; build the authored asset actually saved above.
                EditorSceneManager.OpenScene(scenePath, OpenSceneMode.Single);
                EditorBuildSettings.scenes = new[] { new EditorBuildSettingsScene(scenePath, true) };
                PlayerSettings.companyName = "TrickRoom";
                PlayerSettings.productName = "TrickRoom Studio";
                PlayerSettings.runInBackground = true;
                PlayerSettings.defaultScreenWidth = 1280;
                PlayerSettings.defaultScreenHeight = 800;
                PlayerSettings.fullScreenMode = FullScreenMode.Windowed;
                PlayerSettings.SetScriptingBackend(UnityEditor.Build.NamedBuildTarget.Standalone,
                    ScriptingImplementation.Mono2x);
                var built = BuildPipeline.BuildPlayer(new BuildPlayerOptions {
                    scenes = new[] { scenePath }, locationPathName = player,
                    target = BuildTarget.StandaloneWindows64, options = BuildOptions.Development
                });
                report.buildResult = built.summary.result.ToString();
                report.standaloneBuilt = built.summary.result == BuildResult.Succeeded;
                Check(report.standaloneBuilt, "Standalone build failed.");
                report.nativeAssertions = assertions;
                using (var file = new FileStream(output, FileMode.CreateNew, FileAccess.Write))
                using (var writer = new StreamWriter(file)) writer.WriteLine(JsonUtility.ToJson(report, true));
                Debug.Log($"TrickRoom native Editor checks passed: {assertions}; Windows standalone built.");
                EditorApplication.Exit(0);
            }
            catch (Exception error) { Debug.LogException(error); EditorApplication.Exit(2); }
        }
    }
}
