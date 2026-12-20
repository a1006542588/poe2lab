let CRAFT_LIST = null;
async function ensureCraftingLoaded() {
  if (CRAFT_LIST !== null) { renderCrafting(); return; }
  const res = await fetch("/api/crafting").then(r => r.json());
  CRAFT_LIST = res.items || [];
  renderCrafting();
}
function renderCrafting() {
  if (!CRAFT_LIST) return;
  const kw = (document.getElementById("cr-kw").value || "").trim().toLowerCase();
  const cat = document.getElementById("cr-cat").value;
  const kws = kw ? kw.split(/\s+/).filter(Boolean) : [];
  const filtered = CRAFT_LIST.filter(c => {
    if (cat && c.category !== cat) return false;
    if (kws.length) {
      const hay = [c.name, c.name_en, c.category, c.restriction, c.summary_effect, ...(c.explicit_mods || []), c.description].join(" ").toLowerCase();
      if (!kws.every(k => hay.includes(k))) return false;
    }
    return true;
  });
  document.getElementById("cr-meta").textContent = `共 ${filtered.length} / ${CRAFT_LIST.length} 件常规工艺物品（含 27 种做装预兆与亵渎骨头）`;
  document.getElementById("cr-tbody").innerHTML = filtered.map(c => {
    const imgHtml = c.icon_web_path
      ? `<img src="${escAttr(c.icon_web_path)}" loading="lazy" alt="${escAttr(c.name)}" style="width:36px;height:36px;object-fit:contain;border-radius:6px;border:1px solid var(--border);background:var(--bg-deep);padding:3px;flex-shrink:0" />`
      : "";
    const detailLines = [...(c.explicit_mods || [])];
    if (c.description && !detailLines.includes(c.description)) detailLines.push(c.description);
    const detailHtml = detailLines.map(ln => `<div style="color:var(--mod-blue)">${escHtml(ln)}</div>`).join("") || `<div style="color:var(--muted)">${escHtml(c.summary_effect || "—")}</div>`;
    const sumHtml = c.summary_effect && !detailLines.join("").includes(c.summary_effect)
      ? `<div style="font-size:11.5px;color:var(--muted);margin-bottom:3px">${escHtml(c.summary_effect)}</div>`
      : "";
    const dropBadge = window.PoE2DropAtlas ? window.PoE2DropAtlas.renderBadgeHtml(c.name_en, c.name) : "";
    return `<tr>
      <td>
        <div style="display:flex;align-items:center;gap:9px">
          ${imgHtml}
          <div style="min-width:0">
            <strong style="color:var(--gold-strong)">${escHtml(c.name)}</strong>
            ${dropBadge ? `<div style="margin-top:3px">${dropBadge}</div>` : ""}
          </div>
        </div>
      </td>
      <td><span class="tag-pill">${escHtml(c.category || "")}</span></td>
      <td style="font-size:12px;color:var(--muted)">${escHtml(c.restriction || "—")}</td>
      <td>${sumHtml}${detailHtml}</td>
    </tr>`;
  }).join("");
}
