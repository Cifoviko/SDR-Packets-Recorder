# BLE Passive Identifier

Passive BLE advertising sniffer: USRP B210 -> energy burst detection -> GFSK
demodulation -> dewhitening -> CRC24 validation -> raw IQ dataset + web UI.

## Structure

```
main.py               entrypoint: argparse, wiring, uvicorn
ble/
  config.py           global constants (rates, channels, directories)
  dsp.py              DSP core: demodulation, dewhitening, CRC24, PDU parsing,
                      GFSK modulation (no I/O dependencies, offline-testable)
  pipeline.py         Processor (source -> bursts -> decoded packets),
                      PacketStore, Stats
  storage.py          DatasetWriter (background .npy writer)
  sources/
    base.py           Chunk dataclass + Source interface
    usrp.py           live USRP B210 source (recv thread + channel hopping)
    iqfile.py         recorded IQ file replay (.npy/.sc16/.fc32)
    synthetic.py      generated valid BLE traffic (no hardware needed)
web/
  app.py              FastAPI factory (routes only, state is injected):
                      /api/devices - devices aggregated by MAC
                      /api/devices/{mac}/packets - packets of one device
                      /api/iq/{file} - raw IQ samples as JSON (for plotting)
                      /api/control/{pause,resume,reset} - capture control
                      /api/control/store_cap - in-memory packet retention limit
                      POST /api/export - ZIP dataset for selected MACs
                      (metadata.json + data/<MAC>_<ts>.npy, MAC without separators)
  static/index.html   web UI: main screen (device list + pause/reset buttons)
                      and per-device screen with raw signal plots
scripts/
  capture_iq.py       record raw IQ from the B210
  validate_dataset.py offline DSP validation over dataset/*.npy
  build_app.sh        PyInstaller one-file desktop build (dist/SDRPacketsRecorder)
dataset/              decoded packet IQ captures (.npy, complex128)
samples/              bundled recording for offline replay
tests/                pytest unit suite (venv/bin/python -m pytest tests/ -q):
                      test_dsp (bit helpers, whitening, CRC vs scapy, mod/demod
                      round-trips, burst detection), test_pipeline (PacketStore,
                      Stats, Processor), test_sources (synthetic + file replay),
                      test_storage, test_web (API via FastAPI TestClient)
perf/                 Locust web performance tests:
                      locustfile.py (BleObserver/BleOperator user scenarios +
                      BleLoadShape staged load profile), README.md (run
                      instructions), results/ (CSV output of test runs)
```

Data flow: `Source.chunks()` -> `Processor` (detect/decode/CRC) ->
`PacketStore` + `DatasetWriter` -> `web` reads both.

## Run

```
venv/bin/python main.py                      # live USRP B210, hop 37/38/39
venv/bin/python main.py --no-hop --channel 38
venv/bin/python main.py --source synthetic --hop    # fake data, no hardware
venv/bin/python main.py --source file               # replay bundled sample
```

Web UI: http://localhost:5000
