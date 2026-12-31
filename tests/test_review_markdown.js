// Run with node --test tests/test_review_markdown.js. No browser or workspace required.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");

class Node {
  constructor(tag) {
    this.tag = tag;
    this.children = [];
  }
  append(item) { this.children.push(item); }
  replaceChildren() { this.children = []; }
  set textContent(text) { this.children = [text]; }
  get textContent() { return this.children.map(x => x.textContent ?? x).join(""); }
  set innerHTML(_) { throw Error("Do not parse markup from a local note"); }
  all(tag) {
    return this.children.filter(x => x instanceof Node)
      .flatMap(x => x.tag === tag ? [x, ...x.all(tag)] : x.all(tag));
  }
}

const script = fs.readFileSync(path.join(__dirname, "../scripts/classification_review_ui/review-markdown.js"), "utf8");
const context = { document: {createElement: tag => new Node(tag)} };
vm.runInNewContext(script, context);
function preview(text) {
  const root = new Node("article");
  context.renderReviewMarkdown(root, text);
  return root;
}

test("a review preview keeps headings, mixed nested lists, quotes and paragraphs in order", () => {
  const root = preview([
    "### 오늘의 기록", "", "A **strong** point", "still here", "",
    "- Orchard", "  2. First", "  3. *Next*", "    - `leaf`", "- Field",
    "", "> Quoted", "> ~~old~~", "", "---", "###### End",
  ].join("\r\n"));
  assert.deepEqual(root.children.map(x => x.tag), ["h3", "p", "ul", "blockquote", "hr", "h6"]);
  assert.equal(root.all("h3")[0].textContent, "오늘의 기록");
  assert.equal(root.all("strong")[0].textContent, "strong");
  assert.equal(root.all("ol")[0].start, 2);
  assert.equal(root.all("ul")[0].children.length, 2);
  assert.equal(root.all("ol")[0].all("code")[0].textContent, "leaf");
  assert.equal(root.all("blockquote")[0].all("del")[0].textContent, "old");
  assert.equal(root.all("br").length, 2);
});

test("active markers are omitted while a fenced sample remains literal", () => {
  const marker = "<!-- research-notes-source-id: abcdef1234567890 -->";
  const code = marker + "\n~~~\n# Sample\n**bold**";
  const root = preview(marker + "\n<!-- research-notes-merge-above -->\n~~~~html\n" + code + "\n~~~~");
  assert.equal(root.children.length, 1);
  assert.equal(root.all("pre")[0].textContent, code);
  assert.equal(root.all("strong").length, 0);
});

test("long callouts render a full note with headings, lists, nested quotes, tables and code", () => {
  const lines = [
    ">", "> [!NOTE]", "> # Garden", ">", "> ", "> ### Tasks",
    ...Array.from({length: 500}, (_, i) => "> - Seed " + i),
    ">", "> | Plot | Count |", "> | --- | ---: |", "> | **East** | 12 |",
    ">", "> > [!quote]- **기록**", "> > 첫 줄", "> >", "> >", "> > 둘째 줄",
    ">", "> ~~~", "> # Code", "> [!note]", "> ~~~", ">", "", "End",
  ];
  const root = preview(lines.join("\n"));
  const [outer, inner] = root.all("blockquote");
  assert.deepEqual(root.children.map(x => x.tag), ["blockquote", "p"]);
  assert.equal(outer.children[0].className, "callout-label");
  assert.equal(outer.children[0].textContent, "NOTE");
  assert.equal(outer.all("h1")[0].textContent, "Garden");
  assert.equal(outer.all("h3")[0].textContent, "Tasks");
  assert.equal(outer.all("li").length, 500);
  assert.equal(outer.all("table")[0].all("strong")[0].textContent, "East");
  assert.equal(inner.children[0].className, "callout-label");
  assert.equal(inner.children[0].all("strong")[0].textContent, "기록");
  assert.deepEqual(inner.all("p").map(x => x.textContent), ["첫 줄", "둘째 줄"]);
  assert.equal(outer.all("br").length, 0);
  assert.equal(outer.all("pre")[0].textContent, "# Code\n[!note]");
});

test("deep quoting leaves the extra markers as text and empty quotes add no blank blocks", () => {
  const root = preview(">\n>\n\n" + ">".repeat(10000) + " Sample");
  assert.equal(root.all("blockquote").length, 4);
  assert.equal(root.textContent, ">".repeat(9996) + " Sample");
});

test("tables accept escaped separators and inline formatting", () => {
  const root = preview("| Column | Value |\n| --- | :---: |\n| a\\|b | **two** |\n\nText");
  assert.equal(root.all("th").length, 2);
  assert.deepEqual(root.all("td").map(x => x.textContent), ["a|b", "two"]);
  assert.equal(root.all("p")[0].textContent, "Text");
});

test("formatting respects literal paths, multiplication and inline code", () => {
  const root = preview("garden_field_notes.md _one_ 2 * 3 * 4 __two__ `**three**`");
  assert.equal(root.all("em")[0].textContent, "one");
  assert.equal(root.all("strong")[0].textContent, "two");
  assert.equal(root.textContent, "garden_field_notes.md one 2 * 3 * 4 two **three**");
});

test("raw tags, wiki images and URLs stay inert and switching items clears the old preview", () => {
  const root = preview('<img src=x> [sample](javascript:alert(1)) ![image](https://example.invalid/a) ![[a.png]]');
  assert.equal(root.all("img").length + root.all("a").length, 0);
  assert.match(root.textContent, /<img src=x>/);
  assert.deepEqual(root.all("span").map(x => x.textContent),
    ["sample (javascript:alert(1))", "image (https://example.invalid/a)", "a.png"]);
  context.renderReviewMarkdown(root, "Next");
  assert.equal(root.textContent, "Next");
});
