import { useEffect, useState } from 'preact/hooks';
import { api } from '../api/tauri';
import type { Realm } from '../types/ipc';
import { marketItemText, MARKET_PATTERNS, readPatterns } from './marketPatterns';

interface Props {
  realm: Realm;
  pattern: string;
  apply: (s: string) => void;
  flash: (s: string) => void;
}

export function MarketPatternMenu({ realm, pattern, apply, flash }: Props) {
  const key = `poe2lab_market_patterns_v1_${realm}`;
  const [saved, setSaved] = useState(() => readPatterns(localStorage.getItem(key)));
  const [text, setText] = useState(pattern);
  const [error, setError] = useState('');

  function persist(next: string[]) {
    localStorage.setItem(key, JSON.stringify(next));
    setSaved(next);
  }
  async function submit(value: string, save = false) {
    try {
      const s = value.trim();
      if (s) await api.matchMarketText(s, []);
      if (save && s) {
        if (saved.length >= 30 && !saved.includes(s)) {
          setError('常用正则已满 30 条，请先删除一条。');
          return;
        }
        persist([s, ...saved.filter(x => x !== s)]);
        flash('已保存到当前区服的常用正则');
      }
      apply(s);
    } catch (e) { setError(String(e)); }
  }
  return (
    <div class="mkt-dd-list">
      <input class="mkt-input" type="text" value={text} maxLength={160}
        placeholder="仅筛选已载入物品，如 生命|抗性"
        onInput={e => { setText(e.currentTarget.value); setError(''); }}
        onKeyDown={e => { if (e.key === 'Enter' && !e.isComposing) void submit(text); }} />
      <div class="mkt-dd-head">
        <button type="button" class="mkt-link-btn" onClick={() => void submit(text)}>应用</button>
        <button type="button" class="mkt-link-btn" disabled={!text.trim()} onClick={() => void submit(text, true)}>保存并用</button>
        <button type="button" class="mkt-link-btn" disabled={!text} onClick={() =>
          void navigator.clipboard.writeText(text).then(() => flash('正则已复制'), () => setError('请选中输入框内容手动复制。'))
        }>复制</button>
        <button type="button" class="mkt-link-btn" onClick={() => apply('')}>停用</button>
      </div>
      {error && <div class="mkt-error-box">{error}</div>}
      {saved.map(s => (
        <div class="mkt-dd-item" key={s} title={s} onClick={() => { setText(s); setError(''); }}>
          <span class="mkt-tab-title">{s}</span>
          <button type="button" class="mkt-dd-del" onClick={e => {
            e.stopPropagation();
            try { persist(saved.filter(x => x !== s)); } catch { setError('保存失败。'); }
          }}>移除</button>
        </div>
      ))}
      <div class="mkt-dd-head">内置正则 · 点击填入，可编辑</div>
      {MARKET_PATTERNS.map(([label, s]) => (
        <button key={label} type="button" class="mkt-link-btn" title={s}
          onClick={() => { setText(s); setError(''); }}>{label}</button>
      ))}
    </div>
  );
}

export function useLocalMatches(rows: any[], pattern: string) {
  const [result, setResult] = useState<{ rows: any[]; pattern: string; matches: Set<number>; error?: string }>();
  useEffect(() => {
    if (!pattern) { setResult(undefined); return; }
    let stale = false;
    void api.matchMarketText(pattern, rows.map(marketItemText)).then(
      indexes => { if (!stale) setResult({ rows, pattern, matches: new Set(indexes) }); },
      e => { if (!stale) setResult({ rows, pattern, matches: new Set(), error: String(e) }); },
    );
    return () => { stale = true; };
  }, [rows, pattern]);
  if (!pattern) return { matches: null };
  return result?.rows === rows && result.pattern === pattern ? result : { matches: new Set<number>() };
}
