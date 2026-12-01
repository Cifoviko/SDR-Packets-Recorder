# IQ sources

All sources implement one interface (`ble/sources/base.py`): `chunks()` yields
`Chunk(samples, channel, frequency)` — complex64 IQ tagged with the BLE channel
it was captured on. This makes sources fully interchangeable.

## USRP B210 (`ble/sources/usrp.py`)

Live stream via UHD.

- 2 MSPS, RX2 antenna, configurable gain (default 50)
- Hops across advertising channels 37/38/39 every 2 s (retuning briefly drops
  the stream, hence the long dwell); `--no-hop --channel N` pins one channel
- A dedicated receive thread drains USB into a bounded queue and drops the
  oldest chunk on overflow, so the USB FIFO never backs up
- Large USB FIFO (`num_recv_frames=256`) tolerates CPU spikes

## File replay (`ble/sources/iqfile.py`)

Replays a recording as if it were live traffic. Formats:

| Format | Description |
|--------|-------------|
| `.npy` | numpy complex64/complex128 (as saved by `scripts/capture_iq.py`) |
| `.sc16` | raw interleaved int16 I/Q, full scale = 32768 |
| `.fc32` | raw complex64 float32 |

Replay is paced to realtime by default (`--speed` to change, `--no-realtime`
to run as fast as possible) and loops (`--no-loop` to stop at the end).
The bundled `samples/ch37_2s_2msps.sc16` lets you try the full app with no
hardware:

```bash
python main.py --source file
```

## Synthetic traffic (`ble/sources/synthetic.py`)

Generates a realistic BLE advertising environment entirely in software:
noise floor plus GFSK-modulated advertising packets with valid CRC and
whitening, random static MACs, plausible AD structures (flags, manufacturer
data, service data, local names), random amplitude and carrier offset.

Packets are produced by the same DSP code that decodes real traffic, so the
whole pipeline — detection, demodulation, de-whitening, CRC, parsing, storage,
UI — is exercised end to end:

```bash
python main.py --source synthetic --hop --pps 50 --seed 42
```
