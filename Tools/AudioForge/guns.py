# Suoni delle armi da fuoco (e di quello che fanno i colpi), sintetizzati a strati come si fa con i colpi registrati:
#
#   schiocco   rumore bianco di 2-4 ms, filtrato in alto: il "crack" supersonico che si sente davanti alla bocca
#   vampata    rumore che si chiude da 6 kHz a pochi kHz in 30-70 ms: il gas che esce
#   pugno      sinusoide bassa (45-80 Hz) che scende di tono: il colpo nel petto di chi spara
#   meccanica  tre risonanze metalliche corte 30-70 ms dopo: otturatore, carrello, molla
#   coda       rumore scuro che si spegne in 0,6-1,6 s e due-tre eco lontane: il campo aperto, le trincee
#
# Il tutto passa per una saturazione morbida (tanh) e si normalizza a -1 dB come gli altri suoni di Audio/Feel.
# Ogni arma ha 1-3 varianti (seme diverso, parametri un po' mossi): il motore le sceglie a caso.
#
#   python3 Tools/AudioForge/guns.py Sandbox/GameData/Audio/Feel [nome...]
#
# Scrive: shot_ballistic_1..3, shot_heavy_round_1..2, shot_shotgun_1..2, shot_sniper_1, shot_launcher_1,
#         tail_light, tail_heavy (il rimbombo che resta da lontano), ricochet_1..3 (rimbalzi sul duro),
#         imp_dirt_1..2 (terra), imp_hard_1..4 (cemento, pietra), imp_metal_1..3 (lamiera).
import sys, os, wave
import numpy as np
from scipy import signal

SR = 44100
OUT = sys.argv[1] if len(sys.argv) > 1 else '.'
ONLY = set(sys.argv[2:])


def t_axis(sec):
    return np.arange(int(sec * SR)) / SR


def env_exp(n, tau, attack=0.0002):
    t = np.arange(n) / SR
    e = np.exp(-t / tau)
    a = int(attack * SR)
    if a > 1:
        e[:a] *= np.linspace(0.0, 1.0, a)
    return e


def place(buf, x, at):
    i = int(at * SR)
    n = min(len(x), len(buf) - i)
    if n > 0:
        buf[i:i + n] += x[:n]


def bp(x, lo, hi, order=2):
    sos = signal.butter(order, [lo, hi], btype='band', fs=SR, output='sos')
    return signal.sosfilt(sos, x)


def lp(x, f, order=2):
    sos = signal.butter(order, f, btype='low', fs=SR, output='sos')
    return signal.sosfilt(sos, x)


def hp(x, f, order=2):
    sos = signal.butter(order, f, btype='high', fs=SR, output='sos')
    return signal.sosfilt(sos, x)


def sweep_lp(x, f0, f1, tau):
    # filtro passa-basso a un polo con taglio che scende da f0 a f1 (il gas che si chiude)
    out = np.zeros_like(x)
    y = 0.0
    t = np.arange(len(x)) / SR
    fc = f1 + (f0 - f1) * np.exp(-t / tau)
    a = 1.0 - np.exp(-2.0 * np.pi * fc / SR)
    for i in range(len(x)):
        y += a[i] * (x[i] - y)
        out[i] = y
    return out


def crack(rng, ms, bright=1.0):
    n = int(0.03 * SR)
    x = rng.standard_normal(n) * env_exp(n, ms / 1000.0, 0.00005)
    return hp(x, 1500 * bright, 2) * 1.6


def blast(rng, tau, f0=7000.0, f1=900.0, sec=0.35):
    n = int(sec * SR)
    x = rng.standard_normal(n) * env_exp(n, tau, 0.0004)
    return sweep_lp(x, f0, f1, tau * 0.8) * 2.2


def thump(f0, tau, drop=1.9, sec=0.5, drive=1.6):
    t = t_axis(sec)
    f = f0 * (1.0 + (drop - 1.0) * np.exp(-t / 0.018))
    ph = 2.0 * np.pi * np.cumsum(f) / SR
    x = np.sin(ph) * env_exp(len(t), tau, 0.0015)
    return np.tanh(x * drive) / np.tanh(drive)


def mech(rng, freqs=(2300.0, 3700.0, 5200.0), tau=0.009, sec=0.08):
    t = t_axis(sec)
    x = np.zeros_like(t)
    for f in freqs:
        f *= rng.uniform(0.93, 1.07)
        x += np.sin(2.0 * np.pi * f * t + rng.uniform(0, 6.28)) * np.exp(-t / (tau * rng.uniform(0.7, 1.3)))
    x += rng.standard_normal(len(t)) * env_exp(len(t), 0.002) * 0.4
    return x * 0.35


def tail(rng, sec, tau, lpf=1100.0, echoes=((0.13, 0.35), (0.29, 0.22), (0.47, 0.12)), src=None):
    n = int(sec * SR)
    x = lp(rng.standard_normal(n), lpf, 2) * env_exp(n, tau, 0.02) * 0.55
    if src is not None:   # eco del colpo stesso, scurite
        s = lp(src, 1400.0, 2)
        for d, g in echoes:
            place(x, s * g, d * rng.uniform(0.9, 1.12))
    return x


def finish(x, drive=1.4, fade=0.03):
    x = np.tanh(x * drive)
    x -= np.mean(x)
    f = int(fade * SR)
    if f > 0 and len(x) > f:
        x[-f:] *= np.linspace(1.0, 0.0, f)
    # coda silenziosa: si taglia dove il suono e' sceso sotto -60 dB
    a = np.abs(x)
    thr = a.max() * 0.001
    last = np.nonzero(a > thr)[0]
    if len(last):
        x = x[:min(len(x), last[-1] + int(0.02 * SR))]
    return x / (np.abs(x).max() + 1e-9) * 0.89


def write(name, x):
    if ONLY and not any(name.startswith(o) for o in ONLY):
        return
    p = os.path.join(OUT, name + '.wav')
    d = (np.clip(x, -1, 1) * 32767).astype(np.int16)
    with wave.open(p, 'wb') as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR); w.writeframes(d.tobytes())
    sp = np.abs(np.fft.rfft(x[:SR // 4] * np.hanning(min(len(x), SR // 4)), n=SR // 4))
    fr = np.fft.rfftfreq(SR // 4, 1 / SR)
    print(f'{name}: {len(x) / SR:.2f}s  bassi<200Hz {sp[fr < 200].sum() / sp.sum():.2f}')


def gun(seed, total, crack_ms, blast_tau, thump_f, thump_tau, thump_gain, tail_sec, tail_tau, mech_at=None, extra=None,
        blast_gain=1.0, crack_gain=1.0, drive=1.5, f0=7000.0, f1=1500.0):
    rng = np.random.default_rng(seed)
    j = lambda v, k=0.08: v * rng.uniform(1.0 - k, 1.0 + k)
    buf = np.zeros(int(total * SR))
    c = crack(rng, j(crack_ms)) * crack_gain
    b = blast(rng, j(blast_tau), j(f0, 0.1), j(f1, 0.1)) * blast_gain
    th = thump(j(thump_f, 0.06), j(thump_tau)) * thump_gain * 0.62
    nb = int(0.25 * SR)   # corpo: la parte media del colpo (200-900 Hz), quella che fa "bang" e non "pop"
    body = bp(rng.standard_normal(nb), 180, 950) * env_exp(nb, j(blast_tau) * 0.9, 0.0006) * 3.4 * blast_gain
    place(buf, c, 0.0)
    place(buf, b, 0.0006)
    place(buf, body, 0.0008)
    place(buf, th, 0.001)
    if mech_at is not None:
        place(buf, mech(rng), j(mech_at, 0.15))
    if extra is not None:
        extra(rng, buf)
    place(buf, tail(rng, tail_sec, j(tail_tau), src=b), 0.012)
    return finish(buf, drive)


# ------------------------------------------------------------------ armi
for k in range(3):   # fucile: secco, pugno medio, otturatore
    write(f'shot_ballistic_{k + 1}', gun(100 + k, 1.2, 2.6, 0.034, 74, 0.075, 0.9, 1.0, 0.32, mech_at=0.045))

def rocket_hiss(rng, buf):   # cartuccia a razzo: soffio che si allontana
    n = int(0.22 * SR)
    h = bp(rng.standard_normal(n), 2200, 6000) * env_exp(n, 0.07, 0.01) * 0.45
    place(buf, h, 0.025)
for k in range(2):   # cartuccia pesante: piu' bassa, piu' gas, il soffio del razzo
    write(f'shot_heavy_round_{k + 1}', gun(200 + k, 1.4, 3.2, 0.055, 58, 0.11, 1.15, 1.2, 0.42, mech_at=0.06, extra=rocket_hiss, f1=700.0))

for k in range(2):   # fucile a pompa: vampata larga e lunga, pugno basso, pompa dopo
    def pump(rng, buf):
        place(buf, mech(rng, (1500.0, 2600.0, 3900.0), 0.014, 0.12) * 0.8, rng.uniform(0.32, 0.38))
        place(buf, mech(rng, (1700.0, 2900.0, 4300.0), 0.012, 0.10) * 0.7, rng.uniform(0.46, 0.52))
    write(f'shot_shotgun_{k + 1}', gun(300 + k, 1.6, 3.6, 0.07, 62, 0.12, 1.2, 1.3, 0.5, extra=pump, blast_gain=1.3, f1=650.0))

def sniper_extra(rng, buf):   # frattura dell'aria che rotola lontano
    n = int(0.5 * SR)
    r = lp(rng.standard_normal(n), 500, 2) * env_exp(n, 0.14, 0.03) * 0.3
    place(buf, r, 0.08)
write('shot_sniper_1', gun(400, 2.2, 1.6, 0.045, 52, 0.1, 1.1, 1.9, 0.6, mech_at=0.09, extra=sniper_extra, crack_gain=1.5, drive=1.7))

def launcher_extra(rng, buf):   # razzo che parte: soffio lungo che sale
    n = int(0.6 * SR)
    t = np.arange(n) / SR
    h = bp(rng.standard_normal(n), 700, 4000) * (1 - np.exp(-t / 0.03)) * np.exp(-t / 0.25) * 0.8
    place(buf, h, 0.02)
write('shot_launcher_1', gun(500, 1.6, 4.0, 0.06, 46, 0.14, 1.3, 1.2, 0.45, extra=launcher_extra, crack_gain=0.6, f0=4000.0, f1=500.0))

# ------------------------------------------------------------------ rimbombi da lontano
def far(seed, sec, tau, f, echo):
    rng = np.random.default_rng(seed)
    buf = np.zeros(int(sec * SR))
    b = lp(blast(rng, 0.06, 2500.0, 400.0, 0.4), 900, 2)
    place(buf, b * 0.9, 0.0)
    place(buf, thump(f, 0.15, 1.3) * 0.8, 0.0)
    place(buf, tail(rng, sec - 0.05, tau, 600.0, echo, src=b) * 1.2, 0.02)
    return finish(buf, 1.3, 0.1)
write('tail_light', far(600, 1.6, 0.45, 70, ((0.18, 0.5), (0.41, 0.35), (0.75, 0.2))))
write('tail_heavy', far(601, 2.4, 0.75, 50, ((0.22, 0.6), (0.5, 0.45), (0.9, 0.3), (1.4, 0.15))))

# ------------------------------------------------------------------ rimbalzi
for k in range(3):
    rng = np.random.default_rng(700 + k)
    sec = rng.uniform(0.32, 0.5)
    t = t_axis(sec)
    f0, f1 = rng.uniform(2600, 3600), rng.uniform(900, 1400)
    f = f1 + (f0 - f1) * np.exp(-t / rng.uniform(0.12, 0.2))
    f *= 1.0 + 0.03 * np.sin(2 * np.pi * rng.uniform(25, 40) * t)   # il proiettile che rotola
    x = np.sin(2 * np.pi * np.cumsum(f) / SR) * env_exp(len(t), sec * 0.45, 0.004) * 0.5
    x += bp(rng.standard_normal(len(t)), 1800, 5000) * env_exp(len(t), sec * 0.3, 0.004) * 0.25
    buf = np.zeros(len(t) + int(0.05 * SR))
    place(buf, crack(rng, 1.5) * 0.7, 0.0)
    place(buf, x, 0.006)
    write(f'ricochet_{k + 1}', finish(buf, 1.2))

# ------------------------------------------------------------------ impatti
for k in range(2):   # terra: tonfo sordo, zolle che ricadono
    rng = np.random.default_rng(800 + k)
    buf = np.zeros(int(0.45 * SR))
    n = int(0.2 * SR)
    place(buf, lp(rng.standard_normal(n), 1800, 2) * env_exp(n, 0.022, 0.0005) * 1.3, 0.0)
    place(buf, thump(rng.uniform(85, 110), 0.035, 1.4, 0.2) * 0.9, 0.0)
    for i in range(rng.integers(5, 9)):   # zolle
        m = int(0.01 * SR)
        place(buf, bp(rng.standard_normal(m), 900, 3500) * env_exp(m, 0.002) * rng.uniform(0.1, 0.3), rng.uniform(0.05, 0.3))
    write(f'imp_dirt_{k + 1}', finish(buf, 1.3))

for k in range(4):   # cemento, pietra: schiocco duro, schegge
    rng = np.random.default_rng(900 + k)
    buf = np.zeros(int(0.4 * SR))
    n = int(0.08 * SR)
    place(buf, bp(rng.standard_normal(n), 1500, 7000) * env_exp(n, 0.006, 0.0002) * 1.6, 0.0)
    place(buf, lp(rng.standard_normal(n), 900, 2) * env_exp(n, 0.02) * 0.9, 0.0)
    place(buf, thump(rng.uniform(120, 160), 0.02, 1.3, 0.12) * 0.5, 0.0)
    for i in range(rng.integers(4, 8)):   # schegge che cadono
        m = int(0.008 * SR)
        place(buf, bp(rng.standard_normal(m), 2500, 8000) * env_exp(m, 0.0015) * rng.uniform(0.08, 0.25), rng.uniform(0.04, 0.25))
    write(f'imp_hard_{k + 1}', finish(buf, 1.3))

for k in range(3):   # lamiera: colpo e campana metallica
    rng = np.random.default_rng(1000 + k)
    sec = 0.6
    t = t_axis(sec)
    x = np.zeros_like(t)
    base = rng.uniform(380, 620)
    for r, g in ((1.0, 1.0), (2.76, 0.6), (5.4, 0.35), (8.9, 0.2)):   # modi di una lastra
        x += np.sin(2 * np.pi * base * r * rng.uniform(0.98, 1.02) * t) * np.exp(-t / (0.12 / r ** 0.5)) * g
    buf = np.zeros(len(t))
    place(buf, crack(rng, 1.2) * 0.9, 0.0)
    place(buf, x * 0.5, 0.0005)
    write(f'imp_metal_{k + 1}', finish(buf, 1.2))
