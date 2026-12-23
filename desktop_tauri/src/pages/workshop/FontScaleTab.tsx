import { useEffect, useState } from 'preact/hooks';
import { api } from '../../api/tauri';
import { useAppStore } from '../../state/appStore';
import { ToggleSwitch } from '../../components/UiKit';
import type { FontMetricsInfo, SystemFontEntry } from '../../types/ipc';

export function FontScaleTab() {
  const { config, patchConfig, pushToast } = useAppStore();

  const [presets, setPresets] = useState<any[]>([]);
  const [sysFonts, setSysFonts] = useState<SystemFontEntry[]>([]);
  const [loadingFonts, setLoadingFonts] = useState(true);
  const [fontSearch, setFontSearch] = useState('');
  const [metrics, setMetrics] = useState<FontMetricsInfo | null>(null);
  const fontCfg = config?.custom_font || {
    mode: 'preset',
    preset_id: 'chill_round_m',
    family_name: '寒蝉全圆体',
    local_path: '',
    ui_scale: 1.0,
    tooltip_scale: 1.0,
    quad_stash_scale: 1.0,
    line_spacing: 1.2,
    pseudo_sc: false,
  };
  const quadScale = (fontCfg as any).quad_stash_scale ?? 1.0;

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

  const updateFont = (partial: Record<string, any>) =>
    patchConfig({ custom_font: { ...fontCfg, ...partial } });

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

  const filteredSysFonts = sysFonts.filter(
    (f) =>
      !fontSearch.trim() ||
      f.display_name.toLowerCase().includes(fontSearch.trim().toLowerCase()) ||
      f.file_path.toLowerCase().includes(fontSearch.trim().toLowerCase()),
  );

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
      <section class="panel panel-gold">
        <div class="panel-head">
          <div>
            <h3 class="panel-title">内置开源字体与 Windows 本机字体选择</h3>
            <p class="panel-sub">
              内置 SIL OFL 开源「寒蝉半圆体」，也可直接挑选本机任意系统字体或本地 `.ttf/.otf` 文件，自动校验字形与聊天图标比例。
            </p>
          </div>
          <button type="button" class="btn btn-cyan" onClick={browseLocalFont}>
            选择本地 .ttf / .otf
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
              hint="在国际服繁体模式下，直接将任何自选字体的繁体码位映射为简体字形并重算 OpenType 校验和"
            />
          </div>
        </div>
      </section>

      {/* UI / Tooltip / Quad Stash Scale Sliders */}
      <section class="panel">
        <div class="panel-head">
          <div>
            <h3 class="panel-title">游戏内 UI / 悬浮窗 / 四倍仓字号缩放与行距</h3>
            <p class="panel-sub">无损修改 uisettings.xml，完整保留 WeGame 过滤色、词缀配色与下拉框配置。</p>
          </div>
          <button
            type="button"
            class="btn btn-primary"
            onClick={() => pushToast('字体与 UI 缩放配置已保存，下次应用补丁时将自动写入！', 'ok')}
          >
            保存字体配置
          </button>
        </div>

        <div class="grid-2" style={{ gap: 16 }}>
          <div class="field">
            <label class="field-label">
              <span>全局界面 UI 字号缩放</span>
              <span class="tabular">{Math.round(fontCfg.ui_scale * 100)}%</span>
            </label>
            <input
              class="range"
              type="range"
              min={80}
              max={140}
              value={Math.round(fontCfg.ui_scale * 100)}
              onInput={(e) => updateFont({ ui_scale: Number((e.target as HTMLInputElement).value) / 100 })}
            />
          </div>

          <div class="field">
            <label class="field-label">
              <span>装备悬浮窗 (Tooltip) 字号缩放</span>
              <span class="tabular">{Math.round(fontCfg.tooltip_scale * 100)}%</span>
            </label>
            <input
              class="range"
              type="range"
              min={80}
              max={145}
              value={Math.round(fontCfg.tooltip_scale * 100)}
              onInput={(e) => updateFont({ tooltip_scale: Number((e.target as HTMLInputElement).value) / 100 })}
            />
          </div>

          <div class="field">
            <label class="field-label">
              <span>四倍仓 / 堆叠数字字号缩放</span>
              <span class="tabular">{Math.round(quadScale * 100)}%</span>
            </label>
            <input
              class="range"
              type="range"
              min={80}
              max={140}
              value={Math.round(quadScale * 100)}
              onInput={(e) => updateFont({ quad_stash_scale: Number((e.target as HTMLInputElement).value) / 100 })}
            />
          </div>

          <div class="field">
            <label class="field-label">
              <span>装备悬浮窗行距微调</span>
              <span class="tabular">{fontCfg.line_spacing.toFixed(2)}</span>
            </label>
            <input
              class="range"
              type="range"
              min={90}
              max={160}
              value={Math.round(fontCfg.line_spacing * 100)}
              onInput={(e) => updateFont({ line_spacing: Number((e.target as HTMLInputElement).value) / 100 })}
            />
          </div>
        </div>
      </section>
    </div>
  );
}
