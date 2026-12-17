"""Build a craft-font-index 1.2 source for Fontshare's OFL families.

Base: DeadpixelDesign/artcraft-font-sources indexes/fontshare.json (pinned upstream repos/refs).
Enrichment: storytold/craft-font-index google-fonts.json (designer, categories, tags, languages, samples).
Verification: every license file and every variable font is re-downloaded from GitHub at its pinned
ref and checked against size + sha256; reserved names are parsed from the licence text; variable-font
named instances are read from fvar.
"""
import hashlib, io, json, re, sys, urllib.parse, urllib.request
from fontTools.ttLib import TTFont

BASE, GF, OUT = sys.argv[1], sys.argv[2], sys.argv[3]
SOURCE_ID = "fontshare-ofl"
RAW = "https://raw.githubusercontent.com/{repo}/{ref}/{path}"

def fetch(repo, ref, path):
    url = RAW.format(repo=repo, ref=ref, path="/".join(urllib.parse.quote(s) for s in path.split("/")))
    with urllib.request.urlopen(url, timeout=120) as r:
        return r.read()

def verify(blob, size, sha, what):
    if len(blob) != size or hashlib.sha256(blob).hexdigest() != sha:
        raise SystemExit(f"MISMATCH {what}: got {len(blob)}/{hashlib.sha256(blob).hexdigest()}")

Q = "\"'\u201c\u201d\u2018\u2019"
RFN = re.compile(rf'Reserved\s+Font\s+Names?\s+((?:[{Q}][^{Q}]+[{Q}](?:\s*(?:,|and)\s*)?)+)', re.I)
def reserved_names(text):
    head = text.split("This Font Software is licensed", 1)[0]
    names = set()
    for m in RFN.finditer(head):
        names.update(n.strip() for n in re.findall(rf'[{Q}]([^{Q}]+)[{Q}]', m.group(1)))
    return sorted(names, key=str.lower)

def copyright_lines(text):
    head = text.split("This Font Software is licensed", 1)[0]
    return " ".join(l.strip() for l in head.splitlines() if l.strip())

JUNK = re.compile(r"(^|/)(legacy|old|archives?|sources?|src|web ?fonts?|webfonts|v\d[\w.]*beta|fonts \d[\d.]*)(/|$)|unhinted|-VTT|-source\.|-NH\.", re.I)

def select_files(files):
    """One file per static face (style, weight, width), as the canonical index requires.

    Shipped files win over legacy/archive/source/web copies; then TTF over OTF (what Google Fonts
    serves); then the shortest path. Variable files keep only non-junk copies, unless all are junk.
    """
    def rank(x):
        return (bool(JUNK.search(x["path"])), not x["path"].lower().endswith(".ttf"), len(x["path"]), x["path"])
    # Clients install a family's files side by side, so file names must be unique too.
    var = [x for x in files if x.get("axes")]
    clean_var = [x for x in var if not JUNK.search(x["path"])] or var
    chosen, names, faces = [], set(), set()
    for x in sorted(clean_var, key=rank) + sorted((x for x in files if not x.get("axes")), key=rank):
        name = x["path"].rsplit("/", 1)[-1].lower()
        face = None if x.get("axes") else (x["style"], x["weight"], x.get("width", 100))
        if name in names or (face and face in faces):
            continue
        names.add(name)
        if face:
            faces.add(face)
        chosen.append(x)
    return sorted(chosen, key=lambda x: x["path"])

base = json.load(open(BASE))
gf = json.load(open(GF))
gf_by = {f["family"].lower(): f for f in gf["families"]}
gf_lang = gf["languages"]

# Designers for the two families absent from Google Fonts, from their upstream projects.
MANUAL_DESIGNER = {"Crimson": "Sebastian Kosch", "Poppins Devanagari": "Indian Type Foundry"}
MANUAL_TAGS = {"Crimson": ["Serif"], "Poppins Devanagari": ["Sans"]}
MANUAL_CAT = {"Crimson": ["SERIF"], "Poppins Devanagari": ["SANS_SERIF"]}

lang_ids = set()
families = []
for fam in base["families"]:
    name = fam["family"]
    g = gf_by.get(name.lower())
    lf = fam["license_file"]
    lic_blob = fetch(lf.get("repo", fam["repo"]), lf.get("ref", fam["ref"]), lf["path"])
    verify(lic_blob, lf["size"], lf["sha256"], f"{name} licence")
    lic_text = lic_blob.decode("utf-8", "replace")
    if "SIL Open Font License" not in lic_text and "OFL" not in lic_text:
        raise SystemExit(f"{name}: licence is not OFL")

    files = []
    for f in select_files(fam["files"]):
        f = dict(f)
        if f.get("axes"):
            blob = fetch(f.get("repo", fam["repo"]), f.get("ref", fam["ref"]), f["path"])
            verify(blob, f["size"], f["sha256"], f"{name} {f['path']}")
            tt = TTFont(io.BytesIO(blob), lazy=True)
            insts = []
            if "fvar" in tt:
                nm = tt["name"]
                for inst in tt["fvar"].instances:
                    iname = nm.getDebugName(inst.subfamilyNameID) or ""
                    order = [a["tag"] for a in f["axes"]]
                    insts.append({"name": iname,
                                  "coordinates": {k: float(inst.coordinates[k]) for k in order}})
            if insts:
                f["instances"] = insts
                italic = f.get("style") == "italic" or "Italic" in f["path"] or all(i["name"].endswith("Italic") for i in insts)
                want = "Italic" if italic else "Regular"
                pos = [i for i, x in enumerate(insts) if x["name"] == want]
                if pos:
                    f["list_instance"] = pos[0]
                else:
                    f.pop("list_instance", None)
        files.append(f)

    out = {
        "family": name,
        "source": SOURCE_ID,
        "designer": (g or {}).get("designer") or MANUAL_DESIGNER.get(name, ""),
        "categories": (g or {}).get("categories") or MANUAL_CAT.get(name, fam.get("categories", [])),
        "subsets": [],
        "languages": [],
        "scripts": sorted(set(fam.get("scripts", [])) | set((g or {}).get("scripts", []))),
        "license": "OFL",
        "license_file": lf,
        "repo": fam["repo"],
        "ref": fam["ref"],
        "tags": (g or {}).get("tags") or MANUAL_TAGS.get(name, fam.get("tags", [])),
        "copyright": copyright_lines(lic_text),
        "reserved_names": reserved_names(lic_text),
        "upstream": f"https://github.com/{fam['repo']}",
        "sample_script": "Deva" if name == "Poppins Devanagari" else ((g or {}).get("sample_script") or "Latn"),
        "files": files,
    }
    if g:
        ids = [gf_lang[i]["id"] for i in g.get("languages", [])]
        out["_lang_ids"] = ids
        lang_ids.update(ids)
    families.append(out)
    print(f"ok {name}: {len(files)} files, rfn={out['reserved_names']}", file=sys.stderr)

languages = sorted((l for l in gf_lang if l["id"] in lang_ids), key=lambda l: l["id"])
pos = {l["id"]: i for i, l in enumerate(languages)}
for f in families:
    f["languages"] = sorted(pos[i] for i in f.pop("_lang_ids", []))

scripts_used = sorted({s for f in families for s in f["scripts"]} | {l["script"] for l in languages})
gf_scripts = {s["id"]: s for s in gf["scripts"]}
scripts = [gf_scripts.get(s, {"id": s, "name": s}) for s in scripts_used]
samples = {s: gf["samples"][s] for s in scripts_used if s in gf["samples"]}
families.sort(key=lambda f: f["family"].lower())

revs = sorted({f"{f['repo']}@{f['ref']}" for f in families})
commit = hashlib.sha1("\n".join(revs).encode()).hexdigest()

index = {
    "schema": 1, "version": "1.2", "source": SOURCE_ID, "commit": commit,
    "source_info": {
        "id": SOURCE_ID, "name": "Fontshare (OFL families)", "homepage": "https://www.fontshare.com/",
        "curated": False,
        "file_urls": ["https://cdn.jsdelivr.net/gh/{repo}@{ref}/{path}",
                      "https://raw.githubusercontent.com/{repo}/{ref}/{path}"],
    },
    # Required by clients as defaults; every family and licence carries its own repo/ref.
    "repo": "anibalestrella/fontshare-font-index", "ref": commit,
    "languages": languages, "scripts": scripts, "samples": samples, "families": families,
}

def dump(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"))

head = {k: v for k, v in index.items() if k not in ("languages", "scripts", "samples", "families")}
parts = [dump(head)[:-1]]
parts.append(',\n"languages":[\n' + ",\n".join(dump(l) for l in languages) + "]")
parts.append(',\n"scripts":[\n' + ",\n".join(dump(s) for s in scripts) + "]")
parts.append(',\n"samples":{\n' + ",\n".join(f"{dump(k)}:{dump(v)}" for k, v in samples.items()) + "}")
parts.append(',\n"families":[\n' + ",\n".join(dump(f) for f in families) + "]}\n")
text = "".join(parts)
json.loads(text)
open(OUT, "w", encoding="utf-8").write(text)
print(f"wrote {OUT}: {len(families)} families, {sum(len(f['files']) for f in families)} files, "
      f"{len(languages)} languages, commit {commit}", file=sys.stderr)
