"""Group statistics must not change the source taxonomy or count secondary matches twice."""

from datetime import date
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from rewind_groups import Projection, empty, validate
from rewind_stats import Period


def entry(day, i, path):
    return dict(source_id=str(i), date="2024-03-" + day, topic=path, topics=[path, "Other/Match"])


class RewindGroupTests(unittest.TestCase):
    def setUp(self):
        self.config = dict(empty(), groups=[dict(id="ga", name="A", color=0, shape=1),
                                            dict(id="gb", name="B", color=1, shape=2)],
                           rules=[dict(path=["Work", "Project"], group="ga"),
                                  dict(path=["Work", "Project", "Reading"], group="gb"),
                                  dict(path=["Work", "Project", "Reading", "Series"], group="")],
                           aliases=[dict(path=["Work", "Project"], name="Demo")])
        self.rows = [entry("01", 1, "Work/Project/Code"), entry("01", 2, "Work/Project/Build"),
                     entry("02", 3, "Work/Project/Reading"), entry("03", 4, "Work/Project/Reading/Series"),
                     entry("04", 5, "Work/Project/Code")]
        self.year = Period.parse("2024")

    def stats(self, view, **kwargs):
        projection = Projection(validate(self.config), "en")
        return projection.statistics(self.year, self.rows, today=self.year.end, depth=1,
                                     limit=None, view=view, **kwargs)[0]

    def test_nested_membership_daily_counts_and_drilldown(self):
        groups = self.stats(None)["topics"]
        self.assertEqual([(t["topic"], t["record_count"], t["active_days"]) for t in groups],
                         [("A", 3, 2), ("B", 1, 1), ("Ungrouped", 1, 1)])
        self.assertEqual(groups[0]["representative"], dict(topic="Demo/Code", active_days=2, record_count=2))
        project = self.stats("project", group="ga")["topics"][0]
        self.assertEqual(project["topic"], "Demo")
        self.assertEqual(self.stats("topic", group="ga", project=project["project_id"])["record_count"], 3)
        self.assertEqual(self.stats("project", group="")["record_count"], 1)
        self.assertEqual(self.stats("topic")["topic_count"], 2)
        self.assertEqual(self.rows[0]["topic"], "Work/Project/Code")

    def test_duplicate_display_names_do_not_merge_projects(self):
        self.rows += [entry("06", 6, "Work/Next"), entry("07", 7, "Demo")]
        self.config["aliases"].append(dict(path=["Work", "Next"], name="Demo"))
        projects = self.stats("project")["topics"]
        self.assertEqual({t["topic"] for t in projects}, {"Work/Project", "Work/Next", "Demo"})
        self.assertEqual(len({t["project_id"] for t in projects}), 3)

    def test_representative_prefers_more_active_dates_before_volume(self):
        self.rows += [entry("01", n, "Work/Project/Build") for n in range(10, 40)]
        self.assertEqual(self.stats("group")["topics"][0]["representative"]["topic"], "Demo/Code")
        self.rows.append(entry("02", 40, "Work/Project/Build"))
        self.assertEqual(self.stats("group")["topics"][0]["representative"]["topic"], "Demo/Build")
