/* ==========================================================================
   PoE2 Lab · Unified Rich Markdown, Math, Flowchart & Long-Guide Reader
   Zero external CDN dependency (100% fast & offline-safe in CN).
   Preserves 100% of AI output content while structuring long answers cleanly.
   ========================================================================== */
(function (global) {
  "use strict";

  let _uidSeq = 0;

  function escHtml(s) {
    return String(s ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function safeUrl(raw) {
    const u = String(raw || "").trim();
    if (!u) return "";
    if (/^(https?:\/\/|\/|#)/i.test(u)) return u;
    return "";
  }

  /* ---- Built-in LaTeX-subset Math Renderer (fractions, scripts, symbols) ---- */
  function _readBraced(str, start) {
    if (str[start] !== "{") return null;
    let depth = 0;
    for (let i = start; i < str.length; i++) {
      if (str[i] === "{") depth++;
      else if (str[i] === "}") {
        depth--;
        if (depth === 0) return { content: str.slice(start + 1, i), end: i + 1 };
      }
    }
    return null;
  }

  function renderLatexToHtml(expr) {
    let s = String(expr || "").trim();
    if (!s) return "";

    function convert(tex) {
      let out = "";
      let i = 0;
      while (i < tex.length) {
        if (tex.startsWith("\\frac", i)) {
          let j = i + 5;
          while (j < tex.length && /\s/.test(tex[j])) j++;
          const num = _readBraced(tex, j);
          if (num) {
            let k = num.end;
            while (k < tex.length && /\s/.test(tex[k])) k++;
            const den = _readBraced(tex, k);
            if (den) {
              out += `<span class="md-frac"><span class="md-frac-num">${convert(num.content)}</span><span class="md-frac-den">${convert(den.content)}</span></span>`;
              i = den.end;
              continue;
            }
          }
        }
        if (tex.startsWith("\\sqrt", i)) {
          let j = i + 5;
          while (j < tex.length && /\s/.test(tex[j])) j++;
          const arg = _readBraced(tex, j);
          if (arg) {
            out += `√(${convert(arg.content)})`;
            i = arg.end;
            continue;
          }
        }
        if (tex.startsWith("\\text", i) || tex.startsWith("\\mathrm", i) || tex.startsWith("\\mathbf", i)) {
          const cmdLen = tex.startsWith("\\text", i) ? 5 : 7;
          let j = i + cmdLen;
          while (j < tex.length && /\s/.test(tex[j])) j++;
          const arg = _readBraced(tex, j);
          if (arg) {
            out += escHtml(arg.content);
            i = arg.end;
            continue;
          }
        }
        if (tex.startsWith("\\left", i)) {
          const ch = tex[i + 5] || "";
          if ("([|{".includes(ch)) {
            out += `<span class="md-paren">${escHtml(ch)}</span>`;
            i += 6;
            continue;
          }
          if (ch === ".") { i += 6; continue; }
        }
        if (tex.startsWith("\\right", i)) {
          const ch = tex[i + 6] || "";
          if (")]|}".includes(ch)) {
            out += `<span class="md-paren">${escHtml(ch)}</span>`;
            i += 7;
            continue;
          }
          if (ch === ".") { i += 7; continue; }
        }
        if (tex[i] === "\\") {
          const symMap = [
            ["\\%", "%"], ["\\times", "×"], ["\\div", "÷"], ["\\approx", "≈"],
            ["\\leq", "≤"], ["\\le", "≤"], ["\\geq", "≥"], ["\\ge", "≥"],
            ["\\neq", "≠"], ["\\ne", "≠"], ["\\cdot", "·"], ["\\pm", "±"],
            ["\\Rightarrow", "⇒"], ["\\rightarrow", "→"], ["\\to", "→"],
            ["\\infty", "∞"], ["\\alpha", "α"], ["\\beta", "β"], ["\\Delta", "Δ"],
            ["\\,", " "], ["\\;", " "], ["\\quad", "  "], ["\\\\", "<br/>"],
          ];
          let matched = false;
          for (const [k, v] of symMap) {
            if (tex.startsWith(k, i)) {
              out += v;
              i += k.length;
              matched = true;
              break;
            }
          }
          if (matched) continue;
        }
        if (tex[i] === "^" || tex[i] === "_") {
          const tag = tex[i] === "^" ? "sup" : "sub";
          const next = tex[i + 1];
          if (next === "{") {
            const grp = _readBraced(tex, i + 1);
            if (grp) {
              out += `<${tag}>${convert(grp.content)}</${tag}>`;
              i = grp.end;
              continue;
            }
          } else if (next && !/\s/.test(next)) {
            out += `<${tag}>${escHtml(next)}</${tag}>`;
            i += 2;
            continue;
          }
        }
        if (tex[i] === "\n") {
          out += " ";
          i++;
          continue;
        }
        out += escHtml(tex[i]);
        i++;
      }
      return out;
    }

    // Split multi-line equations cleanly when separated by explicit line breaks and trailing = or ≈
    const lines = s.split(/\n+/).map(x => x.trim()).filter(Boolean);
    if (lines.length > 1 && lines.every(l => l.length <= 60) && !lines.some(l => l.startsWith("×") || l.startsWith("≈") || l.startsWith("="))) {
      return lines.map(convert).join("<br/>");
    }
    return convert(lines.join(" "));
  }

  /* ---- Inline Markdown Formatter (code/math protected first) ---- */
  function formatInline(raw) {
    const tokens = [];
    const stash = (html) => {
      const key = `\u0000MDTOK${tokens.length}\u0000`;
      tokens.push(html);
      return key;
    };

    let s = String(raw ?? "");

    // 1) Inline code `...`
    s = s.replace(/`([^`\n]+)`/g, (_, code) => stash(`<code>${escHtml(code)}</code>`));

    // 2) Inline LaTeX \( ... \)
    s = s.replace(/\\\((.+?)\\\)/g, (_, tex) => stash(`<span class="md-math-inline">${renderLatexToHtml(tex)}</span>`));

    // 3) Inline images ![alt](url)
    s = s.replace(/!\[([^\]]*)\]\(([^)\s]+)\)/g, (_, alt, url) => {
      const safe = safeUrl(url);
      if (!safe) return escHtml(alt);
      return stash(`<img src="${escHtml(safe)}" alt="${escHtml(alt)}" loading="lazy" />`);
    });

    // 4) Inline links [text](url)
    s = s.replace(/\[([^\]]+)\]\(([^)\s]+)\)/g, (_, label, url) => {
      const safe = safeUrl(url);
      if (!safe) return escHtml(label);
      const isExt = /^https?:\/\//i.test(safe);
      const extAttr = isExt ? ' target="_blank" rel="noopener noreferrer"' : "";
      return stash(`<a class="md-link" href="${escHtml(safe)}"${extAttr}>${formatInlinePlain(label)}</a>`);
    });

    s = formatInlinePlain(s);

    // Restore stashed HTML tokens
    return s.replace(/\u0000MDTOK(\d+)\u0000/g, (_, idx) => tokens[Number(idx)] || "");
  }

  function formatInlinePlain(s) {
    return escHtml(s)
      .replace(/\*\*([\s\S]+?)\*\*/g, "<strong>$1</strong>")
      .replace(/~~([^~\n]+)~~/g, "<del>$1</del>")
      .replace(/(^|[^\w*])\*([^*\n]+)\*(?!\*)/g, "$1<em>$2</em>");
  }

  /* ---- Table Detection Helpers ---- */
  function isTableSepLine(line) {
    const t = line.trim();
    if (!t.includes("-")) return false;
    const stripped = t.replace(/^\||\|$/g, "");
    const parts = stripped.split("|").map(x => x.trim());
    return parts.length >= 2 && parts.every(p => /^:?-{2,}:?$/.test(p));
  }

  function splitTableRow(line) {
    let t = line.trim();
    if (t.startsWith("|")) t = t.slice(1);
    if (t.endsWith("|")) t = t.slice(0, -1);
    // Split on unescaped pipe
    const cells = [];
    let cur = "";
    for (let i = 0; i < t.length; i++) {
      if (t[i] === "\\" && t[i + 1] === "|") {
        cur += "|";
        i++;
      } else if (t[i] === "|") {
        cells.push(cur.trim());
        cur = "";
      } else {
        cur += t[i];
      }
    }
    cells.push(cur.trim());
    return cells;
  }

  function parseAligns(sepLine) {
    return splitTableRow(sepLine).map(c => {
      const left = c.startsWith(":");
      const right = c.endsWith(":");
      if (left && right) return "center";
      if (right) return "right";
      return "left";
    });
  }

  function looksLikeFlowchart(code, lang) {
    const l = (lang || "").toLowerCase();
    if (l && l !== "text" && l !== "txt" && l !== "plain" && l !== "ascii" && l !== "diagram") return false;
    return /[↓↑→←├─└─┌─│▼▶]/.test(code);
  }

  /* ---- Core Block Parser ---- */
  function parseBlocks(mdText) {
    const lines = String(mdText || "").replace(/\r\n?/g, "\n").split("\n");
    const blocks = [];
    let i = 0;

    while (i < lines.length) {
      const raw = lines[i];
      const trimmed = raw.trim();

      if (!trimmed) {
        i++;
        continue;
      }

      // 1) Fenced code block ```lang
      const fenceMatch = raw.match(/^\s*(`{3,}|~{3,})\s*([^\s`]*)\s*$/);
      if (fenceMatch) {
        const marker = fenceMatch[1][0];
        const markerLen = fenceMatch[1].length;
        const lang = fenceMatch[2] || "";
        const codeLines = [];
        i++;
        while (i < lines.length) {
          const closeRe = new RegExp(`^\\s*${marker}{${markerLen},}\\s*$`);
          if (closeRe.test(lines[i])) {
            i++;
            break;
          }
          codeLines.push(lines[i]);
          i++;
        }
        blocks.push({ type: "code", lang, content: codeLines.join("\n") });
        continue;
      }

      // 2) Display Math block \[ ... \] or $$ ... $$
      if (trimmed === "\\[" || trimmed.startsWith("\\[")) {
        if (trimmed.endsWith("\\]") && trimmed.length > 4) {
          blocks.push({ type: "math", content: trimmed.slice(2, -2).trim() });
          i++;
          continue;
        }
        const mLines = [];
        const firstRest = trimmed.slice(2).trim();
        if (firstRest) mLines.push(firstRest);
        i++;
        while (i < lines.length) {
          const curT = lines[i].trim();
          if (curT === "\\]" || curT.endsWith("\\]")) {
            const before = curT.slice(0, -2).trim();
            if (before) mLines.push(before);
            i++;
            break;
          }
          mLines.push(lines[i]);
          i++;
        }
        blocks.push({ type: "math", content: mLines.join("\n").trim() });
        continue;
      }

      if (trimmed === "$$" || trimmed.startsWith("$$")) {
        if (trimmed.endsWith("$$") && trimmed.length > 4) {
          blocks.push({ type: "math", content: trimmed.slice(2, -2).trim() });
          i++;
          continue;
        }
        const mLines = [];
        const firstRest = trimmed.slice(2).trim();
        if (firstRest) mLines.push(firstRest);
        i++;
        while (i < lines.length) {
          const curT = lines[i].trim();
          if (curT === "$$" || curT.endsWith("$$")) {
            const before = curT.slice(0, -2).trim();
            if (before) mLines.push(before);
            i++;
            break;
          }
          mLines.push(lines[i]);
          i++;
        }
        blocks.push({ type: "math", content: mLines.join("\n").trim() });
        continue;
      }

      // 3) Heading # .. ######
      const hm = raw.match(/^\s*(#{1,6})\s+(.+?)\s*#*$/);
      if (hm) {
        blocks.push({ type: "heading", level: hm[1].length, text: hm[2].trim() });
        i++;
        continue;
      }

      // 4) Horizontal rule --- / *** / ___
      if (/^\s*([-*_])(?:\s*\1){2,}\s*$/.test(raw)) {
        blocks.push({ type: "hr" });
        i++;
        continue;
      }

      // 5) Markdown table (header line + |---| separator line)
      if (raw.includes("|") && i + 1 < lines.length && isTableSepLine(lines[i + 1])) {
        const headers = splitTableRow(raw);
        const aligns = parseAligns(lines[i + 1]);
        const rows = [];
        i += 2;
        while (i < lines.length) {
          const rLine = lines[i];
          if (!rLine.trim() || !rLine.includes("|")) break;
          if (isTableSepLine(rLine)) { i++; continue; }
          rows.push(splitTableRow(rLine));
          i++;
        }
        blocks.push({ type: "table", headers, aligns, rows });
        continue;
      }

      // 6) Blockquote > ...
      if (/^\s*>\s?/.test(raw)) {
        const qLines = [];
        while (i < lines.length && /^\s*>\s?/.test(lines[i])) {
          qLines.push(lines[i].replace(/^\s*>\s?/, ""));
          i++;
        }
        blocks.push({ type: "quote", content: qLines.join("\n") });
        continue;
      }

      // 7) List (ul or ol, with nested indentation support)
      if (/^\s*(?:[-*+•]\s+|\d+[.)]\s+)/.test(raw)) {
        const items = [];
        while (i < lines.length) {
          const l = lines[i];
          if (!l.trim()) {
            // Peek ahead: if next non-empty line is another list item at same/deeper indent, keep going? Break for crisp separation.
            break;
          }
          const m = l.match(/^(\s*)(?:([-*+•])|(\d+)[.)])\s+(.+)$/);
          if (m) {
            items.push({
              indent: m[1].replace(/\t/g, "  ").length,
              ordered: Boolean(m[3]),
              text: m[4].trim(),
            });
            i++;
          } else if (/^\s{2,}\S/.test(l) && items.length) {
            // Continuation line indented inside previous list item
            items[items.length - 1].text += "\n" + l.trim();
            i++;
          } else {
            break;
          }
        }
        blocks.push({ type: "list", items });
        continue;
      }

      // 8) Paragraph (merge adjacent plain text lines until blank line or block starter)
      const pLines = [trimmed];
      i++;
      while (i < lines.length) {
        const nextRaw = lines[i];
        const nextT = nextRaw.trim();
        if (!nextT) break;
        if (
          /^\s*(`{3,}|~{3,})/.test(nextRaw) ||
          /^\s*#{1,6}\s+/.test(nextRaw) ||
          /^\s*([-*_])(?:\s*\1){2,}\s*$/.test(nextRaw) ||
          /^\s*>\s?/.test(nextRaw) ||
          /^\s*(?:[-*+•]\s+|\d+[.)]\s+)/.test(nextRaw) ||
          nextT.startsWith("\\[") ||
          nextT.startsWith("$$") ||
          (nextRaw.includes("|") && i + 1 < lines.length && isTableSepLine(lines[i + 1]))
        ) {
          break;
        }
        pLines.push(nextT);
        i++;
      }
      blocks.push({ type: "paragraph", text: pLines.join("\n") });
    }

    return blocks;
  }

  /* ---- Render Individual Block to HTML ---- */
  function renderListBlock(items) {
    let html = "";
    const stack = []; // [{ tag: 'ul'|'ol', indent: number }]

    for (const it of items) {
      const tag = it.ordered ? "ol" : "ul";
      while (stack.length && it.indent < stack[stack.length - 1].indent) {
        html += `</${stack.pop().tag}>`;
      }
      if (!stack.length || it.indent > stack[stack.length - 1].indent) {
        html += `<${tag}>`;
        stack.push({ tag, indent: it.indent });
      } else if (stack[stack.length - 1].tag !== tag) {
        html += `</${stack.pop().tag}><${tag}>`;
        stack.push({ tag, indent: it.indent });
      }
      const rendered = it.text.split("\n").map(formatInline).join("<br/>");
      html += `<li>${rendered}</li>`;
    }
    while (stack.length) {
      html += `</${stack.pop().tag}>`;
    }
    return html;
  }

  function renderBlock(blk, stats) {
    if (blk.type === "hr") return `<hr class="md-hr" />`;

    if (blk.type === "paragraph") {
      const raw = blk.text;
      const isWarn = /^(?:\*\*)?(?:资料边界|避坑|注意|警告|风险|红线|千万别)[：:]/.test(raw);
      const isInfo = /^(?:\*\*)?(?:核心结论|一句话总结|机制要点|总结|提示)[：:]/.test(raw);
      const cls = isWarn ? ' class="md-callout warn"' : (isInfo ? ' class="md-callout"' : "");
      const body = raw.split("\n").map(formatInline).join("<br/>");
      return `<p${cls}>${body}</p>`;
    }

    if (blk.type === "quote") {
      const inner = parseBlocks(blk.content).map(b => renderBlock(b, stats)).join("");
      return `<blockquote class="md-quote">${inner || formatInline(blk.content)}</blockquote>`;
    }

    if (blk.type === "list") {
      return renderListBlock(blk.items);
    }

    if (blk.type === "math") {
      stats.formulas++;
      return `<div class="md-math-block">${renderLatexToHtml(blk.content)}</div>`;
    }

    if (blk.type === "code") {
      const isFlow = looksLikeFlowchart(blk.content, blk.lang);
      if (isFlow) stats.flows++;
      const label = isFlow ? "⚡ 机制流程图" : (blk.lang ? blk.lang.toUpperCase() : "代码 / 文本");
      const cls = isFlow ? "md-flow-card" : "md-code-block";
      return (
        `<div class="${cls}">` +
        `<div class="md-code-hdr"><span>${escHtml(label)}</span><button type="button" class="md-code-copy" data-md-copy-code>复制</button></div>` +
        `<pre><code>${escHtml(blk.content)}</code></pre>` +
        `</div>`
      );
    }

    if (blk.type === "table") {
      stats.tables++;
      const colCount = blk.headers.length;
      const kvClass = colCount === 2 ? " md-table-kv" : "";
      const thead =
        "<thead><tr>" +
        blk.headers
          .map((h, idx) => {
            const al = blk.aligns[idx] || "left";
            const st = al !== "left" ? ` style="text-align:${al}"` : "";
            return `<th scope="col"${st}>${formatInline(h)}</th>`;
          })
          .join("") +
        "</tr></thead>";
      const tbody =
        "<tbody>" +
        blk.rows
          .map(row => {
            const cells = [];
            for (let c = 0; c < colCount; c++) {
              const al = blk.aligns[c] || "left";
              const st = al !== "left" ? ` style="text-align:${al}"` : "";
              cells.push(`<td${st}>${formatInline(row[c] ?? "")}</td>`);
            }
            return `<tr>${cells.join("")}</tr>`;
          })
          .join("") +
        "</tbody>";
      return `<div class="md-table-wrap" tabindex="0" role="region" aria-label="数据表"><table class="md-table${kvClass}">${thead}${tbody}</table></div>`;
    }

    if (blk.type === "heading") {
      const lvl = Math.min(6, Math.max(1, blk.level));
      const idAttr = blk._id ? ` id="${escHtml(blk._id)}"` : "";
      return `<h${lvl}${idAttr}>${formatInline(blk.text)}</h${lvl}>`;
    }

    return "";
  }

  /* ---- Strip duplicate H1 & detect chapter structure ---- */
  function cleanPlainTitle(text) {
    return String(text || "")
      .replace(/`([^`]+)`/g, "$1")
      .replace(/\*\*([^*]+)\*\*/g, "$1")
      .replace(/\[([^\]]+)\]\([^)]+\)/g, "$1")
      .trim();
  }

  function render(md, options) {
    const opts = options || {};
    const prefix = opts.idPrefix || `mdr${++_uidSeq}`;
    const rawMd = String(md || "");
    let blocks = parseBlocks(rawMd);

    // Detect leading document H1 (when first block is H1)
    let extractedTitle = "";
    if (blocks.length && blocks[0].type === "heading" && blocks[0].level === 1) {
      extractedTitle = cleanPlainTitle(blocks[0].text);
      if (opts.stripLeadingTitle) {
        blocks = blocks.slice(1);
      }
    }

    // Count headings by level to decide chapter split level
    const h1Count = blocks.filter(b => b.type === "heading" && b.level === 1).length;
    const h2Count = blocks.filter(b => b.type === "heading" && b.level === 2).length;
    const chapterLevel = h1Count >= 2 ? 1 : (h2Count >= 3 ? 2 : 0);

    const minChapters = opts.minChapters != null ? opts.minChapters : 3;
    const minChars = opts.minChars != null ? opts.minChars : 900;
    const enableSections =
      opts.structureSections !== false &&
      chapterLevel > 0 &&
      (chapterLevel === 1 ? h1Count : h2Count) >= minChapters &&
      rawMd.length >= minChars;

    const toc = [];
    const stats = {
      chars: rawMd.replace(/\s+/g, "").length,
      chapters: 0,
      tables: 0,
      flows: 0,
      formulas: 0,
      readMin: Math.max(1, Math.round(rawMd.replace(/\s+/g, "").length / 450)),
    };

    let hSeq = 0;
    let html = "";

    if (!enableSections) {
      for (const blk of blocks) {
        if (blk.type === "heading") {
          blk._id = `${prefix}-h${++hSeq}`;
          if (blk.level <= 3) {
            toc.push({ id: blk._id, level: blk.level, text: cleanPlainTitle(blk.text), isChapter: blk.level <= 2 });
          }
        }
        html += renderBlock(blk, stats);
      }
      return { html, toc, stats, extractedTitle, structured: false };
    }

    // Group blocks into intro + chapter cards
    const introBlocks = [];
    const sections = [];
    let curSec = null;

    for (const blk of blocks) {
      if (blk.type === "heading" && blk.level === chapterLevel) {
        // Trim trailing HR right before a new chapter card
        const prevList = curSec ? curSec.blocks : introBlocks;
        while (prevList.length && prevList[prevList.length - 1].type === "hr") {
          prevList.pop();
        }
        const secId = `${prefix}-sec${sections.length + 1}`;
        curSec = { id: secId, index: sections.length + 1, title: blk.text, blocks: [] };
        sections.push(curSec);
      } else if (curSec) {
        curSec.blocks.push(blk);
      } else {
        introBlocks.push(blk);
      }
    }

    // Trim trailing HR inside last section
    for (const sec of sections) {
      while (sec.blocks.length && sec.blocks[sec.blocks.length - 1].type === "hr") {
        sec.blocks.pop();
      }
    }

    stats.chapters = sections.length;

    let bodyHtml = "";
    if (introBlocks.length) {
      const introInner = introBlocks
        .map(b => {
          if (b.type === "heading") b._id = `${prefix}-h${++hSeq}`;
          return renderBlock(b, stats);
        })
        .join("");
      bodyHtml += `<div class="md-intro-lead">${introInner}</div>`;
    }

    for (const sec of sections) {
      const cleanTitle = cleanPlainTitle(sec.title);
      toc.push({ id: sec.id, level: 1, text: cleanTitle, isChapter: true, index: sec.index });

      const innerParts = [];
      for (const b of sec.blocks) {
        if (b.type === "heading") {
          b._id = `${prefix}-h${++hSeq}`;
          if (b.level <= chapterLevel + 1) {
            toc.push({ id: b._id, level: 2, text: cleanPlainTitle(b.text), isChapter: false, parentId: sec.id });
          }
          // Shift visual heading level smoothly inside chapter card so subheadings stay h3/h4
          const shifted = { ...b, level: Math.min(5, Math.max(3, b.level - chapterLevel + 2)) };
          innerParts.push(renderBlock(shifted, stats));
        } else {
          innerParts.push(renderBlock(b, stats));
        }
      }

      const numLabel = String(sec.index).padStart(2, "0");
      const bodyId = `${sec.id}-body`;
      bodyHtml +=
        `<section class="md-sec" id="${escHtml(sec.id)}">` +
        `<div class="md-sec-hdr" data-md-sec-hdr>` +
        `<div class="md-sec-hdr-main">` +
        `<span class="md-sec-num">${numLabel}</span>` +
        `<h2 class="md-sec-title">${formatInline(sec.title)}</h2>` +
        `</div>` +
        `<button type="button" class="md-sec-toggle" data-md-sec-toggle aria-expanded="true" aria-controls="${escHtml(bodyId)}">收起</button>` +
        `</div>` +
        `<div class="md-sec-body" id="${escHtml(bodyId)}">${innerParts.join("")}</div>` +
        `</section>`;
    }

    // Optional inline quick-jump outline bar (used in main chat bubbles)
    let inlineBarHtml = "";
    if (opts.inlineOutline && sections.length >= minChapters) {
      const statParts = [`共 ${sections.length} 章`];
      if (stats.tables > 0) statParts.push(`${stats.tables} 张数据表`);
      if (stats.flows > 0) statParts.push(`${stats.flows} 张流程图`);
      statParts.push(`约 ${stats.chars >= 1000 ? (stats.chars / 1000).toFixed(1) + "k" : stats.chars} 字`);

      const chips = sections
        .map(s => `<button type="button" class="md-toc-chip" data-md-jump="${escHtml(s.id)}" title="${escHtml(cleanPlainTitle(s.title))}">${escHtml(cleanPlainTitle(s.title))}</button>`)
        .join("");

      inlineBarHtml =
        `<div class="md-inline-bar" data-md-inline-bar>` +
        `<div class="md-inline-bar-top">` +
        `<span class="md-inline-stats">📑 章节导航 · ${escHtml(statParts.join(" · "))}</span>` +
        `<div class="md-inline-actions">` +
        `<button type="button" class="md-mini-btn" data-md-toggle-all aria-expanded="true">折叠全部</button>` +
        `<button type="button" class="md-mini-btn" data-md-copy-all>复制全文</button>` +
        `</div>` +
        `</div>` +
        `<div class="md-toc-chips">${chips}</div>` +
        `</div>`;
    }

    return {
      html: inlineBarHtml + bodyHtml,
      toc,
      stats,
      extractedTitle,
      structured: true,
    };
  }

  /* ---- Collapsible Chapter Helpers (supports hidden="until-found" for Ctrl+F) ---- */
  function setSectionOpen(secEl, isOpen) {
    if (!secEl) return;
    const body = secEl.querySelector(":scope > .md-sec-body");
    const btn = secEl.querySelector(":scope > .md-sec-hdr [data-md-sec-toggle]");
    if (!body) return;
    if (isOpen) {
      body.hidden = false;
      body.removeAttribute("hidden");
      secEl.classList.remove("is-collapsed");
      if (btn) {
        btn.setAttribute("aria-expanded", "true");
        btn.textContent = "收起";
      }
    } else {
      body.setAttribute("hidden", "until-found");
      secEl.classList.add("is-collapsed");
      if (btn) {
        btn.setAttribute("aria-expanded", "false");
        btn.textContent = "展开";
      }
    }
  }

  function syncToggleAllBtn(rootEl) {
    const toggleAllBtn = rootEl.querySelector("[data-md-toggle-all]");
    if (!toggleAllBtn) return;
    const secs = Array.from(rootEl.querySelectorAll(".md-sec"));
    if (!secs.length) return;
    const allOpen = secs.every(s => !s.classList.contains("is-collapsed"));
    toggleAllBtn.setAttribute("aria-expanded", allOpen ? "true" : "false");
    toggleAllBtn.textContent = allOpen ? "折叠全部" : "展开全部";
  }

  function jumpToTarget(rootEl, targetId, scrollContainer) {
    const target = rootEl.querySelector("#" + CSS.escape(targetId)) || document.getElementById(targetId);
    if (!target) return;
    const parentSec = target.closest(".md-sec");
    if (parentSec && parentSec.classList.contains("is-collapsed")) {
      setSectionOpen(parentSec, true);
      syncToggleAllBtn(rootEl);
    }
    if (scrollContainer && scrollContainer !== window && scrollContainer !== document.documentElement) {
      const cRect = scrollContainer.getBoundingClientRect();
      const tRect = target.getBoundingClientRect();
      const top = scrollContainer.scrollTop + (tRect.top - cRect.top) - 12;
      scrollContainer.scrollTo({ top: Math.max(0, top), behavior: "smooth" });
    } else {
      target.scrollIntoView({ behavior: "smooth", block: "start" });
    }
  }

  function bind(rootEl, options) {
    if (!rootEl) return;
    rootEl._mdOpts = options || {};
    if (rootEl.dataset.mdBound === "1") return;
    rootEl.dataset.mdBound = "1";

    // Ctrl+F find-in-page auto-expands collapsed sections (beforematch)
    rootEl.addEventListener("beforematch", (e) => {
      const sec = e.target.closest ? e.target.closest(".md-sec") : null;
      if (sec) {
        setSectionOpen(sec, true);
        syncToggleAllBtn(rootEl);
      }
    });

    rootEl.addEventListener("click", (e) => {
      const opts = rootEl._mdOpts || {};
      // 1) Section toggle button or header bar click
      const hdr = e.target.closest("[data-md-sec-hdr]");
      if (hdr && rootEl.contains(hdr)) {
        // Don't double-trigger if user clicked a link inside heading
        if (e.target.closest("a")) return;
        const sec = hdr.closest(".md-sec");
        if (sec) {
          setSectionOpen(sec, sec.classList.contains("is-collapsed"));
          syncToggleAllBtn(rootEl);
        }
        return;
      }

      // 2) Toggle all sections button
      const toggleAll = e.target.closest("[data-md-toggle-all]");
      if (toggleAll && rootEl.contains(toggleAll)) {
        const secs = Array.from(rootEl.querySelectorAll(".md-sec"));
        const shouldOpen = toggleAll.getAttribute("aria-expanded") !== "true";
        secs.forEach(s => setSectionOpen(s, shouldOpen));
        syncToggleAllBtn(rootEl);
        return;
      }

      // 3) Quick jump chip
      const jumpBtn = e.target.closest("[data-md-jump]");
      if (jumpBtn && rootEl.contains(jumpBtn)) {
        const id = jumpBtn.getAttribute("data-md-jump");
        if (id) jumpToTarget(rootEl, id, opts.scrollContainer || null);
        return;
      }

      // 4) Copy code / flowchart block
      const copyCodeBtn = e.target.closest("[data-md-copy-code]");
      if (copyCodeBtn && rootEl.contains(copyCodeBtn)) {
        const pre = copyCodeBtn.closest(".md-code-block, .md-flow-card")?.querySelector("pre");
        if (pre && navigator.clipboard) {
          navigator.clipboard.writeText(pre.textContent || "").then(() => {
            const old = copyCodeBtn.textContent;
            copyCodeBtn.textContent = "✓ 已复制";
            setTimeout(() => { copyCodeBtn.textContent = old; }, 1400);
          }).catch(() => {});
        }
        return;
      }

      // 5) Copy full markdown
      const copyAllBtn = e.target.closest("[data-md-copy-all]");
      if (copyAllBtn && rootEl.contains(copyAllBtn)) {
        const txt = opts.rawMd || rootEl.innerText || "";
        if (navigator.clipboard) {
          navigator.clipboard.writeText(txt).then(() => {
            const old = copyAllBtn.textContent;
            copyAllBtn.textContent = "✓ 已复制全文";
            setTimeout(() => { copyAllBtn.textContent = old; }, 1600);
          }).catch(() => {});
        }
      }
    });
  }

  global.PoE2Markdown = {
    render,
    bind,
    setSectionOpen,
    syncToggleAllBtn,
    jumpToTarget,
    renderLatexToHtml,
    cleanPlainTitle,
  };
})(window);
