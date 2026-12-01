#!/usr/bin/env python3
"""SDR Packets Recorder - application entrypoint.

Examples:
    # live capture from a USRP B210 (default)
    venv/bin/python main.py

    # same but stay on one channel
    venv/bin/python main.py --no-hop --channel 38

    # no hardware: replay a recorded capture (loops in realtime)
    venv/bin/python main.py --source file --file samples/ch37_2s_2msps.sc16

    # no hardware: fully synthetic generated BLE traffic
    venv/bin/python main.py --source synthetic --hop

    # native desktop window instead of a browser tab
    venv/bin/python main.py --window
"""

import argparse
import os
import sys
import threading
import time
import urllib.request

import uvicorn

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from ble import config
from ble.pipeline import PacketStore, Processor, Stats
from ble.sources import make_source
from ble.storage import DatasetWriter
from web.app import create_app


def build_source(args):
    """Create the IQ source selected by command line arguments."""
    if args.source == "usrp":
        channels = ((args.channel, config.channel_freq(args.channel)),) if not args.hop else config.CHANNELS
        return make_source("usrp", channels=channels)

    if args.source == "file":
        path = args.file or os.path.join(config.SAMPLES_DIR, "ch37_2s_2msps.sc16")
        return make_source("file", path=path, channel=args.channel,
                           loop=args.loop, realtime=not args.no_realtime, speed=args.speed)

    return make_source("synthetic", channel=args.channel, hop=args.hop,
                       packets_per_sec=args.pps, realtime=not args.no_realtime,
                       seed=args.seed, num_devices=args.devices)


def _webview_available():
    try:
        import webview  # noqa: F401
        return True
    except ImportError:
        return False


def run_window(app, port):
    """Serve the API in a background thread and show a native desktop window."""
    import webview

    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port,
                                           log_level="warning", access_log=False))
    threading.Thread(target=server.run, daemon=True).start()
    for _ in range(100):                      # wait for the server to come up
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{port}/api/stats", timeout=0.2)
            break
        except Exception:                     # noqa: BLE001 - not up yet
            time.sleep(0.1)
    webview.create_window("SDR Packets Recorder", f"http://127.0.0.1:{port}",
                          width=1280, height=800, min_size=(900, 600))
    webview.start()
    server.should_exit = True


def main():
    parser = argparse.ArgumentParser(description="BLE Passive Identifier")
    parser.add_argument("--source", choices=["usrp", "file", "synthetic"], default="usrp",
                        help="IQ source: live USRP (default), recorded file, or synthetic traffic")
    parser.add_argument("--file", default=None,
                        help="path to an IQ recording for --source file (.npy/.sc16/.fc32)")
    parser.add_argument("--channel", type=int, default=37,
                        help="BLE advertising channel for file/synthetic sources and --no-hop mode")
    parser.add_argument("--hop", action=argparse.BooleanOptionalAction, default=True,
                        help="hop across advertising channels 37/38/39 (default: on)")
    parser.add_argument("--loop", action=argparse.BooleanOptionalAction, default=True,
                        help="loop the file replay (default: on)")
    parser.add_argument("--speed", type=float, default=1.0,
                        help="file replay speed multiplier (default: 1.0 = realtime)")
    parser.add_argument("--no-realtime", action="store_true",
                        help="replay/generate as fast as possible instead of pacing to realtime")
    parser.add_argument("--pps", type=float, default=30.0,
                        help="synthetic source: packets per second (default: 30)")
    parser.add_argument("--devices", type=int, default=8,
                        help="synthetic source: number of persistent virtual devices (default: 8)")
    parser.add_argument("--seed", type=int, default=None, help="synthetic source RNG seed")
    parser.add_argument("--port", type=int, default=config.WEB_PORT, help="web server port")
    parser.add_argument("--window", action=argparse.BooleanOptionalAction, default=None,
                        help="native desktop window instead of a browser (default: auto - on when packaged)")
    args = parser.parse_args()

    source = build_source(args)
    store = PacketStore()
    stats = Stats()
    writer = DatasetWriter(config.DATASET_DIR)
    processor = Processor(source, store, writer, stats)

    threading.Thread(target=processor.run, daemon=True).start()

    app = create_app(store, stats, writer, processor, config.DATASET_DIR, config.STATIC_DIR)
    use_window = args.window if args.window is not None else (
        getattr(sys, "frozen", False) and _webview_available())
    if use_window:
        if not _webview_available():
            print("[!] pywebview is not installed, falling back to browser mode")
        else:
            print(f"[*] Desktop window on port {args.port} (source: {source.description})")
            run_window(app, args.port)
            return
    print(f"[*] Web UI: http://localhost:{args.port}  (source: {source.description})")
    # access_log=False: per-request logging was measured to starve the UHD recv path
    uvicorn.run(app, host="0.0.0.0", port=args.port, log_level="info", access_log=False)


if __name__ == "__main__":
    main()
