from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

from universe import (
    build_universe,
    load_universe,
    refresh_universe,
    filter_security,
)


class UniverseFileTests(unittest.TestCase):
    def test_load_universe_module(self):
        self.assertTrue(callable(build_universe))
        self.assertEqual(filter_security("BRK.B", "Berkshire Hathaway Class B", "N", "N", "N"), (True, "eligible"))

    def test_parse_directory_and_convert_class_share_symbol(self):
        text = (
            "Nasdaq Traded|Symbol|Security Name|Listing Exchange|ETF|Test Issue|NextShares\n"
            "Y|AAPL|Apple Inc. Common Stock|Q|N|N|N\n"
            "Y|BRK.B|Berkshire Hathaway Inc. Class B|N|N|N|N\n"
            "Y|TQQQ|ProShares UltraPro QQQ|Q|Y|N|N\n"
            "Y|TEST|Test Issue|Q|N|Y|N\n"
            "N|OLD|No longer traded|Q|N|N|N\n"
            "Y|PINK|Non-target exchange test security|A|N|N|N\n"
            "File Creation Time: ignored||||||\n"
        )
        records, excluded = build_universe(text, "nasdaqtraded")
        self.assertEqual([r["Ticker"] for r in records], ["AAPL", "BRK-B"])
        self.assertEqual(records[0]["Source_Symbol"], "AAPL")
        self.assertEqual(records[1]["Source_Symbol"], "BRK.B")
        self.assertEqual(len(excluded), 4)

    def test_refresh_writes_cache_and_load_reuses_fresh_cache(self):
        nasdaq = (
            "Nasdaq Traded|Symbol|Security Name|Listing Exchange|ETF|Test Issue|NextShares\n"
            "Y|AAPL|Apple Inc. Common Stock|Q|N|N|N\n"
        )
        other = (
            "ACT Symbol|Security Name|Exchange|ETF|Test Issue\n"
            "MSFT|Microsoft Corporation Common Stock|Q|N|N\n"
            "BRK.B|Berkshire Hathaway Inc. Class B|N|N|N\n"
            "SPY|SPDR S&P 500 ETF Trust|P|Y|N\n"
        )
        payloads = {
            "nasdaqtraded.txt": nasdaq + "".join(
                f"Y|TEST{i}|Example {i} Common Stock|Q|N|N|N\n" for i in range(1200)
            ),
            "otherlisted.txt": other,
        }

        def download(filename):
            return payloads[filename]

        with tempfile.TemporaryDirectory() as directory:
            cache = Path(directory)
            records = refresh_universe(cache, downloader=download)
            self.assertEqual(len(records), 1204)
            for symbol in ("AAPL", "BRK-B", "MSFT", "SPY"):
                self.assertIn(symbol, {record["Ticker"] for record in records})
            self.assertNotIn("PINK", {record["Ticker"] for record in records})
            self.assertTrue((cache / "tickers.csv").is_file())
            self.assertTrue((cache / "universe_exclusions.csv").is_file())
            self.assertTrue((cache / "nasdaqtraded.txt").is_file())

            def unexpected_refresh():
                raise AssertionError("Fresh cache must not be downloaded again")

            loaded = load_universe(cache, refresh_callback=unexpected_refresh)
            self.assertEqual(loaded, records)

    def test_old_cache_triggers_refresh_and_partial_download_preserves_cache(self):
        with tempfile.TemporaryDirectory() as directory:
            cache = Path(directory)
            cache_file = cache / "tickers.csv"
            cache_file.write_text("Ticker,Source_Symbol,Name,Exchange,Type\nA,A,Agilent Common Stock,N,Stock\n")
            old = time.time() - 8 * 86400
            import os
            os.utime(cache_file, (old, old))

            def failing_refresh():
                raise RuntimeError("Test refresh failure")

            with patch("builtins.print"):
                loaded = load_universe(cache, refresh_callback=failing_refresh)
            self.assertEqual([record["Ticker"] for record in loaded], ["A"])


if __name__ == "__main__":
    unittest.main()
