"""Read items copied from non-English game clients.

Exile Advisor's engine understands English item text. When you Ctrl+C an item in a Russian, German,
Portuguese, Spanish, Japanese, Korean or Traditional Chinese client, this module converts the copied
text to English first, line by line, and the engine runs as normal. Lines it can't convert are left
as they are, and the engine flags them with a warning rather than guessing.

Nothing here reads the game: it only works on the text you copied. Tables live in assets/i18n and are
built by tools/build_translations.py from Exiled Exchange 2's data (MIT) and RePoE.
"""
import json
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
I18N_DIR = os.path.join(HERE, "assets", "i18n")
LANG_FILES = ("ru", "de", "pt", "es", "ja", "ko", "cmn-Hant")
SEP = "--------"
# a number as the game prints it, with an optional (min-max) range from Ctrl+Alt+C
NUM = r"[+-]?\d+(?:[.,]\d+)?(?:\([+-]?\d+(?:[.,]\d+)?[-–][+-]?\d+(?:[.,]\d+)?\))?"
# the game keeps these tags in English in every language
TAG = re.compile(r"\s+\((implicit|rune|enchant|augmented|desecrated|fractured|crafted|unscalable value)\)$", re.I)

_tables: dict = {}
_base_classes: dict | None = None
_heads: list | None = None
last_language = "English"   # the client language of the most recent copied item


def _load(lang):
    if lang not in _tables:
        with open(os.path.join(I18N_DIR, f"{lang}.json"), encoding="utf-8") as f:
            t = json.load(f)
        stats = []
        for loc, eng, *fixed in t["stats"]:
            parts = [re.escape(p) for p in loc.split("#")]
            stats.append((re.compile("^" + f"({NUM})".join(parts) + "$", re.I), eng, loc.count("\n"),
                          fixed[0] if fixed else {}))
        t["_stats"] = stats
        t["_multi"] = [s for s in stats if s[2]]
        t["_single"] = [s for s in stats if not s[2]]
        # some languages' patterns expect a space after an attribute word ("Ges "); a line can end there
        req = re.sub(r" ([|)])", r"\1", t.get("requires") or "")
        t["_req"] = re.compile(req) if req else None
        t["_words"] = {k.strip().lower(): v for k, v in t["words"].items()}
        t["_names_lower"] = {k.lower(): v for k, v in t["names"].items()}
        _tables[lang] = t
    return _tables[lang]


def _language_of(text):
    """Which client language copied this, from its first line. None for English or unknown."""
    global _heads
    if _heads is None:
        _heads = []
        for lang in LANG_FILES:
            try:
                with open(os.path.join(I18N_DIR, f"{lang}.json"), encoding="utf-8") as f:
                    label = re.search(r'"item_class_label":"((?:[^"\\]|\\.)*)"', f.read(4000))
                if label and label.group(1).strip():
                    _heads.append((json.loads('"' + label.group(1) + '"').strip(), lang))
            except OSError:
                pass
    first = text.lstrip().split("\n", 1)[0].strip()
    for head, lang in _heads:
        if first.startswith(head):
            return lang
    return None


def _classes():
    global _base_classes
    if _base_classes is None:
        try:
            with open(os.path.join(I18N_DIR, "base_classes.json"), encoding="utf-8") as f:
                _base_classes = json.load(f)
        except OSError:
            _base_classes = {}
    return _base_classes


def _numbers(s):
    return s.replace(",", ".") if re.fullmatch(NUM, s) else s


def _stat(t, line):
    """English wording of one stat line, or None."""
    for rx, eng, _, fixed in t["_single"]:
        m = rx.match(line)
        if m:
            if fixed and len(m.groups()) == 1:          # "an additional Arrow" rather than "1 additional Arrows"
                special = fixed.get(m.group(1).lstrip("+"))
                if special:
                    return special
            out = eng
            for g in m.groups():
                out = out.replace("#", _numbers(g), 1)
            return out
    return None


def _english_base(t, names):
    """English base type from the header name lines (rare: name + base; magic: one line with affixes)."""
    lower = t["_names_lower"]
    for n in reversed(names):
        if n.lower() in lower:
            return lower[n.lower()]
    best = ""
    for n in names:                      # magic item: the base is inside the line
        low = n.lower()
        for loc, eng in t["names"].items():
            if len(loc) > len(best) and loc.lower() in low and eng in _classes():
                best = loc
    return t["names"].get(best, "")


def to_english(text: str) -> str:
    """Copied item text in English. English text comes back unchanged."""
    global last_language
    if not text or text.lstrip().startswith("Item Class:"):
        last_language = "English"
        return text
    lang = _language_of(text)
    if not lang:
        return text
    try:
        t = _load(lang)
    except (OSError, ValueError):
        return text
    last_language = t.get("language", lang)

    lines = [l.rstrip() for l in text.strip().splitlines()]
    out, i, block, header_names = [], 0, 0, []
    while i < len(lines):
        raw = lines[i]
        line = raw.strip()
        i += 1
        if line == SEP:
            block += 1
            out.append(SEP)
            continue
        if not line:
            continue
        if block == 0:                                   # header: class, rarity, names
            if line.startswith(t["item_class_label"].strip()):
                out.append("Item Class: " + line.split(":", 1)[1].strip())
                continue
            done = False
            for loc, eng in t["labels"]:
                if line.startswith(loc.strip()) and eng.startswith("Rarity"):
                    val = line[len(loc.strip()):].strip()
                    out.append("Rarity: " + t["_words"].get(val.lower(), val))
                    done = True
                    break
            if not done:
                header_names.append(line)
                out.append(line)
            continue
        low = line.lower()
        if low in t["_words"]:                           # Corrupted, Mirrored, ...
            out.append(t["_words"][low]); continue
        if line.startswith("{"):                          # Ctrl+Alt+C annotation
            for loc, eng in t["advanced"].items():
                line = line.replace(loc, eng)
            out.append(line); continue
        if t["_req"] and (m := t["_req"].match(line)):   # requirements line
            g = m.groupdict()
            parts = [f"Level {g['level']}"] if g.get("level") else []
            parts += [f"{g[a]} {a.capitalize()}" for a in ("str", "dex", "int") if g.get(a)]
            out.append("Requires: " + ", ".join(parts)); continue
        if i < len(lines) and t["_multi"]:               # stat worded over two lines
            pair = line + "\n" + lines[i].strip()
            hit = None
            for rx, eng, _, _f in t["_multi"]:
                m = rx.match(pair)
                if m:
                    hit = eng
                    for g in m.groups():
                        hit = hit.replace("#", _numbers(g), 1)
                    break
            if hit:
                out.extend(hit.split("\n")); i += 1; continue
        tag = TAG.search(line)
        core = line[:tag.start()] if tag else line
        eng = _stat(t, core)
        if eng:
            out.append(eng + (tag.group(0) if tag else "")); continue
        done = False
        for loc, eng in t["labels"]:                      # "Armour: 120 (augmented)"
            if line.startswith(loc.strip()) and loc.strip().endswith(":"):
                out.append(eng.strip() + " " + line[len(loc.strip()):].strip())
                done = True
                break
        if not done:
            out.append(line)                              # left as is; the engine flags it

    # header: names to English, and the English item class from the base
    base = _english_base(t, header_names)
    if base:
        first_sep = out.index(SEP) if SEP in out else len(out)
        for k in range(first_sep):
            if out[k] in header_names:
                if out[k].lower() in t["_names_lower"]:
                    out[k] = t["_names_lower"][out[k].lower()]
                elif len(header_names) == 1:
                    out[k] = base                          # a magic item's one line: keep just the base
        cls = _classes().get(base)
        if cls and out and out[0].startswith("Item Class:"):
            out[0] = "Item Class: " + cls
    return "\n".join(out)
