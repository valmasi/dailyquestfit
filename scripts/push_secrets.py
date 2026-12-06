"""Copies the keys in .env to this repo's encrypted GitHub Actions secrets. Values are never printed."""
import pathlib, shutil, subprocess
R = pathlib.Path(__file__).resolve().parent.parent
gh = shutil.which("gh") or r"C:\Program Files\GitHub CLI\gh.exe"
SKIP = {"META_APP_SECRET"}          # only needed once, on this computer
for line in (R / ".env").read_text(encoding="utf8").splitlines():
    if "=" not in line or line.startswith("#"): continue
    k, v = line.split("=", 1)
    if k.strip() in SKIP: continue
    subprocess.run([gh, "secret", "set", k.strip()], input=v.strip(), text=True, check=True, cwd=R, stdout=subprocess.DEVNULL)
    print("set", k)
