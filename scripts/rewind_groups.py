"""Local group preferences and projections of already verified Rewind records."""

from collections import Counter, defaultdict
from hashlib import sha256
import json
import re
import unicodedata

import hierarchical_classifier as hc
from document_utils import validate_category_name
import rewind_stats


class Conflict(ValueError):
    """The editor was opened against an earlier configuration or visibility scope."""


def empty():
    return dict(revision=0, groups=[], rules=[], aliases=[])


def _require(condition):
    if not condition:
        raise ValueError("Invalid Rewind group setting.")


def _name(value):
    _require(isinstance(value, str))
    name = unicodedata.normalize("NFC", value.strip())
    _require(0 < len(name) <= 60 and "/" not in name and name.casefold() not in {"ungrouped", "미분류"})
    _require(not any(unicodedata.category(c) in {"Cc", "Cf", "Cs"} for c in name))
    return name


def validate(config):
    """Validate both the on-disk format and any proposed replacement."""
    _require(isinstance(config, dict) and config.keys() == empty().keys())
    _require(type(config["revision"]) is int and config["revision"] >= 0)
    groups = config["groups"]
    _require(isinstance(groups, list) and len(groups) <= 100)
    ids, names = set(), set()
    for group in groups:
        _require(isinstance(group, dict) and group.keys() == {"id", "name", "shape", "color"})
        key = group["id"]
        _require(isinstance(key, str) and re.fullmatch(r"g[a-z0-9]{1,32}", key) and key not in ids)
        ids.add(key)
        name = group["name"] = _name(group["name"])
        _require(name.casefold() not in names)
        names.add(name.casefold())
        for field in ("color", "shape"):
            _require(type(group[field]) is int and 0 <= group[field] < 12)

    for section, field in (("rules", "group"), ("aliases", "name")):
        seen = set()
        _require(isinstance(config[section], list))
        for entry in config[section]:
            _require(isinstance(entry, dict) and entry.keys() == {"path", field})
            path = entry["path"]
            _require(isinstance(path, list) and 1 <= len(path) <= hc.CATEGORY_LEVELS)
            for part in path:
                _require(isinstance(part, str))
                validate_category_name(part)
            _require(tuple(path) not in seen)
            seen.add(tuple(path))
            if section == "aliases":
                _require(len(path) <= 2)
                entry["name"] = _name(entry["name"])
            else:
                _require(isinstance(entry["group"], str) and (not entry["group"] or entry["group"] in ids))
    return config


def _digest(data):
    return sha256(json.dumps(data, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def _editor(rows, policy):
    counts = Counter(row["topic"] for row in rows)
    items = [dict(category=key.split("/"), count=n) for key, n in sorted(counts.items())]
    paths = set()
    for row in items:
        path = tuple(row["category"])
        for n in range(min(2, len(path)), len(path) + 1):
            paths.add(path[:n])
    return items, paths, _digest([policy, counts])


def preferences(config, rows, policy):
    items, paths, scope = _editor(rows, policy)
    visible = dict(config, rows=items, scope=scope)
    for section in ("rules", "aliases"):
        visible[section] = [entry for entry in config[section] if tuple(entry["path"]) in paths]
    return visible


def replace(current, body, rows, policy):
    _require(isinstance(body, dict) and body.keys() == empty().keys() | {"scope"})
    _, paths, scope = _editor(rows, policy)
    if body["scope"] != scope or body["revision"] != current["revision"]:
        raise Conflict
    updated = validate({key: body[key] for key in empty()})
    ids = {group["id"] for group in updated["groups"]}
    for section in ("rules", "aliases"):
        _require(all(tuple(entry["path"]) in paths for entry in updated[section]))
        # An edit cannot reveal or silently reset rules for temporarily excluded topics.
        updated[section] = updated[section] + [
            entry for entry in current[section] if tuple(entry["path"]) not in paths
            and (not entry.get("group") or entry["group"] in ids)
        ]
    updated["revision"] += 1
    return updated


class Projection:
    """Map primary paths once, before counting distinct dates or choosing stories."""

    def __init__(self, config, language):
        self.groups = {g["id"]: g for g in config["groups"]}
        self.names = {g["id"]: g["name"] for g in config["groups"]}
        self.names[""] = "미분류" if language == "ko" else "Ungrouped"
        self.rules = {tuple(r["path"]): r["group"] for r in config["rules"]}
        self.aliases = {tuple(r["path"]): r["name"] for r in config["aliases"]}
        self.default = "group" if self.groups else "topic"

    def owner(self, path):
        for n in range(len(path), 0, -1):
            if path[:n] in self.rules:
                return self.rules[path[:n]]
        return ""

    def project(self, rows, view, group=None, project=None):
        _require(view in ("topic", "project", "group"))
        _require(group is None or (view != "group" and group in self.names))
        _require(project is None or (view == "topic" and re.fullmatch("[0-9a-f]{64}", project)))
        if view == "topic" and group is None and project is None:
            return rows

        # Never merge separate projects just because their presentation names collide.
        paths = {tuple(row["topic"].split("/")) for row in rows}
        projects = {path[:2] for path in paths}
        titles = {p: self.aliases.get(p, "/".join(p)) for p in projects}
        duplicates = Counter(t.casefold() for t in titles.values())
        roots = {p[0].casefold() for p in projects if len(p) == 1}
        for p, title in titles.items():
            if duplicates[title.casefold()] > 1 or title.casefold() in roots:
                titles[p] = "/".join(p)
        keys = {p: _digest(p) for p in projects}
        mapped = {}
        for path in paths:
            gid = self.owner(path)
            if ((group is not None and gid != group)
                    or (project is not None and keys[path[:2]] != project)):
                continue
            title = titles[path[:2]]
            full = "/".join(path)
            label = {"group": self.names[gid], "project": title, "topic": full}[view]
            mapped[full] = dict(topic=label, topics=[label], group_id=gid, project_id=keys[path[:2]],
                                detail="/".join((title, *path[2:])))
        return [dict(row, **mapped[row["topic"]]) for row in rows if row["topic"] in mapped]

    def statistics(self, period, rows, *, today, depth, limit, view, group=None, project=None):
        view = self.default if view is None else view
        selected = self.project(rows, view, group, project)
        _require(1 <= depth <= hc.CATEGORY_LEVELS)
        stats = rewind_stats.summarize(period, selected, today=today, limit=limit,
                                       depth=depth if view == "topic" else hc.CATEGORY_LEVELS)
        if view != "topic":
            column = view + "_id"
            keys = {row["topic"]: row[column] for row in selected}
            highlights(stats["topics"], selected)
            for item in stats["topics"]:
                item[column] = keys[item["topic"]]
        return stats, dict(enabled=bool(self.groups), view=view, groups=list(self.groups.values()))

    def decorate_player(self, result):
        """Pack artwork for selected groups only. Local rules and project IDs stay private."""
        if not self.groups or not result.get("leaders"):
            return
        labels = {g["name"]: dict(name=g["name"], color=g["color"], shape=g["shape"])
                  for g in self.groups.values()}
        labels[self.names[""]] = dict(name="", color=10, shape=1)
        keys = {name: "group:" + gid for gid, name in self.names.items()}
        used = set()
        for entry in result["leaders"]:
            used.add(entry["topic"])
            entry["topic"] = keys[entry["topic"]]
        for story in result["stories"]:
            used.update(story["topics"])
            story["topics"] = [keys[t] for t in story["topics"]]
        result["grouped"] = True
        result["topic_labels"] = {keys[t]: labels[t] for t in sorted(used)}
        result["book_pages"] = {keys[t]: pages for t, pages in result["book_pages"].items()}


def highlights(leaders, rows):
    """Pick the most sustained verified subtopic, breaking ties by volume then path."""
    days = defaultdict(set)
    counts = Counter()
    for row in rows:
        if "detail" in row:
            key = row["topic"], row["detail"]
            days[key].add(row["date"])
            counts[key] += 1
    best = {}
    for key in counts:
        label, detail = key
        rank = (-len(days[key]), -counts[key], detail.casefold(), detail)
        if label not in best or rank < best[label]:
            best[label] = rank
    for item in leaders:
        if item["topic"] in best:
            active, count, _, detail = best[item["topic"]]
            item["representative"] = dict(topic=detail, active_days=-active, record_count=-count)
