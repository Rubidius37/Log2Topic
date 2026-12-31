// Optional browser checks. Run node --test tests/test_groups_ui.js with Playwright.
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

const options = {skip: !chromium && "Install Playwright to exercise group management"};
const origin = "http://127.0.0.1";
const assets = path.join(__dirname, "../scripts/classification_review_ui");
const files = new Set(fs.readdirSync(assets));
const root = ["Orchard","Apples"];
const rows = [
  {category:[...root,"Spring"],count:3},
  {category:[...root,"Autumn","Harvest"],count:2},
  {category:["Orchard","Pears"],count:1},
];
const group = {id:"g1",name:"Fruit",color:1,shape:2};

async function dashboard(t, width, locale, initial) {
  const browser = await chromium.launch({channel:process.env.REWIND_BROWSER || undefined});
  t.after(() => browser.close());
  const page = await browser.newPage({viewport:{width, height:812}, locale, reducedMotion:"reduce"});
  page.setDefaultTimeout(5000);
  const errors = [], edits = [], queries = [];
  page.on("pageerror", error => errors.push(error.message));
  let config = {scope:"sample",revision:2,groups:[],rules:[],aliases:[],...initial};
  await page.route("**/*", route => {
    const request = route.request();
    const url = new URL(request.url());
    if (url.origin !== origin) {
      errors.push("Unexpected external request");
      return route.abort();
    }
    const name = url.pathname === "/" ? "index.html" : url.pathname.slice(1);
    if (files.has(name)) return route.fulfill({path:path.join(assets,name)});
    switch (name) {
      case "api/session/watch": return route.fulfill({status:204});
      case "api/locale": return route.fulfill({json:{language_auto:true}});
      case "api/rewind/groups":
        if (request.method() === "GET") return route.fulfill({json:{...config,rows}});
        edits.push(request.postDataJSON());
        if (initial?.conflict) return route.fulfill({status:409,json:{code:"group_conflict"}});
        config = edits.at(-1);
        return route.fulfill({json:{saved:true}});
      case "api/rewind/stats": {
        const params = Object.fromEntries(url.searchParams);
        queries.push(params);
        const view = params.view || (config.groups.length ? "group" : "topic");
        const series = {"2025-08-01":6};
        const base = {record_count:6,active_days:1,counts:series,active_day_counts:{"2025-08-01":1}};
        const item = { ...base, primary_count:6, primary_counts:series, share_pct:100 };
        if (view === "group") Object.assign(item, {topic:config.groups[0]?.name,group_id:config.groups[0]?.id,
          representative:{topic:"Apples",active_days:1,record_count:5}});
        if (view === "group" && initial?.ungrouped) Object.assign(item,{topic:"Ungrouped",group_id:""});
        if (view === "project") Object.assign(item,{topic:"Pippins",project_id:"p1"});
        if (view === "topic") item.topic = "Orchard/Apples/Spring";
        return route.fulfill({json:{
          enabled:true,today:"2025-08-01",edition:{status:"locked",year:2025,opened_years:[]},
          grouping:{enabled:!!config.groups.length,view,groups:config.groups},
          stats:{...base,interval:"day",longest_streak:1,topic_count:1,period:params.period || "2025-08",topics:[item]},
        }});
      }
      default: return route.abort();
    }
  });
  await page.goto(origin);
  await page.locator("#manage-groups").waitFor();
  return {page,errors,edits,queries};
}

test("group draft supports drag, inheritance, exceptions, aliases, custom marks and drilldown", options, async t => {
  const {page,errors,edits,queries} = await dashboard(t,1366,"en-US");
  assert.equal(await page.locator("#depth").isVisible(),true);
  await page.selectOption("#depth","3");
  await page.click("#by-group"); // With no groups this opens the editor.
  await page.click(".ge-add");
  await page.fill(".ge-top input","Fruit");
  await page.locator(".ge-color").nth(1).click();
  await page.locator(".ge-shape").nth(2).click();
  await page.locator(".ge-name input").first().fill("Pippins");
  await page.locator(".ge-grip").first().dragTo(page.locator(".ge-group"));
  const groupId = await page.locator(".ge-row select").first().inputValue();
  assert.match(groupId,/^g[0-9a-f]{32}$/);
  assert.match(await page.locator(".ge-expand").textContent(),/5 records/);
  await page.click(".ge-expand");
  const child = page.locator(".nested select").first();
  assert.match(await child.locator("option:checked").textContent(),/Inherit · Fruit/);
  await child.selectOption("");
  const descendant = page.locator(".nested select").nth(1);
  assert.match(await descendant.locator("option:checked").textContent(),/Inherit · Ungrouped/);
  await descendant.selectOption(groupId);
  await descendant.selectOption("-");
  await page.click(".ge-footer .solid");
  await page.locator("#mapRows .representative").waitFor();
  assert.deepEqual(edits,[{scope:"sample",revision:2,groups:[{...group,id:groupId}],
    rules:[{path:root,group:groupId},{path:[...root,"Autumn"],group:""}],aliases:[{path:root,name:"Pippins"}]}]);
  assert.equal(await page.locator("#depth").isHidden(),true);
  assert.equal(await page.locator(".topic-tile").evaluate(n=>n.style.getPropertyValue("--paper")),"#d5f4ed");
  await page.click("#listView");
  assert.match(await page.locator(".topic-row").innerText(),/Highlight · Apples/);
  await page.click(".topic-row");
  await page.click("#drill-down");
  await page.locator("#group-trail strong").waitFor();
  assert.equal(queries.at(-1).group,groupId);
  assert.equal(queries.at(-1).view,"project");
  await page.click("#cardView");
  await page.click(".topic-tile");
  await page.click("#drill-down");
  await page.locator("#depth").waitFor();
  assert.deepEqual(queries.at(-1),{period:"2025-08",view:"topic",group:groupId,project:"p1",depth:"3"});
  await page.locator("#group-trail button").first().click();
  await page.locator("#by-group[aria-pressed=true]").waitFor();
  assert.equal(queries.at(-1).group,undefined);
  assert.equal(queries.at(-1).project,undefined);
  assert.deepEqual(errors,[]);
});

test("mobile Korean editor prevents invalid names, supports cancel and retains a conflicting draft", options, async t => {
  const {page,errors,edits} = await dashboard(t,360,"ko-KR",{groups:[group],conflict:true});
  assert.equal(await page.locator("#group-label").textContent(),"그룹 관리");
  await page.click("#manage-groups");
  await page.click(".ge-remove");
  await page.click(".ge-footer button:not(.solid)");
  assert.equal(edits.length,0);
  await page.click("#manage-groups");
  await page.fill(".ge-top input","미분류");
  await page.click(".ge-footer .solid");
  assert.match(await page.locator(".ge-footer p").textContent(),/미분류/);
  assert.equal(edits.length,0);
  await page.fill(".ge-top input","정원");
  await page.fill(".ge-bar input","Pear");
  assert.equal(await page.locator(".ge-row").count(),1);
  await page.selectOption(".ge-row select","g1");
  await page.click(".ge-footer .solid");
  await page.locator(".ge-footer p",{hasText:"변경"}).waitFor();
  assert.equal(await page.inputValue(".ge-top input"),"정원");
  assert.equal(await page.locator("#group-editor").evaluate(d=>d.scrollWidth<=d.clientWidth),true);
  assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true);
  await page.keyboard.press("Escape");
  assert.equal(await page.locator("#group-editor").isHidden(),true);
  assert.deepEqual(errors,[]);
});

test("ungrouped drilldown keeps the empty filter and removing the last group restores topics", options, async t => {
  const {page,errors,edits,queries} = await dashboard(t,1100,"en-US",{
    groups:[group],ungrouped:true,aliases:[{path:root,name:"Pippins"}],
  });
  await page.click(".topic-tile");
  await page.click("#drill-down");
  await page.locator("#group-trail strong").waitFor();
  assert.equal(queries.at(-1).group,"");
  assert.equal(await page.locator("#group-trail strong").textContent(),"Ungrouped");
  await page.click("#manage-groups");
  await page.click(".ge-remove");
  await page.click(".ge-footer .solid");
  await page.locator("#by-topic[aria-pressed=true]").waitFor();
  assert.deepEqual(edits[0].groups,[]);
  assert.deepEqual(edits[0].aliases,[{path:root,name:"Pippins"}]);
  assert.equal(queries.at(-1).group,undefined);
  assert.equal(await page.locator("#depth").isVisible(),true);
  await page.click("#by-project");
  await page.locator("#by-project[aria-pressed=true]").waitFor();
  assert.equal(await page.locator(".tile-name").textContent(),"Pippins");
  assert.deepEqual(errors,[]);
});
