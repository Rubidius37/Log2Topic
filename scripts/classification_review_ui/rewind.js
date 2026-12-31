"use strict";

Object.assign(translations.en, {
  statistics: "Dashboard", heatmap:"Heatmap", cards:"Cards", list:"List", display:"Topic view",
  byPrimary:"Primary records", byDays:"Active days", area:"Tile size", mapHeading:"Topics",
  mapHint:"Select a topic to filter activity. Each record has one primary topic.",
  dayHint:"Days count separately for each topic. Select a tile to see its activity.", scope: "Topic scope", interval: "Period", prevPeriod: "Previous period",
  nextPeriod: "Next period", month: "Month", quarter: "Quarter", year: "Year", records: "Records",
  days: "Active days", topics: "Topics", streak: "Longest streak", trend: "Activity", measure: "Chart measure",
  ranking: "Topic ranking", rankHint: "Ranked by active days. Select a topic to chart it. Shares use primary topics.",
  depth: "Group by topic level", level: "Level {n}", fullPath: "Full paths", close: "Close", go: "View",
  pick: "Choose a period", save: "Save scope", choose: "Choose topics", start: "What would you like to look back on?",
  optIn: "Choose the topics to include in your statistics and year-end stories. Your selection stays in this workspace.",
  scopeNote: "Selecting a parent includes all its descendants. Excluded topics, files and records stay excluded. Clear and save to turn statistics off.",
  searchTopics: "Find a topic", noTopics: "No matching topics", loadingStats: "Loading statistics…",
  empty: "No eligible records in this period. Try another date or check your topic scope.",
  failed: "Could not verify the records. Check Rewind settings and update local documents in Classification Review.",
  retry: "Retry", dayUnit: "days", recordUnit: "records", peak: "Most active", through: "Through",
  replay: "Read again", noStories: "No eligible stories for this year. Check your topic scope.",
  allTopics: "All topics", more: "Show all {n} topics", less: "Show fewer", loadingStory: "Finding your stories…",
  activityHint: "Select a month to view its days.", share: "Share", noData: "No records",
  scopeFailed: "Could not load or save the selection. Close and retry.", chartTitle: "Activity by period",
});
Object.assign(translations.ko, {
  statistics: "대시보드", heatmap:"히트맵", cards:"한눈에", list:"목록", display:"주제 보기",
  byPrimary:"대표 기록 수 기준", byDays:"활동일 기준", area:"면적 기준", mapHeading:"주제",
  mapHint:"대표 주제별 기록 비중입니다. 주제를 선택하면 기록 흐름이 바뀝니다.",
  dayHint:"여러 주제에 기록한 날은 주제별로 셉니다. 주제를 선택하면 기록 흐름이 바뀝니다.", scope: "집계 주제 설정", interval: "조회 기간", prevPeriod: "이전 기간", nextPeriod: "다음 기간",
  month: "월간", quarter: "분기", year: "연간", records: "기록 수", days: "활동일", topics: "주제 수",
  streak: "최장 연속 기록", trend: "기록 흐름", measure: "그래프 지표", ranking: "주제 순위",
  rankHint: "활동일 순으로 정렬했습니다. 주제를 누르면 기록 흐름이 바뀝니다. 비중은 대표 주제 기준입니다.",
  depth: "주제 묶음 단계", level: "{n}단계까지", fullPath: "전체 경로", close: "닫기", go: "조회",
  pick: "기간 선택", save: "적용하기", choose: "주제 선택하기", start: "어떤 기록을 돌아볼까요?",
  optIn: "통계와 연말 결산에 담을 주제를 선택하세요. 선택한 범위는 이 작업공간에만 저장됩니다.",
  scopeNote: "상위 주제를 선택하면 하위 주제도 포함됩니다. 제외한 주제·파일·기록은 계속 제외됩니다. 모두 해제한 뒤 적용하면 통계를 끌 수 있습니다.",
  searchTopics: "주제 검색", noTopics: "일치하는 주제가 없습니다.", loadingStats: "통계를 불러오는 중입니다.",
  empty: "이 기간에는 집계할 기록이 없습니다. 다른 기간을 선택하거나 집계 주제를 확인하세요.",
  failed: "기록을 확인할 수 없습니다. Rewind 설정을 확인하고 분류 검토에서 로컬 문서를 갱신하세요.",
  retry: "다시 시도", dayUnit: "일", recordUnit: "건", peak: "가장 활발한 시기", through: "집계 기준일",
  replay: "다시 보기", noStories: "선택한 해에 집계할 이야기가 없습니다. 집계 주제를 확인하세요.",
  allTopics: "전체 주제", more: "주제 {n}개 모두 보기", less: "접기", loadingStory: "한 해의 이야기를 찾는 중입니다.",
  activityHint: "월을 선택하면 일별 기록을 볼 수 있습니다.", share: "비중", noData: "기록 없음",
  scopeFailed: "설정을 불러오거나 저장하지 못했습니다. 창을 닫고 다시 시도하세요.", chartTitle: "기간별 활동",
});

async function startRewind() {
  const el = id => document.getElementById(id);
  const ko = uiLanguage === "ko";
  const pad = n => String(n).padStart(2, "0");
  const num = n => n.toLocaleString(uiLanguage);
  const unit = (n, key) => num(n) + (ko ? "" : " ") + (!ko && n === 1 ? t(key).slice(0, -1) : t(key));
  const months = Array.from({length: 12}, (_, i) => ko ? (i + 1) + "월" :
    new Intl.DateTimeFormat("en", {month: "long"}).format(new Date(2020, i, 1)));
  function node(tag, name, value) {
    const result = document.createElement(tag);
    if (name) result.className = name;
    if (value != null) result.textContent = value;
    return result;
  }
  function post(path, data) {
    return fetchJson("/api/rewind/" + path, {
      method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(data),
    });
  }
  function dateText(key) {
    const [year, month, day] = key.split("-");
    if (!month) return ko ? year + "년" : year;
    if (month[0] === "Q") return ko ? year + "년 " + month[1] + "분기" : month + " " + year;
    return ko ? year + "년 " + Number(month) + "월" + (day ? " " + Number(day) + "일" : "") :
      months[Number(month) - 1] + (day ? " " + Number(day) + "," : "") + " " + year;
  }

  let today, period, data, selected = null, expanded = false, serial = 0;
  let interval = "month";
  function label(year, month) {
    const y = String(year).padStart(4, "0");
    return interval === "month" ? y + "-" + pad(month) :
      interval === "quarter" ? y + "-Q" + Math.ceil(month / 3) : y;
  }
  function anchor() {
    const part = period.split("-")[1];
    if (part?.startsWith("Q")) return 3 * Number(part[1]);
    return Number(part || 12);
  }
  function move(amount) {
    const stride = {month: 1, quarter: 3, year: 12}[interval];
    const index = Number(period.slice(0, 4)) * 12 + anchor() - 1 + stride * amount;
    return label(Math.floor(index / 12), index % 12 + 1);
  }
  function current() {
    return label(Number(today.slice(0, 4)), Number(today.slice(5, 7)));
  }
  function controls() {
    el("periodLabel").textContent = dateText(period);
    el("periodLabel").title = t("pick");
    el("prevPeriod").disabled = move(-1).startsWith("0000");
    el("nextPeriod").disabled = period >= current();
    document.querySelectorAll("[data-interval]").forEach(b => {
      b.setAttribute("aria-pressed", b.dataset.interval === interval);
    });
  }

  function renderChart() {
    const key = el("measure").value;
    const series = (selected || data)[key];
    const entries = Object.entries(series);
    const daily = data.interval === "day";
    const max = Math.max(...Object.values(series));
    const scale = Math.max(1, max);
    const measure = key === "counts" ? "recordUnit" : "dayUnit";
    const chart = el("chart");
    chart.replaceChildren();
    el("clearTopic").hidden = !selected;
    el("clearTopic").textContent = selected ? selected.topic + "  ×" : "";
    el("clearTopic").title = t("allTopics");
    grouping.selection(selected);
    const graph = node("div", "plot");
    const step = scale <= 4 ? 1 : Math.ceil(scale / 4);
    const top = step * Math.min(4, scale);
    for (let i = 0; i <= top; i += step) {
      const line = node("div", "grid-line", num(i));
      line.style.bottom = (100 * i / top) + "%";
      graph.append(line);
    }
    const peak = entries.find(([_, v]) => v === max);
    const caption = el("chartNote");
    const note = max ? t("peak") + " · " + dateText(peak[0]) + " · " + unit(max, measure) : t("noData");
    caption.textContent = note;
    const bars = node("div", "bars");
    bars.setAttribute("role", "group");
    bars.setAttribute("aria-label", t("chartTitle"));
    entries.forEach(([bucket, value], i) => {
      const bar = node(daily ? "div" : "button", "bucket");
      if (value === null) bar.classList.add("future");
      const fill = node("span", "fill" + (value === max && max ? " peak" : ""));
      fill.style.height = (100 * (value || 0) / top) + "%";
      if (value !== null) {
        const detail = dateText(bucket) + " · " + unit(value, measure);
        bar.setAttribute("aria-label", detail);
        bar.title = detail;
        if (daily) {
          bar.tabIndex = 0;
          bar.setAttribute("role", "img");
        } else {
          bar.onclick = () => { interval = "month"; load(bucket); };
        }
        ["mouseenter", "focus", "touchstart"].forEach(event => bar.addEventListener(event, () => {
          caption.textContent = detail;
        }));
        ["mouseleave", "blur"].forEach(event => bar.addEventListener(event, () => {
          caption.textContent = note;
        }));
      } else if (!daily) bar.disabled = true;
      bar.append(fill);
      const n = Number(bucket.slice(-2));
      if (!daily || n === 1 || n % 5 === 0) {
        const tick = daily ? String(n) : ko ? n + "월" : months[n - 1].slice(0, 3);
        bar.append(node("span", "tick", tick));
      }
      bars.append(bar);
    });
    graph.append(bars);
    chart.append(graph);
    if (selected) el("trend").dataset.filtered = "true";
    else delete el("trend").dataset.filtered;
  }

  function rank() {
    const rows = el("topicRows");
    if (board.render(data,selected)) {
      rows.replaceChildren();
      return;
    }
    rows.replaceChildren();
    const list = expanded ? data.topics : data.topics.slice(0, 6);
    list.forEach((item, index) => {
      const b = node("button", "topic-row");
      b.type = "button";
      b.setAttribute("aria-pressed", selected === item);
      const parts = board.parts(item);
      const path = node("span", "topic-path");
      const name = node("strong", null, parts.pop());
      board.decorate(name, item);
      path.append(name);
      if (parts.length) path.append(node("small", null, parts.join(" / ")));
      board.representative(path, item);
      const track = node("span", "track");
      const fill = node("span");
      fill.style.width = 100 * item.active_days / data.active_days + "%";
      track.append(fill);
      b.append(node("span", "position", pad(index + 1)), path, track,
        node("strong", "days", unit(item.active_days, "dayUnit")),
        node("span", "records", unit(item.record_count, "recordUnit")),
        node("span", "share", t("share") + " " + item.share_pct + "%"));
      b.onclick = () => {
        selected = selected === item ? null : item;
        rows.querySelectorAll("button").forEach((button, i) => button.setAttribute("aria-pressed", data.topics[i] === selected));
        renderChart();
        el("trend").scrollIntoView({block: "nearest"});
      };
      rows.append(b);
    });
    el("moreTopics").hidden = data.topics.length <= 6;
    el("moreTopics").textContent = expanded ? t("less") : t("more", {n: num(data.topic_count)});
    grouping.labels(data.topic_count, true);
  }

  const grouping = createGrouping({$:el, node, ko, unit, post, reload: () => load()});
  const board = createTopicBoard({el, node, unit, ko, grouping, onSelect(item) {
    selected = selected === item ? null : item;
    renderChart();
    board.highlight(selected);
    el("trend").scrollIntoView({block:"nearest"});
  }});

  const openStory = createRewindPlayer({el, ko, refresh: year => load(year),
    request: async (year, signal) => {
      const response = await fetch("/api/rewind/play", {
        method:"POST", signal,
        headers: {"Content-Type":"application/json", "X-Log2Topic-Token": csrfToken},
        body:JSON.stringify({year, language:uiLanguage, auto_language:languageAutomatic && !languageOverride()})
      });
      if (!response.ok) {
        const error = new Error();
        error.code = (await response.json()).code;
        throw error;
      }
      return response.status === 204 ? null : response.blob();
    }});

  async function load(requested) {
    const ticket = ++serial;
    const message = el("statsMessage");
    selected = null;
    for (const id of ["topicMap","mapRows","topicRows","chart","chartNote","clearTopic",
                      "totalRecords","totalDays","totalTopics","streakDays"]) el(id).replaceChildren();
    board.clear();
    expanded = false;
    if (requested) {
      period = requested;
      interval = period.length === 4 ? "year" : period.includes("-Q") ? "quarter" : "month";
    }
    if (today) controls();
    message.textContent = t("loadingStats");
    message.hidden = false;
    ["metrics", "trend", "ranking", "welcome", "edition", "group-bar"].forEach(id => el(id).hidden = true);
    try {
      const params = new URLSearchParams({depth: el("depth").value});
      if (period) params.set("period", period);
      grouping.query(params);
      const result = await fetchJson("/api/rewind/stats?" + params);
      if (ticket !== serial) return;
      today = result.today;
      data = result.stats;
      period = data.period;
      controls();
      message.hidden = true;
      presentEdition(result.edition, ko, openStory);
      const url = new URL(location.href);
      url.searchParams.set("period",period);
      history.replaceState(null, "", url);
      if (!result.enabled) {
        el("welcome").hidden = false;
        return;
      }
      grouping.sync(result.grouping);
      el("metrics").hidden = false;
      el("totalRecords").textContent = num(data.record_count);
      el("totalDays").textContent = num(data.active_days);
      el("totalTopics").textContent = num(data.topic_count);
      el("streakDays").textContent = num(data.longest_streak);
      el("trend").hidden = false;
      renderChart();
      if (data.record_count) {
        el("ranking").hidden = false;
        rank();
      } else {
        message.textContent = t("empty");
        message.hidden = false;
      }
    } catch (error) {
      if (ticket !== serial) return;
      message.textContent = t("failed") + " ";
      const retry = node("button", "text-button", t("retry"));
      retry.onclick = grouping.reset;
      message.append(retry);
      message.hidden = false;
    }
  }

  let previous = [], boxes = [];
  function syncBoxes() {
    const chosen = new Set(boxes.filter(b => b.checked).map(b => b.value));
    const query = el("scopeQuery").value.trim().toLocaleLowerCase();
    boxes.forEach(box => {
      const parts = box.value.split("/");
      let inherited = false;
      while (parts.length > 1) {
        parts.pop();
        if (chosen.has(parts.join("/"))) inherited = true;
      }
      box.disabled = inherited;
      box.indeterminate = inherited;
      box.parentElement.hidden = !box.value.toLocaleLowerCase().includes(query);
    });
    el("scopeError").textContent = boxes.some(b => !b.parentElement.hidden) ? "" : t("noTopics");
  }

  async function chooseScope() {
    const list = el("scopeList");
    el("scopeError").textContent = "";
    el("scopeQuery").value = "";
    boxes = [];
    list.textContent = t("loadingStats");
    el("saveScope").disabled = true;
    el("scopeDialog").showModal();
    try {
      const scope = await fetchJson("/api/rewind/scope");
      previous = scope.include;
      list.replaceChildren();
      boxes = scope.choices.map(path => {
        const label = node("label");
        const box = node("input");
        box.type = "checkbox";
        box.value = path;
        box.checked = previous.includes(path);
        box.onchange = syncBoxes;
        label.append(box, node("span", null, path.split("/").join(" / ")));
        list.append(label);
        return box;
      });
      syncBoxes();
      el("saveScope").disabled = false;
    } catch {
      list.textContent = t("scopeFailed");
    }
  }

  el("scopeForm").onsubmit = async event => {
    event.preventDefault();
    el("saveScope").disabled = true;
    try {
      const include = boxes.filter(b => b.checked && !b.disabled).map(b => b.value);
      await post("scope", {previous, include});
      el("scopeDialog").close();
      await grouping.reset();
    } catch {
      el("scopeError").textContent = t("scopeFailed");
    } finally {
      el("saveScope").disabled = false;
    }
  };
  el("scopeQuery").oninput = syncBoxes;
  el("clearScope").onclick = () => {
    boxes.forEach(b => b.checked = false);
    syncBoxes();
  };
  el("scopeButton").onclick = el("choose").onclick = chooseScope;
  el("scopeButton").hidden = false;
  el("clearTopic").onclick = () => { selected = null; renderChart(); rank(); };
  el("moreTopics").onclick = () => { expanded = !expanded; rank(); };
  el("measure").onchange = renderChart;
  el("area").onchange = rank;
  for (const id of ["mapView","cardView","listView"]) {
    el(id).onclick = () => {board.view(id); rank();};
  }
  for (let n = 1; n <= 5; n++) {
    el("depth").add(new Option(n === 5 ? t("fullPath") : t("level", {n}), n));
  }
  el("depth").value = "5";
  el("depth").onchange = () => load();
  el("prevPeriod").onclick = () => { if (today) load(move(-1)); };
  el("nextPeriod").onclick = () => { if (today) load(move(1)); };
  document.querySelectorAll("[data-interval]").forEach(button => {
    button.onclick = () => {
      if (!today) return;
      const month = anchor();
      interval = button.dataset.interval;
      const target = label(Number(period.slice(0, 4)), month);
      load(target > current() ? current() : target);
    };
  });
  el("periodLabel").onclick = () => {
    if (!today) return;
    el("pickYear").value = Number(period.slice(0, 4));
    el("pickYear").max = Number(today.slice(0, 4));
    const part = el("pickPart");
    part.hidden = interval === "year";
    part.replaceChildren();
    if (interval === "month") months.forEach((month, i) => part.add(new Option(month, i + 1)));
    if (interval === "quarter") {
      for (let i = 1; i <= 4; i++) part.add(new Option(ko ? i + "분기" : "Q" + i, i * 3));
    }
    part.value = anchor();
    el("datePicker").showModal();
  };
  el("dateForm").onsubmit = event => {
    event.preventDefault();
    const target = label(Number(el("pickYear").value), Number(el("pickPart").value));
    el("datePicker").close();
    load(target > current() ? current() : target);
  };
  document.querySelectorAll("[data-close]").forEach(b => b.onclick = () => b.closest("dialog").close());
  el("statsNav").setAttribute("aria-current", "page");
  el("statsPage").hidden = false;
  document.title = "Log2Topic · " + t("statistics");
  const url = new URL(location.href);
  const initial = url.searchParams.get("period");
  // Restore only known display choices after changing language. Keep record names out of the URL.
  const view = url.searchParams.get("view");
  if (["mapView", "cardView", "listView"].includes(view)) board.view(view);
  url.searchParams.delete("view");
  for (const id of ["area", "depth", "measure"]) {
    const value = url.searchParams.get(id);
    if ([...el(id).options].some(o => o.value === value)) el(id).value = value;
    url.searchParams.delete(id);
  }
  history.replaceState(null, "", url);
  if (/^(?!0000)[0-9]{4}(-(0[1-9]|1[0-2]|Q[1-4]))?$/.test(initial)) {
    interval = initial.length === 4 ? "year" : initial.includes("-Q") ? "quarter" : "month";
    period = initial;
  }
  await load();

  // A tab left open over midnight must pick up the server's new opening date.
  const checkDate = () => {
    if (!document.hidden && today && !document.querySelector("dialog[open]")) {
      const now = new Date();
      if (today !== [now.getFullYear(), pad(now.getMonth() + 1), pad(now.getDate())].join("-")) load();
    }
  };
  setInterval(checkDate, 60000);
  document.addEventListener("visibilitychange", checkDate);
}

initializeApp();
