# Testing

## Unit tests

```bash
python -m pytest tests/ -q                              # run all
python -m pytest tests/ -v                              # verbose
python -m pytest tests/test_dsp.py -q                   # one file
python -m pytest tests/ --cov=ble --cov=web --cov-report=term-missing
python -m pytest tests/ --cov=ble --cov=web --cov-report=html
```

Suite layout (`tests/`):

| File | Covers |
|------|--------|
| `test_dsp.py` | bit helpers, de-whitening round-trips, CRC24 against scapy, PDU parsing, modulate→demodulate round-trips (sps 2/4, noise, inverted deviation, wrong channel), AA search, burst detection |
| `test_pipeline.py` | PacketStore (cap eviction, aggregation, fixed device order, export), Stats, Processor (decode, pause, error handling) |
| `test_sources.py` | synthetic packet validity, chunk shape/determinism, file replay for `.npy`/`.sc16`/`.fc32`, looping, format errors |
| `test_storage.py` | filename sanitization, background writer |
| `test_web.py` | all REST endpoints via FastAPI TestClient, ZIP export, control endpoints, path traversal |

Current coverage is ~86% overall; `ble/sources/usrp.py` is intentionally low —
its receive loop needs real hardware and is exercised manually.

## Performance tests

`perf/` contains a Locust suite simulating dashboard users (device list and
device detail polling) with a staged load shape:

```bash
pip install locust
locust -f perf/locustfile.py --headless -u 50 -r 10 -t 60s \
       --csv perf/results/run --host http://localhost:5000
```

Start the app first (any source; `--source synthetic` works without hardware).
See `perf/README.md` for scenario details and `perf/results/` for past runs.
