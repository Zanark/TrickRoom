using System.Net;
using System.Net.Sockets;
using System.Text.Json;
using TrickRoom.Bridge;

static class Program
{
    static int checks;
    static void Check(bool value, string message)
    {
        checks++;
        if (!value) throw new Exception(message);
    }
    static void Reject(Action action)
    {
        bool rejected = false;
        try { action(); } catch (InvalidDataException) { rejected = true; }
        Check(rejected, "Malformed or obsolete input was accepted.");
    }
    static byte[] Changed(byte[] data, int offset, byte[] replacement)
    {
        var copy = (byte[])data.Clone();
        Array.Copy(replacement, 0, copy, offset, replacement.Length);
        return copy;
    }
    static byte[] ReadExact(NetworkStream stream, int count)
    {
        var bytes = new byte[count];
        stream.ReadExactly(bytes);
        return bytes;
    }
    static void Send(NetworkStream stream, byte[] payload)
    {
        stream.Write(BitConverter.GetBytes(payload.Length));
        // Fragment deliberately to exercise the real client's read-exact path.
        stream.Write(payload.AsSpan(0, 7));
        stream.Write(payload.AsSpan(7));
    }
    static bool Until(Func<bool> predicate, double seconds = 3)
    {
        double deadline = PoseClient.Now + seconds;
        while (PoseClient.Now < deadline)
        {
            if (predicate()) return true;
            Thread.Sleep(5);
        }
        return false;
    }
    static void Protocol(byte[] payload, JsonElement fixture)
    {
        var p = PoseProtocol.Decode(payload);
        Check(p.Rig == fixture.GetProperty("rig").GetString(), "Python/C# digest mismatch.");
        Check(p.Rotations.Length == 21 && p.Morphs.Length == 12 && p.FaceValid && p.Valid.All(v => v),
            "Python/C# layout or validity mismatch.");
        Check(p.Request == 42 && p.SourceTime == 1.25 && p.SourceKind == 1, "Python/C# timing mismatch.");
        Check(Math.Abs(p.SourceAge - .025) < 1e-6 && p.ProcessingMs == .25, "Timing layout mismatch.");
        for (int i = 0; i < payload.Length; i++)
        {
            int length = i;
            Reject(() => PoseProtocol.Decode(payload.Take(length).ToArray()));
        }
        Reject(() => PoseProtocol.Decode(new byte[PoseProtocol.MaxPacket + 1]));
        var mutations = new (int, byte[])[] {
            (0, new byte[4]), (4, BitConverter.GetBytes((ushort)2)),
            (6, BitConverter.GetBytes((ushort)255)), (8, new byte[16]), (24, new byte[32]),
            (60, new byte[8]), (84, BitConverter.GetBytes(double.NaN)),
            (92, BitConverter.GetBytes(-1f)), (96, BitConverter.GetBytes(float.PositiveInfinity)),
            (100, BitConverter.GetBytes((ushort)257)), (104, BitConverter.GetBytes(float.NaN)),
            (104, new byte[16]), (120, new byte[] { 2 }),
            (payload.Length - 4, BitConverter.GetBytes(2f)), (6, BitConverter.GetBytes((ushort)1))
        };
        foreach (var (offset, value) in mutations)
            Reject(() => PoseProtocol.Decode(Changed(payload, offset, value)));
        var document = JsonDocument.Parse(File.ReadAllText(Path.Combine(AppContext.BaseDirectory, "TrickRoomSampleRig.json"))).RootElement;
        string definition = document.GetProperty("definition").GetString();
        Check(PoseProtocol.VerifyDefinition(definition, p.Rig), "Manifest digest rejected.");
        Check(!PoseProtocol.VerifyDefinition(definition + " ", p.Rig), "Changed contract accepted.");
        var request = PoseProtocol.Request(42);
        Check(request.Length == 12 && BitConverter.ToUInt64(request, 4) == 42 && request[0] == 84,
            "Python/C# request mismatch.");
        foreach (double rtt in new[] { -.1, .201, double.NaN, double.PositiveInfinity })
            Reject(() => new SequenceGate().Accept(p, 42, rtt));
        Reject(() => new SequenceGate().Accept(p, 41, .01));
        foreach (Action<PosePacket> change in new Action<PosePacket>[] {
            a => a.Sequence = 1, a => a.Session = new string('a',32),
            a => a.Rig = new string('b',64), a => a.SampleSequence = 0,
            a => a.SourceTime = 0, a => a.SourceKind = 2,
            a => a.Rotations = a.Rotations.Take(20).ToArray()
        })
        {
            var gate = new SequenceGate();
            gate.Accept(p, 42, .01);
            var next = PoseProtocol.Decode(payload);
            next.Sequence++;
            change(next);
            Reject(() => gate.Accept(next, 42, .01));
        }
        var generation = new SequenceGate();
        generation.Accept(p, 42, .01);
        var reset = PoseProtocol.Decode(payload);
        reset.Sequence = 2; reset.Generation = 1; reset.SourceTime = 0; reset.SampleSequence = 1;
        generation.Accept(reset, 42, .01);
        var obsolete = PoseProtocol.Decode(payload); obsolete.Sequence = 3;
        Reject(() => generation.Accept(obsolete, 42, .01));
        Check(Math.Abs(PoseProtocol.UsefulAge(p, .02, 100000, 100000.1) - .145) < 1e-6,
            "Unrelated source clock affected age.");
        Console.WriteLine($"Portable protocol assertions: {checks} passed (real Core sources, no Unity stubs).");
    }

    static void ConnectionIncarnations(byte[] fixture)
    {
        var listener = new TcpListener(IPAddress.Loopback, 0);
        listener.Start(1);
        int port = ((IPEndPoint)listener.LocalEndpoint).Port;
        using var cancel = new CancellationTokenSource(TimeSpan.FromSeconds(5));
        var server = Task.Run(async () => {
            using (var peer = await listener.AcceptTcpClientAsync(cancel.Token))
            {
                peer.ReceiveTimeout = 1000;
                var stream = peer.GetStream();
                var query = ReadExact(stream, 12);
                var response = Changed(fixture, 68, query[4..12]);
                Send(stream, response);
                query = ReadExact(stream, 12);
                Send(stream, Changed(response, 68, query[4..12])); // same sequence -> reject/disconnect
            }
            using (var peer = await listener.AcceptTcpClientAsync(cancel.Token))
            {
                peer.ReceiveTimeout = 1000;
                var stream = peer.GetStream();
                var query = ReadExact(stream, 12);
                var response = Changed(Changed(fixture, 68, query[4..12]), 8, Enumerable.Repeat((byte)0xab, 16).ToArray());
                Send(stream, response); // new incarnation with sequence reset is legal here
                ReadExact(stream, 12);
                await Task.Delay(350, cancel.Token); // complete request deadline clears old mailbox
            }
        });
        try
        {
            using var client = new PoseClient(port);
            Check(Until(() => client.Latest?.Packet.Session == string.Concat(Enumerable.Repeat("ab", 16))),
                "Client did not accept new-connection incarnation.");
            Check(Until(() => client.Latest == null && client.Rejected >= 2),
                "Deadline/reorder failed to clear old mailbox.");
            server.GetAwaiter().GetResult();
            Check(client.Accepted == 2, "Unexpected accepted backlog.");
        }
        finally { listener.Stop(); }
        Console.WriteLine("Real loopback client: fragmentation, reorder, session restart, timeout and shutdown passed.");
    }

    static double Percentile(List<double> values, double fraction)
    {
        values.Sort();
        return values[(int)Math.Min(values.Count - 1, Math.Ceiling((values.Count - 1) * fraction))];
    }
    static void Consume(int port, double seconds, string output)
    {
        if (!double.IsFinite(seconds) || seconds <= 0 || seconds > 120)
            throw new ArgumentOutOfRangeException(nameof(seconds), "Use a bounded 0..120 second check.");
        var rtts = new List<double>();
        var ages = new List<double>();
        var processing = new List<double>();
        int count = 0;
        ulong previous = 0;
        string session = null;
        long accepted, rejected;
        using (var client = new PoseClient(port))
        {
            double deadline = PoseClient.Now + seconds;
            while (PoseClient.Now < deadline)
            {
                var snapshot = client.Latest;
                if (snapshot != null && (snapshot.Packet.Sequence != previous || snapshot.Packet.Session != session))
                {
                    var p = snapshot.Packet;
                    Check(p.SourceKind == 1 && p.Valid.Any(v => v), "Consumer qualification is synthetic-only.");
                    Check(snapshot.Age(PoseClient.Now) <= PoseProtocol.StaleSeconds, "Stale synthetic data.");
                    previous = p.Sequence; session = p.Session; count++;
                    if (rtts.Count < 4096)
                    {
                        rtts.Add(snapshot.RoundTrip * 1000);
                        ages.Add(snapshot.Age(PoseClient.Now) * 1000);
                        processing.Add(p.ProcessingMs);
                    }
                }
                Thread.Sleep(2);
            }
            accepted = client.Accepted; rejected = client.Rejected;
        }
        Check(count > 5, "Not enough actual CLI snapshots received.");
        var report = new {
            mode = "synthetic-python-cli-to-real-csharp-core", snapshots = count, accepted, rejected,
            request_rtt_ms_p50 = Percentile(rtts, .5), request_rtt_ms_p95 = Percentile(rtts, .95),
            local_decode_age_bound_ms_p95 = Percentile(ages, .95),
            producer_pose_ms_p95 = Percentile(processing, .95),
            shutdown_complete = true, native_unity_qualified = false,
            sensor_latency_measured = false, pose_samples_saved = false, raw_pixels_saved = false
        };
        string json = JsonSerializer.Serialize(report, new JsonSerializerOptions { WriteIndented = true });
        using (var file = new FileStream(output, FileMode.CreateNew, FileAccess.Write))
        using (var writer = new StreamWriter(file)) writer.WriteLine(json);
        Console.WriteLine(json);
    }
    static int Main(string[] args)
    {
        try
        {
            if (args.Length == 4 && args[0] == "--consume")
                Consume(int.Parse(args[1]), double.Parse(args[2], System.Globalization.CultureInfo.InvariantCulture), args[3]);
            else
            {
                var fixture = JsonDocument.Parse(File.ReadAllText(Path.Combine(AppContext.BaseDirectory, "synthetic-pose.json"))).RootElement;
                var payload = Convert.FromBase64String(fixture.GetProperty("payloadBase64").GetString());
                Protocol(payload, fixture);
                PoseClientLifecycleTests.Run(Check);
                ConnectionIncarnations(payload);
                Console.WriteLine($"PASS: {checks} portable assertions. Unity-dependent runtime/visual tests NOT run.");
            }
            return 0;
        }
        catch (Exception error) { Console.Error.WriteLine(error); return 1; }
    }
}
