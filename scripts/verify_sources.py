"""Check every fact source on Crossref (DOI resolves, title matches) and mark facts verified.
python scripts/verify_sources.py   (free; polite User-Agent; no personal data sent)"""
import sys, pathlib, re, difflib, requests, yaml
ROOT = pathlib.Path(__file__).resolve().parent.parent
p = ROOT / "data/facts.yml"
raw = p.read_text(encoding="utf8"); facts = yaml.safe_load(raw)
ok_all = True
for fid, f in facts.items():
    ok = True
    for s in f["sources"]:
        r = requests.get(f"https://api.crossref.org/works/{s['doi']}", headers={"User-Agent": "dailyquestfit-factcheck/1.0"}, timeout=30)
        title = r.json()["message"]["title"][0] if r.status_code == 200 else ""
        sim = difflib.SequenceMatcher(None, title.lower(), s["title"].lower()).ratio()
        good = r.status_code == 200 and sim > .9
        print(f"{fid}: {s['doi']} -> {'OK' if good else 'FAIL'} ({sim:.2f}) {title[:80]}")
        ok &= good
    raw = re.sub(rf"(^{fid}:\n(?:  .*\n|    .*\n|      .*\n)*?  verified: )\w+", lambda m: m[1] + ("true" if ok else "false"), raw, flags=re.M)
    ok_all &= ok
p.write_text(raw, encoding="utf8")
sys.exit(0 if ok_all else 1)
