# SDR Packets Recorder

Passive Bluetooth Low Energy (BLE) advertising sniffer for the USRP B210.

The application streams raw IQ from the SDR, detects packet bursts, demodulates
GFSK, validates packets with CRC24 and presents them in a web interface: a map
of observed devices, per-device packet histories with raw signal plots, and a
one-click ZIP dataset export with all captured IQ.

No USRP at hand? Two built-in demo sources replay recorded captures or generate
fully valid synthetic BLE traffic.

## Features

- **Passive BLE capture** — energy burst detection, GFSK demodulation (1 Msym/s),
  de-whitening, CRC24 validation on advertising channels 37/38/39
- **Web UI** — device tiles aggregated by MAC (first/last seen, packet count,
  average interval, signal power), pause/resume/reset controls
- **Device view** — every packet with metadata, downloadable raw IQ and an
  always-on I/Q + envelope signal plot
- **Dataset export** — select devices, download a ZIP with `metadata.json` and
  raw IQ files (`data/<MAC>_<timestamp>.npy`)
- **Three IQ sources** — live USRP B210, recorded-file replay (`.npy` / `.sc16` / `.fc32`),
  synthetic BLE traffic generator
- **Tested** — 69 unit tests, ~86% coverage, Locust performance suite

## Quickstart

Requirements: Python 3.12, for live capture a USRP B210 with UHD installed.

```bash
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt

# demo without hardware: synthetic BLE traffic
python main.py --source synthetic --hop

# demo without hardware: replay a bundled real capture
python main.py --source file

# live capture from a USRP B210 (RX2 antenna), hopping 37/38/39
python main.py
```

Open http://localhost:5000

Useful flags: `--no-hop --channel 38`, `--port 5001`, `--pps 50` (synthetic
rate), `--speed 2.0` (replay speed), `--no-loop`. See `python main.py --help`.

## Project layout

```
main.py               entrypoint: argparse, wiring, uvicorn
ble/
  config.py           global constants (rates, channels, directories)
  dsp.py              DSP core: demodulation, de-whitening, CRC24, PDU parsing,
                      GFSK modulation (no I/O dependencies)
  pipeline.py         Processor (source -> bursts -> decoded packets),
                      PacketStore, Stats
  storage.py          DatasetWriter (background .npy writer)
  sources/            Chunk + Source interface; USRP, file replay, synthetic
web/
  app.py              FastAPI factory (REST API, state injected)
  static/index.html   web UI
scripts/              capture_iq.py, validate_dataset.py
tests/                pytest unit suite
perf/                 Locust web performance tests
samples/              bundled real capture for offline replay
docs/                 mkdocs documentation source
```

Data flow: `Source.chunks()` → `Processor` (detect/decode/CRC) →
`PacketStore` + `DatasetWriter` → web layer reads both.

## Desktop app

The app can be packaged as a single executable with a native window (no
browser, no command line):

```bash
pip install pyinstaller pywebview
bash scripts/build_app.sh        # -> dist/SDRPacketsRecorder (~180 MB)
```

Run it by double-click or from a terminal — it opens a desktop window with the
full UI. Useful flags: `--source synthetic|file|usrp`, `--no-window` (browser
mode), `--port`. Captured packets are stored in `dataset/` next to the
executable. On machines without a USRP, use `--source synthetic` or
`--source file`; live capture requires UHD installed on the host.

## Documentation

Full docs live in `docs/` and build with mkdocs:

```bash
pip install mkdocs mkdocs-material mkdocstrings
mkdocs serve   # http://localhost:8000
```

## Testing

```bash
python -m pytest tests/ -q                              # unit tests
python -m pytest tests/ --cov=ble --cov=web             # with coverage
locust -f perf/locustfile.py --headless -u 50 -r 10     # web perf test
```

## License

MIT — see [LICENSE](LICENSE).
