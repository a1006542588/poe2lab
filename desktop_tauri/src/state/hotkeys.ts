import type { AppConfig, HotkeyStats } from '../types/ipc';

export const HOTKEYS = [
  { key: 'price_check', name: '悬停快速查价', fallback: 'Ctrl+D' },
  { key: 'market_search', name: '游戏内中文市集', fallback: 'Alt+S' },
  { key: 'watchlist_toggle', name: '多物品实时行情看板', fallback: 'Alt+M' },
  { key: 'expedition_overlay', name: '炸坟最优选择浮层', fallback: 'Alt+F' },
  { key: 'map_hud', name: '透明刷图效率浮层', fallback: 'Alt+H' },
  { key: 'stash_scan', name: '刷图记账 · 悬停预览', fallback: 'Alt+V' },
  { key: 'hud_lock', name: '浮窗鼠标穿透锁定', fallback: 'Alt+L' },
  { key: 'hideout', name: '一键回藏身处', fallback: 'F5' },
  { key: 'reload_filter', name: '重载掉落过滤', fallback: 'F6' },
  { key: 'toggle_show', name: '显示 / 隐藏主窗口', fallback: 'F9' },
] as const;

export type Hotkey = typeof HOTKEYS[number]['key'];
const modifiers = ['Ctrl', 'Alt', 'Shift'];
const aliases = new Map(Object.entries({
  CTRL: 'Ctrl', CONTROL: 'Ctrl', ALT: 'Alt', MENU: 'Alt', SHIFT: 'Shift', ESC: 'Esc', ESCAPE: 'Esc',
  SPACE: 'Space', TAB: 'Tab', ENTER: 'Enter', RETURN: 'Enter', BACKSPACE: 'Backspace', '~': '`',
}));

export function normalizeHotkey(raw: string): string | null {
  if (/^(?:none|off|disabled|禁用)?$/i.test(raw.trim())) return 'off';
  const parts = raw.split('+').map(p => p.trim().toUpperCase()).map(p => aliases.get(p) ?? p);
  const keys = parts.filter(p => !modifiers.includes(p));
  if (keys.length !== 1 || keys[0] !== parts.at(-1) || new Set(parts).size !== parts.length) return null;
  const [key] = keys;
  if (!/^(?:F(?:[1-9]|10|11))$/.test(key) &&
      (parts.length === 1 || !/^(?:[A-Z0-9`=\[\]-]|Space|Tab|Enter|Esc|Backspace)$/.test(key))) return null;
  if (parts.includes('Alt') && (key === 'Tab' || key === 'F4')) return null;
  const combo = [...modifiers.filter(p => parts.includes(p)), key].join('+');
  return combo === 'Ctrl+C' || combo === 'Ctrl+V' ? null : combo;
}

// Keep native editing gestures available. A shortcut can also be typed as text.
export function recordedCombo(e: KeyboardEvent) {
  if (e.isComposing || e.repeat || e.metaKey || ['Shift', 'Control', 'Alt', 'Meta', 'AltGraph'].includes(e.key)) return;
  if (!e.ctrlKey && !e.altKey && !/^F\d+$/.test(e.key)) return;
  if (e.ctrlKey && !e.shiftKey && !e.altKey && /^Key[ACVXYZ]$/.test(e.code)) return;
  const key = /^(Key[A-Z]|Digit[0-9])$/.test(e.code) ? e.code.slice(-1) : e.code === 'Space' ? 'Space' : e.key;
  return [e.ctrlKey && 'Ctrl', e.altKey && 'Alt', e.shiftKey && 'Shift', key].filter(Boolean).join('+');
}

// Validate aliases and swaps against all active actions, but only write the
// fields deliberately changed. Older clients may have unrelated saved keys.
export function bindingPlan(saved: Record<string, string>, draft: Partial<Record<Hotkey, string>>) {
  const used = new Map<string, { name: string; changed: boolean }>();
  const patch: Record<string, string> = {};
  const errors: string[] = [];
  const existing: string[] = [];
  for (const { key, name, fallback } of HOTKEYS) {
    const original = saved[key] ?? fallback;
    const value = normalizeHotkey(draft[key] ?? original);
    if (value === null) {
      (draft[key] == null ? existing : errors).push(`${name}：请用组合键或 F1–F11，避开 Win、F12、Ctrl+C/V、Alt+Tab 和 Alt+F4。`);
      continue;
    }
    const changed = draft[key] != null && value !== normalizeHotkey(original);
    if (changed) patch[key] = value;
    if (value === 'off') continue;
    const other = used.get(value);
    if (other) (changed || other.changed ? errors : existing).push(`${value} 同时用于「${other.name}」和「${name}」，请更换其中一项。`);
    else used.set(value, { name, changed });
  }
  return { patch, errors, existing };
}

export function shortcut(config: AppConfig | null, key: Hotkey): string {
  if (config?.hotkeys_enabled === false) return '';
  const saved = config?.hotkeys?.[key] ?? HOTKEYS.find(h => h.key === key)!.fallback;
  const value = normalizeHotkey(saved);
  return !value || value === 'off' ? '' : value;
}

export function copyAction(config: AppConfig | null) {
  return config?.realm === 'cn' && config.hotkeys_enabled && config.hotkeys_game_only
    ? config.cn_copy_action ?? 'off' : 'off';
}

export function hotkeyStatus(config: AppConfig | null, stats: HotkeyStats | null) {
  const system = config?.realm === 'cn' && config.hotkeys_game_only && config.cn_system_hotkeys !== false;
  const status = (label: string, detail: string, ready = false) => ({ label, detail, ready, system });
  if (config?.hotkeys_enabled === false) return status('已关闭', '快捷键已关闭');
  if (!config || !stats) return status('待检测', '正在检查快捷键状态');
  if (!stats.ok) return status('未就绪', stats.last_error || '读取快捷键状态失败');
  if (Boolean(stats.system_mode) !== system) return status('同步中', '正在同步快捷键模式');
  if (system) {
    if (!stats.system_running) return status('未就绪', 'Windows 系统热键未启动');
    if (stats.system_conflicts?.length) return status('有冲突', `系统热键有 ${stats.system_conflicts.length} 项冲突，详见设置`);
    if (!stats.system_active) return status('待进游戏', 'Windows 系统热键 · 等待国服游戏切回前台');
    if (!stats.system_registered) return status('未注册', 'Windows 系统热键 · 暂无已注册键位');
    return status('已就绪', `Windows 系统热键 · 已注册 ${stats.system_registered} 项`, true);
  }
  if (!stats.dll_loaded || !stats.stats?.hook_alive || !stats.stats.enabled) return status('未就绪', '原生热键未启动');
  return status('已就绪', `原生热键 · ${config.hotkeys_game_only ? '游戏及浮窗内生效' : '全局生效'}`, true);
}
