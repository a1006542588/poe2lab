import { useEffect, useState } from 'preact/hooks';
import { api, patchGameDir } from '../../api/tauri';
import { useAppStore } from '../../state/appStore';
import { usePatchConfirmation } from '../../components/PatchConfirmation';
import { ToggleSwitch } from '../../components/UiKit';
import { fontScaleEnabled, fontScaleHasChanges, patchBundleOptions } from './patchBundleOptions';
import type { FontMetricsInfo, SystemFontEntry } from '../../types/ipc';

const SCALE_PRESETS = [
  { id: 'compact', label: '紧凑小字 90%', ui_scale: 0.9, tooltip_scale: 0.92, quad_stash_scale: 0.9, line_spacing: 1.1 },
  { id: 'default', label: '原版默认 100%', ui_scale: 1.0, tooltip_scale: 1.0, quad_stash_scale: 1.0, line_spacing: 1.2 },
  { id: 'comfort', label: '护眼大字 115%', ui_scale: 1.15, tooltip_scale: 1.2, quad_stash_scale: 1.15, line_spacing: 1.3 },
  { id: 'xl', label: '超大高清 130%', ui_scale: 1.3, tooltip_scale: 1.35, quad_stash_scale: 1.25, line_spacing: 1.4 },
] as const;

export function FontScaleTab() {
  const { config, patchConfig, pushToast } = useAppStore();

  const [presets, setPresets] = useState<any[]>([]);
  const [sysFonts, setSysFonts] = useState<SystemFontEntry[]>([]);
  const [loadingFonts, setLoadingFonts] = useState(true);
  const [fontSearch, setFontSearch] = useState('');
  const [metrics, setMetrics] = useState<FontMetricsInfo | null>(null);
  const [applying, setApplying] = useState(false);

  const realm = config?.realm === 'cn' ? 'cn' : 'global';
  const activeGameDir = patchGameDir(config, realm);
  const { runPatch, stage, confirmation } = usePatchConfirmation(`${realm}:${activeGameDir}:font`);

  const fontCfg = config?.custom_font || {
    mode: 'default',
    preset_id: 'default',
    family_name: '游戏原生默认字体',
    local_path: '',
    ui_scale: 1.0,
    tooltip_scale: 1.0,
    quad_stash_scale: 1.0,
    line_spacing: 1.2,
    pseudo_sc: false,
  };
  const quadScale = fontCfg.quad_stash_scale ?? 1.0;

  useEffect(() => {
    let mounted = true;
    setLoadingFonts(true);
    api
      .fontListOptions()
      .then((res) => {
        if (!mounted) return;
        setPresets(res.presets || []);
        setSysFonts(res.system_fonts || []);
      })
      .catch(() => {})
      .finally(() => mounted && setLoadingFonts(false));
    return () => {
      mounted = false;
    };
  }, []);

  const updateFont = (partial: Record<string, any>) => {
    const nextFont = { ...fontCfg, ...partial };
    const syncScaleFlag =
      typeof partial.scale_enabled === 'boolean'
        ? { price_patch_options: { enable_font_scale: partial.scale_enabled } }
        : {};
    return patchConfig({ custom_font: nextFont, ...syncScaleFlag });
  };

  const scaleEnabled = fontScaleEnabled(config?.price_patch_options, fontCfg);

  const toggleScaleEnabled = (nextOn: boolean) => {
    if (nextOn && !fontScaleHasChanges(fontCfg)) {
      return updateFont({
        scale_enabled: true,
        ui_scale: 1.15,
        tooltip_scale: 1.15,
        quad_stash_scale: 1.15,
        line_spacing: 1.25,
      });
    }
    return updateFont({ scale_enabled: nextOn });
  };

  async function inspectPath(path: string, displayName: string) {
    await updateFont({ mode: 'custom', local_path: path, family_name: displayName });
    try {
      const info = await api.fontInspectFile(path);
      setMetrics(info);
    } catch (err: any) {
      pushToast(`字体解析提示：${String(err)}`, 'err');
    }
  }

  async function browseLocalFont() {
    const p = await api.pickFile('选择本地 TrueType / OpenType 字体文件', ['ttf', 'otf']);
    if (!p) return;
    const name = p.split(/[\\/]/).pop() || '自定义字体';
    await inspectPath(p, name);
  }

  async function applyFontScaleToGame() {
    if (!activeGameDir.trim()) {
      pushToast('请先在顶部「新手引导」或「设置」中选择游戏安装根目录。', 'err');
      return;
    }
    setApplying(true);
    try {
      const savedPpo = config?.price_patch_options ?? {};
      const opts = {
        ...patchBundleOptions(savedPpo, 'custom'),
        apply_functional_patch: true,
        apply_zh_translation: false,
        include_global_zh: false,
        enable_font_scale: scaleEnabled,
        custom_font: { ...fontCfg, scale_enabled: scaleEnabled },
      };
      const res = await runPatch(`${realm === 'cn' ? '国服' : '国际服'} · 应用游戏字号缩放`, (token, mode) =>
        api.patchApplyBundle(activeGameDir, 'custom', opts, token, mode),
      );
      if (!res) return;
      pushToast(res.error || res.message || (res.ok ? '游戏字号缩放已应用！' : '应用失败'), res.ok ? 'ok' : 'err');
    } catch (err: any) {
      pushToast(`应用字号失败：${String(err)}`, 'err');
    } finally {
      setApplying(false);
    }
  }

  const filteredSysFonts = sysFonts.filter(
    (f) =>
      !fontSearch.trim() ||
      f.display_name.toLowerCase().includes(fontSearch.trim().toLowerCase()) ||
      f.file_path.toLowerCase().includes(fontSearch.trim().toLowerCase()),
  );

  const isScaled =
    Math.abs((fontCfg.ui_scale ?? 1) - 1) > 0.005 ||
    Math.abs((fontCfg.tooltip_scale ?? 1) - 1) > 0.005 ||
    Math.abs(quadScale - 1) > 0.005 ||
    Math.abs((fontCfg.line_spacing ?? 1.2) - 1.2) > 0.005;

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
      {confirmation}

      {/* PRIMARY: UI / Tooltip / Quad Stash Font Size Scaling (LIVE IN-GAME!) */}
      <section class="panel panel-gold">
        <div class="panel-head">
          <div>
            <h3 class="panel-title">游戏内字体大小、装备悬浮卡与四倍仓缩放（实机生效）</h3>
            <p class="panel-sub">
              采用纯数值安全缩放，直接写入国服/国际服 <code class="mono">UISettings</code> 节点字号与行距，绝不注册额外 <code class="mono">.ttf</code>，零闪退风险。
            </p>
          </div>
          <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
            <button
              type="button"
              class="btn"
              onClick={() => updateFont({ scale_enabled: false, ui_scale: 1.0, tooltip_scale: 1.0, quad_stash_scale: 1.0, line_spacing: 1.2 })}
            >
              恢复默认 100%
            </button>
            <button
              type="button"
              class="btn btn-primary"
              disabled={applying}
              onClick={() => void applyFontScaleToGame()}
            >
              {stage || (applying ? '正在写入游戏…' : '🚀 立即应用字号到游戏')}
            </button>
          </div>
        </div>

        <ToggleSwitch
          checked={scaleEnabled}
          onChange={(v) => void toggleScaleEnabled(v)}
          label="启用游戏内字号与行距缩放（独立开关）"
          hint="开启后安装功能补丁或点击右上角按钮即可写入安全数值缩放；关闭后保留下方倍率但不修改游戏界面字号。"
        />

        <div class="notice notice-ok" style={{ fontSize: 12 }}>
          ✅ 已启用纯数值安全缩放（支持国际服简体/英文与腾讯国服）：调好下方倍率后点击右上角「立即应用字号到游戏」，或在一键安装/补丁工坊安装功能补丁时自动同步生效；关闭开关或恢复 100% 重装即可还原原版字号。
        </div>

        <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
          {SCALE_PRESETS.map((p) => {
            const active =
              Math.abs(fontCfg.ui_scale - p.ui_scale) < 0.01 &&
              Math.abs(fontCfg.tooltip_scale - p.tooltip_scale) < 0.01 &&
              Math.abs(quadScale - p.quad_stash_scale) < 0.01;
            return (
              <button
                key={p.id}
                type="button"
                class={`btn btn-sm ${active ? 'btn-primary' : ''}`}
                onClick={() =>
                  updateFont({
                    scale_enabled: p.id !== 'default',
                    ui_scale: p.ui_scale,
                    tooltip_scale: p.tooltip_scale,
                    quad_stash_scale: p.quad_stash_scale,
                    line_spacing: p.line_spacing,
                  })
                }
              >
                {p.label}
              </button>
            );
          })}
        </div>

        <div class="grid-2" style={{ gap: 16, opacity: scaleEnabled ? 1 : 0.55 }}>
          <div class="field">
            <label class="field-label">
              <span>全局界面 UI 字号缩放（按钮 / 面板 / 聊天 / 任务）</span>
              <span class="tabular" style={{ color: 'var(--gold)', fontWeight: 700 }}>{Math.round(fontCfg.ui_scale * 100)}%</span>
            </label>
            <input
              class="range"
              type="range"
              min={80}
              max={145}
              step={5}
              value={Math.round(fontCfg.ui_scale * 100)}
              onInput={(e) => updateFont({ scale_enabled: true, ui_scale: Number((e.target as HTMLInputElement).value) / 100 })}
            />
          </div>

          <div class="field">
            <label class="field-label">
              <span>装备悬浮窗 (Tooltip) 字号缩放</span>
              <span class="tabular" style={{ color: 'var(--gold)', fontWeight: 700 }}>{Math.round(fontCfg.tooltip_scale * 100)}%</span>
            </label>
            <input
              class="range"
              type="range"
              min={80}
              max={150}
              step={5}
              value={Math.round(fontCfg.tooltip_scale * 100)}
              onInput={(e) => updateFont({ scale_enabled: true, tooltip_scale: Number((e.target as HTMLInputElement).value) / 100 })}
            />
          </div>

          <div class="field">
            <label class="field-label">
              <span>四倍仓 / 堆叠数字字号缩放</span>
              <span class="tabular" style={{ color: 'var(--gold)', fontWeight: 700 }}>{Math.round(quadScale * 100)}%</span>
            </label>
            <input
              class="range"
              type="range"
              min={80}
              max={145}
              step={5}
              value={Math.round(quadScale * 100)}
              onInput={(e) => updateFont({ scale_enabled: true, quad_stash_scale: Number((e.target as HTMLInputElement).value) / 100 })}
            />
          </div>

          <div class="field">
            <label class="field-label">
              <span>装备悬浮窗行距微调（默认 1.20）</span>
              <span class="tabular" style={{ color: 'var(--gold)', fontWeight: 700 }}>{fontCfg.line_spacing.toFixed(2)}</span>
            </label>
            <input
              class="range"
              type="range"
              min={90}
              max={160}
              step={5}
              value={Math.round(fontCfg.line_spacing * 100)}
              onInput={(e) => updateFont({ scale_enabled: true, line_spacing: Number((e.target as HTMLInputElement).value) / 100 })}
            />
          </div>
        </div>

        {/* Live Game UI / Tooltip / Quad-Stash Font Preview */}
        <div
          style={{
            display: 'grid',
            gridTemplateColumns: '1.35fr 1fr',
            gap: 12,
            padding: 12,
            borderRadius: 10,
            background: 'rgba(8, 10, 16, 0.78)',
            border: '1px solid rgba(230, 184, 106, 0.25)',
          }}
        >
          <div style={{ display: 'flex', flexDirection: 'column', gap: 4 }}>
            <div style={{ fontSize: 11, color: 'var(--text-3)' }}>实时装备悬浮窗字号 & 行距预览</div>
            <div
              style={{
                padding: '10px 12px',
                borderRadius: 8,
                background: 'rgba(14, 16, 24, 0.95)',
                border: '1px solid rgba(230, 184, 106, 0.45)',
                lineHeight: fontCfg.line_spacing,
              }}
            >
              <div style={{ fontSize: `${Math.round(15 * fontCfg.tooltip_scale)}px`, fontWeight: 700, color: '#f5d47a', textAlign: 'center' }}>
                双子弓 · Gemini Bow（物品等级 82）
              </div>
              <div style={{ fontSize: `${Math.round(12.5 * fontCfg.tooltip_scale)}px`, color: '#93c5fd', textAlign: 'center', marginTop: 4 }}>
                物理伤害提高 174% [T1 物理]
              </div>
              <div style={{ fontSize: `${Math.round(12.5 * fontCfg.tooltip_scale)}px`, color: '#fcd34d', textAlign: 'center' }}>
                所有投射物技能等级 +4 [T1 技能]
              </div>
              <div style={{ fontSize: `${Math.round(12.5 * fontCfg.tooltip_scale)}px`, color: '#86efac', textAlign: 'center' }}>
                攻击速度提高 24% [T1 攻速]
              </div>
            </div>
          </div>

          <div style={{ display: 'flex', flexDirection: 'column', justifyContent: 'space-between', gap: 8 }}>
            <div style={{ fontSize: 11, color: 'var(--text-3)' }}>界面按钮 & 四倍仓堆叠数字预览</div>
            <div style={{ display: 'flex', alignItems: 'center', gap: 10, flexWrap: 'wrap' }}>
              <span
                style={{
                  padding: '6px 12px',
                  borderRadius: 6,
                  background: 'rgba(230, 184, 106, 0.14)',
                  border: '1px solid rgba(230, 184, 106, 0.45)',
                  color: '#f4d392',
                  fontSize: `${Math.round(13 * fontCfg.ui_scale)}px`,
                  fontWeight: 700,
                }}
              >
                技能面板 / 市集按钮
              </span>
              <div
                style={{
                  position: 'relative',
                  width: 48,
                  height: 48,
                  borderRadius: 6,
                  background: 'rgba(30, 26, 20, 0.95)',
                  border: '1px solid rgba(230, 184, 106, 0.5)',
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'center',
                }}
              >
                <span style={{ fontSize: 20 }}>🪙</span>
                <span
                  class="tabular"
                  style={{
                    position: 'absolute',
                    top: 1,
                    left: 3,
                    fontSize: `${Math.round(11.5 * quadScale)}px`,
                    fontWeight: 800,
                    color: '#fff',
                    textShadow: '0 1px 3px #000',
                  }}
                >
                  20
                </span>
              </div>
            </div>
            <div style={{ fontSize: 11.5, color: isScaled ? '#86efac' : 'var(--text-3)' }}>
              {isScaled
                ? `待写入缩放：UI ${Math.round(fontCfg.ui_scale * 100)}% / 悬浮窗 ${Math.round(fontCfg.tooltip_scale * 100)}% / 四倍仓 ${Math.round(quadScale * 100)}%`
                : '当前为原版默认 100% 字号，拖动上方滑块即可实时缩放。'}
            </div>
          </div>
        </div>
      </section>

      {/* SECONDARY: Font Inspector (Read-only inspection; font family chosen in ZH patch) */}
      <section class="panel">
        <div class="panel-head">
          <div>
            <h3 class="panel-title">内置开源字体与 Windows 本机字体体检</h3>
            <p class="panel-sub">
              可体检任意本地 <code class="mono">.ttf/.otf</code> 字形数与行高比例。为防止客户端崩溃，字形家族仍沿用游戏/汉化内置字体（国际服可在汉化方案中切换筑紫明朝 / 思源黑体）。
            </p>
          </div>
          <button type="button" class="btn btn-cyan" onClick={browseLocalFont}>
            体检本地 .ttf / .otf
          </button>
        </div>

        <div class="grid-4" style={{ gap: 10 }}>
          {presets.map((p) => (
            <button
              key={p.id}
              type="button"
              class={`choice-tile ${fontCfg.mode === 'preset' && fontCfg.preset_id === p.id ? 'selected' : ''}`}
              onClick={() => {
                updateFont({
                  mode: p.id === 'default' ? 'default' : 'preset',
                  preset_id: p.id,
                  family_name: p.name,
                  local_path: p.path || '',
                });
                if (p.metrics) setMetrics(p.metrics);
              }}
            >
              <div class="choice-title">{p.name}</div>
              <div class="choice-desc">{p.description || p.desc}</div>
            </button>
          ))}
        </div>

        <div class="grid-2" style={{ gap: 14 }}>
          <div class="field">
            <label class="field-label">
              {loadingFonts ? '正在扫描 Windows 本机字体...' : `搜索 Windows 本机已安装字体 (${sysFonts.length} 个)`}
            </label>
            <input
              class="input"
              placeholder="输入字体名筛选，如 微软雅黑 / HarmonyOS / 黑体..."
              value={fontSearch}
              onInput={(e) => setFontSearch((e.target as HTMLInputElement).value)}
            />
            <select
              class="select"
              size={5}
              style={{ height: 120 }}
              value={fontCfg.local_path}
              onChange={(e) => {
                const path = (e.target as HTMLSelectElement).value;
                const hit = sysFonts.find((s) => s.file_path === path);
                if (hit) inspectPath(hit.file_path, hit.display_name);
              }}
            >
              {filteredSysFonts.slice(0, 80).map((f) => (
                <option key={f.file_path} value={f.file_path}>
                  {f.display_name} ({(f.size_bytes / 1048576).toFixed(1)} MB)
                </option>
              ))}
            </select>
          </div>

          <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
            <div class="field-label">SFNT 字体健康度与聊天图标体检</div>
            {metrics ? (
              <div class={`notice ${metrics.oversized_chat_icon_warning ? 'notice-warn' : 'notice-ok'}`}>
                <div>
                  字体族：<strong>{metrics.family_name_zh || metrics.family_name_en}</strong> ({metrics.sfnt_flavor})
                </div>
                <div class="tabular" style={{ marginTop: 4 }}>
                  总字形数：<strong>{metrics.num_glyphs.toLocaleString()}</strong> · CJK 中文字形：
                  <strong>{metrics.cjk_glyph_count.toLocaleString()}</strong>
                </div>
                <div class="tabular" style={{ marginTop: 4 }}>
                  行高比例 <code class="mono">win_height_ratio</code>：<strong>{metrics.win_height_ratio.toFixed(2)}</strong>
                  {metrics.oversized_chat_icon_warning
                    ? ' ⚠ 偏高，聊天栏小图标可能放大，已推荐自动行距补偿'
                    : ' ✅ 聊天图标比例正常，无错位风险'}
                </div>
              </div>
            ) : (
              <div class="notice">
                当前选用：<strong>{fontCfg.family_name || fontCfg.preset_id}</strong>。点击左侧任一 Windows 系统字体或本地字体文件即可查看实时 SFNT 字形数与行高体检报告。
              </div>
            )}

            <ToggleSwitch
              checked={Boolean(fontCfg.pseudo_sc)}
              onChange={(v) => updateFont({ pseudo_sc: v })}
              label="万能动态繁转简（cmap 字形重映射）"
              hint="仅保存偏好。需要简体中文时，请在国际服安装方案中选择简体汉化。"
            />
          </div>
        </div>
      </section>
    </div>
  );
}
