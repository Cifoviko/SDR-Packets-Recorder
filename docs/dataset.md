# Dataset format

## On-disk captures (`dataset/`)

Every CRC-valid packet is saved by the background `DatasetWriter` as

```
dataset/<timestamp_ms>_<MAC>_<PDU_TYPE>.npy
```

- numpy array of `complex128`, full burst window (packet plus guard margin)
- sample rate 2 MSPS (2 samples/symbol), matching the runtime configuration
- load with `numpy.load(path)`

Metadata for the same packets is served by the API (`/api/messages`,
`/api/devices/{mac}/packets`) while they fit in the in-memory store
(configurable cap, default 500, adjustable up to unlimited).

## ZIP export

`POST /api/export` for selected devices produces:

```
ble_dataset.zip
├── metadata.json
└── data/<MAC>_<timestamp_ms>.npy
```

`metadata.json` is an array ordered by capture time; each entry carries all
message fields plus `iq_file` pointing into `data/`. Filenames are unique
(MAC + millisecond timestamp, with a counter suffix on the rare same-ms
collision).

## Recordings for replay

`scripts/capture_iq.py` records raw wideband IQ for the file source:

```bash
python scripts/capture_iq.py 2.402e9 15 cap.npy          # 15 s at 2.402 GHz
python scripts/capture_iq.py 2.426e9 10 cap.sc16 --format sc16
```

`scripts/validate_dataset.py` runs the decoder over a folder of `.npy`
captures and reports per-type decode statistics.
