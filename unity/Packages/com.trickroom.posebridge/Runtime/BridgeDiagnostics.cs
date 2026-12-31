using UnityEngine;

namespace TrickRoom.Bridge
{
    public sealed class BridgeDiagnostics : MonoBehaviour
    {
        public PoseReceiver receiver;
        public AvatarDriver driver;
        bool details;
        void OnGUI()
        {
            if (receiver == null || driver == null) return;
            GUI.Box(new Rect(12, 12, 610, details ? 450 : 245), "");
            GUI.Label(new Rect(24, 22, 585, 205),
                "TrickRoom TRP1 - loopback only / strict loss / no recording\n"
                + receiver.Status + "\n" + driver.Diagnostic
                + $"\nRequest RTT {driver.RoundTrip * 1000:F1} ms; local-decode age bound {driver.DecodeAgeBound * 1000:F1} ms"
                + $"\nAccepted {receiver.Accepted}; rejected/disconnected {receiver.Rejected}"
                + $"\nPort {receiver.port}: Studio GUI > 09 / UNITY OUTPUT > Start Unity output"
                + "\nThen Run synthetic demo or Connect your camera in 01 / INPUT."
                + "\nPartial input shows eligible head/shoulders/limbs; missing regions stay hidden."
                + "\nNot sensor latency. Fixed presentation root; no measured floor/contact."
                + "\nRMB drag: look | WASD: fly | Q/E: down/up | Shift: half speed | Esc: release");
            if (GUI.Button(new Rect(24, 218, 220, 25), details ? "Hide tracking details" : "Show tracking details"))
                details = !details;
            if (!details || driver.Manifest == null) return;
            var packet = driver.Current;
            string text = driver.independentRegions
                ? "Applied role eligibility; invisible rest anchors are NOT tracked:\n"
                : "Applied rig availability (ancestors must also be available):\n";
            for (int i = 0; i < driver.nodes.Length; i++)
            {
                text += driver.Manifest.nodes[i].role + ": " + (driver.IsAvailable(i) ? "tracked" : "--")
                    + (i % 3 == 2 ? "\n" : "   ");
            }
            text += "\nFace channels are zero when unavailable:\n";
            for (int i = 0; i < driver.Manifest.morphs.Length; i++)
                text += driver.Manifest.morphs[i].name + ": "
                    + (packet != null && packet.FaceValid ? packet.Morphs[i] : 0).ToString("F2")
                    + (i % 3 == 2 ? "\n" : "   ");
            GUI.Label(new Rect(24, 250, 585, 205), text);
        }
    }
}
