# Nifty 50 market intelligence dashboard

**Open it: <https://shlok107.github.io/nifty-dashboard/>**

A dashboard that keeps itself up to date, either on GitHub for free or on your own computer: index statistics, support and resistance, options data, macro inputs, scenarios, news and sectors for the Indian market. It can also email a brief with the same numbers every morning at 08:00 IST. It needs no AI service and no paid data.

![Dashboard on simulated data](docs/screenshots/desktop-dark.png)

> **For information and education only. Not investment advice.** The author is not a SEBI-registered investment adviser or research analyst. Data may be delayed or simulated. This app cannot place orders.

## The public page (no computer needed)

`.github/workflows/publish.yml` runs on GitHub's computers. It fetches the data, calculates everything, and publishes the result on GitHub Pages.

- **How often:** about every 5 to 6 minutes from 09:00 to 15:50 IST on trading days, and every 15 minutes otherwise. Each run starts the next one after a pause, because GitHub's own schedule is not punctual. A second workflow, **Watchdog**, checks every 5 minutes and restarts the updates if they stopped; the two restart each other, and GitHub's schedule is a last resort.
- **In a copy of this repository:** create two environments under Settings, Environments: `wait-4` with a wait timer of 4 minutes and `wait-14` with 14.
- **If updates stop:** the page itself relabels its data from Live to Cached and marks it stale, after 15 minutes in market hours or 45 minutes otherwise. Look at the **Actions** tab to see why.
- **Live Nifty price:** in market hours the open page asks for NSE's Nifty price every 15 seconds, through a small free Cloudflare relay (`relay/`), because NSE lets only its own sites read its data from a browser. NSE's public price runs 1 to 3 minutes behind the exchange and is stamped to the minute; the page shows that stamp. The other figures come from the published run.
- **Refresh button:** fetches the live Nifty price at once and loads the newest published run.
- **Set up the relay:** `cd relay && npx wrangler login && npx wrangler deploy` (a free Cloudflare account). Put the address it prints in the repository variable `LIVE_URL`, and the origin of your page in `ALLOWED` in `relay/worker.js`. With `LIVE_URL` blank the page skips the live price.
- **Run it now:** Actions, "Publish dashboard", "Run workflow". It starts once the current pause ends, at most 14 minutes later.
- **Turn it off:** Actions, "Publish dashboard", "…", "Disable workflow". To take the page down, use Settings, Pages, "Unpublish site".
- **Optional settings** (Settings, "Secrets and variables", Actions): variable `INDIA_10Y_YIELD`, secret `UPSTOX_ACCESS_TOKEN`.
- `history.sql` holds one row per trading day. The workflow updates it by itself.

## Run it on your own computer

This version updates every minute in market hours. Get the code first:

```
git clone https://github.com/Shlok107/nifty-dashboard.git
cd nifty-dashboard
```

| | Windows | macOS / Linux |
|---|---|---|
| **Docker** (recommended) | `copy .env.example .env`<br>`docker compose up -d --build` | `cp .env.example .env`<br>`docker compose up -d --build` |
| **Python 3.10+ only** | `run.bat` | `./run.sh` |

Open <http://localhost:8000>. On the very first start you see simulated numbers for up to half a minute while the live data loads.

With Python, the first run creates `.venv`, installs the packages and copies `.env.example` to `.env`. You do not need Node: the built web page is part of the repository.

After you edit `.env`, restart: run `docker compose up -d` again, or stop the script with Ctrl+C and start it again.

## Morning email

1. Use a Gmail account with 2-Step Verification on, and create an **App Password** at <https://myaccount.google.com/apppasswords>. Any other SMTP service works too.
2. Fill in `.env`:
   ```
   SMTP_USER=you@gmail.com
   SMTP_PASSWORD=your-app-password
   EMAIL_TO=person@example.com
   ```
3. Send a one-line test email. With Python, from the `backend` folder:
   - Windows: `..\.venv\Scripts\python -m app.brief --test-smtp`
   - macOS / Linux: `../.venv/bin/python -m app.brief --test-smtp`

   With Docker: `docker compose run --rm dashboard python -m app.brief --test-smtp`
4. Ask the recipient to mark the first email "Not spam".
5. Restart the dashboard.

**When it goes out.** At 08:00 IST, once per day. If the computer was asleep or off, it goes out as soon as the app is running again, until 11:00 IST. If sending fails, it tries again after 1, 5 and 15 minutes, then shows a red banner on the dashboard. If the connection breaks at a point where the email may already have arrived, it does not send again by itself.

Other commands, in place of `--test-smtp`:

| Command | What it does |
|---|---|
| `--preview` | Writes `backend/data/brief_preview.html` and prints the text version. Sends nothing. |
| `--send` | Sends now, unless today's brief already went out |
| `--send --force` | Sends now in any case |

To include a small chart, set `BRIEF_INCLUDE_CHART=true` and install matplotlib: `pip install matplotlib` inside `.venv`, or `docker compose build --build-arg EXTRA_PIP=matplotlib`.

### Sending without a laptop (GitHub Actions)

Use the laptop **or** GitHub, never both, or two emails arrive.

1. Set `BRIEF_ENABLED=false` in `.env` on the laptop.
2. In the repository settings, under "Secrets and variables", "Actions", add the secrets `SMTP_USER`, `SMTP_PASSWORD` and `EMAIL_TO`, and if needed `EMAIL_FROM`. Keep addresses in secrets: variables show up in the public logs.
3. Add the variables `BRIEF_VIA_GITHUB` = `true` and, if needed, `SMTP_HOST`, `SMTP_PORT`.

The workflow must be on the default branch. GitHub may start it late. NSE answered GitHub's servers when tested in December 2026. If it stops, the brief's banner says which parts are simulated. Running a finished job again sends the email again.

## Start it automatically

The laptop must be **on and awake at 08:00 IST** to send the email on time. Turn off sleep while plugged in, or use GitHub Actions.

**Docker:** set Docker Desktop to start at login. The container comes back by itself.

**Python:** start the dashboard once by hand first, then run the commands below in the `nifty-dashboard` folder.

Windows (PowerShell; if access is denied, run it as administrator):

```powershell
$me = [Security.Principal.WindowsIdentity]::GetCurrent().Name
$xml = (Get-Content -Raw autostart/windows-task.xml).Replace('INSTALL_DIR', "$PWD").Replace('USER_ID', $me)
Register-ScheduledTask -TaskName 'Nifty dashboard' -Xml $xml
Start-ScheduledTask -TaskName 'Nifty dashboard'
```

macOS (keep the folder outside Documents, Desktop and Downloads, which macOS protects from background programs):

```
sed "s|INSTALL_DIR|$PWD|" autostart/macos-launchd.plist > ~/Library/LaunchAgents/local.market-intel.plist
launchctl load ~/Library/LaunchAgents/local.market-intel.plist
```

Linux:

```
mkdir -p ~/.config/systemd/user
sed "s|INSTALL_DIR|$PWD|" autostart/linux-systemd.service > ~/.config/systemd/user/market-intel.service
systemctl --user enable --now market-intel
loginctl enable-linger   # keeps it running when you are logged out
```

Logs are in `backend/data/logs/app.log`.

## Settings (`.env`)

| Name | Default | Meaning |
|---|---|---|
| `HOST` | `127.0.0.1` | `0.0.0.0` opens the dashboard to phones on the same Wi-Fi. There is no login, so only do this on a network you trust. |
| `PORT` | `8000` | Port in the browser address |
| `TZ_NAME` | `Asia/Kolkata` | Fixed; all market rules use IST |
| `LOG_LEVEL` | `INFO` | `DEBUG`, `INFO`, `WARNING` or `ERROR` |
| `ADMIN_TOKEN` | blank | Password for `POST /api/brief/send`; blank turns it off |
| `DATA_MODE` | `auto` | `seeded` never uses the network |
| `ENABLE_NSE`, `ENABLE_YAHOO`, `ENABLE_RSS` | `true` | Turn a source off |
| `UPSTOX_ACCESS_TOKEN` | blank | Optional second source for the option chain |
| `INDIA_10Y_YIELD` | blank | There is no reliable free source, so type it in here. Blank shows a simulated value, marked as such. |
| `NIFTY_LOT_SIZE` | `65` | Used by the payoff simulator; check it when NSE changes lot sizes |
| `RISK_FREE_RATE` | `0.065` | Used for estimated futures and option values |
| `POLL_OPEN_SECONDS` | `60` | Refresh time from 09:00 to 15:40 IST |
| `POLL_EXTENDED_SECONDS` | `300` | 07:30 to 09:00 and 15:40 to 18:00 |
| `POLL_CLOSED_SECONDS` | `1800` | Nights, weekends and holidays |
| `BRIEF_ENABLED` | `true` | Morning email on or off |
| `BRIEF_TIME` | `08:00` | IST |
| `BRIEF_DAYS` | `daily` | `trading_days` skips weekends and holidays |
| `BRIEF_INCLUDE_CHART` | `false` | Adds a chart; needs matplotlib |
| `EMAIL_TO` | blank | One or more addresses, separated by commas |
| `EMAIL_FROM` | `SMTP_USER` | Sender address |
| `SMTP_HOST`, `SMTP_PORT` | `smtp.gmail.com`, `587` | Port 465 also works. The connection is always encrypted. |
| `SMTP_USER`, `SMTP_PASSWORD` | blank | The email stays off until both are set. With Docker, put single quotes around a password that contains `$`. |
| `DASHBOARD_PUBLIC_URL` | blank | Adds a link to the email |

Put comments on their own line. A comment after a blank value would be read as the value.

## Where the data comes from

| Source | Used for | Delay |
|---|---|---|
| Yahoo Finance | Index, sector, stock and macro prices, history | Real time for the Nifty when checked; some other markets are delayed |
| NSE via the Cloudflare relay (public page only) | Live Nifty price in the browser | 1 to 3 minutes |
| NSE website | Option chain, breadth, P/E, futures, FII/DII, GIFT Nifty, holidays | A few minutes; FII/DII once a day in the evening |
| Upstox (optional) | Option chain when NSE does not answer | Near real time |
| RBI, SEBI, Fed, ECB, BoJ, ET Markets, Google News | Headlines | Minutes |

Every card says how fresh it is:

- **Live Feed:** a source answered.
- **Cached:** the source failed, so this is the last good copy. The time shows how old it is.
- **Simulated/Seeded:** sample data. Simulated inputs are left out of the bias score when prices are real.

The app fetches NSE's holiday list by itself. These files in `backend/app/fixtures/` are kept by hand:

| File | When to update it |
|---|---|
| `nifty_weights.json` | After each NSE rebalancing (March and September). Change the weights and `as_of`. |
| `calendar.json` | Every quarter. Add events with a source, and set `confirmed` to `false` for unofficial dates. |
| `holidays.json` | Only if NSE's list cannot be fetched. The 2027 dates are tentative until NSE publishes its list. |

## Developing

```
cd backend
python -m venv .venv && .venv/bin/pip install -r requirements-dev.txt   # Windows: .venv\Scripts\pip
.venv/bin/python -m pytest -q

cd ../web
npm ci
npm run dev      # http://localhost:3000 with the sample data in web/fixtures, no backend needed
npm test && npm run lint && npx tsc --noEmit
npx playwright install chromium
PYTHON=../backend/.venv/bin/python npm run e2e   # add PORT=8766 if 8000 is taken
```

- To develop against a running backend, set `NEXT_PUBLIC_API_BASE=http://localhost:8000` before `npm run dev`.
- After a change to `backend/app/schemas/`: run `scripts/gen_types.sh` and `python scripts/export_fixture.py`.
- After a change to `web/`: run `scripts/build_ui.sh` (Windows: `scripts/build_ui.ps1`) and commit `backend/app/static_ui/`.
- `/api/health` shows the state of each source and the next scheduled runs. `/docs` lists the API.

## Legal

- NSE and Yahoo data are for personal, non-commercial use, and their terms restrict republishing. The public page asks search engines not to list it. Whoever runs a copy is responsible for following those terms.
- The NSE and Yahoo endpoints are unofficial. They can change or stop at any time.
- Nothing here is investment advice, and the author has no SEBI registration.

## Troubleshooting

| Problem | What to do |
|---|---|
| NSE errors 401 or 403 in `/api/health` | Expected on some networks, VPNs and cloud servers. The app uses other sources or the last good copy. Set `ENABLE_NSE=false` to stop trying. |
| Port already in use | Set `PORT=8080` in `.env` and open <http://localhost:8080> |
| Email in spam | Mark it "Not spam" and add the sender to the contacts |
| "The mail server rejected SMTP_USER or SMTP_PASSWORD" | Use an App Password, not the normal Gmail password |
| Windows firewall question | With `HOST=127.0.0.1` you can refuse it. Allow private networks only if you set `HOST=0.0.0.0`. |
| Docker on Apple Silicon | Works without extra settings. All packages have ARM versions. |
| The page is old after an update | Run `docker compose up -d --build`, or restart the script, then reload the page |
