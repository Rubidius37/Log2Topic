"""Calendar statistics over already verified, policy-filtered Rewind rows."""

from calendar import monthrange
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date
import re


@dataclass(frozen=True)
class Period:
    label: str
    months: tuple[str, ...]

    @classmethod
    def parse(cls, label):
        match = re.fullmatch(r"([0-9]{4})(?:-(0[1-9]|1[0-2])|-Q([1-4]))?", label)
        if not match or match[1] == "0000":
            raise ValueError("Use YYYY-MM, YYYY-Q1 through YYYY-Q4, or YYYY.")
        year, month, quarter = match.groups()
        if month:
            return cls(label, (label,))
        start = 3 * (int(quarter) - 1) + 1 if quarter else 1
        length = 3 if quarter else 12
        return cls(label, tuple(f"{year}-{i:02d}" for i in range(start, start + length)))

    @property
    def end(self):
        last = self.months[-1]
        days = monthrange(int(last[:4]), int(last[-2:]))[1]
        return date(int(last[:4]), int(last[-2:]), days)

    @property
    def buckets(self):
        if len(self.months) != 1:
            return self.months
        return tuple(f"{self.label}-{i:02d}" for i in range(1, self.end.day + 1))


def _series(values, buckets, cutoff):
    """Distinguish elapsed periods with no records from future periods."""
    return {key: values[key] if key <= cutoff else None for key in buckets}


@dataclass
class _Activity:
    counts: Counter = field(default_factory=Counter)
    days: set = field(default_factory=set)
    primary: Counter = field(default_factory=Counter)

    def add(self, day, bucket):
        self.counts[bucket] += 1
        self.days.add(day)

    def summary(self, buckets, cutoff):
        previous = None
        run = longest = 0
        day_counts = Counter()
        for day in sorted(self.days):
            current = date.fromisoformat(day)
            run = run + 1 if previous and (current - previous).days == 1 else 1
            longest = max(longest, run)
            previous = current
            day_counts[day[:len(cutoff)]] += 1

        return dict(record_count=self.counts.total(), active_days=len(self.days),
                    first_day=min(self.days, default=None), last_day=max(self.days, default=None),
                    longest_streak=longest, counts=_series(self.counts, buckets, cutoff),
                    active_day_counts=_series(day_counts, buckets, cutoff))


def summarize(period, rows, *, today, depth=5, limit=None):
    """Count each source once overall, once per distinct path, and once for share.

    Group before counting. Sibling topics on one entry may collapse to the same
    ancestor. Secondary matches contribute to activity, never to primary share.
    """
    if not 1 <= depth <= 5 or (limit is not None and limit < 1):
        raise ValueError("Check depth and limit.")
    buckets = period.buckets
    through = min(today, period.end).isoformat()
    daily = len(period.months) == 1
    cutoff = through if daily else through[:7]
    overall = _Activity()
    activity = defaultdict(_Activity)
    seen = {}

    def group(path):
        return "/".join(path.split("/")[:depth])

    for row in rows:
        day = row["date"]
        if day[:7] not in period.months or day > through:
            continue
        sid = row["source_id"]
        owner = row["topic"]
        topics = frozenset(row["topics"])
        if owner not in topics:
            raise ValueError("Missing primary topic.")
        if sid in seen:
            if seen[sid] != (day, owner, topics):
                raise ValueError("Conflicting source records.")
            continue
        seen[sid] = day, owner, topics
        bucket = day if daily else day[:7]
        overall.add(day, bucket)
        activity[group(owner)].primary[bucket] += 1
        for topic in {group(t) for t in topics}:
            activity[topic].add(day, bucket)

    def rank(topic):
        stats = activity[topic]
        return -len(stats.days), -stats.counts.total(), topic.casefold(), topic

    topics = []
    for name in sorted(activity, key=rank)[:limit]:
        stats = activity[name]
        primary_count = stats.primary.total()
        topics.append(dict(topic=name, primary_count=primary_count,
                           primary_counts=_series(stats.primary, buckets, cutoff),
                           share_pct=round(100 * primary_count / len(seen), 2),
                           **stats.summary(buckets, cutoff)))
    return dict(period=period.label,
                through=through if through[:7] >= period.months[0] else None,
                interval="day" if daily else "month", depth=depth,
                **overall.summary(buckets, cutoff), topic_count=len(activity), topics=topics,
                truncated=len(topics) < len(activity))
