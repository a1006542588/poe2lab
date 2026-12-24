import { useState } from 'preact/hooks';
import { api } from '../../api/tauri';
import { useAppStore } from '../../state/appStore';
import { marketInfo, quoteInfo, useRealmMarket } from '../../state/realmMarket';
import { formatShortPrice, SegmentedControl, ToggleSwitch } from '../../components/UiKit';
import type { MarketItemRow, MarketUpdatedPayload, Realm, RealmCustomPrices } from '../../types/ipc';

const CATEGORIES = [
  { key: 'Currency', label: '通货' },
  { key: 'Omen', label: '预兆' },
  { key: 'Tablet', label: '先驱碑牌' },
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
  const [draftVal, setDraftVal] = useState<Record<string, string>>({});
  const [draftUnit, setDraftUnit] = useState<Record<string, 'D' | 'C' | 'E'>>({});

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

  function saveSingleItem(nameEn: string, nameCn: string, category: string, raw: string, unit: 'D' | 'C' | 'E') {
    if (raw === undefined || raw.trim() === '') return;
    const val = Number(raw);
    if (!Number.isFinite(val) || val < 0) {
      pushToast('请输入有效数字（输入 0 代表在物价标签中隐藏该物品）', 'err');
      return;
    }
    return save(() => api.updateCustomPrice(editRealm, nameEn, {
      value: val,
      unit,
      name_cn: nameCn,
      name_en: nameEn,
      category,
      custom: true,
      updated_at: Math.floor(Date.now() / 1000),
    }), `已保存「${nameCn}」定价：${val === 0 ? '隐藏' : `${val} ${unit}`}`, nameEn);
  }

  function resetSingleItem(nameEn: string, nameCn: string) {
    return save(() => api.updateCustomPrice(editRealm, nameEn, null), `已移除「${nameCn}」单品定价。`, nameEn);
  }

  const allItems: MarketItemRow[] = market?.available ? market.items : Object.entries(cp.items || {}).map(([key, item]) => ({
    name_en: key, name_cn: item.name_cn || key, category: item.category, divine: 0, chaos: 0, exalted: 0,
  }));
  const filtered = allItems.filter(
    (it) =>
      !search.trim() ||
      it.name_cn.includes(search.trim()) ||
      it.name_en.toLowerCase().includes(search.trim().toLowerCase()) ||
      (it.category || '').toLowerCase().includes(search.trim().toLowerCase()),
  );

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
            <p class="panel-sub">{marketInfo(market)}{!market?.available && ' · 仅显示已保存的自定义配置'}</p>
          </div>
          <input
            class="input"
            style={{ width: 260 }}
            placeholder="搜索神圣石 / 消减预兆 / 裂隙碑牌..."
            value={search}
            onInput={(e) => setSearch((e.target as HTMLInputElement).value)}
          />
        </div>

        <div style={{ maxHeight: 340, overflowY: 'auto' }}>
          <table class="data-table">
            <thead>
              <tr>
                <th>物品名</th>
                <th>分类</th>
                <th>当前生效价</th>
                <th>来源</th>
                <th style={{ width: 250 }}>单品覆写</th>
              </tr>
            </thead>
            <tbody>
              {filtered.slice(0, 60).map((it) => {
                const existing = cp.items?.[it.name_en];
                const curV = draftVal[it.name_en] ?? (existing ? String(existing.value) : '');
                const curU = draftUnit[it.name_en] ?? ((existing?.unit as 'D' | 'C' | 'E') || (it.divine >= 1 ? 'D' : 'E'));
                return (
                  <tr key={it.name_en}>
                    <td>
                      <div style={{ fontWeight: 600 }}>{it.name_cn}</div>
                      <div style={{ fontSize: 11.5, color: 'var(--text-3)' }}>{it.name_en}</div>
                    </td>
                    <td style={{ color: 'var(--text-2)' }}>{it.category || '--'}</td>
                    <td class="tabular" title={quoteInfo(it)} style={{ fontWeight: 700, color: it.suppressed ? 'var(--text-3)' : 'var(--gold)' }}>
                      {market?.available ? formatShortPrice(it) : '--'}
                    </td>
                    <td style={{ fontSize: 12, color: it.is_custom ? 'var(--cyan)' : 'var(--text-3)' }}>
                      {!market?.available ? '已保存配置' : it.price_source === 'custom_item'
                        ? '单品自定'
                        : it.is_custom
                        ? '汇率/倍率'
                        : quoteInfo(it) || '参考价'}
                    </td>
                    <td>
                      <div style={{ display: 'flex', gap: 5, alignItems: 'center' }}>
                        <input
                          class="input mono"
                          style={{ width: 76, padding: '4px 7px' }}
                          placeholder="数值"
                          value={curV}
                          onInput={(e) =>
                            setDraftVal((p) => ({ ...p, [it.name_en]: (e.target as HTMLInputElement).value }))
                          }
                        />
                        <select
                          class="select"
                          style={{ width: 58, padding: '4px 5px' }}
                          value={curU}
                          onChange={(e) =>
                            setDraftUnit((p) => ({
                              ...p,
                              [it.name_en]: (e.target as HTMLSelectElement).value as 'D' | 'C' | 'E',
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
                          onClick={() => saveSingleItem(it.name_en, it.name_cn, it.category || 'Currency', curV, curU)}
                        >
                          保存
                        </button>
                        {existing && (
                          <button
                            type="button"
                            class="btn btn-sm btn-ghost"
                            onClick={() => resetSingleItem(it.name_en, it.name_cn)}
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
