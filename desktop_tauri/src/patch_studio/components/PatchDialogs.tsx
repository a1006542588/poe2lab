import type { ComponentChildren } from 'preact';
import { useEffect, useRef, useState } from 'preact/hooks';
import type { CustomAffixRule, PatchModEntry, PatchStateBundle, PatchStudioAdapter } from '../types';

/* ============================================================================
   Native <dialog> Wrapper (Modern Web Guidance Compliant: showModal + closedby)
   ============================================================================ */

export function PatchDialog({
  open,
  onClose,
  title,
  subtitle,
  width = 820,
  footer,
  children,
}: {
  open: boolean;
  onClose: () => void;
  title: string;
  subtitle?: string;
  width?: number;
  footer?: ComponentChildren;
  children?: ComponentChildren;
}) {
  const ref = useRef<HTMLDialogElement>(null);

  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    if (open && !el.open) {
      el.showModal();
    } else if (!open && el.open) {
      el.close();
    }
  }, [open]);

  if (!open) return null;

  return (
    <dialog
      ref={ref}
      class="ps-dialog"
      style={{ '--ps-dlg-w': `${width}px` } as any}
      {...({ closedby: 'any' } as any)}
      onCancel={(e) => {
        e.preventDefault();
        onClose();
      }}
      onClick={(e) => {
        const el = ref.current;
        if (!el || e.target !== el) return;
        const rect = el.getBoundingClientRect();
        if (
          e.clientX < rect.left ||
          e.clientX > rect.right ||
          e.clientY < rect.top ||
          e.clientY > rect.bottom
        ) {
          onClose();
        }
      }}
    >
      <div class="ps-dlg-head">
        <div style={{ minWidth: 0 }}>
          <h3 style={{ margin: 0, fontSize: 15, fontWeight: 700, color: 'var(--ps-gold-bright)' }}>{title}</h3>
          {subtitle && <p style={{ margin: '2px 0 0', fontSize: 11.5, color: 'var(--ps-text-2)' }}>{subtitle}</p>}
        </div>
        <button type="button" class="ps-btn ps-btn-sm" onClick={onClose} aria-label="关闭弹窗">
          ✕ 关闭
        </button>
      </div>
      <div class="ps-dlg-body">{children}</div>
      {footer && <div class="ps-dlg-foot">{footer}</div>}
    </dialog>
  );
}

/* ============================================================================
   1. 19,940-Affix Picker Dialog -> Add Custom Dye Rules to CSD Patch
   ============================================================================ */

const AFFIX_SLOTS = [
  ['Boots_dex', '鞋子'],
  ['Gloves_str_dex', '手套'],
  ['Body_Armours_str_dex', '胸甲'],
  ['Helmets_int', '头盔'],
  ['Bows', '弓类'],
  ['Crossbows', '战弩'],
  ['Wands', '法杖'],
  ['Quarterstaves', '节杖'],
  ['Spears', '战矛'],
  ['Amulets', '项链'],
  ['Rings', '戒指'],
  ['Belts', '腰带'],
  ['Foci', '法器'],
  ['Quivers', '箭袋'],
];

export function PatchAffixPickerDialog({
  open,
  onClose,
  adapter,
  existingRules,
  onAddRules,
}: {
  open: boolean;
  onClose: () => void;
  adapter: PatchStudioAdapter;
  existingRules: CustomAffixRule[];
  onAddRules: (added: CustomAffixRule[]) => void;
}) {
  const [slot, setSlot] = useState('Boots_dex');
  const [search, setSearch] = useState('');
  const [loading, setLoading] = useState(false);
  const [items, setItems] = useState<PatchModEntry[]>([]);
  const [picked, setPicked] = useState<Record<string, PatchModEntry>>({});
  const [badge, setBadge] = useState('★高价值·');
  const [colorHex, setColorHex] = useState('#E6B86A');

  useEffect(() => {
    if (!open) return;
    setPicked({});
  }, [open]);

  useEffect(() => {
    if (!open) return;
    let alive = true;
    setLoading(true);
    adapter
      .queryAffixMods(slot, search)
      .then((res) => alive && setItems(res))
      .finally(() => alive && setLoading(false));
    return () => {
      alive = false;
    };
  }, [open, slot, search]);

  const prefixes = items.filter((m) => m.affixType === 'prefix');
  const suffixes = items.filter((m) => m.affixType === 'suffix');
  const pickedList = Object.values(picked);

  const toggle = (m: PatchModEntry) => {
    setPicked((prev) => {
      const next = { ...prev };
      if (next[m.id]) delete next[m.id];
      else next[m.id] = m;
      return next;
    });
  };

  function commit() {
    if (!pickedList.length) return;
    const existingKeys = new Set(existingRules.map((r) => (r.keyword || r.label || '').trim().toLowerCase()));
    const fresh: CustomAffixRule[] = [];
    for (const m of pickedList) {
      // Extract clean Chinese keyword phrase for CSD description matching
      const kw = m.text.replace(/[+\-()（\d.%—–~]+/g, ' ').replace(/\s+/g, ' ').trim() || m.text;
      if (existingKeys.has(kw.toLowerCase())) continue;
      existingKeys.add(kw.toLowerCase());
      fresh.push({
        family_id: m.name,
        keyword: kw,
        label: m.text,
        color_hex: colorHex.toUpperCase(),
        badge,
        min_val: null,
        enabled: true,
      });
    }
    onAddRules(fresh);
    onClose();
  }

  return (
    <PatchDialog
      open={open}
      onClose={onClose}
      title="🏷 从 19,940 条 PoE2 1.0 词缀百科一键加入染色"
      subtitle="按部位勾选心仪前/后缀，自动提取词缀描述并生成 CSD 游戏内自定义染色规则"
      width={940}
      footer={
        <>
          <div class="ps-toolbar-group" style={{ fontSize: 12 }}>
            <span>徽章：</span>
            <select
              class="ps-select"
              style={{ width: 112 }}
              value={badge}
              onChange={(e) => {
                const v = e.currentTarget.value;
                setBadge(v);
                if (v === '☠危险·') setColorHex('#FF6161');
                else if (v === '★高价值·') setColorHex('#E6B86A');
              }}
            >
              <option value="★高价值·">★ 高价值</option>
              <option value="☠危险·">☠ 危险</option>
              <option value="◆">◆ 关注</option>
              <option value="">仅染色</option>
            </select>
            <span>颜色：</span>
            <input type="color" value={colorHex} onInput={(e) => setColorHex(e.currentTarget.value.toUpperCase())} />
            <span style={{ color: 'var(--ps-gold)' }}>· 已选 {pickedList.length} 条</span>
          </div>
          <button type="button" class="ps-btn ps-btn-gold" disabled={!pickedList.length} onClick={commit}>
            加入自定义染色清单 ({pickedList.length})
          </button>
        </>
      }
    >
      <div class="ps-chip-list">
        {AFFIX_SLOTS.map(([slug, lbl]) => (
          <button key={slug} type="button" class={`ps-chip ${slot === slug ? 'active' : ''}`} onClick={() => setSlot(slug)}>
            {lbl}
          </button>
        ))}
      </div>

      <input
        class="ps-input"
        placeholder="搜索中文词缀（如 移动速度、最大生命、精魂、投射物、近战、混沌抗性）..."
        value={search}
        onInput={(e) => setSearch(e.currentTarget.value)}
      />

      {loading ? (
        <div class="ps-notice">正在检索 PoE2 1.0 全量词缀库...</div>
      ) : (
        <div class="ps-grid-2" style={{ maxHeight: 350, overflowY: 'auto' }}>
          {[
            ['前缀词缀 (Prefix)', prefixes],
            ['后缀词缀 (Suffix)', suffixes],
          ].map(([hdr, list]) => (
            <div key={hdr as string} class="ps-card" style={{ padding: 8 }}>
              <div class="ps-card-title">{hdr as string} ({(list as PatchModEntry[]).length})</div>
              <div style={{ display: 'flex', flexDirection: 'column', gap: 4 }}>
                {(list as PatchModEntry[]).slice(0, 60).map((m) => {
                  const on = Boolean(picked[m.id]);
                  return (
                    <div
                      key={m.id}
                      role="checkbox"
                      aria-checked={on}
                      tabIndex={0}
                      class={`ps-check-tile ${on ? 'on' : ''}`}
                      style={{ alignItems: 'center', justifyContent: 'space-between', padding: '5px 8px' }}
                      onClick={() => toggle(m)}
                      onKeyDown={(e) => {
                        if (e.key === ' ' || e.key === 'Enter') {
                          e.preventDefault();
                          toggle(m);
                        }
                      }}
                    >
                      <span style={{ display: 'flex', alignItems: 'center', gap: 6, minWidth: 0 }}>
                        <input
                          type="checkbox"
                          checked={on}
                          tabIndex={-1}
                          onClick={(e) => e.stopPropagation()}
                          onChange={() => toggle(m)}
                        />
                        <span style={{ fontSize: 12, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                          {m.text}
                        </span>
                      </span>
                      <span style={{ fontSize: 10.5, opacity: 0.65, flexShrink: 0 }}>{m.name}</span>
                    </div>
                  );
                })}
              </div>
            </div>
          ))}
        </div>
      )}
    </PatchDialog>
  );
}

/* ============================================================================
   2. Cloud Vault Sync & JSON Preset Import/Export Dialog
   ============================================================================ */

export function PatchSyncShareDialog({
  open,
  onClose,
  adapter,
  onImportPpoJson,
}: {
  open: boolean;
  onClose: () => void;
  adapter: PatchStudioAdapter;
  onImportPpoJson: (ppo: Record<string, any>) => void;
}) {
  const [busy, setBusy] = useState(false);
  const [status, setStatus] = useState<{ ok: boolean; msg: string } | null>(null);
  const fileRef = useRef<HTMLInputElement>(null);

  const exportJson = () => {
    const payload = {
      schema: 'poe2lab_patch_studio_v1',
      realm: adapter.realm,
      exported_at: new Date().toISOString(),
      price_patch_options: adapter.state.ppo,
      vfx_preferences: adapter.state.vfx,
      custom_font: adapter.state.font,
    };
    const blob = new Blob([JSON.stringify(payload, null, 2)], { type: 'application/json;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `PoE2Lab_PatchPreset_${adapter.realm}.poe2patch.json`;
    document.body.appendChild(a);
    a.click();
    a.remove();
    window.setTimeout(() => URL.revokeObjectURL(url), 1200);
    adapter.onToast('已导出补丁方案文件 (.poe2patch.json)，可直接发给群友导入！', 'ok');
  };

  async function handleFileImport(file?: File) {
    if (!file) return;
    try {
      const txt = await file.text();
      const parsed = JSON.parse(txt);
      const ppo = parsed?.price_patch_options || parsed?.ppo || (parsed?.csd_mode || parsed?.price_currency_config ? parsed : null);
      if (!ppo || typeof ppo !== 'object') {
        setStatus({ ok: false, msg: '文件格式无效，未检测到补丁方案字段。' });
        return;
      }
      onImportPpoJson(ppo);
      setStatus({ ok: true, msg: `已成功导入「${file.name}」的补丁配色与规则！` });
    } catch (e: any) {
      setStatus({ ok: false, msg: `解析失败：${String(e)}` });
    }
  }

  return (
    <PatchDialog
      open={open}
      onClose={onClose}
      title={adapter.platform === 'web' ? '☁️ 同步到桌面端一键安装 & 方案导出' : '☁️ 云端方案同步 & 补丁配置导入导出'}
      subtitle={
        adapter.platform === 'web'
          ? '浏览器无法直接改写本地游戏客户端，在网页配好方案后可一键存入云端，打开桌面助手秒级拉取注入！'
          : '支持与网页端云端保险库双向同步，或导出 .poe2patch.json 配方分享给群友抄作业'
      }
      width={720}
    >
      <input
        ref={fileRef}
        type="file"
        accept=".json,.poe2patch.json"
        style={{ display: 'none' }}
        onChange={(e) => {
          const f = e.currentTarget.files?.[0];
          e.currentTarget.value = '';
          void handleFileImport(f);
        }}
      />

      {status && <div class={`ps-notice ${status.ok ? 'ps-notice-ok' : 'ps-notice-err'}`}>{status.msg}</div>}

      <div class="ps-card">
        <div class="ps-card-title">☁️ 网页 ↔ 桌面端云端保险库同步</div>
        <div style={{ fontSize: 12, color: 'var(--ps-text-2)' }}>
          {adapter.platform === 'web'
            ? '登录流放实验室账号后，点击「保存到云端」即可将当前所有标价、词缀染色、角标与玩法设置同步到你的桌面客户端。'
            : '可将你在网页端配好的补丁配方直接拉取到桌面端，或将当前本地配置上传备份至云端。'}
        </div>
        <div class="ps-toolbar-group">
          {adapter.onCloudPush && (
            <button
              type="button"
              class="ps-btn ps-btn-gold"
              disabled={busy}
              onClick={async () => {
                setBusy(true);
                setStatus(null);
                try {
                  const res = await adapter.onCloudPush!(adapter.state);
                  setStatus({ ok: res.ok, msg: res.message });
                  adapter.onToast(res.message, res.ok ? 'ok' : 'err');
                } finally {
                  setBusy(false);
                }
              }}
            >
              ☁️ 上传当前补丁方案到云端
            </button>
          )}
          {adapter.onCloudPull && (
            <button
              type="button"
              class="ps-btn ps-btn-cyan"
              disabled={busy}
              onClick={async () => {
                setBusy(true);
                setStatus(null);
                try {
                  const res = await adapter.onCloudPull!();
                  if (res.ok && res.ppo) {
                    onImportPpoJson(res.ppo);
                  }
                  setStatus({ ok: res.ok, msg: res.message });
                  adapter.onToast(res.message, res.ok ? 'ok' : 'err');
                } finally {
                  setBusy(false);
                }
              }}
            >
              ⬇ 从云端拉取补丁方案
            </button>
          )}
        </div>
      </div>

      <div class="ps-card">
        <div class="ps-card-title">📦 离线配方文件 (.poe2patch.json) 分享与导入</div>
        <div style={{ fontSize: 12, color: 'var(--ps-text-2)' }}>
          不包含任何账号 Cookie 或敏感凭证，可安全发到 QQ 群或社区广场，其他玩家一键导入即可复现你的全部词缀染色与角标配置。
        </div>
        <div class="ps-toolbar-group">
          <button type="button" class="ps-btn ps-btn-emerald" onClick={exportJson}>
            ⬇ 导出 .poe2patch.json 配方
          </button>
          <button type="button" class="ps-btn" onClick={() => fileRef.current?.click()}>
            📂 导入本地 .poe2patch.json
          </button>
          {adapter.platform === 'web' && adapter.onDownloadIniZip && (
            <button
              type="button"
              class="ps-btn ps-btn-purple"
              onClick={() => adapter.onDownloadIniZip!(adapter.state.webTools?.iniPreset || 'fps_turbo')}
            >
              ⚡ 下载 Config.ini 稳帧包
            </button>
          )}
        </div>
      </div>
    </PatchDialog>
  );
}

/* ============================================================================
   3. Compiled Patch Manifest & Layer Inspection Dialog
   ============================================================================ */

export function PatchManifestDialog({
  open,
  onClose,
  bundle,
  state,
  onToast,
}: {
  open: boolean;
  onClose: () => void;
  bundle: Record<string, any>;
  state: PatchStateBundle;
  onToast: (msg: string, kind?: 'ok' | 'err' | 'info') => void;
}) {
  const [copied, setCopied] = useState(false);
  const jsonStr = JSON.stringify(
    {
      price_patch_options: state.ppo,
      resolved_layers: {
        csd_mode: bundle.csd_mode,
        csd_palette: bundle.csd_palette,
        gear_color_scheme: bundle.gear_color_scheme,
        gear_tint: bundle.include_gear_t1_t3,
        alt_colors: bundle.include_alt_colors,
        enable_custom_affix_rules: bundle.enable_custom_affix_rules,
        custom_affix_rules_count: (bundle.custom_affix_rules || []).length,
        tablet_isolation: bundle.apply_tablet_isolation,
        icon_overhaul: bundle.apply_icon_overhaul,
        expedition_runes: bundle.include_expedition_runes,
        minimap_boost: bundle.include_minimap_boost,
        qol_enabled: Object.values(bundle.qol_config || {}).filter(Boolean).length,
      },
      vfx: state.vfx,
      custom_font: state.font,
    },
    null,
    2,
  );

  return (
    <PatchDialog
      open={open}
      onClose={onClose}
      title="</> 补丁方案配置清单与资产改动预览"
      subtitle="与桌面端 Rust 引擎 `price_patch_options` 100% 同构，确保零误差执行"
      width={760}
      footer={
        <div style={{ marginLeft: 'auto', display: 'flex', alignItems: 'center', gap: 8 }}>
          <span role="status" style={{ fontSize: 12, color: '#86efac' }}>
            {copied ? '已复制到剪贴板' : ''}
          </span>
          <button
            type="button"
            class="ps-btn ps-btn-gold"
            onClick={() => {
              navigator.clipboard?.writeText(jsonStr).then(() => {
                setCopied(true);
                onToast('已复制补丁方案 JSON 配置', 'ok');
                window.setTimeout(() => setCopied(false), 2000);
              });
            }}
          >
            📋 复制方案 JSON
          </button>
        </div>
      }
    >
      <pre class="ps-code-pre">{jsonStr}</pre>
    </PatchDialog>
  );
}
