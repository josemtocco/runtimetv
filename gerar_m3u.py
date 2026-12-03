#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Coleta canais lineares da Runtime/OTTera e gera M3U compatível com SS IPTV."""

from __future__ import annotations
import json
import os
import re
import sys
import time
from pathlib import Path
from urllib.parse import urlparse, parse_qs, urlunparse
import requests

BASE = Path(__file__).resolve().parent
API = os.getenv("RUNTIME_API", "https://api-ott.runtime.tv/search")
AUTH = os.getenv("RUNTIME_AUTH", "yhCZviqLb7pvesmf22YPBkGWzXp")
REFERRER = os.getenv("RUNTIME_REFERRER", "runtime.tv")
LANGUAGE = os.getenv("RUNTIME_LANGUAGE", "pt")
COUNTRY = os.getenv("RUNTIME_COUNTRY", "BR")
MAX_RESULTS = int(os.getenv("RUNTIME_MAX_RESULTS", "500"))
RETENTION_MISSES = 6
STATE_FILE = BASE / "data" / "catalogo.json"
OUTPUT_FILE = BASE / "playlists" / "runtime-tv.m3u"
MIN_CHANNELS = int(os.getenv("MIN_CHANNELS", "1"))
TIMEOUT = 45
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
      "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36")


def get_session():
    s = requests.Session()
    s.headers.update({
        "User-Agent": UA,
        "Accept": "application/json, text/plain, */*",
        "ottera-cs-auth": AUTH,
        "ottera-referrer": REFERRER,
        "Origin": "https://www.runtime.tv",
        "Referer": "https://www.runtime.tv/",
    })
    return s


def clean_text(value, fallback=""):
    if value is None:
        return fallback
    value = re.sub(r"\s+", " ", str(value)).strip()
    return value or fallback


def canonical_url(url):
    """Remove apenas parâmetros comuns de rastreamento; mantém parâmetros funcionais."""
    url = clean_text(url)
    if not url.startswith(("http://", "https://")):
        return ""
    p = urlparse(url)
    if not p.scheme or not p.netloc:
        return ""
    # Não altera query string: network_id, tokens e parâmetros do provedor podem ser necessários.
    return urlunparse((p.scheme, p.netloc, p.path, p.params, p.query, ""))


def channel_from_object(obj):
    if not isinstance(obj, dict):
        return None
    name = clean_text(obj.get("name") or obj.get("title"))
    url = canonical_url(obj.get("video_url") or obj.get("stream_url") or obj.get("url"))
    if not name or not url or "video_not_available" in url or "placeholder" in url:
        return None
    meta = obj.get("meta") or {}
    categories = meta.get("categories") or obj.get("categories") or []
    category = ""
    if isinstance(categories, list) and categories:
        first = categories[0]
        category = clean_text(first.get("name") if isinstance(first, dict) else first)
    if not category:
        category = "Runtime TV"
    logo = clean_text(obj.get("logo") or obj.get("logo_poster") or obj.get("image"))
    cid = clean_text(obj.get("id") or obj.get("video_id"))
    q = parse_qs(urlparse(url).query)
    network_id = clean_text((q.get("network_id") or [obj.get("network_id") or ""])[0])
    stable_id = cid or (f"network:{network_id}" if network_id else url)
    return {
        "id": stable_id, "name": name, "url": url, "logo": logo,
        "category": category, "network_id": network_id,
    }


def fetch_catalog(session=None):
    s = session or get_session()
    params = {
        "object_type": "video",
        "video_type": "linear",
        "max": str(MAX_RESULTS),
        "language": LANGUAGE,
    }
    if COUNTRY:
        params["force_country_code"] = COUNTRY
    response = s.get(API, params=params, timeout=TIMEOUT)
    response.raise_for_status()
    data = response.json()
    objects = data.get("objects") if isinstance(data, dict) else None
    if not isinstance(objects, list):
        raise RuntimeError("Resposta da Runtime sem a lista 'objects'.")
    channels = []
    seen_ids, seen_urls = set(), set()
    for obj in objects:
        ch = channel_from_object(obj)
        if not ch or ch["id"] in seen_ids or ch["url"] in seen_urls:
            continue
        seen_ids.add(ch["id"])
        seen_urls.add(ch["url"])
        channels.append(ch)
    if len(channels) < MIN_CHANNELS:
        raise RuntimeError(
            f"Coleta retornou {len(channels)} canal(is), abaixo do mínimo {MIN_CHANNELS}; "
            "catálogo anterior será preservado."
        )
    return channels


def load_state():
    if not STATE_FILE.exists():
        return {"channels": {}, "misses": {}, "last_success": None}
    try:
        state = json.loads(STATE_FILE.read_text(encoding="utf-8"))
        if not isinstance(state.get("channels"), dict):
            raise ValueError("estrutura inválida")
        state.setdefault("misses", {})
        return state
    except Exception as exc:
        raise RuntimeError(f"Arquivo de estado inválido ({STATE_FILE}): {exc}") from exc


def merge_incremental(found, state):
    old = state["channels"]
    misses = state.setdefault("misses", {})
    current = {c["id"]: c for c in found}

    # Atualizados ou novos: metadados atuais substituem os antigos e zeram ausências.
    merged = dict(old)
    for cid, channel in current.items():
        merged[cid] = channel
        misses[cid] = 0

    removed = []
    for cid in list(old):
        if cid in current:
            continue
        misses[cid] = int(misses.get(cid, 0)) + 1
        if misses[cid] >= RETENTION_MISSES:
            merged.pop(cid, None)
            misses.pop(cid, None)
            removed.append(cid)

    # Elimina contadores órfãos e canais sem dados mínimos.
    misses = {k: v for k, v in misses.items() if k in merged}
    state["channels"] = merged
    state["misses"] = misses
    return state, removed


def esc(value):
    return clean_text(value).replace('"', "'").replace(",", " ")


def write_m3u(channels):
    OUTPUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    ordered = sorted(channels.values(), key=lambda c: (c.get("category", "").casefold(),
                                                        c.get("name", "").casefold()))
    lines = ["#EXTM3U"]
    for ch in ordered:
        name = esc(ch.get("name"),)
        category = esc(ch.get("category") or "Runtime TV")
        logo = clean_text(ch.get("logo")).replace('"', "%22")
        cid = esc(ch.get("id"))
        attrs = [f'tvg-id="{cid}"', f'tvg-name="{name}"']
        if logo:
            attrs.append(f'tvg-logo="{logo}"')
        attrs.append(f'group-title="{category}"')
        lines.append(f"#EXTINF:-1 {' '.join(attrs)},{name}")
        lines.append(ch["url"])
    tmp = OUTPUT_FILE.with_suffix(".m3u.tmp")
    tmp.write_text("\n".join(lines) + "\n", encoding="utf-8")
    tmp.replace(OUTPUT_FILE)
    return len(ordered)


def main():
    print("Runtime TV -> SS IPTV | atualização incremental")
    print(f"Fonte: {API} | idioma={LANGUAGE} | país={COUNTRY}")
    try:
        found = fetch_catalog()
    except Exception as exc:
        print(f"ERRO NA COLETA: {exc}", file=sys.stderr)
        print("Nenhum estado/lista será alterado.")
        return 2

    state = load_state()
    state, removed = merge_incremental(found, state)
    state["last_success"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    state["last_found_count"] = len(found)
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = STATE_FILE.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(STATE_FILE)
    total = write_m3u(state["channels"])
    print(f"Encontrados nesta coleta: {len(found)}")
    print(f"Canais mantidos na lista: {total}")
    print(f"Removidos após 6 ausências: {len(removed)}")
    print(f"Playlist: {OUTPUT_FILE.relative_to(BASE)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
