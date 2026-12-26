"""What a model looks like inside: its layers, and how strong the weights in them are. Read from the model's own file (GGUF), which stays as it is.

The window draws it as a landscape: a row of blocks for each layer, and each block is as high as the weights in it are strong on average (root mean
square). That is taken from samples, because a whole file would take minutes. The formats are those of ggml-quants.c in llama.cpp."""
from __future__ import annotations

from math import prod, sqrt
import mmap
import re
import struct

from .here import Trouble

DEEP = 16                       # blocks in a row, so that each stands for a sixteenth of a usual layer
MOST = 8                        # rows for the vocabulary
SAMPLES = 10                    # places in the file that one block is judged by
SIZES = {0: 4, 1: 2, 2: 1, 3: 1, 4: 4, 5: 4, 6: 4, 7: 1, 10: 8, 11: 8, 12: 8}       # bytes of a plain value in the head of the file
TEXT, LIST = 8, 9
PARTS = ((r"^(?:v|mm|a)\.", "vision"),
         (r"^blk\.\d+\.attn", "attention"), (r"^blk\.\d+\.ffn", "feed-forward"), (r"^(?:token_embd|output|per_layer)", "vocabulary"))
ORDER = ("attention", "feed-forward", "other", "vocabulary", "vision")
SEEN = {}                       # {(path, size, time of the last change): what tower() found}


def head(data):
    """(tensors as (name, shape, type, where it begins), the place at which they begin) from the head of a file."""
    if data[:4] != b"GGUF" or struct.unpack_from("<I", data, 4)[0] not in (2, 3):
        raise ValueError("no GGUF")
    tensors, keys = struct.unpack_from("<QQ", data, 8)
    at, even = 24, 32

    def text():
        nonlocal at
        long = struct.unpack_from("<Q", data, at)[0]
        at += 8 + long
        return data[at - long:at].decode("utf-8", "replace")

    def skip(kind):
        nonlocal at
        if kind == TEXT:
            at += 8 + struct.unpack_from("<Q", data, at)[0]
        elif kind == LIST:
            inner, count = struct.unpack_from("<IQ", data, at)
            at += 12
            if inner in SIZES:
                at += SIZES[inner] * count
            else:
                for _ in range(count):
                    skip(inner)
        else:
            at += SIZES[kind]
    for _ in range(keys):
        name, kind = text(), struct.unpack_from("<I", data, at)[0]
        at += 4
        if name == "general.alignment" and kind == 4:
            even = struct.unpack_from("<I", data, at)[0]
        skip(kind)
    found = []
    for _ in range(tensors):
        name, many = text(), struct.unpack_from("<I", data, at)[0]
        shape = struct.unpack_from(f"<{many}Q", data, at + 4)
        kind, begins = struct.unpack_from("<IQ", data, at + 4 + 8 * many)
        at += 16 + 8 * many
        found.append((name, shape, kind, begins))
    return found, -(-at // even) * even


# The formats: (weights in one piece, bytes of it, what reads some of its weights) ----------------------------------------------

def _half(piece, at):
    return struct.unpack_from("<e", piece, at)[0]


def _scales(q, j):
    """The strength and the lowest value of the 32 weights number j, packed into six bits each."""
    if j < 4:
        return q[j] & 63, q[j + 4] & 63
    return q[j + 4] & 15 | q[j - 4] >> 6 << 4, q[j + 4] >> 4 | q[j] >> 6 << 4


def _q4_k(piece):
    d, low = _half(piece, 0), _half(piece, 2)
    for j in (0, 4):
        scale, least = _scales(piece[4:16], j)
        for q in piece[16 + 16 * j:48 + 16 * j]:
            yield d * scale * (q & 15) - low * least


def _q5_k(piece):
    d, low = _half(piece, 0), _half(piece, 2)
    for j in (0, 4):
        scale, least = _scales(piece[4:16], j)
        for q, high in zip(piece[48 + 16 * j:80 + 16 * j], piece[16:48]):
            yield d * scale * (q & 15 | (high >> j & 1) << 4) - low * least


def _q6_k(piece):
    d, scales = _half(piece, 208), struct.unpack_from("16b", piece, 192)
    for n in (0, 1):
        for i in range(32):
            yield d * scales[8 * n + i // 16] * ((piece[64 * n + i] & 15 | (piece[128 + 32 * n + i] & 3) << 4) - 32)


def _q4_0(piece):
    d = _half(piece, 0)
    return (d * ((q >> move & 15) - 8) for q in piece[2:18] for move in (0, 4))


def _q8_0(piece):
    d = _half(piece, 0)
    return (d * q for q in struct.unpack_from("32b", piece, 2))


READS = {0: (32, 128, lambda piece: struct.unpack("<32f", piece)), 1: (32, 64, lambda piece: struct.unpack("<32e", piece)),
         2: (32, 18, _q4_0), 8: (32, 34, _q8_0),
         12: (256, 144, _q4_k), 13: (256, 176, _q5_k), 14: (256, 210, _q6_k),
         30: (32, 64, lambda piece: struct.unpack("<32f", b"".join(b"\0\0" + piece[i:i + 2] for i in range(0, 64, 2))))}


def _strong(data, tensors, first, last):
    """How strong the weights number `first` to `last` of these tensors are, or 0 when nobody here can read their format."""
    total = count = 0
    for sample in range(SAMPLES):
        place = first + (last - first) * (sample + .5) / SAMPLES
        begins, many, kind = tensors[-1]
        for begins, many, kind in tensors:              # noqa: B007 the one that the place is in
            if place < many:
                break
            place -= many
        if kind in READS:
            each, wide, read = READS[kind]
            at = begins + min(int(place) // each, many // each - 1) * wide
            piece = data[at:at + wide]
            if len(piece) == wide:
                for weight in read(piece):
                    total, count = total + weight * weight, count + 1
    return sqrt(total / count) if count else 0


def tower(path):
    """{"weights", "layers", "block": weights in one block, "rows": [[name, [[part, strength], …]], …]}. 1 is the middle strength of the model."""
    with open(path, "rb") as file, mmap.mmap(file.fileno(), 0, access=mmap.ACCESS_READ) as data:
        found, start = head(data)
        groups, whole = {}, 0
        for name, shape, kind, begins in found:
            many = prod(shape)
            whole += many
            if len(shape) > 1 and many >= 256:
                layer = re.match(r"(v\.)?\w*?blk\.(\d+)\.", name)
                part = next((part for words, part in PARTS if re.search(words, name)), "other")
                side = (2 if part == "vision" else 1) if layer else 3 if part in ("vision", "other") else 0
                place = side, int(layer[2]) if layer else 0
                groups.setdefault(place, {}).setdefault(part, []).append((start + begins, many, kind))
        sizes = sorted(sum(size for tensors in parts.values() for _, size, _ in tensors) for (side, _), parts in groups.items() if side == 1)
        if not sizes:
            raise ValueError("no layers")
        block = sizes[len(sizes) // 2] / DEEP
        rows = []
        for (side, number), parts in sorted(groups.items()):
            bars = []
            for part, tensors in sorted(parts.items(), key=lambda one: ORDER.index(one[0])):
                many = sum(size for _, size, _ in tensors)
                count = min(max(1, round(many / block)), DEEP * MOST) if side < 3 or many > block / 2 else 0
                bars += [[part, _strong(data, tensors, many * i / count, many * (i + 1) / count)] for i in range(count)]
            if bars:
                rows.append([("Vocabulary", f"Layer {number + 1}", f"Vision layer {number + 1}", "Other parts")[side], bars])
    usual = sorted(strength for _, bars in rows for _, strength in bars if strength)
    middle = usual[len(usual) // 2] if usual else 1
    for _, bars in rows:
        for bar in bars:
            bar[1] = round(min(bar[1] / middle, 3), 2)
    return {"weights": whole, "layers": len(sizes), "block": round(block), "rows": rows}


def of(path):
    """The same, kept as long as the file does not change."""
    try:
        about = path.stat()
        key = str(path), about.st_size, about.st_mtime_ns
        if key not in SEEN:
            SEEN[key] = tower(path)
        return SEEN[key]
    except (OSError, ValueError, KeyError, struct.error) as error:
        raise Trouble("The inside of this model cannot be read.") from error
