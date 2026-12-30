"""Exercise Rewind story selection with fictional calendar patterns."""

from datetime import date
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from rewind_stats import Period
from rewind_stories import select


YEAR = Period.parse("2024")


def stories(rows, today=date(2025, 1, 1), **options):
    return select(YEAR, rows, today=today, **options)


def by_kind(rows, **options):
    return {s["kind"]: s for s in stories(rows, **options)["stories"]}


class RewindStoryTests(unittest.TestCase):
    def setUp(self):
        self.rows = []

    def note(self, topic, *dates, also=()):
        for day in dates:
            self.rows.append(dict(date="2024-" + day if len(day) == 5 else day,
                                  source_id=f"test-unit-{len(self.rows)}", topic=topic,
                                  topics=[topic, *also]))

    def test_book_pages_group_distinct_sources_within_cutoff_and_same_root(self):
        self.note("Art/Paint", "02-28", "02-28", "03-01", "12-21")
        self.note("Art/Ink", "02-28", also=("Other/Reading",))
        self.note("Art/Later", "12-21")
        self.assertNotIn("book_pages", stories(self.rows))
        pages = stories(self.rows * 2, date(2024, 12, 20), player=True)["book_pages"]
        self.assertEqual(pages["Art/Paint"], [
            dict(start="2024-02-28", records=2, alongside=["Art/Ink"]),
            dict(start="2024-03-01", records=1, alongside=[]),
        ])
        self.assertNotRegex(json.dumps(pages), "test-unit|source_id|Later|12-21")

    def test_empty_future_sparse_and_invalid_queries(self):
        self.note("Earlier", "2023-12-31")
        self.note("Today", "02-29")
        self.note("Later", "03-01", "2025-01-01")
        empty = stories(self.rows, date(2023, 12, 31))
        self.assertIsNone(empty["through"])
        self.assertEqual(empty["stories"], [])
        self.assertEqual(stories(self.rows, date(2024, 2, 28))["stories"], [])
        result = stories(self.rows, date(2024, 2, 29))
        self.assertEqual(result["through"], "2024-02-29")
        self.assertEqual(result["record_count"], 1)
        story, = result["stories"]
        self.assertEqual(story["topics"], ["Today"])
        self.assertEqual(story["kind"], "first_page")
        self.assertNotRegex(json.dumps(result), "Earlier|Later|test-unit")
        for options in ({"limit": 0}, {"limit": 11}, {"language": "xx"}):
            with self.assertRaises(ValueError):
                stories(self.rows, **options)
        with self.assertRaises(ValueError):
            select(Period.parse("2024-Q1"), self.rows, today=date(2025, 1, 1))

    def test_streak_and_leader_use_distinct_calendar_days(self):
        self.note("Burst", *(["02-28"] * 6))
        self.note("Travel", "02-28", "02-29", "03-01")
        self.note("Later", "03-03", "03-04", "03-05")
        result = by_kind(self.rows)
        self.assertEqual(result["first_page"]["evidence"], dict(day="2024-02-28", primary_topics=2))
        self.assertEqual(result["first_page"]["topics"], ["Burst"])
        self.assertEqual(result["streak"]["evidence"], dict(start="2024-02-28", end="2024-03-01", days=3))
        self.assertEqual(result["interest"]["topics"], ["Later"])
        self.assertEqual(result["interest"]["evidence"], dict(active_days=3, total_days=6))

    def test_player_calendar_and_books_use_verified_distinct_dates_and_rank(self):
        self.note("Writing", "02-29", "02-29", "12-20", also=("Reading",))
        self.note("Reading", "04-01")
        self.note("Later", "12-21")
        for name in ("A", "B", "C"):
            self.note(name, "03-01")
        result = stories(self.rows, date(2024, 12, 20))
        self.assertEqual(result["calendar_days"], ["2024-02-29", "2024-03-01", "2024-04-01", "2024-12-20"])
        self.assertEqual(result["leaders"][:2], [
            dict(topic="Reading", active_days=3, record_count=4),
            dict(topic="Writing", active_days=2, record_count=3),
        ])
        self.assertEqual(len(result["leaders"]), 4)
        self.assertNotIn("Later", json.dumps(result))
        self.assertNotIn("discovery", result)
        self.assertEqual(stories(self.rows), stories(self.rows * 2))
        with self.assertRaises(ValueError):
            stories(self.rows + [dict(self.rows[0], date="2024-01-01")])

    def test_discovery_needs_an_earlier_baseline_and_repetition(self):
        self.note("Old", "01-01", "01-02", "01-03")
        self.note("Once", "01-04")
        self.assertNotIn("discovery", by_kind(self.rows))
        self.note("Previous", "2022-06-01", also=["Old"])
        self.assertNotIn("discovery", by_kind(self.rows))
        self.note("Once", "03-05")
        found = by_kind(self.rows)["discovery"]
        self.assertEqual(found["topics"], ["Once"])
        self.assertEqual(found["evidence"], dict(first_day="2024-01-04", active_days=2))
        self.assertNotIn("Previous", json.dumps(stories(self.rows)))

    def test_gap_counts_blank_days_and_memory_uses_different_dates(self):
        self.note("Art", "01-01", "01-31")
        self.assertNotIn("return", by_kind(self.rows))
        self.note("Music", "01-01", "02-01")
        self.assertEqual(by_kind(self.rows)["return"]["evidence"]["blank_days"], 30)
        self.note("Garden", "01-01", "12-31")
        result = by_kind(self.rows)
        self.assertEqual(result["return"]["evidence"]["blank_days"], 364)
        self.assertNotIn("memory", result)
        self.note("Travel", "02-29", "06-01", "11-29")
        memory = by_kind(self.rows)["memory"]
        self.assertEqual(memory["topics"], ["Travel"])
        self.assertEqual(memory["evidence"], dict(start="2024-02-29", end="2024-11-29", elapsed_days=274))

    def test_companions_busiest_day_and_map_count_distinct_paths(self):
        self.note("Art", "03-01", "03-01", "03-02", also=["Art", "Books", "Books"])
        self.assertNotIn("companions", by_kind(self.rows))
        self.assertNotIn("busiest_day", by_kind(self.rows))
        self.note("Art", "03-03")
        self.note("Books", "03-03")
        self.note("Travel", "03-02")
        result = by_kind(self.rows)
        pair = result["companions"]
        self.assertEqual(pair["topics"], ["Art", "Books"])
        self.assertEqual(pair["evidence"], dict(shared_days=3, active_days=[3, 3]))
        self.assertEqual(result["busiest_day"]["evidence"], dict(day="2024-03-02", topic_count=3))
        self.assertEqual(result["topic_map"]["evidence"], dict(topic_count=3, root_count=3, shared_days=3))

    def test_deep_dive_counts_repeated_child_branches(self):
        self.note("Books/Travel/Asia", "02-01", "02-02")
        self.note("Books/Travel/Europe", "02-02", "02-02")
        self.note("Books/Travel/Africa", "02-02")
        self.assertNotIn("deep_dive", by_kind(self.rows))
        self.note("Books/Travel/Europe", "02-03")
        dive = by_kind(self.rows)["deep_dive"]
        self.assertEqual(dive["topics"], ["Books/Travel"])
        self.assertEqual(dive["evidence"], dict(repeated_children=2, active_days=3))
        player = by_kind(self.rows, player=True)["deep_dive"]
        self.assertEqual(player["evidence"]["children"], ["Asia", "Europe"])

    def test_rank_swap_requires_two_present_leaders_no_tie_or_skipped_month(self):
        self.note("A", "01-01", "01-02", "01-03")
        self.note("B", "01-03", "02-01", "02-02")
        self.assertNotIn("reversal", by_kind(self.rows))
        self.note("A", "02-01")
        swap = by_kind(self.rows)["reversal"]
        self.assertEqual(swap["topics"], ["A", "B"])
        self.assertEqual(swap["evidence"], dict(start="2024-01", end="2024-02", before=[3, 1], after=[1, 2]))
        self.note("A", "02-02")
        self.assertNotIn("reversal", by_kind(self.rows))
        self.note("B", "04-01", "04-02")
        self.note("A", "04-01")
        self.assertNotIn("reversal", by_kind([r for r in self.rows if r["date"][5:7] != "02"]))

    def test_season_needs_a_majority_across_multiple_months(self):
        self.note("Cooking", "01-01", "01-02", "01-03")
        self.assertNotIn("season", by_kind(self.rows))
        self.note("Cooking", "02-01")
        self.assertEqual(by_kind(self.rows)["season"]["evidence"], dict(month="2024-01", month_days=3, active_days=4))
        self.note("Cooking", "02-02", "02-03")
        self.assertNotIn("season", by_kind(self.rows))

    def test_rich_year_is_curated_stable_and_translatable(self):
        self.note("Past", "2023-01-01")
        self.note("Books/Art", "01-01", "01-02", "01-03", "01-04", "01-05", "02-01", "02-02", "03-05", "12-31")
        self.note("Books/Travel", "01-01", "01-02", "02-01", "02-02", "02-03", "02-04", "02-05", "02-06", "02-07")
        self.note("Ideas", "01-01", "03-02", "05-02", "10-30")
        self.note("Languages", "01-01", "09-27")
        self.note("Cooking", "06-01", "06-02", "06-03", "06-04", "06-05", "06-06", "08-05")
        result = stories(self.rows)
        self.assertEqual(result, stories(reversed(self.rows)))
        kinds = [s["kind"] for s in result["stories"]]
        self.assertTrue(7 <= len(kinds) <= 10)
        self.assertEqual(len(set(kinds)), len(kinds))
        self.assertEqual(kinds[0], "first_page")
        self.assertIn("reversal", kinds)
        self.assertIn("return", kinds)
        self.assertIn("memory", kinds)
        short = stories(self.rows, limit=3)
        self.assertEqual(len(short["stories"]), 3)
        self.assertEqual(short["record_count"], result["record_count"])
        english = stories(self.rows, language="en")
        for ko, en in zip(result["stories"], english["stories"], strict=True):
            self.assertEqual(ko, dict(en, title=ko["title"], text=ko["text"]))
            self.assertNotEqual(ko["text"], en["text"])
            self.assertRegex(ko["title"], "[가-힣]")
            self.assertNotRegex(en["title"], "[가-힣]")
