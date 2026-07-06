#!/usr/bin/env python3
"""
build_dewey_library_manifest.py

Programmatic (NO-VISION) enrichment pass that turns the Dewey image index into a
rich, LLM-friendly manifest. Runs for ONE platform or the WHOLE library (--platform ALL).

WHY (the approach):
  The Dewey artwork library has ~474,083 files. Platform / media-type / title are
  ALREADY encoded in every file path, and clean titles + release years + overviews
  live in LaunchBox's per-platform metadata XML. So we can produce high-confidence,
  fully-labeled metadata for EVERY file deterministically -- no per-image vision.

HONEST-OR-RIGHT (CODE_STANDARD):
  - We only assert what the file path + LaunchBox metadata actually tell us.
  - We do NOT fabricate pixel-level visual descriptions (that would need a per-image
    vision pass, which was explicitly declined). Descriptions describe what the media
    TYPE is plus the known catalog facts -- which is what an LLM needs to MATCH a request.
  - We do NOT use star ratings / community ratings / popularity in ANY field.
  - Every file is processed. Nothing is skipped. Where no catalog match is found we
    say so (metadata_source = "path_only") rather than inventing data.

Usage:
  python build_dewey_library_manifest.py --platform "Nintendo Entertainment System"
  python build_dewey_library_manifest.py --platform ALL
"""

import argparse
import json
import os
import re
import sqlite3
import sys
from collections import Counter, OrderedDict
import xml.etree.ElementTree as ET

# ----------------------------------------------------------------------------
# Defaults (W: master build layout)
# ----------------------------------------------------------------------------
REPO = r"W:\Arcade Assistant Master Build\Arcade Assistant Local"
LBROOT = r"W:\Arcade Assistant Master Build\LaunchBox"
DEFAULT_INDEX = os.path.join(REPO, "backend", "data", "dewey_image_index.json")
DEFAULT_PLATFORM = "Nintendo Entertainment System"
DEFAULT_OUT = os.path.join(REPO, "backend", "data", "dewey_library_index_nes_v1.json")

MANIFEST_VERSION = 1

# Master-catalog lookups, populated in main(): coverage for platforms that have no
# per-platform XML (Metadata.db = all console/PC games; MAME.xml = arcade ROM slugs).
_META_DB = {}
_MAME_CAT = {}

# Index platform name -> Metadata.db platform name, where they differ (confirmed by
# querying the DB's distinct Platform values). Most names match verbatim.
PLATFORM_DB_ALIAS = {
    "Microsoft MS-DOS": "MS-DOS",
}

# ----------------------------------------------------------------------------
# Title normalization helpers
# ----------------------------------------------------------------------------
PAREN_RE = re.compile(r"\(([^()]*)\)")
ARTICLE_RE = re.compile(r"^(.*?),\s+(The|A|An|Le|La|Les|Los|Las|El|Die|Der|Das)\b(.*)$")
COUNTER_RE = re.compile(r"-(\d{2})\.[^.]+$")  # trailing image counter in filename, e.g. "-02.png"

# Region tokens that appear inside No-Intro / Redump style parentheticals.
REGIONS = {
    "usa", "us", "u", "europe", "eu", "e", "japan", "jpn", "jp", "j", "world", "w",
    "asia", "korea", "kor", "china", "chn", "brazil", "bra", "spain", "spa",
    "sweden", "swe", "france", "fra", "germany", "ger", "italy", "ita",
    "netherlands", "ned", "australia", "aus", "canada", "can", "uk", "england",
    "russia", "rus", "taiwan", "hong kong", "latin america", "scandinavia",
    "greece", "norway", "denmark", "finland", "poland", "portugal", "unknown",
    "ntsc", "pal",
}
VARIANT_HINT_RE = re.compile(
    r"^(rev\b|v\d|version|proto|prototype|beta|demo|sample|unl|unlicensed|"
    r"aftermarket|hack|alt|alternate|disk|disc|side [ab]|prg\d|set \d|tengen|"
    r"aladdin|pirate|fds|earlier|later|virtual console|switch online|"
    r"gamecube|wii u?|3ds|promo|kiosk|debug|test)",
    re.I,
)
LANG_RE = re.compile(r"^[a-z]{2}([,+][a-z]{2})+$", re.I)  # "En,Fr,De"

TITLE_STOP = {"the", "a", "an", "of", "and", "in", "on", "for", "to", "vs", "with"}


def clean_text(s):
    """Strip U+FFFD replacement chars and C0/C1 control characters (common mojibake
    in LaunchBox Notes) so manifest text is clean for an LLM. Keeps tab/newline,
    collapses whitespace. Honest best-effort: a U+FFFD is already unrecoverable data."""
    if not s:
        return s
    out = []
    for ch in s:
        o = ord(ch)
        if o == 0xFFFD:  # replacement char (unrecoverable source data)
            continue
        if o < 0x20 and ch not in "\t\n":
            continue
        if 0x80 <= o <= 0x9f:  # C1 controls
            continue
        out.append(ch)
    return re.sub(r"\s+", " ", "".join(out)).strip()


def split_title_tags(raw_title):
    """Pull region/variant tags out of parentheticals; return (clean_title, regions, variants).

    Unknown parentheticals are KEPT in the title (conservative: many real subtitles
    use parentheses, and No-Intro tags are the only ones we strip)."""
    regions = []
    variants = []

    def repl(m):
        g = m.group(1).strip()
        if not g:
            return ""
        toks = [t.strip().lower() for t in re.split(r"[,\s]+", g) if t.strip()]
        if toks and all(t in REGIONS for t in toks):
            regions.append(g)
            return ""
        if VARIANT_HINT_RE.match(g):
            variants.append(g)
            return ""
        if LANG_RE.match(g.replace(" ", "")):
            variants.append(g)
            return ""
        return m.group(0)  # keep unknown parenthetical in the title

    clean = PAREN_RE.sub(repl, raw_title)
    clean = re.sub(r"\s{2,}", " ", clean).strip(" -_.–—")
    return clean, regions, variants


def invert_article(t):
    """'Legend of Zelda, The' -> 'The Legend of Zelda'."""
    m = ARTICLE_RE.match(t)
    if m:
        return f"{m.group(2)} {m.group(1)}{m.group(3)}".strip()
    return t


def display_title(raw_title):
    # LaunchBox sanitizes ':' to '_' in filenames, e.g. "Arch Rivals_ A Basketbrawl!".
    # Restore the colon for display (only when '_' is followed by space/end -> was ': ').
    raw_title = re.sub(r"(\w)_(\s|$)", r"\1:\2", raw_title)
    clean, regions, variants = split_title_tags(raw_title)
    return invert_article(clean), regions, variants


def norm_key(t):
    """Aggressive match key: drop parens, articles, punctuation, case. Used to join
    image titles against LaunchBox catalog titles regardless of article inversion or
    region tags."""
    t = PAREN_RE.sub("", t)
    t = t.lower()
    t = re.sub(r"\b(the|a|an)\b", " ", t)
    t = re.sub(r"[^a-z0-9]+", " ", t)
    return re.sub(r"\s+", " ", t).strip()


# ----------------------------------------------------------------------------
# LaunchBox platform XML -> catalog lookup
# ----------------------------------------------------------------------------
def _xml_score(rec):
    return (1 if rec.get("notes") else 0) + (1 if rec.get("year") else 0) + (1 if rec.get("genre") else 0)


def load_launchbox_catalog(xml_path):
    """Return ({norm_key(title): {title, year, developer, publisher, genre, notes}}, game_count)."""
    catalog = {}
    if not os.path.isfile(xml_path):
        return catalog, 0
    try:
        tree = ET.parse(xml_path)
    except ET.ParseError:
        return catalog, 0
    root = tree.getroot()
    game_count = 0
    for g in root.findall("Game"):
        title = (g.findtext("Title") or "").strip()
        if not title:
            continue
        game_count += 1
        k = norm_key(title)
        if not k:
            continue
        rd = (g.findtext("ReleaseDate") or "").strip()
        year = None
        m = re.match(r"(\d{4})", rd)
        if m:
            year = int(m.group(1))
        rec = {
            "title": clean_text(title),
            "year": year,
            "developer": clean_text((g.findtext("Developer") or "").strip()),
            "publisher": clean_text((g.findtext("Publisher") or "").strip()),
            "genre": clean_text((g.findtext("Genre") or "").strip()),
            "notes": clean_text((g.findtext("Notes") or "").strip()),
        }
        if k not in catalog or _xml_score(rec) > _xml_score(catalog[k]):
            catalog[k] = rec
    return catalog, game_count


def mame_key(s):
    """Match key for MAME ROM slugs: drop everything non-alphanumeric (no spaces)."""
    return re.sub(r"[^a-z0-9]+", "", (s or "").lower())


def norm_plat(p):
    return re.sub(r"[^a-z0-9]+", "", (p or "").lower())


def load_mame_catalog(xml_path):
    """ROM-slug FileName -> rec. Arcade artwork is named by MAME ROM slug, so this is
    the only catalog that can resolve arcade titles (which are slugs, not real names)."""
    cat = {}
    if not os.path.isfile(xml_path):
        return cat, 0
    n = 0
    for _ev, el in ET.iterparse(xml_path, events=("end",)):  # iterparse keeps memory low
        if el.tag != "MameFile":
            continue
        fn = (el.findtext("FileName") or "").strip()
        name = (el.findtext("Name") or "").strip()
        if fn and name:
            k = mame_key(fn)
            if k and k not in cat:
                yr = (el.findtext("Year") or "").strip()
                ym = re.match(r"(\d{4})", yr)
                cat[k] = {
                    "title": clean_text(name),
                    "year": int(ym.group(1)) if ym else None,
                    "developer": clean_text((el.findtext("Developer") or "").strip()),
                    "publisher": clean_text((el.findtext("Publisher") or "").strip()),
                    "genre": clean_text((el.findtext("Genre") or "").strip()),
                    "notes": "",
                }
                n += 1
        el.clear()
    return cat, n


def load_metadata_db(db_path):
    """(norm_platform, norm_title) -> rec, from LaunchBox's master metadata DB (all games,
    all platforms). Fills coverage for platforms without a per-platform XML.
    Deliberately ignores CommunityRating (no popularity logic)."""
    cat = {}
    if not os.path.isfile(db_path):
        return cat, 0
    con = sqlite3.connect(f"file:{db_path}?mode=ro&immutable=1", uri=True)
    con.text_factory = str
    n = 0
    q = ("SELECT Name, Platform, ReleaseYear, ReleaseDate, Overview, Genres, Developer, Publisher "
         "FROM Games")
    for name, platform, ryear, rdate, overview, genres, dev, pub in con.execute(q):
        if not name or not platform:
            continue
        nk = norm_key(name)
        if not nk:
            continue
        key = (norm_plat(platform), nk)
        if key in cat:
            continue
        year = None
        if ryear:
            try:
                year = int(str(ryear)[:4])
            except ValueError:
                year = None
        if year is None and rdate:
            m = re.match(r"(\d{4})", str(rdate))
            if m:
                year = int(m.group(1))
        cat[key] = {
            "title": clean_text(name),
            "year": year,
            "developer": clean_text((dev or "").strip()),
            "publisher": clean_text((pub or "").strip()),
            "genre": clean_text((genres or "").strip()),
            "notes": clean_text((overview or "").strip()),
        }
        n += 1
    con.close()
    return cat, n


def notes_snippet(notes, limit=240):
    notes = re.sub(r"\s+", " ", notes).strip()
    if len(notes) <= limit:
        return notes
    cut = notes[:limit]
    p = max(cut.rfind(". "), cut.rfind("! "), cut.rfind("? "))
    if p > 60:
        return cut[: p + 1].strip()
    return cut.rsplit(" ", 1)[0].strip() + "…"


# ----------------------------------------------------------------------------
# Media-type semantics
# ----------------------------------------------------------------------------
# category -> human label + search synonyms (added to tags)
CATEGORY_SYNONYMS = {
    "box art": ["box art", "cover", "cover art", "box", "packaging", "case"],
    "cartridge art": ["cartridge", "cart", "game cartridge", "label"],
    "logo": ["logo", "title logo", "clear logo", "wordmark", "transparent logo", "title art"],
    "screenshot": ["screenshot", "screen", "in-game", "gameplay"],
    "fan art": ["fanart", "fan art", "fan-made", "background", "wallpaper"],
    "banner": ["banner", "wide art", "marquee", "header"],
    "advertisement flyer": ["flyer", "advertisement", "advert", "promo", "promotional"],
    "hardware": ["console", "hardware", "system", "machine"],
    "controller": ["controller", "gamepad", "input device"],
    "store art": ["store art", "steam", "poster"],
    "disc art": ["disc", "disc art"],
    "video": ["video", "clip", "gameplay video", "footage"],
    "artwork": ["artwork", "art", "media"],
}


def media_category(mtkey, media_kind):
    k = mtkey
    if media_kind == "video" or k.startswith("video"):
        return "video"
    if k.startswith("box"):
        return "box art"
    if k.startswith("cart"):
        return "cartridge art"
    if k == "clear logo" or k == "platform clear logos":
        return "logo"
    if k.startswith("screenshot"):
        return "screenshot"
    if k.startswith("fanart"):
        return "fan art"
    if k == "banner" or k.startswith("steam banner") or "marquee" in k:
        return "banner"
    if k.startswith("advertisement"):
        return "advertisement flyer"
    if k == "console photo":
        return "hardware"
    if k == "controller" or k == "controller inputs":
        return "controller"
    if k.startswith("steam") or k == "poster":
        return "store art"
    if k == "disc":
        return "disc art"
    return "artwork"


# Keyed on the space-form media-type key (matches the index's image_type_key, e.g.
# "Box - Front" -> "box front"). Use {t}=title, {P}=platform. ASCII-only punctuation.
TYPE_CLAUSES = {
    "box front": "the front box-cover art for {t} on the {P} - the front of the retail packaging",
    "box back": "the back box art for {t} on the {P}, showing the rear of the retail packaging (screenshots, blurb, credits)",
    "box 3d": "a 3D-rendered box image for {t} on the {P}, showing the package as an angled three-dimensional case",
    "box spine": "the box spine art for {t} on the {P} (the narrow edge of the packaging)",
    "box full": "the full box wrap for {t} on the {P} (front, spine and back unfolded as one image)",
    "box front reconstructed": "a reconstructed front box-cover for {t} on the {P} (restored/rebuilt packaging art)",
    "box back reconstructed": "a reconstructed back box art for {t} on the {P}",
    "cart front": "the front cartridge label art for {t} on the {P} (the label on the physical game cartridge)",
    "cart 3d": "a 3D-rendered cartridge image for {t} on the {P}",
    "cart back": "the back cartridge art for {t} on the {P}",
    "clear logo": "the clear-logo art for {t} on the {P} - the game's title wordmark/logo as a transparent PNG with the background removed",
    "screenshot game title": "a title-screen screenshot from {t} on the {P} (the in-game title/start screen)",
    "screenshot gameplay": "an in-game gameplay screenshot from {t} on the {P}",
    "screenshot game over": "a 'game over' screen screenshot from {t} on the {P}",
    "screenshot high scores": "a high-scores screen screenshot from {t} on the {P}",
    "screenshot game select": "a game-select / menu screenshot from {t} on the {P}",
    "fanart background": "fan-made background art (fanart) for {t} on the {P}, a wide image suited to backgrounds/wallpaper",
    "fanart box front": "fan-made box-front art for {t} on the {P}",
    "fanart box back": "fan-made box-back art for {t} on the {P}",
    "fanart cart front": "fan-made cartridge-front art for {t} on the {P}",
    "banner": "banner art for {t} on the {P} (a wide horizontal banner image)",
    "advertisement flyer front": "the front of a promotional advertising flyer for {t} on the {P}",
    "advertisement flyer back": "the back of a promotional advertising flyer for {t} on the {P}",
    "arcade marquee": "marquee art for {t} on the {P} (a wide header/marquee graphic used as a game banner)",
    "arcade cabinet": "arcade cabinet artwork for {t} on the {P} (the physical coin-op cabinet)",
    "arcade control panel": "control-panel art for {t} on the {P} (the arcade control-panel overlay)",
    "advertisement flyer": "a promotional advertising flyer for {t} on the {P}",
    "video snap": "a short gameplay video clip (Video - Snap) for {t} on the {P}",
    "video": "a video clip for {t} on the {P}",
    "accessories": "an image of an accessory for the {P}",
}


def _tpl_key(mt, mtkey):
    base = mtkey or mt
    return re.sub(r"[^a-z0-9]+", " ", base.lower()).strip()


def type_clause(mt, mtkey, cat, title, platform):
    """One descriptive clause naming exactly what the asset IS."""
    tpl = TYPE_CLAUSES.get(_tpl_key(mt, mtkey))
    if tpl:
        return tpl.format(t=title, P=platform)
    if cat == "hardware":
        return f"a photograph of the {platform} console hardware"
    if cat == "controller":
        return f"an image of the {platform} controller / input hardware"
    if cat == "store art":
        return f"store/promotional art ('{mt}') for {title} on the {platform}"
    # generic fallback still names the exact folder type
    return f"a '{mt}' media asset for {title} on the {platform}"


def build_description(mt, mtkey, cat, title, platform, year, dev, pub, genre, notes, matched):
    clause = type_clause(mt, mtkey, cat, title, platform)
    sentences = [clause[0].upper() + clause[1:] + "."]

    if cat not in ("hardware", "controller"):
        facts = []
        if year:
            facts.append(f"released {year}")
        if genre:
            facts.append("genre " + genre.replace("; ", "/"))
        if dev and pub and dev != pub:
            facts.append(f"developed by {dev}, published by {pub}")
        elif pub:
            facts.append(f"published by {pub}")
        elif dev:
            facts.append(f"developed by {dev}")
        if facts:
            sentences.append("Catalog facts: " + "; ".join(facts) + ".")
        elif not matched:
            sentences.append("No additional LaunchBox catalog metadata matched this title; "
                             "labeling is derived from the file path and LaunchBox media conventions.")
        if notes:
            sentences.append("Overview: " + notes_snippet(notes))
    return " ".join(sentences)


# Platform abbreviations / aliases so an LLM (or user) can match by common shorthand.
PLATFORM_SYNONYMS = {
    "Nintendo Entertainment System": ["nes", "nintendo", "famicom", "8-bit"],
    "Super Nintendo Entertainment System": ["snes", "super nintendo", "super famicom", "16-bit", "nintendo"],
    "Nintendo Game Boy": ["game boy", "gameboy", "gb", "nintendo", "handheld"],
    "Nintendo Game Boy Color": ["game boy color", "gbc", "nintendo", "handheld"],
    "Nintendo Game Boy Advance": ["game boy advance", "gba", "nintendo", "handheld"],
    # WHY(DEWEY-N64-CONTRACT-01): bare "nintendo" is a family/vendor word;
    # only explicit N64 forms should route to this archive-only shelf.
    "Nintendo 64": ["n64", "n 64", "nintendo 64"],
    # WHY(DEWEY-N64DD-CONTRACT-01): 64DD is a separate archive shelf; bare
    # "dd" and generic "disk drive" stay unclaimed because they are too broad.
    "Nintendo 64 DD": ["n64dd", "n64 dd", "64dd", "64 dd", "n64 disk drive", "nintendo 64dd", "nintendo 64 dd", "nintendo 64 disk drive"],
    "Nintendo GameCube": ["gamecube", "gcn", "ngc", "nintendo"],
    # WHY(DEWEY-DS-CONTRACT-01): DS/NDS are exact platform aliases; bare
    # Nintendo/handheld would steal 3DS, DSiWare, and generic family queries.
    "Nintendo DS": ["nintendo ds", "nds", "ds", "nintendo dual screen"],
    "Nintendo Wii": ["wii", "nintendo"],
    "Nintendo Wii U": ["wii u", "nintendo"],
    "Nintendo Switch": ["switch", "nintendo"],
    "Nintendo Famicom Disk System": ["famicom disk system", "fds", "famicom", "nintendo"],
    "Nintendo Virtual Boy": ["virtual boy", "vb", "nintendo"],
    "Sega Genesis": ["genesis", "mega drive", "megadrive", "sega", "16-bit"],
    "Sega Master System": ["master system", "sega", "8-bit"],
    "Sega Game Gear": ["game gear", "sega", "handheld"],
    "Sega Dreamcast": ["dreamcast", "sega", "dc"],
    "Sega Saturn": ["saturn", "sega"],
    # WHY(DEWEY-SEGA-CD-CONTRACT-01): Sega CD/Mega CD is a distinct shelf;
    # bare Sega is a family word and must not imply the CD add-on archive.
    "Sega CD": ["sega cd", "sega-cd", "segacd", "mega cd", "mega-cd", "megacd"],
    "Sega 32X": ["32x", "sega"],
    "Sony Playstation": ["playstation", "psx", "ps1", "psone", "sony"],
    "Sony Playstation 2": ["playstation 2", "ps2", "sony"],
    "Sony Playstation 3": ["playstation 3", "ps3", "sony"],
    "Sony PSP": ["psp", "playstation portable", "sony", "handheld"],
    "Microsoft Xbox": ["xbox", "microsoft"],
    "Microsoft Xbox 360": ["xbox 360", "x360", "microsoft"],
    "Atari 2600": ["atari", "2600", "vcs"],
    "Atari 5200": ["atari", "5200"],
    "Atari 7800": ["atari", "7800"],
    "Atari Lynx": ["lynx", "atari", "handheld"],
    "Atari Jaguar": ["jaguar", "atari"],
    "Arcade": ["arcade", "coin-op", "coin op", "cabinet", "mame"],
    "Arcade MAME": ["arcade", "mame", "coin-op", "cabinet"],
    "NEC TurboGrafx-16": ["turbografx", "turbografx-16", "tg16", "pc engine", "nec"],
    "Commodore 64": ["c64", "commodore 64", "commodore"],
    "Commodore Amiga": ["amiga", "commodore"],
    "Microsoft MS-DOS": ["ms-dos", "dos", "pc"],
    "ColecoVision": ["coleco", "colecovision"],
    "Mattel Intellivision": ["intellivision", "mattel"],
}


def platform_tags(platform):
    t = set()
    p = platform.lower()
    t.add(p)
    for w in re.findall(r"[a-z0-9]+", p):
        if len(w) > 1:
            t.add(w)
    t.update(PLATFORM_SYNONYMS.get(platform, []))
    return t


def build_tags(title, platform, cat, mt, mtkey, year, regions, variants, genre, dev, pub, source_tree):
    tags = set()
    for w in re.findall(r"[a-z0-9]+", title.lower()):
        if len(w) > 1 and w not in TITLE_STOP:
            tags.add(w)
    if title:
        tags.add(title.lower())
    tags |= platform_tags(platform)
    tags.add(mt.lower())
    tags.update(CATEGORY_SYNONYMS.get(cat, []))
    tags.add(cat)
    if year:
        tags.add(str(year))
        tags.add(f"{(year // 10) * 10}s")
    for r in regions:
        tags.add(r.lower())
    for v in variants:
        tags.add(v.lower())
    if genre:
        for gg in re.split(r"[;,/]", genre):
            gg = gg.strip().lower()
            if gg:
                tags.add(gg)
    if dev:
        tags.add(dev.lower())
    if pub:
        tags.add(pub.lower())
    tags.add(source_tree)
    tags.discard("")
    return sorted(tags)


def build_notable(mt, mtkey, cat, regions, variants, filename, source_tree):
    bits = []
    if "3d" in mtkey:
        bits.append("Rendered 3D/angled view.")
    if "reconstructed" in mtkey:
        bits.append("Reconstructed/restored artwork (not an original scan).")
    if regions:
        bits.append("Region: " + ", ".join(regions) + ".")
    if variants:
        bits.append("Variant: " + ", ".join(variants) + ".")
    m = COUNTER_RE.search(filename)
    if m and m.group(1) != "01":
        bits.append(f"Alternate image #{int(m.group(1))} for this title/media type.")
    return " ".join(bits)


# ----------------------------------------------------------------------------
# Index loading
# ----------------------------------------------------------------------------
def load_index_entries(index_path):
    with open(index_path, "r", encoding="utf-8") as f:
        data = json.load(f)
    if isinstance(data, list):
        return data, {}
    if isinstance(data, dict):
        manifest = data.get("manifest", {})
        for k in ("entries", "items", "media", "records", "data", "files", "assets"):
            v = data.get(k)
            if isinstance(v, list):
                return v, manifest
        for k, v in data.items():
            if isinstance(v, list) and v and isinstance(v[0], dict) and "relative_path" in v[0]:
                return v, manifest
    raise SystemExit("FATAL: could not locate the entries array in the index JSON.")


def enrich_entry(e):
    """Turn one raw index entry into (relative_path, metadata_object, was_matched)."""
    pf = e.get("platform") or ""
    rel = e.get("relative_path") or ""
    raw_title = clean_text((e.get("game_title") or "").strip())
    mt = (e.get("image_type") or "").strip()
    mtkey = (e.get("image_type_key") or mt.lower()).strip()
    filename = e.get("filename") or ""
    source_tree = e.get("source_tree") or ""
    media_kind = e.get("media_kind") or "image"
    idx_region = (e.get("region") or "").strip()

    title, regions, variants = display_title(raw_title)
    if idx_region and idx_region not in regions:
        regions = [idx_region] + regions

    cat = media_category(mtkey, media_kind)
    nk = norm_key(raw_title)
    crec = None
    meta_source = "path_only"
    # 1) curated per-platform XML (the owned set -- most accurate when present)
    catalog = enrich_entry.get_catalog(pf)
    if catalog:
        r = catalog.get(nk)
        if r:
            crec, meta_source = r, "launchbox_platform_xml"
    # 2) master Metadata.db (all games for this platform; alias bridges name differences)
    if crec is None and _META_DB:
        r = _META_DB.get((norm_plat(pf), nk))
        if r is None and pf in PLATFORM_DB_ALIAS:
            r = _META_DB.get((norm_plat(PLATFORM_DB_ALIAS[pf]), nk))
        if r:
            crec, meta_source = r, "launchbox_metadata_db"
    # 3) MAME.xml by ROM-slug filename (resolves arcade slugs that aren't real titles)
    if crec is None and _MAME_CAT and cat not in ("hardware", "controller"):
        r = _MAME_CAT.get(mame_key(raw_title))
        if r:
            crec, meta_source = r, "mame_xml"

    if crec:
        canon_title = crec["title"] if cat not in ("hardware", "controller") else title
        canon_title, _r2, _v2 = display_title(canon_title)
        year = crec["year"]
        dev = crec["developer"]
        pub = crec["publisher"]
        genre = crec["genre"]
        notes = crec["notes"]
    else:
        canon_title = title
        year = None
        dev = pub = genre = notes = ""

    obj = {
        "title": canon_title,
        "raw_title": raw_title,
        "title_key": e.get("title_key") or norm_key(raw_title),
        "platform": pf,
        "media_type": mt,
        "media_type_key": mtkey,
        "media_category": cat,
        "region": "; ".join(regions),
        "variant": "; ".join(variants),
        "year": year,
        "description": build_description(mt, mtkey, cat, canon_title, pf, year, dev, pub, genre, notes, bool(crec)),
        "tags": build_tags(canon_title, pf, cat, mt, mtkey, year, regions, variants, genre, dev, pub, source_tree),
        "notable_details": build_notable(mt, mtkey, cat, regions, variants, filename, source_tree),
        "genre": genre,
        "developer": dev,
        "publisher": pub,
        "metadata_source": meta_source,
        "source_tree": source_tree,
        "media_kind": media_kind,
        "filename": filename,
    }
    return rel, obj, bool(crec)


# ----------------------------------------------------------------------------
# Main
# ----------------------------------------------------------------------------
def main():
    global _META_DB, _MAME_CAT
    # Don't let a Windows cp1252 console crash the run when printing accented samples.
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
    except Exception:
        pass
    ap = argparse.ArgumentParser()
    ap.add_argument("--platform", default=DEFAULT_PLATFORM, help='exact platform name, or "ALL" for the whole library')
    ap.add_argument("--index", default=DEFAULT_INDEX)
    ap.add_argument("--lbxml", default=None, help="LaunchBox platform XML (single-platform mode only)")
    ap.add_argument("--out", default=None)
    args = ap.parse_args()

    all_mode = args.platform.strip().upper() == "ALL"
    out_path = args.out or (
        os.path.join(REPO, "backend", "data", "dewey_library_index_v1.json")
        if all_mode else DEFAULT_OUT
    )
    target = None if all_mode else args.platform

    print(f"[1/4] Loading index: {args.index}")
    entries, src_manifest = load_index_entries(args.index)
    print(f"      index entry_count = {len(entries):,} (manifest version {src_manifest.get('version')})")

    # Master catalogs (coverage for platforms with no per-platform XML).
    dbp = os.path.join(LBROOT, "Metadata", "LaunchBox.Metadata.db")
    _META_DB, ndb = load_metadata_db(dbp)
    print(f"      Metadata.db games loaded = {ndb:,}")
    mamep = os.path.join(LBROOT, "Metadata", "MAME.xml")
    _MAME_CAT, nmame = load_mame_catalog(mamep)
    print(f"      MAME.xml roms loaded = {nmame:,}")

    # Catalog cache: platform -> {norm_key(title): rec}. Lazily parse each LaunchBox
    # per-platform XML the first time a platform is seen.
    cat_cache = {}
    xml_present = {}

    def get_catalog(pf):
        if pf in cat_cache:
            return cat_cache[pf]
        xmlp = args.lbxml if (args.lbxml and not all_mode) else os.path.join(LBROOT, "Data", "Platforms", pf + ".xml")
        c, _games = load_launchbox_catalog(xmlp)
        cat_cache[pf] = c
        xml_present[pf] = os.path.isfile(xmlp)
        return c

    enrich_entry.get_catalog = get_catalog

    print(f"[2/4] Mode: {'ALL platforms' if all_mode else repr(target)}")
    print(f"[3/4] Enriching + streaming to: {out_path}")
    os.makedirs(os.path.dirname(out_path), exist_ok=True)

    total = matched = dup_paths = 0
    by_type = Counter(); by_platform = Counter(); by_source = Counter(); by_kind = Counter()
    pp_matched = Counter()
    by_metasrc = Counter()
    seen = set()
    samples = []
    sample_want = ["Box - Front", "Clear Logo", "Arcade - Marquee", "Console Photo", "Cart - Front"]
    sample_seen = set()

    f = open(out_path, "w", encoding="utf-8")
    f.write('{\n"items": {\n')
    first = True

    for e in entries:
        pf = e.get("platform")
        if target is not None and pf != target:
            continue
        rel, obj, was_matched = enrich_entry(e)
        total += 1
        if was_matched:
            matched += 1
            pp_matched[obj["platform"]] += 1
        if rel in seen:
            dup_paths += 1
        else:
            seen.add(rel)

        rec_json = json.dumps(rel, ensure_ascii=False) + ": " + json.dumps(obj, ensure_ascii=False)
        f.write(("" if first else ",\n") + rec_json)
        first = False

        by_type[obj["media_type"]] += 1
        by_platform[obj["platform"]] += 1
        by_source[obj["source_tree"]] += 1
        by_kind[obj["media_kind"]] += 1
        by_metasrc[obj["metadata_source"]] += 1
        if obj["media_type"] in sample_want and obj["media_type"] not in sample_seen:
            sample_seen.add(obj["media_type"])
            samples.append(obj)
        if total % 50000 == 0:
            print(f"      ... {total:,} processed")

    f.write("\n},\n")

    match_rate = (matched / total * 100.0) if total else 0.0
    per_platform = OrderedDict()
    for pf, n in by_platform.most_common():
        per_platform[pf] = {
            "files": n,
            "matched": pp_matched.get(pf, 0),
            "match_rate_pct": round(pp_matched.get(pf, 0) / n * 100.0, 1) if n else 0.0,
            "has_platform_xml": xml_present.get(pf, False),
        }

    header = OrderedDict([
        ("manifest_version", MANIFEST_VERSION),
        ("generated_for_platform", "ALL" if all_mode else target),
        ("method", "programmatic-only (no per-image vision); catalog = per-platform XML -> "
                   "Metadata.db -> MAME.xml; descriptions/tags from path + LaunchBox metadata; "
                   "no popularity/rating fields"),
        ("source_index", os.path.basename(args.index)),
        ("source_index_version", src_manifest.get("version")),
        ("entry_count", total),
        ("catalog_matched", matched),
        ("catalog_match_rate_pct", round(match_rate, 1)),
        ("metadata_source_breakdown", dict(by_metasrc)),
        ("duplicate_relative_paths", dup_paths),
        ("platform_count", len(by_platform)),
        ("media_type_breakdown", OrderedDict(sorted(by_type.items(), key=lambda kv: -kv[1]))),
        ("source_tree_breakdown", dict(by_source)),
        ("media_kind_breakdown", dict(by_kind)),
        ("per_platform", per_platform),
    ])
    f.write('"manifest": ' + json.dumps(header, ensure_ascii=False, indent=2) + "\n}\n")
    f.close()

    size_mb = os.path.getsize(out_path) / (1024 * 1024)
    print(f"\n[4/4] DONE. wrote {total:,} items across {len(by_platform)} platforms, {size_mb:.1f} MB")
    print(f"      catalog-matched = {matched:,} ({match_rate:.1f}%); duplicate paths = {dup_paths}")

    print("\n===== SAMPLE DESCRIPTIONS =====")
    for obj in samples:
        print(f"\n--- {obj['platform']} / {obj['media_type']} / {obj['title']}")
        print("   ", obj["description"])

    print("\n===== TOP PLATFORMS (files | matched) =====")
    for pf, n in by_platform.most_common(20):
        print(f"  {n:>7,} | {pp_matched.get(pf,0):>7,}  {pf}")


if __name__ == "__main__":
    main()
