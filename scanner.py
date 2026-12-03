"""Scan the filtered US stock and non-leveraged ETF universe with TradingView."""

import argparse
import csv
from datetime import datetime
import json
import math
import os
from pathlib import Path
import time

from tabulate import tabulate
from tradingview_screener import And, Query, col

from universe import load_universe


BASE_DIR = Path(__file__).resolve().parent
RESULTS_FILE = BASE_DIR / "last_scan_results.csv"
RESULT_FIELDS = ["Ticker", "Price", "Pct_Change", "Volume"]


def non_negative_float(value):
    number = float(value)
    if not math.isfinite(number) or number < 0:
        raise argparse.ArgumentTypeError("must be a finite number greater than or equal to zero")
    return number


def non_negative_int(value):
    number = int(value)
    if number < 0:
        raise argparse.ArgumentTypeError("must be greater than or equal to zero")
    return number


def batch_size(value):
    number = int(value)
    if not 1 <= number <= 2000:
        raise argparse.ArgumentTypeError("must be between 1 and 2000")
    return number


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    parser.add_argument("--min_price", required=True, type=non_negative_float, help="Minimum latest price in USD")
    parser.add_argument("--min_pct_up", required=True, type=non_negative_float, help="Minimum percentage above previous close")
    parser.add_argument("--min_volume", required=True, type=non_negative_int, help="Minimum cumulative daily volume")
    parser.add_argument("--batch_size", "--batch-size", default=400, type=batch_size, help="Accepted for backward compatibility; TradingView uses one request")
    parser.add_argument("--timeout", default=30, type=int, help="Screener request timeout in seconds (default: 30)")
    parser.add_argument("--refresh-universe", action="store_true", help="Force a symbol-directory refresh")
    parser.add_argument("--limit", type=int, help="Optional first-N-symbol smoke test; omit for the entire universe")
    return parser.parse_args(argv)


def build_screener_query():
    """Return all primary US stocks and ETFs, not the library's stocks-only default."""
    return (
        Query(market="america")
        .select("name", "close", "change", "volume")
        .where2(And(col("type").isin(["stock", "fund", "dr"])))
        .limit(1_000_000)
    )


def extract_quotes(data, tickers):
    """Keep valid close/change/volume rows belonging to the filtered universe."""
    approved = set(tickers)
    quotes = {}
    if data is None or data.empty:
        return quotes, approved

    for row in data.to_dict(orient="records"):
        # TradingView uses dots for class shares (BRK.B); the universe's
        # established output convention uses dashes (BRK-B).
        ticker = str(row.get("name", "")).strip().upper().replace(".", "-")
        if ticker not in approved or ticker in quotes:
            continue
        try:
            price = float(row["close"])
            pct_change = float(row["change"])
            volume = float(row["volume"])
        except (KeyError, TypeError, ValueError):
            continue
        if not all(math.isfinite(value) for value in (price, pct_change, volume)):
            continue
        if price < 0 or volume < 0:
            continue
        quotes[ticker] = {
            "Ticker": ticker,
            "Price": price,
            "Pct_Change": pct_change,
            "Volume": int(volume),
        }
    return quotes, approved - quotes.keys()


def fetch_screener_data(timeout=30):
    """Retrieve daily fields and consolidated volume in a single request."""
    total_count, data = build_screener_query().get_scanner_data(timeout=timeout)
    return total_count, data


def filter_quotes(quotes, min_price, min_pct_up, min_volume):
    matches = [
        quote for quote in quotes.values()
        if quote["Price"] >= min_price
        and quote["Pct_Change"] >= min_pct_up
        and quote["Volume"] >= min_volume
    ]
    return sorted(matches, key=lambda quote: (-quote["Pct_Change"], quote["Ticker"]))


def format_table(matches):
    rows = [
        [q["Ticker"], f"{q['Price']:,.2f}", f"{q['Pct_Change']:+.2f}%", f"{q['Volume']:,}"]
        for q in matches
    ]
    return tabulate(
        rows,
        headers=["Ticker", "Price ($)", "% Up", "Cumulative Volume"],
        tablefmt="github",
        stralign="left",
        numalign="right",
        disable_numparse=True,
    )


def save_results(matches, path=RESULTS_FILE):
    """Atomically save the complete result set, including an empty result set."""
    path = Path(path)
    temporary = path.with_suffix(path.suffix + ".tmp")
    with temporary.open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=RESULT_FIELDS, extrasaction="ignore")
        writer.writeheader()
        for quote in matches:
            writer.writerow({
                "Ticker": quote["Ticker"],
                "Price": f"{quote['Price']:.4f}",
                "Pct_Change": f"{quote['Pct_Change']:.6f}",
                "Volume": quote["Volume"],
            })
    os.replace(temporary, path)


def scan_market(tickers, size=400, timeout=30, fetcher=fetch_screener_data):
    """Cross-reference the full US screener against the approved symbol list."""
    total_count, data = fetcher(timeout)
    if len(data) != total_count:
        raise RuntimeError(
            f"TradingView returned an incomplete result set: {len(data):,}/{total_count:,} rows"
        )
    quotes, unavailable = extract_quotes(data, tickers)
    print(
        f"TradingView: {total_count:,} US listings returned; "
        f"{len(quotes):,}/{len(tickers):,} approved symbols have valid data.",
        flush=True,
    )
    return quotes, unavailable


def main(argv=None):
    args = parse_args(argv)
    started = time.monotonic()
    records = load_universe(force_refresh=args.refresh_universe)
    tickers = [record["Ticker"] for record in records]
    if args.limit is not None:
        if args.limit < 1:
            raise SystemExit("--limit must be at least 1")
        tickers = tickers[:args.limit]
        print(f"SMOKE TEST: limited to the first {len(tickers)} symbols; not a full-market scan.")
    print(f"Universe: {len(records):,} filtered stocks and standard ETFs")
    print("Querying TradingView's full US stock/ETF screener...")
    quotes, unavailable = scan_market(tickers, args.batch_size, args.timeout)
    matches = filter_quotes(quotes, args.min_price, args.min_pct_up, args.min_volume)
    save_results(matches)
    elapsed = time.monotonic() - started

    print("\n" + "=" * 74)
    print(f"US STOCK & ETF SCANNER  |  {len(matches):,} MATCHING TICKERS")
    print("=" * 74)
    print(f"Price >= ${args.min_price:,.2f} | % Up >= {args.min_pct_up:.2f}% | Volume >= {args.min_volume:,}")
    print(format_table(matches) if matches else "No tickers matched all three thresholds.")
    print(f"\nTotal matches: {len(matches):,}")
    print(f"Valid quotes: {len(quotes):,}/{len(tickers):,}; unavailable or insufficient data: {len(unavailable):,}")
    print(f"Elapsed: {elapsed:.1f} seconds")
    print(f"CSV saved: {RESULTS_FILE}")
    (BASE_DIR / "scan_metadata.json").write_text(json.dumps({
        "run_local": datetime.now().astimezone().isoformat(),
        "data_source": "TradingView US stock/ETF screener",
        "fields": ["close", "change", "volume"],
        "universe_size": len(records),
        "symbols_requested": len(tickers),
        "valid_quotes": len(quotes),
        "unavailable_or_insufficient": sorted(unavailable),
        "matches": len(matches),
        "thresholds": {"min_price": args.min_price, "min_pct_up": args.min_pct_up, "min_volume": args.min_volume},
        "elapsed_seconds": round(elapsed, 2),
    }, indent=2) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
