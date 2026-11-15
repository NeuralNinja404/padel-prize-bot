"""DropBall (dropball.app): padel tournaments from a second Ukrainian app, next to PADO.

DropBall has no public API. Its public page https://dropball.app/tournaments lists the nearest ~15 public
community tournaments in all of Ukraine as schema.org JSON-LD (an ItemList of SportsEvent items): name,
start and end, club and address, organising community, entry fee, and whether it's full. The site never
shows tournament descriptions, so prizes can only be read from the titles. A tournament's own page
(dropball.app/tournament/<id>, or /official/tournament/<id> for official tournaments) opens the DropBall
app when it's installed.

This module turns the list into tournaments of the shape pado_prizes.build_entries works with, the same
shape pado_prizes.pado_event gives PADO's. Standard library only; the HTTP getter is passed in
(pado_prizes.http), so nothing here touches the network on its own.
"""
from __future__ import annotations

import datetime as dt
import html
import json
import re
import urllib.error
from zoneinfo import ZoneInfo

LIST_URL = "https://dropball.app/tournaments"
KYIV = ZoneInfo("Europe/Kyiv")
LD_JSON = re.compile(r'<script type="application/ld\+json"[^>]*>(.*?)</script>', re.S)
FEE_UNIT = re.compile(r"грн\s+(з гравця|з команди|за пару)")  # in the summary: "… · 1 200 грн з гравця"
PAIRS = re.compile(r"(?:Team|Ultra)\b")                       # formats played in fixed pairs
# A tournament page's <title> while it's on: "<name> — набір, вільних місць: 5", "<name> — останній шанс,
# лист очікування" or "<name> — набір закрито". Started, finished, cancelled or missing ones read otherwise.
STILL_ON = re.compile(r"(.+) — (?:набір, вільних місць: \d+|останній шанс, лист очікування|набір закрито)")
KEEP = ("url", "name", "startDate", "endDate", "description", "location", "offers")  # what event() reads


class DropballError(Exception):
    pass


def kyiv_time(value):
    """"2026-11-16T08:00:00+02:00" as Kyiv time (a time without an offset is taken as Kyiv's)."""
    t = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
    return t.replace(tzinfo=KYIV) if t.tzinfo is None else t.astimezone(KYIV)


def as_dict(value):
    return value if isinstance(value, dict) else {}


def amount(value):
    """The entry fee as a whole number of hryvnias, or None."""
    try:
        return int(float(value))
    except (TypeError, ValueError, OverflowError):
        return None


def event(item):
    """One SportsEvent from the list as a tournament for pado_prizes.build_entries; None if it's malformed."""
    try:
        return _event({k: item[k] for k in KEEP if k in item})  # also what the check saves to look it up again
    except (AttributeError, KeyError, TypeError, ValueError):  # one odd item mustn't spoil the whole list
        return None


def _event(item):
    url = str(item.get("url") or "")
    key = url.rstrip("/").rsplit("/", 1)[-1]
    if not (url.startswith("https://dropball.app/") and key and item.get("name") and item.get("startDate")):
        return None
    start = kyiv_time(item["startDate"])
    end = kyiv_time(item["endDate"]).strftime("%H:%M") if item.get("endDate") else ""
    place = as_dict(item.get("location"))
    address = place.get("address")
    address = address if isinstance(address, dict) else {"streetAddress": str(address or "")}
    offer = as_dict(item.get("offers"))
    summary = str(item.get("description") or "")  # "Турнір спільноти … · Київ · Americano · 800 грн з гравця"
    parts = [p.strip() for p in summary.split("·")]
    unit = FEE_UNIT.search(summary)
    official = "/official/" in url
    men, women = "Чоловіки" in parts, "Жінки" in parts  # an official tournament's categories
    return {
        "id": f"dropball:{key}",
        "source": "dropball",
        "url": url,
        "start": start,
        "end": end,
        "name": str(item["name"]),
        "description": "",  # not published; the summary holds the entry fee, which mustn't pass for a prize
        "club": str(place.get("name") or "").strip(),
        # the club's town and address, matched against config's dropball_area, e.g.
        # "Київ, Вул. А. Ахматової 25" or "Крюківщина, ул. Балукова, 1, Вишневое, Киевская область, …"
        "area": f"{address.get('addressLocality') or ''}, {address.get('streetAddress') or ''}",
        "fee": amount(offer.get("price")),
        "fee_unit": unit.group(1) if unit and unit.group(1) != "з гравця" else "",  # per player, like PADO
        "players": None,
        "max_players": None,
        "full": str(offer.get("availability") or "").endswith("SoldOut"),
        "waitlist": 0,
        "pairs": official or any(PAIRS.match(p) for p in parts),
        "gender": "men" if men and not women else "women" if women and not men else "",
        "raw": item,
    }


def parse_list(page):
    """Tournaments listed on dropball.app/tournaments (the ItemList in the page's JSON-LD)."""
    for block in LD_JSON.findall(page):
        try:
            data = json.loads(block)
        except ValueError:
            continue
        nodes = data.get("@graph", [data]) if isinstance(data, dict) else data if isinstance(data, list) else []
        for node in nodes:
            if isinstance(node, dict) and node.get("@type") == "ItemList":
                items = [(i or {}).get("item") for i in node.get("itemListElement") or [] if isinstance(i, dict)]
                return [e for e in (event(i) for i in items if isinstance(i, dict)) if e]
    return []


def fetch(get):
    """Today's list. Raises DropballError when the page has none: it has changed, or something failed."""
    events = parse_list(get(LIST_URL))
    if not events:
        raise DropballError(f"no tournaments found on {LIST_URL}")
    return events


def recheck(item, get):
    """Looks up a tournament that dropped out of the list (it shows only the nearest ones).

    Returns its saved item with the name its page shows now while the page says it's on, or None once it
    has started, finished, been cancelled or removed (any other page, e.g. a redirect to the app download)."""
    try:
        page = get(item["url"])
    except urllib.error.HTTPError as e:
        if e.code in (404, 410):
            return None
        raise
    title = re.search(r"<title[^>]*>(.*?)</title>", page, re.S)
    found = STILL_ON.fullmatch(html.unescape(title.group(1)).strip()) if title else None
    return dict(item, name=found.group(1)) if found else None
