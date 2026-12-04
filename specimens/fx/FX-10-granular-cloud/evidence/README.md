# FX-10 native receipts

The `.txt` receipts are actual local x86_64 Linux executions using GCC 14.2.0
(`Debian 14.2.0-19`). Assertions, independent grain/source-time numerical errors
and host-only benchmark values are distinct from target/USB qualification.
Exact source/binary identities and hosted target evidence are in the population
delivery workflow and artifact index.

```sh
g++ -std=c++17 -O2 -Wall -Wextra -Wpedantic -ffp-contract=off tests.cpp -o /tmp/fx10-tests
/tmp/fx10-tests
g++ -std=c++17 -O1 -g -fsanitize=address,undefined -fno-omit-frame-pointer -ffp-contract=off tests.cpp -o /tmp/fx10-sanitizers
ASAN_OPTIONS=detect_leaks=0 /tmp/fx10-sanitizers
```

The first local sanitizer invocation reached numerical completion but
LeakSanitizer terminated because this executor runs under ptrace. Local replay
sets `detect_leaks=0`; address/undefined sanitizers stay enabled. Leak checking is
**NOT-RUN locally**, not PASS. Read hosted sanitizer artifacts for their actual
configuration. No callback allocation exists in the implementation.

The nearest/linear comparison holds source PCM, rate (1.5x), position, envelope
and schedule constant. Its analytic quality reference is the original 997 Hz
sine used to generate PCM, before quantization. It is a quality tradeoff, not an
equal-quality optimization claim or a target speed result. Every WAV produced by
the population audition tool from this source is a native/offline render, not a
physical capture.

`negative-absolute-float-position.txt` preserves the independent-review failure:
incrementing an absolute float32 ring position accumulated audible source-time
error over long grains at non-dyadic playback rates. Peak errors reached 4,096
PCM codes at the tested 1.97123x forward rate, despite all reference reads lying
inside recorded history. This was a real DSP defect, not an oracle relaxation.
The repaired engine uses a split integer ring index/Q25 fraction, with a signed
Q25 step exactly representing every admitted float rate. The committed regression
uses four non-dyadic rates, both directions, 200,000 frames each, independent
double source-time arithmetic and a strict **1 PCM LSB** error gate. No prior
negative result is promoted into a pass; final receipts are separate executions.
