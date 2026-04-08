#!/usr/bin/env python3
"""
Profile pylzstring using ddtrace's CPU profiler.
Run with: python3 profile_app.py
The profiler output (pprof files) will be written to the current directory.
"""
import ddtrace.profiling.auto  # noqa: F401 - starts continuous profiler
from lzstr import LZStringCompressor, LZStringDecompressor

data_repetitive = (
    b"Lorem ipsum dolor sit amet, consectetur adipiscing elit. "
    b"Sed do eiusmod tempor incididunt ut labore et dolore magna aliqua. "
) * 500

import os
data_random = os.urandom(65536)

import json
_entry = json.dumps({"id": 1, "name": "Alice", "score": 42.5, "active": True}).encode()
data_json = (_entry * (65536 // len(_entry) + 1))[:65536]

print("Profiling compression and decompression (300 iterations per dataset)...")
for label, data in [
    ("repetitive", data_repetitive[:65536]),
    ("random",     data_random),
    ("json",       data_json),
]:
    for _ in range(300):
        compressed = LZStringCompressor.compress_to_bytes(data)
        LZStringDecompressor.decompress_from_bytes(compressed)
    print(f"  {label}: done")

print("Done. Check the 'profiles/' directory for pprof output.")
