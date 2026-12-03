# US Stock & ETF Scanner

A command-line scanner that cross-references a strictly filtered universe of US-listed common stocks and non-leveraged ETFs against TradingView's screener, then reports every symbol meeting a minimum price, minimum daily percentage gain, and minimum cumulative volume.

- Universe built from the official NASDAQ Trader symbol directories (NASDAQ, NYSE, NYSE American, NYSE Arca)
- Test issues, crypto products, warrants, rights, units, preferreds, ETNs, debt, closed-end funds, leveraged/inverse products, and single-stock strategy ETFs are filtered out
- One TradingView screener request covers the entire US market; results are validated for completeness before anything is written
- Output: printed table plus `last_scan_results.csv` and `scan_metadata.json`

## Quick start

Right-click `run_scanner.ps1` and select **Run with PowerShell**. Press Enter at each prompt to use the defaults: `$5.00`, `5%`, and `500,000` volume. The window pauses at the end so the results remain visible.

Or, from PowerShell in this folder:

```powershell
.\run_scanner.ps1
```

If Windows blocks scripts, run:

```powershell
powershell -ExecutionPolicy Bypass -File .\run_scanner.ps1
```

The scanner uses its own `.venv` environment. To recreate it manually:

```powershell
powershell -ExecutionPolicy Bypass -File .\setup.ps1
```

## Command-line use

```powershell
.\.venv\Scripts\python.exe .\scanner.py --min_price 5 --min_pct_up 5 --min_volume 500000
```

All three threshold arguments are required. Thresholds are inclusive: every quote that meets all three is retained, sorted by percentage change descending. The full table is printed, and every match is saved to `last_scan_results.csv`. An empty result still writes a CSV with the header.

Optional arguments:

| Argument | Description |
| --- | --- |
| `--batch_size 400` | Accepted for compatibility; the screener uses one request. |
| `--timeout 30` | Screener request timeout in seconds. |
| `--refresh-universe` | Download both symbol directories even if cache is fresh. |
| `--limit 400` | First N symbols for a smoke test, not a market scan. |
| `--help` | Complete command-line help. |

## Universe and refresh

`universe.py` downloads these official NASDAQ Trader files:

- <https://www.nasdaqtrader.com/dynamic/SymDir/nasdaqtraded.txt>
- <https://www.nasdaqtrader.com/dynamic/SymDir/otherlisted.txt>

Both are cached under `cache/`. `cache/tickers.csv` is used for scanning and is refreshed automatically when older than 7 days. A failed refresh uses the existing valid cache instead of destroying it. To force a refresh:

```powershell
.\.venv\Scripts\python.exe .\universe.py --force
```

Included venues are NASDAQ, NYSE, NYSE American and NYSE Arca. Arca is included as part of the NYSE group because it lists many standard ETFs, including SPY. NYSE Chicago and other non-target venues are excluded. OTC is not supplied by these directories; explicit non-target venue filtering is also applied.

Filters remove test and inactive issues, crypto products, warrants, rights, units, preferred securities, ETNs, debt securities, closed-end funds, leveraged and inverse products, and single-stock strategy ETFs. Ticker suffixes and names are both checked. Class shares such as `BRK.B` are retained as `BRK-B` in the universe and matched to TradingView's `BRK.B`. `cache/universe_exclusions.csv` records the reason for every excluded source row.

## Important data notes

- Price is TradingView's daily close field, percentage change is its daily change field, and volume is its consolidated cumulative daily volume. During a trading session these fields track the current session; outside it they represent the latest completed session.
- Only approved symbols from `cache/tickers.csv` are retained. Class-share symbols are matched between TradingView's `BRK.B` convention and the universe's `BRK-B`. Rows without finite, non-negative quote values are excluded and counted.
- One US screener request covers primary stock, fund/ETF and depositary-receipt listings. The scanner checks that TradingView returned the complete row count before writing results. A failed request leaves the previous CSV untouched.
- TradingView's unauthenticated screener can supply exchange-delayed prices. Authenticated real-time access depends on the user's TradingView session and exchange entitlements; no credentials are requested or stored by this tool.
- The symbol filter is intentionally conservative. Directory descriptions can change, so review `tickers.csv` and `universe_exclusions.csv` when needed.
- This is a market-data tool, not investment advice.

## Files

| File | Purpose |
| --- | --- |
| `run_scanner.ps1` | Interactive PowerShell launcher |
| `setup.ps1` | Recreate environment and refresh the universe |
| `scanner.py` | CLI, TradingView query, filtering and output |
| `universe.py` | Official directory download, strict filter and cache |
| `requirements.txt` | Supported dependency ranges |
| `requirements.lock.txt` | Exact packages installed in the supplied environment |
| `tests/` | Offline unit tests |
| `cache/` | Symbol directories, filtered list and exclusion log (created at runtime, not tracked) |
| `last_scan_results.csv` | Complete results from the most recent scan (generated) |
| `scan_metadata.json` | Data source, coverage, thresholds and elapsed time (generated) |

## Tests

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

The tests use local fixtures and do not require network access. They cover security exclusions, share-class symbols, caching and refresh failure, TradingView quote extraction, complete-result validation, inclusive thresholds, sorting, formatting, CSV output and CLI argument validation.

## License

MIT — see [LICENSE](LICENSE).
