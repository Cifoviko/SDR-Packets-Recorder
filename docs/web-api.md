# Web API

Base URL: `http://localhost:5000`. All endpoints return JSON unless noted.

## Data

| Endpoint | Description |
|----------|-------------|
| `GET /api/devices` | All observed devices aggregated by MAC, in fixed first-seen order |
| `GET /api/devices/{mac}/packets` | Packets of one device, newest first. Query: `with_iq` (embed downsampled I/Q arrays), `limit`, `max_points` |
| `GET /api/messages` | Latest packets regardless of device |
| `GET /api/stats` | Counters: running, paused, channel, bursts, decoded, dropped, store_cap, errors |
| `GET /api/iq/{file}` | Raw I/Q of one packet as JSON arrays (downsampled) |
| `GET /dataset/{file}` | Download the raw `.npy` capture |

### Device summary fields

`mac`, `packets`, `first_seen`, `last_seen`, `pdu_types`, `channels`,
`last_payload`, `avg_interval` (seconds between transmissions),
`avg_power_db` (mean packet power).

## Control

| Endpoint | Description |
|----------|-------------|
| `POST /api/control/pause` | Pause capture (stream keeps draining, data is discarded) |
| `POST /api/control/resume` | Resume capture |
| `POST /api/control/reset` | Clear all packets and delete dataset files |
| `POST /api/control/store_cap` | Set in-memory packet retention; body `{"cap": 1000}` or `{"cap": null}` for unlimited |

## Dataset export

`POST /api/export` with body `{"macs": ["AA:BB:...", ...]}` returns a ZIP:

```
ble_dataset.zip
├── metadata.json        all message fields + IQ filename per packet
└── data/
    └── <MAC>_<timestamp_ms>.npy   raw complex128 IQ, MAC without separators
```

`metadata.json` entries contain: `timestamp`, `channel`, `frequency`,
`pdu_type`, `mac`, `length`, `payload`, `power_db`, `iq_samples`, `iq_file`.

Errors (empty selection, unknown MAC) return `{"error": "..."}` with HTTP 200.
