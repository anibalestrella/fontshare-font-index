"""Check that every file in a craft-font-index downloads and matches its size and sha256.

Usage: python3 check_index.py [INDEX_URL_OR_PATH] [--template N] [--family NAME]
  --template N   which source_info.file_urls template to test (0 = jsDelivr, 1 = GitHub raw; default: all)
  --family NAME  check one family only
"""
import hashlib, json, sys, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor

args = sys.argv[1:]
src = next((a for a in args if not a.startswith("--") and args[args.index(a) - 1] not in ("--template", "--family")),
           "https://anibalestrella.github.io/fontshare-font-index/index.json")
tmpl_sel = int(args[args.index("--template") + 1]) if "--template" in args else None
fam_sel = args[args.index("--family") + 1].lower() if "--family" in args else None

raw = urllib.request.urlopen(src).read() if src.startswith("https://") else open(src, "rb").read()
idx = json.loads(raw)
templates = idx["source_info"]["file_urls"]
use = [tmpl_sel] if tmpl_sel is not None else range(len(templates))

def url(t, fam, entry):
    path = "/".join(urllib.parse.quote(s, safe="-._~") for s in entry["path"].split("/"))
    repo = entry.get("repo", fam.get("repo", idx.get("repo")))
    ref = entry.get("ref", fam.get("ref", idx.get("ref")))
    return t.replace("{repo}", repo).replace("{ref}", ref).replace("{path}", path)

jobs = []
for fam in idx["families"]:
    if fam_sel and fam["family"].lower() != fam_sel:
        continue
    for entry in [fam["license_file"]] + fam["files"]:
        for i in use:
            jobs.append((fam["family"], i, entry, url(templates[i], fam, entry)))

def check(job):
    name, i, entry, u = job
    try:
        b = urllib.request.urlopen(u, timeout=120).read()
    except Exception as e:
        return False, f"{name} [t{i}] {u}: {e}"
    if len(b) != entry["size"] or hashlib.sha256(b).hexdigest() != entry["sha256"]:
        return False, f"{name} [t{i}] {u}: size/sha256 mismatch"
    return True, None

with ThreadPoolExecutor(8) as ex:
    res = list(ex.map(check, jobs))
bad = [m for ok, m in res if not ok]
for m in bad:
    print("FAIL", m)
print(f"{len(jobs) - len(bad)}/{len(jobs)} downloads OK across template(s) {list(use)}")
sys.exit(1 if bad else 0)
