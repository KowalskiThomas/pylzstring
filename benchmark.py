#!/usr/bin/env python3
"""
pylzstring performance benchmark
Compares the original (slow) vs optimized (fast) BitString implementations
for append_value and read_bits, then runs an end-to-end timing via lzstr.
"""
import os
import time
import json
import sys

# ---------------------------------------------------------------------------
# Shared BitString base (everything except the two hot methods)
# ---------------------------------------------------------------------------

def _swap_bit_order(x: int, bitcount: int = 8):
    y = 0
    for i in range(bitcount):
        if (x & (1 << i)) != 0:
            y |= (1 << (bitcount - 1 - i))
    return y

class _BitStringBase:
    _BASE64 = { char: _swap_bit_order(index, 6) for (index, char) in enumerate("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/") }
    _URI_COMPONENT = { char: _swap_bit_order(index, 6) for (index, char) in enumerate("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+-") }
    _INV_BASE64 = { value: key for (key, value) in _BASE64.items() }
    _INV_URI_COMPONENT = { value: key for (key, value) in _URI_COMPONENT.items() }

    def __init__(self):
        self._bs = bytearray()
        self._bitlen = 0
        self._pos = 0

    @property
    def bit_len(self):
        return self._bitlen

    def seek(self, pos: int):
        self._pos = pos

    def _convpos(self, pos: int):
        (bytepos, bitpos) = divmod(pos, 8)
        bitpos = 7 - bitpos
        return (bytepos, bitpos)

    def set_bit(self, pos: int, value: int):
        (bytepos, bitpos) = self._convpos(pos)
        missing_chars = bytepos + 1 - len(self._bs)
        if missing_chars > 0:
            self._bs += bytes(missing_chars)
        if value == 0:
            self._bs[bytepos] &= ~(1 << bitpos)
        else:
            self._bs[bytepos] |= (1 << bitpos)
        self._bitlen = max(self._bitlen, pos + 1)

    def get_bit(self, pos: int):
        (bytepos, bitpos) = self._convpos(pos)
        if bytepos < len(self._bs):
            return (self._bs[bytepos] & (1 << bitpos)) != 0
        else:
            return False

    def append(self, bit: int):
        self.set_bit(self._bitlen, bit)

    def read_chars(self, count):
        result = bytearray(count)
        for i in range(count):
            result[i] = self.read_bits(8)
        return result

    @classmethod
    def from_bytes(cls, data: bytes):
        bs = cls()
        bs._bs = bytearray(data)
        bs._bitlen = len(data) * 8
        return bs

    def __bytes__(self):
        return bytes(self._bs)


# ---------------------------------------------------------------------------
# SLOW: original implementation (verbatim from BitString.py before patch)
# ---------------------------------------------------------------------------

class SlowBitString(_BitStringBase):
    def append_value(self, value: int, bitcount: int):
        for i in range(bitcount):
            if (1 << i) & value:
                self.append(1)
            else:
                self.append(0)

    def read_bits(self, count):
        result = 0
        for i in range(count):
            result |= self.get_bit(self._pos + i) << i
        self._pos += count
        return result


# ---------------------------------------------------------------------------
# FAST: optimized implementation
# ---------------------------------------------------------------------------

class FastBitString(_BitStringBase):
    def append_value(self, value: int, bitcount: int):
        start = self._bitlen
        end = start + bitcount
        needed_bytes = (end + 7) >> 3
        bs = self._bs
        if needed_bytes > len(bs):
            bs += bytes(needed_bytes - len(bs))
            self._bs = bs
        for i in range(bitcount):
            if (value >> i) & 1:
                p = start + i
                bs[p >> 3] |= 1 << (7 - (p & 7))
        self._bitlen = end

    def read_bits(self, count):
        pos = self._pos
        result = 0
        bs = self._bs
        for i in range(count):
            p = pos + i
            result |= ((bs[p >> 3] >> (7 - (p & 7))) & 1) << i
        self._pos = pos + count
        return result


# ---------------------------------------------------------------------------
# Benchmark helpers
# ---------------------------------------------------------------------------

MIN_SECS = 2.0   # run each test for at least this many seconds

def _build_token_stream(data: bytes):
    """
    Simulate LZ compression token sequence: returns list of (value, bitcount)
    tuples matching what append_value would receive for this input.
    This exercises the real bit-width growth as the dictionary expands.
    """
    cdict = {}
    dictsize = 3
    not_emitted_yet = set()
    tokens = []

    def token_bits():
        return max(2, (dictsize - 1).bit_length())

    pattern = b""
    for byte in data:
        substring = bytes([byte])
        if substring not in cdict:
            not_emitted_yet.add(substring)
            cdict[substring] = len(cdict) + 3

        combined = pattern + substring
        if combined in cdict:
            pattern = combined
        else:
            if pattern in not_emitted_yet:
                not_emitted_yet.remove(pattern)
                tokens.append((0, token_bits()))          # LiteralByte token
                tokens.append((pattern[0], 8))            # the byte
                dictsize += 2
            else:
                tokens.append((cdict[pattern], token_bits()))
                dictsize += 1
            cdict[combined] = len(cdict) + 3
            pattern = substring

    if pattern:
        if pattern in not_emitted_yet:
            tokens.append((0, token_bits()))
            tokens.append((pattern[0], 8))
            dictsize += 2
        else:
            tokens.append((cdict[pattern], token_bits()))
            dictsize += 1
    tokens.append((2, token_bits()))   # EndOfStream
    return tokens


def bench_append_value(cls, tokens, label):
    """Time append_value repeatedly for MIN_SECS seconds, return MB/s."""
    iters = 0
    start = time.perf_counter()
    while True:
        bs = cls()
        for value, bitcount in tokens:
            bs.append_value(value, bitcount)
        iters += 1
        elapsed = time.perf_counter() - start
        if elapsed >= MIN_SECS:
            break
    mb_per_sec = (iters * len(tokens) * 2) / elapsed / 1e6
    return mb_per_sec


def bench_read_bits(cls, tokens, label):
    """
    Build a bitstring once using FastBitString, then time read_bits
    repeatedly over the same data.
    """
    # Build the compressed byte payload using FastBitString (fast, correct)
    bs_fast = FastBitString()
    for value, bitcount in tokens:
        bs_fast.append_value(value, bitcount)
    raw = bytes(bs_fast)
    # Pre-compute the sequence of bitcounts to read
    bitcounts = [bc for _, bc in tokens]

    iters = 0
    start = time.perf_counter()
    while True:
        bs = cls.from_bytes(raw)
        bs.seek(0)
        for bc in bitcounts:
            bs.read_bits(bc)
        iters += 1
        elapsed = time.perf_counter() - start
        if elapsed >= MIN_SECS:
            break
    mb_per_sec = (iters * len(bitcounts) * 2) / elapsed / 1e6
    return mb_per_sec


def bench_endtoend(data: bytes):
    """End-to-end compress+decompress using the installed lzstr module."""
    from lzstr import LZStringCompressor, LZStringDecompressor

    # compress
    iters = 0
    start = time.perf_counter()
    while True:
        LZStringCompressor.compress_to_bytes(data)
        iters += 1
        if time.perf_counter() - start >= MIN_SECS:
            break
    compress_mb = (iters * len(data)) / (time.perf_counter() - start) / 1e6

    compressed = LZStringCompressor.compress_to_bytes(data)

    # decompress
    iters = 0
    start = time.perf_counter()
    while True:
        LZStringDecompressor.decompress_from_bytes(compressed)
        iters += 1
        if time.perf_counter() - start >= MIN_SECS:
            break
    decompress_mb = (iters * len(data)) / (time.perf_counter() - start) / 1e6

    return compress_mb, decompress_mb


# ---------------------------------------------------------------------------
# Datasets
# ---------------------------------------------------------------------------

LOREM = (
    b"Lorem ipsum dolor sit amet, consectetur adipiscing elit. "
    b"Sed do eiusmod tempor incididunt ut labore et dolore magna aliqua. "
    b"Ut enim ad minim veniam, quis nostrud exercitation ullamco laboris. "
) * 400

RANDOM = os.urandom(65536)

_json_entry = json.dumps({"id": 1, "name": "Alice", "score": 42.5, "active": True}).encode()
JSON_LIKE = (_json_entry * (65536 // len(_json_entry) + 1))[:65536]

DATASETS = [
    ("Repetitive text (64 KB)", LOREM[:65536]),
    ("Random bytes    (64 KB)", RANDOM),
    ("JSON-like data  (64 KB)", JSON_LIKE),
]


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def fmt(mb):
    return f"{mb:6.2f} MB/s"

def speedup(fast, slow):
    if slow == 0:
        return "n/a"
    return f"{fast/slow:.2f}x"

def main():
    print("=" * 62)
    print("  pylzstring BitString Performance Benchmark")
    print("=" * 62)

    for name, data in DATASETS:
        print(f"\nDataset: {name}")
        tokens = _build_token_stream(data)
        print(f"  Token stream length: {len(tokens):,}")

        slow_av = bench_append_value(SlowBitString, tokens, "slow")
        fast_av = bench_append_value(FastBitString, tokens, "fast")
        print(f"  append_value  slow={fmt(slow_av)}  fast={fmt(fast_av)}  speedup={speedup(fast_av, slow_av)}")

        slow_rb = bench_read_bits(SlowBitString, tokens, "slow")
        fast_rb = bench_read_bits(FastBitString, tokens, "fast")
        print(f"  read_bits     slow={fmt(slow_rb)}  fast={fmt(fast_rb)}  speedup={speedup(fast_rb, slow_rb)}")

        compress_mb, decompress_mb = bench_endtoend(data)
        print(f"  end-to-end    compress={fmt(compress_mb)}  decompress={fmt(decompress_mb)}  (installed lzstr)")

    print()

if __name__ == "__main__":
    main()
