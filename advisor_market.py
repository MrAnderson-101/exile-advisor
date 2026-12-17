"""GGG's own public feeds (PoE2): Currency Exchange prices and the castle war.

Both are official, public, read-only feeds that need no account or sign-in:
  * Currency Exchange: https://web.poecdn.com/api/currency-exchange/poe2/<hour>
    One digest per finished hour of what was traded on the in-game Currency Exchange.
  * Castles: https://web.poecdn.com/api/endgame-castles/<league>
    Every castle in the league's castle war: faction, owner, strength, neighbours.

Nothing about you is sent: these are plain downloads, like opening a web page. Prices are fetched at most
once an hour (and only while the feature is on); castles only when you open the castle card.
"""
import calendar
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
NAMES_PATH = os.path.join(HERE, "assets", "market", "poe2_exchange_names.json")
EXCHANGE_URL = "https://web.poecdn.com/api/currency-exchange/poe2/{hour}"
CASTLES_URL = "https://web.poecdn.com/api/endgame-castles/{league}"
HOME = "https://github.com/MrAnderson-101/exile-advisor"

C = "Metadata/Items/Currency/"
EXALT, DIVINE, CHAOS = C + "CurrencyAddModToRare", C + "CurrencyModValues", C + "CurrencyRerollRare"
FACTIONS = ("Ezomyte", "Maraketh", "Karui")
MIN_TRADED = 5          # fewer of an item traded in the hour than this: too thin to price

_names = None


def user_agent(version):
    return f"ExileAdvisor/{version} (+{HOME})"


class Busy(Exception):
    """GGG asked us to slow down (HTTP 429). retry_after: seconds to wait."""

    def __init__(self, retry_after):
        super().__init__(f"rate limited, retry in {retry_after}s")
        self.retry_after = retry_after


def _get(url, version, timeout=20):
    req = urllib.request.Request(url, headers={"User-Agent": user_agent(version), "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        if e.code == 429:
            try:
                wait = int(e.headers.get("Retry-After") or 600)
            except ValueError:
                wait = 600
            raise Busy(max(60, wait)) from e
        raise


# ---------------------------------------------------------------- names
def names():
    """game id -> the name you see in game."""
    global _names
    if _names is None:
        try:
            with open(NAMES_PATH, encoding="utf-8") as f:
                _names = json.load(f)["names"]
        except (OSError, ValueError, KeyError):
            _names = {}
    return _names


def name_of(item_id):
    return names().get(item_id) or item_id.rsplit("/", 1)[-1]


def id_of(name):
    want = (name or "").strip().lower()
    for k, v in names().items():
        if v.lower() == want:
            return k
    return None


# ---------------------------------------------------------------- prices
def last_hour(now=None):
    """The latest finished hour (GGG publishes each hour once it's over)."""
    now = time.time() if now is None else now
    return int(now // 3600) * 3600 - 3600


def rates(digest, league):
    """Turn one hourly digest into prices for one league.

    Each market is a pair (A|B) with how much of each side changed hands that hour. Volume of B traded for
    volume of A gives the hour's average price of A in B. Everything is priced in Exalted Orbs: directly
    against Exalts if that pair traded, otherwise through Divine or Chaos Orbs.
    Returns {"league", "hour", "ex": {id: exalts each}, "traded": {id: how many traded}, "div": exalts per
    Divine, "chaos": exalts per Chaos}, or None if the league had no trades that hour."""
    pairs = {}
    for m in digest.get("markets") or []:
        if m.get("league") != league:
            continue
        a, b = (m.get("market_pair") or [None, None])[:2]
        vol = m.get("volume_traded") or {}
        va, vb = vol.get(a) or 0, vol.get(b) or 0
        if a and b and va > 0 and vb > 0:
            pairs[(a, b)] = (va, vb)
            pairs[(b, a)] = (vb, va)
    if not pairs:
        return None

    def direct(x, y):                       # price of one x in y, and how many x traded
        p = pairs.get((x, y))
        return (p[1] / p[0], p[0]) if p and p[0] >= MIN_TRADED else (None, 0)

    div, _ = direct(DIVINE, EXALT)
    chaos, _ = direct(CHAOS, EXALT)
    if div is None and chaos is not None:
        cd, _ = direct(DIVINE, CHAOS)
        div = cd * chaos if cd else None
    if chaos is None and div is not None:
        dc, _ = direct(DIVINE, CHAOS)
        chaos = div / dc if dc else None
    ex, traded = {EXALT: 1.0}, {}
    if div:
        ex[DIVINE] = div
    if chaos:
        ex[CHAOS] = chaos
    items = {x for x, _ in pairs}
    for x in items:
        best = None
        for anchor, worth in ((EXALT, 1.0), (DIVINE, div), (CHAOS, chaos)):
            if x == anchor or not worth:
                continue
            p, n = direct(x, anchor)
            if p is not None and (best is None or n * p * worth > best[2]):
                best = (p * worth, n, n * p * worth)     # pick the pair with the most value traded
        if best and x not in (DIVINE, CHAOS):
            ex[x] = best[0]
        if best:
            traded[x] = max(traded.get(x, 0), best[1])
    for x in items:
        traded[x] = max(traded.get(x, 0), sum(p[0] for (a, _), p in pairs.items() if a == x))
    return {"league": league, "ex": ex, "traded": traded, "div": div, "chaos": chaos}


def fetch_rates(league, version, now=None, tries=3, getter=None):
    """Download the latest finished hour that has trades for this league. Raises on network errors."""
    getter = getter or _get
    hour = last_hour(now)
    for i in range(tries):
        h = hour - 3600 * i
        r = rates(getter(EXCHANGE_URL.format(hour=h), version), league)
        if r:
            r["hour"] = h
            return r
    return None


def value_text(exalts, div):
    """'244 Exalted' / '1.6 Divine (390 Exalted)' / '0.25 Exalted (4 per Exalted)'."""
    if exalts is None:
        return "?"
    if div and exalts >= div * 0.8:
        return f"{exalts / div:.1f} Divine ({_n(exalts)} Exalted)"
    if exalts >= 1:
        return f"{_n(exalts)} Exalted"
    return f"{exalts:.2f} Exalted ({_n(1 / exalts)} per Exalted)" if exalts > 0 else "?"


def _n(x):
    return f"{x:,.0f}" if x >= 10 else f"{x:.1f}".rstrip("0").rstrip(".")


def hour_text(hour):
    return time.strftime("%H:00", time.gmtime(hour)) + "–" + time.strftime("%H:00 UTC", time.gmtime(hour + 3600))


def price_lines(r, top=14):
    """The quick-menu Currency prices card."""
    out = []
    div, chaos = r.get("div"), r.get("chaos")
    if div:
        out.append((f"1 Divine Orb = {_n(div)} Exalted Orbs", "gold", True))
    if chaos:
        out.append((f"1 Chaos Orb = {_n(chaos)} Exalted Orbs", "text", False))
    if div and chaos:
        out.append((f"1 Divine Orb = {_n(div / chaos)} Chaos Orbs", "text", False))
    out.append("---")
    out.append(("Biggest markets in the last hour", "gold", True))
    ex, traded = r["ex"], r["traded"]
    ranked = sorted((x for x in ex if x not in (EXALT, DIVINE, CHAOS)),
                    key=lambda x: -(traded.get(x, 0) * ex[x]))
    for x in ranked[:top]:
        out.append((f"{name_of(x)}: {value_text(ex[x], div)}", "text", False))
    return out


def item_price(r, name):
    """(exalts each, how many traded) for an item name, or None."""
    if not r:
        return None
    i = id_of(name)
    if i and i in r["ex"] and r["traded"].get(i, 0) >= MIN_TRADED:
        return r["ex"][i], r["traded"].get(i, 0)
    return None


def stack_size(text):
    for line in (text or "").splitlines():
        if line.strip().startswith("Stack Size:"):
            try:
                return int(line.split(":", 1)[1].split("/")[0].replace(",", "").replace(".", "").strip())
            except ValueError:
                return 1
    return 1


def currencies_in(texts):
    """Exchange items named in some text (crafting steps), longest names first so 'Greater Exalted Orb' isn't
    read as 'Exalted Orb'."""
    blob = " ".join(texts)
    found, taken = [], []
    for name in sorted(set(names().values()), key=len, reverse=True):
        if len(name) < 6:
            continue
        at = blob.find(name)
        while at >= 0:
            if not any(s <= at < e for s, e in taken):
                taken.append((at, at + len(name)))
                if name not in found:
                    found.append(name)
            at = blob.find(name, at + 1)
    return found


# ---------------------------------------------------------------- castles
def fetch_castles(league, version, getter=None):
    getter = getter or _get
    return getter(CASTLES_URL.format(league=urllib.parse.quote(league)), version)


def _when(iso):
    try:
        return calendar.timegm(time.strptime(iso, "%Y-%m-%dT%H:%M:%SZ"))
    except (TypeError, ValueError):
        return None


def ago(secs):
    secs = max(0, int(secs))
    if secs < 90:
        return "just now"
    if secs < 5400:
        return f"{secs // 60} min ago"
    if secs < 129600:
        return f"{secs // 3600} h ago"
    return f"{secs // 86400} days ago"


def _acct(a):
    return (a or "").split("#", 1)[0].strip().lower()


def castle_summary(feed, account="", now=None):
    """Facts for the castle card: per-faction totals, flagged castles, recent captures, your castles."""
    now = time.time() if now is None else now
    data = feed.get("data") or []
    by = {i: c for c in data for i in [c.get("index")]}
    fac = {}
    for c in data:
        f = fac.setdefault(c.get("faction") or "?", {"castles": 0, "commanders": 0, "strength": 0.0})
        f["castles"] += 1
        f["commanders"] += c.get("commanders") or 0
        f["strength"] += c.get("relative_strength") or 0.0
    for f in fac.values():
        f["avg"] = f["strength"] / f["castles"] if f["castles"] else 0.0
    flagged = [(c, sorted(k for k, v in (c.get("flags") or {}).items() if v)) for c in data]
    flagged = [(c, fl) for c, fl in flagged if fl]
    recent = []
    for c in data:
        t = _when(c.get("captured"))
        if t is not None and now - t < 12 * 3600:
            recent.append((t, c))
    recent.sort(key=lambda x: -x[0])
    mine = []
    if _acct(account):
        for c in data:
            if _acct(c.get("account")) == _acct(account):
                ns = [by[n] for n in c.get("adjacent_castle_indices") or [] if n in by]
                enemies = [n for n in ns if n.get("faction") != c.get("faction")]
                mine.append((c, enemies))
    return {"factions": fac, "flagged": flagged, "recent": recent, "mine": mine, "total": len(data),
            "updated": _when((feed.get("meta") or {}).get("last_update"))}


def _flag_name(k):
    return k.replace("_", " ")


def castle_lines(s, account="", now=None):
    now = time.time() if now is None else now
    out = []
    fac = s["factions"]
    order = sorted(fac, key=lambda k: (-fac[k]["castles"], -fac[k]["strength"]))
    out.append(("Factions", "gold", True))
    for i, k in enumerate(order):
        f = fac[k]
        out.append((f"{'👑 ' if i == 0 else ''}{k}: {f['castles']} castles · {f['commanders']:,} commanders · "
                    f"average strength {round(100 * f['avg'])}%", "up" if i == 0 else "text", i == 0))
    if account:
        out.append("---")
        out.append(("Your castles", "gold", True))
        if not s["mine"]:
            out.append((f"None held by {account} right now.", "dim", False))
        for c, enemies in s["mine"]:
            danger = f" · {len(enemies)} enemy neighbour{'s' if len(enemies) != 1 else ''}" if enemies else " · safe: no enemy neighbours"
            held = _when(c.get("captured"))
            out.append((f"#{c.get('index')} {c.get('faction')} · strength {round(100 * (c.get('relative_strength') or 0))}% · "
                        f"{c.get('commanders') or 0} commanders{danger}" + (f" · taken {ago(now - held)}" if held else ""),
                        "warn" if enemies else "text", False))
    if s["flagged"]:
        out.append("---")
        out.append(("Happening now", "gold", True))
        for c, fl in s["flagged"][:8]:
            out.append((f"#{c.get('index')} ({c.get('faction')}): " + ", ".join(_flag_name(f) for f in fl), "warn", False))
    out.append("---")
    out.append(("Captured in the last 12 hours", "gold", True))
    if not s["recent"]:
        out.append(("No captures.", "dim", False))
    for t, c in s["recent"][:6]:
        out.append((f"#{c.get('index')} taken by {c.get('faction')} ({c.get('account') or '?'}) {ago(now - t)}", "text", False))
    if s.get("updated"):
        out.append(("Feed updated " + ago(now - s["updated"]) + f" · {s['total']} castles", "dim", False))
    return out


# ---------------------------------------------------------------- for the Trade tab
def all_prices(r):
    """Every priced item: [(name, exalts each, how many traded)], most money traded first."""
    if not r:
        return []
    out = []
    for x, v in r["ex"].items():
        n = r["traded"].get(x, 0)
        if n >= MIN_TRADED or x == EXALT:
            out.append((name_of(x), v, n))
    out.sort(key=lambda t: -(t[1] * t[2]))
    return out


def convert(r, qty, name):
    """qty of an item in Exalted, Divine and Chaos Orbs: (exalts, divines, chaos), or None."""
    p = item_price(r, name) if name != "Exalted Orb" else (1.0, 0)
    if not p or qty is None:
        return None
    ex = p[0] * qty
    return ex, (ex / r["div"] if r.get("div") else None), (ex / r["chaos"] if r.get("chaos") else None)


def parse_qty(text):
    try:
        q = float((text or "").replace(",", "").strip())
        return q if q >= 0 else None
    except ValueError:
        return None


# Fixed in every theme so "blue = Ezomyte" stays learnable; each faction also has its own shape, for
# colour-blind players: Ezomyte circle, Maraketh diamond, Karui triangle.
FACTION_COLOURS = {"Ezomyte": "#6f9fd8", "Maraketh": "#e0b050", "Karui": "#d9645a"}
YOURS, HAPPENING = "#f4f1e8", "#e03ce0"     # your castles' outline, the ring on castles with something on
FACTION_SYMBOL = {"Ezomyte": "●", "Maraketh": "◆", "Karui": "▲"}


def faction_shape(faction, x, y, r):
    """Polygon points for a castle marker."""
    import math
    if faction == "Maraketh":
        r *= 1.15
        return [x, y - r, x + r, y, x, y + r, x - r, y]
    if faction == "Karui":
        r *= 1.2
        return [x, y - r, x + r * 0.95, y + r * 0.7, x - r * 0.95, y + r * 0.7]
    return [v for i in range(16) for v in (x + r * math.cos(i * math.pi / 8), y + r * math.sin(i * math.pi / 8))]


def castle_details(c, by_index, now=None):
    """Lines for one castle picked on the map."""
    now = time.time() if now is None else now
    held = _when(c.get("captured"))
    ns = [by_index[n] for n in c.get("adjacent_castle_indices") or [] if n in by_index]
    enemies = [n for n in ns if n.get("faction") != c.get("faction")]
    fl = [k for k, v in (c.get("flags") or {}).items() if v]
    out = [f"Castle #{c.get('index')} · {c.get('faction')}",
           f"Held by {c.get('account') or '?'}" + (f", taken {ago(now - held)}" if held else ""),
           f"Strength {round(100 * (c.get('relative_strength') or 0))}% · {c.get('commanders') or 0} commanders",
           f"{len(ns)} neighbours, {len(enemies)} enemy" + (": " + ", ".join(
               f"#{n.get('index')} {n.get('faction')}" for n in enemies) if enemies else "")]
    if fl:
        out.append("Now: " + ", ".join(_flag_name(f) for f in fl))
    return out

