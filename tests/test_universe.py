from pathlib import Path
import sys
import unittest

PROJECT_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_DIR))


from unittest.mock import patch

from universe import filter_security


class UniverseTests(unittest.TestCase):
    def test_keeps_common_stock_and_standard_etf(self):
        for name, is_etf in (
            ("Apple Inc. - Common Stock", "N"),
            ("SPDR S&P 500 ETF Trust", "Y"),
            ("Vanguard Total Stock Market Index Fund ETF Shares", "Y"),
        ):
            with self.subTest(name=name):
                self.assertEqual(
                    filter_security("A", name, "Q", is_etf, "N"),
                    (True, "eligible"),
                )

    def test_rejects_excluded_security_types(self):
        cases = [
            ("Preferred Shares", "Bank of America Corporation 7.25% Preferred Stock"),
            ("Warrants", "Example Corporation Warrant"),
            ("Rights", "Example Corporation Rights"),
            ("Units", "Example Acquisition Corp. Unit"),
            ("Test Issue", "Example Common Stock"),
        ]
        for reason, name in cases:
            with self.subTest(reason=reason):
                keep, actual_reason = filter_security(
                    "TEST", name, "Q", "N", "Y" if reason == "Test Issue" else "N"
                )
                self.assertFalse(keep)
                self.assertEqual(actual_reason, reason)

    def test_rejects_crypto_leveraged_and_single_stock_etfs(self):
        cases = [
            ("BITO", "ProShares Bitcoin ETF", "Crypto"),
            ("TQQQ", "ProShares UltraPro QQQ", "Leveraged or Inverse ETF"),
            ("SQQQ", "ProShares UltraPro Short QQQ", "Leveraged or Inverse ETF"),
            ("SPXU", "ProShares UltraPro Short S&P500", "Leveraged or Inverse ETF"),
            ("NVDX", "T-Rex 2X Long NVIDIA Daily Target ETF", "Leveraged or Inverse ETF"),
            ("AAPD", "Direxion Daily AAPL Bear 1X ETF", "Leveraged or Inverse ETF"),
            ("AMZU", "Direxion Daily AMZN Bull 2X Shares", "Leveraged or Inverse ETF"),
            ("TSLL", "Direxion Daily TSLA Bull 1.5X Shares", "Leveraged or Inverse ETF"),
            ("TSLY", "YieldMax TSLA Option Income Strategy ETF", "Single-Stock ETF"),
            ("MSFY", "Kurv Yield Premium Strategy Microsoft ETF", "Single-Stock ETF"),
            ("AAPW", "Roundhill AAPL WeeklyPay ETF", "Single-Stock ETF"),
            ("AAPB", "GraniteShares 2x Long AAPL Daily ETF", "Single-Stock ETF"),
            ("AMDY", "Defiance Daily Target 2X Long AMD ETF", "Single-Stock ETF"),
            ("SING", "Single Stock Strategy ETF", "Single-Stock ETF"),
        ]
        for symbol, name, expected_reason in cases:
            with self.subTest(symbol=symbol):
                keep, reason = filter_security(symbol, name, "Q", "Y", "N")
                self.assertFalse(keep)
                self.assertEqual(reason, expected_reason)

    def test_rejects_warrant_unit_right_and_preferred_ticker_conventions(self):
        for symbol in ("ABC.W", "ABC.WS", "ABC-U", "ABC.R", "ABC$A", "ABC^A"):
            with self.subTest(symbol=symbol):
                keep, _ = filter_security(symbol, "Example Common Stock", "N", "N", "N")
                self.assertFalse(keep)

    def test_rejects_debt_and_etns_but_keeps_common_variants(self):
        for name in (
            "Example Corp. 7.50% Senior Notes due 2030",
            "iPath Select MLP ETN",
            "Example Closed-End Fund",
        ):
            with self.subTest(name=name):
                self.assertFalse(filter_security("ABC", name, "N", "N", "N")[0])
        for name in (
            "Berkshire Hathaway Inc. Class B Common Stock",
            "Accenture plc Class A Ordinary Shares",
            "SPDR S&P 500 ETF Trust",
            "iShares Core U.S. Aggregate Bond ETF",
            "Short Term Treasury ETF",
        ):
            with self.subTest(name=name):
                self.assertTrue(filter_security("ABC", name, "N", "Y" if "ETF" in name else "N", "N")[0])



if __name__ == "__main__":
    unittest.main()
