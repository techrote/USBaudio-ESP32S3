#!/usr/bin/env python3
"""Independent double-precision analytic/design study, not C++ or target execution."""
import cmath
import json
import math
import struct


def f32(x):
    return struct.unpack('f', struct.pack('f', x))[0]


def db(x):
    return 20*math.log10(max(abs(x), 1e-300))


def metrics(y, ref):
    err=[a-b for a,b in zip(y,ref)]
    power=sum(x*x for x in ref)
    ep=sum(x*x for x in err)
    return dict(count=len(err), max_abs=max(map(abs,err)), rmse=math.sqrt(ep/len(err)),
                signal_to_error_db=10*math.log10(power/ep) if ep else None)


def report():
    n=48000
    t=[f32(math.sin(2*math.pi*i/1024)) for i in range(1024)]
    q=[max(-32768,min(32767,round(x*32768))) for x in t]
    y=[]; z=[]; ref=[]
    for i in range(n):
        p=(0xfffffff0+i*39370534)&0xffffffff
        k=p>>22; frac=(p&0x3fffff)/2**22; j=(k+1)%1024
        ref.append(math.sin(2*math.pi*p/2**32))
        y.append(t[k]+frac*(t[j]-t[k]))
        u=(p>>6)&65535; v=q[k]*(65536-u)+q[j]*u
        z.append((1 if v>=0 else -1)*((abs(v)+32768)//65536)/32768)
    c=list(map(f32,[.06745527,.13491055,.06745527,-1.1429805,.4128016]))
    def biquad(f):
        u=cmath.exp(-2j*math.pi*f/48000)
        h=(c[0]+c[1]*u+c[2]*u*u)/(1+c[3]*u+c[4]*u*u)
        return dict(hz=f,db=db(h),phase_deg=math.degrees(cmath.phase(h)))
    h=[]
    for i in range(64):
        k=i-31.5
        h.append(math.sin(.4*math.pi*k)/(math.pi*k)*(.54-.46*math.cos(2*math.pi*i/63)))
    s=sum(h);h=[x/s for x in h]
    def fir(f):
        return sum(x*cmath.exp(-2j*math.pi*f*i) for i,x in enumerate(h))
    def shape(x):
        x=max(-3,min(3,x));return x*(27+x*x)/(27+9*x*x)
    # One-cycle harmonic analysis on a high-resolution phase grid.
    m=4096
    tone=[shape(2*math.sin(2*math.pi*i/m)) for i in range(m)]
    powers=[abs(sum(x*cmath.exp(-2j*math.pi*k*i/m) for i,x in enumerate(tone)))**2 for k in range(1,64)]
    hz=7000; total=sum(powers); above=sum(v for k,v in enumerate(powers,1) if k*hz>=24000)
    approx=[shape(-6+12*i/12000) for i in range(12001)]
    exact=[math.tanh(-6+12*i/12000) for i in range(12001)]
    return {"class":"DERIVED_HOST_ANALYTIC", "oscillator_table_float64_interp":metrics(y,ref),
            "oscillator_q15_model":metrics(z,ref),"biquad_48k_response":[biquad(f) for f in [0,1000,2400,4800,9600,12000,20000]],
            "fir64_decimator_response":[dict(cycles_per_input_sample=f,db=db(fir(f))) for f in [0,.1,.15,.2,.225,.25,.3,.4,.5]],
            "rational_tanh_grid":metrics(approx,exact),"nonlinear_harmonic_model":{"input_hz":hz,"amplitude":2,"harmonics":63,"above_nyquist_fraction":above/total,"fundamental_relative_thd_db":10*math.log10(sum(powers[1:])/powers[0])},
            "limitations":"Design calculations using Python double arithmetic; float table entries rounded to f32. No C++ execution, target measurements, alias waveform or physical audio claim."}

if __name__=='__main__':
    print(json.dumps(report(),indent=2))
