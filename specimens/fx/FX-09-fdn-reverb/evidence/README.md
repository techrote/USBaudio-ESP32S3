# FX-09 native receipts

The `.txt` files here are actual local executions on x86_64 Linux with GCC
14.2.0 (`Debian 14.2.0-19`), not ESP32 execution. They contain assertion results,
algorithm-specific numerical measurements and host-only timings. Timings vary
with load and instrumentation. Target/hosted artifacts are indexed separately by
the population delivery workflow with exact source and binary identities.

```sh
g++ -std=c++17 -O2 -Wall -Wextra -Wpedantic -ffp-contract=off tests.cpp -o /tmp/fx09-tests
/tmp/fx09-tests
g++ -std=c++17 -O1 -g -fsanitize=address,undefined -fno-omit-frame-pointer -ffp-contract=off tests.cpp -o /tmp/fx09-sanitizers
ASAN_OPTIONS=detect_leaks=0 /tmp/fx09-sanitizers
```

Address/undefined sanitizers remain enabled. LeakSanitizer's first local attempt
terminated after the tests with `LeakSanitizer does not work under ptrace`; leak
checking is therefore **NOT-RUN locally**, not PASS. The effects perform no
dynamic allocation, but this does not replace that gate. Hosted sanitizer logs
must be read for their own environment and settings.

`native-initial-oracle-negative.txt` retains an initial 17/20 outcome. The
independent oracle incorrectly treated coefficient-zero all-passes as immediate
identity paths. They are pure delays: 516 frames on the left, 636 on the right.
The corrected oracle adds those independently derived input delays. The original
DSP timing was preserved. Final comparison checks the whole two-second impulse
trajectory and an explicit 2009-frame first return.

No recording in this directory is a physical USB capture. RT60 values are
reverse-integrated numerical impulse-energy estimates, fitting -5 to -25 dB and
extrapolating linearly to -60 dB. The undamped fit is checked against its 1.8 s
design; preset estimates also include their different damping and early paths.
