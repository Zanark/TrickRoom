using System;
using System.Diagnostics;
using System.Net;
using System.Net.Sockets;
using System.Threading;
using System.Threading.Tasks;
using TrickRoom.Bridge;

static class PoseClientLifecycleTests
{
    public const int ConnectIterations = 1000;

    public static void Run(Action<bool, string> check)
    {
        ConnectShutdown(check);
        ResponseShutdown(check, false);
        ResponseShutdown(check, true);
    }

    static void ConnectShutdown(Action<bool, string> check)
    {
        var listener = new TcpListener(IPAddress.Loopback, 0);
        listener.Start(16);
        int port = ((IPEndPoint)listener.LocalEndpoint).Port;
        using (var done = new ManualResetEventSlim())
        {
            var accept = Task.Run(() =>
            {
                while (!done.IsSet)
                {
                    if (listener.Pending())
                    {
                        using (listener.AcceptTcpClient()) { }
                    }
                    else Thread.Yield();
                }
            });
            bool entered = true, cleared = true;
            double longestStop = 0;
            try
            {
                double deadline = PoseClient.Now + 30;
                for (int i = 0; i < ConnectIterations; i++)
                {
                    if (PoseClient.Now > deadline)
                        throw new TimeoutException("Connect/shutdown stress budget exceeded.");
                    var client = new PoseClient(port);
                    try
                    {
                        entered &= SpinWait.SpinUntil(() => client.Status != "DISCONNECTED", 1000);
                        Thread.SpinWait((i % 32) * 50);
                    }
                    finally
                    {
                        var timer = Stopwatch.StartNew();
                        client.Dispose();
                        longestStop = Math.Max(longestStop, timer.Elapsed.TotalSeconds);
                    }
                    cleared &= client.Latest == null && client.Status.StartsWith("DISCONNECTED");
                }
            }
            finally
            {
                done.Set();
                try { accept.GetAwaiter().GetResult(); }
                finally { listener.Stop(); }
            }
            check(entered, "A connect worker did not start within the test budget.");
            check(cleared, "Connect shutdown retained a mailbox or connecting status.");
            check(longestStop < 1, "Connect shutdown exceeded the existing one-second deadline.");
        }
        Console.WriteLine($"Connect/shutdown stress: {ConnectIterations} owned loopback clients passed.");
    }

    static void ResponseShutdown(Action<bool, string> check, bool fragmented)
    {
        var listener = new TcpListener(IPAddress.Loopback, 0);
        listener.Start(1);
        int port = ((IPEndPoint)listener.LocalEndpoint).Port;
        using (var received = new ManualResetEventSlim())
        using (var release = new ManualResetEventSlim())
        {
            var server = Task.Run(() =>
            {
                using (var peer = listener.AcceptTcpClient())
                {
                    peer.ReceiveTimeout = 1000;
                    var stream = peer.GetStream();
                    var query = new byte[12];
                    int offset = 0;
                    while (offset < query.Length)
                    {
                        int count = stream.Read(query, offset, query.Length - offset);
                        if (count == 0) throw new Exception("Request ended before shutdown fixture.");
                        offset += count;
                    }
                    if (fragmented) stream.WriteByte(104);
                    received.Set();
                    if (!release.Wait(2000)) throw new TimeoutException("Response fixture was not released.");
                }
            });
            var client = new PoseClient(port);
            try
            {
                bool requested = received.Wait(2000);
                var timer = Stopwatch.StartNew();
                client.Dispose();
                check(requested, "Client never requested the held response.");
                check(timer.Elapsed.TotalSeconds < 1, "Response shutdown exceeded its deadline.");
                check(client.Latest == null && client.Accepted == 0,
                    "Incomplete response became an accepted snapshot.");
            }
            finally
            {
                release.Set();
                try { server.GetAwaiter().GetResult(); }
                finally { listener.Stop(); }
            }
        }
        Console.WriteLine($"Shutdown with {(fragmented ? "partial" : "absent")} response passed.");
    }
}
