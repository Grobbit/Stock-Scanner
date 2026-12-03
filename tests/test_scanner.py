from pathlib import Path
import argparse
import contextlib
import io
import sys
import tempfile
import unittest

PROJECT_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_DIR))

from scanner import filter_quotes, format_table, non_negative_float, parse_args, save_results


class ScannerTests(unittest.TestCase):
    def make_quotes(self):
        return {
            "AAPL": {"Ticker": "AAPL", "Price": 110.0, "Pct_Change": 10.0, "Volume": 1250400},
            "MSFT": {"Ticker": "MSFT", "Price": 104.99, "Pct_Change": 4.99, "Volume": 1000000},
            "LOW": {"Ticker": "LOW", "Price": 10.5, "Pct_Change": 5.0, "Volume": 499999},
        }

    def test_all_thresholds_are_inclusive_and_sort_descending(self):
        quotes = self.make_quotes()
        matches = filter_quotes(quotes, min_price=5, min_pct_up=5, min_volume=500000)
        self.assertEqual([q["Ticker"] for q in matches], ["AAPL"])
        matches = filter_quotes(quotes, min_price=5, min_pct_up=4.98, min_volume=500000)
        self.assertEqual([q["Ticker"] for q in matches], ["AAPL", "MSFT"])
        matches = filter_quotes(quotes, min_price=10.5, min_pct_up=5, min_volume=499999)
        self.assertEqual([q["Ticker"] for q in matches], ["AAPL", "LOW"])

    def test_table_and_csv_include_every_match(self):
        matches = filter_quotes(self.make_quotes(), min_price=5, min_pct_up=0, min_volume=0)
        table = format_table(matches)
        self.assertIn("AAPL", table)
        self.assertIn("1,250,400", table)
        self.assertIn("MSFT", table)
        self.assertIn("| Ticker", table)
        self.assertIn("| Price ($)", table)
        self.assertIn("| % Up", table)
        self.assertIn("| Cumulative Volume", table)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "last_scan_results.csv"
            path.write_bytes(b"")
            save_results(matches, path)
            self.assertEqual(path.read_text(encoding="utf-8-sig").splitlines()[0], "Ticker,Price,Pct_Change,Volume")
            self.assertEqual(len(path.read_text().splitlines()), 4)
            save_results([], path)
            self.assertEqual(len(path.read_text().splitlines()), 1)

    def test_required_cli_arguments(self):
        args = parse_args(["--min_price", "5", "--min_pct_up", "5.0", "--min_volume", "500000"])
        self.assertEqual((args.min_price, args.min_pct_up, args.min_volume), (5.0, 5.0, 500000))
        self.assertEqual(args.batch_size, 400)
        self.assertEqual(args.timeout, 30)
        with contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit):
                parse_args([])
        for value in ("-1", "nan", "inf"):
            with self.subTest(value=value):
                with self.assertRaises(argparse.ArgumentTypeError):
                    non_negative_float(value)


if __name__ == "__main__":
    unittest.main()
