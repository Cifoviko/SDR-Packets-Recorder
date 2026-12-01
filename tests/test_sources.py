"""Unit tests for IQ sources (synthetic generator and file replay)."""

import numpy as np
import pytest

from ble import dsp
from ble.sources.iqfile import IQFileSource
from ble.sources.synthetic import SyntheticSource

from conftest import SAMP_RATE, SPS, build_pdu, modulate, packet_bits


# ---------------------------------------------------------------------------
# Synthetic source
# ---------------------------------------------------------------------------
class TestSyntheticSource:
    def test_built_packet_decodes(self):
        src = SyntheticSource(seed=42)
        rng = np.random.default_rng(42)
        for pdu_type in (0, 2, 4, 7):
            bits = src._build_packet(rng, 37)
            iq = modulate(bits)
            r = dsp.decode_capture(iq, channel=37, sps=SPS)
            assert r is not None, f"PDU type {pdu_type} must decode"
            assert r["crc_ok"] is True

    def test_chunks_shape_and_dtype(self):
        src = SyntheticSource(realtime=False, seed=1)
        gen = src.chunks()
        for _ in range(3):
            chunk = next(gen)
            assert chunk.samples.ndim == 1
            assert chunk.samples.dtype == np.complex64
            assert len(chunk.samples) == 16384
            assert chunk.channel == 37

    def test_deterministic_with_seed(self):
        a = next(SyntheticSource(realtime=False, seed=5).chunks()).samples
        b = next(SyntheticSource(realtime=False, seed=5).chunks()).samples
        assert np.array_equal(a, b)

    def test_devices_are_persistent(self):
        src = SyntheticSource(realtime=False, seed=3, num_devices=3)
        next(src.chunks())                            # builds the device pool
        assert len(src._devices) == 3
        rng = np.random.default_rng(1)
        for device in src._devices:
            macs = set()
            for _ in range(3):
                bits = src._build_packet(rng, 37, device)
                r = dsp.decode_capture(modulate(bits), channel=37, sps=SPS)
                assert r is not None
                macs.add(r["mac"])
            assert len(macs) == 1                     # same device, same MAC every time

    def test_stream_contains_decodable_packets(self):
        src = SyntheticSource(packets_per_sec=200, realtime=False, seed=9)
        gen = src.chunks()
        decoded = 0
        for _ in range(6):
            chunk = next(gen)
            for s, e in dsp.detect_bursts(chunk.samples, min_len=100, max_len=2000,
                                          smooth=16, merge_gap=50, margin=32):
                if dsp.decode_capture(chunk.samples[max(0, s - 32):e + 32],
                                      channel=chunk.channel, sps=SPS):
                    decoded += 1
        assert decoded >= 3


# ---------------------------------------------------------------------------
# IQ file replay
# ---------------------------------------------------------------------------
class TestIQFileSource:
    def test_npy_roundtrip(self, tmp_path):
        rng = np.random.default_rng(2)
        iq = (rng.standard_normal(40000) + 1j * rng.standard_normal(40000)).astype(np.complex64)
        path = tmp_path / "rec.npy"
        np.save(path, iq)
        src = IQFileSource(str(path), realtime=False, loop=False, channel=38)
        chunks = list(src.chunks())
        total = sum(len(c.samples) for c in chunks)
        assert total == 40000
        assert all(c.channel == 38 for c in chunks)
        assert np.allclose(chunks[0].samples, iq[:16384], atol=1e-6)

    def test_sc16_roundtrip(self, tmp_path):
        rng = np.random.default_rng(3)
        re = 0.1 * rng.standard_normal(1000).astype(np.float32)
        im = 0.1 * rng.standard_normal(1000).astype(np.float32)
        sc = np.empty(2000, dtype=np.int16)
        sc[0::2] = (re * 32767).astype(np.int16)
        sc[1::2] = (im * 32767).astype(np.int16)
        path = tmp_path / "rec.sc16"
        sc.tofile(path)
        src = IQFileSource(str(path), realtime=False, loop=False)
        chunks = list(src.chunks())
        assert len(chunks) == 1
        assert np.allclose(chunks[0].samples.real, re, atol=2e-4)
        assert np.allclose(chunks[0].samples.imag, im, atol=2e-4)

    def test_fc32_roundtrip(self, tmp_path):
        rng = np.random.default_rng(4)
        iq = (rng.standard_normal(500) + 1j * rng.standard_normal(500)).astype(np.complex64)
        path = tmp_path / "rec.fc32"
        iq.tofile(path)
        src = IQFileSource(str(path), realtime=False, loop=False)
        chunks = list(src.chunks())
        assert np.array_equal(chunks[0].samples, iq)

    def test_loop_replays(self, tmp_path):
        iq = np.ones(16384, dtype=np.complex64)
        path = tmp_path / "rec.npy"
        np.save(path, iq)
        src = IQFileSource(str(path), realtime=False, loop=True)
        gen = src.chunks()
        first = next(gen)
        second = next(gen)
        assert np.array_equal(first.samples, second.samples)

    def test_missing_file_raises(self):
        with pytest.raises(FileNotFoundError):
            IQFileSource("/nonexistent/rec.npy")

    def test_bad_extension_raises(self, tmp_path):
        path = tmp_path / "rec.xyz"
        path.write_bytes(b"1234")
        with pytest.raises(ValueError):
            list(IQFileSource(str(path), realtime=False, loop=False).chunks())


# ---------------------------------------------------------------------------
# Base types
# ---------------------------------------------------------------------------
def test_chunk_defaults():
    from ble.sources.base import Chunk
    c = Chunk(samples=np.zeros(8, dtype=np.complex64), channel=37, frequency=2.402e9)
    assert c.channel == 37
