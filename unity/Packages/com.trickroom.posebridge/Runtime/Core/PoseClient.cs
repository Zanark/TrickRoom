using System;
using System.Diagnostics;
using System.IO;
using System.Net;
using System.Net.Sockets;
using System.Threading;

namespace TrickRoom.Bridge
{
    public sealed class PoseSnapshot
    {
        public readonly PosePacket Packet;
        public readonly double ReceivedAt, RoundTrip;
        public PoseSnapshot(PosePacket packet, double receivedAt, double roundTrip)
        { Packet = packet; ReceivedAt = receivedAt; RoundTrip = roundTrip; }
        public double Age(double now) => PoseProtocol.UsefulAge(Packet, RoundTrip, ReceivedAt, now);
    }

    // Only this worker touches sockets. Exactly one request and one latest mailbox, no playback queue.
    public sealed class PoseClient : IDisposable
    {
        static readonly Stopwatch Clock = Stopwatch.StartNew();
        public static double Now => Clock.Elapsed.TotalSeconds;
        readonly object sync = new object();
        readonly ManualResetEventSlim stop = new ManualResetEventSlim();
        readonly int port;
        readonly Thread worker;
        PoseSnapshot latest;
        string status = "DISCONNECTED";
        long accepted, rejected;
        public PoseSnapshot Latest { get { lock (sync) return latest; } }
        public string Status { get { lock (sync) return status; } }
        public long Accepted => Interlocked.Read(ref accepted);
        public long Rejected => Interlocked.Read(ref rejected);

        public PoseClient(int port)
        {
            if (port < 1 || port > 65535) throw new ArgumentOutOfRangeException(nameof(port));
            this.port = port;
            worker = new Thread(Run) { IsBackground = true, Name = "TrickRoom loopback pose" };
            worker.Start();
        }

        static byte[] ReadExact(NetworkStream stream, int count, double deadline)
        {
            var buffer = new byte[count];
            int offset = 0;
            while (offset < count)
            {
                double remaining = deadline - Now;
                if (remaining <= 0) throw new IOException("Snapshot deadline expired.");
                stream.ReadTimeout = Math.Max(1, (int)Math.Ceiling(remaining * 1000));
                int n = stream.Read(buffer, offset, count - offset);
                if (n == 0) throw new EndOfStreamException();
                offset += n;
            }
            return buffer;
        }

        void Run()
        {
            while (!stop.IsSet)
            {
                try
                {
                    using (var client = new TcpClient(AddressFamily.InterNetwork))
                    {
                        lock (sync) status = "CONNECTING (LOOPBACK)";
                        if (stop.IsSet) break;
                        var pending = client.BeginConnect(IPAddress.Loopback, port, null, null);
                        using (pending.AsyncWaitHandle)
                        {
                            if (!pending.AsyncWaitHandle.WaitOne(150)) throw new IOException("Connect deadline.");
                            if (stop.IsSet) break;
                            client.EndConnect(pending);
                        }
                        client.NoDelay = true;
                        var stream = client.GetStream();
                        stream.WriteTimeout = 100;
                        var gate = new SequenceGate();
                        ulong request = 0;
                        while (!stop.IsSet)
                        {
                            double sent = Now;
                            byte[] query = PoseProtocol.Request(++request);
                            stream.Write(query, 0, query.Length);
                            byte[] prefix = ReadExact(stream, 4, sent + PoseProtocol.MaxRoundTrip);
                            uint length = (uint)(prefix[0] | prefix[1] << 8 | prefix[2] << 16 | prefix[3] << 24);
                            if (length < PoseProtocol.HeaderSize || length > PoseProtocol.MaxPacket)
                                throw new InvalidDataException("Snapshot length rejected.");
                            var packet = PoseProtocol.Decode(ReadExact(stream, (int)length, sent + PoseProtocol.MaxRoundTrip));
                            double received = Now, roundTrip = received - sent;
                            gate.Accept(packet, request, roundTrip);
                            lock (sync) { latest = new PoseSnapshot(packet, received, roundTrip); status = "CONNECTED"; }
                            Interlocked.Increment(ref accepted);
                            stop.Wait(1);
                        }
                    }
                }
                catch (Exception error) when (error is IOException || error is InvalidDataException
                    || error is SocketException || error is ObjectDisposedException)
                {
                    if (!stop.IsSet) Interlocked.Increment(ref rejected);
                }
                finally
                {
                    lock (sync) { latest = null; status = "DISCONNECTED / UNAVAILABLE"; }
                }
                stop.Wait(250);
            }
        }

        public void Dispose()
        {
            stop.Set();
            // Closing TcpClient here races Mono's EndConnect; the worker's I/O is already bounded.
            if (!worker.Join(1000)) throw new IOException("Pose worker did not stop within its deadline.");
            stop.Dispose();
        }
    }
}
