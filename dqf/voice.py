"""Narration with Kokoro-82M (Apache-2.0, runs on CPU) + word timings for karaoke captions.

speak(lines, out_wav) -> {"words": [{"w","t0","t1"}], "duration": s, "lines": [{"text","t0","t1"}]}
Each line is spoken separately and placed at its own start time (`at`), so narration can be locked to
on-screen beats (quest window, scan, fact, outro). Timings come from Kokoro's own token timestamps.
"""
import numpy as np, soundfile as sf
from . import core

SR = 24000
_PIPE = {}


def pipe(lang="a"):
    if lang not in _PIPE:
        import torch  # noqa: F401  fully import torch first: spaCy's entry points pull in curated-transformers, which
        # fails with "torch.jit has no attribute script" if torch is still half-initialised (3D pilot run 2026-12-17)
        from kokoro import KPipeline
        _PIPE[lang] = KPipeline(lang_code=lang, repo_id="hexgrad/Kokoro-82M")
    return _PIPE[lang]


def say(text, voice="am_michael", speed=1.1):
    """One line -> (audio float32, words with times relative to the line start)."""
    p = pipe("b" if voice.startswith("b") else "a")
    chunks, words, off = [], [], 0.0
    for r in p(text, voice=voice, speed=speed):
        a = r.audio.numpy() if hasattr(r.audio, "numpy") else np.asarray(r.audio)
        for tk in (r.tokens or []):
            if tk.start_ts is None or not any(ch.isalnum() for ch in tk.text): continue
            words.append({"w": tk.text + (tk.whitespace and "" or ""), "t0": off + tk.start_ts, "t1": off + (tk.end_ts or tk.start_ts + .2)})
        chunks.append(a); off += len(a) / SR
    audio = np.concatenate(chunks) if chunks else np.zeros(1, np.float32)
    # trim Kokoro's lead-in/tail silence to the spoken words (keeps a 60 ms breath either side)
    if words:
        a0 = max(0.0, words[0]["t0"] - .06); a1 = min(len(audio) / SR, words[-1]["t1"] + .12)
        audio = audio[int(a0 * SR): int(a1 * SR)]
        words = [{**w, "t0": w["t0"] - a0, "t1": w["t1"] - a0} for w in words]
        fade = min(len(audio), int(.01 * SR)); audio[-fade:] *= np.linspace(1, 0, fade)
    # glue trailing punctuation back onto words (Kokoro tokenises "line." as "line" + ".")
    return audio.astype(np.float32), _attach_punct(words, text)


def _attach_punct(words, text):
    out, pos, low = [], 0, text
    for w in words:
        i = low.find(w["w"], pos)
        if i < 0: out.append(w); continue
        j = i + len(w["w"])
        while j < len(low) and low[j] in ".,!?;:": j += 1
        out.append({**w, "w": low[i:j]}); pos = j
    return out


def speak(lines, out_wav, voice="am_michael", speed=1.1, gap=0.0):
    """lines: [{"text", "at"(s, optional)}]. Lines without `at` follow the previous one after `gap`."""
    t, parts, words, placed = 0.0, [], [], []
    for ln in lines:
        a, w = say(ln["text"], voice, ln.get("speed", speed))
        start = max(t, ln.get("at", t))
        parts.append((start, a))
        words += [{**x, "t0": round(x["t0"] + start, 3), "t1": round(x["t1"] + start, 3)} for x in w]
        placed.append({"text": ln["text"], "t0": round(start, 3), "t1": round(start + len(a) / SR, 3)})
        t = start + len(a) / SR + gap
    total = int((t + .1) * SR)
    mix = np.zeros(total, np.float32)
    for start, a in parts:
        i = int(start * SR); mix[i:i + len(a)] += a[: total - i]
    sf.write(str(out_wav), mix, SR)
    return {"words": words, "duration": round(t, 3), "lines": placed, "voice": voice}


if __name__ == "__main__":     # audition: python -m dqf.voice am_michael am_fenrir ...
    import sys
    d = core.ROOT / "out/voices"; d.mkdir(parents=True, exist_ok=True)
    line = "Daily quest unlocked. Ten push-ups. Body in one straight line, elbows at forty-five. Quest complete. Plus three strength."
    for v in sys.argv[1:]:
        r = speak([{"text": line}], d / f"{v}.wav", voice=v)
        print(v, r["duration"], r["words"][:4])
