# Independent review — FX-09 reverb and FX-10 granular processor

Reviewer: nonlinear/filter specialist, independent of both implementations. Native
review on 2026-11-28 with GCC 14.2.0, x86_64 Linux, C++17, `-O2 -ffp-contract=off`.
No hardware access, flashing, USB capture or target timing was performed.

**Disposition: implementation acceptable for Draft/HOLD after the documented
FX-10 trajectory repair.** The review found and reproduced a substantive
fractional-cursor defect; it was repaired by the author and independently replayed.
The review also requested tiny-control flushing, now present in both sources.
Physical USB and actual S3 capacity remain NOT-RUN.

Reviewed header identities after the author's repairs:

- FX-09 SHA-256: `12adb9e0f3ec756bf4a8d8a5474edde517c0c2120ba272af02ca273fd246481e`.
- FX-10 SHA-256: `7503071856627d3b01dcfb25ba7f4486b1efbff1ff6c86f4d7eccff361ed05a9`.

## Findings and repairs

### FX-10 absolute float cursor — repaired, negative result retained

The original cursor stored an absolute circular position in float32 and performed
`position += step` each sample. Around position 16,384 its float spacing is much
coarser than the fractional step. Rounding accumulates across a grain, making its
actual trajectory depend on its absolute ring position. The original 1.5x test
used an exactly representable step and did not expose this problem.

An independent source-time oracle used 200,000 stereo frames, isolated 80 ms
parabolic grains at 5 grains/s, 150 ms lookback, no random spread, 997/2203 Hz
source tones, four non-dyadic rates, and both directions. It derives each sample
from `birth_frame + 1 - delay + step * age` using double arithmetic and actual
quantized source samples. It does not read the implementation history or cursor.
All reference interpolation reads stayed in recorded past input.

| Playback rate | Direction | Original peak error, PCM codes | Original RMS, PCM codes | Repaired peak | Repaired RMS |
|---:|---|---:|---:|---:|---:|
| 0.37123 | Forward | 1248 | 416.763 | 1 | 0.01875 |
| 0.37123 | Reverse | 1248 | 401.780 | 1 | 0.01768 |
| 0.81713 | Forward | 2313 | 676.587 | 1 | 0.01552 |
| 0.81713 | Reverse | 2313 | 650.133 | 1 | 0.01993 |
| 1.37123 | Forward | 1247 | 380.499 | 1 | 0.01976 |
| 1.37123 | Reverse | 1247 | 366.944 | 1 | 0.02104 |
| 1.97123 | Forward | 4096 | 940.943 | 1 | 0.01943 |
| 1.97123 | Reverse | 4092 | 937.231 | 1 | 0.01909 |

The author replaced the cursor with an integer ring index plus Q25 fractional
phase/step and split the initial delay before subtracting it from the ring index.
Every admitted float playback rate in [0.25,2] is exactly representable in Q25.
The next signed fraction lies in [−2×2^25,3×2^25), so the intermediate stays inside
int32; correction occurs before division/masking, without relying on a signed
negative right shift. Ring updates stay within a bounded two-frame displacement.
No per-sample double or 64-bit arithmetic was introduced. The independent rebuild
and replay reduced all eight cases to at most one PCM code, with no tolerance
relaxation. The author embedded a matching regression and preserved the original
failure in the specimen's `evidence/negative-absolute-float-position.txt`.

### Tiny smoothed controls — repaired

Both implementations bounded audio state, but zero-target control smoothing could
retain subnormal values. This was a material issue identified by the team's
independent FX-07 silent-tail probe, so this review inspected equivalent paths.
FX-09 now flushes its damping/diffusion/early/wet/level controls below 1e−20, while
FX-10 flushes wet/level. Both control validators canonicalize tiny input values.
The source includes stopped-stream diagnostics and native regressions. This is
numerical housekeeping; no S3 speed improvement is inferred from host behavior.

Additional independent final execution reproduced the author suites at **23/23
for FX-09 and 37/37 for FX-10**, including the control-floor regressions. The
separate eight-case granular oracle also passed AddressSanitizer and Undefined-
BehaviorSanitizer with `detect_leaks=0` (local ptrace limitation retained), at the
same one-PCM-code maximum errors. No sanitizer memory/UB diagnostic occurred.

## FX-09 independent frequency-domain verification

In addition to reading the author's tests, this review solved the FDN's complex
transfer directly. With `D=diag(z^−L)`, diagonal feedback gains `G`, orthonormal
Hadamard matrix `H`, and feedback lowpass `P=(1−d)/(1−d z^−1)`, the response solves
`(I − D G H P) v = D b z^−516` for a left input. The 516-frame term comes from the
two left all-pass stages at coefficient zero; it is not treated as an identity.
The output projections are then applied to `v`.

This NumPy complex linear solve is independent of the production recursive
algorithm and the author's time-domain dense-matrix reference. Its responses were
compared against Fourier transforms of 12-second native impulse responses with
amplitude 0.125, no early reflections, zero diffusion, fully wet unity level.
The matrix covered decay settings 0.12/0.8/2.8 seconds, damping 0/0.38/0.98, and
frequencies 137/997/3113/10007 Hz, both output channels: **72 complex response
points**. The maximum absolute complex-gain error was **4.43296e−7**, below the
2e−6 gate. This validates phase as well as magnitude for the specified static,
non-clipping workload. It is neither a physical acoustic measurement nor a
claim about arbitrary time-varying coefficients.

The fixed-coefficient network's normalized mixing is orthonormal, per-line gains
are below one, and damping is a convex lowpass. The additional ±8 state guard
bounds deliberate overload. Time-varying input all-passes and clipping are not
silently included in a claim of perfectly linear response. The EDC test clearly
identifies its −5 to −25 dB fit and −60 dB extrapolation. Its late-density check is
nonzero-sample occupancy, not a standardized psychoacoustic echo-density metric.
The presets and docs disclose damping-dependent decay and potential coloration.

## Buffer, lifecycle and real-time inspection

For a live grain at age `u`, its distance behind the advancing write head is
`delay + (1−step)*u`. The birth checks bound both extrema over the full grain and
also exclude pre-recorded startup history. For frozen grains the write head stays
fixed, changing that distance to `delay−step*u`; the author uses separate bounds.
Two-frame safety margins cover both linear-interpolation reads. The fixed Q25
step now follows those same trajectories without cumulative float drift.

Freeze transitions keep the old writer policy until the wet fade reaches zero,
then clear grains before changing writer policy. Thus a live grain does not
suddenly continue against a frozen writer or vice versa. Reset removes complete
history, restores the deterministic seed and clears scheduling. Freeze may capture
leading silence; that behavior is explicitly documented. Default preset 0 remains
live and useful without a control tool. Grains have zero envelope endpoints,
nonnegative weights and normalized sums. Each wet channel is a convex combination
or attenuation of its own PCM history. Stereo audio is not collapsed to mono.

Both engines use fixed-size storage and bounded loops. FX-09 computes powers on
control change, not per audio sample. FX-10 computes one power and two square roots
at births, at no more than 100 births/s, with at most 12 active grain slots. Those
birth spikes still require physical deadline measurement. Reset clears tens of
kilobytes and must remain serialized through the transport lifecycle. No callback
allocation, unbounded queue or blocking I/O was found in the DSP headers.

The checked Q25 arithmetic has explicit bounded int32 operations and no signed
negative-shift dependence. PCM conversion has bounded values before integer
conversion. Aliasing limitations are honest: the granular linear interpolation is
not bandlimited pitch shifting, and no alias-free claim is made. Reference audio
is offline/native. Target compilation, descriptors, endpoint clocks, Windows
routing, duplex continuity, CPU/block-time tails and actual audio capacity need
their own exact receipts and physical gates.

## Reproduce the independent grain oracle

Save this block as `/tmp/fx10-independent-trajectory.cpp`, then from repository
root execute `g++ -std=c++17 -O2 -ffp-contract=off -I. /tmp/fx10-independent-trajectory.cpp -o /tmp/fx10-independent-trajectory` and run the binary. The production
header is read directly; no private state or patched production code is used.

```cpp
#include "specimens/fx/FX-10-granular-cloud/dsp.hpp"
#include <vector>
#include <memory>
#include <iostream>
#include <cmath>
int main(){
 constexpr unsigned N=200000;std::vector<int16_t> src(2*N);
 for(unsigned n=0;n<N;++n){src[n*2]=std::lround(16000*std::sin(6.283185307179586*997*n/48000));src[n*2+1]=std::lround(14000*std::cos(6.283185307179586*2203*n/48000));}
 for(float rate:{.37123f,.81713f,1.37123f,1.97123f})for(bool reverse:{false,true}){
  auto e=std::make_unique<fx10::Engine>();fx10::Params p;p.grain_ms=80;p.density=5;p.position_ms=150;p.spray_ms=0;p.pitch_semitones=12*std::log2(rate);p.pitch_spread=0;p.stereo_spread=0;p.wet=1;p.level=1;p.envelope=fx10::Envelope::Parabolic;p.reverse=reverse;e->set_params(p);e->reset();
  uint32_t births=0;unsigned born=0;fx10::Engine::Birth b;double sum=0;int peak=0;unsigned count=0;bool bounds=true;int16_t out[2];
  for(unsigned n=0;n<N;++n){e->process(src.data()+2*n,out,1);if(e->birth_count()!=births){births=e->birth_count();born=n;b=e->last_birth();}if(!births||n-born>=b.length)continue;unsigned age=n-born;double pos=double(born+1)-b.delay+double(b.step)*age;unsigned index=std::floor(pos);double f=pos-index;bounds&=index+1<=n;double phase=double(age)/(b.length-1),env=4*phase*(1-phase);for(unsigned c=0;c<2;++c){double sample=src[2*index+c]+f*(src[2*(index+1)+c]-src[2*index+c]);int expected=std::lround(env*sample);int d=int(out[c])-expected;peak=std::max(peak,std::abs(d));sum+=double(d)*d;++count;}}
  std::cout<<"rate "<<rate<<" reverse "<<reverse<<" peak_pcm_codes "<<peak<<" rms_codes "<<std::sqrt(sum/count)<<" no_future_reference_reads "<<bounds<<'\n';
 }
}
```

## Reproduce the independent reverb response

Save this block as `/tmp/fx09-independent-response.cpp`. Compile from repository
root with `g++ -std=c++17 -O2 -ffp-contract=off -I. /tmp/fx09-independent-response.cpp -o /tmp/fx09-independent-response`, then run
`/tmp/fx09-independent-response > /tmp/fx09-independent-response.csv`.

```cpp
#include "specimens/fx/FX-09-fdn-reverb/dsp.hpp"
#include <complex>
#include <iostream>
#include <memory>
#include <iomanip>
int main(){std::cout<<std::setprecision(12);
 const unsigned f[4]={137,997,3113,10007};
 for(float decay:{.12f,.8f,2.8f})for(float damping:{0.f,.38f,.98f}){
  auto e=std::make_unique<fx09::Engine>();e->set_params({decay,damping,0,0,1,1});e->reset();
  std::complex<double> left[4]{},right[4]{},phase[4],step[4];for(int j=0;j<4;++j){phase[j]=1;step[j]=std::polar(1.0,-6.283185307179586*f[j]/48000);}
  double peak=0;for(unsigned n=0;n<12*48000;++n){float l,r;e->process_frame(n==0?.125f:0,0,l,r);peak=std::max({peak,std::abs(double(l)),std::abs(double(r))});for(int j=0;j<4;++j){left[j]+=double(l)*phase[j];right[j]+=double(r)*phase[j];phase[j]*=step[j];}}
  for(int j=0;j<4;++j)std::cout<<decay<<','<<damping<<','<<f[j]<<','<<left[j].real()/.125<<','<<left[j].imag()/.125<<','<<right[j].real()/.125<<','<<right[j].imag()/.125<<','<<peak<<'\n';
 }
}
```

Use this independent Python/NumPy matrix check:

```python
import csv, math, cmath
import numpy as np
length = np.array([1493,1601,1747,1867,1999,2141,2281,2411])
il = np.array([1,1,1,1,-1,-1,-1,-1])
ol = np.array([1,-1,1,-1,1,-1,1,-1])
orr = np.array([1,-1,-1,1,-1,1,1,-1])
h = np.array([[(-1)**((r&c).bit_count()%2)
               for c in range(8)] for r in range(8)]) / math.sqrt(8)
errors = []
for row in csv.reader(open('/tmp/fx09-independent-response.csv')):
    t,d,f,lr,li,rr,ri,peak = map(float,row)
    z = cmath.exp(-2j*math.pi*f/48000)
    delay = np.diag(z**length)
    gain = np.diag(10**(-3*length/(48000*t)))
    lowpass = (1-d)/(1-d*z)
    injection = .45/math.sqrt(8)*il*z**516
    state = np.linalg.solve(np.eye(8)-delay@gain@h*lowpass,
                            delay@injection)
    left = 1.3/math.sqrt(8)*(ol@state)
    right = 1.3/math.sqrt(8)*(orr@state)
    errors += [abs(complex(lr,li)-left), abs(complex(rr,ri)-right)]
print('complex points',len(errors),'max absolute error',max(errors))
assert len(errors)==72 and max(errors)<2e-6
```

The initial Python report formatting attempt hit a NumPy-bool JSON serialization
error after completing the computations. Converting that metadata boolean to
Python `bool` fixed reporting; no DSP values or acceptance thresholds changed.
This report preserves the algorithm failure and limits rather than converting
host work into physical qualification.
