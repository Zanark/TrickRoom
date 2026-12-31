using System.IO;
using System.Linq;
using UnityEditor;
using UnityEditor.Build;
using UnityEditor.Build.Reporting;

namespace TrickRoom.Bridge.Editor
{
    // Unity's separate profiler discovery must not advertise this loopback-only sample on the LAN.
    public sealed class LoopbackPlayerBuild : IPostprocessBuildWithReport
    {
        public int callbackOrder => 1000;
        public void OnPostprocessBuild(BuildReport report)
        {
            if (report.summary.platform != BuildTarget.StandaloneWindows64
                && report.summary.platform != BuildTarget.StandaloneWindows) return;
            string executable = report.summary.outputPath;
            string boot = Path.Combine(Path.GetDirectoryName(executable),
                Path.GetFileNameWithoutExtension(executable) + "_Data", "boot.config");
            var lines = File.ReadAllLines(boot).Where(line =>
                !line.StartsWith("player-connection-ip=")
                && !line.StartsWith("player-connection-multicast=")
                && !line.StartsWith("player-connection-listen-address=")).ToList();
            lines.Add("player-connection-ip=127.0.0.1");
            lines.Add("player-connection-multicast=0");
            lines.Add("player-connection-listen-address=127.0.0.1");
            File.WriteAllLines(boot, lines);
        }
    }
}
