"""숏츠 3편 배경음악 — 직접 합성한 오리지널 음악(저작권 걱정 없음)
사용법: python3 music.py <출력폴더>
  s1: C장조 90bpm 오르골 — 8초 장면 전환에서 베이스·화음이 더해짐
  s2: F장조 85bpm 피아노 — '변치 않는 사랑' 리시안셔스, 8.5초 전환
  s3: G장조 106bpm 플럭 — 6.8초부터 경쾌하게, 11초 주문 안내에 반짝임
  promo30 / promo15: 홍보 영상 — 같은 곡을 장면 4개(30초는 8초씩, 15초는 4초씩)에 맞춤
"""
import sys
import numpy as np
from scipy.signal import fftconvolve, butter, sosfilt
from scipy.io import wavfile

SR = 44100
DUR = 15.0
N = int(SR * DUR)


def set_dur(d):
    global DUR, N
    DUR = d
    N = int(SR * d)
rng = np.random.default_rng(7)

NOTE = {'C': 0, 'C#': 1, 'Db': 1, 'D': 2, 'Eb': 3, 'E': 4, 'F': 5, 'F#': 6, 'Gb': 6, 'G': 7, 'Ab': 8, 'A': 9, 'Bb': 10, 'B': 11}


def hz(name):
    """'C5' → 주파수"""
    n, o = name[:-1], int(name[-1])
    midi = 12 * (o + 1) + NOTE[n]
    return 440.0 * 2 ** ((midi - 69) / 12)


def env(n, a=0.004, d=1.2):
    t = np.arange(n) / SR
    e = np.exp(-t / d)
    na = max(1, int(a * SR))
    e[:na] *= np.linspace(0, 1, na)
    return e


def place(buf, sig, t0, pan=0.0):
    i = int(t0 * SR)
    if i >= N:
        return
    sig = sig[: N - i]
    l, r = np.cos((pan + 1) * np.pi / 4), np.sin((pan + 1) * np.pi / 4)
    buf[0, i:i + len(sig)] += sig * l
    buf[1, i:i + len(sig)] += sig * r


def musicbox(f, vel=0.5, d=1.4):
    n = int(SR * (d * 3))
    t = np.arange(n) / SR
    s = (np.sin(2 * np.pi * f * t) + 0.35 * np.sin(2 * np.pi * 2 * f * t) * np.exp(-t / 0.4)
         + 0.12 * np.sin(2 * np.pi * 4.07 * f * t) * np.exp(-t / 0.15))
    return vel * s * env(n, 0.002, d)


def piano(f, vel=0.5, d=1.8):
    n = int(SR * (d * 3))
    t = np.arange(n) / SR
    s = np.zeros(n)
    for k, (amp, dec) in enumerate([(1, 1), (0.5, 0.6), (0.25, 0.4), (0.12, 0.25), (0.06, 0.18)], start=1):
        s += amp * np.sin(2 * np.pi * f * k * 1.0008 ** k * t) * np.exp(-t / (d * dec))
    return vel * s * env(n, 0.003, 10)


def pluck(f, vel=0.5, d=0.6):
    # Karplus-Strong 줄 튕김
    n = int(SR * d * 3)
    p = max(2, int(SR / f))
    buf = rng.uniform(-1, 1, p)
    out = np.zeros(n)
    for i in range(n):
        out[i] = buf[i % p]
        buf[i % p] = 0.5 * (buf[i % p] + buf[(i + 1) % p]) * 0.996
    return vel * out * env(n, 0.001, d)


def pad(freqs, dur, vel=0.12, attack=0.9, release=1.0):
    n = int(SR * (dur + release))
    t = np.arange(n) / SR
    s = np.zeros(n)
    for f in freqs:
        for det in (-0.12, 0.12):
            ff = f * 2 ** (det / 12)
            s += np.sin(2 * np.pi * ff * t) + 0.25 * np.sin(2 * np.pi * 2 * ff * t)
    s *= (1 + 0.08 * np.sin(2 * np.pi * 0.25 * t))
    e = np.ones(n)
    na = int(attack * SR)
    e[:na] = np.linspace(0, 1, na) ** 2
    nd = int(dur * SR)
    e[nd:] = np.linspace(1, 0, n - nd) ** 2
    return vel * s * e / (2 * len(freqs))


def bass(f, dur, vel=0.35):
    n = int(SR * (dur + 0.3))
    t = np.arange(n) / SR
    s = np.sin(2 * np.pi * f * t) + 0.2 * np.sin(2 * np.pi * 2 * f * t)
    return vel * s * env(n, 0.01, dur * 0.8)


def shaker(vel=0.05):
    n = int(SR * 0.09)
    s = rng.normal(0, 1, n)
    sos = butter(2, 6000, 'hp', fs=SR, output='sos')
    return vel * sosfilt(sos, s) * env(n, 0.004, 0.025)


def sparkle(buf, t0, base='C6', vel=0.18):
    # 반짝임: 위로 올라가는 종소리 6개
    steps = [0, 4, 7, 12, 16, 19]
    for i, st in enumerate(steps):
        f = hz(base) * 2 ** (st / 12)
        place(buf, musicbox(f, vel * (1 - i * 0.08), 0.9), t0 + i * 0.06, pan=-0.5 + i * 0.2)


def chord(root, quality='maj', octave=4):
    r = hz(root + str(octave))
    iv = {'maj': [0, 4, 7], 'min': [0, 3, 7]}[quality]
    return [r * 2 ** (i / 12) for i in iv]


def reverb(buf, wet=0.28, length=2.2):
    n = int(SR * length)
    t = np.arange(n) / SR
    ir = rng.normal(0, 1, (2, n)) * np.exp(-t / (length / 5))
    sos = butter(1, 5000, 'lp', fs=SR, output='sos')
    ir = sosfilt(sos, ir)
    ir /= np.sqrt((ir ** 2).sum(axis=1, keepdims=True))
    out = np.stack([fftconvolve(buf[c], ir[c])[:N] for c in range(2)])
    return (1 - wet) * buf + wet * out


def finish(buf, path):
    buf = reverb(buf)
    t = np.arange(N) / SR
    fade = np.ones(N)
    fade[: int(0.25 * SR)] = np.linspace(0, 1, int(0.25 * SR))
    fo = int(1.4 * SR)
    fade[-fo:] = np.linspace(1, 0, fo) ** 1.5
    buf *= fade
    buf /= np.max(np.abs(buf)) + 1e-9
    buf *= 0.7
    wavfile.write(path, SR, (buf.T * 32767).astype(np.int16))


def arps(buf, prog, bar, beats, inst, octave, pattern, vel, start_bar=0, pan=0.0, swing=0.0):
    beat = bar / beats
    for b, (root, q) in enumerate(prog):
        if b < start_bar:
            continue
        notes = chord(root, q, octave)
        notes = notes + [notes[0] * 2]
        for k, idx in enumerate(pattern):
            if idx is None:
                continue
            tt = b * bar + k * beat / 2 + (swing if k % 2 else 0)
            if tt >= DUR - 0.3:
                continue
            place(buf, inst(notes[idx], vel * (0.85 + 0.15 * rng.random())), tt, pan)


# ------------------------------------------------------------------ s1
def s1(path):
    buf = np.zeros((2, N))
    bar = 60 / 90 * 4  # 2.667초 → 3마디 = 8초
    prog = [('C', 'maj'), ('A', 'min'), ('F', 'maj'), ('G', 'maj'), ('C', 'maj'), ('F', 'maj')]
    arps(buf, prog, bar, 4, musicbox, 5, [0, 2, 1, 3, 2, 1, 3, 2], 0.22, pan=0.25)
    for b, (r, q) in enumerate(prog):
        place(buf, pad(chord(r, q, 4), bar, 0.10 if b < 3 else 0.16), b * bar)
        if b >= 3:  # 8초 장면 전환부터 베이스
            place(buf, bass(hz(r + '2'), bar * 0.9), b * bar)
    melody = [(8.0, 'E6'), (8.67, 'D6'), (9.33, 'C6'), (10.0, 'D6'), (10.67, 'E6'), (11.33, 'G6'), (12.0, 'A6'), (12.67, 'G6')]
    for t0, nm in melody:
        place(buf, musicbox(hz(nm), 0.20, 1.6), t0, pan=-0.2)
    sparkle(buf, 13.35, 'C6', 0.14)
    place(buf, pad(chord('C', 'maj', 4), 1.4, 0.14), 13.35)
    finish(buf, path)


# ------------------------------------------------------------------ s2
def s2(path):
    buf = np.zeros((2, N))
    bar = 60 / 85 * 4  # 2.824초 → 3마디 = 8.47초
    prog = [('F', 'maj'), ('D', 'min'), ('Bb', 'maj'), ('C', 'maj'), ('F', 'maj'), ('Bb', 'maj')]
    arps(buf, prog, bar, 4, piano, 4, [0, 2, 1, 2, 3, 2, 1, 2], 0.16, pan=-0.15)
    for b, (r, q) in enumerate(prog):
        place(buf, pad(chord(r, q, 3), bar, 0.10), b * bar)
        place(buf, piano(hz(r + '2'), 0.22, 2.2), b * bar)
    # 따뜻한 윗선율 — '변치 않는 사랑'
    melody = [(0.0, 'A5', 0.20), (1.41, 'C6', 0.17), (2.82, 'F5', 0.20), (4.24, 'A5', 0.17), (5.65, 'D6', 0.20), (7.06, 'C6', 0.17),
              (8.47, 'C6', 0.22), (9.18, 'D6', 0.18), (9.88, 'F6', 0.22), (11.29, 'E6', 0.2), (11.99, 'D6', 0.18), (12.7, 'C6', 0.2)]
    for t0, nm, v in melody:
        place(buf, piano(hz(nm), v, 2.4), t0, pan=0.2)
    place(buf, pad(chord('F', 'maj', 4), 1.4, 0.14), 13.6)
    place(buf, piano(hz('F5'), 0.2, 2.5), 13.6)
    finish(buf, path)


# ------------------------------------------------------------------ s3
def s3(path):
    buf = np.zeros((2, N))
    bar = 60 / 106 * 4  # 2.264초 → 3마디 = 6.79초
    prog = [('G', 'maj'), ('E', 'min'), ('C', 'maj'), ('D', 'maj'), ('G', 'maj'), ('C', 'maj'), ('D', 'maj')]
    arps(buf, prog[:3], bar, 4, musicbox, 5, [0, None, 2, None, 1, None, 3, None], 0.2, pan=0.2)
    arps(buf, prog, bar, 4, pluck, 4, [0, 2, 1, 2, 3, 2, 1, 2], 0.30, start_bar=3, pan=-0.2)
    beat = bar / 4
    for b, (r, q) in enumerate(prog):
        place(buf, pad(chord(r, q, 4), bar, 0.09 if b < 3 else 0.14), b * bar)
        if b >= 3:  # 6.8초부터 경쾌하게
            place(buf, bass(hz(r + '2'), bar * 0.45, 0.38), b * bar)
            place(buf, bass(hz(r + '2'), bar * 0.45, 0.28), b * bar + 2 * beat)
            for k in range(8):
                tt = b * bar + k * beat / 2
                if tt < DUR - 1.2:
                    place(buf, shaker(0.05 if k % 2 else 0.03), tt, pan=0.35)
    melody = [(6.79, 'B5'), (7.36, 'D6'), (7.92, 'G6'), (9.06, 'F#6'), (9.62, 'E6'), (10.19, 'D6')]
    for t0, nm in melody:
        place(buf, musicbox(hz(nm), 0.2, 1.3), t0)
    sparkle(buf, 11.0, 'G5', 0.2)  # 11초 주문 안내
    place(buf, pad(chord('G', 'maj', 4), 2.6, 0.16), 11.3)
    place(buf, bass(hz('G2'), 2.4, 0.3), 11.3)
    finish(buf, path)


# ------------------------------------------------------------------ 홍보 영상
def promo(path, dur):
    """장면 4개: 브랜드 소개 → 편지가 도착하기까지 → 받는 사람별 꽃다발 → 주문 안내
    30초: 90bpm(한 마디 2.667초, 장면마다 3마디) / 15초: 120bpm(한 마디 2초, 장면마다 2마디)"""
    set_dur(dur)
    buf = np.zeros((2, N))
    scene = dur / 4 if dur < 20 else 8.0
    bars_per = 2 if dur < 20 else 3
    bar = scene / bars_per
    beat = bar / 4
    sec = [[('C', 'maj'), ('A', 'min'), ('F', 'maj')],
           [('F', 'maj'), ('G', 'maj'), ('E', 'min')],
           [('A', 'min'), ('F', 'maj'), ('G', 'maj')],
           [('C', 'maj'), ('F', 'maj'), ('C', 'maj')]]
    prog = [c for part in sec for c in part[:bars_per]]
    if bars_per == 2:
        prog[-1] = ('C', 'maj')
    for b, (r, q) in enumerate(prog):
        part = b // bars_per
        t0 = b * bar
        place(buf, pad(chord(r, q, 4), bar, [0.09, 0.12, 0.15, 0.14][part]), t0)
        # 1장면: 오르골만 / 2장면: 피아노 아르페지오 + 베이스 / 3장면: 윗선율까지 / 4장면: 반짝임 후 마무리
        if part in (0, 3):
            notes = chord(r, q, 5) + [chord(r, q, 6)[0]]
            for k, idx in enumerate([0, 2, 1, 3, 2, 1, 3, 2]):
                tt = t0 + k * beat / 2
                if tt < dur - 1.0:
                    place(buf, musicbox(notes[idx], 0.2 * (0.85 + 0.15 * rng.random()), 1.3), tt, 0.25)
        if part in (1, 2):
            notes = chord(r, q, 4) + [chord(r, q, 5)[0]]
            for k, idx in enumerate([0, 2, 1, 2, 3, 2, 1, 2]):
                place(buf, piano(notes[idx], 0.15 * (0.85 + 0.15 * rng.random()), 1.6), t0 + k * beat / 2, -0.15)
        if part >= 1:
            place(buf, bass(hz(r + '2'), bar * 0.9, 0.32), t0)
    s3_start = 2 * scene
    mel = ['E6', 'D6', 'C6', 'D6', 'E6', 'G6', 'A6', 'G6', 'E6', 'D6', 'E6', 'G6']
    step = bar / 2 if bars_per == 3 else bar / 3
    for i, nm in enumerate(mel):
        tt = s3_start + i * step
        if tt < 3 * scene - 0.2:
            place(buf, musicbox(hz(nm), 0.2, 1.5), tt, -0.2)
    sparkle(buf, 3 * scene, 'C6', 0.16)
    place(buf, pad(chord('C', 'maj', 4), dur - 3 * scene, 0.12), 3 * scene + 0.2)
    finish(buf, path)


if __name__ == '__main__':
    out = sys.argv[1] if len(sys.argv) > 1 else '.'
    for name, fn in (('s1', s1), ('s2', s2), ('s3', s3)):
        set_dur(15.0)
        fn(f'{out}/{name}.wav')
        print('done', name)
    promo(f'{out}/promo30.wav', 30.0)
    print('done promo30')
    promo(f'{out}/promo15.wav', 15.0)
    print('done promo15')
