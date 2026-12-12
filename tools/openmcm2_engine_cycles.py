# SPDX-License-Identifier: MIT
# Copyright (c) 2026 the OpenMCM2 contributors
# Selected functions, verbatim from tools/freepack/make_sounds.py
# https://github.com/crspytopgn/openmcm2/tree/2b9cae57bf07f68810819c2a43b0b676dbec7524
# License: third_party/openmcm2/LICENSE-MIT
import os
import wave
import numpy as np
SR = 32000

def shelf(x, lo=None, hi=None, order=4):
    """High- and low-pass, by FFT (circular, so loops stay seamless)."""
    X = np.fft.rfft(x)
    f = np.fft.rfftfreq(len(x), 1 / SR)
    g = np.ones_like(f)
    if lo:
        g *= 1 - 1 / np.sqrt(1 + (f / lo) ** (2 * order))
    if hi:
        g /= np.sqrt(1 + (f / hi) ** (2 * order))
    return np.fft.irfft(X * g, len(x))


def write(path, x, level):
    """Writes `x` with its RMS at `level` dBFS (peaks kept under full)."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    rms = np.sqrt(np.mean(x ** 2)) or 1
    x = x / rms * 10 ** (level / 20)
    peak = np.max(np.abs(x))
    if peak > 0.97:
        x = np.tanh(x / peak * 1.4) / np.tanh(1.4) * 0.97
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((np.clip(x, -1, 1) * 32767).astype("<i2").tobytes())

def f0_frames(x, lo, hi, hop=0.01, win=0.12):
    N, H = int(win * SR), int(hop * SR)
    out = []
    for i in range(0, len(x) - N, H):
        s = x[i : i + N] * np.hanning(N)
        rms = np.sqrt(np.mean(s ** 2))
        S = np.fft.rfft(s, 2 * N)
        ac = np.fft.irfft(np.abs(S) ** 2)[:N]
        ac /= ac[0] + 1e-12
        a, b = int(SR / hi), int(SR / lo)
        k = a + int(np.argmax(ac[a:b]))
        out.append((i + N // 2, SR / k, ac[k], rms))
    return out


def cycles(x, lo, hi, conf, floor_db):
    """Single engine cycles: (period in samples, the cycle windowed over
    two periods round its firing peak)."""
    x = shelf(x, lo=lo * 0.6)
    low = shelf(x, hi=500)
    hop = int(0.01 * SR)
    frames = f0_frames(x, lo, hi)
    good = {c // hop: f for c, f, q, r in frames if q > conf and 20 * np.log10(r + 1e-9) > floor_db}
    if not good:
        return []
    starts = sorted(good)
    pos, end = starts[0] * hop, starts[-1] * hop
    # The firing peaks all point one way.
    sign = 1.0 if np.max(low) >= -np.min(low) else -1.0
    low = low * sign
    out, last, prev = [], None, None
    while pos < end:
        f = good.get(pos // hop)
        if f is None:
            later = [s for s in starts if s * hop > pos]
            if not later:
                break
            pos, last = later[0] * hop, None
            continue
        P = int(SR / f)
        a, b = max(0, pos - P // 3), min(len(x), pos + P // 3)
        m = a + int(np.argmax(low[a:b]))
        if last is not None and m - last < 0.6 * P:
            m = last + P
        # Line the cycle up with the one before (the same point of the
        # cycle each time), so the cycles laid end to end stay in step.
        if prev is not None and last is not None:
            best, at = -np.inf, m
            for shift in range(-P // 4, P // 4 + 1):
                c = m + shift
                if c - P < 0 or c + P >= len(x) or c - last < 0.7 * P:
                    continue
                seg = low[c - P // 2 : c + P // 2]
                if len(seg) != len(prev):
                    continue
                score = float(np.dot(seg, prev))
                if score > best:
                    best, at = score, c
            m = at
        if m - P >= 0 and m + P < len(x):
            out.append((P, x[m - P : m + P] * np.hanning(2 * P)))
            prev = low[m - P // 2 : m + P // 2]
        last, pos = m, m + P
    return out


def stretch(g, ratio):
    n = max(8, int(round(len(g) * ratio)))
    return np.interp(np.linspace(0, len(g) - 1, n), np.arange(len(g)), g)


def engine_loop(pool, fire_hz, seconds, form, rng, amp_jitter, time_jitter, miss=0.0, weak=1.0):
    """A loop of whole cycles at `fire_hz` firings a second."""
    K = max(2, int(round(seconds * fire_hz)))
    n = int(round(K * SR / fire_hz))
    out = np.zeros(n)
    period = SR / fire_hz
    scaled = np.array([P * form for P, _ in pool])
    # The cycles recorded nearest these revs sound most like them.
    near = np.argsort(np.abs(scaled - period))[: max(40, len(pool) // 4)]
    for k in range(K):
        g = pool[rng.choice(near)][1]
        if form != 1.0:
            g = stretch(g, form)
        # Faster than the cycle was recorded: only its middle, two of the
        # new periods wide, so the cycles stay distinct firings.
        if len(g) > 2 * period:
            half = int(period)
            g = g[len(g) // 2 - half : len(g) // 2 + half] * np.sqrt(np.hanning(2 * half))
        a = max(0.05, 1.0 + rng.normal(0, amp_jitter))
        if rng.random() < miss:
            a *= weak
        at = int(round(k * n / K + rng.normal(0, time_jitter) * period)) - len(g) // 2
        np.add.at(out, (np.arange(len(g)) + at) % n, g * a)
    return out

