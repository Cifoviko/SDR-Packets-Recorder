"""Unit tests for ble.storage."""

import os
import time

import numpy as np

from ble.storage import DatasetWriter, make_dataset_filename


class TestFilename:
    def test_plain_mac(self):
        name = make_dataset_filename({"mac": "AC:23:45:67:89:AB", "pdu_type": "ADV_IND"}, 1000.5)
        assert name == "1000500_AC_23_45_67_89_AB_ADV_IND.npy"

    def test_special_chars_sanitized(self):
        name = make_dataset_filename({"mac": "N/A (ext)", "pdu_type": "ADV_EXT_IND"}, 1.0)
        assert "/" not in name
        assert ".." not in name
        assert name.endswith("ADV_EXT_IND.npy")


class TestDatasetWriter:
    def test_writes_file(self, tmp_path):
        writer = DatasetWriter(str(tmp_path))
        iq = np.arange(100, dtype=np.complex128)
        writer.enqueue("test_packet.npy", iq)
        deadline = time.time() + 3
        path = str(tmp_path / "test_packet.npy")
        while time.time() < deadline and not os.path.isfile(path):
            time.sleep(0.05)
        assert os.path.isfile(path)
        assert np.array_equal(np.load(path), iq)

    def test_creates_directory(self, tmp_path):
        target = tmp_path / "sub" / "dir"
        DatasetWriter(str(target))
        assert target.is_dir()
