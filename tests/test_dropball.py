"""Offline tests for dropball.py and for DropBall in the daily check.

Built from DropBall's real tournament list (dropball.app/tournaments, November 2026); a few titles were
given prizes for the tests.

Run:  python3 -m unittest discover -s tests -v
"""
import datetime as dt
import json
import os
import sys
import tempfile
import unittest
import urllib.error
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import dropball  # noqa: E402
import pado_prizes as p  # noqa: E402

NOW = dt.datetime(2026, 11, 15, 10, 0, tzinfo=p.KYIV)
CFG = dict(p.DEFAULT_CONFIG, show_maybe=False)  # as in config.json


def item(key, name, start, end, club, town, street, summary, price, full=False):
    official = key.startswith("ot_")
    url = f"https://dropball.app/{'official/' if official else ''}tournament/{key}"
    address = {"@type": "PostalAddress", "streetAddress": street, "addressCountry": "UA"}
    if town:
        address["addressLocality"] = town
    kind = "official" if official else "mix"
    return {"@type": "SportsEvent", "@id": f"https://dropball.app/tournaments#{kind}-{key}", "name": name, "description": summary, "url": url, "sport": "Padel",
            "startDate": start, "endDate": end, "eventStatus": "https://schema.org/EventScheduled",
            "location": {"@type": "Place", "name": club, "address": address},
            "organizer": {"@type": "Organization", "name": "Community", "url": "https://dropball.app/community/x"},
            "image": ["https://gateway.dropball.app/media/x.jpg"],
            "offers": {"@type": "Offer", "url": url, "price": price, "priceCurrency": "UAH",
                       "availability": "https://schema.org/" + ("SoldOut" if full else "InStock")}}


TEAM = item("6gTrJib.11PpYMPMkRg0t", "Ранковий командний турнір · RSP Poznyaky", "2026-11-16T08:00:00+02:00",
            "2026-11-16T10:00:00+02:00", "RSP Poznyaky", "Київ", "Вул. А. Ахматової 25",
            "Турнір спільноти NEW SEASON · RSP Poznyaky · Київ · Americano · Team · 1 200 грн з гравця", 1200)
CERT = item("5Owrsc9.11Pv7Wtplki0t", "Яблучний Super Winner’s Court С+ | Сертифікат 10 000 ₴",
            "2026-11-16T12:00:00+02:00", "2026-11-16T14:00:00+02:00", "REJO Tennis & Padel", "Київ",
            "просп. Академіка Глушкова, 1",
            "Турнір спільноти Яблучний · REJO Tennis & Padel · Київ · Winner’s Court · Super · 2 000 грн з гравця",
            2000)
FULL = item("6LrJLYb.11210cbtfli0t", "06PADEL| Winner’s Court D/D+", "2026-11-17T16:00:00+02:00",
            "2026-11-17T18:00:00+02:00", "RSP Poznyaky", "Київ", "Вул. А. Ахматової 25",
            "Турнір спільноти 06PADEL · RSP Poznyaky · Київ · Winner’s Court · 800 грн з гравця", 800, full=True)
PROSECCO = item("ot_acwsw3qtgcpcvq6ykt3y", "Game. Set. Prosecco!🥂", "2026-11-21T10:00:00+02:00",
                "2026-11-21T18:00:00+02:00", "Padel Baza — Крюківщина", "Крюківщина",
                "ул. Балукова, 1, Вишневое, Киевская область, Украина, 08132",
                "Офіційний турнір спільноти PadelBaza · Padel Baza — Крюківщина · Крюківщина · Групи → плей-оф · "
                "Мікст · 5 000 грн за пару", 5000)
BAZA_CUP = item("ot_u4526sw5467f666v5s9i", "Baza Cup | 🥇 сертифікат 8 000 ₴", "2026-11-22T10:00:00+02:00",
                "2026-11-22T18:00:00+02:00", "Padel Baza — Крюківщина", "Крюківщина",
                "ул. Балукова, 1, Вишневое, Киевская область, Украина, 08132",
                "Офіційний турнір спільноти PadelBaza · Padel Baza — Крюківщина · Крюківщина · Групи → плей-оф · "
                "Жінки · 5 000 грн за пару", 5000)
KHARKIV = item("ot_q6dj5d5kmv8zhs8axu7n", "Padel pro am | сертифікат 10 000 ₴", "2026-11-22T12:00:00+02:00",
               "2026-11-22T14:00:00+02:00", "Padel Kharkiv", "Харків", "вулиця Київська, 5, Харків, Харківська область",
               "Офіційний турнір спільноти Kharkiv padel league · Padel Kharkiv · Харків · Кругова · Чоловіки · "
               "1 800 грн за пару", 1800, full=True)
UZH = item("ot_pgm2tgeg9uiiqftpxdy2", "ProAM | Smash x UZH | сертифікат 9 000 ₴", "2026-11-22T14:00:00+02:00",
           "2026-11-22T17:00:00+02:00", "Smash Racket Centre", None, "вул. Собранецька, 89, Ужгород",
           "Офіційний турнір спільноти SMASH UZH · Smash Racket Centre · Групи → плей-оф · Відкрита · "
           "2 600 грн за пару", 2600)
STARTED = item("6hdQQFe.11pTKogocVg0t", "Morning padel — D-/D | сертифікат 6 000 ₴", "2026-11-15T07:00:00+02:00",
               "2026-11-15T09:00:00+02:00", "RSP Nyvky", "Київ", "вул. Нивки 1",
               "Турнір спільноти RSP NYVKY · RSP Nyvky · Київ · Americano · 800 грн з гравця", 800)


def page(*items):
    """dropball.app/tournaments, cut down to its JSON-LD."""
    graph = {"@context": "https://schema.org", "@graph": [
        {"@type": "WebPage", "@id": "https://dropball.app/tournaments#webpage"},
        {"@type": "ItemList", "@id": "https://dropball.app/tournaments#open", "numberOfItems": len(items),
         "itemListElement": [{"@type": "ListItem", "position": i + 1, "item": x} for i, x in enumerate(items)]}]}
    return ('<!DOCTYPE html><html lang="ua"><head><title>Найближчі падел турніри | DropBall</title></head><body>'
            f'<script type="application/ld+json">{json.dumps(graph, ensure_ascii=False)}</script></body></html>')


def tournament_page(title):
    return f'<!DOCTYPE html><html lang="ua"><head><meta charSet="utf-8"/><title>{title}</title></head></html>'


def not_found(url, *args, **kwargs):
    raise urllib.error.HTTPError(url, 404, "Not Found", {}, None)


class Parsing(unittest.TestCase):
    def test_list_items_become_tournaments(self):
        e = dropball.parse_list(page(TEAM))[0]
        self.assertEqual({k: e[k] for k in ("id", "source", "url", "start", "end", "name", "description", "club",
                                            "fee", "fee_unit", "full", "pairs", "gender")},
                         {"id": "dropball:6gTrJib.11PpYMPMkRg0t", "source": "dropball",
                          "url": "https://dropball.app/tournament/6gTrJib.11PpYMPMkRg0t",
                          "start": dt.datetime(2026, 11, 16, 8, 0, tzinfo=p.KYIV), "end": "10:00",
                          "name": "Ранковий командний турнір · RSP Poznyaky", "description": "",
                          "club": "RSP Poznyaky", "fee": 1200, "fee_unit": "", "full": False, "pairs": True,
                          "gender": ""})

    def test_official_tournaments_are_for_pairs_and_show_their_category(self):
        cup, kharkiv = dropball.parse_list(page(BAZA_CUP, KHARKIV))
        self.assertEqual(cup["url"], "https://dropball.app/official/tournament/ot_u4526sw5467f666v5s9i")
        self.assertEqual((cup["fee"], cup["fee_unit"], cup["pairs"], cup["gender"]), (5000, "за пару", True, "women"))
        self.assertEqual((kharkiv["gender"], kharkiv["full"]), ("men", True))

    def test_singles_formats_are_not_pairs(self):
        self.assertFalse(dropball.parse_list(page(FULL))[0]["pairs"])

    def test_malformed_items_are_skipped(self):
        no_start = {k: v for k, v in TEAM.items() if k != "startDate"}
        elsewhere = dict(TEAM, url="https://example.com/tournament/1")
        self.assertEqual([e["id"] for e in dropball.parse_list(page(no_start, elsewhere, CERT))],
                         ["dropball:5Owrsc9.11Pv7Wtplki0t"])

    def test_odd_items_are_read_or_skipped_without_spoiling_the_list(self):
        text_address = dict(TEAM, location={"@type": "Place", "name": "RSP Poznyaky", "address": "вул. Нивки 1, Київ"},
                            offers=dict(TEAM["offers"], price="1200.00"))
        bad_date = dict(CERT, startDate="next Monday")
        odd_offers = dict(FULL, offers=[FULL["offers"]])
        events = dropball.parse_list(page(text_address, bad_date, odd_offers))
        self.assertEqual([e["id"] for e in events],
                         ["dropball:6gTrJib.11PpYMPMkRg0t", "dropball:6LrJLYb.11210cbtfli0t"])
        self.assertEqual((events[0]["fee"], events[0]["area"]), (1200, ", вул. Нивки 1, Київ"))
        self.assertEqual((events[1]["fee"], events[1]["full"]), (None, False))

    def test_a_page_without_the_list_is_an_error(self):
        with self.assertRaises(dropball.DropballError):
            dropball.fetch(lambda url: tournament_page("DropBall"))

    def test_only_what_the_check_needs_is_kept(self):
        raw = dropball.parse_list(page(TEAM))[0]["raw"]
        self.assertEqual(sorted(raw), sorted(dropball.KEEP))


class LookingUpOneTournament(unittest.TestCase):
    RAW = dropball.parse_list(page(CERT))[0]["raw"]

    def recheck(self, title):
        return dropball.recheck(self.RAW, lambda url: tournament_page(title))

    def test_still_on_gives_the_name_the_page_shows_now(self):
        found = self.recheck("Яблучний Super Winner’s Court С+ | Сертифікат 12 000 ₴ — набір, вільних місць: 3")
        self.assertEqual(found["name"], "Яблучний Super Winner’s Court С+ | Сертифікат 12 000 ₴")
        self.assertEqual(found["url"], CERT["url"])
        self.assertEqual(self.recheck("Tennis &amp; Padel Cup — останній шанс, лист очікування")["name"],
                         "Tennis & Padel Cup")
        self.assertIsNotNone(self.recheck("Morning padel — D-/D — набір закрито"))

    def test_cancelled_started_finished_or_missing_is_gone(self):
        for title in ("Яблучний — турнір скасовано", "Яблучний — гра почалась", "Яблучний — турнір завершено",
                      "Завантажити DropBall"):
            with self.subTest(title=title):
                self.assertIsNone(self.recheck(title))
        self.assertIsNone(dropball.recheck(self.RAW, not_found))

    def test_server_errors_are_raised_so_the_check_keeps_the_tournament(self):
        def broken(url):
            raise urllib.error.HTTPError(url, 502, "Bad Gateway", {}, None)
        with self.assertRaises(urllib.error.HTTPError):
            dropball.recheck(self.RAW, broken)


def pado_tournament(tid, name, day="2026-11-16", time_from="18:00:00"):
    return {"id": tid, "name": name, "description": "", "startDate": f"{day}T08:00:00.000Z", "timeFrom": time_from,
            "timeTo": "20:00:00", "timezone": "Europe/Kyiv", "cost": 1300, "playersCount": 3,
            "maxParticipants": 16, "enrollment": "single", "customLocation": "P12 Padel Club"}


class InTheDailyCheck(unittest.TestCase):
    PADO = [pado_tournament(9001, "Sunday Cup | СЕРТИФІКАТ 15000 ₴")]

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.store = p.FileStore(folder.name)
        self.requests = []

    def check(self, listing, pages=None, pado=None):
        """One daily check. `listing`: the items on DropBall's list, or an exception its fetch raises;
        `pages`: tournament pages by URL, for tournaments that dropped off the list."""
        def fetch(get):
            if isinstance(listing, Exception):
                raise listing
            return dropball.parse_list(page(*listing))

        def http(url, *args, **kwargs):
            self.requests.append(url)
            answer = (pages or {}).get(url, not_found)
            return answer(url) if callable(answer) else answer

        with mock.patch.object(p, "fetch_tournaments", lambda cfg, now: self.PADO if pado is None else pado), \
                mock.patch.object(p.dropball, "fetch", fetch), mock.patch.object(p, "http", http):
            return p.run_check(CFG, NOW, self.store)

    def ids(self, entries):
        return [e["id"] for e in entries]

    def test_kyiv_prize_tournaments_are_listed_like_pado_ones(self):
        entries, checked = self.check([TEAM, CERT, FULL, PROSECCO, BAZA_CUP, KHARKIV, UZH, STARTED])
        self.assertEqual(self.ids(entries),
                         ["dropball:5Owrsc9.11Pv7Wtplki0t", 9001, "dropball:ot_u4526sw5467f666v5s9i"])
        self.assertEqual(checked, 1 + 6)  # PADO's one + DropBall's in Kyiv and Kyiv region (Kharkiv, Uzhhorod left out)
        cert = entries[0]
        self.assertEqual((cert["source"], cert["url"], cert["club"], cert["worth"], cert["when"]),
                         ("dropball", CERT["url"], "REJO Tennis & Padel", "10 000 ₴", "Пн, 16 листопада, 12:00–14:00"))
        self.assertEqual(self.requests, [])  # one list request (stubbed here), no tournament pages
        text = "\n".join(p.render_telegram(entries, CFG))
        self.assertIn("💳 2 000 ₴ · DropBall\n", text + "\n")
        self.assertIn("💳 5 000 ₴ за пару · DropBall · парний · лише для жінок", text)
        self.assertIn("💳 1 300 ₴\n", text + "\n")  # PADO's entries look as before
        self.assertIn('<a href="https://dropball.app/official/tournament/ot_u4526sw5467f666v5s9i">', text)

    def test_the_entry_fee_is_not_a_prize(self):
        self.check([PROSECCO])
        self.assertEqual(self.store.get("state")["tournaments"]["dropball:ot_acwsw3qtgcpcvq6ykt3y"]["status"], "no")

    def test_new_dropball_tournaments_are_announced(self):
        self.check([TEAM])
        entries, _ = self.check([TEAM, CERT])
        self.assertEqual(self.ids(p.news(entries)), ["dropball:5Owrsc9.11Pv7Wtplki0t"])
        entries, _ = self.check([TEAM, CERT])
        self.assertEqual(p.news(entries), [])

    def test_a_listed_tournament_that_drops_off_the_list_stays_while_its_page_says_its_on(self):
        self.check([TEAM, CERT])
        on = tournament_page(f"{CERT['name']} — набір, вільних місць: 3")
        entries, _ = self.check([TEAM], pages={CERT["url"]: on})
        self.assertEqual(self.requests, [CERT["url"]])
        self.assertIn("dropball:5Owrsc9.11Pv7Wtplki0t", self.ids(entries))
        self.assertEqual(p.news(entries), [])  # still there, so nothing to announce
        entries, _ = self.check([TEAM], pages={CERT["url"]: tournament_page(f"{CERT['name']} — турнір скасовано")})
        self.assertNotIn("dropball:5Owrsc9.11Pv7Wtplki0t", self.ids(entries))
        self.assertEqual(self.store.get("state")["dropball"], {})

    def test_a_tournament_that_cant_be_looked_up_is_kept(self):
        self.check([CERT])
        def down(url):
            raise urllib.error.URLError("timed out")
        with self.assertLogs("pado_prizes", "WARNING"):
            entries, _ = self.check([TEAM], pages={CERT["url"]: down})
        self.assertIn("dropball:5Owrsc9.11Pv7Wtplki0t", self.ids(entries))

    def test_when_dropball_cant_be_read_pado_still_works_and_nothing_is_announced_twice(self):
        self.check([CERT])
        with self.assertLogs("pado_prizes", "WARNING"):
            entries, _ = self.check(dropball.DropballError("no tournaments found"))
        self.assertEqual(self.ids(entries), ["dropball:5Owrsc9.11Pv7Wtplki0t", 9001])
        entries, _ = self.check([CERT])
        self.assertEqual(p.news(entries), [])

    def test_a_tournament_on_both_apps_is_listed_once_from_pado(self):
        same = pado_tournament(9002, "Яблучний WC | сертифікат 10000 грн", time_from="12:00:00")
        entries, _ = self.check([CERT], pado=[same])
        self.assertEqual(self.ids(entries), [9002])

    def test_a_broken_area_setting_falls_back_to_the_city(self):
        with self.assertLogs("pado_prizes", "WARNING"), mock.patch.dict(CFG, {"dropball_area": "(unclosed"}):
            _, checked = self.check([CERT, PROSECCO])
        self.assertEqual(checked, 1 + 1)  # PADO's one + CERT in Kyiv; Kriukivshchyna needs the region pattern

    def test_dropball_tournaments_that_started_are_dropped(self):
        self.check([STARTED])
        self.assertNotIn("dropball:6hdQQFe.11pTKogocVg0t", self.store.get("state")["tournaments"])


if __name__ == "__main__":
    unittest.main()
