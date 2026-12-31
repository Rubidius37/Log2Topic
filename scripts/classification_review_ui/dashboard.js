"use strict";

let uiLanguage = "en";
let csrfToken = "";
const translations = {
  en: {
    pageTitle: "Log2Topic Classification Review", heading: "Classification Review", waiting: "waiting",
    readNote: "Note", categorize: "Categories", rendered: "Preview", location: "Source info",
    noBody: "This section contains only a heading.", noPaths: "No matching categories.",
    refresh: "Reload list", updateDocuments: "Update local documents",
    updating: "Reclassifying the latest logs and updating local documents…",
    reviewType: "Review type", all: "All", missingLevel1: "Missing Level 1",
    parentStop: "Stopped at parent", invalidManual: "Invalid manual path", reviewQueue: "Review queue",
    reviewSearch: "Search title or source path", emptyTitle: "Nothing to review",
    emptyBody: "No classification review items match this filter.", sourceSection: "Source section",
    sourceChanged: "Source changed. Select “Update local documents”.", categoryPaths: "Category paths", clear: "Clear",
    resetManual: "Reset manual", mergeAbove: "Merge into previous",
    addRuleTitle: "Add classification rule", useHeading: "Use heading",
    newRulePathPlaceholder: "Level 1 / Level 2 / Level 3",
    newRuleKeywordsPlaceholder: "Keywords (optional, comma-separated)",
    addRuleButton: "Add rule", addingRule: "Adding rule to Classification_Rules.md and rebuilding...",
    ruleAdded: "Classification rule added.",
    pathSearchLabel: "Path search", categorySearch: "Search category name", apply: "Apply selected categories",
    sourceError: "Check source", other: "Other review", noLevel1: "No matching top-level heading.",
    stoppedReason: "Could not determine a child category: {value}", unknownReason: "Unknown manual category: {value}",
    conflictReason: "Manual category ({manual}) conflicts with heading ({heading})",
    responseError: "Could not read the server response. ({status})", requestError: "Request failed. ({status})",
    loading: "Loading classification results.", untitled: "Untitled", noDate: "No date",
    noContent: "Could not load the source section.", selected: "Selected paths ({count})",
    saving: "Saving source categories and rebuilding hierarchical results.", applied: "Categories applied."
  },
  ko: {
    pageTitle: "Log2Topic 분류 검토", heading: "분류 검토", waiting: "검토 대기",
    readNote: "기록", categorize: "분류", rendered: "본문", location: "원본 위치",
    noBody: "제목만 있는 구간입니다.", noPaths: "일치하는 분류가 없습니다.",
    refresh: "목록 새로 고침", updateDocuments: "로컬 문서 갱신",
    updating: "최신 일지를 다시 분류하고 로컬 문서를 갱신하고 있습니다.",
    reviewType: "검토 유형", all: "전체", missingLevel1: "Level 1 없음",
    parentStop: "상위 분류 정지", invalidManual: "수동 경로 오류", reviewQueue: "검토 목록",
    reviewSearch: "제목 또는 원본 경로 검색", emptyTitle: "검토할 항목이 없습니다",
    emptyBody: "현재 필터에 해당하는 분류 검토 항목이 없습니다.", sourceSection: "원본 구간",
    sourceChanged: "원본이 변경되었습니다. ‘로컬 문서 갱신’을 눌러 주세요.", categoryPaths: "분류 경로", clear: "선택 해제",
    resetManual: "수동 분류 제거", mergeAbove: "윗 구간에 합치기",
    addRuleTitle: "새 분류 규칙 추가", useHeading: "Heading 가져오기",
    newRulePathPlaceholder: "Level 1 / Level 2 / Level 3",
    newRuleKeywordsPlaceholder: "매칭 키워드 (선택, 쉼표 구분)",
    addRuleButton: "규칙 추가", addingRule: "Classification_Rules.md에 규칙을 추가하고 다시 분류하는 중입니다...",
    ruleAdded: "새 분류 규칙을 추가했습니다.",
    pathSearchLabel: "경로 검색", categorySearch: "분류 이름 검색", apply: "선택한 분류 적용",
    sourceError: "원본 확인 필요", other: "기타 검토", noLevel1: "최상위 분류 제목을 찾지 못했습니다.",
    stoppedReason: "하위 분류를 결정하지 못했습니다: {value}", unknownReason: "분류 규칙에 없는 수동 경로입니다: {value}",
    conflictReason: "수동 분류({manual})가 현재 Heading({heading})과 충돌합니다",
    responseError: "서버 응답을 읽을 수 없습니다. ({status})", requestError: "요청에 실패했습니다. ({status})",
    loading: "분류 결과를 불러오는 중입니다.", untitled: "제목 없음", noDate: "날짜 없음",
    noContent: "원본 구간을 불러오지 못했습니다.", selected: "선택한 경로 {count}개",
    saving: "원본 분류를 저장하고 계층형 결과를 다시 생성하는 중입니다.", applied: "분류를 적용했습니다."
  },
};

function t(key, values = {}) {
  let value = translations[uiLanguage]?.[key] || translations.en[key] || key;
  Object.entries(values).forEach(([name, replacement]) => {
    value = value.replace(`{${name}}`, String(replacement));
  });
  return value;
}

function applyStaticTranslations() {
  document.documentElement.lang = uiLanguage;
  document.querySelectorAll("[data-i18n]").forEach((element) => {
    element.textContent = t(element.dataset.i18n);
  });
  document.querySelectorAll("[data-i18n-placeholder]").forEach((element) => {
    element.placeholder = t(element.dataset.i18nPlaceholder);
  });
  document.querySelectorAll("[data-i18n-aria]").forEach((element) => {
    element.setAttribute("aria-label", t(element.dataset.i18nAria));
  });
  document.title = t("pageTitle");
}

async function initializeLocale() {
  try {
    const response = await fetch("/api/locale");
    const payload = await response.json();
    uiLanguage = dashboardLanguage(payload);
    csrfToken = payload.csrf_token || "";
  } catch (_error) {
    uiLanguage = dashboardLanguage({});
  }
  const language = document.getElementById("language");
  language.textContent = uiLanguage === "ko" ? "EN" : "한글";
  language.setAttribute("aria-label", uiLanguage === "ko" ? "영어로 보기" : "Switch to Korean");
  language.onclick = () => {
    const url = new URL(location.href);
    url.searchParams.set("lang", uiLanguage === "ko" ? "en" : "ko");
    if (!document.getElementById("statsPage").hidden) {
      const view = document.querySelector('#display [aria-pressed="true"]');
      if (view) url.searchParams.set("view", view.id);
      for (const id of ["area", "depth", "measure"]) {
        url.searchParams.set(id, document.getElementById(id).value);
      }
    }
    location.href = url;
  };
  document.querySelectorAll(".mast a").forEach(a => a.href = localizedPath(a.pathname));
  applyStaticTranslations();
}

const dashboardSessionId = (() => {
  if (globalThis.crypto?.randomUUID) {
    return globalThis.crypto.randomUUID();
  }
  return `session_${Date.now()}_${Math.random().toString(36).slice(2)}`;
})();

let dashboardSessionOpen = false;
let dashboardSessionStream = null;

const state = {
  items: [],
  categories: [],
  selectedSourceId: null,
  selectedPaths: new Set(),
  filter: "all",
  reviewSearch: "",
  categorySearch: "",
  busy: false,
};

function kindLabels() {
  return {
    "missing-level-1": t("missingLevel1"), "parent-category": t("parentStop"),
    "invalid-manual": t("invalidManual"), "source-error": t("sourceError"), "other": t("other"),
  };
}

const elements = {};

function pathKey(path) {
  return JSON.stringify(path);
}

function isSameOrAncestorPath(ancestor, candidate) {
  return ancestor.length <= candidate.length
    && ancestor.every((value, index) => value === candidate[index]);
}

function selectedPathArrays() {
  return Array.from(state.selectedPaths).map((value) => JSON.parse(value));
}

function normalizeSelectedPaths(paths) {
  const unique = Array.from(
    new Map(paths.map((path) => [pathKey(path), path])).values()
  );
  return unique.filter(
    (path) => !unique.some(
      (other) => other.length > path.length && isSameOrAncestorPath(path, other)
    )
  );
}

function replaceSelectedPaths(paths) {
  state.selectedPaths = new Set(normalizeSelectedPaths(paths).map((path) => pathKey(path)));
}

function selectCategoryPath(path) {
  const remaining = selectedPathArrays().filter(
    (selected) => !isSameOrAncestorPath(selected, path)
      && !isSameOrAncestorPath(path, selected)
  );
  remaining.push(path);
  replaceSelectedPaths(remaining);
}

function clearCategoryBranch(path) {
  replaceSelectedPaths(
    selectedPathArrays().filter((selected) => !isSameOrAncestorPath(path, selected))
  );
}

function formatReviewReason(reason) {
  if (reason === "No recognized Level 1 Heading is active.") {
    return t("noLevel1");
  }
  if (reason.startsWith("Stopped at parent category:")) {
    return t("stoppedReason", { value: reason.split(":", 2)[1].trim() });
  }
  if (reason.startsWith("Unknown manual category:")) {
    return t("unknownReason", { value: reason.split(":", 2)[1].trim() });
  }
  const conflictMatch = /^Manual category \((.+)\) conflicts with heading category \((.+)\)$/.exec(reason);
  if (conflictMatch) {
    return t("conflictReason", { manual: conflictMatch[1], heading: conflictMatch[2] });
  }
  return reason;
}

function selectedItem() {
  return state.items.find((item) => item.source_id === state.selectedSourceId) || null;
}

function filteredItems() {
  const query = state.reviewSearch.trim().toLocaleLowerCase();
  return state.items.filter((item) => {
    if (state.filter !== "all" && item.review_kind !== state.filter) {
      return false;
    }
    if (!query) {
      return true;
    }
    const haystack = [
      item.source_heading,
      item.source_path,
      ...(item.source_heading_path || []),
    ].join(" ").toLocaleLowerCase();
    return haystack.includes(query);
  });
}

async function fetchJson(url, options) {
  const requestOptions = options ? { ...options } : {};
  const headers = { ...(requestOptions.headers || {}) };
  headers["X-Log2Topic-Language"] = uiLanguage;
  if (csrfToken) {
    headers["X-Log2Topic-Token"] = csrfToken;
  }
  requestOptions.headers = headers;
  const response = await fetch(url, requestOptions);
  let payload;
  try {
    payload = await response.json();
  } catch (_error) {
    payload = { message: t("responseError", { status: response.status }) };
  }
  if (!response.ok) {
    const error = new Error(payload.message || t("requestError", { status: response.status }));
    error.metadataStale = payload.metadata_stale;
    error.code = payload.code;
    error.details = payload.details;
    throw error;
  }
  return payload;
}

function openDashboardSession() {
  if (dashboardSessionStream) {
    return;
  }
  const stream = new EventSource(
    `/api/session/watch?session_id=${encodeURIComponent(dashboardSessionId)}`
  );
  dashboardSessionStream = stream;
  stream.addEventListener("open", () => {
    dashboardSessionOpen = true;
  });
  stream.addEventListener("error", () => {
    dashboardSessionOpen = false;
  });
}

function closeDashboardSession() {
  dashboardSessionOpen = false;
  if (dashboardSessionStream) {
    dashboardSessionStream.close();
    dashboardSessionStream = null;
  }
}

async function loadData(preserveSelection = true, successMessage = "") {
  setBusy(true, t("loading"));
  const previousId = preserveSelection ? state.selectedSourceId : null;
  try {
    const [reviewPayload, categoryPayload] = await Promise.all([
      fetchJson("/api/review-items"),
      fetchJson("/api/categories"),
    ]);
    state.items = reviewPayload.items || [];
    state.categories = categoryPayload.categories || [];
    if (previousId && state.items.some((item) => item.source_id === previousId)) {
      state.selectedSourceId = previousId;
    } else {
      const visible = filteredItems();
      state.selectedSourceId = visible.length ? visible[0].source_id : null;
    }
    syncSelectionFromItem();
    renderAll();
    setMessage(successMessage, successMessage ? "success" : "");
    return true;
  } catch (error) {
    state.items = [];
    state.selectedSourceId = null;
    renderAll();
    setMessage(error.message, "error");
    return false;
  } finally {
    setBusy(false);
  }
}

function syncSelectionFromItem() {
  const item = selectedItem();
  const availablePaths = new Set(
    state.categories
      .filter((category) => category.selectable)
      .map((category) => pathKey(category.path))
  );
  replaceSelectedPaths(
    item
      ? (item.current_categories || [])
          .filter((path) => availablePaths.has(pathKey(path)))
      : []
  );
  if (elements.newRulePath) {
    elements.newRulePath.value = item ? (item.source_heading_path || []).slice(0, 5).join(" / ") : "";
  }
  if (elements.newRuleKeywords) {
    elements.newRuleKeywords.value = "";
  }
}

function setBusy(value, message = "") {
  state.busy = value;
  elements.refreshButton.disabled = value;
  elements.clearSelectionButton.disabled = value;
  elements.updateButton.disabled = value;
  elements.queueToggle.disabled = value;
  const item = selectedItem();
  elements.applyButton.disabled = value || !item || state.selectedPaths.size === 0 || Boolean(item.metadata_stale);
  if (elements.resetManualButton) {
    elements.resetManualButton.disabled = value || !item || !item.has_manual_category || Boolean(item.metadata_stale);
  }
  if (elements.mergeAboveButton) {
    elements.mergeAboveButton.disabled = value || !item || !item.can_merge_above || Boolean(item.metadata_stale);
  }
  if (elements.addRuleButton) {
    elements.addRuleButton.disabled = value || !elements.newRulePath?.value.trim();
  }
  if (elements.fillHeadingRuleButton) {
    elements.fillHeadingRuleButton.disabled = value || !item;
  }
  elements.categoryList.querySelectorAll('input[type="checkbox"]').forEach((checkbox) => {
    checkbox.disabled = value || checkbox.dataset.selectable !== "true";
  });
  if (message) {
    setMessage(message, "");
  }
}

function setMessage(message, type) {
  elements.actionMessage.textContent = message || "";
  elements.actionMessage.className = "action-message";
  if (type) {
    elements.actionMessage.classList.add(type);
  }
}

function renderCounts() {
  const counts = {
    all: state.items.length,
    "missing-level-1": 0,
    "parent-category": 0,
    "invalid-manual": 0,
  };
  state.items.forEach((item) => {
    if (Object.prototype.hasOwnProperty.call(counts, item.review_kind)) {
      counts[item.review_kind] += 1;
    }
  });
  elements.reviewCount.textContent = String(counts.all);
  elements.queueTotal.textContent = String(counts.all);
  elements.countAll.textContent = String(counts.all);
  elements.countMissing.textContent = String(counts["missing-level-1"]);
  elements.countParent.textContent = String(counts["parent-category"]);
  elements.countInvalid.textContent = String(counts["invalid-manual"]);
}

function renderReviewList() {
  const visible = filteredItems();
  // Filtering a modal queue must not change the note being edited behind it.
  if (!elements.queueDialog.open && !visible.some(item => item.source_id === state.selectedSourceId)) {
    state.selectedSourceId = visible[0]?.source_id || null;
    syncSelectionFromItem();
  }
  elements.queueEmpty.hidden = visible.length > 0;
  elements.reviewList.replaceChildren();
  visible.forEach((item) => {
    const row = document.createElement("li");
    const button = document.createElement("button");
    button.type = "button";
    button.className = "review-item";
    if (item.source_id === state.selectedSourceId) {
      button.classList.add("active");
      button.setAttribute("aria-current", "true");
    }
    button.addEventListener("click", () => {
      if (state.busy) return;
      closeQueue(true);
      showPane(false);
      if (state.selectedSourceId !== item.source_id) {
        state.selectedSourceId = item.source_id;
        syncSelectionFromItem();
      }
      renderAll();
      if (!narrowQueue.matches) elements.reviewList.querySelector(".active")?.focus({ preventScroll: true });
      setMessage("", "");
    });

    const title = document.createElement("span");
    title.className = "review-item-title";
    title.textContent = item.source_heading || t("untitled");
    const meta = document.createElement("span");
    meta.className = "review-item-meta";
    meta.textContent = item.source_log === title.textContent ? "" : item.source_log || t("noDate");
    meta.hidden = !meta.textContent;
    button.title = `${title.textContent} · ${item.source_path}:${item.source_line}`;
    const kind = document.createElement("span");
    kind.className = "review-kind";
    const labels = kindLabels();
    kind.textContent = labels[item.review_kind] || labels.other;
    button.append(meta, kind, title);
    row.appendChild(button);
    elements.reviewList.appendChild(row);
  });
}

function renderSource(item) {
  const heading = item.source_heading || t("untitled");
  const parents = [...(item.source_heading_path || [])];
  if (parents.at(-1) === heading) parents.pop();
  elements.sourceBreadcrumb.textContent = parents.join("  ›  ");
  elements.sourceDate.textContent = item.source_log === heading ? "" : item.source_log || t("noDate");
  elements.sourceHeading.textContent = heading;
  elements.sourceLocation.textContent = `${item.source_path}:${item.source_line} · Source ID ${item.source_id}`;
  elements.sourceLocation.hidden = true;
  elements.locationToggle.setAttribute("aria-expanded", "false");
  elements.sourceContent.textContent = item.content || t("noContent");
  // Only omit an exact duplicate of the heading shown above the preview.
  let text = item.content || t("noContent");
  const first = text.match(/^ {0,3}#{1,6}[ \t]+([^\r\n]+)/);
  if (first && first[1].trim() === heading) text = text.slice(first[0].length).replace(/^[\r\n]+/, "");
  renderReviewMarkdown(elements.sourcePreview, text || t("noBody"));
  elements.sourceContent.scrollTop = elements.sourcePreview.scrollTop = 0;
  elements.categoryList.scrollTop = 0;
  elements.ruleBuilder.open = false;
}

let displayedItem = null;
function renderWorkspace() {
  const item = selectedItem();
  const hasItem = Boolean(item);
  elements.emptyState.hidden = hasItem;
  elements.reviewWorkspace.hidden = !hasItem;
  if (item !== displayedItem) {
    if (item?.source_id !== displayedItem?.source_id) showPane(false);
    if (item) renderSource(item);
    displayedItem = item;
  }
  if (!item) return;
  elements.staleIndicator.hidden = !item.metadata_stale;
  if (elements.resetManualButton) {
    elements.resetManualButton.hidden = !item.has_manual_category;
    elements.resetManualButton.disabled = state.busy || item.metadata_stale;
  }
  if (elements.mergeAboveButton) {
    elements.mergeAboveButton.hidden = !item.can_merge_above;
    elements.mergeAboveButton.disabled = state.busy || item.metadata_stale;
  }
  elements.reviewReasons.replaceChildren();
  (item.review_reasons || []).forEach((reason) => {
    const badge = document.createElement("span");
    badge.className = "reason-badge";
    badge.textContent = formatReviewReason(reason);
    elements.reviewReasons.appendChild(badge);
  });
  renderCategories();
}

const categoryInputs = new Map();
function renderCategories() {
  categoryInputs.clear();
  const query = state.categorySearch.trim().toLocaleLowerCase();
  elements.categoryList.replaceChildren();
  state.categories.forEach((category, index) => {
    const fullPath = category.path.join(" > ");
    if (query && !fullPath.toLocaleLowerCase().includes(query)) {
      return;
    }
    const row = document.createElement("div");
    row.className = "category-row";
    row.style.paddingLeft = `${8 + (category.depth - 1) * 16}px`;
    const checkbox = document.createElement("input");
    const id = `category-${index}`;
    checkbox.type = "checkbox";
    checkbox.id = id;
    checkbox.dataset.selectable = category.selectable ? "true" : "false";
    checkbox.disabled = !category.selectable || state.busy;
    checkbox.addEventListener("change", () => {
      if (checkbox.checked) {
        selectCategoryPath(category.path);
      } else {
        clearCategoryBranch(category.path);
      }
      // Keep the focused row and scroll position when ancestor checks change.
      updateSelectionState();
    });
    const label = document.createElement("label");
    label.htmlFor = id;
    label.textContent = category.label;
    if (query && category.depth > 1) {
      const ancestors = document.createElement("small");
      ancestors.textContent = category.path.slice(0, -1).join(" › ");
      label.append(ancestors);
      ancestors.id = id + "-parent";
      checkbox.setAttribute("aria-label", category.label);
      checkbox.setAttribute("aria-describedby", ancestors.id);
      row.style.paddingLeft = "8px";
    }
    label.title = fullPath;
    const depth = document.createElement("span");
    depth.className = "category-depth";
    depth.textContent = `L${category.depth}`;
    row.append(checkbox, label, depth);
    categoryInputs.set(checkbox, category.path);
    elements.categoryList.appendChild(row);
  });
  if (!elements.categoryList.childElementCount) {
    const empty = document.createElement("p");
    empty.textContent = t("noPaths");
    elements.categoryList.append(empty);
  }
  updateSelectionState();
}

function updateSelectionState() {
  const selected = selectedPathArrays();
  for (const [box, path] of categoryInputs) {
    box.checked = selected.some(leaf => isSameOrAncestorPath(path, leaf));
  }
  elements.selectedCount.textContent = t("selected", { count: selected.length });
  for (const path of selected) {
    const value = document.createElement("span");
    value.textContent = path.join(" › ");
    elements.selectedCount.append(value);
  }
  const item = selectedItem();
  elements.applyButton.disabled = state.busy || !item || item.metadata_stale || state.selectedPaths.size === 0;
}

function renderAll() {
  renderCounts();
  renderReviewList();
  renderWorkspace();
}

async function updateLocalDocuments() {
  if (state.busy) return;
  setBusy(true, t("updating"));
  try {
    const result = await fetchJson("/api/update", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: "{}",
    });
    await loadData(true, result.message);
  } catch (error) {
    const detail = typeof error.details === "string" ? error.details.trim().split("\n").pop() : "";
    setMessage([error.message, detail].filter(Boolean).join(" "), "error");
  } finally {
    setBusy(false);
  }
}

function showEditError(item, error) {
  if (error.metadataStale) {
    item.metadata_stale = true;
    renderWorkspace();
  }
  setMessage(error.message, "error");
}

async function applyClassification() {
  const item = selectedItem();
  if (!item || !state.selectedPaths.size || state.busy) {
    return;
  }
  const categoryPaths = Array.from(state.selectedPaths).map((value) => JSON.parse(value));
  setBusy(true, t("saving"));
  try {
    const result = await fetchJson("/api/classify", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        source_id: item.source_id,
        source_fingerprint: item.source_fingerprint,
        category_paths: categoryPaths,
      }),
    });
    const message = result.message || t("applied");
    await loadData(false, message);
  } catch (error) {
    showEditError(item, error);
  } finally {
    setBusy(false);
  }
}

async function resetManualClassification() {
  const item = selectedItem();
  if (!item || !item.has_manual_category || state.busy) {
    return;
  }
  setBusy(true, t("saving"));
  try {
    const result = await fetchJson("/api/classify", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        source_id: item.source_id,
        source_fingerprint: item.source_fingerprint,
        clear_manual: true,
      }),
    });
    const message = result.message || t("applied");
    await loadData(false, message);
  } catch (error) {
    showEditError(item, error);
  } finally {
    setBusy(false);
  }
}

async function mergeSectionAbove() {
  const item = selectedItem();
  if (!item || !item.can_merge_above || state.busy) {
    return;
  }
  setBusy(true, t("saving"));
  try {
    const result = await fetchJson("/api/classify", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        source_id: item.source_id,
        source_fingerprint: item.source_fingerprint,
        merge_above: true,
      }),
    });
    const message = result.message || t("applied");
    await loadData(false, message);
  } catch (error) {
    showEditError(item, error);
  } finally {
    setBusy(false);
  }
}

async function addNewRule() {
  const rawPath = elements.newRulePath?.value.trim();
  const keywords = elements.newRuleKeywords?.value.trim() || "";
  if (!rawPath || state.busy) {
    return;
  }
  setBusy(true, t("addingRule"));
  try {
    const result = await fetchJson("/api/rules/add", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ path: rawPath, keywords }),
    });
    const message = result.message || t("ruleAdded");
    if (!await loadData(true, message)) return;
    if (Array.isArray(result.path) && selectedItem()) {
      selectCategoryPath(result.path);
      renderCategories();
    }
  } catch (error) {
    setMessage(error.message, "error");
  } finally {
    setBusy(false);
  }
}

function showPane(categories) {
  elements.showSource.setAttribute("aria-pressed", String(!categories));
  elements.showCategories.setAttribute("aria-pressed", String(categories));
  elements.reviewWorkspace.classList.toggle("choosing", categories);
}

function showMarkdown(raw) {
  elements.rawMode.setAttribute("aria-pressed", String(raw));
  elements.renderedMode.setAttribute("aria-pressed", String(!raw));
  elements.sourcePreview.hidden = raw;
  elements.sourceContent.hidden = !raw;
}

const narrowQueue = window.matchMedia("(max-width: 1050px)");
let queueSnapshot;

function closeQueue(confirmed = false) {
  if (!elements.queueDialog.open) return;
  if (!confirmed && queueSnapshot) {
    state.reviewSearch = elements.reviewSearch.value = queueSnapshot.search;
    setReviewFilter(queueSnapshot.filter);
    renderReviewList();
  }
  queueSnapshot = null;
  elements.queueDialog.close();
}

function setReviewFilter(filter) {
  state.filter = filter;
  document.querySelectorAll(".filter-button").forEach(button => {
    button.setAttribute("aria-pressed", String(button.dataset.filter === filter));
  });
}

function setupReviewLayout() {
  const {queueDialog, queuePanel, reviewShell, queueToggle} = elements;
  function moveQueue() {
    if (narrowQueue.matches) {
      queueDialog.append(queuePanel);
    } else {
      closeQueue();
      reviewShell.prepend(queuePanel);
    }
  }
  narrowQueue.addEventListener("change", moveQueue);
  if (narrowQueue.matches) moveQueue();
  queueToggle.addEventListener("click", () => {
    queueSnapshot = { search: state.reviewSearch, filter: state.filter };
    queueDialog.showModal();
    elements.queueClose.focus();
    elements.reviewList.querySelector(".active")?.scrollIntoView({block: "nearest"});
  });
  elements.queueClose.addEventListener("click", () => closeQueue());
  queueDialog.addEventListener("cancel", event => {
    event.preventDefault();
    closeQueue();
  });
  queueDialog.addEventListener("click", event => {
    if (event.target === queueDialog) closeQueue();
  });
  elements.locationToggle.addEventListener("click", () => {
    elements.sourceLocation.hidden = !elements.sourceLocation.hidden;
    elements.locationToggle.setAttribute("aria-expanded", String(!elements.sourceLocation.hidden));
  });
  elements.showSource.addEventListener("click", () => showPane(false));
  elements.showCategories.addEventListener("click", () => showPane(true));
  elements.rawMode.addEventListener("click", () => showMarkdown(true));
  elements.renderedMode.addEventListener("click", () => showMarkdown(false));
  elements.refreshButton.title = t("refresh");
  elements.updateButton.title = t("updateDocuments");
}

function bindEvents() {
  setupReviewLayout();
  document.querySelectorAll(".filter-button").forEach((button) => {
    button.addEventListener("click", () => {
      setReviewFilter(button.dataset.filter);
      if (elements.queueDialog.open) renderReviewList();
      else renderAll();
    });
  });
  elements.reviewSearch.addEventListener("input", (event) => {
    state.reviewSearch = event.target.value;
    if (elements.queueDialog.open) renderReviewList();
    else renderAll();
  });
  elements.categorySearch.addEventListener("input", (event) => {
    state.categorySearch = event.target.value;
    elements.categoryList.scrollTop = 0;
    renderCategories();
  });
  elements.clearSelectionButton.addEventListener("click", () => {
    state.selectedPaths.clear();
    updateSelectionState();
  });
  if (elements.resetManualButton) {
    elements.resetManualButton.addEventListener("click", resetManualClassification);
  }
  if (elements.mergeAboveButton) {
    elements.mergeAboveButton.addEventListener("click", mergeSectionAbove);
  }
  if (elements.fillHeadingRuleButton) {
    elements.fillHeadingRuleButton.addEventListener("click", () => {
      const item = selectedItem();
      if (item && elements.newRulePath) {
        elements.newRulePath.value = (item.source_heading_path || []).slice(0, 5).join(" / ");
        if (elements.addRuleButton) {
          elements.addRuleButton.disabled = state.busy || !elements.newRulePath.value.trim();
        }
      }
    });
  }
  if (elements.newRulePath) {
    elements.newRulePath.addEventListener("input", () => {
      if (elements.addRuleButton) {
        elements.addRuleButton.disabled = state.busy || !elements.newRulePath.value.trim();
      }
    });
  }
  if (elements.addRuleButton) {
    elements.addRuleButton.addEventListener("click", addNewRule);
  }
  elements.refreshButton.addEventListener("click", () => loadData(true));
  elements.updateButton.addEventListener("click", updateLocalDocuments);
  elements.applyButton.addEventListener("click", applyClassification);
}

function initializeElements() {
  [
    "reviewCount", "refreshButton", "updateButton", "countAll", "countMissing", "countParent",
    "countInvalid", "reviewSearch", "reviewList", "emptyState", "reviewWorkspace",
    "sourceBreadcrumb", "sourceHeading", "sourceLocation", "reviewReasons",
    "sourceContent", "staleIndicator", "mergeAboveButton", "selectedCount", "resetManualButton",
    "clearSelectionButton", "categorySearch", "categoryList",
    "fillHeadingRuleButton", "newRulePath", "newRuleKeywords", "addRuleButton",
    "actionMessage", "applyButton", "sourcePreview", "sourceDate", "locationToggle",
    "queuePanel", "reviewShell", "queueDialog", "queueToggle", "queueClose", "queueTotal", "queueEmpty",
    "showSource", "showCategories", "rawMode", "renderedMode", "ruleBuilder",
  ].forEach((id) => {
    elements[id] = document.getElementById(id);
  });
}

async function initializeApp() {
  await initializeLocale();
  window.addEventListener("pagehide", closeDashboardSession);
  window.addEventListener("pageshow", (event) => {
    if (event.persisted) {
      location.reload();
      return;
    }
    if (!dashboardSessionStream) {
      openDashboardSession();
    }
  });
  openDashboardSession();
  if (location.pathname !== "/review") {
    await startRewind();
    return;
  }
  document.getElementById("reviewNav").setAttribute("aria-current", "page");
  document.getElementById("reviewPage").hidden = false;
  initializeElements();
  bindEvents();
  loadData(false);
}
