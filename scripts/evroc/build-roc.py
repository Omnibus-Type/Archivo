#!/usr/bin/env python3
"""build-roc.py — derive the evroc "Roc" family from the built Archivo variable font.

Phase-1 transform (see docs/evroc/ROC.md):

  1. RENAME — every name-table record that says "Archivo" becomes "Roc", and
     STAT / fvar named-instance strings are covered by the same sweep.
     Deliberately untouched (OFL obligations):
       nameID 0  copyright  — stays "Copyright 2020 The Archivo Project Authors"
       nameID 13 license    — stays the OFL summary text
       nameID 14 license URL
     A "Modified by evroc" line is appended to nameID 10 (description).
     Core IDs are then set explicitly per style so statics are unambiguous:
       1 = legacy family ("Roc Medium" style), 2 = "Regular",
       16 = "Roc", 17 = style name, 4 = full name, 6 = PostScript name.

  2. TABULAR BY DEFAULT — cmap U+0030..0039 is remapped to the font's own
     tnum alternates, so tabular figures come out of every renderer
     (gopdf has no shaping: bytes -> cmap glyph -> advance). Proportional
     figures stay reachable via the original glyphs.

  3. EVROC WEIGHT MAPPING — static instances for the receipt renderer:
       MediumLL-Light slot    (masthead)  -> wght 250
       MediumLL-Regular slot  (body)     -> wght 300
       MediumLL-SemiBold slot (emphasis)  -> wght 450
     all at wdth 100. Approved from the printed M479 comparison
     (job 16: "ARCHIVO — THINNER / TABULAR FIGURES").

  4. CLASSIC KERN — GPOS pair kerning is additionally re-emitted as a
     single classic `kern` format-0 subtable, because gopdf's parser
     re-initialises its pair map per subtable (so only one subtable may
     exist) and it only reads classic kern (not GPOS). Mirrors
     scripts/genkern.py semantics in evroc-rate-engine.

     NOTE on the format-0 byte cap: a subtable can hold at most
     floor((0xFFFF-14)/6) = 10,920 pairs by *declared length*, but gopdf
     skips the length field and iterates by nPairs (verified in
     gopdf@v0.38.1 fontmaker/core/ttfparser_kern.go), so all pairs are
     read and applied exactly as in the print-approved Archivo swap
     tests. fontTools therefore writes all pairs with a truncated
     declared length. Every modern consumer (browsers, macOS, FreeType)
     uses GPOS, which remains untouched in the font. The only hard cap
     is the nPairs uint16: 65,534.

Usage:  .venv/bin/python scripts/evroc/build-roc.py     (from repo root,
        after `gftools builder sources/config.yaml`).
Writes: fonts/roc/Roc-VF.ttf
        fonts/roc/Roc-ExtraLight.ttf   (wght 250)
        fonts/roc/Roc-Light.ttf         (wght 300)
        fonts/roc/Roc-Medium.ttf        (wght 450)
"""
import glob
import os
import sys

from fontTools.ttLib import TTFont, newTable
from fontTools.ttLib.tables._k_e_r_n import KernTable_format_0
from fontTools.varLib.instancer import instantiateVariableFont

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
VF_DIR = os.path.join(REPO, "fonts", "variable")
OUT_DIR = os.path.join(REPO, "fonts", "roc")

FAMILY = "Roc"
OLD = "Archivo"
KEEP_VERBATIM = {0, 13, 14}  # copyright, license, license URL
EVROC_NOTE = "Roc: derived from Archivo; modified by evroc 2026 " \
             "(renamed family, tabular figures as default digits)."

DIGITS = range(0x30, 0x3A)
KERN_LIMIT = 65534  # format-0 subtable ceiling; gopdf keeps one subtable only

# evroc renderer slots (MediumLL equivalents) -> Archivo wght locations.
# 450 has no canonical weight name; "Medium" is our house name for it.
STATIC_SLOTS = [
    ("ExtraLight", 250),  # <- MediumLL-Light    (masthead)
    ("Light", 300),       # <- MediumLL-Regular  (body)
    ("Medium", 450),      # <- MediumLL-SemiBold (emphasis / totals)
]


# --------------------------------------------------------------------------
# 1. tabular-by-default digits
# --------------------------------------------------------------------------

def gsub_singles(f, tag):
    """Single-substitution pairs for a feature tag, any script/lang."""
    out = {}
    if "GSUB" not in f:
        return out
    gsub = f["GSUB"].table
    for script in gsub.ScriptList.ScriptRecord:
        for lang in [script.Script.DefaultLangSys] + [
                r.LangSys for r in script.Script.LangSysRecord]:
            for fi in (lang.FeatureIndex or []):
                fr = gsub.FeatureList.FeatureRecord[fi]
                if fr.FeatureTag != tag:
                    continue
                for li in fr.Feature.LookupListIndex:
                    lookup = gsub.LookupList.Lookup[li]
                    if lookup.LookupType != 1:
                        continue
                    for st in lookup.SubTable:
                        for k, v in getattr(st, "mapping", {}).items():
                            out.setdefault(k, v)
    return out


def bake_tabular_digits(f):
    """Point the cmap at the tnum alternates for 0-9. Pure cmap edit."""
    tnum = gsub_singles(f, "tnum")
    if not tnum:
        raise SystemExit("no tnum single-substitution found — cannot bake tabular digits")
    cmap = f.getBestCmap()
    swap = {}
    for cp in DIGITS:
        g = cmap.get(cp)
        alt = tnum.get(g)
        if g and alt and alt != g:
            swap[cp] = (g, alt)
    if len(swap) < 10:
        raise SystemExit(f"only {len(swap)}/10 digits have tnum alternates")
    n = 0
    for st in f["cmap"].tables:
        if not hasattr(st, "cmap") or st.cmap is None:
            continue
        for cp, (g, alt) in swap.items():
            if st.cmap.get(cp) == g:
                st.cmap[cp] = alt
                n += 1
    widths = sorted({round(f.getGlyphSet()[alt].width / f["head"].unitsPerEm, 4)
                     for (_, alt) in swap.values()})
    return n, widths


# --------------------------------------------------------------------------
# 2. classic kern (mirrors scripts/genkern.py in evroc-rate-engine)
# --------------------------------------------------------------------------

def eligible_glyphs(f):
    """Receipt-plausible glyph names (genkern eligibility window)."""
    inv = {}
    for cp, gname in f.getBestCmap().items():
        inv.setdefault(gname, set()).add(cp)
    keep = set()
    for gname, cps in inv.items():
        for cp in cps:
            if (0x20 <= cp <= 0x24F) or (0x1E00 <= cp <= 0x1EFF) or \
               (0x2000 <= cp <= 0x206F) or (0x20A0 <= cp <= 0x20CF) or cp == 0x2212:
                keep.add(gname)
                break
    return keep


def extract_kern_pairs(f):
    """GPOS LookupType 2 (Pair Adjustment), formats 1 and 2."""
    elig = eligible_glyphs(f)
    go = f.getGlyphOrder()
    pairs = {}
    for lk in f["GPOS"].table.LookupList.Lookup:
        if lk.LookupType != 2:
            continue
        for st in lk.SubTable:
            cov = list(st.Coverage.glyphs) if getattr(st, "Coverage", None) else []
            if st.Format == 1:
                for g1, ps in zip(cov, st.PairSet):
                    if g1 not in elig:
                        continue
                    left = f.getGlyphID(g1)
                    for pv in ps.PairValueRecord:
                        if pv.SecondGlyph not in elig:
                            continue
                        k = (left, f.getGlyphID(pv.SecondGlyph))
                        pairs.setdefault(k, pv.Value1.XAdvance)
            elif st.Format == 2:
                cd1, cd2 = st.ClassDef1.classDefs, st.ClassDef2.classDefs
                for g1 in cov:
                    if g1 not in elig:
                        continue
                    left = f.getGlyphID(g1)
                    row = st.Class1Record[cd1.get(g1, 0)]
                    for g2 in go:
                        if g2 not in elig:
                            continue
                        k = (left, f.getGlyphID(g2))
                        xa = row.Class2Record[cd2.get(g2, 0)].Value1.XAdvance
                        if xa:
                            pairs.setdefault(k, xa)
    return pairs


def add_classic_kern(f):
    """Emit one classic format-0 subtable (what gopdf actually reads)."""
    pairs = extract_kern_pairs(f)
    note = f"{len(pairs)} pairs"
    if len(pairs) > KERN_LIMIT:
        kept = dict(sorted(pairs.items(), key=lambda kv: abs(kv[1]),
                           reverse=True)[:KERN_LIMIT])
        pairs = {k: kept[k] for k in kept}
        note = f"capped to {KERN_LIMIT} strongest of {len(kept)} pairs"
    kern = newTable("kern")
    sub = KernTable_format_0()
    sub.coverage = 1
    id2name = {f.getGlyphID(g): g for g in f.getGlyphOrder()}
    sub.kernTable = {(id2name[l], id2name[r]): v for (l, r), v in pairs.items()}
    kern.version = 0
    kern.kernTables = [sub]
    f.tables["kern"] = kern
    return note


# --------------------------------------------------------------------------
# 3. renaming (OFL-compliant: no RFN declared by Archivo)
# --------------------------------------------------------------------------

def set_name(f, name_id, text):
    # Windows-only (3,1,en-US): gftools builds carry no Mac platform
    # records and fontbakery's no_mac_entries check requires that they
    # not be introduced.
    f["name"].setName(text, name_id, 3, 1, 0x409)


def rename(f, style=None):
    """'Archivo' -> 'Roc' everywhere except copyright/license records, then
    pin the core IDs. With style=None (variable font) IDs 1/2/4/6 become
    "Roc"/"Regular"; with a style, the Google non-RIBBI double scheme."""
    name = f["name"]
    for rec in name.names:
        if rec.nameID in KEEP_VERBATIM:
            continue
        s = rec.toUnicode()
        if OLD in s:
            name.setName(s.replace(OLD, FAMILY), rec.nameID,
                         rec.platformID, rec.platEncID, rec.langID)
    if style is None:
        set_name(f, 1, FAMILY)
        set_name(f, 2, "Regular")
        set_name(f, 4, FAMILY)
        set_name(f, 6, f"{FAMILY}-Regular")
        set_name(f, 16, FAMILY)
        set_name(f, 17, "Regular")
    else:
        legacy_family = f"{FAMILY} {style}"
        set_name(f, 1, legacy_family)   # GDI apps: one family per weight
        set_name(f, 2, "Regular")
        set_name(f, 4, legacy_family)
        set_name(f, 6, f"{FAMILY}-{style}")
        set_name(f, 16, FAMILY)         # typographic family
        set_name(f, 17, style)          # typographic subfamily
    # unique ID: vendor;rounded-name
    set_name(f, 3, f"eRoc;{FAMILY}-{style or 'Regular'}")
    # modification note appended to description
    desc = next((r.toUnicode() for r in name.names if r.nameID == 10), "")
    set_name(f, 10, (desc + " " if desc else "") + EVROC_NOTE)


# --------------------------------------------------------------------------

def source_vf():
    hits = sorted(glob.glob(os.path.join(VF_DIR, "*wdth,wght].ttf")))
    if not hits:
        hits = sorted(glob.glob(os.path.join(VF_DIR, "*wght].ttf")))
    hits = [p for p in hits if "Italic" not in os.path.basename(p)]
    if not hits:
        raise SystemExit(f"no upright variable font in {VF_DIR} — run `gftools builder sources/config.yaml` first")
    return hits[0]


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    roman = source_vf()
    print("source VF:", os.path.relpath(roman, REPO))
    axes = {a.axisTag: (a.minValue, a.maxValue) for a in TTFont(roman)["fvar"].axes}
    print("axes:", axes)

    # -- variable font: rename + tabular defaults, keep both axes live
    vf = TTFont(roman)
    n, widths = bake_tabular_digits(vf)
    rename(vf, style=None)
    # Upstream Archivo default is SemiBold (wght 600) — carry-over of the
    # foundry's house style. For Roc the default is Regular (wght 400):
    # the elidable STAT value for wght already marks 400, and a house
    # VF that renders at a named style ("Regular") when no font-weight
    # CSS applies is the safer default. OS/2 follows the default too.
    for ax in vf["fvar"].axes:
        if ax.axisTag == "wght":
            ax.defaultValue = 400.0
    vf["OS/2"].usWeightClass = 400
    out_vf = os.path.join(OUT_DIR, f"{FAMILY}-VF.ttf")
    vf.save(out_vf)
    print(f"Roc-VF.ttf: {n} cmap digit entries -> tnum alts (advances {widths})")

    # -- statics at the evroc weight mapping
    for style, wght in STATIC_SLOTS:
        f = instantiateVariableFont(TTFont(roman),
                                    {"wght": wght, "wdth": 100},
                                    inplace=False)
        n, widths = bake_tabular_digits(f)
        kern_note = add_classic_kern(f)
        rename(f, style=style)
        out = os.path.join(OUT_DIR, f"{FAMILY}-{style}.ttf")
        f.save(out)
        wc = f["OS/2"].usWeightClass
        print(f"{FAMILY}-{style}.ttf (wght {wght}, OS/2 weight {wc}; "
              f"digits -> {widths}; kern {kern_note})")


if __name__ == "__main__":
    main()
