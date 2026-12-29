import { useMemo, useState } from 'preact/hooks';
import { api } from '../../api/tauri';
import { useAppStore } from '../../state/appStore';
import { marketInfo, quoteInfo, useRealmMarket } from '../../state/realmMarket';
import { formatShortPrice, SegmentedControl, ToggleSwitch } from '../../components/UiKit';
import type { MarketUpdatedPayload, Realm, RealmCustomPrices } from '../../types/ipc';
import { amountText, filterPrices, priceRows, type PriceRow } from './iconPricing';

const CATEGORIES = [
  { key: 'Currency', label: '通货' },
  { key: 'Omen', label: '预兆' },
  { key: 'Tablet', label: '先驱碑牌' },
  { key: 'Waystone', label: '引路石' },
  { key: 'Unique', label: '传奇暗金' },
  { key: 'Expedition', label: '先祖炸坟' },
];

export function CustomPricesTab() {
  const { config } = useAppStore();
  return config && <PriceEditor key={config.realm} realm={config.realm} />;
}

function PriceEditor({ realm }: { realm: Realm }) {
  const [editRealm, setEditRealm] = useState<Realm>(realm);
  return <RealmEditor key={editRealm} editRealm={editRealm} onChange={setEditRealm} />;
}

function RealmEditor({ editRealm, onChange }: { editRealm: Realm; onChange: (realm: Realm) => void }) {
  const { config, pushToast } = useAppStore();
  const { market, accept } = useRealmMarket(editRealm);
  const [saving, setSaving] = useState(false);
  const [search, setSearch] = useState('');
  const [group, setGroup] = useState('');
  const [draftVal, setDraftVal] = useState<Record<string, string>>({});
  const [draftUnit, setDraftUnit] = useState<Record<string, 'D' | 'C' | 'E'>>({});
  const [newName, setNewName] = useState('');
  const [newCategory, setNewCategory] = useState('传奇暗金');
  const [newVal, setNewVal] = useState('');
  const [newUnit, setNewUnit] = useState<'D' | 'C' | 'E'>('D');

  const cp: RealmCustomPrices = config?.price_patch_options?.custom_prices?.[editRealm] || {
    enabled: false,
    de_rate: 0,
    dc_rate: 0,
    global_mult: 1.0,
    category_mults: {},
    items: {},
    updated_at: 0,
  };

  async function save(write: () => Promise<MarketUpdatedPayload>, message: string, itemKey?: string) {
    if (saving) return;
    setSaving(true);
    const prefix = editRealm === 'cn' ? '国服' : '国际服';
    try {
      const result = await write();
      if (result?.realm !== editRealm) throw new Error('返回的区服与编辑区服不一致，请重新读取配置。');
      accept(result);
      if (itemKey) {
        setDraftVal((prev) => { const next = { ...prev }; delete next[itemKey]; return next; });
        setDraftUnit((prev) => { const next = { ...prev }; delete next[itemKey]; return next; });
      }
      pushToast(`${prefix}：${message}${result.available ? '' : '（暂无参考行情）'}`, 'ok');
    } catch (err) {
      pushToast(`${prefix}保存失败：${String(err)}`, 'err');
    } finally {
      setSaving(false);
    }
  }

  function saveConfig(next: RealmCustomPrices) {
    return save(() => api.updateCustomPricesConfig(editRealm, next), '已保存汇率与倍率设置。');
  }

  function saveSingleItem(row: PriceRow, raw: string, unit: 'D' | 'C' | 'E') {
    if (raw === undefined || raw.trim() === '') return;
    const val = Number(raw);
    if (!Number.isFinite(val) || val < 0) {
      pushToast('请输入有效数字（输入 0 代表在物价标签中隐藏该物品）', 'err');
      return;
    }
    return save(() => api.updateCustomPrice(editRealm, row.key, {
      value: val,
      unit,
      name_cn: row.name_cn,
      name_en: row.name_en,
      category: row.category || 'Currency',
      custom: true,
      updated_at: Math.floor(Date.now() / 1000),
    }), `已保存「${row.name_cn}」定价：${val === 0 ? '隐藏' : `${val} ${unit}`}${cp.enabled ? '' : '，启用本服覆盖后生效'}`, row.key);
  }

  function resetSingleItem(row: PriceRow) {
    return save(() => api.updateCustomPrice(editRealm, row.key, null),
      `已移除「${row.name_cn}」单品定价。`, row.key);
  }

  function addManualCustomItem() {
    const cleanName = newName.trim();
    if (!cleanName) {
      pushToast('请输入要单独定价的物品或传奇名称（支持中文或英文名）', 'err');
      return;
    }
    const val = Number(newVal);
    if (!Number.isFinite(val) || val < 0 || newVal.trim() === '') {
      pushToast('请输入有效价格数字（输入 0 代表在物价标签中隐藏）', 'err');
      return;
    }
    const isAscii = /^[\x20-\x7e]+$/.test(cleanName);
    return save(
      async () => {
        const res = await api.updateCustomPrice(editRealm, cleanName, {
          value: val,
          unit: newUnit,
          name_cn: cleanName,
          name_en: isAscii ? cleanName : '',
          category: newCategory || '传奇暗金',
          custom: true,
          updated_at: Math.floor(Date.now() / 1000),
        });
        setNewName('');
        setNewVal('');
        return res;
      },
      `已新增「${cleanName}」独立定价：${val === 0 ? '隐藏' : `${val} ${newUnit}`}${cp.enabled ? '' : '，启用本服覆盖后生效'}`,
    );
  }

  const allItems = useMemo(() => priceRows(market?.available ? market.items : [], cp.items || {}), [market, cp.items]);
  const filtered = useMemo(() => filterPrices(allItems, search, group), [allItems, search, group]);

  return (
    <fieldset disabled={saving} style={{ display: 'flex', flexDirection: 'column', gap: 16, border: 0, margin: 0, padding: 0, minWidth: 0 }}>
      <section class="panel panel-gold">
        <div class="panel-head">
          <div>
            <h3 class="panel-title">自定义物价汇率与 4 层叠加定价引擎</h3>
            <p class="panel-sub">
              优先级：单品固定价 &gt; 品类倍率 &gt; 基准汇率/全局倍率 &gt; 参考价。仅修改所选区服。
            </p>
          </div>
          <SegmentedControl<Realm>
            value={editRealm}
            onChange={onChange}
            options={[
              { value: 'cn', label: '腾讯国服定价表' },
              { value: 'global', label: '国际服定价表' },
            ]}
          />
        </div>

        <ToggleSwitch
          checked={cp.enabled}
          onChange={(v) => saveConfig({ ...cp, enabled: v })}
          label={`启用${editRealm === 'cn' ? '腾讯国服' : '国际服'}自定义物价覆盖`}
        />

        <div class="grid-3" style={{ gap: 12 }}>
          <div class="field">
            <label class="field-label">基准汇率：1 神圣石 (D) = ? 崇高石 (E)</label>
            <input
              class="input mono"
              type="number"
              value={cp.de_rate || ''}
              placeholder="0 表示跟随实时汇率"
              onChange={(e) => saveConfig({ ...cp, de_rate: Number((e.target as HTMLInputElement).value) || 0 })}
            />
          </div>
          <div class="field">
            <label class="field-label">基准汇率：1 神圣石 (D) = ? 混沌石 (C)</label>
            <input
              class="input mono"
              type="number"
              value={cp.dc_rate || ''}
              placeholder="0 表示跟随实时汇率"
              onChange={(e) => saveConfig({ ...cp, dc_rate: Number((e.target as HTMLInputElement).value) || 0 })}
            />
          </div>
          <div class="field">
            <label class="field-label">全局物价倍率 (例如 1.15)</label>
            <input
              class="input mono"
              type="number"
              step="0.05"
              value={cp.global_mult}
              onChange={(e) => saveConfig({ ...cp, global_mult: Number((e.target as HTMLInputElement).value) || 1.0 })}
            />
          </div>
        </div>

        <div class="field">
          <div class="field-label">品类独立倍率微调</div>
          <div class="grid-4" style={{ gap: 8 }}>
            {CATEGORIES.map((c) => (
              <label
                key={c.key}
                style={{
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'space-between',
                  gap: 6,
                  padding: '6px 10px',
                  borderRadius: 6,
                  background: 'var(--bg-input)',
                  border: '1px solid var(--border-subtle)',
                  fontSize: 12.5,
                }}
              >
                <span>{c.label}</span>
                <input
                  class="input mono"
                  type="number"
                  step="0.05"
                  style={{ width: 68, padding: '4px 6px' }}
                  value={cp.category_mults?.[c.key] ?? 1.0}
                  onChange={(e) =>
                    saveConfig({
                      ...cp,
                      category_mults: {
                        ...(cp.category_mults || {}),
                        [c.key]: Number((e.target as HTMLInputElement).value) || 1.0,
                      },
                    })
                  }
                />
              </label>
            ))}
          </div>
        </div>
      </section>

      <section class="panel">
        <div class="panel-head">
          <div>
            <h3 class="panel-title">全库单品秒改价（输入 0 可屏蔽标价）</h3>
            <p class="panel-sub">{marketInfo(market)} · 缺价可手动填写。保存后需启用本服覆盖，再安装或刷新补丁。</p>
          </div>
          <div class="chip-row">
            <select class="select" aria-label="筛选标价物品" value={group} style={{ width: 'auto' }}
              onChange={e => { setGroup(e.currentTarget.value); setSearch(''); }}>
              <option value="">全部物品 ({allItems.length})</option>
              <option value="UniqueGear">传奇暗金装备</option>
              <option value="Currency">通货 / 预兆 / 精华</option>
              <option value="Waystone">引路石 · 16 阶</option>
              <option value="Tablet">先驱碑牌 · 8 类</option>
              <option value="Unique">传奇碑牌 · 9 种</option>
            </select>
            <input class="input" style={{ width: 200 }} aria-label="搜索标价物品" placeholder="搜索传奇 / 通货 / T15 / 猎首"
              value={search} onInput={e => setSearch(e.currentTarget.value)} />
          </div>
        </div>

        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6, alignItems: 'center', padding: '8px 10px', marginBottom: 10, borderRadius: 8, background: 'var(--bg-input)', border: '1px solid var(--border-subtle)' }}>
          <span style={{ fontSize: 12, fontWeight: 700, color: 'var(--gold)', marginRight: 2 }}>＋ 手动新增单品/传奇定价</span>
          <input
            class="input"
            style={{ flex: '1 1 180px', minWidth: 150, padding: '4px 8px' }}
            placeholder="输入传奇或物品名（如 Headhunter / 猎首）"
            value={newName}
            onInput={(e) => setNewName((e.target as HTMLInputElement).value)}
          />
          <select
            class="select"
            style={{ width: 112, padding: '4px 6px' }}
            value={newCategory}
            onChange={(e) => setNewCategory((e.target as HTMLSelectElement).value)}
          >
            <option value="传奇暗金">传奇暗金</option>
            <option value="通货">通货</option>
            <option value="预兆">预兆</option>
            <option value="先驱碑牌">先驱碑牌</option>
          </select>
          <input
            class="input mono"
            style={{ width: 78, padding: '4px 7px' }}
            placeholder="价格"
            value={newVal}
            onInput={(e) => setNewVal((e.target as HTMLInputElement).value)}
          />
          <select
            class="select"
            style={{ width: 58, padding: '4px 5px' }}
            value={newUnit}
            onChange={(e) => setNewUnit((e.target as HTMLSelectElement).value as 'D' | 'C' | 'E')}
          >
            <option value="D">D</option>
            <option value="C">C</option>
            <option value="E">E</option>
          </select>
          <button type="button" class="btn btn-sm btn-primary" onClick={addManualCustomItem}>
            新增定价
          </button>
        </div>

        <div style={{ maxHeight: 380, overflowY: 'auto' }}>
          <table class="data-table">
            <thead>
              <tr>
                <th>物品名（命中 {filtered.length} 项）</th>
                <th>分类</th>
                <th>当前生效价</th>
                <th>来源</th>
                <th style={{ width: 250 }}>单品覆写</th>
              </tr>
            </thead>
            <tbody>
              {filtered.slice(0, 100).map((it) => {
                const { key, quote } = it;
                const existing = cp.items?.[key];
                const curV = draftVal[key] ?? (existing ? String(existing.value) : '');
                const curU = draftUnit[key] ?? ((existing?.unit as 'D' | 'C' | 'E') || ((quote?.divine || 0) >= 1 ? 'D' : 'E'));
                const hidden = quote?.suppressed || (cp.enabled && existing?.value === 0);
                const quoted = quote && Number.isFinite(quote.exalted) && quote.exalted > 0;
                return (
                  <tr key={key}>
                    <td>
                      <div style={{ fontWeight: 600 }}>{it.name_cn}</div>
                      <div style={{ fontSize: 11.5, color: 'var(--text-3)' }}>{it.name_en}</div>
                    </td>
                    <td style={{ color: 'var(--text-2)' }}>{it.base?.category === 'Unique' ? '传奇碑牌' : it.category || '--'}</td>
                    <td class="tabular" title={quoteInfo(quote)} style={{ fontWeight: 700, color: hidden || !quoted ? 'var(--text-3)' : 'var(--gold)' }}>
                      {hidden ? '已隐藏' : quoted && existing && quote.price_source === 'custom_item' ? `${existing.value} ${existing.unit}`
                        : quoted ? quote.exalted < 1 ? `${amountText(quote.exalted)} E` : formatShortPrice(quote)
                        : existing && cp.enabled ? `已设 ${existing.value} ${existing.unit}` : '待定价'}
                    </td>
                    <td style={{ fontSize: 12, color: quote?.is_custom ? 'var(--cyan)' : 'var(--text-3)' }}>
                      {existing && !cp.enabled ? '已保存 · 未启用' : hidden || quote?.price_source === 'custom_item'
                        ? '单品自定' : !quoted ? existing ? '已保存 · 待同步' : '暂无报价'
                        : quote.is_custom ? '汇率/倍率' : quoteInfo(quote) || '参考价'}
                    </td>
                    <td>
                      <div style={{ display: 'flex', gap: 5, alignItems: 'center' }}>
                        <input
                          class="input mono"
                          style={{ width: 76, padding: '4px 7px' }}
                          placeholder="数值"
                          value={curV}
                          onInput={(e) =>
                            setDraftVal((p) => ({ ...p, [key]: (e.target as HTMLInputElement).value }))
                          }
                        />
                        <select
                          class="select"
                          style={{ width: 58, padding: '4px 5px' }}
                          value={curU}
                          onChange={(e) =>
                            setDraftUnit((p) => ({
                              ...p,
                              [key]: (e.target as HTMLSelectElement).value as 'D' | 'C' | 'E',
                            }))
                          }
                        >
                          <option value="D">D</option>
                          <option value="C">C</option>
                          <option value="E">E</option>
                        </select>
                        <button
                          type="button"
                          class="btn btn-sm btn-primary"
                          onClick={() => saveSingleItem(it, curV, curU)}
                        >
                          保存
                        </button>
                        {existing && (
                          <button
                            type="button"
                            class="btn btn-sm btn-ghost"
                            onClick={() => resetSingleItem(it)}
                          >
                            还原
                          </button>
                        )}
                      </div>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </section>
    </fieldset>
  );
}
