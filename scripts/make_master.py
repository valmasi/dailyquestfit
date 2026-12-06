"""Make the character master sheet (LV.1 vs LV.99) with Gemini image. Run once; review by eye."""
import sys, re, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from dqf import core
doc = (core.ROOT / "docs/CHARACTER.md").read_text(encoding="utf8")
STYLE = re.search(r"STYLE: (.*?)\n\n", doc, re.S)[1].replace("\n", " ")
LOOK = re.search(r"LOOK: (.*?)\n\nTwo builds", doc, re.S)[1].replace("\n", " ")
out = core.ROOT / "assets/character"
n = sys.argv[1] if len(sys.argv) > 1 else "1"
prompt = f"""Character model sheet. {STYLE}
Character: {LOOK}
Show the SAME character twice, side by side, both full body, front view, standing relaxed with arms at the sides,
same scale, feet on the same ground line, whole body visible from hair to shoes with margin around.
LEFT figure = "level 1" build: lean, narrow shoulders, thin arms, slightly rounded shoulders, a little unsure.
RIGHT figure = "level 99" build: broad shoulders, big round deltoids, thick arms, V-taper torso, athletic legs, confident.
Identical face, hair and outfit on both. Flat pure chroma-green background (#00FF00), no shadows on the background,
no text, no labels."""
core.image(core.CFG["models"]["image_master"], prompt, aspect="16:9", size="2K", out=out / f"master_{n}.png")
core.log(f"saved master_{n}.png, spent ${core.spent['usd']:.3f}")
