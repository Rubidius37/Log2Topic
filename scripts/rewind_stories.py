"""Select an annual Rewind from verified topic paths and dates only."""

from collections import Counter, defaultdict
from datetime import date
from itertools import combinations

import rewind_groups
import rewind_stats


# Display order is independent of selection priority. Keep the opening first
# and finish with a wider view or a memory that spans the year.
_TITLES = {
    "first_page": ("올해의 첫 페이지", "The first page"),
    "discovery": ("새롭게 등장한 주제", "A new topic"),
    "interest": ("올해의 관심사", "A recurring interest"),
    "streak": ("기록이 이어진 날들", "An unbroken run"),
    "busiest_day": ("가장 분주했던 하루", "The busiest day"),
    "companions": ("올해의 단짝", "Frequent companions"),
    "deep_dive": ("깊이 파고든 주제", "A deeper dive"),
    "season": ("기록의 계절", "A season for one topic"),
    "reversal": ("순위가 뒤집힌 순간", "A change in the lead"),
    "return": ("오랜만에 다시 만난 주제", "A return after a break"),
    "topic_map": ("나의 지식 지도", "A map of your topics"),
    "memory": ("연초에서 연말로", "From the first quarter to the last"),
}


def _distance(start, end):
    return (date.fromisoformat(end) - date.fromisoformat(start)).days


def _when(value):
    year, month, *day = value.split("-")
    return f"{year}년 {int(month)}월" + (f" {int(day[0])}일" if day else "")


def _calendar(stats, daily, by_topic, primary, previous, add):
    grouped = stats.get("grouped")
    noun = "그룹" if grouped else "주제"
    first = stats["first_day"]
    opening = min(primary[first], key=lambda t: (t.casefold(), t))
    add("first_page", 100, [opening], dict(day=first, primary_topics=len(primary[first])),
        f"{_when(first)}, 한 해의 첫 기록일에 ‘{opening}’ 이야기를 썼습니다.",
        f"On {first}, your first day of writing, you recorded “{opening}”.")

    leader = stats["topics"][0]
    topic, count = leader["topic"], leader["active_days"]
    if count >= 2:
        add("interest", 10 + min(count, 15), [topic],
            dict(active_days=count, total_days=stats["active_days"]),
            f"기록을 남긴 {stats['active_days']}일 중 {count}일은 ‘{topic}’ 이야기를 썼습니다.",
            f"“{topic}” appeared on {count} of your {stats['active_days']} active days.")

    # Missing history cannot establish that a topic is new.
    if previous:
        # Prefer a second subject over repeating the opening immediately.
        for item in sorted(stats["topics"], key=lambda t: t["topic"] == opening):
            topic, count = item["topic"], item["active_days"]
            if topic not in previous and count >= 2:
                day = item["first_day"]
                add("discovery", 14 + min(count, 12), [topic], dict(first_day=day, active_days=count),
                    f"‘{topic}’ 이야기는 허용한 기록에서 {_when(day)}에 처음 등장했습니다. 한 해 동안 총 {count}일에 걸쳐 기록했습니다.",
                    f"“{topic}” first appeared in eligible notes on {day}. You wrote about it on {count} days.")
                break

    days = sorted(daily)
    length = stats["longest_streak"]
    if length >= 3:
        for start, end in zip(days, days[length - 1:]):
            if _distance(start, end) == length - 1:
                add("streak", 12 + min(length, 15), [], dict(start=start, end=end, days=length),
                    f"{_when(start)}부터 {_when(end)}까지 {length}일 연속 기록을 남겼습니다.",
                    f"You wrote every day for {length} days, from {start} to {end}.")
                break

    busiest = max(days, key=lambda d: len(daily[d]))
    count = len(daily[busiest])
    if count >= 3:
        add("busiest_day", 8 + min(count, 12), sorted(daily[busiest])[:3],
            dict(day=busiest, topic_count=count),
            f"{_when(busiest)} 하루에만 서로 다른 {noun} {count}개가 등장했습니다.",
            f"Your notes covered {count} different {'groups' if grouped else 'topics'} on {busiest} alone.")

    if len(by_topic) >= 3 and len(days) >= 2:
        count = len(by_topic)
        roots = len({t.split("/")[0] for t in by_topic})
        add("topic_map", 8 + min(roots + count // 3, 14), [],
            dict(topic_count=count, root_count=roots, shared_days=sum(len(v) > 1 for v in daily.values())),
            f"올해는 {count}개 그룹에 기록을 남겼습니다." if grouped else
            f"올해 기록은 상위 분류 {roots}개 아래 {count}개 주제에 걸쳐 있습니다.",
            f"Your notes covered {count} groups." if grouped else
            f"Your notes covered {count} topics across {roots} top-level categories.")


def _connections(daily, by_topic, add, player, grouped):
    # Each year fits in 366 bits. Avoid allocating two sets for every pair.
    bits = {day: 1 << i for i, day in enumerate(daily)}
    recurring = {}
    for topic in sorted(by_topic):
        days = by_topic[topic]
        if len(days) >= 3:
            recurring[topic] = sum(bits[d] for d in days)
    best = None
    for a, b in combinations(recurring, 2):
        shared = (recurring[a] & recurring[b]).bit_count()
        if shared < 3:
            continue
        # For equal overlap, prefer the pair with fewer days apart.
        strength = (shared, -(recurring[a] | recurring[b]).bit_count())
        if best is None or strength > best[0]:
            best = strength, a, b
    if best:
        (shared, _), a, b = best
        add("companions", 14 + min(shared, 14), [a, b],
            dict(shared_days=shared, active_days=[len(by_topic[a]), len(by_topic[b])]),
            f"‘{a}’, ‘{b}’. 두 {'그룹이' if grouped else '주제가'} 나란히 등장한 날은 {shared}일입니다.",
            f"“{a}” and “{b}” appeared together on {shared} different days.")

    branches = defaultdict(lambda: defaultdict(set))
    for topic, days in by_topic.items():
        parts = topic.split("/")
        for i in range(1, len(parts)):
            branches["/".join(parts[:i])][parts[i]].update(days)
    best = None
    for parent in sorted(branches):
        repeated = [days for days in branches[parent].values() if len(days) >= 2]
        if len(repeated) < 2:
            continue
        strength = (len(repeated), parent.count("/"), len(set.union(*repeated)))
        if best is None or strength > best[0]:
            best = strength, parent
    if best:
        (children, _, total), parent = best
        evidence = dict(repeated_children=children, active_days=total)
        if player:
            examples = sorted((key for key, dates in branches[parent].items() if len(dates) >= 2),
                              key=lambda key: (-len(branches[parent][key]), key.casefold(), key))
            evidence["children"] = examples[:4]
        add("deep_dive", 12 + min(children * 2, 14), [parent], evidence,
            f"‘{parent}’의 하위 주제 {children}개를 각각 이틀 이상 기록했습니다.",
            f"You wrote about {children} subtopics of “{parent}” on at least two days each.")


def _changes(stats, by_topic, add):
    gaps = []
    memories = []
    peaks = []
    for item in stats["topics"]:
        topic = item["topic"]
        days = sorted(by_topic[topic])
        for start, end in zip(days, days[1:]):
            gap = _distance(start, end) - 1
            if gap >= 30:
                gaps.append((gap, topic, start, end))
        if days[0][5:7] <= "03" and days[-1][5:7] >= "10":
            memories.append((_distance(days[0], days[-1]), topic, days[0], days[-1]))
        months = [(n, m) for m, n in item["active_day_counts"].items() if n]
        if len(months) >= 2:
            peak, month = max(months)
            if peak >= 3 and peak * 2 > len(days):
                peaks.append((peak * 2 - len(days), topic, month, peak, len(days)))

    if gaps:
        gap, topic, start, end = max(gaps, key=lambda x: x[0])
        add("return", 15 + min(gap // 10, 14), [topic], dict(start=start, end=end, blank_days=gap),
            f"{_when(start)} 이후 {gap}일간 뜸했던 ‘{topic}’ 이야기가 {_when(end)}에 돌아왔습니다.",
            f"After {start}, “{topic}” went unmentioned for {gap} days before returning on {end}.")
        # A single pair of dates should not tell the same story twice.
        memories = [m for m in memories if m[2:] != (start, end)]
        memories = [m for m in memories if m[1] != topic] or memories
    if memories:
        span, topic, start, end = max(memories, key=lambda x: x[0])
        add("memory", 13 + span // 30, [topic], dict(start=start, end=end, elapsed_days=span),
            f"{_when(start)}에 남긴 ‘{topic}’ 이야기, {span}일 뒤인 {_when(end)}에도 이어졌습니다.",
            f"You wrote about “{topic}” on {start} and again {span} days later on {end}.")
    if peaks:
        excess, topic, month, peak, total = max(peaks, key=lambda x: x[0])
        add("season", 10 + min(excess, 13), [topic], dict(month=month, month_days=peak, active_days=total),
            f"‘{topic}’ 이야기를 쓴 {total}일 중 {peak}일이 {_when(month)}에 몰렸습니다.",
            f"Of the {total} days you wrote about “{topic}”, {peak} fell in {month}.")


def _reversal(stats, add):
    # Compare unambiguous leaders in adjacent months. Both topics must have
    # appeared in both months, so absences and ties never manufacture a swap.
    counts = {t["topic"]: t["active_day_counts"] for t in stats["topics"]}
    leaders = {}
    for month in stats["counts"]:
        ranked = sorted(((series[month], t) for t, series in counts.items() if series[month]), reverse=True)
        if len(ranked) >= 2 and ranked[0][0] > ranked[1][0]:
            leaders[month] = ranked[0][1]

    months = list(stats["counts"])
    best = None
    for start, end in zip(months, months[1:]):
        a, b = leaders.get(start), leaders.get(end)
        if not a or not b or a == b or not counts[a][end] or not counts[b][start]:
            continue
        before = [counts[a][start], counts[b][start]]
        after = [counts[a][end], counts[b][end]]
        swing = before[0] - before[1] + after[1] - after[0]
        if best is None or swing > best[0]:
            best = swing, a, b, start, end, before, after
    if best:
        swing, a, b, start, end, before, after = best
        add("reversal", 20 + min(swing, 12), [a, b],
            dict(start=start, end=end, before=before, after=after),
            f"가장 자주 기록한 {'그룹이' if stats.get('grouped') else '주제가'} {_when(start)}의 ‘{a}’에서 {_when(end)}의 ‘{b}’로 바뀌었습니다.",
            f"“{a}” led by active days in {start}. In {end}, “{b}” took first place.")


def _select(candidates, limit):
    """Prefer strong evidence, then new subjects. One candidate per kind."""
    chosen = {}
    uses = Counter()
    def priority(kind):
        score, story = candidates[kind]
        subjects = story["topics"]
        # Average the penalty so a pair is not penalized twice for its size.
        repeats = sum(uses[t] for t in subjects) / max(1, len(subjects))
        return score - 5 * repeats, score

    while candidates and len(chosen) < limit:
        kind = max(candidates, key=priority)
        # Do not fill optional slots with weak or repetitive stories.
        if len(chosen) >= 7 and priority(kind)[0] < 13:
            break
        _, story = candidates.pop(kind)
        if kind != "first_page":
            uses.update(story["topics"])
        chosen[kind] = story
    return [chosen[k] for k in _TITLES if k in chosen]


def _contents(leaders, rows, daily):
    """Dated entries and same-day context from permitted metadata only."""
    books = {item["topic"]: Counter() for item in leaders}
    details = defaultdict(Counter)
    seen = set()
    for row in rows:
        if row["source_id"] not in seen:
            seen.add(row["source_id"])
            for topic in books.keys() & set(row["topics"]):
                books[topic][row["date"]] += 1
                if "detail" in row:
                    details[topic, row["date"]][row["detail"]] += 1
    result = {}
    for topic, counts in books.items():
        pages = []
        for day, count in sorted(counts.items()):
            others = daily[day] - {topic}
            # Never expose an unrelated branch as if it were a child topic.
            related = sorted((t for t in others if t.split("/")[0] == topic.split("/")[0]),
                             key=lambda t: (t.casefold(), t))
            subtopics = details.get((topic, day))
            if subtopics:
                related = sorted(subtopics, key=lambda t: (-subtopics[t], t.casefold(), t))
            pages.append(dict(start=day, records=count, alongside=related[:2]))
        result[topic] = pages
    return result


def select(period, rows, *, today, limit=10, language="ko", player=False):
    """Build a read-only annual selection. Only discovery uses earlier years."""
    if len(period.months) != 12 or not 1 <= limit <= 10 or language not in ("ko", "en"):
        raise ValueError("Check year, story limit and language.")
    daily = defaultdict(set)
    primary = defaultdict(set)
    previous = set()
    current = []
    through = min(today, period.end).isoformat()
    for row in rows:
        day = row["date"]
        if day > through:
            continue
        if day[:4] < period.label:
            previous.update(row["topics"])
            continue
        current.append(row)
        daily[day].update(row["topics"])
        primary[day].add(row["topic"])

    stats = rewind_stats.summarize(period, current, today=today)
    result = dict(period=period.label, through=stats["through"], record_count=stats["record_count"],
                  active_days=stats["active_days"], topic_count=stats["topic_count"], stories=[])
    if not current:
        return result
    grouped = "group_id" in current[0]
    if grouped:
        result["grouped"] = stats["grouped"] = True

    # Reuse the distinct dates and the exact ranking used by the dashboard.
    result["calendar_days"] = sorted(daily)
    result["leaders"] = [
        {key: item[key] for key in ("topic", "active_days", "record_count")}
        for item in stats["topics"][:4]
    ]
    rewind_groups.highlights(result["leaders"], current)
    if player:
        result["book_pages"] = _contents(result["leaders"], current, daily)

    by_topic = defaultdict(set)
    for day, topics in daily.items():
        for topic in topics:
            by_topic[topic].add(day)

    candidates = {}

    def add(kind, score, topics, evidence, ko, en):
        title = _TITLES[kind][language == "en"]
        if grouped:
            title = title.replace("주제", "그룹").replace("지식 지도", "그룹 지도").replace("topic", "group")
        story = dict(kind=kind, title=title, text=en if language == "en" else ko,
                     topics=topics, evidence=evidence)
        candidates[kind] = score, story

    _calendar(stats, daily, by_topic, primary, previous, add)
    _connections(daily, by_topic, add, player, grouped)
    _changes(stats, by_topic, add)
    _reversal(stats, add)
    result["stories"] = _select(candidates, limit)
    return result
