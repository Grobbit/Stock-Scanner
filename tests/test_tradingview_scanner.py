from pathlib import Path
import sys
import unittest

import pandas as pd

PROJECT_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_DIR))

from scanner import build_screener_query, extract_quotes, scan_market


class TradingViewScannerTests(unittest.TestCase):
    def make_screener_data(self):
        return pd.DataFrame([
            {"ticker": "NASDAQ:AAPL", "name": "AAPL", "close": 110.0, "change": 10.0, "volume": 1250400.0},
            {"ticker": "NASDAQ:MSFT", "name": "MSFT", "close": 104.99, "change": 4.99, "volume": 1000000.0},
            {"ticker": "NASDAQ:LOW", "name": "LOW", "close": 10.5, "change": 6.0, "volume": 499999.0},
            {"ticker": "NYSE:BRK.B", "name": "BRK.B", "close": 500.0, "change": 2.0, "volume": 1000000.0},
            {"ticker": "OTC:PINK", "name": "PINK", "close": 100.0, "change": 100.0, "volume": 999999999.0},
            {"ticker": "NASDAQ:TQQQ", "name": "TQQQ", "close": 100.0, "change": 100.0, "volume": 999999999.0},
            {"ticker": "NASDAQ:BAD", "name": "BAD", "close": 10.0, "change": None, "volume": 1000000.0},
        ])

    def test_extracts_tradingview_fields_and_only_approved_tickers(self):
        quotes, skipped = extract_quotes(
            self.make_screener_data(), ["AAPL", "MSFT", "LOW", "BRK-B", "BAD", "MISSING"]
        )
        self.assertEqual(quotes["AAPL"], {
            "Ticker": "AAPL", "Price": 110.0, "Pct_Change": 10.0, "Volume": 1250400
        })
        self.assertEqual(quotes["MSFT"]["Pct_Change"], 4.99)
        self.assertEqual(quotes["BRK-B"]["Price"], 500.0)
        self.assertEqual(quotes["LOW"]["Volume"], 499999)
        self.assertNotIn("PINK", quotes)
        self.assertNotIn("TQQQ", quotes)
        self.assertEqual(skipped, {"BAD", "MISSING"})

    def test_query_includes_stocks_and_etfs_and_requests_complete_market(self):
        query = build_screener_query()
        self.assertEqual(query.query["markets"], ["america"])
        self.assertEqual(query.query["columns"], ["name", "close", "change", "volume"])
        self.assertEqual(query.query["range"], [0, 1000000])
        self.assertEqual(
            query.query["filter2"]["operands"][0]["expression"],
            {"left": "type", "operation": "in_range", "right": ["stock", "fund", "dr"]},
        )

    def test_scan_market_uses_one_complete_screener_request(self):
        calls = []

        def fetcher(timeout):
            calls.append(timeout)
            return len(self.make_screener_data()), self.make_screener_data()

        quotes, skipped = scan_market(["AAPL", "SPY", "BAD"], timeout=17, fetcher=fetcher)
        self.assertEqual(calls, [17])
        self.assertEqual(set(quotes), {"AAPL"})
        self.assertEqual(skipped, {"SPY", "BAD"})

    def test_incomplete_screener_response_is_rejected(self):
        def fetcher(timeout):
            return 2, self.make_screener_data().head(1)

        with self.assertRaisesRegex(RuntimeError, "incomplete"):
            scan_market(["AAPL"], fetcher=fetcher)


if __name__ == "__main__":
    unittest.main()
