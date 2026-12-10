"""Original music and sound effects, synthesised (no licences, no API costs), and the final mix.

Music: half-time gym "phonk" locked to the rep tempo (2 beats per rep), so every rep lands on the beat:
808 kick + drive, clap on 3, rolling trap hats, a cowbell riff (808 cowbell = two detuned squares),
an 808 bass following the riff root, and a dark pad. The riff/key/pattern come from the episode seed.
SFX: whoosh, quest blip, rep coin (pitch rises each rep), scan sweep, lore chime, level-up, stamp.
Mix: music ducked under the voice, sfx on top, -14 LUFS integrated, peaks under -1 dBFS.
"""
import numpy as np, soundfile as sf
from scipy import signal

R = 48000


def _t(n): return np.arange(n) / R
def _sos(kind, f, order=2): return signal.butter(order, f, kind, fs=R, output="sos")
def lp(x, f, o=2): return signal.sosfilt(_sos("lowpass", f, o), x)
def hp(x, f, o=2): return signal.sosfilt(_sos("highpass", f, o), x)
def bp(x, lo, hi, o=2): return signal.sosfilt(_sos("bandpass", [lo, hi], o), x)
def dec(n, tau): return np.exp(-_t(n) / tau)
def norm(x, peak=.9): m = np.abs(x).max(); return x * (peak / m) if m > 0 else x
def sq(f, n, duty=.5): return np.where((_t(n) * f) % 1 < duty, 1.0, -1.0)
def saw(f, n): return 2 * ((_t(n) * f) % 1) - 1
def midi(m): return 440 * 2 ** ((m - 69) / 12)


def add(buf, x, at, g=1.0):
    i = int(at * R)
    if i >= len(buf): return
    x = x[: len(buf) - i]; buf[i:i + len(x)] += x * g


# ---------- drums ----------
def kick808(d=.55, f0=150, f1=42, drive=2.2):
    n = int(d * R); t = _t(n)
    f = f1 + (f0 - f1) * np.exp(-t / .035)
    x = np.sin(2 * np.pi * np.cumsum(f) / R) * dec(n, .22)
    return norm(np.tanh(x * drive), .95)


def clap(seed=1):
    rng = np.random.default_rng(seed); n = int(.3 * R)
    env = np.zeros(n)
    for k, o in enumerate((0, .011, .022)): env[int(o * R):] += dec(n - int(o * R), .006 if k < 2 else .09)
    return norm(bp(rng.standard_normal(n), 900, 5000) * env, .7)


def hat(seed=2, open_=False):
    rng = np.random.default_rng(seed); n = int((.18 if open_ else .05) * R)
    return norm(hp(rng.standard_normal(n), 7000, 4) * dec(n, .06 if open_ else .012), .35)


def cowbell(f=587, d=.32):
    n = int(d * R)
    x = sq(f, n) + sq(f * 1.4806, n)
    return norm(bp(x, 600, 3800) * (dec(n, .05) * .7 + dec(n, .2) * .3), .5)


def bass808(f, d):
    n = int(d * R); t = _t(n)
    x = np.sin(2 * np.pi * f * t + 2 * np.sin(2 * np.pi * f * t) * dec(n, .05))
    env = np.minimum(1, t / .005) * np.minimum(1, (d - t) / .04).clip(0) * (.6 + .4 * dec(n, .5))
    return np.tanh(x * env * 1.6) * .8


def pad(freqs, d, seed=3):
    n = int(d * R); rng = np.random.default_rng(seed); x = np.zeros(n)
    for f in freqs:
        for det in (-.12, 0, .11): x += saw(f * 2 ** (det / 12), n) * .33
    x = lp(x, 1400, 2)
    env = np.minimum(1, _t(n) / .6) * np.minimum(1, (d - _t(n)) / .6).clip(0)
    return norm(x * env, .25)


def music(duration, rep, seed=7, intro=1.6, outro_at=None):
    """Phonk loop: 1 beat = rep/2 s. Drops in after the hook (`intro`), lifts for the outro."""
    rng = np.random.default_rng(seed)
    beat = rep / 2
    n = int((duration + 1) * R); buf = np.zeros(n)
    root = 33 + int(rng.integers(0, 7))            # A1..D#2
    scale = [0, 1, 3, 5, 7, 8, 10]                  # phrygian: the dark phonk colour
    riff = [int(rng.choice([0, 0, 3, 5, 7, 10, 12, 8])) for _ in range(8)]   # 8 eighth-notes per bar
    rhythm = rng.choice([[1, 0, 1, 1, 0, 1, 1, 0], [1, 1, 0, 1, 1, 0, 1, 0], [1, 0, 1, 0, 1, 1, 0, 1]])
    bars_roots = [0, 0, -4 if rng.random() < .5 else 3, -2]
    K, CL = kick808(), clap(seed)
    bar = beat * 4
    add(buf, pad([midi(root + 24), midi(root + 27)], intro + .3, seed), 0, 1.0)   # hook: a dark swell only
    t, b = intro, 0
    while t < duration + .5:
        lift = outro_at is not None and t >= outro_at - .01
        br = bars_roots[b % 4]
        for s16 in range(16):                          # 16th grid
            ts = t + s16 * beat / 4
            if s16 in (0, 10) or (s16 == 7 and rng.random() < .5): add(buf, K, ts, .9)
            if s16 == 8: add(buf, CL, ts, .55)
            if s16 % 2 == 0 or (lift and rng.random() < .5): add(buf, hat(seed + s16), ts, .5)
            if s16 == 14 and rng.random() < .4:        # trap hat roll
                for k in range(3): add(buf, hat(seed + 40 + k), ts + k * beat / 12, .35)
        for e in range(8):                             # cowbell riff in eighths
            if rhythm[e]: add(buf, cowbell(midi(root + 36 + riff[e] + br)), t + e * beat / 2, .42 if lift else .34)
        add(buf, bass808(midi(root + br), bar * .95), t, .55)
        if b % 2 == 0: add(buf, pad([midi(root + 24 + br), midi(root + 27 + br), midi(root + 31 + br)], bar * 2, seed), t, .9)
        t += bar; b += 1
    return buf[: int(duration * R)]


# ---------- sound effects ----------
def whoosh(d=.45, seed=11):
    n = int(d * R); rng = np.random.default_rng(seed); x = rng.standard_normal(n)
    env = np.sin(np.pi * np.clip(_t(n) / d, 0, 1)) ** 2
    lo = np.linspace(300, 4000, n)
    y = np.zeros(n); blk = 1024
    for i in range(0, n, blk):
        f = float(lo[i]); y[i:i + blk] = bp(x[i:i + blk], max(80, f * .5), min(R / 2 - 100, f * 1.5))
    return norm(y * env, .5)


def impact(d=.7, seed=13):
    """Kinetic hook (2026-12-10): a deep boom + crack on the first video frame's punch-in."""
    n = int(d * R); rng = np.random.default_rng(seed)
    boom = kick808(d, 110, 34, 3.0)[:n]
    crack = hp(rng.standard_normal(n), 1500) * dec(n, .025)
    return norm(boom + .5 * crack, .9)


def riser(d=1.2, seed=17):
    """Kinetic hook: a rising noise + saw sweep under the charging XP bar, peaking as the quest opens."""
    n = max(1, int(d * R)); rng = np.random.default_rng(seed); x = rng.standard_normal(n)
    env = (_t(n) / d) ** 2
    f = np.linspace(400, 5000, n); y = np.zeros(n); blk = 1024
    for i in range(0, n, blk):
        c = float(f[i]); y[i:i + blk] = bp(x[i:i + blk], c * .6, min(R / 2 - 100, c * 1.4))
    ph = np.cumsum(np.linspace(110, 440, n)) / R
    tone = lp(2 * (ph % 1) - 1, 3000) * .35
    return norm((y + tone) * env, .5)


def blip(f=880, d=.12):
    n = int(d * R); x = sq(f, n, .25) * dec(n, .04) + sq(f * 1.5, n, .25) * dec(n, .03) * .5
    return norm(lp(x, 6000), .35)


def quest_open():
    out = np.zeros(int(.6 * R))
    for k, m in enumerate((76, 81, 88)): add(out, blip(midi(m), .16), k * .07, 1)
    add(out, whoosh(.35, 3), 0, .5)
    return norm(out, .55)


def coin(k):
    """Rep tick: a short two-note coin whose pitch climbs each rep."""
    base = 72 + min(k, 12)
    out = np.zeros(int(.3 * R)); add(out, blip(midi(base), .08), 0); add(out, blip(midi(base + 7), .2), .06)
    return norm(out, .4)


def scan_sweep(d=.6):
    n = int(d * R); t = _t(n); f = 300 + 2200 * (t / d) ** 2
    x = np.sin(2 * np.pi * np.cumsum(f) / R) * .5 + hp(np.random.default_rng(5).standard_normal(n), 3000) * .15
    return norm(x * np.sin(np.pi * t / d), .4)


def chime():
    out = np.zeros(int(1.2 * R))
    for k, m in enumerate((84, 88, 91, 96)):
        n = int(1.0 * R); add(out, np.sin(2 * np.pi * midi(m) * _t(n)) * dec(n, .35), k * .05, .3)
    return norm(out, .4)


def level_up():
    out = np.zeros(int(1.6 * R))
    for k, m in enumerate((72, 76, 79, 84, 88)): add(out, blip(midi(m), .22), k * .08, 1)
    n = int(1.0 * R); add(out, (sq(midi(91), n, .25) * .3 + np.sin(2 * np.pi * midi(96) * _t(n)) * .4) * dec(n, .4), .42, .8)
    return norm(lp(out, 9000), .6)


def stamp():
    out = np.zeros(int(.8 * R)); add(out, kick808(.6, 180, 45, 4), 0, 1)
    rng = np.random.default_rng(9); n = int(.4 * R); add(out, lp(rng.standard_normal(n), 2500) * dec(n, .05), 0, .6)
    return norm(out, .9)


def shatter():
    """The boss HP bar breaks on the last rep: a glassy crack (bright filtered noise + falling sparkle tones)."""
    out = np.zeros(int(.9 * R)); rng = np.random.default_rng(13)
    n = int(.5 * R); add(out, hp(rng.standard_normal(n), 3500) * dec(n, .07), 0, .8)
    for k, m in enumerate((100, 96, 103, 98, 105)):
        n = int(.25 * R); add(out, np.sin(2 * np.pi * midi(m) * _t(n)) * dec(n, .06), .02 + k * .05, .35)
    add(out, kick808(.35, 120, 50, 3), 0, .5)
    return norm(out, .6)


def achieve():
    """Achievement toast: a soft two-note 'bloop' (sine + a little square sparkle), distinct from the coin and level-up."""
    out = np.zeros(int(.9 * R))
    for k, m in enumerate((79, 86)):
        n = int(.6 * R); x = np.sin(2 * np.pi * midi(m) * _t(n)) * dec(n, .18) + sq(midi(m + 12), n, .25) * dec(n, .05) * .15
        add(out, x, k * .11, .9)
    return norm(lp(out, 7000), .4)


# ---------- mix ----------
def _env(x, win=.08):
    k = max(1, int(win * R)); e = np.sqrt(np.convolve(x ** 2, np.ones(k) / k, mode="same")); return e


def mix(duration, voice_wav, cues, rep, seed, intro, outro_at, out_wav, lufs=-14.0):
    n = int(duration * R)
    v = np.zeros(n)
    if voice_wav:
        a, sr = sf.read(str(voice_wav))
        if a.ndim > 1: a = a.mean(1)
        if sr != R: a = signal.resample_poly(a, R, sr)
        a = hp(a, 70); v[: min(n, len(a))] = a[:n]
    m = music(duration, rep, seed, intro, outro_at)
    # duck: music down ~7 dB under speech, smoothly
    ve = _env(v); duck = 1 - .55 * np.clip(ve / (ve.max() + 1e-9) * 4, 0, 1)
    duck = signal.sosfilt(_sos("lowpass", 6), duck)
    m = m[:n] * duck[: len(m)]
    fx = np.zeros(n)
    lib = {"whoosh": whoosh, "quest": quest_open, "scan": scan_sweep, "chime": chime, "levelup": level_up, "stamp": stamp, "shatter": shatter, "achieve": achieve, "impact": impact}
    for c in cues:
        x = (coin(c.get("k", 0)) if c["name"] == "coin" else riser(c["d"]) if c["name"] == "riser" else lib[c["name"]]())
        add(fx, x, c["t"], c.get("g", 1.0))
    master = v * 1.0 + m * .42 + fx * .6
    # loudness to -14 LUFS measured on the STEREO file we write (dual mono reads ~3 dB louder than mono)
    import pyloudnorm as pyln
    meter = pyln.Meter(R)
    st = np.stack([master, master], 1)
    master = master * 10 ** ((lufs - meter.integrated_loudness(st)) / 20)
    ceil = 10 ** (-1.2 / 20)
    master = np.where(np.abs(master) > ceil * .8, np.sign(master) * (ceil * .8 + (ceil * .2) * np.tanh((np.abs(master) - ceil * .8) / (ceil * .2))), master)
    sf.write(str(out_wav), np.stack([master, master], 1).astype(np.float32), R, subtype="PCM_16")
    st = np.stack([master, master], 1)
    return {"lufs": round(float(meter.integrated_loudness(st)), 2), "peak_db": round(float(20 * np.log10(np.abs(master).max() + 1e-9)), 2)}
