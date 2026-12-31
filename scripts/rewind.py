"""Manage local Rewind permissions, view statistics and open year-end stories."""

import argparse
from collections import defaultdict
from contextlib import contextmanager
from datetime import date
import json
import os
from pathlib import Path
import re
import sys

import hierarchical_classifier as hc
import rewind_groups
import rewind_stats
import rewind_stories
from atomic_io import atomic_write_json
from document_utils import is_prefix, resolve_ui_language, source_date_key, validate_category_name
from process_lock import LOCK_BUSY_EXIT_CODE, ProcessLockUnavailable, VaultProcessLock, get_vault_lock_path
from workspace_paths import resolve_workspace_dir, resolve_workspace_state_dir


SCRIPT_DIR = Path(__file__).resolve().parent
STALE = "Cannot verify the local index. Run a local update and retry."
BAD_POLICY = "Invalid Rewind policy. Check the local rewind.json file."
ID = re.compile(r"[0-9a-f]{8,64}")


class ScopeError(ValueError):
    pass


class EditionLocked(ScopeError):
    pass


def _local(path):
    # Refuse redirected state files, source files and intermediate directory links.
    if path.resolve() != path:
        raise ScopeError("Rewind cannot use redirected paths.")
    return path


def _topic(value):
    parts = tuple(part.strip() for part in value.split("/"))
    if len(parts) > hc.CATEGORY_LEVELS:
        raise ValueError
    for part in parts:
        validate_category_name(part)
    return parts


def _key(value):
    return tuple(hc.normalize_name(p) for p in _topic(value))


def _file(value):
    parts = value.replace("\\", "/").split("/")
    if len(parts) < 2 or parts[0] != "Daily_Logs" or not parts[-1].lower().endswith(".md"):
        raise ValueError
    for part in parts[1:]:
        validate_category_name(part)
    return "/".join(parts)


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError
        result[key] = value
    return result


def _read_policy(path):
    empty = dict(version=1, include=[], exclude=[], files=[], ids=[])
    try:
        raw = _local(path).read_text(encoding="utf-8")
    except FileNotFoundError:
        return empty
    try:
        data = json.loads(raw, object_pairs_hook=_unique)
        if (not isinstance(data, dict) or data.keys() != empty.keys()
                or type(data["version"]) is not int or data["version"] != 1):
            raise ValueError
        for key in ("include", "exclude", "files", "ids"):
            values = data[key]
            if not isinstance(values, list) or not all(isinstance(v, str) for v in values):
                raise ValueError
            for value in values:
                if key == "ids":
                    if not ID.fullmatch(value):
                        raise ValueError
                elif key == "files":
                    if _file(value) != value:
                        raise ValueError
                elif "/".join(_topic(value)) != value:
                    raise ValueError
    except ValueError:
        raise ScopeError(BAD_POLICY) from None
    return data


def _tree(vault):
    tree = hc.parse_rules_from_markdown(_local(vault / "Classification_Rules.md"))
    if tree.errors:
        raise ScopeError("Fix classification rule errors first.")
    return tree


def _index(state):
    try:
        raw = _local(state / hc.PRODUCTION_METADATA_FILE).read_text(encoding="utf-8")
        meta = json.loads(raw, object_pairs_hook=_unique)
        entries = meta["entries"]
        if (meta["schema_version"] != hc.METADATA_SCHEMA_VERSION
                or meta["output_dir"] != hc.PRODUCTION_OUTPUT_DIR
                or meta["review_dir"] != hc.PRODUCTION_REVIEW_DIR
                or not isinstance(entries, dict) or len(entries) != meta["stats"]["source_units"]
                or any(not ID.fullmatch(k) or not isinstance(v, dict) for k, v in entries.items())):
            raise ValueError
        return entries
    except (FileNotFoundError, TypeError, ValueError, KeyError):
        raise ScopeError(STALE) from None


def _edit(args, policy, vault, state):
    if args.action == "disable":
        policy["include"] = []
        return
    if args.topic is not None:
        parts = _topic(args.topic)
        if args.action != "remove":
            parts = _tree(vault).resolve_manual_path(parts)
            if not parts:
                raise ScopeError("Unknown topic. Use a full path from the classification rules.")
        value = "/".join(parts)
        for key in ("include", "exclude"):
            policy[key] = [p for p in policy[key] if _key(p) != _key(value)]
        if args.action != "remove":
            policy[args.action].append(value)
            policy[args.action].sort()
        return
    if args.id is not None:
        key, value = "ids", args.id.lower()
        if not ID.fullmatch(value) or (args.action == "exclude" and value not in _index(state)):
            raise ScopeError("Use an existing Source ID.")
    else:
        key, value = "files", _file(args.file)
        if args.action == "exclude" and not _local(vault / value).is_file():
            raise ScopeError("Use an existing Markdown file under Daily_Logs.")
    items = {item for item in policy[key] if os.path.normcase(item) != os.path.normcase(value)}
    if args.action != "remove":
        items.add(value)
    policy[key] = sorted(items)


def _check_file(vault, rel, records, tree, allowed):
    """Verify the original once per file, including the heading behind a manual override."""
    path = _local(vault / rel)
    _, units = hc.parse_markdown_into_units(path, tree)
    anchors = {hc.make_source_anchor(rel, u): u for u in units}
    result = []
    for sid, entry, day in records:
        unit = anchors.get(entry["source_anchor"])
        if (not unit or hc.source_unit_fingerprint(unit) != entry["source_fingerprint"]
                or list(unit.heading_path) != entry["source_heading_path"]):
            raise ScopeError(STALE)
        markers = [marker for _, marker in hc.unit_source_id_markers(unit)]
        if markers and markers != [sid]:
            raise ScopeError(STALE)
        current = hc.classify_unit(unit, tree, previous_entry=entry)
        if current["needs_review"] or not current["primary_path"]:
            if not unit.category_path and not current["primary_path"]:
                # The classifier can infer old headings from previous generated paths.
                # An inferred category alone cannot grant Rewind permission.
                continue
            raise ScopeError(STALE)
        paths = tuple(current["paths"])
        primary = current["primary_path"]
        if (entry["primary_category"] != list(primary)
                or [m["path"] for m in entry["matched_categories"]] != [list(p) for p in paths]):
            raise ScopeError(STALE)
        # A child refinement covers its parent. A divergent manual classification
        # must not bypass a restriction on the actual heading.
        origins = [p for p in (primary, unit.category_path)
                   if p and not any(is_prefix(p, path) for path in paths)]
        if not all(allowed(p) for p in (*paths, *origins)):
            continue
        owner = next((p for p in paths if is_prefix(primary, p)), primary)
        result.append(dict(source_id=sid, date=day, topic="/".join(owner),
                           topics=["/".join(p) for p in paths]))
    return result


@contextmanager
def _verified_records(vault, state, *, today, months=None):
    """Check the same policy before reading and after computing the result."""
    path = state / ".runtime" / "rewind.json"
    policy = _read_policy(path)
    if not policy["include"]:
        yield []
        return
    tree = _tree(vault)
    include = [_key(t) for t in policy["include"]]
    exclude = [_key(t) for t in policy["exclude"]]
    # If a blocked branch was renamed, a broader inclusion could now cover it.
    if any(not tree.resolve_manual_path(_topic(t)) for t in policy["exclude"]):
        raise ScopeError("An excluded topic is missing. Review Rewind settings before continuing.")
    blocked = set(policy["ids"])
    files = {os.path.normcase(p) for p in policy["files"]}
    index = _index(state)
    if not blocked.issubset(index) or any(not _local(vault / f).is_file() for f in policy["files"]):
        raise ScopeError("An excluded ID or file is missing. Review Rewind settings before continuing.")
    through = today.isoformat()

    def allowed(topic):
        key = tuple(hc.normalize_name(part) for part in topic)
        return (any(is_prefix(p, key) for p in include)
                and not any(is_prefix(p, key) for p in exclude))

    pending = defaultdict(list)
    rows = []
    try:
        for sid, entry in index.items():
            if sid in blocked or entry["needs_review"] is not False:
                continue
            rel = _file(entry["source_path"])
            day = source_date_key(rel)
            if day == "0000-00-00" or day > through or os.path.normcase(rel) in files:
                continue
            if months is not None and day[:7] not in months:
                continue
            paths = [tuple(m["path"]) for m in entry["matched_categories"]]
            if not paths or not all(paths):
                raise ScopeError(STALE)
            if all(allowed(p) for p in paths):
                pending[rel].append((sid, entry, day))
        for rel, records in pending.items():
            rows.extend(_check_file(vault, rel, records, tree, allowed))
    except (AttributeError, KeyError, TypeError, ValueError, OSError):
        raise ScopeError(STALE) from None
    yield rows
    if _read_policy(path) != policy:
        raise ScopeError("Rewind settings changed. Retry the command.")


def eligible_records(vault, state, *, today=None):
    """Return one metadata-only record per Source ID. Never read generated Markdown."""
    with _verified_records(vault, state, today=today or date.today()) as rows:
        return sorted(rows, key=lambda r: (r["date"], r["source_id"]))


def _groups(state):
    path = _local(state / ".runtime" / "rewind-groups.json")
    try:
        return rewind_groups.validate(json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_unique))
    except FileNotFoundError:
        return rewind_groups.empty()
    except (ValueError, TypeError, RecursionError):
        raise ScopeError("Cannot verify local Rewind groups.") from None


def dashboard_groups(vault, state, *, today):
    with _verified_records(vault, state, today=today) as rows:
        policy = _read_policy(state / ".runtime" / "rewind.json")
        return rewind_groups.preferences(_groups(state), rows, policy)


def save_dashboard_groups(vault, state, body, *, today):
    _local(Path(get_vault_lock_path(vault)))
    with VaultProcessLock(vault, "rewind-groups"):
        with _verified_records(vault, state, today=today) as rows:
            policy = _read_policy(state / ".runtime" / "rewind.json")
            updated = rewind_groups.replace(_groups(state), body, rows, policy)
        atomic_write_json(_local(state / ".runtime" / "rewind-groups.json"), updated)
    return dict(saved=True)


@contextmanager
def _projection(state, language):
    config = _groups(state)
    yield rewind_groups.Projection(config, language or resolve_ui_language())
    if _groups(state) != config:
        raise rewind_groups.Conflict("Rewind groups changed. Retry the command.")


def _statistics(vault, state, period, *, today, depth, limit=None, view=None, group=None, project=None, language=None):
    with _verified_records(vault, state, today=today, months=period.months) as rows:
        with _projection(state, language) as mapping:
            return mapping.statistics(period, rows, today=today, depth=depth, limit=limit,
                                      view=view, group=group, project=project)


def statistics(vault, state, period, *, today=None, depth=hc.CATEGORY_LEVELS, limit=None, view=None):
    stats, _ = _statistics(vault, state, period, today=today or date.today(), depth=depth, limit=limit, view=view)
    return stats


def _openings(state):
    """Persist only opening dates. Never keep excluded content in an archive."""
    path = _local(state / ".runtime" / "rewind-opened.json")
    try:
        data = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_unique)
        if not isinstance(data, dict):
            raise ValueError
        for year, opened in data.items():
            when = date.fromisoformat(opened)
            if (not re.fullmatch("[0-9]{4}", year) or not 1 <= int(year) <= when.year
                    or opened != when.isoformat() or when.month != 12 or when.day < 20):
                raise ValueError
        return data
    except FileNotFoundError:
        return {}
    except (TypeError, ValueError):
        raise ScopeError("Cannot verify Rewind opening dates.") from None


def edition_state(state, year, *, today=None):
    today = today or date.today()
    opened = _openings(state)
    release = date(max(int(year), today.year), 12, 20)
    replay = year in opened and opened[year] <= today.isoformat()
    return dict(year=year, status="opened" if replay else "ready" if today >= release else "locked",
                available_on=None if replay else release.isoformat(),
                through=f"{year}-12-20",
                days_left=0 if replay else max(0, (release - today).days),
                opened_years=sorted((y for y, d in opened.items() if d <= today.isoformat()), reverse=True))


def dashboard_stats(vault, state, period, *, today, depth, view=None, group=None, project=None, language=None):
    stats, grouping = _statistics(vault, state, period, today=today, depth=depth, view=view,
                                  group=group, project=project, language=language)
    enabled = bool(_read_policy(state / ".runtime" / "rewind.json")["include"])
    try:
        edition = edition_state(state, period.label[:4], today=today)
    except (ScopeError, OSError):
        # A broken opening history must fail closed without taking statistics offline.
        edition = dict(year=period.label[:4], status="unavailable", opened_years=[])
    return dict(stats=stats, enabled=enabled, today=today.isoformat(), edition=edition, grouping=grouping)


def stories(vault, state, period, *, today=None, limit=10, language=None, player=False):
    today = today or date.today()
    if len(period.months) != 12:
        raise ScopeError("Use a calendar year (YYYY).")
    edition = edition_state(state, period.label, today=today)
    if edition["status"] == "locked":
        raise EditionLocked(f"Rewind is sealed until {edition['available_on']}.")
    language = language or resolve_ui_language()

    def select():
        # Discovery uses earlier topics. Later years must never influence a replay.
        cutoff = date(int(period.label), 12, 20)
        with _verified_records(vault, state, today=cutoff) as rows:
            with _projection(state, language) as mapping:
                selected = mapping.project(rows, mapping.default)
                result = rewind_stories.select(period, selected, today=cutoff, limit=limit,
                                               language=language, player=player)
                if player:
                    mapping.decorate_player(result)
                return result

    if edition["status"] == "opened":
        return select()
    _local(Path(get_vault_lock_path(vault)))
    with VaultProcessLock(vault, "rewind-open"):
        result = select()
        opened = _openings(state)
        if result["stories"] and period.label not in opened:
            opened[period.label] = today.isoformat()
            atomic_write_json(_local(state / ".runtime" / "rewind-opened.json"), opened)
        return result


def dashboard_scope(vault, state):
    """List choices only when explicitly requested. Existing exclusions always win."""
    policy = _read_policy(state / ".runtime" / "rewind.json")
    blocked = [_key(t) for t in policy["exclude"]]
    paths = sorted(_tree(vault).nodes, key=lambda p: tuple(s.casefold() for s in p))
    return dict(include=policy["include"], choices=[
        "/".join(p) for p in paths if not any(is_prefix(b, _key("/".join(p))) for b in blocked)
    ])


def save_dashboard_scope(vault, state, include, previous):
    if not isinstance(include, list) or not all(isinstance(t, str) for t in include):
        raise ValueError
    _local(Path(get_vault_lock_path(vault)))
    with VaultProcessLock(vault, "rewind-policy"):
        path = state / ".runtime" / "rewind.json"
        policy = _read_policy(path)
        scope = dashboard_scope(vault, state)
        if previous != policy["include"] or not set(include).issubset(scope["choices"]):
            raise ScopeError("Rewind settings changed. Retry the command.")
        policy["include"] = sorted(set(include))
        if policy["include"] != previous:
            atomic_write_json(_local(path), policy)
        return dict(enabled=bool(include))


def _parse(argv):
    parser = argparse.ArgumentParser(prog="log2topic.py rewind", description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    sub.add_parser("status", help="Show this workspace's local inclusion and exclusion rules.")
    preview = sub.add_parser("preview", help="Count eligible journal units without generating a report.")
    preview.add_argument("--entries", action="store_true", help="Also show dates, topics and Source IDs.")
    stats = sub.add_parser("stats", help="Show local topic statistics for a month, quarter or year.")
    stats.add_argument("--period", required=True, help="YYYY-MM, YYYY-Q1 through YYYY-Q4, or YYYY.")
    stats.add_argument("--depth", type=int, choices=range(1, hc.CATEGORY_LEVELS + 1),
                       default=hc.CATEGORY_LEVELS, help="Group paths by their first N levels.")
    stats.add_argument("--limit", type=int, help="Show only the top N topics by active days.")
    stats.add_argument("--view", choices=("topic", "project", "group"),
                       help="Show topics, primary projects, or groups. Defaults to groups when configured.")
    stories = sub.add_parser("stories", help="First open December 20–31. Stories cover January 1 through December 20.")
    stories.add_argument("--period", required=True, metavar="YYYY", help="Calendar year.")
    stories.add_argument("--limit", type=int, choices=range(1, 11), default=10,
                         help="Maximum number of stories. Sparse years may yield fewer.")
    stories.add_argument("--language", choices=("ko", "en"), help="Override the configured or system language.")
    sub.add_parser("disable", help="Clear all inclusions while retaining exclusions.")
    for action, help_text in (("include", "Include a topic and its descendants."),
                              ("exclude", "Exclude a topic subtree, journal file or Source ID."),
                              ("remove", "Remove a specific rule. Parent rules still apply.")):
        target = sub.add_parser(action, help=help_text).add_mutually_exclusive_group(required=True)
        target.add_argument("--topic", help="Full topic path, for example Projects/Alpha.")
        if action != "include":
            target.add_argument("--file", help="Workspace-relative Daily_Logs/...md path.")
            target.add_argument("--id", help="Source ID of one unit.")
    args = parser.parse_args(argv)
    if args.action in ("stats", "stories"):
        command = stats if args.action == "stats" else stories
        try:
            args.period = rewind_stats.Period.parse(args.period)
        except ValueError as exc:
            command.error(str(exc))
        if args.action == "stories" and len(args.period.months) != 12:
            stories.error("Use a calendar year (YYYY).")
        if args.limit is not None and args.limit < 1:
            stats.error("--limit must be positive.")
    return args


def main(argv=None):
    args = _parse(argv)
    try:
        vault = Path(resolve_workspace_dir(SCRIPT_DIR)).resolve()
        state = Path(resolve_workspace_state_dir(SCRIPT_DIR, vault))
        path = state / ".runtime" / "rewind.json"
        if not _local(vault / "Classification_Rules.md").is_file():
            raise ScopeError("Choose a Log2Topic workspace with classification rules.")
        if args.action == "preview":
            rows = eligible_records(vault, state)
            result = dict(eligible=len(rows))
            if args.entries:
                result["entries"] = rows
        elif args.action == "stats":
            result = statistics(vault, state, args.period, depth=args.depth, limit=args.limit, view=args.view)
        elif args.action == "stories":
            result = stories(vault, state, args.period, limit=args.limit, language=args.language)
        elif args.action == "status":
            result = _read_policy(path)
        else:
            _local(Path(get_vault_lock_path(vault)))
            with VaultProcessLock(vault, "rewind-policy"):
                policy = _read_policy(path)
                before = policy.copy()
                _edit(args, policy, vault, state)
                changed = policy != before
                if changed:
                    atomic_write_json(_local(path), policy)
                result = dict(changed=changed, enabled=bool(policy["include"]))
    except ProcessLockUnavailable:
        print("Workspace busy. Retry Rewind later.", file=sys.stderr)
        return LOCK_BUSY_EXIT_CODE
    except ScopeError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    except (ValueError, OSError, RuntimeError):
        print("Cannot verify Rewind settings or target. Check the local workspace.", file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=not (sys.stdout.encoding or "").lower().startswith("utf")))
    return 0
