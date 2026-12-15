"""Provider-independent AI video generation (owner 2026-12-15, Phase 1).

Production code calls ONLY `generate(Shot(...))`; providers are swappable behind it, so a model being retired (Veo 3.1
is gone from our key: 404 since late 2026) changes one entry in PROVIDERS, not the pipeline.

Routing rule (Phase 4): AI video is for short CINEMATIC shots where exact anatomy does not matter (an intro, a
transition, a mood shot). Every anatomy-critical exercise movement comes from the Blender pipeline instead.

Each result is cached by a hash of the request (cache/video/<hash>.mp4 + .json), so a re-render never pays twice, and
the real cost is recorded in the shared spend ledger (state/spend.json) under the daily cap.

  python -m dqf.videogen smoke        one 3 s 9:16 720p test clip (~$0.21)
"""
import base64, dataclasses, hashlib, json, os, pathlib, time
import requests
from . import core

CACHE = core.ROOT / "cache/video"


@dataclasses.dataclass
class Shot:
    prompt: str
    seconds: int = 4                       # whole seconds; providers clamp to their range
    aspect: str = "9:16"
    resolution: str = "720p"              # 360p | 720p | 1080p (upscaled) | 4k (upscaled)
    images: tuple = ()                     # reference / first-frame images (paths), in order
    first_frame: bool = False              # True: images[0] is the opening frame (image-to-video)
    provider: str = "omni"

    def key(self):
        h = hashlib.sha256(json.dumps({**dataclasses.asdict(self), "images": [hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()
                                                                              for p in self.images]}, sort_keys=True).encode())
        return h.hexdigest()[:20]


class Provider:
    name = "base"
    def cost(self, shot: Shot) -> float: raise NotImplementedError
    def generate(self, shot: Shot, out: pathlib.Path) -> dict: raise NotImplementedError


class GeminiOmni(Provider):
    """gemini-omni-1.2-flash via the v1beta Interactions API (synchronous; inline base64 MP4).
    Prices from aistudio.google.com/docs/pricing (Standard, read 2026-12-15): per second of output video."""
    name, model = "omni", "gemini-omni-1.2-flash"
    URL = "https://generativelanguage.googleapis.com/v1beta/interactions"
    PER_S = {"360p": .023, "720p": .0695, "1080p": .1043, "4k": .2085}
    MIN_S, MAX_S = 3, 15

    def cost(self, shot):
        return round(self.PER_S[shot.resolution] * min(self.MAX_S, max(self.MIN_S, shot.seconds)), 4)

    def generate(self, shot, out):
        secs = min(self.MAX_S, max(self.MIN_S, int(shot.seconds)))
        parts = []
        for p in shot.images:
            b = pathlib.Path(p).read_bytes()
            parts.append({"type": "image", "data": base64.b64encode(b).decode(),
                          "mime_type": "image/png" if str(p).lower().endswith(".png") else "image/jpeg"})
        body = {"model": self.model,
                "input": (parts + [{"type": "text", "text": shot.prompt}]) if parts else shot.prompt,
                "response_format": {"type": "video", "aspect_ratio": shot.aspect, "resolution": shot.resolution, "duration": f"{secs}s"}}
        if shot.first_frame and parts: body["generation_config"] = {"video_config": {"task": "image_to_video"}}
        core._budget()
        t0 = time.time()
        r = requests.post(self.URL, json=body, timeout=900, headers={"x-goog-api-key": os.environ["GEMINI_API_KEY"]})
        if r.status_code != 200: raise RuntimeError(f"omni {r.status_code}: {r.text[:500]}")
        d = r.json()
        vids = [c for s in d.get("steps", []) for c in (s.get("content") or []) if c.get("type") == "video"]
        if not vids: raise RuntimeError(f"omni returned no video: {json.dumps(d)[:500]}")
        v = vids[-1]
        if v.get("data"): out.write_bytes(base64.b64decode(v["data"]))
        else:
            q = requests.get(v["uri"], timeout=600, headers={"x-goog-api-key": os.environ["GEMINI_API_KEY"]}); q.raise_for_status(); out.write_bytes(q.content)
        u = d.get("usage") or {}
        # bill from the real usage when present: output video + thought tokens at $12/1M, input at $1.50/1M
        # (smoke test 2026-12-15: 17,376 video + 837 thought + 1,178 input tokens = $0.22 vs $0.208 from the per-second rate)
        usd = (round((u.get("total_output_tokens", 0) + u.get("total_thought_tokens", 0)) * 12e-6 + u.get("total_input_tokens", 0) * 1.5e-6, 4)
               if u.get("total_output_tokens") else self.cost(dataclasses.replace(shot, seconds=secs)))
        core.charge_usd(usd)
        return {"provider": self.name, "model": self.model, "seconds": secs, "usd": usd, "elapsed_s": round(time.time() - t0, 1),
                "interaction": d.get("id"), "usage": d.get("usage") or d.get("usageMetadata")}


PROVIDERS = {"omni": GeminiOmni()}


def generate(shot: Shot) -> pathlib.Path:
    """Cached, budget-checked generation. Returns the MP4 path."""
    CACHE.mkdir(parents=True, exist_ok=True)
    k = shot.key(); out = CACHE / f"{k}.mp4"; meta = CACHE / f"{k}.json"
    if out.exists() and meta.exists(): core.log(f"video cache hit {k}"); return out
    p = PROVIDERS[shot.provider]
    est = p.cost(shot)
    room = min(core.CFG["max_usd_per_run"] - core.spent["usd"], core.day_cap() - core.day_spent())
    if est > room: raise core.Hold(f"video shot needs ~${est:.2f}, only ${room:.2f} left under the caps")
    info = None
    for attempt in range(2):                  # bounded retry: one more try on a transient error, never a loop
        try: info = p.generate(shot, out); break
        except (requests.RequestException, RuntimeError) as e:
            core.log(f"  {p.name} attempt {attempt + 1} failed: {str(e)[:200]}")
            if attempt: raise
            time.sleep(20)
    core.save(meta, {**info, "shot": {**dataclasses.asdict(shot), "images": [str(x) for x in shot.images]}})
    core.log(f"video {k}: {info['seconds']} s via {info['model']} in {info['elapsed_s']} s, ${info['usd']:.3f}")
    return out


if __name__ == "__main__":
    import sys
    if sys.argv[1:] == ["smoke"]:
        ref = core.ROOT / "assets/character/stand_lv99.png"
        print(generate(Shot(prompt=(
            "Cinematic vertical shot. The young man from the image, in his teal sleeveless zip vest with copper trim, black "
            "joggers and teal-and-copper sneakers, stands in a dark room lit by cyan and gold neon game lights. He rolls his "
            "shoulders, then looks into the camera with a confident grin as the camera slowly pushes in. Smooth, stable, "
            "stylised animated look matching the image. No text, no dialogue."),
            seconds=3, resolution="720p", images=(ref,))))
