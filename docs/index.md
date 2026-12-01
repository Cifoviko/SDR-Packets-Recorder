# SDR Packets Recorder

Passive BLE advertising sniffer built around a USRP B210 and a FastAPI web
interface. It captures raw IQ, finds packet bursts, demodulates GFSK,
de-whitens and CRC24-validates every candidate, then groups results into a
device-centric web UI with raw-signal plots and ZIP dataset export.

## Why

Most BLE sniffers decode packets but throw away the raw radio signal. This
project keeps **every decoded packet together with its raw IQ samples**, which
makes it suitable for dataset collection (RF fingerprinting, protocol research,
ML experiments) — not just packet counting.

## Highlights

- Passive capture on BLE advertising channels 37/38/39 (channel hopping)
- CRC24 as a hard validity filter: nothing garbage reaches the UI
- Device-centric UI: tiles per MAC address, per-device packet history,
  always-on signal plots
- Three interchangeable IQ sources behind one interface: live USRP, recorded
  file replay, synthetic traffic generator
- ZIP dataset export: `metadata.json` + raw IQ per packet
- 69 unit tests, ~86% coverage, Locust performance suite

## Pages

- [Architecture](architecture.md) — components and data flow
- [Signal processing](dsp.md) — detection, demodulation, whitening, CRC
- [IQ sources](sources.md) — USRP, file replay, synthetic
- [Web API](web-api.md) — REST endpoints
- [Dataset format](dataset.md) — on-disk and export layouts
- [Testing](testing.md) — unit and performance testing
- [API reference](api/index.md) — auto-generated from docstrings
