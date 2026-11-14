"""Unit tests for ble.dsp: bit helpers, whitening, CRC, PDU parsing,
modulation/demodulation round-trips and burst detection."""

import numpy as np
import pytest

from ble import dsp

from conftest import (SAMP_RATE, SPS, build_pdu, make_packet_iq, modulate,
                      packet_bits)


# ---------------------------------------------------------------------------
# Bit/byte helpers
# ---------------------------------------------------------------------------
class TestBitHelpers:
    def test_bytes_to_bits_lsb_first(self):
        assert dsp.bytes_to_bits(b"\x01") == "10000000"
        assert dsp.bytes_to_bits(b"\x80") == "00000001"

    def test_bits_bytes_roundtrip(self):
        data = bytes(range(256))
        assert dsp.bits_to_bytes(dsp.bytes_to_bits(data)) == data

    def test_pack_bits_lsb_matches_bits_to_bytes(self):
        bits = dsp.bytes_to_bits(b"\xde\xad\xbe\xef")
        arr = np.frombuffer(bits.encode(), dtype=np.uint8) & 1
        packed = bytes(dsp._pack_bits_lsb(arr))
        assert packed == dsp.bits_to_bytes(bits)


# ---------------------------------------------------------------------------
# Whitening
# ---------------------------------------------------------------------------
class TestWhitening:
    def test_roundtrip_bytes(self):
        data = bytes(range(1, 60))
        assert dsp.whiten_bytes(dsp.whiten_bytes(data, 37), 37) == data

    def test_roundtrip_bits(self):
        bits = "01101001" * 20
        white = dsp.dewhiten_bits(bits, 37)      # XOR is symmetric
        assert dsp.dewhiten_bits(white, 37) == bits

    def test_channels_differ(self):
        data = bytes(range(1, 40))
        assert (dsp.whiten_bytes(data, 37) != dsp.whiten_bytes(data, 38)
                or dsp.whiten_bytes(data, 37) != dsp.whiten_bytes(data, 39))

    def test_stream_cached(self):
        a = dsp._whitening_stream(37, 100)
        b = dsp._whitening_stream(37, 50)
        assert np.array_equal(a[:50], b)


# ---------------------------------------------------------------------------
# CRC24
# ---------------------------------------------------------------------------
class TestCrc24:
    def test_matches_scapy(self):
        scapy = pytest.importorskip("scapy.layers.bluetooth4LE")
        for pdu in (b"\x00\x09\xab\x89\x67\x45\x23\xac\x02\x01\x06",
                    b"\x02\x06\xb2\xb6\xfa\xbb\x22\x95\x33\x58\xc5\x68",
                    bytes(range(2, 40))):
            expected = scapy.BTLE.compute_crc(pdu)
            assert dsp.crc24(pdu).to_bytes(3, "little") == expected

    def test_crc_changes_with_payload(self):
        base = build_pdu()
        assert dsp.crc24(base[:2] + b"\xff" + base[3:11]) != dsp.crc24(base[:11])


# ---------------------------------------------------------------------------
# PDU parsing
# ---------------------------------------------------------------------------
class TestParsePdu:
    def test_adv_ind(self):
        pdu = build_pdu("AC:23:45:67:89:AB", b"\x02\x01\x06")[:11]
        r = dsp.parse_pdu(pdu)
        assert r["pdu_type"] == "ADV_IND"
        assert r["mac"] == "AC:23:45:67:89:AB"
        assert r["payload"] == "020106"
        assert r["length"] == 9

    def test_adv_ext_ind_has_no_mac(self):
        payload = bytes(range(10))
        pdu = bytes([7, len(payload)]) + payload
        r = dsp.parse_pdu(pdu)
        assert r["pdu_type"] == "ADV_EXT_IND"
        assert r["mac"] == "N/A (ext)"

    @pytest.mark.parametrize("pdu", [
        b"",                                     # too short
        b"\x09\x06\xaa\xbb\xcc\xdd\xee\xff",     # unknown PDU type 9
        b"\x00\x26" + b"\x00" * 38,              # length 38 > 37
        b"\x00\x0a\xaa\xbb\xcc",                 # payload shorter than length
        b"\x01\x05\xaa\xbb\xcc\xdd\xee",         # DIRECT_IND needs 12 bytes
    ])
    def test_invalid_pdus(self, pdu):
        assert dsp.parse_pdu(pdu) is None

    def test_mac_str_reverses_bytes(self):
        assert dsp.mac_str(bytes.fromhex("AB89674523AC")) == "AC:23:45:67:89:AB"


# ---------------------------------------------------------------------------
# Modulation / demodulation round-trips
# ---------------------------------------------------------------------------
class TestDecodeRoundTrip:
    def test_basic(self):
        iq = make_packet_iq()
        r = dsp.decode_capture(iq, channel=37, sps=SPS)
        assert r is not None
        assert r["mac"] == "AC:23:45:67:89:AB"
        assert r["pdu_type"] == "ADV_IND"
        assert r["crc_ok"] is True

    def test_with_gaussian_modulation_and_sps4(self):
        bits = packet_bits(build_pdu())
        iq = dsp.modulate_gfsk(bits, 4, 4e6)
        # guard noise: real captures always have margin around the burst
        rng = np.random.default_rng(8)
        pad = (0.001 * (rng.standard_normal(32) + 1j * rng.standard_normal(32))).astype(np.complex64)
        iq = np.concatenate([iq, pad])
        r = dsp.decode_capture(iq, channel=37, sps=4)
        assert r is not None and r["mac"] == "AC:23:45:67:89:AB"

    def test_with_noise(self):
        rng = np.random.default_rng(7)
        iq = make_packet_iq() + (0.05 / np.sqrt(2)) * (
            rng.standard_normal(len(make_packet_iq())) +
            1j * rng.standard_normal(len(make_packet_iq())))
        r = dsp.decode_capture(iq.astype(np.complex64), channel=37, sps=SPS)
        assert r is not None

    def test_inverted_deviation(self):
        # negative deviation flips every bit; polarity search must compensate
        iq = make_packet_iq(deviation=-250e3)
        r = dsp.decode_capture(iq, channel=37, sps=SPS)
        assert r is not None
        assert r["mac"] == "AC:23:45:67:89:AB"

    def test_wrong_channel_fails_crc(self):
        iq = make_packet_iq(channel=37)
        assert dsp.decode_capture(iq, channel=38, sps=SPS) is None
        assert dsp.decode_capture(iq, channel=39, sps=SPS) is None

    def test_truncated_packet_fails(self):
        iq = make_packet_iq()[:200]
        assert dsp.decode_capture(iq, channel=37, sps=SPS) is None

    def test_pure_noise_fails(self):
        rng = np.random.default_rng(3)
        iq = (0.01 / np.sqrt(2)) * (rng.standard_normal(4000) +
                                    1j * rng.standard_normal(4000))
        assert dsp.decode_capture(iq.astype(np.complex64), channel=37, sps=SPS) is None

    def test_too_short_input(self):
        assert dsp.decode_capture(np.zeros(50, dtype=np.complex64), sps=SPS) is None


# ---------------------------------------------------------------------------
# Access address search
# ---------------------------------------------------------------------------
class TestAccessAddress:
    def test_locates_at_offset(self):
        # realistic stream: preamble + AA + PDU (+ guard noise) as in real bursts
        bits = packet_bits(build_pdu())
        iq = modulate(bits)
        ph = dsp._instant_freq(iq)
        ph -= np.median(ph)
        idx, polarity, sb = dsp.find_access_address(ph, sps=SPS)
        # AA follows the 8-bit preamble
        assert idx == 8
        got = "".join("1" if v * polarity > 0 else "0" for v in sb[idx:idx + 32])
        assert got == dsp.AA_BITS

    def test_garbage_returns_none(self):
        rng = np.random.default_rng(5)
        iq = (0.01 / np.sqrt(2)) * (rng.standard_normal(3000) +
                                    1j * rng.standard_normal(3000))
        ph = dsp._instant_freq(iq.astype(np.complex64))
        ph -= np.median(ph)
        assert dsp.find_access_address(ph, sps=SPS) is None


# ---------------------------------------------------------------------------
# Burst detection
# ---------------------------------------------------------------------------
class TestDetectBursts:
    PARAMS = dict(min_len=100, max_len=2000, smooth=16, merge_gap=50, margin=32)

    def _chunk_with_packet(self, offset=5000, noise_amp=0.005, pkt_amp=0.2):
        rng = np.random.default_rng(11)
        n = 16384
        chunk = (noise_amp / np.sqrt(2)) * (rng.standard_normal(n) +
                                            1j * rng.standard_normal(n))
        pkt = make_packet_iq() * pkt_amp
        pkt = pkt[:max(0, min(len(pkt), n - offset))]   # clip at the buffer edge
        chunk[offset:offset + len(pkt)] += pkt
        return chunk.astype(np.complex64)

    def test_finds_packet(self):
        chunk = self._chunk_with_packet(offset=5000)
        bursts = dsp.detect_bursts(chunk, **self.PARAMS)
        assert len(bursts) == 1
        s, e = bursts[0]
        assert 5000 - 200 < s < 5000 + 200
        assert e > s + 100

    def test_clipped_burst_reaches_buffer_end(self):
        # Contract: a burst that never ends inside the buffer IS returned,
        # reaching the buffer end; the Processor drops such bursts via its
        # unprocessed guard zone (e + 100 > len(work)).
        chunk = self._chunk_with_packet(offset=16384 - 300)
        bursts = dsp.detect_bursts(chunk, **self.PARAMS)
        assert len(bursts) == 1
        assert bursts[0][1] == len(chunk)

    def test_min_len_filters_short_spikes(self):
        chunk = self._chunk_with_packet()
        bursts = dsp.detect_bursts(chunk, min_len=100000, **{k: v for k, v in self.PARAMS.items() if k != "min_len"})
        assert bursts == []

    def test_pure_noise_no_bursts(self):
        rng = np.random.default_rng(13)
        chunk = (0.005 / np.sqrt(2)) * (rng.standard_normal(16384) +
                                        1j * rng.standard_normal(16384))
        assert dsp.detect_bursts(chunk.astype(np.complex64), **self.PARAMS) == []
