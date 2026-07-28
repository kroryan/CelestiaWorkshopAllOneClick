# CelestiaWorkshopAllOneClick

A small Python script that subscribes your Steam account to **every available Celestia Workshop item** without touching anything you're already subscribed to. It only ever calls the "subscribe" endpoint — never "unsubscribe" — so your existing subscriptions are never removed.

## Requirements

- Python 3
- `requests` (`pip install requests`)

## Getting your Steam cookies

The script needs your own logged-in session cookies from steamcommunity.com (not your password):

1. Log into https://steamcommunity.com in your browser.
2. Open DevTools (F12) -> **Application** tab (Chrome/Edge) or **Storage** (Firefox) -> Cookies -> `steamcommunity.com`.
3. Copy the values of `sessionid` and `steamLoginSecure`.

## Usage

Preview only (shows how many Workshop items exist and how many you're still missing):

```bash
python3 subscribe_all_workshop.py --dry-run \
  --sessionid YOUR_SESSIONID \
  --steam-login-secure "YOUR_STEAMLOGINSECURE"
```

Actually subscribe to everything you don't have yet:

```bash
python3 subscribe_all_workshop.py \
  --sessionid YOUR_SESSIONID \
  --steam-login-secure "YOUR_STEAMLOGINSECURE"
```

You can also set the credentials as environment variables instead of passing them on the command line:

```bash
export STEAM_SESSIONID=YOUR_SESSIONID
export STEAM_LOGIN_SECURE="YOUR_STEAMLOGINSECURE"
python3 subscribe_all_workshop.py
```

To target a different game, pass its Steam AppID:

```bash
python3 subscribe_all_workshop.py --appid 1234567890 --sessionid ... --steam-login-secure ...
```

## Options

| Flag | Description |
|---|---|
| `--appid` | Steam AppID (default: `4753420`, Celestia) |
| `--sessionid` | Your `sessionid` cookie |
| `--steam-login-secure` | Your `steamLoginSecure` cookie |
| `--delay` | Seconds between requests, default `0.7` (raise it if Steam starts rate-limiting you) |
| `--dry-run` | Only list items, don't subscribe to anything |
| `--debug` | Dump each fetched page's raw HTML to disk, useful if item detection ever breaks |

## Notes

- Always wrap `--steam-login-secure` in quotes — its value can contain `||`, which your shell would otherwise interpret as an OR operator and cut your command in half.
- The script automatically detects what you're already subscribed to and skips it, so it's safe to re-run any time (e.g. after new items are added to the Workshop).
- Never touches your existing subscriptions — it's purely additive.
- Your session cookies are only used locally to talk to steamcommunity.com; they are never sent anywhere else.
