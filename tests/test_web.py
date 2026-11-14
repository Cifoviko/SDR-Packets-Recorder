"""API tests for the web layer (FastAPI TestClient)."""

import io
import json
import os
import zipfile

import numpy as np
import pytest
from fastapi.testclient import TestClient

from ble.pipeline import PacketStore, Processor, Stats
from ble.storage import DatasetWriter
from web.app import create_app

from conftest import FakeSource


@pytest.fixture()
def env(tmp_path):
    """A wired application with a store pre-filled with two devices' packets."""
    dataset_dir = tmp_path / "dataset"
    dataset_dir.mkdir()
    store = PacketStore()
    stats = Stats()
    writer = DatasetWriter(str(dataset_dir))
    source = FakeSource([])
    processor = Processor(source, store, writer, stats)
    static_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web", "static")

    packets = [
        ("AA:BB:CC:DD:EE:FF", 1000.0, 37), ("AA:BB:CC:DD:EE:FF", 1001.5, 38),
        ("11:22:33:44:55:66", 1002.0, 37),
    ]
    for mac, ts, ch in packets:
        fname = f"{int(ts * 1000)}_{mac.replace(':', '_')}_ADV_IND.npy"
        np.save(dataset_dir / fname, np.zeros(64, dtype=np.complex128))
        store.add({
            "timestamp": ts, "channel": ch, "frequency": 2.402e9,
            "pdu_type": "ADV_IND", "mac": mac, "length": 9,
            "payload": "020106", "power_db": -20.0,
            "iq_file": f"/dataset/{fname}", "iq_samples": 64,
        })

    app = create_app(store, stats, writer, processor,
                     str(dataset_dir), static_dir)
    return TestClient(app), store, stats, processor, dataset_dir


# ---------------------------------------------------------------------------
# Data endpoints
# ---------------------------------------------------------------------------
class TestDataEndpoints:
    def test_devices(self, env):
        client, *_ = env
        devices = client.get("/api/devices").json()
        assert [d["mac"] for d in devices] == ["AA:BB:CC:DD:EE:FF", "11:22:33:44:55:66"]
        a = devices[0]
        assert a["packets"] == 2
        assert a["channels"] == [37, 38]
        assert a["avg_interval"] == 1.5

    def test_device_packets(self, env):
        client, *_ = env
        packets = client.get("/api/devices/AA:BB:CC:DD:EE:FF/packets").json()
        assert len(packets) == 2
        assert packets[0]["timestamp"] == 1001.5      # newest first
        assert client.get("/api/devices/FF:FF:FF:FF:FF:FF/packets").json() == []

    def test_device_packets_with_iq(self, env):
        client, *_ = env
        packets = client.get("/api/devices/AA:BB:CC:DD:EE:FF/packets",
                             params={"with_iq": True}).json()
        assert "i" in packets[0] and "q" in packets[0]
        assert len(packets[0]["i"]) == 64 and len(packets[0]["q"]) == 64
        assert packets[0]["iq_file"].startswith("/dataset/")

    def test_iq_endpoint(self, env):
        client, *_ = env
        fname = "1000000_AA_BB_CC_DD_EE_FF_ADV_IND.npy"
        data = client.get(f"/api/iq/{fname}").json()
        assert data["n"] == 64
        assert len(data["i"]) == 64
        assert client.get("/api/iq/missing.npy").json() == {"error": "not found"}
        # path traversal attempt: Starlette normalizes ".." and 404s the request
        assert client.get("/api/iq/..%2F..%2Fetc%2Fpasswd").status_code == 404

    def test_stats(self, env):
        client, *_ = env
        snap = client.get("/api/stats").json()
        assert snap["total_messages"] == 3
        assert snap["store_cap"] == 500
        assert snap["running"] is False


# ---------------------------------------------------------------------------
# Control endpoints
# ---------------------------------------------------------------------------
class TestControlEndpoints:
    def test_pause_resume(self, env):
        client, _, _, processor, _ = env
        assert client.post("/api/control/pause").json() == {"paused": True}
        assert processor.paused is True
        assert client.post("/api/control/resume").json() == {"paused": False}
        assert processor.paused is False

    def test_store_cap(self, env):
        client, store, *_ = env
        assert client.post("/api/control/store_cap", json={"cap": 2}).json() == {"store_cap": 2}
        assert len(store) == 2                       # trimmed immediately
        assert client.post("/api/control/store_cap", json={"cap": None}).json() == {"store_cap": None}

    def test_reset(self, env):
        client, store, _, _, dataset_dir = env
        result = client.post("/api/control/reset").json()
        assert result["reset"] is True
        assert result["files_removed"] == 3
        assert len(store) == 0
        assert list(dataset_dir.iterdir()) == []


# ---------------------------------------------------------------------------
# Export
# ---------------------------------------------------------------------------
class TestExport:
    def _export(self, env, macs):
        client, *_ = env
        res = client.post("/api/export", json={"macs": macs})
        return res

    def test_export_zip_structure(self, env):
        res = self._export(env, ["AA:BB:CC:DD:EE:FF", "11:22:33:44:55:66"])
        assert res.status_code == 200
        assert res.headers["content-type"] == "application/zip"
        zf = zipfile.ZipFile(io.BytesIO(res.content))
        names = zf.namelist()
        assert "metadata.json" in names
        iq_files = [n for n in names if n.startswith("data/")]
        assert len(iq_files) == 3
        # MAC in the filename has no separators
        assert any(n.startswith("data/AABBCCDDEEFF_") for n in iq_files)
        assert all(n.endswith(".npy") for n in iq_files)

    def test_export_metadata_fields(self, env):
        res = self._export(env, ["AA:BB:CC:DD:EE:FF"])
        zf = zipfile.ZipFile(io.BytesIO(res.content))
        meta = json.loads(zf.read("metadata.json"))
        assert len(meta) == 2
        entry = meta[0]
        for field in ("timestamp", "channel", "frequency", "pdu_type", "mac",
                      "length", "payload", "power_db", "iq_file", "iq_samples"):
            assert field in entry
        assert entry["iq_file"].startswith("data/")
        # the IQ payload inside the zip is loadable
        arr = np.load(zf.open(entry["iq_file"]))
        assert arr.shape == (64,)

    def test_export_errors(self, env):
        assert self._export(env, []).json() == {"error": "no devices selected"}
        assert self._export(env, ["FF:FF:FF:FF:FF:FF"]).json() == {"error": "no packets for the selected devices"}
