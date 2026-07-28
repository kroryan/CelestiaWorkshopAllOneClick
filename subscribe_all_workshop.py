#!/usr/bin/env python3
"""
Suscribe tu cuenta de Steam a TODOS los items del Workshop de un juego
(por defecto: Celestia, appid 4753420), sin tocar ni desuscribir nada
de lo que ya tengas suscrito (el script solo llama al endpoint de
"subscribe", nunca al de "unsubscribe").

Requiere las cookies de tu sesion en steamcommunity.com:
  - sessionid
  - steamLoginSecure

Como conseguirlas:
  1. Abre https://steamcommunity.com en tu navegador, con tu cuenta logueada.
  2. Abre las herramientas de desarrollador (F12) -> pestaña "Application"
     (Chrome/Edge) o "Storage" (Firefox) -> Cookies -> https://steamcommunity.com
  3. Copia el valor de "sessionid" y de "steamLoginSecure".

Uso:
  python3 subscribe_all_workshop.py --appid 4753420 \
      --sessionid TU_SESSIONID --steam-login-secure "TU_STEAMLOGINSECURE"

  (o exporta STEAM_SESSIONID y STEAM_LOGIN_SECURE como variables de entorno)

Añade --dry-run para solo listar cuantos items del Workshop hay, sin suscribirte.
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
                "Steam redirigio a la pagina de login: las cookies no son validas "
                "(sesion expirada o mal copiada). Vuelve a sacar sessionid y "
                "steamLoginSecure desde el navegador."
            )
        if debug:
            dump_path = f"debug_{label.replace(' ', '_')}_p{page}.html"
            with open(dump_path, "w", encoding="utf-8") as fh:
                fh.write(resp.text)
            print(f"  [{label}] pagina {page}: HTTP {resp.status_code}, url final={resp.url}")
            print(f"  [{label}] pagina {page}: HTML guardado en {dump_path} ({len(resp.text)} bytes)")
        found = list(dict.fromkeys(ITEM_ID_RE.findall(resp.text)))  # dedupe, preserve order
        new_ids = [i for i in found if i not in seen]
        if not new_ids:
            if debug:
                print(f"  [{label}] pagina {page}: 0 ids encontrados con el patron filedetails/?id=, revisa el HTML volcado")
            break
        for i in new_ids:
            seen.add(i)
            ids.append(i)
        print(f"  [{label}] pagina {page}: {len(new_ids)} items nuevos (total {len(ids)})")
        page += 1
        time.sleep(delay)
    return ids


def fetch_all_item_ids(session: requests.Session, appid: int, delay: float, debug: bool = False) -> list[str]:
    params = {"appid": appid, "browsesort": "mostrecent", "section": "readytouseitems"}
    return _paginate_item_ids(session, BROWSE_URL, params, delay, "workshop", debug)


def fetch_subscribed_item_ids(session: requests.Session, appid: int, delay: float, debug: bool = False) -> list[str]:
    params = {"appid": appid, "browsefilter": "mysubscriptions"}
    return _paginate_item_ids(session, MY_FILES_URL, params, delay, "ya_suscritos", debug)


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
    parser.add_argument("--appid", type=int, default=DEFAULT_APPID, help=f"AppID de Steam (default {DEFAULT_APPID} = Celestia)")
    parser.add_argument("--sessionid", default=os.environ.get("STEAM_SESSIONID"))
    parser.add_argument("--steam-login-secure", default=os.environ.get("STEAM_LOGIN_SECURE"))
    parser.add_argument("--delay", type=float, default=0.7, help="Segundos de espera entre peticiones (default 0.7)")
    parser.add_argument("--dry-run", action="store_true", help="Solo listar items, no suscribirse")
    parser.add_argument("--debug", action="store_true", help="Volcar el HTML de cada pagina a disco para depurar el parseo")
    args = parser.parse_args()

    if not args.dry_run and (not args.sessionid or not args.steam_login_secure):
        print("Faltan credenciales. Pasa --sessionid y --steam-login-secure,")
        print("o exporta STEAM_SESSIONID / STEAM_LOGIN_SECURE. Ver --help.")
        return 1

    session = requests.Session()
    session.headers.update({"User-Agent": "Mozilla/5.0"})
    if args.sessionid:
        session.cookies.set("sessionid", args.sessionid, domain="steamcommunity.com")
    if args.steam_login_secure:
        session.cookies.set("steamLoginSecure", args.steam_login_secure, domain="steamcommunity.com")

    print(f"Buscando todos los items del Workshop para appid {args.appid}...")
    item_ids = fetch_all_item_ids(session, args.appid, args.delay, args.debug)
    print(f"Encontrados {len(item_ids)} items en total.")

    if args.sessionid and args.steam_login_secure:
        print("Leyendo tus items ya suscritos...")
        subscribed_ids = set(fetch_subscribed_item_ids(session, args.appid, args.delay, args.debug))
        print(f"Ya tenias {len(subscribed_ids)} suscritos.")
        pending_ids = [i for i in item_ids if i not in subscribed_ids]
    else:
        print("(sin credenciales no puedo saber cuales ya tienes suscritos)")
        pending_ids = item_ids

    print(f"Pendientes por suscribir: {len(pending_ids)}")

    if args.dry_run:
        return 0

    ok, fail = 0, 0
    for idx, item_id in enumerate(pending_ids, 1):
        try:
            success = subscribe_to_item(session, args.appid, args.sessionid, item_id)
        except requests.RequestException as exc:
            success = False
            print(f"[{idx}/{len(pending_ids)}] {item_id}: error de red ({exc})")
        if success:
            ok += 1
        else:
            fail += 1
            print(f"[{idx}/{len(pending_ids)}] {item_id}: FALLO")
        if idx % 25 == 0 or idx == len(pending_ids):
            print(f"[{idx}/{len(pending_ids)}] progreso: {ok} ok, {fail} fallos")
        time.sleep(args.delay)

    print(f"\nListo. Suscripciones OK: {ok}, fallidas: {fail}, total: {len(pending_ids)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
