import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/chart-replay/scripts"))
import chart_replay as chart


class ChartTests(unittest.TestCase):
    def setUp(self):
        start = chart._parse_date_ts("2024-01-01")
        bars = [(6, 8, 5, 7), (9, 12, 9, 11), (10, 11, 8, 9),
                (9, 11, 8, 10), (10, 12, 9, 10), (10, 11, 9, 10),
                (10, 12, 9, 11.5), (11, 14, 10, 13), (13, 15, 11, 14)]
        self.ks = [(start + i * 86400, *bar, 100) for i, bar in enumerate(bars)]
        self.anchors = {
            "pole_start": ["2024-01-01", "low"], "pole_top": ["2024-01-02", "high"],
            "res_anchors": [["2024-01-02", "high"], ["2024-01-05", "high"]],
            "sup_anchors": [["2024-01-03", "low"], ["2024-01-04", "low"]],
            "neckline": [["2024-01-03", "high"], ["2024-01-06", "high"]],
            "neckline_breakout_date": "2024-01-07", "entry_date": "2024-01-07",
            "breakout_date": "2024-01-08", "stop_price": 7, "target_price": 15,
        }

    def build(self, **overrides):
        return chart._build_anchored_setup(self.ks, "BTC/USDT", "BINANCE", "1d",
                                           {**self.anchors, **overrides})[1]

    def test_visible_candle_events(self):
        meta = self.build()
        self.assertEqual(meta["exchange"], "BINANCE")
        self.assertFalse(meta["simulated"])
        self.assertEqual(meta["neckline_breakout_idx"], 6)
        self.assertEqual(meta["flag_breakout_idx"], 7)
        self.assertEqual(meta["target_hit_idx"], 8)
        for fps in (5, 30):
            counts, times = chart._replay_timeline(meta, len(self.ks), fps)
            self.assertEqual(counts, sorted(counts))
            for key, t in times.items():
                if t is not None:
                    frame = round(t * fps)
                    self.assertLessEqual(counts[frame - 1], meta[key])
                    self.assertGreater(counts[frame], meta[key])

    def test_swings_after_first_frame(self):
        window, meta = chart._build_simulated_wyckoff_accumulation()
        counts, _ = chart._replay_timeline(meta, len(window), 30)
        swings = meta["flag_swings"]
        segments = chart._swing_timeline(swings, counts, 30, 0.6, 6.8)
        self.assertEqual(len(segments), len(swings) - 1)
        self.assertGreater(segments[-1][0], 21)
        for (start, _), (idx, _) in zip(segments, swings[1:]):
            self.assertGreater(counts[round(start * 30)], idx)

    def test_default_swings_keep_pole_high_on_shared_bar(self):
        self.ks[1] = (self.ks[1][0], 9, 12, 8, 11, 100)
        meta = self.build(sup_anchors=[["2024-01-02", "low"], ["2024-01-04", "low"]])
        self.assertEqual(meta["flag_swings"][0], (1, 12))
        self.assertEqual(meta["sup_line"][0], (1, 8))
        with self.assertRaises(ValueError):
            self.build(swings=[["2024-01-02", "high"], ["2024-01-02", "low"]])

    def test_invalid_anchors(self):
        for bad in ({"res_anchors": []}, {"pole_start": ["2023-12-31", "low"]},
                    {"pole_top": ["2024-01-02", 500]}, {"sup_anchors": self.anchors["sup_anchors"][::-1]},
                    {"breakout_date": "2024-01-09"}, {"entry_price": 11},
                    {"neckline_breakout_date": "2024-01-06"}, {"stop_price": 13},
                    {"target_price": 11}, {"breakout_date": "2025-01-01"}):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                self.build(**bad)

    def test_missing_duplicate_and_inexact_intraday(self):
        original = self.ks
        for rows in (original[1:] + [original[-1]], original[:4] + original[5:]):
            self.ks = rows
            with self.assertRaises(ValueError):
                self.build()
        with self.assertRaisesRegex(ValueError, "HH:MMZ"):
            chart._build_anchored_setup(original, "TEST", "YAHOO", "1h", self.anchors)

    def test_no_body_crossing(self):
        self.ks[4] = (self.ks[4][0], 10, 13, 9, 12.5, 100)
        with self.assertRaisesRegex(ValueError, "cắt thân"):
            self.build()

    def test_stop_and_unreached_target(self):
        for options in ({"stop_price": 10}, {"target_price": 16}, {"stop_price": 10, "target_price": 14}):
            meta = self.build(**options)
            self.assertEqual(meta["stop_hit_idx"], 7 if "stop_price" in options else None)
            self.assertIsNone(meta["target_hit_idx"])
            _, times = chart._replay_timeline(meta, len(self.ks), 30)
            self.assertIsNone(times["target_hit_idx"])

    def test_simulated_wyckoff(self):
        window, meta = chart._build_simulated_wyckoff_accumulation()
        self.assertTrue(meta["simulated"])
        self.assertIn("MÔ PHỎNG", meta["exchange"])
        self.assertIsNone(meta["flag_breakout_idx"])
        self.assertIsNone(meta["neckline_breakout_idx"])
        _, times = chart._replay_timeline(meta, len(window), 30)
        self.assertLess(times["breakout_idx"], times["entry_idx"])
        self.assertIsNone(times["target_hit_idx"])
