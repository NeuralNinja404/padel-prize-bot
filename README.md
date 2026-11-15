# padel-prize-bot

A Telegram bot that watches padel tournaments in Kyiv on [PADO](https://pado.app/uk/ukraine/kyiv/tournaments) and [DropBall](https://dropball.app/tournaments) and lists the ones whose prize is worth 5 000 ₴ or more: rackets, certificates, cash. Subscribers get a message when a new one appears.

**Live:** [@pado_prize_radar_bot](https://t.me/pado_prize_radar_bot). The bot speaks Ukrainian.

> Not affiliated with PADO or DropBall. The bot reads the same public tournament data their websites show, with one request to each a day.

## Using the bot

Press **Start** in the bot. You get the current list and are subscribed to alerts.

| Command | What it does |
|---|---|
| `/list` | Shows the current list, any time |
| `/stop` | Turns alerts off |
| `/start` | Turns alerts back on and shows the list |

Once a day, around 10:00 Kyiv time, the bot checks PADO and DropBall. It sends a message only when a tournament newly reaches the threshold (just published, or its "Цінний приз" was named) or when a listed prize changes. Quiet days send nothing.

## How a check works

1. **Tournaments:**
   - **PADO:** one request to PADO's API (`api.pado.app/v2/tournament`) returns every Kyiv tournament for the next 90 days, with titles and descriptions.
   - **DropBall** has no public API. One request to its public page [dropball.app/tournaments](https://dropball.app/tournaments) returns the nearest ~15 public tournaments in all of Ukraine, as structured data: title, time, club and address, entry fee. The bot keeps the ones in Kyiv and Kyiv region. DropBall doesn't publish descriptions, so its tournaments have titles only.
2. **Prizes** are read from the title and description:
   - certificate or cash amounts ("сертифікат номіналом 7000 ₴"); entry fees such as "Вартість 1300 грн" are ignored
   - racket brands and models ("🥇Ракетка NOX X-HERO")
   - teasers such as "Цінний приз"
3. **Rackets** are priced at the Ukrainian shops [padel-tennis.com.ua](https://padel-tennis.com.ua) and [tennisgo.com.ua](https://tennisgo.com.ua) at their regular price, cached for 7 days. Prices are approximate on purpose:
   - **від 9 999 ₴:** the exact version isn't named, so this is the cheapest matching racket.
   - **≈ 9 530 ₴:** priced from another model year.
4. **Comparison:** the result is compared with the previous check, to tell what's new or changed.
   - A tournament posted on both apps (same start, same prize value) is listed once, with PADO's link.
   - DropBall's page shows only the nearest tournaments, so a listed one can drop off it before it starts. The bot then checks that tournament's own page and keeps it while the page says it's on.

Tournament links open the PADO or DropBall app when it's installed, and the web page otherwise.

## Project layout

| File | What it is |
|---|---|
| `pado_prizes.py` | Core: PADO fetch, prize reading, racket prices, comparison with the previous check, report rendering; also a command-line tool. Standard library only. |
| `dropball.py` | Reads DropBall's public tournament page into the same shape as PADO's tournaments. Standard library only. |
| `bot.py` | Bot logic: /start, /list, /stop, the daily broadcast, one-off setup. Texts friends see are at the top. |
| `blob_store.py` | Small JSON documents in a private Vercel Blob store, standard library only |
| `app.py` | The Flask app Vercel runs: the Telegram webhook, the daily check, setup |
| `config.json` | City (as PADO's API spells it, plus `city_name` and `city_in` for texts), threshold (`min_prize_uah`), days ahead, price cache length, `show_maybe`, and `dropball_area`: which DropBall clubs count, a regular expression matched against "town, address" |
| `vercel.json` | Flask preset, Frankfurt region, 300-second limit, the daily cron |
| `requirements.txt` | Flask, the only dependency |
| `tests/` | Offline tests built from real tournament texts, plus bot, storage and app tests |

## Running it locally

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m unittest discover -s tests -v
python3 pado_prizes.py
```

The third line runs the offline tests. The last prints the current list and saves it to `out/` (Markdown, HTML, JSON), with its caches in `data/`. It never messages Telegram, and it needs only the Python standard library (3.9+). Flask is needed only for the web app and its tests.

## How it's built

- **`app.py` has three routes:**
  - `POST /api/telegram`: Telegram's webhook. It accepts only requests carrying the secret Telegram sends, which is derived from the bot token.
  - `GET /api/daily`: the daily check, protected by `CRON_SECRET`. Vercel Cron sends it automatically.
  - `POST /api/setup`: the one-off setup, also protected by `CRON_SECRET`.
- **Storage:** a private Vercel Blob store holds the subscribers (chat ID, name and @username), the latest list, the previous check's results (including the listed DropBall tournaments, to look them up later), and the racket-price and club-name caches, all as `pado-bot/*.json`. Writes use conditional updates, so two people pressing Start at the same moment can't overwrite each other.
- **Environment variables** (Production): `TELEGRAM_BOT_TOKEN`, `CRON_SECRET`, `BLOB_READ_WRITE_TOKEN`.
- **Schedule:** the daily check is the cron in `vercel.json` (`0 8 * * *` UTC, which is 10:00 Kyiv time in winter and 11:00 in summer). On Vercel's free plan, scheduled jobs run once a day, at some point within the chosen hour.

## Caveats

- **PADO's API isn't documented.** It's the one pado.app itself uses, so it can change. If it does, the daily check fails with an error in the logs and nobody gets a wrong list.
- **DropBall gives less to work with.** Its page lists only the nearest ~15 tournaments in Ukraine, so its tournaments appear at most about a week ahead, and only prizes named in the title are found. If the page changes or is down, the check logs a warning, keeps the DropBall tournaments it already listed and still sends PADO's news.
- **Prize text is written by organisers in many styles.** Unusual wording can be missed or misread, which is why the bot tells people to check the tournament page before signing up.
- **Shop prices are a rough guide** to a prize's value, not a quote.

## License

MIT. See [LICENSE](LICENSE).
