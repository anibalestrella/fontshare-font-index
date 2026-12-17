# fontshare-font-index

A [craft-font-index](https://github.com/storytold/craft-font-index) 1.2 source for ArtCraft Launcher covering the [Fontshare](https://www.fontshare.com/) families released under the SIL Open Font License.

## Add to ArtCraft Launcher

Settings → Fonts → Sources → add:

```
https://anibalestrella.github.io/fontshare-font-index/index.json
```

Fallback (jsDelivr): `https://cdn.jsdelivr.net/gh/anibalestrella/fontshare-font-index@main/index.json`

A gzipped copy is at `index.json.gz`.

## Contents

- 27 families, 346 font files: one file per static style (shipped TTF preferred over OTF; legacy, archive, source and web copies dropped) plus the variable fonts. Passes the canonical `craft-font-index` committed-index checks.
- Metadata only. Font binaries stay in each family's upstream GitHub repository, pinned to a commit, and are fetched from jsDelivr or raw.githubusercontent.com.
- Every font and licence file carries `size` + `sha256`.
- Fontshare families under the ITF Free Font License are excluded: that licence does not permit redistribution.

## Build

`build_index.py` is reproducible (same input, same bytes). It takes the Fontshare OFL list and pinned revisions from [DeadpixelDesign/artcraft-font-sources](https://github.com/DeadpixelDesign/artcraft-font-sources) (`indexes/fontshare.json`) and designer, category, tag, language and sample data from [storytold/craft-font-index](https://github.com/storytold/craft-font-index) (`indexes/google-fonts.json`). It re-downloads every licence and variable font at its pinned revision, verifies size and sha256, parses Reserved Font Names from the licence, and reads variable-font named instances from `fvar`.

```sh
pip install fonttools gflanguages
python build_index.py path/to/fontshare.json path/to/google-fonts.json index.json
gzip -9 -n -c index.json > index.json.gz
```

## Licences

Each font remains under the licence recorded for its family (`license`, `license_file`). Reserved Font Names are listed per family. This repository holds no font binaries.

## Check downloads

```sh
python3 check_index.py                    # every file via jsDelivr and GitHub raw
python3 check_index.py --template 0       # jsDelivr only
python3 check_index.py --family Anton     # one family
```

## More sources in this repo

Two more indexes, built with `build_vfonts.py` from a manifest of pinned upstream GitHub repositories. Each lists only families that are not in Google Fonts and whose licence is OFL, Apache 2.0 or UFL.

| Index | Add to ArtCraft Launcher | Families |
|---|---|---|
| v-fonts.com open source | `https://anibalestrella.github.io/fontshare-font-index/vfonts.json` | Amstelvar, iA Writer Duo / Mono / Quattro, Minipax, Secuela, Sudo, Sudo UI, Zinzin |
| Open Foundry | `https://anibalestrella.github.io/fontshare-font-index/openfoundry.json` | Bagnard, Bluu Next, Cotham Sans, Ostrich Sans (+ Dashed, Inline, Rounded), Reglo |

```sh
# clone each manifest repo shallow as owner__repo into a folder, then:
python build_vfonts.py vfonts_manifest.json CLONES google-fonts.json vfonts.json . <commit holding licenses/>
```

ArtCraft Launcher rejects a whole index if any licence file is not named `OFL.txt`, `LICENSE.txt` or `LICENSE`. Families whose upstream licence uses another name point at an unchanged UTF-8 copy in `licenses/<family>/OFL.txt` in this repo.

Decovar (15 axes) and Voto Serif GX (567 named instances) exceed anything in the canonical indexes, so each has its own index in `extras/` (`decovar.json`, `voto-serif-gx.json`); if the launcher rejects one, the others are unaffected.
