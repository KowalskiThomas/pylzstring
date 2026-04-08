#	pylzstr - Native Python implementation of LZString string compression
#	Copyright (C) 2022-2022 Johannes Bauer
#
#	This file is part of pylzstr.
#
#	pylzstr is free software; you can redistribute it and/or modify
#	it under the terms of the GNU General Public License as published by
#	the Free Software Foundation; this program is ONLY licensed under
#	version 3 of the License, later versions are explicitly excluded.
#
#	pylzstr is distributed in the hope that it will be useful,
#	but WITHOUT ANY WARRANTY; without even the implied warranty of
#	MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#	GNU General Public License for more details.
#
#	You should have received a copy of the GNU General Public License
#	along with pylzstr; if not, write to the Free Software
#	Foundation, Inc., 59 Temple Place, Suite 330, Boston, MA  02111-1307  USA
#
#	Johannes Bauer <JohannesBauer@gmx.de>

import random
import unittest
from lzstr import BitString

class BitStringTests(unittest.TestCase):
	def test_bitstring_seek_retrieve(self):
		bs = BitString()
		bs.append_value(12345, 17)
		bs.append_value(54321, 19)
		bs.seek(0)
		self.assertEqual(bs.read_bits(17), 12345)
		self.assertEqual(bs.read_bits(19), 54321)

	def test_base64_representation(self):
		# "foobar"
		bs = BitString.from_base64("GYexCMEMCcg=")
		self.assertEqual(bytes(bs), bytes([ 25, 135, 177, 8, 193, 12, 9, 200, 0 ]))

		bs.seek(0)
		self.assertEqual(bs.read_bits(2), 0)
		self.assertEqual(bs.read_bits(8), ord("f"))
		self.assertEqual(bs.read_bits(3), 0)
		self.assertEqual(bs.read_bits(8), ord("o"))
		self.assertEqual(bs.read_bits(3), 4)
		self.assertEqual(bs.read_bits(3), 0)
		self.assertEqual(bs.read_bits(8), ord("b"))
		self.assertEqual(bs.read_bits(4), 0)
		self.assertEqual(bs.read_bits(8), ord("a"))
		self.assertEqual(bs.read_bits(4), 0)
		self.assertEqual(bs.read_bits(8), ord("r"))
		self.assertEqual(bs.read_bits(4), 2)

	def test_uint8_bit_order(self):
		# "ABCD"
		bs = BitString.from_bytes(bytes.fromhex("208210c202240000"))
		bs.seek(0)
		self.assertEqual(bs.read_bits(2), 0)
		self.assertEqual(bs.read_bits(8), ord("A"))
		self.assertEqual(bs.read_bits(3), 0)
		self.assertEqual(bs.read_bits(8), ord("B"))
		self.assertEqual(bs.read_bits(3), 0)
		self.assertEqual(bs.read_bits(8), ord("C"))
		self.assertEqual(bs.read_bits(4), 0)
		self.assertEqual(bs.read_bits(8), ord("D"))
		self.assertEqual(bs.read_bits(4), 2)


# ---------------------------------------------------------------------------
# Helper
# ---------------------------------------------------------------------------

def _roundtrip(values_and_widths):
	"""Write all (value, width) pairs into a fresh BitString, seek to 0, read back."""
	bs = BitString()
	for value, width in values_and_widths:
		bs.append_value(value, width)
	bs.seek(0)
	return [bs.read_bits(width) for _, width in values_and_widths]


# ---------------------------------------------------------------------------
# Bit-length tracking
# ---------------------------------------------------------------------------

class BitLenTests(unittest.TestCase):
	def test_zero_bits_leaves_bitlen_zero(self):
		bs = BitString()
		bs.append_value(0xFF, 0)
		self.assertEqual(bs.bit_len, 0)

	def test_zero_bits_leaves_bytes_empty(self):
		bs = BitString()
		bs.append_value(0, 0)
		self.assertEqual(bytes(bs), b"")

	def test_bitlen_after_single_append(self):
		for bitcount in range(1, 17):
			with self.subTest(bitcount=bitcount):
				bs = BitString()
				bs.append_value(0, bitcount)
				self.assertEqual(bs.bit_len, bitcount)

	def test_bitlen_accumulates(self):
		bs = BitString()
		total = 0
		for bitcount in [1, 3, 5, 7, 8, 9, 13, 16]:
			bs.append_value(0, bitcount)
			total += bitcount
			self.assertEqual(bs.bit_len, total)

	def test_bitlen_after_64_one_bit_appends(self):
		bs = BitString()
		for _ in range(64):
			bs.append_value(1, 1)
		self.assertEqual(bs.bit_len, 64)


# ---------------------------------------------------------------------------
# Buffer growth
# ---------------------------------------------------------------------------

class BufferGrowthTests(unittest.TestCase):
	def test_1_bit_allocates_1_byte(self):
		bs = BitString()
		bs.append_value(0, 1)
		self.assertEqual(len(bytes(bs)), 1)

	def test_8_bits_allocates_1_byte(self):
		bs = BitString()
		bs.append_value(0, 8)
		self.assertEqual(len(bytes(bs)), 1)

	def test_9_bits_allocates_2_bytes(self):
		bs = BitString()
		bs.append_value(0, 9)
		self.assertEqual(len(bytes(bs)), 2)

	def test_16_bits_allocates_2_bytes(self):
		bs = BitString()
		bs.append_value(0, 16)
		self.assertEqual(len(bytes(bs)), 2)

	def test_17_bits_allocates_3_bytes(self):
		bs = BitString()
		bs.append_value(0, 17)
		self.assertEqual(len(bytes(bs)), 3)

	def test_incremental_growth_across_boundary(self):
		bs = BitString()
		for _ in range(16):
			bs.append_value(0, 1)
		self.assertEqual(len(bytes(bs)), 2)
		bs.append_value(0, 1)
		self.assertEqual(len(bytes(bs)), 3)

	def test_large_allocation_in_one_call(self):
		bs = BitString()
		bs.append_value(0, 128)
		self.assertEqual(len(bytes(bs)), 16)


# ---------------------------------------------------------------------------
# Bit ordering / byte representation
# ---------------------------------------------------------------------------

class BitOrderingTests(unittest.TestCase):
	def test_to_text_value_1_width_1(self):
		bs = BitString()
		bs.append_value(1, 1)
		self.assertEqual(bs.to_text(), "1")

	def test_to_text_value_0_width_1(self):
		bs = BitString()
		bs.append_value(0, 1)
		self.assertEqual(bs.to_text(), "0")

	def test_to_text_lsb_first_width_3(self):
		# 0b101 → bits 0,1,2 = 1,0,1 → stream "101"
		bs = BitString()
		bs.append_value(0b101, 3)
		self.assertEqual(bs.to_text(), "101")

	def test_to_text_lsb_first_width_4(self):
		# 0b1001 → bits 1,0,0,1 → stream "1001"
		bs = BitString()
		bs.append_value(0b1001, 4)
		self.assertEqual(bs.to_text(), "1001")

	def test_to_text_lsb_first_width_8(self):
		# 0b00001111 → bits 1,1,1,1,0,0,0,0 → stream "11110000"
		bs = BitString()
		bs.append_value(0b00001111, 8)
		self.assertEqual(bs.to_text(), "11110000")

	def test_to_text_sequential_appends(self):
		bs = BitString()
		bs.append_value(0b11, 2)   # 1,1
		bs.append_value(0b00, 2)   # 0,0
		bs.append_value(0b10, 2)   # 0,1
		self.assertEqual(bs.to_text(), "110001")

	def test_to_text_all_zeros_8bit(self):
		bs = BitString()
		bs.append_value(0, 8)
		self.assertEqual(bs.to_text(), "00000000")

	def test_to_text_all_ones_8bit(self):
		bs = BitString()
		bs.append_value(0xFF, 8)
		self.assertEqual(bs.to_text(), "11111111")

	def test_to_text_alternating_bits(self):
		# 0b01010101 → bits 1,0,1,0,1,0,1,0 → stream "10101010"
		bs = BitString()
		bs.append_value(0b01010101, 8)
		self.assertEqual(bs.to_text(), "10101010")

	def test_get_bit_agrees_with_append_value(self):
		value = 0b10110100
		bs = BitString()
		bs.append_value(value, 8)
		for i in range(8):
			expected = (value >> i) & 1
			self.assertEqual(int(bs.get_bit(i)), expected,
				f"bit {i}: expected {expected}")

	def test_get_bit_agrees_after_nonaligned_write(self):
		# Write 2 bits then 8 bits; check every bit position
		bs = BitString()
		bs.append_value(0b11, 2)
		bs.append_value(0b10110101, 8)
		combined = 0b11 | (0b10110101 << 2)
		for i in range(10):
			expected = (combined >> i) & 1
			self.assertEqual(int(bs.get_bit(i)), expected, f"bit {i}")

	def test_new_bytes_are_zero_initialised(self):
		# Append 0 value — all bytes should be 0x00
		bs = BitString()
		bs.append_value(0, 24)
		self.assertEqual(bytes(bs), b"\x00\x00\x00")


# ---------------------------------------------------------------------------
# Round-trip: small widths, exhaustive
# ---------------------------------------------------------------------------

class RoundTripExhaustiveTests(unittest.TestCase):
	def test_width_1_all_values(self):
		for v in [0, 1]:
			with self.subTest(v=v):
				self.assertEqual(_roundtrip([(v, 1)]), [v])

	def test_width_2_all_values(self):
		for v in range(4):
			self.assertEqual(_roundtrip([(v, 2)]), [v])

	def test_width_3_all_values(self):
		for v in range(8):
			self.assertEqual(_roundtrip([(v, 3)]), [v])

	def test_width_4_all_values(self):
		for v in range(16):
			self.assertEqual(_roundtrip([(v, 4)]), [v])

	def test_width_5_all_values(self):
		for v in range(32):
			self.assertEqual(_roundtrip([(v, 5)]), [v])

	def test_width_6_all_values(self):
		for v in range(64):
			self.assertEqual(_roundtrip([(v, 6)]), [v])

	def test_width_7_all_values(self):
		for v in range(128):
			self.assertEqual(_roundtrip([(v, 7)]), [v])

	def test_width_8_all_values(self):
		for v in range(256):
			self.assertEqual(_roundtrip([(v, 8)]), [v], f"v={v}")

	def test_width_9_boundary_values(self):
		for v in [0, 1, 0xFF, 0x100, 0x1FE, 0x1FF]:
			self.assertEqual(_roundtrip([(v, 9)]), [v])

	def test_width_10_sampled(self):
		for v in range(0, 1024, 7):
			self.assertEqual(_roundtrip([(v, 10)]), [v])

	def test_width_13_sampled(self):
		for v in range(0, 8192, 101):
			self.assertEqual(_roundtrip([(v, 13)]), [v])

	def test_width_16_boundary_values(self):
		for v in [0, 1, 0x00FF, 0x0100, 0x7FFF, 0x8000, 0xFFFE, 0xFFFF]:
			self.assertEqual(_roundtrip([(v, 16)]), [v])

	def test_width_16_sampled(self):
		for v in range(0, 65536, 251):
			self.assertEqual(_roundtrip([(v, 16)]), [v])


# ---------------------------------------------------------------------------
# Round-trip: byte-boundary alignment
# ---------------------------------------------------------------------------

class ByteBoundaryTests(unittest.TestCase):
	def test_two_byte_aligned_values(self):
		self.assertEqual(_roundtrip([(0xAB, 8), (0xCD, 8)]), [0xAB, 0xCD])

	def test_4_then_8_bits(self):
		self.assertEqual(_roundtrip([(0xA, 4), (0xBC, 8)]), [0xA, 0xBC])

	def test_3_then_8_bits(self):
		self.assertEqual(_roundtrip([(0b110, 3), (0b10110011, 8)]), [0b110, 0b10110011])

	def test_6_then_8_bits(self):
		self.assertEqual(_roundtrip([(0b101010, 6), (0b11001100, 8)]), [0b101010, 0b11001100])

	def test_7_then_8_bits(self):
		self.assertEqual(_roundtrip([(0b1010101, 7), (0b11001100, 8)]), [0b1010101, 0b11001100])

	def test_1_then_8_bits(self):
		for lead in [0, 1]:
			for v in range(256):
				result = _roundtrip([(lead, 1), (v, 8)])
				self.assertEqual(result, [lead, v], f"lead={lead} v={v}")

	def test_crosses_two_byte_boundaries(self):
		# 6 + 8 = 14 bits spans 3 bytes
		self.assertEqual(_roundtrip([(0b101010, 6), (0b11001100, 8)]), [0b101010, 0b11001100])

	def test_exactly_16_bits_in_two_appends(self):
		self.assertEqual(_roundtrip([(0xFF, 8), (0x00, 8)]), [0xFF, 0x00])
		self.assertEqual(_roundtrip([(0x00, 8), (0xFF, 8)]), [0x00, 0xFF])

	def test_many_1bit_appends(self):
		bits = [1, 0, 1, 1, 0, 0, 1, 0, 1, 1, 1, 0, 0, 0, 1, 1]
		self.assertEqual(_roundtrip([(b, 1) for b in bits]), bits)

	def test_alternating_short_long_widths(self):
		pairs = [(0b101, 3), (0b1010, 4), (0b10101, 5), (0b101010, 6)]
		self.assertEqual(_roundtrip(pairs), [v for v, _ in pairs])

	def test_all_zeros_various_widths(self):
		pairs = [(0, w) for w in range(1, 17)]
		self.assertEqual(_roundtrip(pairs), [0] * 16)

	def test_all_ones_various_widths(self):
		pairs = [((1 << w) - 1, w) for w in range(1, 17)]
		self.assertEqual(_roundtrip(pairs), [(1 << w) - 1 for w in range(1, 17)])


# ---------------------------------------------------------------------------
# Value masking: upper bits beyond bitcount are ignored
# ---------------------------------------------------------------------------

class ValueMaskingTests(unittest.TestCase):
	def test_high_bits_ignored_width_4(self):
		r1 = _roundtrip([(0xFF, 4)])
		r2 = _roundtrip([(0x0F, 4)])
		self.assertEqual(r1, r2)

	def test_high_bits_ignored_width_1(self):
		bs = BitString()
		bs.append_value(0b11111111, 1)
		bs.seek(0)
		self.assertEqual(bs.read_bits(1), 1)

	def test_high_bits_ignored_width_8(self):
		r1 = _roundtrip([(0x1AB, 8)])
		r2 = _roundtrip([(0xAB, 8)])
		self.assertEqual(r1, r2)

	def test_zero_value_any_width(self):
		for w in range(1, 17):
			with self.subTest(w=w):
				bs = BitString()
				bs.append_value(0, w)
				bs.seek(0)
				self.assertEqual(bs.read_bits(w), 0)


# ---------------------------------------------------------------------------
# Seeking and re-reading
# ---------------------------------------------------------------------------

class SeekTests(unittest.TestCase):
	def test_seek_and_reread_same_value(self):
		bs = BitString()
		bs.append_value(0xAB, 8)
		bs.seek(0)
		first = bs.read_bits(8)
		bs.seek(0)
		second = bs.read_bits(8)
		self.assertEqual(first, second)

	def test_seek_to_middle(self):
		bs = BitString()
		bs.append_value(0b1100, 4)
		bs.append_value(0b0011, 4)
		bs.seek(4)
		self.assertEqual(bs.read_bits(4), 0b0011)

	def test_seek_to_bit_1(self):
		bs = BitString()
		bs.append_value(0b10110101, 8)
		bs.seek(1)
		# bits 1..7 (LSB-first) = value >> 1
		self.assertEqual(bs.read_bits(7), 0b10110101 >> 1)

	def test_pos_advances_after_read(self):
		bs = BitString()
		bs.append_value(0b101011, 6)
		bs.seek(0)
		bs.read_bits(3)
		self.assertEqual(bs._pos, 3)
		bs.read_bits(3)
		self.assertEqual(bs._pos, 6)

	def test_read_zero_bits_returns_zero(self):
		bs = BitString()
		bs.append_value(0xFF, 8)
		bs.seek(0)
		self.assertEqual(bs.read_bits(0), 0)

	def test_read_zero_bits_does_not_advance_pos(self):
		bs = BitString()
		bs.append_value(0xFF, 8)
		bs.seek(4)
		bs.read_bits(0)
		self.assertEqual(bs._pos, 4)

	def test_seek_back_and_overread_same_bits(self):
		bs = BitString()
		bs.append_value(0b110100, 6)
		for start in range(6):
			bs.seek(start)
			result = bs.read_bits(6 - start)
			expected = 0b110100 >> start
			self.assertEqual(result, expected, f"start={start}")

	def test_seek_to_zero_after_partial_read(self):
		bs = BitString()
		bs.append_value(0xABCD, 16)
		bs.seek(0)
		_ = bs.read_bits(8)
		bs.seek(0)
		self.assertEqual(bs.read_bits(16), 0xABCD)


# ---------------------------------------------------------------------------
# Consistency with set_bit / get_bit
# ---------------------------------------------------------------------------

class ConsistencyTests(unittest.TestCase):
	def test_append_value_matches_set_bit_per_bit(self):
		rng = random.Random(42)
		for _ in range(50):
			bitcount = rng.randint(1, 16)
			value = rng.randint(0, (1 << bitcount) - 1)

			bs_fast = BitString()
			bs_fast.append_value(value, bitcount)

			bs_ref = BitString()
			for i in range(bitcount):
				bs_ref.set_bit(i, (value >> i) & 1)
			bs_ref._bitlen = bitcount

			self.assertEqual(bytes(bs_fast), bytes(bs_ref),
				f"value={value:#x} bitcount={bitcount}")

	def test_read_bits_matches_get_bit(self):
		rng = random.Random(99)
		for _ in range(50):
			bitcount = rng.randint(1, 16)
			value = rng.randint(0, (1 << bitcount) - 1)

			bs = BitString()
			bs.append_value(value, bitcount)

			# Read via get_bit
			expected = 0
			for i in range(bitcount):
				expected |= int(bs.get_bit(i)) << i

			bs.seek(0)
			self.assertEqual(bs.read_bits(bitcount), expected,
				f"value={value:#x} bitcount={bitcount}")

	def test_multiple_appends_consistent_with_set_bit(self):
		pairs = [(0b101, 3), (0b1100, 4), (0b10110101, 8)]

		bs_fast = BitString()
		for v, w in pairs:
			bs_fast.append_value(v, w)

		bs_ref = BitString()
		pos = 0
		for v, w in pairs:
			for i in range(w):
				bs_ref.set_bit(pos + i, (v >> i) & 1)
			pos += w
		bs_ref._bitlen = pos

		self.assertEqual(bytes(bs_fast), bytes(bs_ref))


# ---------------------------------------------------------------------------
# Sequential appends — no bit bleed between adjacent values
# ---------------------------------------------------------------------------

class NoBitBleedTests(unittest.TestCase):
	def test_no_bleed_random_sequences(self):
		rng = random.Random(12345)
		for trial in range(50):
			widths = [rng.randint(1, 16) for _ in range(10)]
			values = [rng.randint(0, (1 << w) - 1) for w in widths]
			result = _roundtrip(list(zip(values, widths)))
			for i, (expected, got) in enumerate(zip(values, result)):
				self.assertEqual(got, expected,
					f"trial={trial} slot={i} w={widths[i]}: expected={expected} got={got}")

	def test_no_bleed_all_ones_followed_by_all_zeros(self):
		for w in range(1, 12):
			with self.subTest(w=w):
				max_val = (1 << w) - 1
				result = _roundtrip([(max_val, w), (0, w)])
				self.assertEqual(result, [max_val, 0])

	def test_no_bleed_all_zeros_followed_by_all_ones(self):
		for w in range(1, 12):
			with self.subTest(w=w):
				max_val = (1 << w) - 1
				result = _roundtrip([(0, w), (max_val, w)])
				self.assertEqual(result, [0, max_val])

	def test_no_bleed_256_bytes_sequential(self):
		pairs = [(v, 8) for v in range(256)]
		result = _roundtrip(pairs)
		self.assertEqual(result, list(range(256)))

	def test_no_bleed_3bit_values_repeated(self):
		pattern = list(range(8)) * 10
		result = _roundtrip([(v, 3) for v in pattern])
		self.assertEqual(result, pattern)

	def test_no_bleed_single_set_bit_in_sea_of_zeros(self):
		# Write zeros, one 1-bit, more zeros — 1 should not bleed
		pairs = [(0, 8), (1, 1), (0, 8)]
		result = _roundtrip(pairs)
		self.assertEqual(result, [0, 1, 0])

	def test_no_bleed_single_zero_bit_in_sea_of_ones(self):
		pairs = [(0xFF, 8), (0, 1), (0xFF, 8)]
		result = _roundtrip(pairs)
		self.assertEqual(result, [0xFF, 0, 0xFF])


# ---------------------------------------------------------------------------
# LZString-realistic token sequences
# ---------------------------------------------------------------------------

class LZStringTokenTests(unittest.TestCase):
	def test_2bit_tokens(self):
		tokens = [0, 1, 2, 3, 0, 1, 3, 2]
		result = _roundtrip([(t, 2) for t in tokens])
		self.assertEqual(result, tokens)

	def test_growing_token_width(self):
		# Mimics LZ dictionary growing: 2-bit → 3-bit → 4-bit tokens
		seq = [(0, 2), (1, 2), (3, 3), (7, 3), (15, 4), (0, 4)]
		self.assertEqual(_roundtrip(seq), [v for v, _ in seq])

	def test_literal_byte_pattern(self):
		# LiteralByte token (0) at 2 bits, then 8-bit char
		bs = BitString()
		bs.append_value(0, 2)
		bs.append_value(ord('A'), 8)
		bs.seek(0)
		self.assertEqual(bs.read_bits(2), 0)
		self.assertEqual(bs.read_bits(8), ord('A'))

	def test_literal_word_pattern(self):
		# LiteralWord token (1) at 2 bits, then 16-bit value
		bs = BitString()
		bs.append_value(1, 2)
		bs.append_value(0xABCD, 16)
		bs.seek(0)
		self.assertEqual(bs.read_bits(2), 1)
		self.assertEqual(bs.read_bits(16), 0xABCD)

	def test_end_of_stream_token(self):
		# EndOfStream token (2) at 2 bits
		bs = BitString()
		bs.append_value(2, 2)
		bs.seek(0)
		self.assertEqual(bs.read_bits(2), 2)

	def test_realistic_lz_sequence(self):
		# Simulate a short LZ-encoded stream: mixed token widths and literals
		seq = [
			(0, 2),          # LiteralByte token
			(ord('h'), 8),   # 'h'
			(0, 2),          # LiteralByte token
			(ord('e'), 8),   # 'e'
			(3, 3),          # dict ref at 3-bit width
			(5, 3),          # dict ref
			(2, 3),          # EndOfStream at 3-bit width
		]
		self.assertEqual(_roundtrip(seq), [v for v, _ in seq])


# ---------------------------------------------------------------------------
# Exhaustive identity: write N bits, read N bits = identity
# ---------------------------------------------------------------------------

class IdentityPropertyTests(unittest.TestCase):
	def test_identity_width_1_to_8_all_values(self):
		for bitcount in range(1, 9):
			for value in range(1 << bitcount):
				bs = BitString()
				bs.append_value(value, bitcount)
				bs.seek(0)
				result = bs.read_bits(bitcount)
				self.assertEqual(result, value,
					f"bitcount={bitcount} value={value}: got {result}")

	def test_identity_width_9_to_16_sampled(self):
		rng = random.Random(0xDEADBEEF)
		for bitcount in range(9, 17):
			for _ in range(200):
				value = rng.randint(0, (1 << bitcount) - 1)
				bs = BitString()
				bs.append_value(value, bitcount)
				bs.seek(0)
				result = bs.read_bits(bitcount)
				self.assertEqual(result, value,
					f"bitcount={bitcount} value={value}: got {result}")

	def test_identity_many_values_in_sequence(self):
		rng = random.Random(0xC0FFEE)
		pairs = [
			(rng.randint(0, (1 << w) - 1), w)
			for w in [rng.randint(1, 16) for _ in range(500)]
		]
		result = _roundtrip(pairs)
		for i, ((expected, w), got) in enumerate(zip(pairs, result)):
			self.assertEqual(got, expected,
				f"slot={i} w={w}: expected={expected} got={got}")
