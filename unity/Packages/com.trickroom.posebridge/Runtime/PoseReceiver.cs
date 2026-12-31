using UnityEngine;

namespace TrickRoom.Bridge
{
    public sealed class PoseReceiver : MonoBehaviour
    {
        [Range(1, 65535)] public int port = 39570;
        PoseClient client;
        public PoseSnapshot Snapshot => client?.Latest;
        public string Status => client?.Status ?? "DISCONNECTED";
        public long Accepted => client?.Accepted ?? 0;
        public long Rejected => client?.Rejected ?? 0;

        void OnEnable() { if (Application.isPlaying) client = new PoseClient(port); }
        void OnDisable()
        {
            client?.Dispose();
            client = null;
        }
    }
}
