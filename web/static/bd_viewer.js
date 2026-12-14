/* 1.0 作者规划、临时角色与本地指南共用只读预览。 */
const BD_PREVIEWS = {
  'ref10-bind_spectre':[5,19,12,125,8], 'ref10-blade_of_night':[1,14,11,111,8],
  'ref10-explosive_grenade':[1,14,7,111,8], 'ref10-galvanic_rounds':[3,16,7,123,8],
  'ref10-lightning_arrow':[4,14,10,122,8], 'ref10-poisonburst_arrow':[3,19,10,124,8],
  'ref10-skeletal_arsonist':[4,19,12,122,8]
};
const BdViewer = (() => {
  const e = escHtml, a = escAttr;
  const box = document.createElement('dialog');
  box.id = 'bd-viewer'; box.setAttribute('aria-label','构筑详卡');
  document.body.appendChild(box);
  let book, draft, idx, tab, step, weapon, graph, request = 0;
  const current = () => book.stages[idx];
  const text = m => String(m?.text ?? m ?? '');
  const icon = path => /^\/(?:base-images|skill-icons|unique-images)\/[\w-]+\.webp$/i.test(path) ? `<img loading="lazy" alt="" src="${a(path)}">` : '';
  const dbLink = url => /^https:\/\/poe2db\.tw\/cn\/[\w.%_-]+$/.test(url) ? `<a href="${a(url)}" target="_blank" rel="noopener noreferrer">图鉴 ↗</a>` : '';
  const isGear = it => !/^(Charm|Flask|TreeSocket|Jewel|珠宝|药剂|护符)/i.test(it.slot_raw||it.slot||'') && (!it.kind||it.kind==='equipment');
  const stageName = x => ({Campaign:'剧情',Mapping:'异界',Endgame:'终局',Leveling:'升级',Early:'前期',Mid:'中期',Late:'后期','Early Mapping':'异界前期','Min Max':'毕业优化',Hybrid:'混合防御','Hybrid Crit':'混合暴击','CI Endgame':'CI 终局','Campaign Crossbow':'剧情 · 战弩','Campaign Minions (level 52)':'剧情 · 52 级转召唤','Early Spark Minions':'前期 · 电火花召唤',Tactician:'战术家'})[x]||x;
  const gemName = g => g.name==='震爆弹药' ? `${g.name} · ${g.name_en}` : g.name;
  const btn = (action,label,cls='btn') => `<button type="button" class="${cls}" onclick="BdViewer.${action}">${label}</button>`;
  const closeBtn = () => btn('close()', '← 返回');
  function strip(v, isLive = false) {
    const labels = isLive ? ['实装角色','装备·珠宝','技能组','主树 / 升华'] : ['阶段','物品','技能组','主树 / 升华'];
    return `<div class="bd-pob-strip" title="${isLive ? 'poe.ninja 1.0 天梯头部角色完整实装（含装备/珠宝/药剂/技能/完整天赋盘）' : '末阶段规划 · 含药剂、护符与珠宝，天赋按第一武器组显示'}">${labels.map((k,i)=>`<div class="bd-pob-cell"><span class="bd-pob-k">${k}</span><span class="bd-pob-v">${i===0&&isLive?'天梯实录':(i===3?v[3]+' / '+v[4]:v[i])}</span></div>`).join('')}</div>`;
  }
  function show(html) {
    box.innerHTML = html;
    if (!box.open) box.showModal();
    box.scrollTop = 0;
  }
  box.addEventListener('close',()=>{if(!box.open){request++;box.innerHTML='';book=null;}});
  const close = () => box.close();
  const error = err => show(`<div class="pg-hdr">${closeBtn()}${e(err.message || err)}</div>`);
  async function read(url,options) {
    const res = await fetch(url,options); const data = await res.json();
    if (!res.ok) throw Error(data.detail || '读取失败');
    return data;
  }
  async function start(load) {
    const ticket = ++request;
    show(`<div class="pg-hdr">${closeBtn()}正在加载装备和天赋…</div>`);
    try {
      const [data,g] = await Promise.all([load(),graph || read('/api/passive_graph')]);
      if (ticket !== request || !box.open) return;
      validate(data);
      if(data.local)pinDraft(data);
      graph=g;book=data;tab='overview';stage(0);
    } catch(err) { if (ticket===request) error(err); }
  }
  function validate(data) {
    const list=(x,max)=>Array.isArray(x)&&x.length<=max;
    const ids=x=>list(x,500)&&x.every(k=>/^\d{1,8}$/.test(k));
    const invalid=()=>{throw Error('指南格式不正确，请检查装备、技能组和天赋节点。');};
    if(typeof data.title!=='string'||!list(data.stages,30)||!data.stages.length)invalid();
    for(const s of data.stages){
      if(typeof s?.title!=='string'||!ids(s.tree?.passives)||!ids(s.tree?.ascendancy_passives)||!list(s.items,120)||!list(s.steps,40)||!s.steps[s.step??0])invalid();
      if(s.guide && (!list(s.guide,60)||s.guide.some(x=>!list(x,2)||x.some(v=>typeof v!=='string'))))invalid();
      for(const t of s.steps)if(!list(t?.groups,64)||t.groups.some(g=>!list(g,20)||g.some(v=>typeof v?.name!=='string')))invalid();
      for(const it of s.items){
        if(!it||typeof it.base!=='string'||!list(it.explicits||[],64)||(it.explicits||[]).some(m=>typeof m?.text!=='string'))invalid();
        for(const key of ['implicits','runes','special','unique_mods'])if(it[key]&&!list(it[key],64))invalid();
      }
    }
  }
  function open(id) {
    const b = (typeof META_BUILDS_MAP !== 'undefined' && META_BUILDS_MAP[id]) || null;
    if (!Object.hasOwn(BD_PREVIEWS, id) && !b?.preview_counts) return;
    const isNinja = b?.reference_type === 'poe.ninja 天梯实装' || b?.guide_source?.platform === 'poe.ninja';
    const lbl = isNinja
      ? `poe.ninja 1.0 实时天梯 · ${b.guide_source?.author || ''} · ${b.guide_source?.date || ''}`
      : `Maxroll · ${b?.guide_source?.author || ''} · ${b?.guide_source?.date || ''} · 作者规划`;
    return start(async()=>({ ...await read(`/static/bd/${id}.json?v=2`), title:b?.title || id, ref:b, label:lbl }));
  }
  async function loadIntoWorkbench() {
    if (!book?.pob2_code) return;
    try {
      const resp = await fetch('/api/pob/import', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({ code: book.pob2_code }),
      });
      const data = await resp.json();
      if (!resp.ok) throw Error(data.detail || '导入天赋构筑台失败');
      if (typeof savePob2Profile === 'function') savePob2Profile(data);
      else window.POB2_PROFILE = data;
      const st0 = current();
      close();
      switchWorkspace('tree');
      const lvInp = document.getElementById('pob-calc-level');
      if (lvInp && st0?.level) lvInp.value = String(st0.level);
      const skInp = document.getElementById('pob-calc-skill-inp');
      if (skInp) skInp.value = st0?.steps?.[0]?.groups?.[0]?.[0]?.name || data.skills?.[0]?.gems?.[0]?.name || '';
      const applyOnceReady = () => {
        if (typeof TREE !== 'undefined' && TREE.loaded) {
          if (typeof applyLoadedPob2ToTree === 'function') applyLoadedPob2ToTree();
          if (typeof renderPobWorkbench === 'function') renderPobWorkbench();
          if (typeof schedulePobLiveCalc === 'function') schedulePobLiveCalc(true);
        } else {
          setTimeout(applyOnceReady, 150);
        }
      };
      setTimeout(applyOnceReady, 120);
    } catch (err) {
      alert('载入天赋构筑台失败：' + (err.message || err));
    }
  }
  // Published plans use the plaza's full-page renderer. Keep the original item for the forge.
  function prepareShare(share) {
    validate({title:share.title,stages:share.guide.stages});
    for (const [idx,s] of share.guide.stages.entries()) {
      s.stage=idx+1;
      s.passive_count=s.tree.passives.length;
      s.items=s.items.map(it=>{
        const mods=it.explicits||[];
        const pre=mods.filter(m=>m.affix_type==='前缀'),suf=mods.filter(m=>m.affix_type==='后缀');
        const priority=it.priority || (['主手','胸甲','鞋子'].includes(it.slot)?'high':
          ['头盔','手套','腰带','副手'].includes(it.slot)?'medium':'low');
        return {...it,planItem:it,priority,priority_label:'目标装备',
          priority_reason:it.priority_reason||it.requirements||'按当前抗性与属性缺口选配',
          prefixes_parsed:pre,suffixes_parsed:suf,prefixes:pre.map(text),suffixes:suf.map(text),
          explicits:mods.map(text),craft_tip:advice(it),
          obtain:it.obtain||`按「${it.base}」查找掉落或交易，核对需求和物等。${it.requirements||''}`};
      });
      s.skill_groups=s.steps[s.step??0].groups.filter(g=>g.length).map((g,i)=>({
        label:gemName(g[0]),priority:i===0?'high':'medium',priority_label:i?'配合技能':'主力技能',gems:g,
      }));
    }
  }
  async function loadGraph() {
    graph ||= await read('/api/passive_graph');
  }
  function local() {
    const input=document.createElement('input');input.type='file';input.accept='.json';
    input.onchange=()=>start(async()=>{
      const file=input.files[0]; if (!file || file.size>3000000) throw Error('请选择 3 MB 以内的指南 JSON');
      const data=JSON.parse(await file.text());
      if (data.format!=='poe2lab-guide-1') throw Error('请选择本站导出的分阶段指南文件');
      return {local:true,title:data.title,stages:data.stages,summary:data.summary,label:'本地草稿 · 未发布 · 待游戏实测'};
    });input.click();
  }
  function pinDraft(data){
    draft=data;
    const root=document.getElementById('plaza-local');
    if(!data){root.replaceChildren();return;}
    const last=data.stages.at(-1),t=last.tree;
    const chips=[data.label,`${data.stages.length} 阶段`,[t.class,t.ascendancy].filter(Boolean).join(' · '),
      `末阶段 ${last.items.length} 件目标物品`,`主树 / 升华 ${t.passives.length} / ${t.ascendancy_passives.length}`];
    root.innerHTML=`<article class="plaza-card featured" style="margin-bottom:14px">
      <div class="bd-tools">${chips.map(label=>`<span class="tag-pill">${e(label)}</span>`).join('')}</div>
      <strong style="color:var(--gold-strong);font-size:16px">${e(data.title)}</strong>
      <p>${e(data.summary||last.summary||'')}</p>
      <div class="bv-row"><small>仅本页可见，刷新后清除</small><div class="bd-tools">${btn('reopen()','打开分阶段详卡（装备 / 做装 / 天赋）','btn btn-primary')}${btn('forget()','移除草稿')}</div></div>
    </article>`;
  }
  function importCode() {
    show(`<div class="pg-hdr">${closeBtn()}<h2>预览角色装备与天赋</h2><p>复制角色的 PoB 导出码或 pobb.in 链接。提交给服务器临时解析，不替换本机角色。</p><textarea id="bvp-code" rows="6" placeholder="粘贴 PoB 码 / pobb.in 链接"></textarea>${btn('parse()','解析并预览','btn btn-primary')}</div>`);
  }
  function parse() {
    const code=box.querySelector('#bvp-code').value.trim();if(!code)return;
    return start(async()=>{
      const p=await read('/api/pob/import',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({code})});
      const items=[...(p.equipment||[]),...(p.jewels||[]),...(p.flasks||[])];
      if(!items.length && !p.matched_count && !p.skills?.length) throw Error('构筑码中没有可识别的装备、天赋或技能');
      return {title:[p.class_name,p.ascendancy_name].filter(Boolean).join(' · ')||'角色预览',label:'PoB 导入 · 临时预览',stages:[{
        title:'角色配置',level:p.level,items,steps:[{name:'已装备',groups:(p.skills||[]).map(s=>s.gems)}],
        tree:{class:p.class_name,class_start:p.start_id,ascendancy:p.ascendancy_name,passives:p.passives,ascendancy_passives:p.asc_passives},unmatched:p.unmatched_count}]};
    });
  }
  function stage(i) {idx=i;step=Number(current().step)||0;weapon=1;render();}
  function passiveIds(s) {return s.tree.passives.filter(id=>!s.sets?.[id] || s.sets[id]===weapon);}
  const kpi=(k,v)=>`<div class="pg-kpi"><span class="k">${e(k)}</span><span class="v">${e(v)}</span></div>`;
  function render() {
    const s=current(),b=book.ref, t=s.tree, ids=passiveIds(s), groups=s.steps[step]?.groups||[];
    const tabs={overview:'全局概览',gear:`装备与做装 (${s.items.length})`,skills:`技能连法 (${groups.length})`,tree:`天赋与升华 (${ids.length}+${t.ascendancy_passives.length})`,route:'养成与打法'};
    const name=stageName(s.title);
    const source=b?`<a href="${a(b.guide_source.url)}" target="_blank" rel="noopener noreferrer">${e(book.label)} ↗</a>`:e(book.label);
    const stageButtons=book.stages.map((x,i)=>btn(`stage(${i})`,`<strong>阶段 ${i+1} · ${e(stageName(x.title))}</strong><small>${x.items.length} 件物品　${x.steps.length} 套技能方案</small>`,`pg-stage-btn${idx===i?' active':''}`)).join('');
    const sub=Object.entries(tabs).map(([k,label])=>btn(`select('${k}')`,label,`pg-subtab${tab===k?' active':''}`)).join('');
    const stageInfo=[['当前阶段',name],['职业 / 升华',[t.class,t.ascendancy].filter(Boolean).join(' / ')],['装备与珠宝',s.items.length+' 件'],['技能搭配',groups.length+' 组'],['主树 / 升华',ids.length+' / '+t.ascendancy_passives.length]];
    if(s.attributesLabel)stageInfo.push(['力 / 敏 / 智',s.attributesLabel]);
    if(s.spirit!=null)stageInfo.push(['精魂预留',s.spirit]);
    const wbBtn = book?.pob2_code ? btn('loadIntoWorkbench()', '⚡ 一键载入天赋构筑台', 'btn btn-primary') : '';
    const stageBarHtml = book.stages.length > 1 ? `<div class="pg-stage-bar">${stageButtons}</div>` : '';
    show(`<div class="pg-shell"><header class="pg-hdr"><div class="bv-row">${closeBtn()}<span>${source}</span><div class="bd-tools">${wbBtn}${Object.keys(s.sets||{}).length?[1,2].map(n=>btn(`weapons(${n})`,'武器组 '+n,'pg-subtab'+(n===weapon?' active':''))).join(''):''}</div></div><h2>${e(book.title)}</h2>${stageBarHtml}</header>
      <div class="pg-metrics-bar">${stageInfo.map(pair=>kpi(...pair)).join('')}</div><nav class="pg-subtabs">${sub}</nav>
      ${s.unmatched?`<div class="bd-note">原始配置有 ${Number(s.unmatched)} 个节点未匹配。</div>`:''}
      <div id="bv-content">${tab==='gear'?gear(s):tab==='skills'?skills(s,groups):tab==='tree'?treeView(s,ids):tab==='route'?route(s,b):overview(s,groups,b)}</div></div>`);
  }
  function overview(s,groups,b,plaza=false) {
    const filtered=s.items.filter(isGear);
    const button=plaza ? (action,label,cls)=>`<button type="button" class="${cls}" onclick="${action}">${label}</button>` : btn;
    const go=plaza?'selectPlazaGuideTab':'select';
    return `<div class="bv-overview"><section class="pg-skill-card"><h3>全身装备</h3><div class="bv-slots">${filtered.map(it=>button(`${plaza?'focusPlazaItem':'focusItem'}(${s.items.indexOf(it)})`,`<span class="pg-item-ico">${icon(it.image_web_path)}</span><span><small>${e(it.slot)}</small><br>${e(it.rarity==='unique'?it.name:it.base)}</span>`,'bv-slot')).join('')||'这个方案没有提供装备'}</div></section>
      <section class="pg-skill-card"><h3>核心循环</h3><p>${e(s.summary||(!plaza&&book?.summary)||b?.why_it_works?.[0]||'导入角色的技能与装备如下。')}</p><p>${e(s.boss||b?.why_it_works?.[1]||'')}</p><h3>主动技能</h3><div class="bd-tools">${groups.map(g=>g[0] && button(`${go}('skills')`,e(gemName(g[0])),'pg-subtab')).join('')}</div><h3>升华节点</h3><p>${s.tree.ascendancy_passives.map(k=>e(graph.nodes[k]?.n)).join(' · ')||'未选择升华'}</p>${button(`${go}('tree')`,'查看完整路线','btn btn-gold-outline')}</section></div>`;
  }
  function route(s,b) {
    const changes=[];
    if(b){
      const before=book.stages[idx-1];
      const changed=s.items.filter(isGear).filter(it=>!before?.items.some(old=>old.slot_raw===it.slot_raw&&old.base_en===it.base_en&&old.name===it.name));
      if(changed.length)changes.push([before?'本阶段更换的底材或装备':'起步装备',changed.map(it=>`${it.slot}：${it.rarity==='unique'?it.name:it.base}`).join('；')]);
      const nodes=passiveIds(s).filter(k=>!before?.tree.passives.includes(k)).map(k=>graph.nodes[k]).filter(n=>n?.kb||n?.nb);
      if(nodes.length)changes.push(['本阶段新增关键天赋',nodes.map(n=>n.n).join('、')]);
    }
    const entries=s.guide || [...changes,['清图',b?.why_it_works?.[0]],['攻坚',b?.why_it_works?.[1]],['配装',b?.craft_vs_buy_tips],['避坑',b?.common_ai_pitfalls?.join('；')]];
    return entries.filter(x=>x[1]).map(([k,v])=>`<section class="pg-skill-card"><h3>${e(k)}</h3><p>${e(v)}</p></section>`).join('')||'角色码没有提供养成说明。';
  }
  function select(name){tab=name;render();}
  function focusItem(i){select('gear');const card=box.querySelector(`#bv-item-${i}`);card.open=true;card.scrollIntoView({block:'center'});}
  function advice(it){
    if(it.rarity==='unique')return '暗金效果固定，普通稀有底材无法复刻。按名称查找掉落或交易，核对版本、数值与孔位。';
    if(it.corrupted)return '已腐化成品。先比较同底材、未腐化的替代品，单独考虑腐化结果。';
    const mods=it.explicits||[], pre=mods.filter(m=>m.affix_type==='前缀'), suf=mods.filter(m=>m.affix_type==='后缀');
    if(!isGear(it))return `按${it.base}查找同类物品，对照触发条件、使用限制和数值范围。药剂、护符和珠宝不套用防具工艺。`;
    const known=mods.filter(m=>m.tier&&(!m.source||m.source==='基础'));
    const floor=Math.max(0,...known.map(m=>Number(m.minLevel)||0));
    const aim=known.slice().sort((a,b)=>a.tier-b.tier).slice(0,2).map(text);
    const detail=it.tip||`先查${it.base}的同底材成品${aim.length?'，优先比较「'+aim.join('」「')+'」':''}。`;
    return [detail,floor?`已匹配的普通词缀至少需要物等 ${floor}，其他来源另核。`:'',
      pre.length||suf.length?`已识别 ${pre.length} 前、${suf.length} 后。`:'',
      pre.length>=3?'前缀已满，不能直接追加前缀。':'',suf.length>=3?'后缀已满，不能直接追加后缀。':'',
      known.length<mods.length?'未标级或特殊来源的词缀需单独核实，先别按普通池估算成本。':'',
      it.special?.length?'工艺和附魔见属性详情，另算材料与占位。':'',
      it.runes?.length?'先确认孔数，最后再装符文或灵魂核心。':''].join('');
  }
  function itemMods(it){
    const line=(k,str)=>`<div><b>${e(k)}</b> ${e(str)}</div>`;
    return `${(it.implicits||[]).map(x=>line('基底',text(x))).join('')}
      ${(it.explicits||[]).map(m=>line([m.source&&m.source!=='基础'?m.source:'',m.affix_type||'属性',m.tier?'T'+Number(m.tier):''].filter(Boolean).join(' '),text(m))).join('')}
      ${(it.special||[]).map(x=>line('特殊',x)).join('')}${(it.runes||[]).map(x=>line('符文',text(x))).join('')}`;
  }
  function gear(s){
    if(!s.items.length)return '该配置未提供装备。';
    return `<p class="bd-note">悬停查看属性，点击卡片可固定展开。词缀等级按本站库匹配，未标级的请核对原始数值。送到做装台只提交这件装备，生成蓝图时才会调用 AI。</p><div class="pg-gear-grid">${s.items.map((it,i)=>{
      const unique=it.rarity==='unique',canCraft=!unique&&!it.corrupted&&it.base&&it.item_level&&it.explicits?.length&&isGear(it);
      return `<article class="pg-item-card ${unique?'rarity-unique':''}"><details id="bv-item-${i}"><summary><div class="pg-item-top"><span class="pg-item-ico">${icon(it.image_web_path)}</span><div><small>${e(it.slot)} · 物等 ${e(it.item_level||'—')}${it.quality?' · 品质 '+e(it.quality)+'%':''}</small><h3>${e(it.name||it.base)}</h3>${e(it.name===it.base?'':it.base)}</div></div><div class="bv-mini">${(it.explicits||[]).slice(0,2).map(x=>e(text(x))).join('<br>')||'查看属性'}</div></summary>
        <div class="bv-mods"><small>${e(it.requirements||'')}${it.sockets?' · '+e(it.sockets)+' 孔':''}${it.corrupted?' · 已腐化':''}</small>${itemMods(it)}${it.unique_mods?.length?'<h4>本站暗金效果范围</h4>'+it.unique_mods.map(e).join('<br>'):''}</div></details>
        <div class="bv-actions">${btn(`toggle(${i})`,unique?'查看获取建议':'分析怎么做','btn btn-gold-outline')}${canCraft?btn(`forge(${i})`,'送到做装台','btn btn-primary'):''}${dbLink(it.url)}</div>
        <div class="bv-tip" id="bv-tip-${i}" hidden>${e(advice(it))}</div></article>`;
    }).join('')}</div>`;
  }
  function forgePayload(it){
    const plain=x=>String(x??'').replace(/[<>"`]/g,'').trim().slice(0,320);
    const lines=xs=>(xs||[]).map(x=>plain(text(x)));
    if(!Number.isInteger(it.item_level)||it.item_level<1||it.item_level>100)throw Error('请核对物等后再导入。');
    return {base:plain(it.base_en||it.base),name:plain(it.name),slot_raw:plain(it.slot_raw||it.slot),item_level:it.item_level,
      rarity:it.rarity==='magic'?'magic':'rare',quality:Math.min(100,Math.max(0,Number(it.quality)||0)),
      sockets:Math.min(12,Math.max(0,Number(it.sockets)||0)),implicits:lines(it.implicits),runes:lines(it.runes),
      explicits:it.explicits.filter(m=>!m.source||m.source==='基础').map(m=>({text:plain(m.text),
        affix_type:['前缀','后缀'].includes(m.affix_type)?m.affix_type:'',fractured:!!m.fractured,desecrated:!!m.desecrated}))};
  }
  async function forge(i){
    return sendToForge(current().items[i],book.title);
  }
  async function sendToForge(it,title){
    const goal=`${title} · ${it.slot} · ${it.base}：${it.explicits.map(m=>[m.source,m.text].filter(Boolean).join(' · ')).concat(it.special||[]).join('；')}。未标级数值可能超出普通词缀池，勿按近似匹配推算。按 1.0 词缀池校验，分开说明常规词缀和特殊来源，给出做法与止损点。`;
    try {
      const item=forgePayload(it);
      await ForgeSim.ensureInit();
      const success=await ForgeSim.loadPobItem(item,false);
      if(!success) throw Error('装备未成功载入，请检查底材及词缀。');
      ForgeSim.setBlueprintMode('reverse_finished');
      for(const id of ['fg-goal','fg-bp-goal','fg-bp-raw']){const input=document.getElementById(id);if(input)input.value=id==='fg-bp-raw'?'':goal;}
      close();switchWorkspace('forge');ForgeSim.switchRightTab('bp');
    } catch(err){alert(err.message);}
  }
  function skills(s,groups){
    return `<div class="bd-tools">${s.steps.map((t,i)=>btn(`phase(${i})`,e(t.name),'pg-subtab'+(step===i?' active':''))).join('')}</div><div class="pg-gear-grid">${groups.map(g=>`<div class="pg-skill-card">${g.map(gem=>`<div class="pg-gem-row"><span class="pg-gem-ico">${icon(gem.icon_web_path)}</span><div><strong>${gem.is_support?'↳ ':''}${e(gemName(gem))}</strong> ${gem.level?'Lv.'+e(gem.level):''}<br><small>${e(gem.name_en||'')}${gem.quality?' · 品质 '+e(gem.quality)+'%':''} ${dbLink(gem.url)}</small>${gem.effect?`<div>${e(gem.effect)}</div>`:''}${gem.requirements?`<small>${e(gem.requirements)}</small>`:''}</div></div>`).join('')}</div>`).join('')||'未提供技能组'}</div>`;
  }
  function treeView(s,ids){
    const t=s.tree,g=graph.class_groups.find(v=>v.names.includes(t.class));
    function node(id){
      if(!/^\d+$/.test(id))return null;
      const n=graph.nodes[id],v=g?.overrides?.[id],attr=s.attributes?.[id];
      const choice=['力量','敏捷','智慧'].includes(attr) ? `+5 ${attr}` : '';
      return n?{...n,n:v?.name||n.n,s:choice?[choice]:v?.stats||n.s}:null;
    }
    function draw(list,start){
      const set=new Set([start,...list]);const ns=[...set].map(node).filter(Boolean);if(!ns.length)return '';
      const xs=ns.map(n=>n.x),ys=ns.map(n=>n.y),x=Math.min(...xs),y=Math.min(...ys);
      const edges=graph.edges.filter(([a,b])=>set.has(a)&&set.has(b)).map(([a,b])=>`<line x1="${graph.nodes[a].x}" y1="${graph.nodes[a].y}" x2="${graph.nodes[b].x}" y2="${graph.nodes[b].y}"/>`).join('');
      return `<svg viewBox="${x-160} ${y-160} ${Math.max(...xs)-x+320} ${Math.max(...ys)-y+320}" class="bv-map"><g stroke="#9e8057" stroke-width="24">${edges}</g>${ns.map(n=>`<circle cx="${n.x}" cy="${n.y}" r="${n.kb||n.nb||n.id===start?71:42}" fill="${n.id===start?'#fff':s.sets?.[n.id]?'#5bdecd':n.kb?'#f7824a':'#e7ba70'}"><title>${e(n.n)} · ${e(n.s.join('；'))}</title></circle>`).join('')}</svg>`;
    }
    function lines(list){return list.map(node).filter(Boolean).map(n=>`<div class="bv-node"><b>${e(n.n||n.t)}</b><span>${e(n.s.join('；'))}</span></div>`).join('');}
    const highlights=ids.filter(k=>node(k)?.nb||node(k)?.kb||node(k)?.jb);
    return `<p class="bd-note">仅预览当前配置，白色为起点，青色为武器组专属节点。${ids.length>graph.points.total?'此规划超出本站默认点数，请核对额外天赋点。':''}</p><div class="bv-overview"><section class="pg-skill-card"><h3>主树 · ${ids.length} 点</h3>${draw(ids,t.class_start)}${lines(highlights)}<details><summary>查看全部节点</summary>${lines(ids)}</details></section><section class="pg-skill-card"><h3>${e(t.ascendancy||'未升华')}</h3>${t.ascendancy_passives.length?draw(t.ascendancy_passives,t.ascendancy_start||graph.ascendancy_starts[t.ascendancy])+lines(t.ascendancy_passives):''}</section></div>`;
  }
  return {open,strip,close,select,local,importCode,parse,stage,focusItem,forge,loadIntoWorkbench,
    prepareShare,loadGraph,sendToForge,treeView,route,dbLink,
    plazaOverview:s=>overview(s,s.skill_groups.map(g=>g.gems),null,true),
    reopen(){if(draft)start(()=>draft);},forget(){pinDraft(null);},
    phase(i){step=i;render();},weapons(i){weapon=i;render();},
    toggle(i){const node=box.querySelector(`#bv-tip-${i}`);node.hidden=!node.hidden;}
  };
})();
