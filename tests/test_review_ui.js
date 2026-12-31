// Optional browser checks. Run node --test tests/test_review_ui.js with Playwright.
// Serve the shipped UI from intercepted routes. No local vault or server is used.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");

let chromium;
try {
  ({ chromium } = require("playwright"));
} catch (error) {
  if (error.code !== "MODULE_NOT_FOUND") throw error;
}

const options = {skip: !chromium && "Install Playwright to exercise classification review"};
const origin = "http://127.0.0.1";
const assets = path.join(__dirname, "../scripts/classification_review_ui");
const files = new Set(fs.readdirSync(assets));
const categories = ["Orchard", "Apples", ...Array.from({length: 45}, (_, i) => "Plot " + i)]
  .map((label, i) => ({label, path: i ? ["Orchard", label] : [label], depth: i ? 2 : 1, selectable: true}));
const items = ["Sowing", "Harvest", "Storage"].map((title, i) => ({
  source_id: "note-" + i, source_fingerprint: "revision-" + i, source_log: "2025-08-01",
  source_path: "Daily_Logs/2025-08-01.md", source_line: i * 20 + 1,
  source_heading: title, source_heading_path: ["Field notes", title],
  content: "### " + title + "\n\n**Observation**\n\n" + "- A sample\n".repeat(60) +
    '\n<img src="https://invalid.example/image.png">\n',
  current_categories: i ? [["Orchard"]] : [], metadata_stale: i === 2,
  review_kind: "parent-category", review_reasons: ["Stopped at parent category: Orchard"],
}));

async function review(t, width, locale) {
  const browser = await chromium.launch({channel: process.env.REWIND_BROWSER || undefined});
  t.after(() => browser.close());
  const page = await browser.newPage({viewport: {width, height: 812}, locale, reducedMotion: "reduce"});
  page.setDefaultTimeout(5000);
  const errors = [], edits = [];
  page.on("pageerror", error => errors.push(error.message));
  await page.route("**/*", route => {
    const request = route.request();
    const url = new URL(request.url());
    if (url.origin !== origin) {
      errors.push("Unexpected external request");
      return route.abort();
    }
    const name = url.pathname === "/review" ? "index.html" : url.pathname.slice(1);
    if (files.has(name)) return route.fulfill({path: path.join(assets, name)});
    switch (name) {
      case "api/session/watch": return route.fulfill({status: 204});
      case "api/locale": return route.fulfill({json: {language_auto: true}});
      case "api/review-items": return route.fulfill({json: {items}});
      case "api/categories": return route.fulfill({json: {categories}});
      case "api/classify":
        edits.push(request.postDataJSON());
        return route.fulfill({json: {message: "Saved"}});
      default: return route.abort();
    }
  });
  await page.goto(origin + "/review");
  await page.locator("#sourcePreview strong").waitFor();
  assert.equal(await page.locator("html").getAttribute("lang"), locale.split("-")[0]);
  return {page, errors, edits};
}

test("wide review renders notes safely and applies only the selected leaf", options, async t => {
  const {page, errors, edits} = await review(t, 1440, "en-US");
  assert.ok(await page.locator("#reviewSearch").isVisible());
  assert.ok(await page.locator("#categorySearch").isVisible());
  assert.equal(await page.locator("#sourcePreview h3").count(), 0);
  assert.equal(await page.locator("#sourceBreadcrumb").textContent(), "Field notes");
  await page.click("#locationToggle");
  assert.match(await page.locator("#sourceLocation").innerText(), /2025-08-01\.md:1/);
  assert.equal(await page.locator("#sourcePreview strong").textContent(), "Observation");
  assert.equal(await page.locator("#sourcePreview img").count(), 0);
  await page.click("#rawMode");
  assert.ok(await page.locator("#sourcePreview").isHidden());
  assert.ok(await page.locator("pre#sourceContent").isVisible());
  assert.equal(await page.locator("#sourceContent").textContent(), items[0].content);
  await page.click("#renderedMode");
  assert.ok(await page.locator("#sourceContent").isHidden());
  assert.ok(await page.locator("#sourcePreview").isVisible());
  assert.ok(await page.locator("#applyButton").isDisabled());
  await page.locator("#reviewList button", {hasText: "Harvest"}).click();
  await page.fill("#categorySearch", "apple");
  const apple = page.locator("#categoryList input");
  await apple.click();
  await page.click("#applyButton");
  await page.locator("#actionMessage", {hasText: "Saved"}).waitFor();
  assert.deepEqual(edits, [{
    source_id: "note-1", source_fingerprint: "revision-1", category_paths: [["Orchard", "Apples"]],
  }]);
  await page.locator("#reviewList button", {hasText: "Storage"}).click();
  assert.ok(await page.locator("#staleIndicator").isVisible());
  assert.ok(await page.locator("#applyButton").isDisabled());
  assert.deepEqual(errors, []);
});

test("mobile review dismisses the queue and keeps selections and Apply within reach", options, async t => {
  const {page, errors} = await review(t, 375, "ko-KR");
  const queue = page.locator("#reviewSearch");
  assert.ok(await queue.isHidden());
  await page.click("#queueToggle");
  await queue.waitFor();
  await page.keyboard.press("Escape");
  await queue.waitFor({state: "hidden"});
  await page.click("#queueToggle");
  await queue.fill("Harvest");
  await page.locator("#reviewList button").click();
  await queue.waitFor({state: "hidden"});
  assert.equal(await page.locator("#sourceHeading").textContent(), "Harvest");
  assert.ok(await page.locator("#sourcePreview").isVisible());
  assert.ok(await page.locator("#categorySearch").isHidden());
  await page.click("#showCategories");
  assert.ok(await page.locator("#sourcePreview").isHidden());
  assert.ok(await page.locator("#applyButton").evaluate(el => {
    const r = el.getBoundingClientRect();
    return r.top >= 0 && r.bottom <= innerHeight &&
      el.contains(document.elementFromPoint(r.x + r.width / 2, r.y + r.height / 2));
  }));
  await page.fill("#categorySearch", "Apples");
  await page.locator("#categoryList input").click();
  assert.equal(await page.locator("#selectedCount span").innerText(), "Orchard › Apples");
  await page.click("#showSource");
  await page.click("#showCategories");
  await page.click("#queueToggle");
  await queue.fill("no matching note");
  assert.ok(await page.locator("#queueEmpty").isVisible());
  await page.keyboard.press("Escape");
  await page.setViewportSize({width: 1280, height: 760});
  await queue.waitFor();
  assert.equal(await page.locator("#sourceHeading").textContent(), "Harvest");
  assert.ok(await page.getByLabel("Apples", {exact: true}).isChecked());
  assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
  assert.deepEqual(errors, []);
});
