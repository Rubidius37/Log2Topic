// Read-only preview of a local note. Destinations are text, never active URLs.
function renderReviewMarkdown(container, text) {
  "use strict";

  function add(parent, tag, value) {
    const node = document.createElement(tag);
    if (value !== undefined) node.textContent = value;
    parent.append(node);
    return node;
  }

  // Prefer escaped punctuation and code to other formatting. Allow a pair of
  // parentheses inside a destination, e.g. "[sample](note(2).md)".
  const tokens = new RegExp([
    /\\(?<escaped>[\\`*_~[\]|])/,
    /(?<ticks>`{1,2})(?<code>.+?)\k<ticks>/,
    /!?\[(?<label>[^\][\n]*)\]\((?<url>[^()\n]*(?:\([^()\n]*\)[^()\n]*)*)\)/,
    /!?\[\[(?<wiki>[^\][\n]+)\]\]/,
    /(?<emphasis>\*\*|\*|~~)(?!\s)(?<body>[^*~]+?)(?<!\s)\k<emphasis>/,
    /(?<!\w)(?<underscore>__?)(?!\s)(?<word>[^_]+?)(?<!\s)\k<underscore>(?!\w)/,
  ].map(pattern => pattern.source).join("|"), "g");

  // Use fixed element names. Even raw HTML in a note only creates text nodes.
  function inline(parent, value) {
    let cursor = 0;
    for (const match of value.matchAll(tokens)) {
      if (match.index > cursor) parent.append(value.slice(cursor, match.index));
      const { escaped, ticks, code, label, url, wiki, emphasis, body, underscore, word } = match.groups;
      if (escaped) parent.append(escaped);
      else if (ticks) add(parent, "code", code);
      else if (emphasis === "~~") add(parent, "del", body);
      else if (emphasis || underscore) add(parent, (emphasis || underscore).length === 2 ? "strong" : "em", body || word);
      else {
        const ref = add(parent, "span");
        ref.className = "review-reference";
        if (wiki) ref.textContent = wiki;
        else ref.textContent = label ? label + " (" + url + ")" : url || match[0];
      }
      cursor = match.index + match[0].length;
    }
    if (cursor < value.length) parent.append(value.slice(cursor));
  }

  function cells(line) {
    const row = line.trim().replace(/^\||(?<!\\)\|$/g, "");
    return row.split(/(?<!\\)\|/).map(cell => cell.trim());
  }

  // Quoted notes can contain whole documents. Beyond four levels, keep
  // deeper quote markers as text to avoid unbounded nesting.
  function blocks(container, lines, depth) {
    const lists = [];
    let paragraph;
    for (let i = 0; i < lines.length; i++) {
      const line = lines[i];
      const trimmed = line.trim();
      const fence = trimmed.match(/^(`{3,}|~{3,})/);
      const heading = line.match(/^ {0,3}(#{1,6})\s+(.+)/);
      const item = line.match(/^(\s*)([-*+]|\d{1,9}[.)])\s+(.+)/);
      const rule = /^(?:-{3,}|\*{3,}|_{3,})$/.test(trimmed);
      if (depth === 0 && /^<!--\s*(?:[\w-]+-)?(?:source-id\s*:\s*[a-f0-9]{8,64}|merge-above)\s*-->$/i.test(trimmed)) continue;
      if (!trimmed) {
        paragraph = null;
        continue;
      }
      if (item && !rule) {
        paragraph = null;
        const indent = item[1].replace(/\t/g, "    ").length;
        const type = /^\d/.test(item[2]) ? "ol" : "ul";
        while (lists.length && lists.at(-1).indent > indent) lists.pop();
        if (lists.at(-1)?.indent === indent && lists.at(-1).type !== type) lists.pop();
        if (lists.at(-1)?.indent !== indent) {
          const node = add(lists.at(-1)?.last || container, type);
          if (type === "ol") node.start = parseInt(item[2], 10);
          lists.push({ indent, type, node });
        }
        const list = lists.at(-1);
        list.last = add(list.node, "li");
        inline(list.last, item[3]);
        continue;
      }
      if (lists.length && /^\s/.test(line) && !trimmed.startsWith(">") && !fence && !heading && !rule) {
        const last = lists.at(-1).last;
        add(last, "br");
        inline(last, trimmed);
        continue;
      }
      lists.length = 0;
      if (fence) {
        const start = ++i;
        const closing = new RegExp("^" + fence[1][0] + "{" + fence[1].length + ",}$");
        while (i < lines.length && !closing.test(lines[i].trim())) i++;
        add(add(container, "pre"), "code", lines.slice(start, i).join("\n"));
      } else if (heading) {
        inline(add(container, "h" + heading[1].length), heading[2]);
      } else if (rule) {
        add(container, "hr");
      } else if (depth < 4 && trimmed.startsWith(">")) {
        const quoted = [];
        do {
          quoted.push(lines[i++].replace(/^\s*> ?/, ""));
        } while (i < lines.length && /^\s*>/.test(lines[i]));
        i--;
        const first = quoted.findIndex(value => value.trim());
        if (first >= 0) {
          const quote = add(container, "blockquote");
          const callout = quoted[first].trim().match(/^\[!([\w-]+)\][+-]?(?:\s+(.+))?$/);
          if (callout) {
            const label = add(quote, "div");
            label.className = "callout-label";
            inline(label, callout[2] || callout[1]);
            quoted[first] = "";
          }
          blocks(quote, quoted, depth + 1);
        }
      } else if (line.includes("|") && lines[i + 1]?.includes("|") &&
                 cells(lines[i + 1]).every(cell => /^:?-{3,}:?$/.test(cell))) {
        const wrap = add(container, "div");
        wrap.className = "review-table";
        const table = add(wrap, "table");
        const head = add(add(table, "thead"), "tr");
        for (const cell of cells(line)) inline(add(head, "th"), cell);
        const body = add(table, "tbody");
        i++;
        while (lines[i + 1]?.includes("|")) {
          const row = add(body, "tr");
          for (const cell of cells(lines[++i])) inline(add(row, "td"), cell);
        }
      } else {
        if (paragraph) add(paragraph, "br");
        else paragraph = add(container, "p");
        inline(paragraph, line);
        continue;
      }
      paragraph = null;
    }
  }

  container.replaceChildren();
  blocks(container, text.replace(/\r\n?/g, "\n").split("\n"), 0);
}
