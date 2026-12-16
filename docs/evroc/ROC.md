# Roc — the evroc house grotesque

Roc is evroc's branded derivative of **Archivo** (Omnibus-Type, SIL Open
Font License 1.1). This repo is a fork of `Omnibus-Type/Archivo`; the
Roc family is produced from the built variable font by
`scripts/evroc/build-roc.py` and lives in `fonts/roc/`.

Phase 1 (this document) is a pure re-brand + behaviour transform: no
outlines are modified.

## Why Archivo

Chosen as the free replacement for LL Medium (Lineto) after a 12-candidate
comparison (glyph-shape IoU and word-level IoU against LL Medium, feature
audit, receipt render + print tests):

- closest free match to LL Medium's word texture (IoU 0.852) with a
  full numeric feature set (tnum, zero, frac, numr, dnom, ordf);
- OFL 1.1 with **no Reserved Font Name** — modification and renaming is
  permitted while keeping the copyright notice and license text;
- renders receipts at ~half the PDF size of MediumLL (341 KB vs 690 KB)
  with no text reflow at receipt sizes.

## What the transform does

1. **Rename.** Every name-table record that says "Archivo" becomes
   "Roc" (including STAT / fvar instance strings). Kept verbatim, as the
   OFL requires: nameID 0 (copyright — "Copyright 2020 The Archivo
   Project Authors"), nameID 13 (license summary), nameID 14 (license
   URL). A modification notice is appended to nameID 10 and `OFL.txt`
   ships wherever the binaries ship. Statics use the Google-style
   non-RIBBI naming (`nameID 1` = "Roc Light", `16`/`17` = "Roc" +
   style). Name records are Windows-platform only.
2. **Tabular digits by default.** `cmap` U+0030–U+0039 points at the
   font's own `tnum` alternates, so figures line up in every renderer
   with no shaping — including gopdf in evroc-rate-engine, which has no
   OpenType feature support at all. Advances: 0.561–0.571 em (LL Medium
   measures 0.62 em). Proportional figures remain available via GSUB.
3. **evroc weight mapping** (from the printed M479 comparison, approved
   mapping "ARCHIVO — THINNER / TABULAR FIGURES"):

   | Renderer slot (MediumLL)    | Use      | Roc static      | wght |
   |----------------------------|----------|-----------------|------|
   | MediumLL-Light             | masthead | Roc-ExtraLight  | 250  |
   | MediumLL-Regular           | body     | Roc-Light       | 300  |
   | MediumLL-SemiBold          | emphasis | Roc-Medium      | 450  |

   All statics at wdth 100. The variable font keeps both axes
   (wght 100–900, wdth 62–125) with **Regular (wght 400) default**
   (upstream ships SemiBold as default; Roc uses the conventional 400,
   which is also the elidable STAT value).
4. **Classic kern.** GPOS pair kerning is additionally emitted as a
   single `kern` format-0 subtable, because gopdf's parser wipes its pair
   map per subtable (so exactly one subtable may exist) and reads only
   classic kern. Mirrors `scripts/genkern.py` in evroc-rate-engine:
   23,355 eligible pairs. GPOS itself is untouched, so every other
   consumer kerns normally.

## Validation (2026-12-16)

- **Renderer shootout** (evroc-rate-engine MR branch `feat/go-pdf-renderer`,
  a518873a): swapped into the `MediumLL-*` slots and rendered the receipt
  corpus through the real templates:
  - `pdftotext` extraction of receipt-spec@1: **181 words, byte-identical**
    (whitespace-normalised md5) to both the MediumLL and the approved
    Archivo-thin renders — no reflow, no lost glyphs;
  - amounts column right edges: worst spread **0.24 pt** across
    same-length tokens (MediumLL 0.25 pt, approved Archivo-thin
    0.25 pt) — tabular alignment holds;
  - receipts 341 KB (MediumLL 690 KB).
- **fontbakery `check-universal`**: `Roc-VF.ttf` passes with zero
  failures. The statics carry two accepted deviations:
  1. `ttx_roundtrip` FAIL: the classic `kern` subtable holds 23,355
     pairs but the format-0 declared length only encodes pairs modulo
     65,535 bytes. gopdf skips the length field and reads `nPairs`, so
     receipts apply every pair — identical to the print-approved
     samples. All modern consumers use GPOS. A validator-clean variant
     (10,920 strongest pairs) is one flag away if Roc is ever
     distributed publicly.
  2. `underline_thickness` FAIL across weights: inherited Archivo
     design — underline thickness varies with weight (26/35 in the
     statics, matching upstream's own ExtraLight/Light/Medium statics).
     Fires on stock Archivo the same way.

## Licensing

- SIL OFL 1.1. Archivo declares **no Reserved Font Name**, so the rename
  complies; the obligations that remain: keep nameID 0 copyright, keep
  the OFL text (`OFL.txt`) with every distribution, don't sell the fonts
  alone.
- "evroc-only" cannot be enforced through the license; this is a public
  fork (GitHub public-repo mechanics).
- Copyright of the designs and code remains with the Archivo Project
  Authors; evroc modifications are 2026 evroc.

## Phase 2 (not yet done)

Optional outline tweaks toward LL Medium's archaic-grotesk character.
Candidates from the IoU analysis: `E F L T f t g z`, plus the "two"s and
"4". Everything done in the Glyphs sources or programmatically; review
via printed specimens.

## Build

```sh
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt fontbakery
.venv/bin/gftools builder sources/config.yaml   # full Archivo baseline
.venv/bin/python scripts/evroc/build-roc.py      # writes fonts/roc/
.venv/bin/fontbakery check-universal -l ERROR fonts/roc/*.ttf
```
