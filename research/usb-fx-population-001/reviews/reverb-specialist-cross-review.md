# Independent FX-05 / FX-06 and firmware integration review

Reviewer: reverb/granular implementation specialist, independently examining the
delay/modulation specialist's code and the orchestrator's firmware adapter.
Date: 2026-11-28. Scope: native source/tests and actual precursor/repaired ESP32-S3 ELFs.
No physical devices were accessed. **Physical USB streaming remains NOT-RUN.**

## Disposition

FX-05 and FX-06 have substantive, distinct DSP implementations with meaningful
native oracles. No remaining DSP source blocker was found in the reviewed
headers. The author repaired a genuine PCM feedback limit cycle before this
review completed, retained its negative receipt and added a long-tail test.

**A blocking target integration defect was found in the first FX-05 build.**
Lifecycle wrappers were absent from the linked firmware, and the close callback
was spelled incorrectly. Consequently the adapter's streaming-active flags
could never become true, although the native callback harness and descriptor
audit passed. This initial artifact must not be described as a usable effects
firmware or a successful streaming candidate. The orchestrator repaired the
adapter and added a target call-site gate. Independent inspection of repaired
source `b329af327e3d505864586b0a8a99b5d8a015707a` now **closes this compiled
linkage defect**, as recorded below. Physical streaming is still NOT-RUN.

## Blocking finding: target lifecycle callbacks bypassed the adapter

Artifact source: `8781379d344a8a83aba5bb6d73c58aa3c59804de`.
FX-05 ELF SHA-256:
`77f777c4fe5f8e5f540ddb189f601b4da396a740a26697622233c295d27b9f36`.
Application SHA-256:
`b6960a1357f68c58606bf21bbad158b57f70ebf3ac11c7a4a33831201b31f6fa`.
The orchestrator downloaded the artifact and checked its ZIP digest against
GitHub; this reviewer inspected the actual extracted ELF, map and disassembly.

Executed inspection:

```sh
readelf -sW /tmp/fx05-first-target/fx05_uac.elf | rg 'tud_audio_set_itf|audiod_control_xfer_cb'
rg -n '__wrap_tud_audio_set_itf|tud_audio_set_itf_close_ep_cb|<audiod_control_xfer_cb>' /tmp/fx05-first-target/disassembly.txt
rg -n -C3 '__wrap_tud_audio_set_itf' /tmp/fx05-first-target/fx05_uac.map
```

Observed compiled call sites:

```text
audiod_control_xfer_cb at 0x4200b3ac
  0x4200b48a: call8 0x4200a10c <tud_audio_set_itf_close_ep_cb>
  0x4200b4dd: call8 0x4200a10c <tud_audio_set_itf_close_ep_cb>
  0x4200b595: call8 0x4200a14c <tud_audio_set_itf_cb>
```

Neither `__wrap_tud_audio_set_itf_cb` nor the proposed close wrapper existed in
the ELF symbol table or disassembly. Their literal/text sections appeared only
at address zero in the map's discarded sections. The source had added
`target_link_options(... INTERFACE ...)` to the component library, but the
required link behavior did not reach the delivered ELF.

The second defect was independent: the source used
`tud_audio_set_itf_close_EP_cb`; the actual pinned stack exports
`tud_audio_set_itf_close_ep_cb`, with lowercase `ep`. A build can succeed while
the misspelled unused wrapper is removed by section garbage collection.

`State::ready()` requires both `input_active` and `output_active`. Only the
specimen lifecycle adapter updates those fields after mounting resets them.
Direct calls to the component originals therefore leave `ready()` false:
playback is discarded and capture produces silence. This implication follows
from compiled control flow and adapter source; no physical run was invented.

Minimal corrective requirements communicated immediately to root:

- Match the actual lowercase close callback name in source, link options and
  native harness.
- Propagate adapter linkage to the final ESP-IDF executable and inspect the
  resulting control callback call sites.
- Require both public lifecycle paths to reach the adapter, and require each
  adapter path to delegate to the pinned component original.
- Preserve this failed artifact/analysis and rerun the exact repaired source.

GNU `--wrap` only redirects undefined references. If TinyUSB's same-object weak
default callback definitions prevent wrapping even with final link flags, a
source-unmodified alternative is component-local compilation renaming of its two
strong callbacks, plus normal public callback definitions in the specimen that
delegate to those renamed originals. The target call-site gate, not a CMake
assertion or symbol name alone, determines success.

## Executed native cross-checks

Compiler: GCC 14.2.0 (`Debian 14.2.0-19`), x86_64 Linux. All commands below exited
zero. The full compiler/source workload is native only.

```sh
g++ -std=c++17 -O2 -Wall -Wextra -Wpedantic -ffp-contract=off specimens/fx/FX-05-stereo-delay/tests.cpp -o /tmp/cross-fx05-tests
/tmp/cross-fx05-tests
g++ -std=c++17 -O2 -Wall -Wextra -Wpedantic -ffp-contract=off specimens/fx/FX-06-orbit-modulation/tests.cpp -o /tmp/cross-fx06-tests
/tmp/cross-fx06-tests
g++ -std=c++17 -O2 -Ispecimens/fx/FX-05-stereo-delay/firmware/main tools/fx_population/transport_tests.cpp -o /tmp/cross-fx05-transport
/tmp/cross-fx05-transport
g++ -std=c++17 -O2 -Ispecimens/fx/FX-06-orbit-modulation/firmware/main tools/fx_population/transport_tests.cpp -o /tmp/cross-fx06-transport
/tmp/cross-fx06-transport
```

Results: **FX-05 25/25**, **FX-06 26/26**, local frame-queue/lifecycle suite
**66,064/66,064 per adapter**. That large denominator includes each PCM16 code
and each ramp step; it does not represent 66,064 distinct scenarios.

The actual `main.cpp` was also compiled into
`tools/fx_population/firmware_harness.cpp`, using
`-Itools/fx_population/hal_mocks` and `-DFX_MAIN` set to each specimen's absolute
`firmware/main/main.cpp` path. Each returned **15/15 PASS**. The harness verifies
unity bypass, zero-filled bypass underflow, mute/unmute, actual DSP history reset,
suspend/resume, preset mailbox, malformed HID rejection, epoch invalidation
during processing, disconnect cleanup and status identity. It directly calls
adapter functions with HAL doubles; it cannot establish that real TinyUSB calls
them. The target defect above demonstrates why that distinction matters.

Reviewed source hashes at this native checkpoint:

| File | SHA-256 |
|---|---|
| FX-05 `dsp.hpp` | `45a3d1a7937f95f3d3bbcb8d57a58ac3c093505a9edb6ca3064cf9bb1e9a4e8f` |
| FX-05 `tests.cpp` | `06d5b0cd4decc98dbbc8012b79caeb1569a8a7da4eb57e60e1605a83c9726446` |
| FX-06 `dsp.hpp` | `80df56c320287fc1360cf11b09f15b261ceb5cc02363af97c1738d58cc1b4e44` |
| FX-06 `tests.cpp` | `d5814a8db02aa860d247cfc19586ccc72c6e5c5a63947e7908f9c5303706ede0` |
| FX-05 original `main.cpp` | `b44f40267db4f6efe27a00dfcb4737900d0be0e07bcb7976130644bfd1e09001` |
| Original `stream_state.hpp` | `fb8b9c8853dc038c59770e497c2067bf18f0ebd552ffd5e3e55045a6478a9063` |
| Original callback harness | `ef60263acc4c269217e48e4833249201973c08cd6527320ae819a0b799d3d32f` |

The target repair changes the adapter/harness hashes; later receipts must name
their own source instead of treating this checkpoint as final qualification.

### Final DSP-only replay after control-floor repair

The delay/modulation author subsequently added a 1e-20 floor for recursive
damping/control state and rejected literal subnormal control inputs, with a new
four-second silent-transition regression. Repeating the same independent GCC O2
commands above returned **FX-05 26/26** and **FX-06 27/27**, both zero failures.
The earlier checkpoint remains recorded rather than silently overwritten.

| Final DSP file | SHA-256 |
|---|---|
| FX-05 `dsp.hpp` | `2d3b27d351af466832b6811d334a9ae364d2e570e0349205023e57ab6e9e1614` |
| FX-05 `tests.cpp` | `4a477f381fbf6f1ba03d5a21692218fd09172e4da0618c6096665ea6c9b11cad` |
| FX-06 `dsp.hpp` | `f17ed2d083914e0bfb5680dd4aa18851d77e091cd899793faddec64704ae211f` |
| FX-06 `tests.cpp` | `c8a58314a50875e3e2c3d8e9804a04268653a97ab5c5a67d608ced77a02792c2` |

## Independent algorithm assessment

FX-05 uses genuinely different left/right delays, convex fractional reads,
smoothed coefficients, bounded delay slew, filtered/cross feedback and a compact
PCM16 history. With nonnegative cross weights summing to one and feedback ≤0.86,
the interpolation/feedback path is contractive before input injection. History
saturation protects overload. Storage truncation removes nearest-rounding fixed
points: an independent one-frame delay test injected `[3,-3]` PCM codes at
feedback 0.86, no damping/cross feedback, then 10,000 zero frames. Output was
exactly `[0,0]`. The initial impulse still resided elsewhere in the long ring at
that point, as expected; this is output-tail evidence, not a premature claim
that every ring location had already been overwritten. Author tests separately
run the maximum-length feedback tail for 120 native seconds.

FX-06 is a true time-varying three-voice delay, with a bounded sine-table phase
oscillator, signed flanger feedback and cubic/linear alternatives. The depth/base
constraints remain valid under equal-rate convex control smoothing. The minimum
delay stays six frames, and the maximum stays inside the 2,048-frame history,
including all cubic taps. The cubic interpolation coefficients have absolute
sum `1+t-t*t` for fractional `t` in [0,1], with maximum **1.25** at t=0.5.
Therefore |feedback|≤0.72 gives a worst-case interpolation feedback bound ≤0.9
before explicit state protection. A separate 100,001-point coefficient-grid
calculation reproduced the 1.25 maximum; the analytic formula establishes the
between-grid bound. Averaging up to three voices does not increase that bound.

Both test suites check analytic delay timing, feedback decay, channel isolation,
in-place and segmented processing, nonfinite controls and resets. FX-06 also
checks actual 2 Hz modulation sidebands and the unrelated 7 Hz bin; this is
substantive evidence of modulation rather than a renamed static delay.

## Remaining acceptance limits

The local frame queue is bounded, stores complete stereo frames and counts
overflow/underflow. Capture owns DSP mutation; control and lifecycle callbacks
post epoch changes. An epoch change during processing suppresses publication,
and the next callback resets state. Overflow intentionally drops incoming frames;
it is observable loss, not continuity. Underflow feeds zero input to the DSP, so
valid reverb/delay tails may continue when bypass is off.

Direct API changes to interpolation or voice count are discrete and may cause an
audible transition. The delivered preset path resets state; it is not advertised
as click-free automation. Scalar host timings cannot establish ESP32 deadlines.
Internal RAM admission, callback execution time, stack/heap headroom and
continuous USB clock behavior require the pinned target build and later physical
evaluation. Underlying Espressif/TinyUSB physical transport gates stay with the
separate transport mission; this review did not patch that mission or flash a
board.

## Optional HID utility and captured-state review

Executed only the controller's non-device path:

```sh
python tools/fx_population/control.py --self-test
```

Result: **7/7 PASS**, explicitly `protocol-only; no device access`. The early
return precedes `import hid`; no enumeration, device open or command transfer
was performed. Source inspection compared all six `usb_descriptors.c` files and
`main.cpp` status builders against `tools/fx_population/specimens.json`.
Every PID, exact product string, `FXnn-` plus twelve uppercase hexadecimal serial
template, and status specimen byte matched its catalogue entry.

| Boundary | Contract verified from actual source |
|---|---|
| Feature command | Report ID 1, eight payload bytes; host sends nine bytes including ID |
| Device callback | Requires feature type, ID 1, exact eight-byte payload and six zero reserved bytes |
| Preset | Command 1 with value 0–2; updates preset and invalidates stream epoch |
| Bypass | Command 2 with value 0/1; capture owner applies and resets state |
| Reset | Command 3; clears queue/prime state and requests owner-task DSP reset |
| Status | Input report ID 2, forty payload bytes; controller expects forty-one including ID |
| Status layout | Version/specimen/preset/flags, eight little-endian uint32 counters, two uint16 queue values |
| Identity selection | Exact specimen PID/product/serial match and vendor usage page; exactly one match required before open |

The interrupt status report is 41 bytes including ID and fits the 64-byte HID
endpoint. Standard control transfers and interrupt status use the same report
IDs. The parser's counter offsets agree with `make_status()`. Physical HID
operation, backend behavior and on-wire descriptors remain NOT-RUN.

One defensive utility issue was reported to root: `hid.enumerate()` dictionaries
can contain `serial_number=None`; passing that directly to `re.fullmatch()` would
raise `TypeError` instead of skipping a missing identity. Root applied `d.get("serial_number") or ""`; review of the corrected source
confirms missing serials are now rejected by the identity regex. This is
separate from the successfully matched compiled source identities.

An additional native HAL fixture included the **actual FX-10 `main.cpp`**, used
the real feature-report callback to select preset 2, fed 50 blocks of 480
nonzero frames and verified that freeze latched. A subsequent zero-input block
still contained captured audio. It then issued command 3 through that same
feature callback and tested 50 zero-input blocks: **every output byte was zero**,
and the engine re-entered frozen state from its newly captured silent history.
This passed with the repaired public-hook adapter. The fixture is
`/tmp/fx10-hid-frozen-reset.cpp` during execution, built with:

```sh
g++ -std=c++17 -O2 -Itools/fx_population/hal_mocks /tmp/fx10-hid-frozen-reset.cpp -o /tmp/fx10-hid-frozen-reset
/tmp/fx10-hid-frozen-reset
```

This is a native test-double witness of command-to-DSP reset, not a USB capture.
It confirms that reset discards an **already audible captured freeze**, beyond
testing fresh silence alone. The same epoch mechanism serializes reverb resets;
the actual-callback harness separately populates a tail before stream restart
and verifies clean output. Reset cost is bounded by each engine's state size;
its real target execution time is not inferred from the host.

### Portable retained freeze-reset fixture

The executed fixture above is retained below with include paths made portable.
Save it to `/tmp/fx10-hid-frozen-reset.cpp` and compile from the repository root:

```sh
g++ -std=c++17 -O2 -I. -Itools/fx_population/hal_mocks -DFX_MAIN='"specimens/fx/FX-10-granular-cloud/firmware/main/main.cpp"' /tmp/fx10-hid-frozen-reset.cpp -o /tmp/fx10-hid-frozen-reset
/tmp/fx10-hid-frozen-reset
```

```cpp
#include <array>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include "mock_hal.hpp"
#include FX_MAIN
extern "C" esp_err_t fx_identity_init(){return ESP_OK;}
extern "C" const uint32_t fx_usb_budget[8]={2,4312,2156,196,196,64,48000,4};
extern "C" bool fx_component_set_itf_cb(uint8_t,tusb_control_request_t const*){return true;}
extern "C" bool fx_component_set_itf_close_ep_cb(uint8_t,tusb_control_request_t const*){return true;}
void command(uint8_t c,uint8_t value){uint8_t b[8]={c,value,0,0,0,0,0,0};tud_hid_set_report_cb(0,1,HID_REPORT_TYPE_FEATURE,b,8);}
int main(){
 app_main();tud_mount_cb();tusb_control_request_t out{1,1},in{2,1};tud_audio_set_itf_cb(0,&out);tud_audio_set_itf_cb(0,&in);command(1,2);
 std::array<uint8_t,1920> src{},dst{};src.fill(37);size_t read=0;
 for(unsigned i=0;i<50;++i){playback(src.data(),src.size(),nullptr);capture(dst.data(),dst.size(),&read,nullptr);}
 if(!engine.frozen()){std::puts("FAIL freeze did not latch");return 1;}
 src.fill(0);playback(src.data(),src.size(),nullptr);capture(dst.data(),dst.size(),&read,nullptr);
 bool audible=false;for(auto b:dst)audible|=b!=0;
 if(!audible){std::puts("FAIL fixture did not retain audible frozen content");return 1;}
 command(3,0);
 for(unsigned i=0;i<50;++i){playback(src.data(),src.size(),nullptr);capture(dst.data(),dst.size(),&read,nullptr);for(auto b:dst)if(b){std::puts("FAIL old freeze published after reset");return 1;}}
 if(!engine.frozen()){std::puts("FAIL reset did not rearm freeze capture");return 1;}
 std::puts("PASS actual-HID-reset of audible frozen FX10 clears capture and rearms clean freeze; native HAL doubles only");
}
```

## Repaired target linkage — independently verified

**BUILD-REPRODUCED, source `b329af327e3d505864586b0a8a99b5d8a015707a`.**
[Workflow run 46107829775](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/46107829775),
[FX-05 artifact 15248810313](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/46107829775/artifacts/15248810313).
The reviewer recomputed the downloaded ZIP hash
`dea8ab0195c77d643c59b0094fbfffebca8a814d5880262b054539f5a535efca`, matching the
GitHub digest independently checked by root. No physical execution occurred.

Actual ELF SHA-256:
`7ec7c0a6fef400c405ec6101553eeb6e6d9a46eca8e3ef26f6de6904a6010447`.
Application: **237,296 bytes**, SHA-256
`e85123b211b0a1c731c64280f0fab38acfcb808e6c9a696228d893e057be890e`.
Compiler: Xtensa GCC 14.2.0, `esp-14.2.0_20260121`. ESP-IDF commit:
`880a203ae603d08a94d06aa01e0d6761958e5e9e` (5.5.6).

Independent `readelf`/disassembly inspection found global public application
hooks, separately named component originals, and these **actual linked calls**:

| Caller | Instruction address | Destination |
|---|---|---|
| `audiod_control_xfer_cb` | `0x4200b66e` | `tud_audio_set_itf_close_ep_cb` at `0x42008e58` |
| `audiod_control_xfer_cb` | `0x4200b6c1` | Same public close hook |
| `audiod_control_xfer_cb` | `0x4200b779` | `tud_audio_set_itf_cb` at `0x42008df0` |
| Public set-interface hook | `0x42008e51` | `fx_component_set_itf_cb` at `0x4200a330` |
| Public close hook | `0x42008ead` | `fx_component_set_itf_close_ep_cb` at `0x4200a2f0` |

The public hook bodies contain critical-section entry/exit and adapter state
updates before forwarding to component originals. There is no direct
TinyUSB-to-renamed-component call in the audited control function. Independently
rerunning `audit_linkage.py` on this disassembly returned **6/6 PASS**; the same
script rejected the precursor. Disassembly SHA-256:
`31c6919cdc2506818f34f4aca436ba8fb908df881853fea224209773df923df6`.

The retained pinned source witnesses confirm why the repair is necessary:
TinyUSB defines weak default callbacks in the same audio source file, and the
Espressif component defines the strong original callbacks with lowercase
`close_ep`. Source remains unmodified; private component compile definitions
rename its originals, while the application supplies the public hooks.
Witness SHA-256 values are
`a74ec3ce51c92e668d4f24a22cce7d8e11446cc83554a79078c0f0b05c00ac52`
for the UAC component and
`5b684293f812f6948ea27193a1d190d27bd9f75e195175d344b560e919f5dcf9`
for TinyUSB audio.

The actual FX-05 target constants report **131,168 B DSP state**, **8,256 B
transport state**, and **384 B working PCM buffers**. IDF size reporting shows
200,819 B linked DIRAM usage and 140,941 B remaining in that linker region;
remaining linker space is **not a measured runtime heap/stack margin**. The
237,296 B application fits the 1,048,576 B app partition. Descriptor/configuration
receipts retain two 196-byte audio data endpoints, a four-byte feedback endpoint,
a 64-byte HID endpoint, 4,312/2,156-byte IN/OUT software FIFOs, 48 kHz stereo
PCM16 and no PSRAM enablement. These are compiled resource facts, not USB bus
admission or successful streaming.

**Disposition:** the initial compiled lifecycle blocker is repaired and verified
for this exact FX-05 artifact. Later source revisions require their own gate
receipt; this manual inspection is not silently attributed to a later package
commit. The original failed artifact and finding remain retained. Physical
Windows enumeration, full-duplex PCM integrity, latency, target CPU/heap behavior
and sustained audio operation remain NOT-RUN.
