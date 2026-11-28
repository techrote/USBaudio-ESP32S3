---
id: RAG-COMPUTE-TRANSPORT
version: 1.0.0
status: DRAFT-HOLD
as_of: 2026-11-28
---
# Transport and heterogeneous computational expansion

## RCT-001 — Radio documented capabilities and evidence

DOCUMENTED: [ESP-NOW IDF v5.5](https://docs.espressif.com/projects/esp-idf/en/v5.5/esp32s3/api-reference/network/esp_now.html): default 1 Mbps, v1 max 250 B, v2 max 1470 B; mixed v1 reception of v2 limited to 250 B and larger packets may fail/truncate depending implementation. Same channel and application acknowledgment/idempotency where needed. MAC success != application acceptance; broadcast no unicast delivery ACK. Callbacks are Wi-Fi task context; enqueue compact work, no lengthy processing. Do not model nominal PHY rate as useful payload throughput.

Upstream [Wi-Fi guide v5.5.5](https://docs.espressif.com/projects/esp-idf/en/v5.5.5/esp32s3/api-guides/wifi.html) reports S3 laboratory UDP 30 Mbit/s in each direction and shield-box UDP RX/TX 88/98 Mbit/s, test iperf commit 15575346, distinct lab contexts. PHYSICAL-REPORTED vendor figures, not reproduced here; not simultaneous duplex or CYD workload. This is evidence that Diviner's 138–151 kB/s paced application observations are not hardware maxima, not evidence that a real-time PCM bridge will attain iperf throughput. Diviner failed-plan/conditional RTT evidence remains RCE-004. Classic Wi-Fi/BLE coexistence and S3/C3 shared radio scheduling affect deadlines. GATT payload depends on negotiated ATT MTU, data length, connection interval, packets/event, direction and notifications/indications; no usable physical GATT result in Diviner (startup failure). Exact BLE-controller transport ceilings and MTU/interval matrix remain NOT-RUN. Neither BLE PHY nor Wi-Fi nominal rates are deterministic audio capacity.

## RCT-002 — UART, SPI and I2S serialization

DOCUMENTED: [UART IDF v5.5.6](https://docs.espressif.com/projects/esp-idf/en/v5.5.6/esp32s3/api-reference/peripherals/uart.html) supports independently configured S3 UARTs, hardware flow control and configurable clock; requested baud can differ from actual. 8N1 transports ten line bits per payload byte (before protocol). USB UART bridge, hardware line and software queue have different limits. Use actual readback and error counters.

DOCUMENTED: [SPI master IDF v5.5.6](https://docs.espressif.com/projects/esp-idf/en/v5.5.6/esp32s3/api-reference/peripherals/spi_master.html). Driver reports example ~2 us DMA list setup, 1-byte interrupt-DMA ~26 us, polling-DMA ~11 us under particular IRAM settings. These are vendor examples, not peer RPC measured. Small transactions can be dominated by interval overhead, GPIO-matrix routing and slave readiness. Batch payloads, measure full bidirectional command/data/turnaround, queue and transaction jitter. SPI clock does not directly specify application service rate.

DOCUMENTED: [I2S IDF v5.5.1](https://docs.espressif.com/projects/esp-idf/en/v5.5.1/esp32s3/api-reference/peripherals/i2s.html). DMA buffer bytes = frame count × slot count × slot bit width / 8. Read/write calls can block on DMA/queue; measure completion, not just acceptance. For 48k stereo with 32-bit slots, BCLK=3.072 MHz (DERIVED); sample word can be 16 bits within wider slots. Verify clock master/slave, framing, pin mux, common reference and driver mode before electrical connection. Not equivalent to USB feedback, no implied synchronized independent clocks.

## RCT-003 — Architecture of offload versus expansion

DERIVED/PROPOSED: start with matched resident-state jobs, compact result and initiator clock timestamps, explicit deadline and fallback. See RCM-004. Synchronous remote acceleration requires local work saved to exceed total dispatch/transport/compute/return/apply cost. Concurrent peer-generated state/events may provide extra functionality without any single-job acceleration. Network service is shared and cannot scale with nodes by assumption. Measure local CPU released, delivered useful jobs and audio/display deadline behavior simultaneously; compare same output/quality, not kernel speed alone. One extra S3, C3 and two CYDs remain distinct candidates. C3 integer/control workloads are hypotheses until measured, not a blanket slower/faster claim. Host USB bulk offload is not hard real-time nor an automatic win over a PC CPU. Compare endpoint isolation, hub/TT/root controller topology, host CPU, independent device clocks and aggregate throughput before scaling.

## RCT-004 — PCM buffering and SDR boundaries

HOST-REPRODUCED counter audit RCE-002: 50/195 measured windows; even the best observed matched S3 PCM cohort at 24 kHz stereo 32 frames had roughly 11–13% nonconcealed source deficit. No valid one-way latency. RCM-005 stochastic model separates sender capacity drops, packet loss, late arrivals and concealment. It does not fit unknown jitter/loss distributions to these deficits, nor assume all failures were RF. More buffering cannot compensate for sustained rate mismatch; compare packet header/fragment overhead, max queue age, recovery and actual rendered waveform. Wireless controls/peer-local synthesis remain separate from continuous streaming. RCE-005 finite SDR header and BER arithmetic not usable as continuous transport capacity; no RF hardware activity authorized. The WiDAC work remains an independent reference, not a mandated component.
