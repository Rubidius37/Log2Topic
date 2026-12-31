"use strict";

/* Keep group edits separate from source categories and the Rewind inclusion policy. */
function createGrouping({$, node, ko, unit, post, reload}) {
  const t = (korean, english) => ko ? korean : english;
  const {identity, tone, mark} = createProjectMarks();
  const modes = {group:t("그룹별", "Groups"), project:t("프로젝트별", "Projects"), topic:t("주제별", "Topics")};
  const ungrouped = () => t("미분류", "Ungrouped");
  const project = path => path.slice(0, 2);
  const title = path => path.join("/");
  const key = path => JSON.stringify(path);
  function groupId(path, rules) {
    for (let n = path.length; n > 0; n--) {
      const ref = key(path.slice(0,n));
      if (rules.has(ref)) return rules.get(ref);
    }
    return "";
  }
  function el(tag, cls, text, parent) {
    const item = node(tag, cls, text);
    parent.append(item);
    return item;
  }

  let view, group = null, focus = null, groups = [];
  function choose(next, selectedGroup = null, selectedProject = null) {
    view = next;
    group = selectedGroup;
    focus = selectedProject;
    return reload();
  }
  function query(params) {
    if (view) params.set("view", view);
    if (group) params.set("group", group.id); // An empty id is the ungrouped bucket.
    if (focus) params.set("project", focus.id);
  }
  function trail() {
    const crumbs = $("group-trail");
    crumbs.replaceChildren();
    crumbs.hidden = !group && !focus;
    function link(label, click) {
      el("button", "", label, crumbs).onclick = click;
      el("span", "", "›", crumbs);
    }
    if (group) link(t("모든 그룹", "All groups"), () => choose("group"));
    if (focus) link(group ? group.name : t("모든 프로젝트", "All projects"), () => choose("project", group));
    if (!crumbs.hidden) el("strong", "", (focus || group).name, crumbs);
  }
  function sync(config) {
    $("group-bar").hidden = !config;
    if (!config) return;
    view = config.view;
    groups = config.groups;
    if (group?.id) group.name = groups.find(g => g.id === group.id)?.name || group.name;
    $("group-switch").setAttribute("aria-label", t("묶어 보기", "Group by"));
    for (const [name, text] of Object.entries(modes)) {
      const b = $("by-" + name);
      b.textContent = text;
      b.setAttribute("aria-pressed", String(view === name));
      b.onclick = () => name === "group" && !groups.length ? openEditor() : choose(name);
    }
    $("group-label").textContent = t("그룹 관리", "Manage groups");
    $("manage-groups").onclick = openEditor;
    $("depth").hidden = view !== "topic";
    $("metrics").querySelector('[data-i18n="topics"]').textContent = view === "topic"
      ? t("주제 수", "Topics") : view === "group" ? t("그룹 수", "Groups") : t("프로젝트 수", "Projects");
    trail();
  }
  function selection(item) {
    const b = $("drill-down");
    b.hidden = true;
    if (!item) return;
    if (view === "group" && item.group_id != null) {
      b.textContent = t("프로젝트 보기", "View projects") + " →";
      b.onclick = () => choose("project", {id:item.group_id, name:item.topic});
    } else if (view === "project" && item.project_id) {
      b.textContent = t("주제 보기", "View topics") + " →";
      b.onclick = () => choose("topic", group, {id:item.project_id, name:item.topic});
    } else return;
    b.hidden = false;
  }
  function decorate(item) {
    if (view === "group") return groups.find(g => g.id === item.group_id) || {color:10, shape:1};
    return identity(item.topic);
  }
  function labels(count, list, days) {
    if (!view || view === "topic") return;
    const noun = view === "group" ? t("그룹", "Groups") : t("프로젝트", "Projects");
    const rank = $("ranking");
    rank.querySelector("h2").textContent = noun + " · " + count;
    rank.querySelector(".caption").textContent = list
      ? t("활동일 순입니다. 항목을 선택하면 기록 흐름과 하위 분류를 볼 수 있습니다.",
          "Ranked by active days. Select an item to see activity and explore its contents.")
      : days ? t("여러 항목에 기록한 날은 각 항목에서 셉니다. 항목을 선택해 자세히 보세요.",
                 "Days count separately for each item. Select an item to explore.")
             : t("대표 주제를 기준으로 기록을 집계합니다. 항목을 선택해 자세히 보세요.",
                 "Each record counts once, by primary topic. Select an item to explore.");
    if (list && count > 6 && $("topicRows").childElementCount < count)
      $("moreTopics").textContent = t("전체 " + count + "개 보기", "Show all " + count);
  }

  async function openEditor() {
    const dialog = $("group-editor");
    dialog.replaceChildren();
    const loading = el("div", "ge-head", null, dialog);
    const status = el("p", "", t("그룹을 불러오는 중입니다.", "Loading groups…"), loading);
    status.id = "group-title";
    status.setAttribute("role", "status");
    el("button", "soft", t("닫기", "Close"), loading).onclick = () => dialog.close();
    dialog.showModal();
    try {
      const {revision, scope, groups, rules, aliases, rows} = await fetchJson("/api/rewind/groups");
      if (dialog.open && loading.isConnected) edit(dialog, {revision, scope, groups, rules, aliases}, rows);
    } catch {
      status.textContent = t("그룹을 불러오지 못했습니다. 닫고 다시 시도하세요.", "Could not load groups. Close and retry.");
    }
  }

  function edit(dialog, draft, rows) {
    dialog.replaceChildren();
    const paths = new Map();
    for (const { category, count } of rows) {
      for (let n = Math.min(2, category.length); n && n <= category.length; n++) {
        const path = category.slice(0, n);
        const k = key(path);
        if (!paths.has(k)) paths.set(k, { path, count: 0, children: [], direct: 0 });
        paths.get(k).count += count;
        if (category.length === n) paths.get(k).direct += count;
      }
    }
    const projects = [...paths.values()].filter(p => p.path.length <= 2)
      .sort((a, b) => b.count - a.count || title(a.path).localeCompare(title(b.path)));
    for (const item of paths.values()) {
      if (item.path.length > 2) paths.get(key(project(item.path))).children.push(item);
    }
    for (const p of projects) p.children.sort((a,b) => a.path.join("/").localeCompare(b.path.join("/")));
    const assigned = new Map(draft.rules.map(r => [key(r.path), r.group]));
    const labels = new Map(draft.aliases.map(a => [key(a.path), a.name]));
    const expanded = new Set();
    let drag, busy = false, active = null;
    const button = (parent, label, cls, onClick) => {
      const b = el("button", cls, label, parent);
      b.onclick = onClick;
      return b;
    };
    const header = el("div", "ge-head", null, dialog);
    const copy = el("div", "", null, header);
    el("h2", "", t("그룹 관리", "Manage groups"), copy).id = "group-title";
    el("p", "", t("프로젝트를 그룹으로 끌어 놓거나 목록에서 선택하세요. 이름을 눌러 표시 이름을 바꿀 수 있습니다.",
      "Drag projects onto groups or use the menus. Select a project name to change its display name."), copy);
    el("p", "", t("모든 기간의 대시보드와 연말 결산에 반영되며 원본 일지는 유지됩니다.",
      "Changes apply to all periods and Rewind. Source notes stay intact."), copy);
    const close = button(header, "×", "step", () => dialog.close());
    close.setAttribute("aria-label", t("닫기", "Close"));
    close.focus();
    const body = el("div", "ge-body", null, dialog);
    const left = el("div", "ge-groups", null, body);
    const right = el("div", "ge-projects", null, body);
    const bar = el("div", "ge-bar", null, right);
    const search = el("input", "", null, bar);
    search.type = "search";
    search.placeholder = t("프로젝트 또는 주제 검색", "Search projects or topics");
    search.setAttribute("aria-label", search.placeholder);
    const scope = el("select", "", null, bar);
    scope.setAttribute("aria-label", t("프로젝트 범위", "Project scope"));
    el("option", "", t("전체", "All"), scope).value = "all";
    el("option", "", ungrouped(), scope).value = "free";
    const list = el("div", "ge-list", null, right);
    const footer = el("div", "ge-footer", null, dialog);
    const status = el("p", "", "", footer);
    status.setAttribute("role", "status");
    button(footer, t("취소", "Cancel"), "", () => dialog.close());
    const save = button(footer, t("저장", "Save"), "solid", submit);
    dialog.oncancel = event => { if (busy) event.preventDefault(); };
    function set(path, id) {
      if (id === "-") assigned.delete(key(path));
      else assigned.set(key(path), id);
      status.textContent = "";
      renderList();
    }
    function drop(target, id) {
      target.ondragover = e => {
        if (drag) { e.preventDefault(); target.classList.add("over"); }
      };
      target.ondragleave = () => target.classList.remove("over");
      target.ondrop = e => {
        e.preventDefault();
        target.classList.remove("over");
        if (drag) set(drag, id);
        drag = null;
      };
    }
    function groupCard(g) {
      const card = el("div", "ge-group", null, left);
      tone(card, g);
      drop(card, g.id);
      const top = el("div", "ge-top", null, card);
      const badge = button(top, "", "ge-badge", () => {
        active = active === g ? null : g;
        renderGroups();
        left.querySelectorAll(".ge-badge")[draft.groups.indexOf(g)].focus();
      });
      mark(badge, g);
      badge.title = t("아이콘과 색상 변경", "Change symbol and color");
      badge.setAttribute("aria-label", badge.title + " · " + g.name);
      badge.setAttribute("aria-expanded", String(active === g));
      const name = el("input", "", null, top);
      name.setAttribute("aria-label", t("그룹 이름", "Group name"));
      name.value = g.name;
      name.maxLength = 60;
      name.oninput = () => {
        g.name = name.value;
        renderList();
        badge.setAttribute("aria-label", badge.title + " · " + g.name);
        remove.setAttribute("aria-label", remove.title + " · " + g.name);
      };
      const remove = button(top, "×", "ge-remove", () => {
        draft.groups = draft.groups.filter(item => item !== g);
        for (const [k, id] of assigned) if (id === g.id) assigned.set(k, "");
        render();
      });
      remove.title = t("그룹 삭제 · 연결된 항목은 미분류로 이동", "Delete group and ungroup its items");
      remove.setAttribute("aria-label", remove.title + " · " + g.name);
      if (active === g) {
        const palette = el("div", "ge-palette", null, card);
        for (const prop of ["color", "shape"]) {
          const choices = el("div", "", null, palette);
          for (let i = 0; i < 12; i++) {
            const option = button(choices, "", "ge-" + prop, () => {
              g[prop] = i;
              renderGroups();
              left.querySelectorAll(".ge-" + prop)[i].focus();
            });
            const choice = { ...g, [prop]: i };
            tone(option, choice);
            option.setAttribute("aria-pressed", String(g[prop] === i));
            option.setAttribute("aria-label", (prop === "color" ? t("색상", "Color") : t("아이콘", "Symbol")) + " " + (i + 1));
            if (prop === "shape") mark(option, choice);
          }
        }
      }
    }
    function renderGroups() {
      left.replaceChildren();
      const heading = el("div", "ge-bar", null, left);
      el("h3", "", t("내 그룹", "My groups") + " · " + draft.groups.length, heading);
      const add = button(heading, t("＋ 새 그룹", "+ New group"), "ge-add", () => {
        const bytes = crypto.getRandomValues(new Uint8Array(16));
        const id = "g" + Array.from(bytes, b => b.toString(16).padStart(2, "0")).join("");
        active = { id, name: "", ...identity(id) };
        draft.groups.push(active);
        render();
        left.querySelectorAll("input").item(draft.groups.length - 1).focus();
      });
      add.disabled = draft.groups.length >= 100;
      draft.groups.forEach(groupCard);
      const empty = el("div", "ge-drop", t("미분류로 이동", "Move to ungrouped"), left);
      drop(empty, "");
      if (!draft.groups.length) el("p", "", t("과제나 관심사처럼 함께 보고 싶은 프로젝트에 이름을 붙여 보세요.",
        "Create a group for a shared goal or area of interest."), left);
    }
    // Recommendations use only the visible hierarchy. Never inspect titles or write suggestions automatically.
    function suggestion(project) {
      const values = new Set([project, ...project.children].flatMap(item => item.path.map(p => p.toLowerCase())));
      const matches = draft.groups.filter(g => {
        const name = g.name.trim().toLowerCase();
        return name.length >= 2 && [...values].some(v => v === name || v.split(/[\s_-]/).includes(name));
      });
      return matches.length === 1 ? matches[0] : null;
    }
    function draw(item, parent, nested = false) {
      const { path, count, children } = item;
      const ref = key(path);
      const row = el("div", nested ? "ge-row nested" : "ge-row", null, parent);
      const handle = el("span", "ge-grip", "⠿", row);
      handle.title = t("그룹으로 끌어 놓기", "Drag to a group");
      row.draggable = true;
      row.ondragstart = e => {
        if (e.target !== row) return;
        drag = path;
        e.dataTransfer.setData("text/plain", "");
        e.dataTransfer.effectAllowed = "move";
      };
      row.ondragend = () => {
        drag = null;
        for (const card of left.querySelectorAll(".over")) card.classList.remove("over");
      };
      const box = el("div", "ge-name", null, row);
      const caption = nested ? path.slice(2).join(" › ") : title(path);
      if (!nested) {
        const alias = el("input", "", null, box);
        alias.placeholder = caption;
        alias.value = labels.get(ref) || "";
        alias.maxLength = 60;
        alias.title = alias.placeholder;
        alias.setAttribute("aria-label", t("표시 이름", "Display name") + " · " + caption);
        const source = el("small", "ge-source", caption, box);
        source.hidden = !alias.value;
        alias.oninput = () => {
          if (alias.value.trim()) labels.set(ref, alias.value.trim());
          else labels.delete(ref);
          source.hidden = !alias.value.trim();
        };
      } else {
        el("span", "", caption, box);
        el("small", "", unit(count, "recordUnit"), box);
      }
      const menu = el("select", "", null, row);
      menu.setAttribute("aria-label", t("그룹 선택", "Assign group") + " · " + title(path));
      const parentPath = path.slice(0, -1);
      const canInherit = nested || paths.has(key(parentPath));
      if (canInherit) {
        const parentId = groupId(parentPath, assigned);
        const inherited = draft.groups.find(g => g.id === parentId)?.name || ungrouped();
        el("option", "", t("상속", "Inherit") + " · " + inherited, menu).value = "-";
      }
      el("option", "", ungrouped(), menu).value = "";
      for (const g of draft.groups) el("option", "", g.name, menu).value = g.id;
      menu.value = assigned.get(ref) ?? (canInherit ? "-" : "");
      menu.title = menu.selectedOptions[0].textContent;
      menu.onchange = () => {
        set(path, menu.value);
        [...list.querySelectorAll("select")].find(s =>
          s.getAttribute("aria-label") === menu.getAttribute("aria-label"))?.focus({preventScroll:true});
      };
      if (nested) return;
      const hasRules = children.some(p => assigned.has(key(p.path)));
      if (children.length) {
        const b = button(box, unit(count, "recordUnit") + t(" · 하위 주제", " · Subtopics") +
          (hasRules ? t(" · 개별 설정", " · Overrides") : "") + (expanded.has(ref) ? " ▴" : " ▾"),
          "ge-expand", () => {
            if (expanded.has(ref)) expanded.delete(ref); else expanded.add(ref);
            renderList();
          });
        b.setAttribute("aria-expanded", String(expanded.has(ref)));
      }
      if (!children.length) el("small", "", unit(count, "recordUnit"), box);
      if (!assigned.has(ref) && !groupId(path, assigned)) {
        const pick = suggestion(item);
        if (pick) button(box, t("추천", "Suggested") + " · " + pick.name, "ge-suggest", () => set(path, pick.id));
      }
      if (expanded.has(ref)) {
        for (const p of children) draw(p, parent, true);
      }
    }
    function renderList() {
      const q = search.value.trim().toLowerCase();
      list.replaceChildren();
      for (const p of projects) {
        const ref = key(p.path);
        const below = [p, ...p.children];
        if (scope.value === "free" && !below.some(x => x.direct && !groupId(x.path, assigned))) continue;
        if (q && ![labels.get(ref), ...below.map(x => title(x.path))].some(name => name?.toLowerCase().includes(q))) continue;
        draw(p, list);
      }
      if (!list.children.length) el("p", "", t("해당하는 프로젝트가 없어요.", "No matching projects."), list);
    }
    function render() {
      renderGroups();
      renderList();
    }
    async function submit() {
      if (busy) return;
      const names = draft.groups.map(g => g.name.trim().normalize("NFC").toLowerCase());
      if (names.includes("") || new Set(names).size !== names.length) {
        status.textContent = t("각 그룹에 서로 다른 이름을 입력하세요.", "Give every group a unique name.");
        return;
      }
      if ([...names, ...labels.values()].some(name => /^(미분류|ungrouped)$|\//i.test(name))) {
        status.textContent = t("이름에 /를 쓰거나 미분류 또는 Ungrouped로 지정할 수 없습니다.",
          "Names cannot contain / or be Ungrouped or 미분류.");
        return;
      }
      busy = true;
      save.disabled = true;
      body.inert = true;
      footer.inert = true;
      close.disabled = true;
      try {
        draft.rules = [...assigned].map(([k, group]) => ({ path: JSON.parse(k), group }));
        draft.aliases = [...labels].map(([k, name]) => ({ path: JSON.parse(k), name }));
        draft.groups.forEach(g => { g.name = g.name.trim(); });
        await post("groups", draft);
        dialog.close();
        choose(draft.groups.length ? "group" : "topic");
      } catch (error) {
        status.textContent = error.code === "group_conflict"
          ? t("그룹이나 집계 범위가 변경되었습니다. 닫고 다시 여세요.", "Groups or scope changed. Close and reopen to refresh.")
          : t("그룹을 저장하지 못했어요. 이름과 연결을 확인하세요.", "Could not save. Check names and assignments.");
      } finally {
        busy = false;
        body.inert = footer.inert = save.disabled = close.disabled = false;
      }
    }
    search.oninput = scope.onchange = renderList;
    render();
  }

  $("group-editor").onclose = event => {
    if (!event.target.open) {
      event.target.oncancel = null;
      event.target.replaceChildren();
    }
  };
  return {query, sync, selection, decorate, labels, reset: () => choose()};
}
