"use strict";

// The same local recording supplies the loop and its short, isolated accents.
// The context exists only while the user is viewing an edition.
function rewindSound(music, effects) {
  let ctx, track, bed, accents;
  const switches = [music, effects];
  const sync = () => {
    if (!ctx) return;
    bed.gain.setTargetAtTime(music.getAttribute("aria-pressed") === "true" ? 0.35 : 0, ctx.currentTime, .025);
    accents.gain.value = effects.getAttribute("aria-pressed") === "true" ? 1 : 0;
  };
  const visibility = () => {
    if (ctx) (document.hidden ? ctx.suspend() : ctx.resume()).catch(() => {});
  };
  function stop() {
    document.removeEventListener("visibilitychange", visibility);
    switches.forEach(b => b.hidden = true);
    if (ctx) ctx.close().catch(() => {});
    ctx = track = bed = accents = null;
  }
  switches.forEach(b => {
    b.setAttribute("aria-pressed", "true");
    b.onclick = () => {
      b.setAttribute("aria-pressed", b.getAttribute("aria-pressed") !== "true");
      sync();
      visibility();
    };
  });
  async function start() {
    if (!window.AudioContext) return;
    let session;
    try {
      session = ctx = new AudioContext();
      document.addEventListener("visibilitychange", visibility);
      const response = await fetch("/rewind.mp3");
      if (!response.ok) throw new Error();
      const buffer = await session.decodeAudioData(await response.arrayBuffer());
      if (ctx !== session) return;
      track = buffer;
      bed = ctx.createGain();
      accents = ctx.createGain();
      bed.connect(ctx.destination);
      accents.connect(ctx.destination);
      const loop = ctx.createBufferSource();
      loop.buffer = buffer;
      loop.loop = true;
      loop.connect(bed);
      bed.gain.value = 0;
      sync();
      loop.start();
      switches.forEach(b => b.hidden = false);
    } catch {
      if (session === ctx) stop();
    }
  }
  function accent(reveal = false) {
    if (!track || document.hidden || !accents.gain.value) return;
    const note = ctx.createBufferSource();
    const filter = ctx.createBiquadFilter();
    const gate = ctx.createGain();
    filter.type = "highpass";
    filter.frequency.value = 330;
    const now = ctx.currentTime;
    const duration = reveal ? .65 : .22;
    note.buffer = track;
    gate.gain.setValueAtTime(0, now);
    gate.gain.linearRampToValueAtTime(.86, now + .012);
    gate.gain.exponentialRampToValueAtTime(.001, now + duration);
    note.connect(filter).connect(gate).connect(accents);
    note.start(now, reveal ? 2.13 : .89, duration);
  }
  return {start, stop, accent};
}

function createRewindPlayer({el, ko, node, post, dateText, months, unit, refresh}) {
  const dialog = el("storyDialog"), list = el("storyList"), progress = el("storyProgress");
  const footer = dialog.querySelector("footer"), back = el("storyBack"), next = el("storyNext");
  const auto = el("storyAuto");
  let automatic = !matchMedia("(prefers-reduced-motion: reduce)").matches;
  const sound = rewindSound(el("music"), el("effects"));
  el("music").textContent = ko ? "♫ 음악" : "♫ Music";
  el("effects").textContent = ko ? "효과음" : "FX";
  back.setAttribute("aria-label", ko ? "이전 이야기" : "Previous story");
  let ticket = 0, timer;
  function schedule() {
    clearTimeout(timer);
    const segment = progress.querySelector(".current");
    if (!segment) return;
    segment.replaceChildren();
    if (!automatic || document.hidden || !list.querySelector(".revealed") ||
        list.scrollHeight > list.clientHeight + 2) return;
    const duration = Math.max(7000, list.querySelector(".answer").textContent.length * (ko ? 135 : 75));
    const fill = node("i");
    fill.style.animationDuration = duration + "ms";
    segment.append(fill);
    timer = setTimeout(() => { if (dialog.open) next.click(); }, duration);
  }
  function setAutomatic(value) {
    automatic = value;
    auto.setAttribute("aria-pressed", automatic);
    auto.textContent = automatic ? (ko ? "Ⅱ 멈춤" : "Ⅱ Pause") : (ko ? "▷ 자동" : "▷ Auto");
    schedule();
  }
  auto.onclick = () => setAutomatic(!automatic);
  document.addEventListener("visibilitychange", schedule);
  const dayAt = (start, offset) => new Date(Date.parse(start) + offset * 86400000).toISOString().slice(0, 10);
  const leaf = path => path.split("/").pop();

  function chapter({kind, title, topics, text, evidence: e}) {
    const page = node("article", "scene");
    page.dataset.kind = kind;
    const heading = node("h3", "", title);
    const stage = node("div", "stage");
    const hint = node("p", "gesture");
    const answer = node("p", "answer", text);
    answer.hidden = true;
    page.append(heading, stage, hint, answer);
    function reveal() {
      if (!answer.hidden) return schedule();
      page.classList.add("revealed");
      answer.hidden = false;
      hint.hidden = true;
      sound.accent(true);
      schedule();
    }
    function tap(label, value, style = "disc") {
      const b = node("button", style);
      b.setAttribute("aria-label", label);
      b.append(node("strong", "", value));
      b.onclick = reveal;
      stage.append(b);
      hint.textContent = label;
      return b;
    }
    function scrub(steps, label, draw) {
      const range = node("input", "scrub");
      range.type = "range";
      range.min = 0;
      range.max = steps;
      range.value = 0;
      range.setAttribute("aria-label", label);
      hint.textContent = label;
      let last = 0;
      range.oninput = () => {
        const i = Number(range.value);
        if (!answer.hidden) schedule();
        range.setAttribute("aria-valuetext", draw(i));
        range.style.setProperty("--played", (100 * i / steps) + "%");
        if (i === steps) reveal();
        else if (performance.now() - last > 155) {
          sound.accent();
          last = performance.now();
        }
      };
      range.setAttribute("aria-valuetext", draw(0));
      stage.append(range);
    }

    if (kind === "first_page" || kind === "discovery") {
      const day = e.day || e.first_day;
      const b = tap(ko ? "레코드를 눌러 그날의 주제를 꺼내 보세요" : "Tap the record to play back that day",
        day.slice(5).replace("-", "·"));
      b.onclick = () => {
        b.firstChild.textContent = leaf(topics[0]);
        reveal();
      };
    } else if (kind === "return" || kind === "memory") {
      const counter = node("strong", "big-date");
      const offset = node("small");
      stage.append(node("b", "topic-hero", leaf(topics[0])), counter, offset);
      const span = e.elapsed_days ?? e.blank_days + 1;
      scrub(span, ko ? "시간을 끝까지 밀어 다음 장면으로 이동하세요" :
        "Slide through time to meet this topic again", i => {
        const day = dayAt(e.start, i);
        counter.textContent = day.slice(5).replace("-", "·");
        const days = unit(i, "dayUnit");
        offset.textContent = kind === "return" && i === span ?
          (ko ? "기록이 뜸했던 " + e.blank_days + "일" : e.blank_days + " days in between") :
          (ko ? days + " 경과" : days + " elapsed");
        return dateText(day);
      });
    } else if (kind === "streak") {
      const count = node("strong", "big-date"), grid = node("div", "streak-grid");
      const columns = e.days <= 7 ? e.days : Math.min(28, Math.ceil(Math.sqrt(e.days * 2)));
      grid.style.setProperty("--columns", columns);
      grid.setAttribute("aria-hidden", "true");
      for (let i = 0; i < e.days; i++) grid.append(node("i"));
      stage.append(count, grid);
      scrub(e.days - 1, ko ? "밀어서 연속 기록을 하루씩 밝혀 보세요" : "Slide to light up the streak", i => {
        count.textContent = unit(i + 1, "dayUnit");
        Array.from(grid.children).forEach((c, n) => c.classList.toggle("lit", n <= i));
        return dateText(dayAt(e.start, i)) + " · " + count.textContent;
      });
    } else if (kind === "companions") {
      hint.textContent = ko ? "두 주제를 하나씩 눌러 연결하세요" : "Tap each topic to connect the pair";
      const pair = node("div", "pair");
      const total = node("strong", "pair-total", "＋");
      topics.forEach((topic, index) => {
        const b = node("button", "", leaf(topic));
        b.setAttribute("aria-pressed", "false");
        b.setAttribute("aria-label", topic);
        b.onclick = () => {
          if (b.getAttribute("aria-pressed") === "true") return;
          b.setAttribute("aria-pressed", "true");
          b.append(node("small", "", unit(e.active_days[index], "dayUnit")));
          if (pair.querySelectorAll("[aria-pressed=true]").length === 2) {
            total.textContent = unit(e.shared_days, "dayUnit");
            reveal();
          } else sound.accent();
        };
        pair.append(b);
      });
      stage.append(pair, total);
    } else if (kind === "reversal") {
      const bars = topics.map(topic => {
        const bar = node("div", "race-bar");
        bar.append(node("b", "", leaf(topic)), node("span"));
        stage.append(bar);
        return bar;
      });
      const change = node("button", "flip-month");
      const max = Math.max(...e.before, ...e.after);
      let after = false;
      function update() {
        const counts = after ? e.after : e.before;
        bars.forEach((bar, i) => {
          bar.style.setProperty("--width", counts[i] * 100 / max + "%");
          bar.lastChild.textContent = unit(counts[i], "dayUnit");
        });
        change.textContent = dateText(after ? e.end : e.start) + "  ⇄";
      }
      hint.textContent = ko ? "월을 눌러 순위가 뒤바뀐 순간을 보세요" : "Tap the month to see the lead change";
      change.onclick = () => {
        after = !after;
        update();
        reveal();
      };
      update();
      stage.append(change);
    } else if (kind === "season") {
      heading.textContent = ko ? "어느 달에 가장 몰입했을까요?" : "Which month was your peak?";
      stage.append(node("strong", "topic-hero", leaf(topics[0])));
      hint.textContent = ko ? "기억나는 달을 골라 보세요" : "Pick the month you remember";
      const peak = Number(e.month.slice(5)) - 1;
      const choices = node("div", "month-game");
      for (let i = 0; i < 12; i++) {
        const b = node("button", "", ko ? months[i] : months[i].slice(0, 3));
        b.onclick = () => {
          if (!answer.hidden) return;
          b.classList.add("guess");
          choices.children[peak].classList.add("peak");
          heading.textContent = i === peak ? (ko ? "기억해 냈네요!" : "You got it!") :
            (ko ? months[peak] + "이었어요!" : "It was " + months[peak] + "!");
          reveal();
        };
        choices.append(b);
      }
      stage.append(choices);
    } else if (kind === "interest") {
      const b = tap(ko ? "원을 눌러 얼마나 자주 기록했는지 확인하세요" :
        "Tap to see how often this topic showed up", leaf(topics[0]), "dial");
      b.onclick = () => {
        b.style.setProperty("--slice", e.active_days / e.total_days * 360 + "deg");
        b.firstChild.textContent = e.active_days + " / " + e.total_days;
        reveal();
      };
    } else {
      const total = e.topic_count ?? e.repeated_children;
      const b = tap(ko ? "겹친 페이지를 눌러 펼쳐 보세요" : "Tap to unfold the stack",
        e.day?.slice(5).replace("-", "·") || (topics.length ? leaf(topics[0]) : "＋"), "stack");
      b.onclick = () => {
        b.firstChild.textContent = ko ? total + "개" : total;
        reveal();
      };
    }
    return page;
  }

  function play(result) {
    const pages = result.stories.map(chapter);
    const end = node("article", "scene finale");
    end.append(node("h3", "", ko ? "기록으로 채운 나의 한 해" : "Your year in notes"),
      node("strong", "year-print", result.period),
      node("p", "answer", [unit(result.active_days, "dayUnit"),
        ko ? result.topic_count + "개 주제" : result.topic_count + " topics",
        unit(result.record_count, "recordUnit")].join("  ·  ")));
    pages.push(end);
    progress.replaceChildren(...pages.map(() => node("i")));
    let position = 0;
    function show(index) {
      position = index;
      dialog.dataset.ink = index % 4;
      list.replaceChildren(pages[index]);
      list.scrollTop = 0;
      Array.from(progress.children).forEach((bar, i) => {
        bar.replaceChildren();
        bar.classList.toggle("played", i < index);
        bar.classList.toggle("current", i === index);
      });
      back.disabled = !index;
      el("storyPosition").textContent = (index + 1) + " / " + pages.length;
      next.textContent = index === pages.length - 1 ? t("replay") + " ↻" : (ko ? "다음 이야기 →" : "Next →");
      auto.hidden = index === pages.length - 1;
      setAutomatic(automatic);
      if (index) sound.accent();
    }
    footer.hidden = false;
    back.onclick = () => show(Math.max(0, position - 1));
    next.onclick = () => {
      if (position < pages.length - 1) show(position + 1);
      else play(result);
    };
    show(0);
  }

  dialog.onclose = () => {
    ticket++;
    clearTimeout(timer);
    sound.stop();
    footer.hidden = true;
    progress.replaceChildren();
    list.replaceChildren();
    back.onclick = next.onclick = null;
    refresh();
  };
  window.addEventListener("pagehide", () => sound.stop());
  return async function openStory(year) {
    const current = ++ticket;
    el("storyTitle").textContent = "Rewind " + year;
    dialog.dataset.ink = 0;
    list.textContent = t("loadingStory");
    dialog.showModal();
    sound.start();
    try {
      const result = await post("open", {year});
      if (current !== ticket || !dialog.open) return;
      if (!result.stories.length) {
        list.textContent = t("noStories");
        sound.stop();
        return;
      }
      play(result);
    } catch (error) {
      if (current !== ticket || !dialog.open) return;
      sound.stop();
      list.textContent = error.code === "locked" ? (ko ? "12월 31일에 열 수 있습니다." : "Opens on December 31.") : t("failed");
    }
  };
}
