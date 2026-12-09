# Suoni di The Infestation (Sciame), sintetizzati: niente campioni presi da fuori.
#
#   python3 Tools/AudioForge/swarm.py
#
# Scrive Sandbox/GameData/Audio/Feel/sciame_<nome>_<n>.wav (mono, 44.1 kHz, 16 bit; la banca dei suoni sceglie a caso
# fra le varianti e il gioco cambia l'altezza secondo la taglia della creatura: lo Sciamante e' piu' acuto del Predone).
#
#   step        passo di chitina: ticchettio secco dell'unghia, un poco di terra
#   step_heavy  passo pesante (Predone, Sputacido): tonfo, scricchiolio del carapace, detriti
#   chitter     chiacchiericcio delle mandibole: raffica di scatti, a riposo
#   hiss        soffio degli spiracoli che tremola, con un ringhio sotto
#   screech     strillo d'attacco: voci in modulazione di frequenza, inarmoniche, saturate
#   bite        morso: due scatti delle mandibole e lo schiocco bagnato
#   hurt        strillo breve di dolore
#   death       strillo che cala e si spegne in un gorgoglio
#   spit        colpo del mortaio di bile: tonfo di pressione, gorgoglio, sfiato di vapore
#   bile        bile che arriva: schizzo bagnato e sfrigolio dell'acido
import os, wave
import numpy as np
from scipy.signal import butter, sosfilt

SR = 44100
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'Sandbox', 'GameData', 'Audio', 'Feel')
rng = np.random.default_rng(1729)


def t_axis(d): return np.arange(int(d * SR)) / SR
def noise(d): return rng.standard_normal(int(d * SR))
def bp(x, lo, hi, order=2): return sosfilt(butter(order, [lo, hi], 'band', fs=SR, output='sos'), x)
def lp(x, f, order=2): return sosfilt(butter(order, f, 'low', fs=SR, output='sos'), x)
def hp(x, f, order=2): return sosfilt(butter(order, f, 'high', fs=SR, output='sos'), x)
def env_exp(d, tau, attack=0.0005):
    t = t_axis(d); a = np.clip(t / max(attack, 1e-5), 0, 1)
    return a * np.exp(-t / tau)
def ping(d, f, tau, phase=0.0):
    t = t_axis(d); return np.sin(2 * np.pi * f * t + phase) * np.exp(-t / tau)
def place(buf, x, at):
    i = int(at * SR); n = min(len(x), len(buf) - i)
    if n > 0: buf[i:i + n] += x[:n]
def soft(x, k): return np.tanh(x * k) / np.tanh(k)
def fade(x, d_in=0.002, d_out=0.02):
    n_in, n_out = int(d_in * SR), int(d_out * SR)
    x = x.copy()
    if n_in: x[:n_in] *= np.linspace(0, 1, n_in)
    if n_out: x[-n_out:] *= np.linspace(1, 0, n_out)
    return x


def write(name, x, peak=0.85):
    x = fade(x)
    m = np.max(np.abs(x)) or 1.0
    x = x / m * peak
    path = os.path.join(OUT, f'sciame_{name}.wav')
    with wave.open(path, 'wb') as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes((x * 32767).astype(np.int16).tobytes())
    return path


def click(d=0.03, f=2600.0, tau=0.004, grit=0.6):
    """scatto di chitina: rumore cortissimo filtrato + risonanza secca del guscio"""
    x = bp(noise(d), 2000, 7500) * env_exp(d, tau * 0.5) * grit
    x += ping(d, f * rng.uniform(0.9, 1.12), tau * 1.6) * 0.9
    x += ping(d, f * 1.83 * rng.uniform(0.95, 1.05), tau) * 0.4
    return x


def fm_voice(d, f0, index, ratio, vib_f, vib_d, rough=0.0):
    """voce in modulazione di frequenza; f0 e' un array (contorno dell'altezza)"""
    t = t_axis(d)
    f0 = f0 * (1 + vib_d * np.sin(2 * np.pi * vib_f * t + rng.uniform(0, 6)))
    ph = 2 * np.pi * np.cumsum(f0) / SR
    mod = np.sin(ph * ratio) * index
    x = np.sin(ph + mod)
    if rough: x *= 1 + rough * lp(noise(d), 70)
    return x


def contour(d, pts):
    """contorno dell'altezza: pts = [(t0, f0), (t1, f1) ...] con t in [0, 1]"""
    t = np.linspace(0, 1, int(d * SR))
    return np.interp(t, [p[0] for p in pts], [p[1] for p in pts])


def shriek(d, pts, bright=1.0, growl=0.4):
    n = int(d * SR)
    f0 = contour(d, pts)
    x = fm_voice(d, f0, 2.6, 1.41, 11.0, 0.03, 0.5) * 0.6
    x += fm_voice(d, f0 * 1.507, 1.8, 2.13, 13.0, 0.025, 0.4) * 0.35 * bright
    x += fm_voice(d, f0 * 0.5, 3.5, 0.73, 7.0, 0.02, 0.8) * growl                  # sottovoce ringhiante
    x += bp(noise(d), 1500, 6000) * 0.25 * lp(np.abs(noise(d)), 30) * 2           # raschio
    x = bp(x, 250, 9000)
    x = x + 0.6 * bp(x, 2400, 3400) + 0.4 * bp(x, 1000, 1500)                        # formanti
    a = np.clip(np.arange(n) / (0.025 * SR), 0, 1) * np.clip((n - np.arange(n)) / (0.18 * SR), 0, 1)
    return soft(x * a, 2.5)


def bubbles(d, n, f_lo, f_hi, tau=0.03):
    x = np.zeros(int(d * SR))
    for _ in range(n):
        at = rng.uniform(0, d * 0.9); f = rng.uniform(f_lo, f_hi)
        b = ping(0.12, f, tau) * np.linspace(1, 1.6, int(0.12 * SR))   # la bolla sale di tono scoppiando
        t = t_axis(0.12); b = np.sin(2 * np.pi * f * t * (1 + 0.8 * t / 0.12)) * np.exp(-t / tau)
        place(x, b * rng.uniform(0.4, 1.0), at)
    return x


os.makedirs(OUT, exist_ok=True)
made = []

# ---------------------------------------------------------------- passi
for i in range(4):
    d = 0.12; x = np.zeros(int(d * SR))
    place(x, click(0.05, rng.uniform(2200, 3200), 0.004), 0.002)
    if rng.random() < 0.6: place(x, click(0.04, rng.uniform(2600, 3600), 0.003, 0.4) * 0.45, rng.uniform(0.012, 0.03))   # seconda unghia
    place(x, ping(0.08, rng.uniform(120, 170), 0.018) * 0.35, 0.0)                     # appoggio sul terreno
    place(x, lp(noise(0.08), 1800) * env_exp(0.08, 0.02) * 0.25, 0.004)               # terra smossa
    made.append(write(f'step_{i + 1}', x, 0.7))
for i in range(3):
    d = 0.34; x = np.zeros(int(d * SR))
    place(x, ping(0.3, rng.uniform(62, 80), 0.07) * 1.0, 0.0)                         # tonfo
    place(x, lp(noise(0.25), 400) * env_exp(0.25, 0.05) * 0.8, 0.0)
    place(x, bp(noise(0.12), 900, 3200) * env_exp(0.12, 0.02) * 0.5, 0.008)           # scricchiolio del carapace
    place(x, click(0.05, rng.uniform(1500, 2100), 0.006) * 0.6, 0.004)
    for _ in range(5): place(x, click(0.02, rng.uniform(3000, 5000), 0.002, 0.8) * rng.uniform(0.1, 0.25), rng.uniform(0.04, 0.2))   # detriti
    made.append(write(f'step_heavy_{i + 1}', soft(x, 1.5), 0.8))

# ---------------------------------------------------------------- chiacchiericcio, soffio
for i in range(3):
    d = rng.uniform(0.55, 0.9); x = np.zeros(int(d * SR))
    t = 0.02
    bursts = [(rng.uniform(0.0, 0.1), rng.uniform(0.15, 0.3)), (rng.uniform(0.3, 0.45), rng.uniform(0.12, 0.3))]
    for (b0, bl) in bursts:
        t = b0; rate = rng.uniform(26, 44)
        while t < min(d - 0.05, b0 + bl):
            place(x, click(0.03, rng.uniform(2800, 4200), 0.0025, 0.7) * rng.uniform(0.4, 1.0), t)
            t += 1.0 / rate * rng.uniform(0.7, 1.3)
    x += bp(noise(d), 3000, 7000) * 0.04 * lp(np.abs(noise(d)), 8) * 4
    made.append(write(f'chitter_{i + 1}', x, 0.55))
for i in range(2):
    d = rng.uniform(0.7, 1.0); n = int(d * SR); tt = t_axis(d)
    a = np.clip(tt / 0.12, 0, 1) * np.clip((d - tt) / 0.35, 0, 1)
    x = bp(noise(d), 2600, 9000) * (1 + 0.5 * np.sin(2 * np.pi * rng.uniform(15, 22) * tt)) * a
    saw = 2 * ((tt * rng.uniform(48, 60)) % 1) - 1
    x += lp(saw, 500) * 0.35 * a * (1 + 0.3 * lp(noise(d), 20))
    made.append(write(f'hiss_{i + 1}', soft(x, 1.3), 0.65))

# ---------------------------------------------------------------- strilli
for i in range(3):
    d = rng.uniform(0.6, 0.85)
    f = rng.uniform(650, 850)
    x = shriek(d, [(0, f * 0.8), (0.15, f * 1.6), (0.55, f * 1.45), (1.0, f * 0.9)], 1.0, 0.45)
    made.append(write(f'screech_{i + 1}', x, 0.85))
for i in range(3):
    d = rng.uniform(0.22, 0.32)
    f = rng.uniform(900, 1150)
    x = shriek(d, [(0, f * 1.4), (0.3, f * 1.8), (1.0, f)], 1.2, 0.25)
    made.append(write(f'hurt_{i + 1}', x, 0.8))
for i in range(2):
    d = rng.uniform(1.1, 1.4)
    f = rng.uniform(750, 900)
    x = shriek(d, [(0, f * 1.5), (0.25, f * 1.2), (0.7, f * 0.55), (1.0, f * 0.3)], 0.9, 0.6)
    x *= np.linspace(1, 0.4, len(x))
    g = bubbles(d, 18, 140, 420) * np.clip((t_axis(d) - d * 0.45) / (d * 0.3), 0, 1) * 0.5   # gorgoglio finale
    made.append(write(f'death_{i + 1}', soft(x + g, 1.6), 0.85))

# ---------------------------------------------------------------- morso
for i in range(3):
    d = 0.24; x = np.zeros(int(d * SR))
    place(x, click(0.04, rng.uniform(3200, 4200), 0.003, 1.2), 0.0)
    place(x, click(0.04, rng.uniform(2600, 3400), 0.0035, 1.0) * 0.8, rng.uniform(0.018, 0.03))
    sq = bp(noise(0.14), 250, 1400) * env_exp(0.14, 0.035) * (1 + 0.6 * np.sin(2 * np.pi * 38 * t_axis(0.14)))
    place(x, sq * 0.7, 0.03)                                                          # schiocco bagnato
    place(x, ping(0.1, rng.uniform(180, 240), 0.025) * 0.4, 0.028)
    made.append(write(f'bite_{i + 1}', soft(x, 1.4), 0.8))

# ---------------------------------------------------------------- mortaio di bile
for i in range(2):
    d = 1.0; x = np.zeros(int(d * SR)); tt = t_axis(0.3)
    f = 110 * np.exp(-tt * 9) + 38
    thump = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-tt / 0.09)
    place(x, thump * 1.2, 0.0)                                                        # colpo di pressione
    place(x, lp(noise(0.2), 700) * env_exp(0.2, 0.05) * 0.8, 0.0)
    place(x, bubbles(0.45, 26, 120, 520, 0.025) * 0.55, 0.02)                         # gorgoglio
    st = hp(noise(0.6), 2500) * np.clip(t_axis(0.6) / 0.05, 0, 1) * np.exp(-t_axis(0.6) / 0.18)
    place(x, st * 0.3, 0.08)                                                          # sfiato di vapore
    made.append(write(f'spit_{i + 1}', soft(x, 1.6), 0.9))
for i in range(2):
    d = 1.1; x = np.zeros(int(d * SR))
    place(x, lp(noise(0.3), 1200) * env_exp(0.3, 0.06) * 1.0, 0.0)                    # schizzo
    place(x, ping(0.3, 70, 0.06) * 0.8, 0.0)
    place(x, bubbles(0.5, 30, 200, 900, 0.018) * 0.5, 0.03)
    sz = hp(noise(0.9), 3000) * (0.6 + 0.4 * np.abs(lp(noise(0.9), 40)) * 3) * np.clip(t_axis(0.9) / 0.08, 0, 1) * np.exp(-t_axis(0.9) / 0.35)
    place(x, sz * 0.35, 0.1)                                                          # sfrigolio dell'acido
    made.append(write(f'bile_{i + 1}', soft(x, 1.4), 0.85))

print(f'{len(made)} suoni scritti in {os.path.normpath(OUT)}')
