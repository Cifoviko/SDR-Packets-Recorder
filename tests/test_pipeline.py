"""Unit tests for ble.pipeline: PacketStore, Stats and Processor."""

import threading
import time

import numpy as np

from ble.pipeline import PacketStore, Processor, Stats
from ble.storage import DatasetWriter

from conftest import FakeSource, make_packet_iq, noise_chunk


def make_msg(mac, ts, channel=37, power=-20.0):
    return {
        "timestamp": ts,
        "channel": channel,
        "frequency": 2.402e9,
        "pdu_type": "ADV_IND",
        "mac": mac,
        "length": 9,
        "payload": "020106",
        "power_db": power,
        "iq_file": f"/dataset/{int(ts*1000)}_{mac.replace(':','_')}_ADV_IND.npy",
        "iq_samples": 700,
    }


# ---------------------------------------------------------------------------
# PacketStore
# ---------------------------------------------------------------------------
class TestPacketStore:
    def test_add_and_cap_eviction(self):
        store = PacketStore(cap=3)
        for i in range(5):
            store.add(make_msg("AA:AA:AA:AA:AA:AA", 1000 + i))
        assert len(store) == 3
        latest = store.latest(10)
        assert latest[0]["timestamp"] == 1004   # newest first

    def test_latest_order_and_limit(self):
        store = PacketStore()
        for i in range(10):
            store.add(make_msg("AA:AA:AA:AA:AA:AA", i))
        assert [m["timestamp"] for m in store.latest(3)] == [9, 8, 7]

    def test_devices_aggregation(self):
        store = PacketStore()
        store.add(make_msg("AA:AA:AA:AA:AA:AA", 1000))
        store.add(make_msg("AA:AA:AA:AA:AA:AA", 1002, power=-10.0))
        store.add(make_msg("BB:BB:BB:BB:BB:BB", 1001, channel=38))
        devices = store.devices()
        assert [d["mac"] for d in devices] == ["AA:AA:AA:AA:AA:AA", "BB:BB:BB:BB:BB:BB"]
        a = devices[0]
        assert a["packets"] == 2
        assert a["avg_interval"] == 2.0
        assert a["avg_power_db"] == -15.0
        assert devices[1]["avg_interval"] is None

    def test_device_order_fixed_and_new_appended(self):
        store = PacketStore(cap=2)   # heavy eviction
        store.add(make_msg("AA:AA:AA:AA:AA:AA", 1))
        store.add(make_msg("BB:BB:BB:BB:BB:BB", 2))
        store.add(make_msg("CC:CC:CC:CC:CC:CC", 3))
        macs = [d["mac"] for d in store.devices()]
        # AA was evicted from items but its slot is retained; CC appended last
        assert macs == ["BB:BB:BB:BB:BB:BB", "CC:CC:CC:CC:CC:CC"]
        store.add(make_msg("DD:DD:DD:DD:DD:DD", 4))
        assert [d["mac"] for d in store.devices()][-1] == "DD:DD:DD:DD:DD:DD"

    def test_by_mac_and_export_packets(self):
        store = PacketStore()
        store.add(make_msg("AA:AA:AA:AA:AA:AA", 3))
        store.add(make_msg("BB:BB:BB:BB:BB:BB", 2))
        store.add(make_msg("AA:AA:AA:AA:AA:AA", 1))
        by_mac = store.by_mac("AA:AA:AA:AA:AA:AA")
        assert [m["timestamp"] for m in by_mac] == [3, 1]     # newest first
        exported = store.export_packets({"AA:AA:AA:AA:AA:AA"})
        assert [m["timestamp"] for m in exported] == [1, 3]   # oldest first
        exported[0]["payload"] = "mutated"                     # copies, not references
        assert store.by_mac("AA:AA:AA:AA:AA:AA")[-1]["payload"] == "020106"

    def test_set_cap_trims_immediately(self):
        store = PacketStore(cap=10)
        for i in range(10):
            store.add(make_msg("AA:AA:AA:AA:AA:AA", i))
        store.set_cap(4)
        assert len(store) == 4
        assert store.latest(1)[0]["timestamp"] == 9
        store.set_cap(None)   # unlimited
        for i in range(10):
            store.add(make_msg("AA:AA:AA:AA:AA:AA", 100 + i))
        assert len(store) == 14

    def test_clear_resets_everything(self):
        store = PacketStore()
        store.add(make_msg("AA:AA:AA:AA:AA:AA", 1))
        store.clear()
        assert len(store) == 0
        assert store.devices() == []


# ---------------------------------------------------------------------------
# Stats
# ---------------------------------------------------------------------------
class TestStats:
    def test_snapshot_and_counters(self):
        stats = Stats()
        stats.inc("bursts", 5)
        stats.set("channel", 39)
        snap = stats.snapshot()
        assert snap["bursts"] == 5
        assert snap["channel"] == 39
        assert snap["paused"] is False

    def test_errors_capped(self):
        stats = Stats()
        for i in range(30):
            stats.add_error(f"e{i}")
        snap = stats.snapshot()
        assert len(snap["errors"]) == 5
        assert snap["errors"] == ["e25", "e26", "e27", "e28", "e29"]


# ---------------------------------------------------------------------------
# Processor
# ---------------------------------------------------------------------------
def _chunks_with_packets(count, channel=37):
    chunks = []
    for _ in range(count):
        n = 16384
        rng = np.random.default_rng(21)
        chunk = (0.005 / np.sqrt(2)) * (rng.standard_normal(n) +
                                        1j * rng.standard_normal(n))
        pkt = make_packet_iq() * 0.2
        chunk[5000:5000 + len(pkt)] += pkt
        chunks.append((chunk.astype(np.complex64), channel))
    return chunks


class TestProcessor:
    def _build(self, chunks, tmp_path):
        source = FakeSource(chunks)
        store = PacketStore()
        stats = Stats()
        writer = DatasetWriter(str(tmp_path))
        return Processor(source, store, writer, stats), store, stats

    def test_decodes_and_stores(self, tmp_path):
        proc, store, stats = self._build(_chunks_with_packets(3), tmp_path)
        proc.run()   # FakeSource is finite -> run() returns
        assert stats.snapshot()["decoded"] == 3
        assert len(store) == 3
        msg = store.latest(1)[0]
        assert msg["mac"] == "AC:23:45:67:89:AB"
        assert msg["power_db"] < 0
        # dataset file was queued for writing
        deadline = time.time() + 3
        import os
        while time.time() < deadline:
            if msg["iq_file"].split("/")[-1] in os.listdir(tmp_path):
                break
            time.sleep(0.05)
        assert msg["iq_file"].split("/")[-1] in os.listdir(tmp_path)

    def test_paused_discards_everything(self, tmp_path):
        proc, store, stats = self._build(_chunks_with_packets(2), tmp_path)
        proc.pause()
        proc.run()
        assert len(store) == 0
        assert stats.snapshot()["decoded"] == 0
        assert stats.snapshot()["paused"] is True
        proc.resume()
        assert stats.snapshot()["paused"] is False

    def test_source_error_reported(self, tmp_path):
        class BadSource(FakeSource):
            def chunks(self):
                yield from super().chunks()
                raise RuntimeError("boom")
        source = BadSource(_chunks_with_packets(1))
        store, stats = PacketStore(), Stats()
        proc = Processor(source, store, DatasetWriter(str(tmp_path)), stats)
        proc.run()
        assert stats.snapshot()["running"] is False
        assert any("boom" in e for e in stats.snapshot()["errors"])
