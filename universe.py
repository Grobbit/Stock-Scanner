"""Download and filter the official NASDAQ Trader US-listed symbol universe."""

import argparse
import csv
import io
import json
import os
from datetime import datetime, timezone
from pathlib import Path
import re
import time

import requests


BASE_DIR = Path(__file__).resolve().parent
CACHE_DIR = BASE_DIR / "cache"
CACHE_FILE = CACHE_DIR / "tickers.csv"
MAX_CACHE_AGE_SECONDS = 7 * 24 * 60 * 60
FIELDNAMES = ["Ticker", "Source_Symbol", "Name", "Exchange", "Type"]
EXCHANGE_NAMES = {"Q": "NASDAQ", "N": "NYSE", "Z": "NYSE American", "P": "NYSE Arca"}
DIRECTORY_URLS = {
    "nasdaqtraded.txt": "https://www.nasdaqtrader.com/dynamic/SymDir/nasdaqtraded.txt",
    "otherlisted.txt": "https://www.nasdaqtrader.com/dynamic/SymDir/otherlisted.txt",
}


def download_symbol_file(filename, timeout=45):
    response = requests.get(
        DIRECTORY_URLS[filename],
        timeout=timeout,
        headers={"User-Agent": "US-Stock-ETF-Scanner/1.0"},
    )
    response.raise_for_status()
    return response.content.decode("utf-8-sig")


def build_universe(text, source):
    """Parse one pipe-delimited NASDAQ Trader file and split kept/excluded rows."""
    records, excluded = [], []
    for row in csv.DictReader(io.StringIO(text), delimiter="|"):
        if source == "nasdaqtraded":
            symbol = (row.get("Symbol") or "").strip()
            exchange = (row.get("Listing Exchange") or "").strip()
            traded = (row.get("Nasdaq Traded") or "").strip().upper()
        else:
            symbol = (row.get("ACT Symbol") or "").strip()
            exchange = (row.get("Exchange") or "").strip()
            traded = "Y"
        if not symbol or symbol.startswith("File Creation Time"):
            continue
        name = " ".join((row.get("Security Name") or "").split())
        is_etf = (row.get("ETF") or "").strip().upper()
        test_issue = (row.get("Test Issue") or "").strip().upper()
        if traded != "Y":
            excluded.append({"Ticker": symbol, "Name": name, "Reason": "Not Actively Traded"})
            continue
        keep, reason = filter_security(symbol, name, exchange, is_etf, test_issue)
        if not keep:
            excluded.append({"Ticker": symbol, "Name": name, "Reason": reason})
            continue
        records.append({
            "Ticker": symbol.replace(".", "-"),
            "Source_Symbol": symbol,
            "Name": name,
            "Exchange": EXCHANGE_NAMES[exchange],
            "Type": "ETF" if is_etf == "Y" else "Stock",
        })
    return records, excluded


def _write_csv(path, fieldnames, rows):
    temporary = path.with_suffix(path.suffix + ".tmp")
    with temporary.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)
    os.replace(temporary, path)


def refresh_universe(cache_dir=CACHE_DIR, downloader=download_symbol_file):
    """Atomically rebuild the local universe from both official symbol files."""
    cache_dir = Path(cache_dir)
    cache_dir.mkdir(parents=True, exist_ok=True)
    raw_files = {}
    for filename in DIRECTORY_URLS:
        raw_files[filename] = downloader(filename)
        if "Security Name" not in raw_files[filename].splitlines()[0]:
            raise RuntimeError(f"Unexpected symbol-directory format in {filename}; existing cache preserved")

    all_records, all_excluded = [], []
    for filename, source in (("nasdaqtraded.txt", "nasdaqtraded"), ("otherlisted.txt", "otherlisted")):
        records, excluded = build_universe(raw_files[filename], source)
        all_records.extend(records)
        all_excluded.extend(excluded)

    # The directories overlap: nasdaqtraded contains NYSE listings too. Keep
    # one deterministic record per Yahoo symbol before writing the scan list.
    unique = {record["Ticker"]: record for record in all_records}
    all_records = [unique[symbol] for symbol in sorted(unique)]
    if len(all_records) < 1000:
        raise RuntimeError("Universe is unexpectedly small; existing cache preserved")

    for filename, text in raw_files.items():
        temporary = cache_dir / (filename + ".tmp")
        temporary.write_text(text, encoding="utf-8", newline="")
        os.replace(temporary, cache_dir / filename)
    _write_csv(cache_dir / "universe_exclusions.csv", ["Ticker", "Name", "Reason"], all_excluded)
    _write_csv(cache_dir / "tickers.csv", FIELDNAMES, all_records)
    (cache_dir / "universe_metadata.json").write_text(
        json.dumps({
            "refreshed_utc": datetime.now(timezone.utc).isoformat(),
            "sources": DIRECTORY_URLS,
            "included_count": len(all_records),
            "excluded_directory_rows": len(all_excluded),
            "exchanges": EXCHANGE_NAMES,
        }, indent=2) + "\n",
        encoding="utf-8",
    )
    return all_records


def _read_cached_universe(cache_file):
    with cache_file.open(encoding="utf-8-sig", newline="") as file:
        records = list(csv.DictReader(file))
    if not records or not set(FIELDNAMES).issubset(records[0]):
        raise RuntimeError("Ticker cache is empty or has an invalid format")
    return records


def load_universe(cache_dir=CACHE_DIR, refresh_callback=None, force_refresh=False):
    """Return a fresh cache, or an existing cache if refresh fails safely."""
    cache_dir = Path(cache_dir)
    cache_file = cache_dir / "tickers.csv"
    is_fresh = (
        cache_file.is_file()
        and time.time() - cache_file.stat().st_mtime <= MAX_CACHE_AGE_SECONDS
    )
    if not force_refresh and is_fresh:
        return _read_cached_universe(cache_file)
    if refresh_callback is None:
        refresh_callback = lambda: refresh_universe(cache_dir)
    try:
        return refresh_callback()
    except Exception as error:
        if cache_file.is_file():
            print(f"WARNING: Universe refresh failed ({error}); using existing cache.")
            return _read_cached_universe(cache_file)
        raise RuntimeError(f"Universe refresh failed and no cache exists: {error}") from error


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--force", action="store_true", help="Refresh even if the cache is less than 7 days old")
    args = parser.parse_args()
    records = load_universe(force_refresh=args.force)
    stocks = sum(record["Type"] == "Stock" for record in records)
    etfs = len(records) - stocks
    print(f"Universe: {len(records):,} symbols ({stocks:,} stocks, {etfs:,} ETFs)")
    print(f"Cache: {CACHE_FILE}")
    print(f"Exclusion log: {CACHE_DIR / 'universe_exclusions.csv'}")


SPECIAL_SUFFIX = re.compile(r"(?:[$^]|[-.](?:W|WS|WT|U|R|RT)$)", re.IGNORECASE)
CRYPTO = re.compile(
    r"\b(?:crypto(?:currency|currencies)?|bitcoin|ether(?:eum)?|solana|xrp|dogecoin|"
    r"litecoin|digital\s+assets?|blockchain)\b", re.IGNORECASE
)
SINGLE_STOCK = re.compile(
    r"\b(?:single[ -]stock|weeklypay|yield\s+premium\s+strategy|"
    r"(?:option\s+income|income\s+option)\s+strategy|"
    r"graniteshares.*\b(?:long|short)\b|defiance\s+daily\s+target)\b",
    re.IGNORECASE,
)
LEVERAGED = re.compile(
    r"(?:\bultra(?:pro)?\b|\bleverag(?:e|ed)\b|\binverse\b|"
    r"\b(?:bull|bear)\s+(?:[+-]?(?:1(?:\.25|\.5|\.75)?|2|3)x)\b|"
    r"\b[+-]?(?:1(?:\.25|\.5|\.75)?|2|3)x\b|\b(?:bull|bear)\s+"
    r"(?:[+-]?(?:1(?:\.25|\.5|\.75)?|2|3)x)\b|"
    r"\bdirexion\b|\bproshares\b|\bt-rex\b|\btradr\b|"
    r"\bgraniteshares\b|\bdefiance\b|\bleverage\s+shares\b)",
    re.IGNORECASE,
)


def filter_security(symbol, name, exchange, is_etf, test_issue):
    """Return (keep, exclusion_reason) for a NASDAQ Trader directory record."""
    symbol = symbol.strip().upper()
    name = " ".join(name.split())
    if test_issue.strip().upper() == "Y":
        return False, "Test Issue"
    if exchange not in {"Q", "N", "Z", "P"}:
        return False, "Non-target Exchange or OTC"
    if not symbol or SPECIAL_SUFFIX.search(symbol):
        return False, "Warrant, Right, Unit or Preferred Ticker"

    # Some generic single-stock products are not labelled as leveraged; catch
    # their strategy names before applying issuer and leverage conventions.
    if SINGLE_STOCK.search(name):
        return False, "Single-Stock ETF"
    if CRYPTO.search(name):
        return False, "Crypto"
    if LEVERAGED.search(name):
        return False, "Leveraged or Inverse ETF"
    if re.search(r"\bwarrants?\b", name, re.IGNORECASE):
        return False, "Warrants"
    if re.search(r"\b(?:units?|contingent\s+value\s+rights?|\brights?)\b", name, re.IGNORECASE):
        return False, "Units" if re.search(r"\bunits?\b", name, re.IGNORECASE) else "Rights"
    if re.search(r"\b(?:preferred|preference|depositary\s+shares.*preferred)\b", name, re.IGNORECASE):
        return False, "Preferred Shares"
    if re.search(r"\bclosed[ -]end\b", name, re.IGNORECASE):
        return False, "Closed-End Fund"
    if re.search(r"\b(?:etns?|exchange\s+traded\s+notes?)\b", name, re.IGNORECASE):
        return False, "ETN"
    if is_etf != "Y" and re.search(
        r"\b(?:notes?|debentures?|bonds?|baby\s+bonds?)\b.*\bdue\b|"
        r"\b(?:senior|subordinated)\s+(?:notes?|debentures?)\b",
        name, re.IGNORECASE,
    ):
        return False, "Debt Security"
    return True, "eligible"


if __name__ == "__main__":
    main()
