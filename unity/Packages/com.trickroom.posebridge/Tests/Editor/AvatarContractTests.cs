using System;
using System.Collections.Generic;
using NUnit.Framework;
using UnityEngine;

namespace TrickRoom.Bridge.Tests
{
    public sealed class AvatarContractTests
    {
        GameObject actor;
        readonly List<UnityEngine.Object> owned = new List<UnityEngine.Object>();
        AvatarDriver Bind()
        {
            actor = new GameObject("Test actor");
            owned.Add(actor);
            var text = Resources.Load<TextAsset>("TrickRoomSampleRig");
            var document = JsonUtility.FromJson<RigDocument>(text.text);
            var manifest = JsonUtility.FromJson<RigManifest>(document.definition);
            var driver = actor.AddComponent<AvatarDriver>();
            driver.manifestJson = text;
            driver.nodes = new Transform[manifest.nodes.Length];
            var regions = new List<VisibleRegion>();
            for (int i = 0; i < manifest.nodes.Length; i++)
            {
                var n = manifest.nodes[i];
                var node = new GameObject(n.name).transform;
                driver.nodes[i] = node;
                node.SetParent(n.parent < 0 ? actor.transform : driver.nodes[n.parent], false);
                node.localPosition = AvatarDriver.Vector(n.position);
                node.localRotation = AvatarDriver.Rotation(n.rotation);
                node.localScale = AvatarDriver.Vector(n.scale);
                var visual = GameObject.CreatePrimitive(PrimitiveType.Cube);
                visual.transform.SetParent(node, false);
                regions.Add(new VisibleRegion {
                    renderer = visual.GetComponent<Renderer>(), requiredNodes = new[] { i },
                    requiresFace = n.role.StartsWith("eye_")
                });
            }
            driver.regions = regions.ToArray();
            driver.Configure();
            return driver;
        }
        static PosePacket Packet(AvatarDriver driver)
        {
            var p = new PosePacket {
                Rig = driver.Manifest.rig, Rotations = new float[driver.nodes.Length][],
                Valid = new bool[driver.nodes.Length], Morphs = new float[driver.Manifest.morphs.Length],
                FaceValid = true, SourceKind = 1, SourceAge = .01f
            };
            for (int i = 0; i < p.Valid.Length; i++)
            { p.Valid[i] = true; p.Rotations[i] = new[] { 0f, 0f, 0f, 1f }; }
            p.Rotations[4] = new[] { 0f, .258819f, 0f, .9659258f }; // independent head yaw
            return p;
        }
        [TearDown] public void Cleanup()
        {
            foreach (var item in owned) if (item != null) UnityEngine.Object.DestroyImmediate(item);
            owned.Clear();
        }
        [Test] public void IndependentCameraNeverWritesActorHeadOrEyes()
        {
            var driver = Bind();
            var p = Packet(driver);
            driver.Apply(new PoseSnapshot(p, 10, .02), 10.01);
            var before = new Quaternion[driver.nodes.Length];
            for (int i = 0; i < before.Length; i++) before[i] = driver.nodes[i].rotation;
            var cameraObject = new GameObject("Independent test camera");
            owned.Add(cameraObject);
            cameraObject.AddComponent<Camera>();
            var controller = cameraObject.AddComponent<IndependentFlyCamera>();
            for (int i = 0; i < 20; i++)
                controller.Step(new Vector3(1, .2f, 1), new Vector2(30, -10), .03f);
            for (int i = 0; i < before.Length; i++)
                Assert.That(Quaternion.Angle(before[i], driver.nodes[i].rotation), Is.LessThan(.001f));
            Assert.That(actor.transform.position, Is.EqualTo(Vector3.zero));
            Assert.That(cameraObject.transform.position.sqrMagnitude, Is.GreaterThan(.1f));
        }
        [Test] public void StaleDisconnectFaceAndAncestorLossHideImmediately()
        {
            var driver = Bind();
            var p = Packet(driver);
            driver.Apply(new PoseSnapshot(p, 10, .02), 10.01);
            Assert.That(driver.regions[0].renderer.enabled, Is.True);
            p.FaceValid = false;
            driver.Apply(new PoseSnapshot(p, 10, .02), 10.01);
            Assert.That(driver.regions[19].renderer.enabled, Is.False);
            Assert.That(driver.regions[0].renderer.enabled, Is.True);
            p.Valid[0] = false; // inconsistent child validity still cannot escape ancestor loss
            driver.Apply(new PoseSnapshot(p, 10, .02), 10.01);
            foreach (var region in driver.regions) Assert.That(region.renderer.enabled, Is.False);
            p.Valid[0] = true;
            driver.Apply(new PoseSnapshot(p, 10, .02), 11);
            Assert.That(driver.Current, Is.Null);
            foreach (var region in driver.regions) Assert.That(region.renderer.enabled, Is.False);
            driver.Apply(null, 11);
            foreach (var region in driver.regions) Assert.That(region.renderer.enabled, Is.False);
        }
        [Test] public void ChangedRestAndContractFailClosed()
        {
            var driver = Bind();
            driver.nodes[4].localPosition += Vector3.up;
            Assert.Throws<ArgumentException>(() => driver.Configure());
            foreach (var region in driver.regions) Assert.That(region.renderer.enabled, Is.False);
            var bad = new TextAsset(driver.manifestJson.text.Replace("unity-x-reflected", "other-coordinates"));
            owned.Add(bad);
            driver.manifestJson = bad;
            Assert.Throws<ArgumentException>(() => driver.Configure());
        }
    }
}
