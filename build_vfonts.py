"""Build a craft-font-index 1.2 source from a manifest of upstream GitHub font repositories.

Usage: python build_vfonts.py MANIFEST CLONES_DIR GOOGLE_FONTS_INDEX OUT
CLONES_DIR holds shallow clones named owner__repo at the commit to pin. Every file is hashed from
those bytes; weight, width, style, axes, PostScript names and named instances come from the font.
Families already in the Google Fonts index, and licences other than OFL/Apache/UFL, are rejected.
"""
import hashlib, json, re, subprocess, sys
from pathlib import Path
from fontTools.ttLib import TTFont

MANIFEST, CLONES, GF, OUT = sys.argv[1:5]
# Checkout of the index repo and the commit in it that holds licences/<family>/OFL.txt copies.
LICENCE_REPO_DIR, LICENCE_REF = sys.argv[5:7]
ALLOWED_LICENCE_NAMES = {"OFL.txt", "LICENSE.txt", "LICENSE"}
man = json.load(open(MANIFEST))
gf = json.load(open(GF))
gf_names = {f["family"].casefold() for f in gf["families"]}
SOURCE = man["source"]

Q = "\"'\u201c\u201d\u2018\u2019"
RFN = re.compile(rf'Reserved\s+Font\s+Names?:?\s*((?:[{Q}][^{Q}]+[{Q}](?:\s*(?:,|and)\s*)?)+)', re.I)

def licence_kind(text):
    if "SIL Open Font License" in text or "SIL OPEN FONT LICENSE" in text:
        return "OFL"
    if "Apache License" in text:
        return "APACHE2"
    if "Ubuntu Font Licence" in text:
        return "UFL"
    return None

def licence_head(text):
    return re.split(r"This Font Software is licensed|SIL OPEN FONT LICENSE", text, maxsplit=1)[0]

def scripts_of(cmap):
    out = ["Latn"] if all(ord(c) in cmap for c in "AZaz") else []
    if all(c in cmap for c in (0x0410, 0x044F)):
        out.append("Cyrl")
    if all(c in cmap for c in (0x0391, 0x03C9)):
        out.append("Grek")
    return out

def font_entry(path, blob, repo_root):
    t = TTFont(path, lazy=True)
    os2, name = t["OS/2"], t["name"]
    italic = bool(os2.fsSelection & 1) or bool(t["head"].macStyle & 2) or "italic" in path.name.lower()
    e = {"path": str(path.relative_to(repo_root)), "size": len(blob), "sha256": hashlib.sha256(blob).hexdigest(),
         "style": "italic" if italic else "normal", "weight": max(1, min(1000, int(os2.usWeightClass)))}
    # Some upstream statics set the bold flag but leave usWeightClass at 400 (iA Writer Quattro).
    sub = (name.getDebugName(17) or name.getDebugName(2) or "").lower()
    if e["weight"] == 400 and re.fullmatch(r"bold( italic)?", sub):
        e["weight"] = 700
    width = {1: 50.0, 2: 62.5, 3: 75.0, 4: 87.5, 5: 100.0, 6: 112.5, 7: 125.0, 8: 150.0, 9: 200.0}.get(os2.usWidthClass, 100.0)
    if width != 100.0:
        e["width"] = width
    axes, insts = [], []
    if "fvar" in t:
        for a in t["fvar"].axes:
            axes.append({"tag": a.axisTag, "min": float(a.minValue), "max": float(a.maxValue)})
            if a.axisTag == "wght":
                e["weight"] = max(1, min(1000, int(round(a.defaultValue))))
        order = [a["tag"] for a in axes]
        for i in t["fvar"].instances:
            insts.append({"name": name.getDebugName(i.subfamilyNameID) or "",
                          "coordinates": {k: float(i.coordinates[k]) for k in order}})
    e["axes"] = axes
    ps = sorted({x for x in ([name.getDebugName(6)] + [name.getDebugName(i.postscriptNameID)
                 for i in (t["fvar"].instances if "fvar" in t else []) if i.postscriptNameID not in (None, 0xFFFF)]) if x})
    e["postscript"] = ps
    if insts:
        e["instances"] = insts
        want = "Italic" if italic or all(i["name"].endswith("Italic") for i in insts) else "Regular"
        pos = [k for k, i in enumerate(insts) if i["name"] == want]
        if pos:
            e["list_instance"] = pos[0]
    designer = name.getDebugName(9) or ""
    return e, set(t.getBestCmap() or {}), designer

# Languages, as the canonical generator derives them: every living language (known speaker
# population, not historical) whose base exemplar characters are all in the family's cmap.
import gflanguages
GF_LANG = {l["id"]: l for l in gf["languages"]}
LIVING = {}
for lid, l in gflanguages.LoadLanguages().items():
    if lid in GF_LANG and l.population and not l.historical and l.exemplar_chars.base:
        LIVING[lid] = {ord(c) for c in l.exemplar_chars.base if c not in " {}"}

families = []
for spec in man["families"]:
    if spec["family"].casefold() in gf_names:
        raise SystemExit(f"{spec['family']} is in Google Fonts")
    root = Path(CLONES) / spec["repo"].replace("/", "__")
    ref = subprocess.run(["git", "-C", str(root), "rev-parse", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()
    # ArtCraft Launcher rejects the whole index when a licence file isn't named OFL.txt,
    # LICENSE.txt or LICENSE. For other names, use the UTF-8 copy hosted in the index repo.
    lic_entry = None
    if spec["license"].split("/")[-1] not in ALLOWED_LICENCE_NAMES:
        slug = re.sub(r"[^a-z0-9]+", "-", spec["family"].lower()).strip("-")
        lic_path = f"licenses/{slug}/OFL.txt"
        lic_bytes = (Path(LICENCE_REPO_DIR) / lic_path).read_bytes()
        lic_entry = {"path": lic_path, "repo": man["index_repo"], "ref": LICENCE_REF}
    else:
        lic_bytes = (root / spec["license"]).read_bytes()
    enc = "utf-16" if lic_bytes[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8"
    lic_text = lic_bytes.decode(enc, "replace").replace("\r\n", "\n")
    kind = licence_kind(lic_text)
    if not kind:
        raise SystemExit(f"{spec['family']}: licence not OFL/Apache/UFL")
    head = licence_head(lic_text)
    files, cmap, designers = [], set(), []
    for p in spec["files"]:
        fp = root / p
        e, cm, d = font_entry(fp, fp.read_bytes(), root)
        files.append(e)
        cmap |= cm
        if d:
            designers.append(d)
    lang_ids = sorted(lid for lid, chars in LIVING.items() if chars <= cmap)
    scripts = sorted(set(scripts_of(cmap) or ["Latn"]) | {GF_LANG[l]["script"] for l in lang_ids})
    rfn = set()
    for m in RFN.finditer(head):
        rfn.update(n.strip() for n in re.findall(rf'[{Q}]([^{Q}]+)[{Q}]', m.group(1)))
    copyright_ = " ".join(l.strip().lstrip("#").strip() for l in head.splitlines() if l.strip() and "copyright" in l.lower())
    fam = {
        "family": spec["family"], "source": SOURCE,
        "designer": max(designers, key=designers.count) if designers else "",
        "categories": [spec["category"]], "subsets": [], "languages": [], "scripts": scripts,
        "license": kind,
        "license_file": ({"path": lic_entry["path"], "size": len(lic_bytes), "sha256": hashlib.sha256(lic_bytes).hexdigest(),
                          "repo": lic_entry["repo"], "ref": lic_entry["ref"]} if lic_entry else
                         {"path": spec["license"], "size": len(lic_bytes), "sha256": hashlib.sha256(lic_bytes).hexdigest()}),
        "repo": spec["repo"], "ref": ref, "tags": sorted(spec["tags"]),
        "reserved_names": sorted(rfn, key=str.lower),
        "upstream": f"https://github.com/{spec['repo']}",
        "sample_script": "Latn" if "Latn" in scripts else scripts[0],
        "files": sorted(files, key=lambda f: f["path"]),
    }
    if copyright_:
        fam["copyright"] = copyright_
    fam["_lang_ids"] = lang_ids
    families.append(fam)
    print(f"ok {spec['family']}: {kind}, {len(files)} files, {spec['repo']}@{ref[:8]}, rfn={fam['reserved_names']}", file=sys.stderr)

families.sort(key=lambda f: f["family"].casefold())
languages = sorted((GF_LANG[i] for i in {i for f in families for i in f["_lang_ids"]}), key=lambda l: l["id"])
lpos = {l["id"]: n for n, l in enumerate(languages)}
for f in families:
    f["languages"] = sorted(lpos[i] for i in f.pop("_lang_ids"))
    if not f["languages"]:
        print(f"note {f['family']}: no complete language coverage", file=sys.stderr)
revs = sorted({f"{f['repo']}@{f['ref']}" for f in families} | {f"{f['license_file']['repo']}@{f['license_file']['ref']}" for f in families if "repo" in f["license_file"]})
commit = hashlib.sha1("\n".join(revs).encode()).hexdigest()
scripts_used = sorted({s for f in families for s in f["scripts"]})
gf_scripts = {s["id"]: s for s in gf["scripts"]}
index = {
    "schema": 1, "version": "1.2", "source": SOURCE, "commit": commit,
    "source_info": {"id": SOURCE, "name": man["name"], "homepage": man["homepage"], "curated": False,
                    "file_urls": ["https://cdn.jsdelivr.net/gh/{repo}@{ref}/{path}",
                                  "https://raw.githubusercontent.com/{repo}/{ref}/{path}"]},
    "repo": man["index_repo"], "ref": commit,
    "languages": languages, "scripts": [gf_scripts[s] for s in scripts_used],
    "samples": {s: gf["samples"][s] for s in scripts_used if s in gf["samples"]},
    "families": families,
}
dump = lambda o: json.dumps(o, ensure_ascii=False, separators=(",", ":"))
head = {k: v for k, v in index.items() if k not in ("languages", "scripts", "samples", "families")}
text = (dump(head)[:-1] + ',\n"languages":[\n' + ",\n".join(dump(l) for l in languages) + "]"
        + ',\n"scripts":[\n' + ",\n".join(dump(s) for s in index["scripts"]) + "]"
        + ',\n"samples":{\n' + ",\n".join(f"{dump(k)}:{dump(v)}" for k, v in index["samples"].items()) + "}"
        + ',\n"families":[\n' + ",\n".join(dump(f) for f in families) + "]}\n")
json.loads(text)
open(OUT, "w", encoding="utf-8").write(text)
print(f"wrote {OUT}: {len(families)} families, {sum(len(f['files']) for f in families)} files, commit {commit}", file=sys.stderr)
