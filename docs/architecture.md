# Architecture

## Data flow

```
                 ┌─────────────────────────┐
                 │        IQ source        │
                 │ usrp / file / synthetic │
                 └───────────┬─────────────┘
                             │ Chunk(samples, channel, frequency)
                             ▼
                 ┌─────────────────────────┐
                 │       Processor         │  ble/pipeline.py
                 │  energy burst detect    │
                 │  GFSK demod + dewhiten  │  ble/dsp.py
                 │  CRC24 validation       │
                 └───────────┬─────────────┘
            ┌────────────────┼────────────────┐
            ▼                ▼                ▼
   ┌────────────────┐ ┌──────────────┐ ┌──────────────┐
   │  PacketStore   │ │DatasetWriter │ │    Stats     │
   │ metadata, cap  │ │ .npy to disk │ │ counters     │
   └───────┬────────┘ └──────────────┘ └──────┬───────┘
           └────────────────┬────────────────┘
                            ▼
                 ┌─────────────────────────┐
                 │       FastAPI app       │  web/app.py
                 │ REST API + static UI    │
                 └─────────────────────────┘
```

## Components

| Component | Module | Responsibility |
|-----------|--------|----------------|
| `Source` | `ble/sources/` | Yield `Chunk` objects (raw IQ tagged with BLE channel) |
| `Processor` | `ble/pipeline.py` | Consume chunks, detect bursts, decode, publish results |
| `PacketStore` | `ble/pipeline.py` | Thread-safe ring buffer of packet metadata + device aggregation |
| `DatasetWriter` | `ble/storage.py` | Background writer of raw IQ `.npy` files |
| `Stats` | `ble/pipeline.py` | Thread-safe counters and error log |
| Web app | `web/app.py` | REST API and static file serving; state is injected |

## Concurrency model

- **USRP recv thread** drains USB into a bounded queue (drop-oldest on overflow),
  so signal processing can never stall the USB stream.
- **Processing thread** (`Processor.run`) accumulates chunks and decodes bursts.
- **Writer thread** (`DatasetWriter`) persists `.npy` files off the hot path.
- **uvicorn** serves the API in the main thread; `access_log=False` is set on
  purpose — per-request logging measurably starved the UHD receive path.

## Configuration

All tunables live in `ble/config.py`: sample rate (2 MSPS, 2 samples/symbol),
channel list with frequencies, gain, hop interval, processing window sizes.
