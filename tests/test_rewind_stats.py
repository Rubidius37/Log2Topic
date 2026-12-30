"""Deterministic calendar and topic metrics on fictional, already eligible units."""

from datetime import date
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from rewind_stats import Period, summarize


def row(sid, day, topic="Projects/Alpha", *others):
    return dict(source_id=sid, date=day, topic=topic, topics=[topic, *others])


def report(period, rows=(), today=date(2025, 1, 1), **options):
    return summarize(Period.parse(period), rows, today=today, **options)


class RewindStatsTests(unittest.TestCase):
    def test_calendar_and_invalid_labels(self):
        for label in ("2024-00", "2024-13", "2024-2", "2024-Q0", "2024-Q5", "0000",
                      "2024-02-01", "24", "2024 ", "2024\n", "2024-Q1x", "２０２４"):
            with self.subTest(label=label), self.assertRaises(ValueError):
                Period.parse(label)
        for opts in ({"depth": 0}, {"depth": 6}, {"limit": 0}, {"limit": -1}):
            with self.assertRaises(ValueError):
                report("2024", **opts)
        self.assertEqual(len(Period.parse("1900-02").buckets), 28)
        self.assertEqual(len(Period.parse("2000-02").buckets), 29)
        self.assertEqual(Period.parse("9999-Q4").end, date.max)
        self.assertEqual(Period.parse("2024-Q3").months, ("2024-07", "2024-08", "2024-09"))

    def test_distinct_days_streak_and_calendar_bounds(self):
        rows = [row(i, day) for i, day in enumerate([
            "2023-12-31", "2024-01-01", "2024-02-28", "2024-02-29", "2024-02-29",
            "2024-03-01", "2024-03-31", "2024-04-01", "2024-12-31", "2025-01-01"])]
        feb = report("2024-02", rows)
        self.assertEqual((feb["record_count"], feb["active_days"], feb["longest_streak"]), (3, 2, 2))
        self.assertEqual((feb["interval"], len(feb["counts"]), feb["through"]), ("day", 29, "2024-02-29"))
        self.assertEqual(feb["counts"]["2024-02-01"], 0)
        self.assertEqual(feb["counts"]["2024-02-29"], 2)
        self.assertEqual(feb["active_day_counts"]["2024-02-29"], 1)
        q1 = report("2024-Q1", reversed(rows))
        self.assertEqual(q1["counts"], {"2024-01": 1, "2024-02": 3, "2024-03": 2})
        self.assertEqual(q1["active_day_counts"], {"2024-01": 1, "2024-02": 2, "2024-03": 2})
        self.assertEqual((q1["first_day"], q1["last_day"]), ("2024-01-01", "2024-03-31"))
        self.assertEqual(q1["topics"][0]["longest_streak"], 3)
        year = report("2024", rows)
        self.assertEqual((year["record_count"], year["active_days"], year["longest_streak"]), (8, 7, 3))
        self.assertEqual((year["interval"], len(year["counts"]), year["through"]), ("month", 12, "2024-12-31"))
        self.assertEqual(report("2024-Q2", rows)["first_day"], "2024-04-01")
        self.assertEqual(report("2024-Q4", rows)["last_day"], "2024-12-31")

    def test_future_is_distinct_from_no_activity(self):
        today = date(2024, 2, 28)
        rows = [row(1, "2024-02-28"), row(2, "2024-02-29", "Books"), row(3, "2024-03-01")]
        month = report("2024-02", rows, today)
        self.assertIsNone(month["counts"]["2024-02-29"])
        self.assertEqual(month["through"], "2024-02-28")
        q1 = report("2024-Q1", rows, today)
        self.assertEqual(q1["counts"], {"2024-01": 0, "2024-02": 1, "2024-03": None})
        self.assertEqual(q1["topics"][0]["active_day_counts"], q1["counts"])
        self.assertEqual(q1["topics"][0]["primary_counts"], q1["counts"])
        self.assertEqual(q1["topic_count"], 1)
        future = report("2024-Q2", rows, today)
        self.assertIsNone(future["through"])
        self.assertEqual(set(future["counts"].values()), {None})
        empty = report("2023", rows)
        self.assertEqual(empty["topics"], [])
        self.assertEqual(set(empty["counts"].values()), {0})
        self.assertEqual((empty["first_day"], empty["last_day"], empty["longest_streak"]), (None, None, 0))

    def test_primary_share_secondary_matches_and_grouping(self):
        rows = [row(1, "2024-01-01", "Books/Travel/Asia", "Books/Travel/Europe", "Art"),
                row(2, "2024-01-02", "Books/Travel/Europe", "Art"),
                row(3, "2024-01-02", "Books/Travel/Asia")]
        full = report("2024", rows + [rows[0]])
        self.assertEqual(full, report("2024", reversed(rows)))
        self.assertEqual(full["record_count"], 3)
        self.assertEqual([(t["topic"], t["record_count"], t["primary_count"], t["share_pct"])
                          for t in full["topics"]], [
                              ("Art", 2, 0, 0), ("Books/Travel/Asia", 2, 2, 66.67),
                              ("Books/Travel/Europe", 2, 1, 33.33)])
        grouped = report("2024", rows, depth=2)
        first, second = grouped["topics"]
        self.assertEqual((first["topic"], first["record_count"], first["share_pct"]), ("Books/Travel", 3, 100))
        self.assertEqual((second["topic"], second["primary_count"]), ("Art", 0))
        self.assertEqual(report("2024", rows, depth=1)["topics"][0]["topic"], "Books")

    def test_primary_trends_follow_the_owner_when_the_same_pair_recurs(self):
        rows = [row(1, "2024-01-01", "Art", "Books"), row(2, "2024-02-10", "Books", "Art"),
                row(3, "2024-02-10", "Books", "Art")]
        result = report("2024-Q1", rows)
        art, books = result["topics"]
        self.assertEqual(art["counts"], books["counts"])
        self.assertEqual(art["primary_counts"], {"2024-01": 1, "2024-02": 0, "2024-03": 0})
        self.assertEqual(books["primary_counts"], {"2024-01": 0, "2024-02": 2, "2024-03": 0})
        for month, total in result["counts"].items():
            self.assertEqual(sum(t["primary_counts"][month] for t in result["topics"]), total)

    def test_order_by_days_then_records_then_name_and_limit_after_totals(self):
        rows = [row(i, "2024-01-01", "Burst") for i in range(4)]
        rows.extend([row(4, "2024-01-01", "Weekly"), row(5, "2024-01-08", "Weekly"),
                     row(6, "2024-01-03", "Extra"), row(7, "2024-01-02", "Extra"),
                     row(8, "2024-01-02", "Extra")])
        full = report("2024", rows)
        self.assertEqual([t["topic"] for t in full["topics"]], ["Extra", "Weekly", "Burst"])
        self.assertFalse(full["truncated"])
        result = report("2024", reversed(rows), limit=1)
        self.assertTrue(result["truncated"])
        self.assertEqual((result["record_count"], result["topic_count"]), (9, 3))
        self.assertEqual(result["topics"], full["topics"][:1])
        self.assertEqual(result["topics"][0]["share_pct"], 33.33)

    def test_conflicting_source_or_missing_owner_is_rejected(self):
        first = row(1, "2024-01-01")
        with self.assertRaises(ValueError):
            report("2024", [first, row(1, "2024-01-02")])
        with self.assertRaises(ValueError):
            report("2024", [first, row(1, "2024-01-01", "Projects/Beta")], depth=1)
        with self.assertRaises(ValueError):
            report("2024", [dict(first, topics=["Books"])])
