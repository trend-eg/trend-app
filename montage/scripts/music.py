"""Synthesised soundtrack locked to the montage timeline (128 BPM, A minor).
Usage: python3 music.py TIMELINE.json OUT.wav"""
import sys, json
import numpy as np
from scipy.signal import butter, sosfilt, fftconvolve

tl = json.load(open(sys.argv[1]))
SR = 44100
B = 60 / tl['bpm']
TOT = tl['total'] + 0.05
N = int(TOT * SR)
rng = np.random.default_rng(3)
mixL = np.zeros(N); mixR = np.zeros(N)
duck = np.ones(N)

def bp(x, lo, hi, order=2):
    return sosfilt(butter(order, [lo, hi], 'band', fs=SR, output='sos'), x)
def lp(x, f, order=2):
    return sosfilt(butter(order, f, 'low', fs=SR, output='sos'), x)
def hp(x, f, order=2):
    return sosfilt(butter(order, f, 'high', fs=SR, output='sos'), x)
def add(sig, t, gain=1.0, pan=0.0):
    i = int(t * SR)
    if i >= N or i + len(sig) <= 0: return
    s = sig[:max(0, N - i)]
    l, r = np.cos((pan + 1) * np.pi / 4), np.sin((pan + 1) * np.pi / 4)
    mixL[i:i + len(s)] += s * gain * l * 1.414
    mixR[i:i + len(s)] += s * gain * r * 1.414
def env(n, a, d):
    t = np.arange(n) / SR
    return np.minimum(1, t / max(a, 1e-4)) * np.exp(-t / d)

# ---------- instruments ----------
def kick():
    n = int(0.45 * SR); t = np.arange(n) / SR
    f = 45 + 110 * np.exp(-t / 0.035)
    s = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t / 0.16)
    s += 0.3 * hp(rng.standard_normal(n), 2000) * np.exp(-t / 0.004)
    return np.tanh(s * 1.6)
def clap():
    n = int(0.3 * SR); t = np.arange(n) / SR
    e = sum(np.exp(-np.maximum(t - k * 0.011, 0) / 0.006) * (t >= k * 0.011) for k in range(3)) + 0.6 * np.exp(-t / 0.08)
    return bp(rng.standard_normal(n), 900, 3500) * e * 0.9
def hat(open_=False):
    n = int((0.25 if open_ else 0.06) * SR); t = np.arange(n) / SR
    return hp(rng.standard_normal(n), 7000) * np.exp(-t / (0.09 if open_ else 0.015)) * 0.5
def boom(length=3.0):
    n = int(length * SR); t = np.arange(n) / SR
    f = 32 + 80 * np.exp(-t / 0.12)
    s = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t / 0.9)
    s += 0.6 * lp(rng.standard_normal(n), 1800) * np.exp(-t / 0.25)
    s += 0.25 * hp(rng.standard_normal(n), 3000) * np.exp(-t / 0.05)
    return np.tanh(s * 1.3)
def hit():
    n = int(0.6 * SR); t = np.arange(n) / SR
    f = 60 + 160 * np.exp(-t / 0.03)
    s = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t / 0.18)
    s += 0.5 * bp(rng.standard_normal(n), 300, 5000) * np.exp(-t / 0.06)
    return np.tanh(s * 1.5)
def whoosh(length=0.7, up=True):
    n = int(length * SR); t = np.arange(n) / SR
    x = rng.standard_normal(n)
    out = np.zeros(n); seg = 512
    for i in range(0, n, seg):
        p = i / n if up else 1 - i / n
        fc = 300 + 6000 * p ** 2
        out[i:i + seg] = bp(x[i:i + seg] if False else x[i:i + seg], fc * 0.7, min(fc * 1.4, 18000), 1)
    e = np.sin(np.pi * t / length) ** 2
    return out * e * 0.9
def riser(length):
    n = int(length * SR); t = np.arange(n) / SR
    p = t / length
    noise = hp(rng.standard_normal(n), 1500) * p ** 2 * 0.5
    f = 200 * 2 ** (3 * p)
    tone = np.sin(2 * np.pi * np.cumsum(f) / SR) * p ** 2 * 0.25
    return noise + tone
def reverse_cymbal(length=1.2):
    s = hp(rng.standard_normal(int(length * SR)), 5000) * np.exp(-np.arange(int(length * SR)) / SR / 0.35)
    return s[::-1] * 0.6
def saw(freq, n, detune=(0,)):
    t = np.arange(n) / SR
    return sum(2 * ((t * freq * 2 ** (d / 1200) + k * 0.13) % 1) - 1 for k, d in enumerate(detune)) / len(detune)
def note_hz(m): return 440 * 2 ** ((m - 69) / 12)

# A minor progression: Am F C G (one chord per bar = 4 beats)
PROG = [(57, 60, 64), (53, 57, 60), (48, 52, 55), (55, 59, 62)]
ROOT = [45, 41, 48, 43]

title_t = tl['title']
ch = tl['chapters']
hl_start = ch[0]
outro_t = tl['outro']
end_t = TOT - 8 * B

# reverb impulse
ir_n = int(2.2 * SR)
IR = rng.standard_normal(ir_n) * np.exp(-np.arange(ir_n) / SR / 0.6)
IR = lp(IR, 6000) * 0.02

# ---------- INTRO: hits on every cut, drone, riser ----------
for t0, kind, _ in tl['events']:
    if kind == 'intro':
        add(hit(), t0, 0.9, pan=rng.uniform(-0.3, 0.3))
        add(whoosh(0.25, up=False), t0, 0.25, pan=rng.uniform(-0.6, 0.6))
hero_t = tl['hero']
n = int(hero_t * SR)
drone = lp(saw(note_hz(33), n, (-8, 0, 7)), 220) * 0.35 * np.linspace(0.3, 1, n)
add(drone, 0)
t = 0.0
while t < hero_t:
    add(hat(), t, 0.35 if t < hero_t / 2 else 0.5)
    t += B / 2 if t < hero_t * 0.6 else B / 4
add(riser(hero_t - 0.4), 0.4, 0.7)
# hero moment: hit + warm pad, then riser into title
add(boom(2.5), hero_t, 0.5)
for t0, kind, _ in tl['events']:
    if kind == 'hero':
        add(hit(), t0, 1.0); add(whoosh(0.5, up=False), t0 - 0.1, 0.3)
nh = int((title_t - hero_t) * SR)
hp_ = sum(saw(note_hz(m), nh, (-12, 0, 11)) for m in (57, 60, 64)) / 3
hp_ = lp(hp_, 1400) * np.minimum(1, np.arange(nh) / (0.3 * SR))
add(hp_, hero_t, 0.16, -0.2); add(hp_, hero_t, 0.13, 0.3)
add(riser(title_t - hero_t - 0.3), hero_t + 0.3, 0.6)
add(reverse_cymbal(1.2), title_t - 1.2, 0.8)

# ---------- TITLE: big boom, pad swell ----------
add(boom(4.0), title_t, 1.1)
def pad(start, end, gain=0.18, cutoff=1800):
    t = start
    while t < end - 1e-3:
        bar = int(round((t - hl_start) / (4 * B))) % 4 if t >= hl_start else 0
        n = int(min(4 * B, end - t) * SR)
        chord = PROG[bar]
        s = sum(saw(note_hz(m), n, (-12, 0, 11)) for m in chord) / 3
        s = lp(s, cutoff)
        e = np.minimum(1, np.arange(n) / (0.08 * SR)) * np.minimum(1, (n - np.arange(n)) / (0.05 * SR))
        add(s * e, t, gain, pan=-0.2); add(s * e, t, gain * 0.8, pan=0.3)
        t += 4 * B
pad(title_t, hl_start, 0.16, 1200)
# snare roll into drop
roll_s = hl_start - 2 * B
k = 0
while roll_s + k * B / 8 < hl_start:
    tt = roll_s + k * B / 8
    add(clap(), tt, 0.15 + 0.5 * k / 16)
    k += 1
add(riser(2 * B), hl_start - 2 * B, 0.6)

# ---------- HIGHLIGHTS: full groove ----------
beat = hl_start
bi = 0
KICKS = []
while beat < end_t - 1e-3:
    bar_pos = bi % 4
    KICKS.append(beat)
    i0 = int(beat * SR); dl = int(0.22 * SR)
    duck[i0:i0 + dl] = np.minimum(duck[i0:i0 + dl], 0.35 + 0.65 * np.linspace(0, 1, len(duck[i0:i0 + dl])) ** 1.5)
    if bar_pos in (1, 3): add(clap(), beat, 0.55)
    add(hat(), beat + B / 4, 0.25, pan=0.3)
    add(hat(open_=True), beat + B / 2, 0.22, pan=-0.2)
    add(hat(), beat + 3 * B / 4, 0.2, pan=0.3)
    # bass: offbeat 8ths on chord root
    bar = int(round((beat - hl_start) / (4 * B))) % 4 if False else (bi // 4) % 4
    for off in (B / 2, 3 * B / 4):
        n = int(B / 4 * SR)
        s = lp(saw(note_hz(ROOT[bar] - 12), n, (0, 5)), 400) * env(n, 0.003, 0.08)
        s += np.sin(2 * np.pi * note_hz(ROOT[bar] - 12) * np.arange(n) / SR) * env(n, 0.003, 0.1)
        add(s, beat + off, 0.5)
    # pluck arpeggio 16ths
    chord = PROG[bar]
    for k16 in range(4):
        m = chord[(bi * 4 + k16) % 3] + 12 * (1 if k16 % 2 == 0 else 0)
        n = int(0.18 * SR)
        s = lp(saw(note_hz(m), n, (-6, 6)), 3000) * env(n, 0.002, 0.06)
        add(s, beat + k16 * B / 4, 0.09, pan=0.5 if k16 % 2 else -0.5)
    beat += B; bi += 1
pad(hl_start, end_t, 0.11, 2200)

# transitions: whoosh + impact on each chapter
for c in ch[1:]:
    add(whoosh(0.8, up=True), c - 0.7, 0.55, pan=-0.4)
    add(hit(), c, 0.6)
    add(reverse_cymbal(0.9), c - 0.9, 0.4)
add(boom(3.0), hl_start, 0.9)
for t0, kind, chs in tl['events']:  # subtle swish on regular cuts
    if kind == 'c' and not chs and t0 > hl_start:
        add(whoosh(0.35, up=False), t0 - 0.08, 0.18, pan=rng.uniform(-0.7, 0.7))

# ---------- END CARD ----------
add(riser(2 * B), end_t - 2 * B, 0.5)
add(boom(4.5), end_t, 1.1)
n = int((TOT - end_t) * SR)
s = sum(saw(note_hz(m), n, (-12, 0, 11)) for m in (57, 60, 64, 69)) / 4
s = lp(s, 1500) * np.linspace(1, 0, n) ** 1.5
add(s, end_t, 0.22, -0.2); add(s, end_t, 0.18, 0.3)

# ---------- mix ----------
mixL *= duck; mixR *= duck
KS = kick()
for kt in KICKS: add(KS, kt, 0.95)
L = mixL + fftconvolve(mixL, IR)[:N]
R = mixR + fftconvolve(mixR, IR[::-1].copy())[:N]
st = np.stack([L, R], 1)
st /= np.max(np.abs(st)) / 1.4
st = np.tanh(st)  # soft limit
fade = int(0.02 * SR); st[:fade] *= np.linspace(0, 1, fade)[:, None]
st *= 0.95
import wave
with wave.open(sys.argv[2], 'wb') as w:
    w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR)
    w.writeframes((st * 32767).astype(np.int16).tobytes())
print('ok', TOT)
