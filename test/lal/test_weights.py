"""The inside of a model: small files are written here in the format of GGUF, and read as those of real models are."""
from __future__ import annotations

from pathlib import Path
import random
import struct
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from lal import door, engine, weights  # noqa: E402
from lal.here import Trouble  # noqa: E402


def text(words):
    raw = words.encode()
    return struct.pack("<Q", len(raw)) + raw


def model(tensors, even=32):
    """A file with these tensors: (name, shape, type, bytes). Its head also has a list of words and one of numbers, which have to be passed over."""
    keys = [text("general.alignment") + struct.pack("<II", 4, even), text("general.name") + struct.pack("<I", 8) + text("tiny"),
            text("tokens") + struct.pack("<IIQ", 9, 8, 3) + text("a") + text("bc") + text("ñ"), text("scores") + struct.pack("<IIQ3f", 9, 6, 3, 1, 2, 3),
            text("yes") + struct.pack("<IB", 7, 1)]
    head, body = b"GGUF" + struct.pack("<IQQ", 3, len(tensors), len(keys)) + b"".join(keys), b""
    for name, shape, kind, data in tensors:
        body += bytes(-len(body) % even)
        head += text(name) + struct.pack(f"<I{len(shape)}QIQ", len(shape), *shape, kind, len(body))
        body += data
    return head + bytes(-len(head) % even) + body


def written(tensors, **more):
    folder = tempfile.TemporaryDirectory()
    path = Path(folder.name) / "model"
    path.write_bytes(model(tensors, **more))
    return folder, path


def flat(value, many=512):
    return struct.pack(f"<{many}f", *[value] * many)


class Formats(unittest.TestCase):
    def close(self, kind, piece, expected):
        each, wide, read = weights.READS[kind]
        self.assertEqual(len(piece), wide)
        got = list(read(piece))
        self.assertEqual(each, 256 if kind > 11 and kind < 15 else 32)
        for a, b in zip(sorted(got), sorted(expected), strict=len(got) == len(expected)):
            self.assertAlmostEqual(a, b, places=4)

    def test_plain_ones(self):
        numbers = [i / 8 - 2 for i in range(32)]
        self.close(0, struct.pack("<32f", *numbers), numbers)
        self.close(1, struct.pack("<32e", *numbers), numbers)
        self.close(30, b"".join(struct.pack("<f", n)[2:] for n in numbers), numbers)

    def test_eight_and_four_bits(self):
        numbers = [random.Random(1).randint(-127, 127) for _ in range(32)]
        self.close(8, struct.pack("<e32b", .5, *numbers), [.5 * n for n in numbers])
        halves = [(i % 16, 15 - i % 16) for i in range(16)]
        self.close(2, struct.pack("<e", .25) + bytes(a | b << 4 for a, b in halves), [.25 * (n - 8) for pair in halves for n in pair])

    def test_scales_are_unpacked_as_in_llama_cpp(self):
        for seed in range(50):
            q = random.Random(seed).randbytes(12)
            strong, least = [], []                                  # as make_qkx packs them: six bits each, the upper two of 4 to 7 in the first eight bytes
            for j in range(8):
                strong.append(q[j] & 63 if j < 4 else (q[j + 4] & 15) + (q[j - 4] // 64) * 16)
                least.append(q[j + 4] & 63 if j < 4 else q[j + 4] // 16 + (q[j] // 64) * 16)
            self.assertEqual([weights._scales(q, j) for j in range(8)], list(zip(strong, least)))

    def test_blocks_of_256(self):
        scales = bytes([2, 2, 2, 2, 1, 1, 1, 1, 0x12, 0x12, 0x12, 0x12])          # each of the eight parts: strength 2, lowest value 1
        head = struct.pack("<ee", .5, 1.0) + scales
        each, _, read = weights.READS[12]
        self.assertEqual(set(read(head + bytes([0x33] * 128))), {.5 * 2 * 3 - 1})
        _, _, read = weights.READS[13]
        self.assertEqual(set(read(head + bytes([0xff] * 32) + bytes([0x33] * 128))), {.5 * 2 * 19 - 1})
        self.assertEqual(set(read(head + bytes(32) + bytes([0x33] * 128))), {.5 * 2 * 3 - 1})
        _, _, read = weights.READS[14]
        self.assertEqual(set(read(bytes([0x11] * 128) + bytes([0xff] * 64) + bytes([3] * 16) + struct.pack("<e", .5))), {.5 * 3 * (1 + 48 - 32)})


class Tower(unittest.TestCase):
    def test_layers_parts_and_strength(self):
        folder, path = written([("token_embd.weight", (64, 8), 0, flat(1)), ("output_norm.weight", (512,), 0, flat(9)),
                                *[(f"blk.{i}.{part}.weight", (64, 8), 0, flat(strong)) for i in range(12) for part, strong in (("attn_q", 1), ("ffn_up", 1 if i else 2))],
                                ("v.blk.0.attn_q.weight", (64, 8), 0, flat(.5)), ("v.blk.0.ffn_up.weight", (64, 8), 0, flat(.5))])
        with folder:
            told = weights.tower(path)
        self.assertEqual((told["layers"], told["weights"], told["block"]), (12, 512 * 28, 64))
        names = [name for name, _ in told["rows"]]
        self.assertEqual(names, ["Vocabulary", *[f"Layer {i}" for i in range(1, 13)], "Vision layer 1"])           # 10 comes after 9, not after 1
        rows = dict(told["rows"])
        self.assertEqual(rows["Layer 2"], [["attention", 1.0]] * 8 + [["feed-forward", 1.0]] * 8)
        self.assertEqual(rows["Layer 1"][-1], ["feed-forward", 2.0])
        self.assertEqual({tuple(one) for one in rows["Vision layer 1"]}, {("vision", .5)})

    def test_an_unknown_format_is_told_as_unknown(self):
        folder, path = written([("blk.0.attn_q.weight", (64, 8), 39, bytes(512)), ("blk.0.ffn_up.weight", (64, 8), 0, flat(1))])
        with folder:
            rows = dict(weights.tower(path)["rows"])
        self.assertEqual({strong for part, strong in rows["Layer 1"] if part == "attention"}, {0})

    def test_what_is_no_model_is_said_plainly(self):
        with tempfile.TemporaryDirectory() as folder:
            for name, data in (("empty", b""), ("other", b"PK\3\4" + bytes(64)), ("cut", model([("blk.0.attn_q.weight", (64, 8), 0, flat(1))])[:120])):
                path = Path(folder) / name
                path.write_bytes(data)
                with self.subTest(name), self.assertRaisesRegex(Trouble, "cannot be read"):
                    weights.of(path)

    def test_it_is_read_once_and_only_read(self):
        folder, path = written([("blk.0.attn_q.weight", (64, 8), 0, flat(1))])
        with folder:
            before = path.read_bytes()
            first = weights.of(path)
            with mock.patch.object(weights, "tower", side_effect=AssertionError):
                self.assertIs(weights.of(path), first)
            self.assertEqual(path.read_bytes(), before)

    def test_the_door_asks_ollama_where_the_file_is(self):
        folder, path = written([("blk.0.attn_q.weight", (64, 8), 0, flat(1))])
        with folder:
            for line, right in ((f"# made by Ollama\nFROM {path}\nTEMPLATE x", True), (f'FROM "{path}"', True), ("FROM qwen3:4b", False), ("", False)):
                with self.subTest(line), mock.patch.object(engine, "_ask", return_value=(200, {"modelfile": line})):
                    if right:
                        self.assertEqual(door.ask("weights", "tiny")["layers"], 1)
                    else:
                        with self.assertRaisesRegex(Trouble, "cannot be read"):
                            door.ask("weights", "tiny")


if __name__ == "__main__":
    unittest.main()
