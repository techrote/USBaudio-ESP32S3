# TTS CDC control protocol

ASCII lines, maximum 383 bytes excluding newline. Commands are processed from a fixed four-entry queue. Overflow is rejected rather than allocating memory.

- `SAY <text>` — bounded ASCII English-oriented normalization/G2P then synthesis.
- `PHON <symbols>` — explicit space-separated symbols such as `HH EH1 L OW`. Stress suffixes `0..2` are accepted.
- `RATE <50..200>` — duration scale in percent; 100 is nominal.
- `PITCH <-1200..1200>` — global pitch offset in cents.
- `STRESS <50..200>` — stress emphasis amount.
- `VOICE <0..3>` — engine-specific base voice register.
- `CANCEL` — stop the current utterance.
- `STATUS` — engine identity, settings, bounded transport counters and state size.
- `HELP` — command synopsis.

Responses begin `OK` or `ERR`. The protocol is intentionally narrow and version 1 is not a repository-wide ABI.
