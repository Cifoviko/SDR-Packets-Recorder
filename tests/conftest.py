"""Shared fixtures and helpers for the test suite."""

import os
import sys

import numpy as np
import pytest

# Make the project root importable when running pytest from anywhere
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from ble import dsp          # noqa: E402
from ble.sources.base import Chunk, Source   # noqa: E402

SAMP_RATE = 2e6
SPS = 2


def build_pdu(mac="AC:23:45:67:89:AB", adv_data=b"\x02\x01\x06", pdu_type=0):
    """Build a valid advertising PDU (header + payload + CRC bytes)."""
    addr = bytes.fromhex(mac.replace(":", ""))[::-1]   # transmission order
    payload = addr + adv_data
    pdu = bytes([pdu_type, len(payload)]) + payload
    crc = dsp.crc24(pdu)
    return pdu + crc.to_bytes(3, "little")


def packet_bits(pdu_crc, channel=37):
    """Full on-air bit string: preamble + AA + whitened(PDU+CRC)."""
    return dsp.PREAMBLE_BITS + dsp.AA_BITS + dsp.bytes_to_bits(
        dsp.whiten_bytes(pdu_crc, channel))


def modulate(bits, deviation=250e3):
    # trailing noise emulates the burst guard margin present in real captures
    # (level ~30-40 dB below the signal, like the USRP noise floor)
    sig = dsp.modulate_gfsk(bits, SPS, SAMP_RATE, deviation=deviation)
    pad = (0.02 / np.sqrt(2) * (np.random.default_rng(9).standard_normal(8 * SPS) +
                                1j * np.random.default_rng(10).standard_normal(8 * SPS)))
    return np.concatenate([sig, pad.astype(np.complex64)])


def make_packet_iq(mac="AC:23:45:67:89:AB", adv_data=b"\x02\x01\x06",
                   pdu_type=0, channel=37, deviation=250e3):
    """One GFSK-modulated BLE advertising packet as complex64 IQ."""
    return modulate(packet_bits(build_pdu(mac, adv_data, pdu_type), channel), deviation)


class FakeSource(Source):
    """In-memory source yielding a fixed sequence of chunks, then stopping."""

    description = "fake source"

    def __init__(self, chunks):
        self._chunks = list(chunks)

    def chunks(self):
        for samples, channel in self._chunks:
            freq = 2.402e9 + max(0, channel - 37) * 2e6
            yield Chunk(samples=samples, channel=channel, frequency=freq)


@pytest.fixture()
def noise_chunk():
    """A chunk of pure noise, same size as the processing window."""
    n = 16384
    return (0.01 / np.sqrt(2) *
            (np.random.default_rng(1).standard_normal(n) +
             1j * np.random.default_rng(2).standard_normal(n))).astype(np.complex64)
