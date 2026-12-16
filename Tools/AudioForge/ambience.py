# Ambiente delle mappe: quello che si sente fra un colpo e l'altro.
#
#   amb_wind       vento a raffiche sul campo aperto (24 s, si ripete senza giunture)
#   amb_rumble     ronzio basso di macchine e gallerie (20 s, si ripete)
#   far_artillery  colpi d'artiglieria lontani che rotolano sull'orizzonte (3 varianti)
#   far_mg         raffiche di mitragliatrice lontane, smorzate dalla distanza (3 varianti)
#   creak          lamiere e travi che gemono (fonderia, scalo) (3 varianti)
#   drip           gocce nelle gallerie (4 varianti)
#
#   python3 Tools/AudioForge/ambience.py Sandbox/GameData/Audio/Ambient
#
# Li legge Sandbox/Ambience.cpp (letti per mappa: vedi kMapAmbience).
import sys, os, wave
import numpy as np
from scipy import signal

SR = 44100
OUT = sys.argv[1] if len(sys.argv) > 1 else '.'
os.makedirs(OUT, exist_ok=True)


def lp(x, f, o=2): return signal.sosfilt(signal.butter(o, f, 'low', fs=SR, output='sos'), x)
def hp(x, f, o=2): return signal.sosfilt(signal.butter(o, f, 'high', fs=SR, output='sos'), x)
def bp(x, a, b, o=2): return signal.sosfilt(signal.butter(o, [a, b], 'band', fs=SR, output='sos'), x)


def env(n, tau, attack=0.0):
    t = np.arange(n) / SR
    e = np.exp(-t / tau)
    a = int(attack * SR)
    if a > 1: e[:a] *= np.linspace(0, 1, a)
    return e


def smooth_noise(rng, n, rate):
    # rumore lento (raffiche, onde): punti casuali ogni 1/rate secondi, interpolati
    k = max(2, int(n / SR * rate) + 3)
    pts = rng.standard_normal(k)
    return np.interp(np.arange(n), np.linspace(0, n, k), pts)


def reverb(x, sec=1.6, wet=0.35, seed=0):
    # coda diffusa: rumore che decade, convoluto (campo aperto, niente pareti vicine)
    rng = np.random.default_rng(seed)
    n = int(sec * SR)
    ir = rng.standard_normal(n) * np.exp(-np.arange(n) / SR / (sec / 5.0))
    ir = lp(ir, 3000)
    y = signal.fftconvolve(x, ir)[:len(x) + n]
    y = y / (np.abs(y).max() + 1e-9) * np.abs(x).max()
    out = np.zeros(len(y)); out[:len(x)] += x * (1 - wet)
    return out + y * wet


def loopable(x, fade=2.0):
    # giuntura invisibile: la fine sfuma nell'inizio
    f = int(fade * SR)
    a = x[:f].copy(); b = x[-f:].copy()
    w = np.linspace(0, 1, f)
    y = x[:-f].copy()
    y[:f] = a * w + b * (1 - w)
    return y


def write(name, x, peak=0.89):
    x = x - np.mean(x)
    x = x / (np.abs(x).max() + 1e-9) * peak
    d = (np.clip(x, -1, 1) * 32767).astype(np.int16)
    with wave.open(os.path.join(OUT, name + '.wav'), 'wb') as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR); w.writeframes(d.tobytes())
    print(f'{name}: {len(x) / SR:.1f}s')


# ------------------------------------------------------------------ vento
rng = np.random.default_rng(1)
n = int(26 * SR)
gust = np.clip(0.55 + 0.45 * smooth_noise(rng, n, 0.35), 0.1, 1.6)
body = bp(rng.standard_normal(n), 90, 900) * gust
whistle = bp(rng.standard_normal(n), 500, 1100, 4) * np.clip(smooth_noise(rng, n, 0.25), 0, None) * 0.35
hiss = hp(rng.standard_normal(n), 2500) * gust * 0.06
write('amb_wind', loopable(body + whistle + hiss), 0.7)

# ------------------------------------------------------------------ ronzio
rng = np.random.default_rng(2)
n = int(22 * SR)
t = np.arange(n) / SR
hum = sum(np.sin(2 * np.pi * f * t + rng.uniform(0, 6)) * g for f, g in ((48, 1.0), (96, 0.45), (144, 0.2), (61, 0.3)))
hum *= 0.7 + 0.3 * smooth_noise(rng, n, 0.15)
air = lp(rng.standard_normal(n), 300) * 0.8
write('amb_rumble', loopable(hum * 0.5 + air), 0.7)

# ------------------------------------------------------------------ artiglieria lontana
for k in range(3):
    rng = np.random.default_rng(10 + k)
    n = int(4.0 * SR)
    t = np.arange(n) / SR
    boom = lp(rng.standard_normal(n), 220, 4) * env(n, 0.35, 0.03) * 2.0
    thud = np.sin(2 * np.pi * rng.uniform(32, 45) * t) * env(n, 0.5, 0.02)
    roll = lp(rng.standard_normal(n), 160, 4) * np.clip(smooth_noise(rng, n, 3.0), 0, None) * env(n, 1.2, 0.2)
    write(f'far_artillery_{k + 1}', reverb(boom + thud * 0.6 + roll * 0.8, 2.5, 0.4, k)[:int(5.5 * SR)], 0.8)

# ------------------------------------------------------------------ mitragliatrici lontane
for k in range(3):
    rng = np.random.default_rng(20 + k)
    buf = np.zeros(int(3.0 * SR))
    rate = rng.uniform(8.0, 11.0)        # colpi al secondo
    shots = rng.integers(5, 12)
    for i in range(shots):
        m = int(0.08 * SR)
        s = lp(rng.standard_normal(m), 900) * env(m, 0.012, 0.001) * rng.uniform(0.7, 1.0)
        at = int((0.05 + i / rate + rng.uniform(-0.006, 0.006)) * SR)
        buf[at:at + m] += s
    write(f'far_mg_{k + 1}', reverb(buf, 1.8, 0.5, 20 + k)[:int(3.6 * SR)], 0.7)

# ------------------------------------------------------------------ lamiere che gemono
for k in range(3):
    rng = np.random.default_rng(30 + k)
    sec = rng.uniform(1.4, 2.4)
    n = int(sec * SR)
    t = np.arange(n) / SR
    f = rng.uniform(160, 320) * (1 + 0.25 * smooth_noise(rng, n, 2.0)) * (1 + 0.02 * rng.standard_normal(n))   # attrito che salta
    saw = signal.sawtooth(2 * np.pi * np.cumsum(f) / SR)
    x = bp(saw, 250, 1800) * np.sin(np.pi * t / sec) ** 1.5
    write(f'creak_{k + 1}', reverb(x, 1.2, 0.35, 30 + k), 0.6)

# ------------------------------------------------------------------ gocce
for k in range(4):
    rng = np.random.default_rng(40 + k)
    n = int(0.25 * SR)
    t = np.arange(n) / SR
    f0 = rng.uniform(900, 1800)
    f = f0 * (1 + 0.6 * (1 - np.exp(-t / 0.01)))       # la goccia "sale"
    x = np.sin(2 * np.pi * np.cumsum(f) / SR) * env(n, 0.03, 0.001)
    write(f'drip_{k + 1}', reverb(x, 1.4, 0.55, 40 + k), 0.5)
