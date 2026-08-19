"""
nifty500_universe.py

Fetches the official NSE Nifty 500 constituent list and filters
cash_universe.py's full ~2639-stock universe down to just those ~500
symbols. This cuts the RVOL baseline build time roughly 5x, and Nifty 500
already covers the genuinely liquid, actively-traded names -- the long
tail of thinly-traded stocks in the full market was contributing most of
the slow build time anyway without adding much signal.

NSE's index-constituent CSV is refreshed only on periodic rebalances
(semi-annual), so this is cached for a week rather than rebuilt daily
like the RVOL baseline itself.

Source: https://archives.nseindia.com/content/indices/ind_nifty500list.csv
(Same NSE archive pattern your eod_delivery_analysis.py already uses --
NSE blocks direct requests without a real session, so we visit the
homepage first to get valid cookies before hitting the archive URL.)
"""

import os
import csv
import io
import json
import time

import requests

from cash_universe import load_cash_universe

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CACHE_FILE = os.path.join(BASE_DIR, "nifty500_universe.json")
CACHE_MAX_AGE_SECONDS = 7 * 24 * 60 * 60  # Nifty 500 only rebalances periodically -- weekly refresh is plenty

NSE_HOMEPAGE = "https://www.nseindia.com"
NIFTY500_CSV_URL = "https://archives.nseindia.com/content/indices/ind_nifty500list.csv"

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    ),
    "Accept": "text/csv,application/csv,*/*",
    "Accept-Language": "en-US,en;q=0.9",
    "Referer": "https://www.nseindia.com/market-data/live-equity-market",
}


def _fetch_nifty500_symbols():
    """
    Downloads the official Nifty 500 constituent CSV from NSE and returns
    the set of trading symbols. NSE rejects direct requests without a
    real browser-like session -- visiting the homepage first to pick up
    valid cookies is required, same as your eod_delivery_analysis.py.
    """
    session = requests.Session()
    session.headers.update(HEADERS)
    session.get(NSE_HOMEPAGE, timeout=15)

    resp = session.get(NIFTY500_CSV_URL, timeout=20)
    resp.raise_for_status()

    if b"<html" in resp.content[:200].lower():
        raise ValueError(
            "NSE returned an HTML page instead of CSV -- likely bot detection "
            "blocked the request. Try again in a moment."
        )

    reader = csv.DictReader(io.StringIO(resp.text))
    symbols = set()
    for row in reader:
        symbol = (row.get("Symbol") or "").strip()
        if symbol:
            symbols.add(symbol)
    return symbols


def refresh_nifty500_universe():
    """Force a fresh fetch of the Nifty 500 list, filtered against the full cash universe."""
    print(f"[nifty500_universe] Fetching Nifty 500 constituent list from NSE...")
    nifty500_symbols = _fetch_nifty500_symbols()
    print(f"[nifty500_universe] NSE returned {len(nifty500_symbols)} Nifty 500 symbols.")

    full_universe = load_cash_universe()
    filtered = {sym: key for sym, key in full_universe.items() if sym in nifty500_symbols}
    print(f"[nifty500_universe] Matched {len(filtered)}/{len(nifty500_symbols)} against the "
          f"instrument master (some Nifty 500 symbols may not resolve if recently renamed/relisted).")

    with open(CACHE_FILE, "w", encoding="utf-8") as f:
        json.dump({"generated_at": time.time(), "universe": filtered}, f, indent=2)
    print(f"[nifty500_universe] Cached to {CACHE_FILE}")
    return filtered


def load_nifty500_universe(force_refresh=False):
    """
    Load the Nifty 500 universe, using the local cache if fresh enough.
    Returns {trading_symbol: instrument_key}, ~500 entries.
    """
    if not force_refresh and os.path.exists(CACHE_FILE):
        with open(CACHE_FILE, "r", encoding="utf-8") as f:
            cached = json.load(f)
        age = time.time() - cached.get("generated_at", 0)
        if age < CACHE_MAX_AGE_SECONDS and cached.get("universe"):
            return cached["universe"]
        print("[nifty500_universe] Cache stale or empty, refreshing...")

    return refresh_nifty500_universe()


if __name__ == "__main__":
    universe = refresh_nifty500_universe()
    print(f"\nSample (first 10): {list(universe.items())[:10]}")
