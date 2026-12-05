# Native WASAPI renderer timing

The QPC fields describe host-side event scheduling. They do not measure USB wire delivery, exact sample presentation, acoustic latency, or the physical audio clock.

| Field | Boundary |
|---|---|
| `stream_start_qpc_ticks` | `Stopwatch.GetTimestamp()` immediately before `IAudioClient.Start()` |
| `first_event_qpc_ticks` | First timestamp after a render-event wake |
| `last_event_qpc_ticks` | Timestamp of the last signalled render, required-drain, or optional-tail event |
| `last_required_drain_qpc_ticks` | Timestamp of the final requested post-source drain wake |
| `tail_wait_start_qpc_ticks` / `tail_wait_end_qpc_ticks` | Boundaries around the optional `WaitOne`; zero when disabled |
| `tail_wait_elapsed_qpc_ticks` | Exact QPC difference between optional-wait end and start; zero when disabled |
| `event_interarrival_total_qpc_ticks` | Exact sum of event timestamp deltas; equals last minus first event tick |
| `event_interarrival_mean_us` | Exact tick sum converted with `Stopwatch.Frequency`, divided by observed interval count |
| `event_interarrival_us` | Percentiles and maximum of individual deltas rounded to integer microseconds |
| `stream_end_qpc_ticks` | Timestamp after the requested waits and immediately before `IAudioClient.Stop()` |
| `qpc_frequency` | `Stopwatch.Frequency` for the host QPC clock |

`--drain-events` requests 2 through 32 required post-source event wakes; the default remains 2. `--tail-wait-ms` requests zero or one optional `WaitOne` after the required wakes; the supported range is 0 through 100 ms and the default is zero. Neither wait calls `IAudioRenderClient.GetBuffer`/`ReleaseBuffer` or submits additional source frames. A signalled optional wait adds one event to event accounting; a timeout adds no event and is separate from the required-drain timeout counter.

The optional wait is a diagnostic probe, not a production drain rule. Windows may schedule the return later than the requested timeout. The 7 ms physical probe returned on an additional WASAPI event after 9.971 ms and 10.077 ms in two runs. Preserve actual QPC duration and event count; do not label the requested timeout as the measured duration.

The renderer removes synchronous drain-wake logging from the measured boundary. Its stage summary is emitted after `IAudioClient.Stop()`. It checks the run deadline again after the optional wait. The Python wrapper requires exact source frame count and SHA-256, exact required-wake completion, complete event accounting, ordered event/stream QPC boundaries, and consistent optional-wait fields. Extra waits cannot promote a short or failed full-source verdict to PASS.

The Python wrapper converts the renderer QPC start to `perf_counter_ns` for relative HID arrival context. For ID 3 prefix localization it now issues ordered control `GET_REPORT(Input, 2)`, `GET_REPORT(Feature, 3)`, and `GET_REPORT(Input, 2)` requests on the same serialized HID handle. Both control Report 2 responses must bracket the ID 3 read and match the stopped generation. Periodic interrupt Report 2 arrivals alone are not accepted as a freshness bracket because they may have been buffered before the ID 3 read.

Historical receipts preserve their original fields and verdicts. Earlier 12-wake and three-wake-repeat prefix PASS assessments that lack the ordered control-read bracket are now **INCONCLUSIVE** under the current rule; the original receipts and earlier derived adjudication remain available as historical artifacts. The new [bounded-wait/control-bracket physical results](../../../../../evidence/UTL-01/physical/queue-diag-id3-tailwait7-control-bracket-20261205/README.md) retain three full-source FAIL results and two separately qualified target-prefix PASS results.

Three later [post-reset trials](../../../../../evidence/UTL-01/physical/queue-diag-id3-postreset-tailwait7-20261205/README.md) each passed the target prefix and failed the full source. A nominal 7 ms wait measured 5.575 ms/no event, 9.960 ms/no event and 9.937 ms/one event. The sub-requested interval remains unexplained; preserve the measured values without interpreting the parameter as a precise timer or drain guarantee.
