"""fetch_real_world.py ve etl/scraper.py arasında paylaşılan HTTP cache +
rate-limit yardımcıları."""
from __future__ import annotations

import hashlib
import time
from pathlib import Path

import requests

CACHE_DIR = Path(__file__).resolve().parent / "cache"
HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9,tr;q=0.8",
    "Referer": "https://www.google.com/",
}


def cache_path(url: str) -> Path:
    digest = hashlib.md5(url.encode("utf-8")).hexdigest()
    return CACHE_DIR / f"{digest}.html"


def get_html(url: str, delay_seconds: float) -> str:
    """Cache'te varsa oradan okur; yoksa nazikçe (tarayıcı benzeri header'lar +
    rate-limit) çeker."""
    cache_file = cache_path(url)
    if cache_file.exists():
        return cache_file.read_text(encoding="utf-8")
    response = requests.get(url, headers=HEADERS, timeout=30)
    response.raise_for_status()
    time.sleep(delay_seconds)
    cache_file.parent.mkdir(parents=True, exist_ok=True)
    cache_file.write_text(response.text, encoding="utf-8")
    return response.text
