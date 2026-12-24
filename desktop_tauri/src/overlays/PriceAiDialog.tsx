import { useEffect, useMemo, useRef, useState } from 'preact/hooks';
import { api, type LocalPriceFacts } from '../api/tauri';
import type { ParsedClipboardItem } from '../types/ipc';
import { CATEGORIES, tradeFeatures } from './tradeCategories';

// Build a new allow-listed object. Never spread an IPC item into a model request.
function itemFacts(item: ParsedClipboardItem): LocalPriceFacts {
  const can = tradeFeatures(item.trade2_category);
  const stats = item.local_stats;
  const ws = item.waystone_stats;
  const values: Record<string, number> = {};
  const add = (feature: string, key: string, value: number) => {
    if (can(feature) && Number.isFinite(value) && value > 0) values[key] = value;
  };
  add('ilvl', '物等', item.ilvl);
  add('quality', '品质', item.quality);
  add('gem_level', '宝石等级', item.gem_level);
  add(can('gem_sockets') ? 'gem_sockets' : 'rune_sockets', '插槽', item.sockets);
  add('dps', '物理秒伤', stats.pdps);
  add('dps', '元素秒伤', stats.edps);
  add('dps', '总秒伤', stats.total_dps);
  add('defence', '护甲', stats.armour);
  add('defence', '闪避', stats.evasion);
  add('defence', '能量护盾', stats.energy_shield);
  add('block', '格挡', stats.block);
  add('spirit', '精魂', stats.spirit);
  add('waystone', '引路阶', item.waystone_tier);
  add('waystone', '掉图率', ws.drop_chance);
  add('waystone', '怪群规模', ws.packsize);
  add('waystone', '稀有怪物', ws.rare_monsters);
  add('waystone', '物品稀有度', ws.iir);
  add('tablet', '碑牌次数', item.tablet_uses);
  add('area_level', '区域等级', item.area_level);
  const mods: LocalPriceFacts['mods'] = [];
  if (can('mods')) {
    for (const mod of [...item.implicits, ...item.explicits, ...item.enchants]) {
      if (typeof mod.stat_id === 'string' && /^[a-z]+\.stat_\d+$/.test(mod.stat_id)) {
        mods.push({
          id: mod.stat_id,
          value: Number.isFinite(mod.roll_val) ? mod.roll_val : null,
          tier: Number.isInteger(mod.tier) && (mod.tier ?? 0) > 0 ? mod.tier : null,
        });
      }
      if (mods.length === 16) break;
    }
  }
  return {
    category: CATEGORIES.find((c) => c.val === item.trade2_category)?.val || '',
    rarity: ['普通', '魔法', '稀有', '传奇', '通货', '宝石'].includes(item.rarity) ? item.rarity : '',
    corrupted: item.corrupted === true, values, mods,
  };
}

export function PriceAiDialog({ item, close }: { item: ParsedClipboardItem; close: () => void }) {
  const dialog = useRef<HTMLDialogElement>(null);
  const facts = useMemo(() => itemFacts(item), [item]);
  const [preview, setPreview] = useState<{ prompt: string; models: string[] } | null>(null);
  const [model, setModel] = useState('');
  const [busy, setBusy] = useState(false);
  const [answer, setAnswer] = useState('');
  const [error, setError] = useState('');
  const submitted = useRef(false);

  useEffect(() => {
    dialog.current?.showModal();
  }, []);

  async function readModels() {
    setError('');
    setBusy(true);
    try {
      setPreview(await api.priceAiPreview(facts));
    } catch (e) {
      setError(String(e));
    } finally {
      setBusy(false);
    }
  }

  async function confirmOnce() {
    if (busy || submitted.current || !preview?.models.includes(model)) return;
    submitted.current = true;
    setBusy(true);
    setError('');
    try {
      setAnswer(await api.priceAiExplain(facts, model, preview.prompt, true));
    } catch (e) {
      setError(String(e));
    } finally {
      setBusy(false);
    }
  }

  return (
    <dialog ref={dialog} aria-label="本机 AI 解读" onCancel={close}
      style={{ background: 'var(--p-bg-surface)', border: 0, color: 'inherit', padding: 0, width: '92%' }}>
      <div class="hud-paste-box">
        <strong class="hud-empty-title">AI 解读 · 本机 Ollama</strong>
        <div>只连接本机 127.0.0.1:11434。工具不扣额度或服务费。请仅使用可信的本机服务，如自行转发可能产生费用。</div>
        {!preview && <div>先读取已安装模型列表，此步不向模型发送物品信息。不会发送账号、物品名、剪贴板原文或挂单。</div>}
        {preview && !answer && <>
          <label>选择本次模型　
            <select class="hud-btn" disabled={submitted.current} value={model}
              onChange={(e) => setModel((e.target as HTMLSelectElement).value)}>
              <option value="">请选择</option>
              {preview.models.map((name) => <option key={name} value={name}>{name}</option>)}
            </select>
          </label>
          <div>本次发给所选模型的完整内容：</div>
          <textarea readOnly class="hud-paste-ta" rows={9} value={preview.prompt} />
        </>}
        {answer && <>
          <div>{model} · 仅供参考，不自动采用报价或修改搜索条件。</div>
          <textarea readOnly class="hud-paste-ta" rows={12} value={answer} />
        </>}
        {error && <div role="alert" style={{ color: 'var(--p-crimson)' }}>{error}</div>}
        <div class="hud-foot-left">
          <button type="button" class="hud-btn" onClick={close}>{submitted.current ? '关闭' : '取消'}</button>
          {!preview ? (
            <button type="button" class="hud-btn hud-btn-gold" disabled={busy} onClick={readModels}>
              {busy ? '读取中…' : '读取本机模型并预览'}
            </button>
          ) : (!submitted.current || busy) && (
            <button type="button" class="hud-btn hud-btn-gold" disabled={!model || busy} onClick={confirmOnce}>
              {busy ? '本机解读中…' : '确认仅发送本次'}
            </button>
          )}
        </div>
      </div>
    </dialog>
  );
}
