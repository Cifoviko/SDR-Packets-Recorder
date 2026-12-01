# Signal processing

All DSP lives in `ble/dsp.py` as pure functions without I/O dependencies, so
everything is offline-testable.

## Pipeline per processing window

1. **Energy burst detection** (`detect_bursts`)
   Smoothed power envelope, threshold relative to the median noise floor.
   Bursts that touch the buffer edge are left for the next window (guard zone).

2. **GFSK demodulation**
   Instantaneous frequency via `angle(x[n+1]·conj(x[n]))`, CFO removal by
   median subtraction (robust against unbalanced bit statistics).

3. **Access Address search** (`find_access_address`)
   Correlation of hard bits against the advertising Access Address
   `0x8E89BED6` pattern on all decimation phases; the correlation sign doubles
   as spectrum-inversion (polarity) detection. Up to 4 bit errors tolerated.

4. **De-whitening**
   LFSR x⁷ + x⁴ + 1, output taken from the MSB. Applied as one continuous
   stream over header + payload + CRC (re-seeding per field would corrupt the
   CRC). Per-channel seeds validated empirically against live traffic.

5. **CRC24 validation**
   Reflected LSB-first implementation (polynomial `0x00065B`, init `0x555555`),
   verified against scapy's `BTLE.compute_crc`. Only CRC-valid packets reach
   the store — this is the hard garbage filter.

6. **PDU parsing**
   Header type/length checks, address extraction for legacy advertising PDUs;
   `ADV_EXT_IND` (BLE 5 extended advertising) is accepted and reported as
   `N/A (ext)` since its address lives in the extended header.

## Modulation (synthetic source)

`modulate_gfsk` shapes NRZ with a Gaussian filter (BT=0.5) at 8 samples/symbol
and samples the phase at symbol-boundary instants, so the demodulator's
per-symbol averaging integrates frequency over exactly one symbol period.
A short alternating lead-in/extension removes filter transients at the edges.

## Practical notes

- 2 MSPS / 2 samples per symbol was chosen over 4 MSPS: halves USB and CPU
  load with no measurable decode-rate loss on real captures.
- Real over-the-air decode rate on a dense advertising band is ~55–60% of all
  energy bursts (the rest is Wi-Fi and other 2.4 GHz traffic — CRC filters it).
