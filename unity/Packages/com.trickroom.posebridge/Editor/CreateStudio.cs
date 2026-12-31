using System;
using System.Collections.Generic;
using System.IO;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;

namespace TrickRoom.Bridge.Editor
{
    public static class CreateStudio
    {
        [MenuItem("TrickRoom/Create Demo Studio (new additive scene)")]
        public static void Create()
        {
            if (EditorApplication.isPlaying)
            {
                Debug.LogWarning("Leave Play Mode before creating a TrickRoom sample.");
                return;
            }
            // Never replace, close, save over or edit the user's existing scene.
            var scene = EditorSceneManager.NewScene(NewSceneSetup.EmptyScene, NewSceneMode.Additive);
            var root = new GameObject("TrickRoom Demo Studio - Edit Mode rest preview");
            UnityEngine.SceneManagement.SceneManager.MoveGameObjectToScene(root, scene);
            var studio = root.AddComponent<SampleStudio>();
            studio.Build();
            string folder = AssetDatabase.GenerateUniqueAssetPath("Assets/TrickRoomStudioMaterials");
            PersistMaterials(studio, folder);
            Selection.activeGameObject = root;
            EditorSceneManager.MarkSceneDirty(root.scene);
            SceneView.lastActiveSceneView?.FrameSelected();
            Debug.Log("Saved geometry ready to arrange. Edit Mode shows an untracked rest preview. "
                + "Press Play, then use Studio's Unity output and Demo/Connect. No camera opens automatically.");
        }

        public static void PersistMaterials(SampleStudio studio, string folder)
        {
            if (!AssetDatabase.IsValidFolder(folder))
                AssetDatabase.CreateFolder("Assets", Path.GetFileName(folder));
            var seen = new HashSet<Material>();
            int index = 0;
            foreach (var renderer in studio.GetComponentsInChildren<Renderer>(true))
                foreach (var material in renderer.sharedMaterials)
                {
                    if (material == null || AssetDatabase.Contains(material) || !seen.Add(material)) continue;
                    string path = AssetDatabase.GenerateUniqueAssetPath($"{folder}/Studio-{index++:00}.mat");
                    AssetDatabase.CreateAsset(material, path);
                }
            studio.PreserveAuthoredMaterials();
            AssetDatabase.SaveAssets();
        }

        // Explicit batch authoring in an owned qualification project, never an open user's scene.
        public static void AuthorDemo()
        {
            if (!Application.isBatchMode) throw new InvalidOperationException("Use batch authoring in an owned project.");
            const string path = "Assets/TrickRoomDemo.unity";
            var scene = EditorSceneManager.OpenScene(path, OpenSceneMode.Single);
            var studios = UnityEngine.Object.FindObjectsByType<SampleStudio>(FindObjectsSortMode.None);
            if (studios.Length != 1) throw new InvalidOperationException("Expected one supplied studio.");
            studios[0].gameObject.name = "TrickRoom Demo Studio - Edit Mode rest preview";
            studios[0].Build();
            PersistMaterials(studios[0], "Assets/TrickRoomStudioMaterials");
            EditorSceneManager.MarkSceneDirty(scene);
            if (!EditorSceneManager.SaveScene(scene, path)) throw new IOException("Cannot save authored studio.");
        }
    }
}
