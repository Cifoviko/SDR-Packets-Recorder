"""Global configuration constants for the BLE Passive Identifier application."""

import os
import sys


def _base_dir():
    """Read-only asset root (PyInstaller extracts bundled files to sys._MEIPASS)."""
    if getattr(sys, "frozen", False):
        return sys._MEIPASS
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _data_dir():
    """Writable data root (next to the executable when frozen)."""
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return _base_dir()


# Project root (parent of the ble package, or the PyInstaller extract dir)
BASE_DIR = _base_dir()

# Default directories
DATASET_DIR = os.path.join(_data_dir(), "dataset")
SAMPLES_DIR = os.path.join(BASE_DIR, "samples")
STATIC_DIR = os.path.join(BASE_DIR, "web", "static")

# BLE advertising channels: (channel number, center frequency in Hz)
CHANNELS = ((37, 2.402e9), (38, 2.426e9), (39, 2.480e9))

# USRP settings
SAMP_RATE = 2e6          # 2 MSPS = 16 MB/s (stable even on weak USB hosts)
GAIN = 50
HOP_INTERVAL = 2.0       # seconds per channel (retune briefly drops the stream, so hop rarely)

# Demodulation settings
SPS = 2                  # samples per symbol at SAMP_RATE

# Processing window settings (in samples)
CHUNK = 16384            # samples per processing iteration
GUARD = 3000             # tail of the buffer left unprocessed (protection against clipped bursts)

# Web server
WEB_PORT = 5000


def channel_freq(channel):
    """Map a BLE channel number to its center frequency in Hz."""
    for ch, freq in CHANNELS:
        if ch == channel:
            return freq
    # Data channels: 2404 MHz + 2 MHz * (ch - 11)
    return 2.404e9 + (channel - 11) * 2e6
