#!/usr/bin/env python3
"""
Subscribe your Steam account to EVERY item in a game's Workshop
(default: Celestia, appid 4753420), without touching or unsubscribing
from anything you're already subscribed to (this script only calls
the "subscribe" endpoint, never "unsubscribe").

Requires your steamcommunity.com session cookies:
  - sessionid
  - steamLoginSecure

How to get them:
  1. Open https://steamcommunity.com in your browser, logged into your account.
  2. Open DevTools (F12) -> "Application" tab (Chrome/Edge) or "Storage"
     (Firefox) -> Cookies -> https://steamcommunity.com
  3. Copy the values of "sessionid" and "steamLoginSecure".

Usage:
  python3 subscribe_all_workshop.py --appid 4753420 \
      --sessionid YOUR_SESSIONID --steam-login-secure "YOUR_STEAMLOGINSECURE"

  (or export STEAM_SESSIONID and STEAM_LOGIN_SECURE as environment variables)

Add --dry-run to just list how many Workshop items exist, without subscribing.
"""

import argparse
import os
import re
import sys
import time

import requests

DEFAULT_APPID = 4753420  # Celestia
BROWSE_URL = "https://steamcommunity.com/workshop/browse/"
MY_FILES_URL = "https://steamcommunity.com/my/myworkshopfiles/"
SUBSCRIBE_URL = "https://steamcommunity.com/sharedfiles/subscribe"
ITEM_ID_RE = re.compile(r"filedetails/\?id=(\d+)")


def _paginate_item_ids(session: requests.Session, url: str, base_params: dict, delay: float, label: str, debug: bool = False) -> list[str]:
    ids: list[str] = []
    seen: set[str] = set()
    page = 1
    while True:
        params = {**base_params, "p": page, "numperpage": 30}
        resp = session.get(url, params=params, timeout=30)
        resp.raise_for_status()
        if "/login" in resp.url:
            raise RuntimeError(
                "Steam redirected to the login page: the cookies are not valid "
                "(expired session or copied incorrectly). Grab sessionid and "
                "steamLoginSecure from the browser again."
            )
        if debug:
            dump_path = f"debug_{label.replace(' ', '_')}_p{page}.html"
            with open(dump_path, "w", encoding="utf-8") as fh:
                fh.write(resp.text)
            print(f"  [{label}] page {page}: HTTP {resp.status_code}, final url={resp.url}")
            print(f"  [{label}] page {page}: HTML saved to {dump_path} ({len(resp.text)} bytes)")
        found = list(dict.fromkeys(ITEM_ID_RE.findall(resp.text)))  # dedupe, preserve order
        new_ids = [i for i in found if i not in seen]
        if not new_ids:
            if debug:
                print(f"  [{label}] page {page}: 0 ids found with the filedetails/?id= pattern, check the dumped HTML")
            break
        for i in new_ids:
            seen.add(i)
            ids.append(i)
        print(f"  [{label}] page {page}: {len(new_ids)} new items (total {len(ids)})")
        page += 1
        time.sleep(delay)
    return ids


def fetch_all_item_ids(session: requests.Session, appid: int, delay: float, debug: bool = False) -> list[str]:
    params = {"appid": appid, "browsesort": "mostrecent", "section": "readytouseitems"}
    return _paginate_item_ids(session, BROWSE_URL, params, delay, "workshop", debug)


def fetch_subscribed_item_ids(session: requests.Session, appid: int, delay: float, debug: bool = False) -> list[str]:
    params = {"appid": appid, "browsefilter": "mysubscriptions"}
    return _paginate_item_ids(session, MY_FILES_URL, params, delay, "already_subscribed", debug)


def subscribe_to_item(session: requests.Session, appid: int, sessionid: str, item_id: str) -> bool:
    data = {"id": item_id, "appid": appid, "sessionid": sessionid}
    headers = {
        "Referer": f"https://steamcommunity.com/sharedfiles/filedetails/?id={item_id}",
        "Origin": "https://steamcommunity.com",
        "X-Requested-With": "XMLHttpRequest",
    }
    resp = session.post(SUBSCRIBE_URL, data=data, headers=headers, timeout=30)
    return resp.status_code == 200


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--appid", type=int, default=DEFAULT_APPID, help=f"Steam AppID (default {DEFAULT_APPID} = Celestia)")
    parser.add_argument("--sessionid", default=os.environ.get("STEAM_SESSIONID"))
    parser.add_argument("--steam-login-secure", default=os.environ.get("STEAM_LOGIN_SECURE"))
    parser.add_argument("--delay", type=float, default=0.7, help="Seconds to wait between requests (default 0.7)")
    parser.add_argument("--dry-run", action="store_true", help="Only list items, don't subscribe")
    parser.add_argument("--debug", action="store_true", help="Dump each page's HTML to disk to debug parsing")
    args = parser.parse_args()

    if not args.dry_run and (not args.sessionid or not args.steam_login_secure):
        print("Missing credentials. Pass --sessionid and --steam-login-secure,")
        print("or export STEAM_SESSIONID / STEAM_LOGIN_SECURE. See --help.")
        return 1

    session = requests.Session()
    session.headers.update({"User-Agent": "Mozilla/5.0"})
    if args.sessionid:
        session.cookies.set("sessionid", args.sessionid, domain="steamcommunity.com")
    if args.steam_login_secure:
        session.cookies.set("steamLoginSecure", args.steam_login_secure, domain="steamcommunity.com")

    print(f"Looking up all Workshop items for appid {args.appid}...")
    item_ids = fetch_all_item_ids(session, args.appid, args.delay, args.debug)
    print(f"Found {len(item_ids)} items in total.")

    if args.sessionid and args.steam_login_secure:
        print("Reading your already-subscribed items...")
        subscribed_ids = set(fetch_subscribed_item_ids(session, args.appid, args.delay, args.debug))
        print(f"You already had {len(subscribed_ids)} subscribed.")
        pending_ids = [i for i in item_ids if i not in subscribed_ids]
    else:
        print("(without credentials I can't tell which ones you already have)")
        pending_ids = item_ids

    print(f"Pending to subscribe: {len(pending_ids)}")

    if args.dry_run:
        return 0

    ok, fail = 0, 0
    for idx, item_id in enumerate(pending_ids, 1):
        try:
            success = subscribe_to_item(session, args.appid, args.sessionid, item_id)
        except requests.RequestException as exc:
            success = False
            print(f"[{idx}/{len(pending_ids)}] {item_id}: network error ({exc})")
        if success:
            ok += 1
        else:
            fail += 1
            print(f"[{idx}/{len(pending_ids)}] {item_id}: FAILED")
        if idx % 25 == 0 or idx == len(pending_ids):
            print(f"[{idx}/{len(pending_ids)}] progress: {ok} ok, {fail} failed")
        time.sleep(args.delay)

    print(f"\nDone. Subscriptions OK: {ok}, failed: {fail}, total: {len(pending_ids)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
