using System;
using System.IO;
using System.Security.Cryptography;
using System.Text;

namespace TrickRoom.Bridge
{
    public sealed class PosePacket
    {
        public string Session, Rig;
        public uint Generation;
        public ulong Sequence, Request, SampleSequence;
        public double SourceTime;
        public float SourceAge, ProcessingMs;
        public int SourceKind;
        public bool FaceValid;
        public float[][] Rotations;
        public bool[] Valid;
        public float[] Morphs;
    }

    public static class PoseProtocol
    {
        public const int HeaderSize = 104, MaxNodes = 256, MaxMorphs = 256;
        public const int MaxPacket = HeaderSize + 17 * MaxNodes + 4 * MaxMorphs;
        public const double StaleSeconds = .6, MaxRoundTrip = .2;

        static bool Finite(double value) => !double.IsNaN(value) && !double.IsInfinity(value);
        static string Hex(byte[] value) => BitConverter.ToString(value).Replace("-", "").ToLowerInvariant();
        static void Require(bool condition)
        {
            if (!condition) throw new InvalidDataException("Rejected TRP1 snapshot.");
        }

        public static byte[] Request(ulong nonce)
        {
            using (var stream = new MemoryStream())
            using (var writer = new BinaryWriter(stream))
            {
                writer.Write(new byte[] { 84, 82, 81, 49 });
                writer.Write(nonce);
                return stream.ToArray();
            }

        }

        public static bool VerifyDefinition(string definition, string rig)
        {
            if (definition == null || definition.Length > 262144) return false;
            using (var hash = SHA256.Create())
                return Hex(hash.ComputeHash(Encoding.UTF8.GetBytes(definition))) == rig;
        }

        public static PosePacket Decode(byte[] payload)
        {
            Require(payload != null && payload.Length >= HeaderSize && payload.Length <= MaxPacket);
            using (var reader = new BinaryReader(new MemoryStream(payload, false)))
            {
                Require(reader.ReadUInt32() == 0x31505254 && reader.ReadUInt16() == 1);
                int flags = reader.ReadUInt16();
                Require(flags == 1 || flags == 2 || flags == 3 || flags == 17 || flags == 18 || flags == 19);
                var p = new PosePacket {
                    Session = Hex(reader.ReadBytes(16)), Rig = Hex(reader.ReadBytes(32)),
                    Generation = reader.ReadUInt32(), Sequence = reader.ReadUInt64(),
                    Request = reader.ReadUInt64(), SampleSequence = reader.ReadUInt64(),
                    SourceTime = reader.ReadDouble(), SourceAge = reader.ReadSingle(),
                    ProcessingMs = reader.ReadSingle(), SourceKind = flags & 3, FaceValid = (flags & 16) != 0
                };
                int nodes = reader.ReadUInt16(), morphs = reader.ReadUInt16();
                Require(nodes >= 1 && nodes <= MaxNodes && morphs <= MaxMorphs
                    && payload.Length == HeaderSize + 17 * nodes + 4 * morphs
                    && p.Session != new string('0', 32) && p.Rig != new string('0', 64) && p.Sequence > 0
                    && Finite(p.SourceTime) && p.SourceTime >= 0
                    && Finite(p.SourceAge) && p.SourceAge >= 0
                    && Finite(p.ProcessingMs) && p.ProcessingMs >= 0);
                p.Rotations = new float[nodes][];
                p.Valid = new bool[nodes];
                for (int i = 0; i < nodes; i++)
                {
                    var q = new float[4];
                    double norm = 0;
                    for (int j = 0; j < 4; j++)
                    {
                        q[j] = reader.ReadSingle();
                        Require(Finite(q[j]));
                        norm += (double)q[j] * q[j];
                    }
                    int valid = reader.ReadByte();
                    Require(valid <= 1 && Math.Abs(norm - 1) <= .002);
                    p.Rotations[i] = q;
                    p.Valid[i] = valid == 1;
                }
                p.Morphs = new float[morphs];
                for (int i = 0; i < morphs; i++)
                {
                    float weight = reader.ReadSingle();
                    Require(Finite(weight) && weight >= 0 && weight <= 1 && (p.FaceValid || weight == 0));
                    p.Morphs[i] = weight;
                }
                return p;
            }
        }

        public static double UsefulAge(PosePacket p, double roundTrip, double receivedAt, double now)
            => p.SourceAge + roundTrip + Math.Max(0, now - receivedAt);
    }

    public sealed class SequenceGate
    {
        PosePacket previous;

        public void Accept(PosePacket p, ulong request, double roundTrip)
        {
            if (p.Request != request || double.IsNaN(roundTrip) || roundTrip < 0
                || roundTrip > PoseProtocol.MaxRoundTrip)
                throw new InvalidDataException("Obsolete response or round-trip budget exceeded.");
            var old = previous;
            if (old != null && (p.Session != old.Session || p.Rig != old.Rig
                || p.Rotations.Length != old.Rotations.Length || p.Morphs.Length != old.Morphs.Length
                || p.SourceKind != old.SourceKind || p.Sequence <= old.Sequence || p.Generation < old.Generation
                || (p.Generation == old.Generation && (p.SampleSequence < old.SampleSequence || p.SourceTime < old.SourceTime))))
                throw new InvalidDataException("Reordered pose, generation, contract or session.");
            previous = p;
        }
    }
}
