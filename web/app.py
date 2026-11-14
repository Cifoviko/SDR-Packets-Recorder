"""FastAPI web layer: REST API and static UI.

Pure presentation layer - all state is injected via create_app(), so this
module has no side effects and no hardware dependencies.
"""

import io
import json
import os
import zipfile

import numpy as np
from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles


def create_app(store, stats, writer, processor, dataset_dir, static_dir):
    """Build the FastAPI application around shared state objects."""
    app = FastAPI(title="BLE Passive Identifier")

    # ------------------------------------------------------------------
    # Data endpoints
    # ------------------------------------------------------------------
    @app.get("/api/devices")
    def get_devices():
        """All observed devices aggregated by MAC address."""
        return store.devices()

    @app.get("/api/devices/{mac}/packets")
    def get_device_packets(mac: str, with_iq: bool = False, limit: int = 100, max_points: int = 512):
        """Packets of a single device, newest first.

        with_iq=true embeds downsampled raw I/Q arrays into every packet so the
        UI can render all signal plots in one request.
        """
        packets = [dict(m) for m in store.by_mac(mac, limit=limit)]
        if with_iq:
            for m in packets:
                safe = os.path.basename(m.get("iq_file", ""))
                path = os.path.join(dataset_dir, safe)
                if not os.path.isfile(path):
                    continue
                arr = np.load(path)
                stride = max(1, int(len(arr)) // max_points)
                x = arr[::stride]
                m["n_total"] = int(len(arr))
                m["i"] = [round(float(v), 5) for v in x.real]
                m["q"] = [round(float(v), 5) for v in x.imag]
        return packets

    @app.get("/api/messages")
    def get_messages():
        """All captured packets regardless of device, newest first."""
        return store.latest(200)

    @app.get("/api/stats")
    def get_stats():
        snap = stats.snapshot()
        snap["total_messages"] = len(store)
        snap["store_cap"] = store.cap
        snap["errors"] = snap["errors"] + [e for e in writer.errors if e not in snap["errors"]]
        return snap

    @app.get("/api/iq/{fname}")
    def get_iq_data(fname: str, max_points: int = 1024):
        """Raw IQ samples of a packet as JSON arrays (downsampled)."""
        safe = os.path.basename(fname)
        path = os.path.join(dataset_dir, safe)
        if not os.path.isfile(path):
            return {"error": "not found"}
        arr = np.load(path)
        stride = max(1, int(len(arr)) // max_points)
        x = arr[::stride]
        return {
            "n_total": int(len(arr)),
            "n": int(len(x)),
            "downsampled": stride > 1,
            "i": [round(float(v), 5) for v in x.real],
            "q": [round(float(v), 5) for v in x.imag],
        }

    @app.get("/dataset/{fname}")
    def get_dataset_file(fname: str):
        # basename() prevents path traversal outside the dataset directory
        safe = os.path.basename(fname)
        path = os.path.join(dataset_dir, safe)
        if not os.path.isfile(path):
            return {"error": "not found"}
        return FileResponse(path, media_type="application/octet-stream", filename=safe)

    # ------------------------------------------------------------------
    # Control endpoints
    # ------------------------------------------------------------------
    @app.post("/api/control/pause")
    def control_pause():
        processor.pause()
        return {"paused": True}

    @app.post("/api/control/resume")
    def control_resume():
        processor.resume()
        return {"paused": False}

    @app.post("/api/control/reset")
    def control_reset():
        """Drop all captured packets and delete dataset files."""
        store.clear()
        removed = 0
        for f in os.listdir(dataset_dir):
            if f.endswith(".npy"):
                os.remove(os.path.join(dataset_dir, f))
                removed += 1
        return {"reset": True, "files_removed": removed}

    @app.post("/api/control/store_cap")
    async def control_store_cap(req: Request):
        """Set the in-memory packet retention limit (null = unlimited)."""
        body = await req.json()
        cap = body.get("cap")
        store.set_cap(None if cap in (None, 0) else int(cap))
        return {"store_cap": store.cap}

    # ------------------------------------------------------------------
    # Dataset export
    # ------------------------------------------------------------------
    @app.post("/api/export")
    async def export_dataset(req: Request):
        """Build a ZIP dataset for the selected devices.

        Body: {"macs": ["AA:BB:...", ...]}
        Layout inside the ZIP:
            metadata.json        -- all message fields + IQ filename per packet
            data/<MAC>_<ts>.npy  -- raw IQ captures
        """
        body = await req.json()
        macs = set(body.get("macs", []))
        if not macs:
            return {"error": "no devices selected"}
        packets = store.export_packets(macs)
        if not packets:
            return {"error": "no packets for the selected devices"}

        buf = io.BytesIO()
        used_names = set()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
            metadata = []
            for m in packets:
                # MAC without separators + millisecond timestamp; a suffix guarantees uniqueness
                safe_mac = "".join(c for c in m["mac"] if c.isalnum())
                iq_name = f"data/{safe_mac}_{int(m['timestamp'] * 1000)}"
                candidate, k = iq_name, 2
                while candidate + ".npy" in used_names:
                    candidate = f"{iq_name}_{k}"
                    k += 1
                iq_name = candidate + ".npy"
                used_names.add(iq_name)

                src = os.path.join(dataset_dir, os.path.basename(m.get("iq_file", "")))
                if os.path.isfile(src):
                    zf.write(src, iq_name)
                entry = dict(m)
                entry["iq_file"] = iq_name
                metadata.append(entry)
            zf.writestr("metadata.json", json.dumps(metadata, indent=2))
        buf.seek(0)
        return Response(
            buf.read(),
            media_type="application/zip",
            headers={"Content-Disposition": 'attachment; filename="ble_dataset.zip"'},
        )

    app.mount("/", StaticFiles(directory=static_dir, html=True), name="static")
    return app
