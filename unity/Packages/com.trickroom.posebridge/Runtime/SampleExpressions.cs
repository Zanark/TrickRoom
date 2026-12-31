using UnityEngine;

namespace TrickRoom.Bridge
{
    [DefaultExecutionOrder(100)]
    public sealed class SampleExpressions : MonoBehaviour
    {
        public AvatarDriver driver;
        public Renderer leftEye, rightEye, mouth, browLeft, browRight;
        float Weight(string name)
        {
            var channels = driver.Manifest.morphs;
            for (int i = 0; i < channels.Length; i++)
                if (channels[i].name == name) return driver.Current.Morphs[i];
            return 0;
        }
        void LateUpdate()
        {
            if (driver.Current == null || !driver.Current.FaceValid) return;
            float gazeX = Weight("TR_Look_Right") - Weight("TR_Look_Left");
            float gazeY = Weight("TR_Look_Up") - Weight("TR_Look_Down");
            leftEye.transform.localScale = new Vector3(.045f, Mathf.Lerp(.045f, .003f, Weight("TR_Blink_L")), .025f);
            rightEye.transform.localScale = new Vector3(.045f, Mathf.Lerp(.045f, .003f, Weight("TR_Blink_R")), .025f);
            leftEye.transform.localPosition = rightEye.transform.localPosition = new Vector3(gazeX * .015f, gazeY * .012f, 0);
            mouth.transform.localScale = new Vector3(.07f + Weight("TR_Smile") * .035f,
                .008f + Weight("TR_Jaw_Open") * .06f, .015f);
            browLeft.transform.localPosition = new Vector3(-.045f, .10f + .025f * (Weight("TR_Brow_Up_L") - Weight("TR_Brow_Down_L")), .09f);
            browRight.transform.localPosition = new Vector3(.045f, .10f + .025f * (Weight("TR_Brow_Up_R") - Weight("TR_Brow_Down_R")), .09f);
        }
    }
}
