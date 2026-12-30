"use strict";

// The preview and the downloaded file use exactly the same sandboxed edition.
function createRewindPlayer({el, ko, refresh, request}) {
  const dialog = el("storyDialog");
  const list = el("storyList");
  let ticket = 0, edition, frame, url, controller;
  dialog.onclose = () => {
    ticket++;
    controller?.abort();
    if (url) URL.revokeObjectURL(url);
    frame = url = controller = null;
    list.replaceChildren();
    dialog.classList.remove("ready");
    if (edition) refresh(edition);
    edition = null;
  };
  window.addEventListener("message", event => {
    if (!dialog.open || !frame?.contentWindow || event.source !== frame.contentWindow) return;
    if (event.data === "l2t:wrapped-ended") dialog.close();
    if (event.data === "rewind:save") {
      const link = document.createElement("a");
      link.href = url;
      link.download = "Log2Topic-Rewind-" + edition + ".html";
      link.click();
    }
  });

  return async year => {
    const current = ++ticket;
    el("storyTitle").textContent = "Rewind " + year;
    list.textContent = t("loadingStory");
    dialog.showModal();
    controller = new AbortController();
    try {
      const blob = await request(year, controller.signal);
      if (current !== ticket || !dialog.open) return;
      if (!blob) {
        list.textContent = t("noStories");
        return;
      }
      edition = year;
      frame = document.createElement("iframe");
      frame.setAttribute("sandbox", "allow-scripts");
      frame.allow = "autoplay";
      frame.title = ko ? "개인용 Rewind" : "Private Rewind";
      frame.onload = () => {
        if (current !== ticket || !dialog.open) return;
        dialog.classList.add("ready");
        frame.focus();
      };
      url = URL.createObjectURL(blob);
      frame.src = url + "#intro";
      list.replaceChildren(frame);
    } catch (error) {
      if (current !== ticket || !dialog.open) return;
      list.textContent = error.code === "locked"
        ? (ko ? "12월 20일부터 31일까지 열 수 있습니다." : "Opens December 20–31.")
        : t("failed");
    }
  };
}
