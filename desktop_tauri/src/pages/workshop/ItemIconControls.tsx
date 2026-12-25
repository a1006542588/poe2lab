import { useLayoutEffect, useMemo, useRef, useState } from 'preact/hooks';
import { SegmentedControl, ToggleSwitch } from '../../components/UiKit';
import type { MarketUpdatedPayload } from '../../types/ipc';
import { ICON_BASES, iconQuotes, itemAmount } from './iconPricing';
import { api } from '../../api/tauri';
import { quoteInfo } from '../../state/realmMarket';
import waystone_white from '../../../src-tauri/resources/icons/waystone_white.png';
import waystone_yellow from '../../../src-tauri/resources/icons/waystone_yellow.png';
import waystone_red from '../../../src-tauri/resources/icons/waystone_red.png';
import waystone_t16 from '../../../src-tauri/resources/icons/waystone_t16.png';
import tablet_breach from '../../../src-tauri/resources/icons/tablet_breach.png';
import tablet_delirium from '../../../src-tauri/resources/icons/tablet_delirium.png';
import tablet_expedition from '../../../src-tauri/resources/icons/tablet_expedition.png';
import tablet_ritual from '../../../src-tauri/resources/icons/tablet_ritual.png';
import tablet_irradiated from '../../../src-tauri/resources/icons/tablet_irradiated.png';
import tablet_overseer from '../../../src-tauri/resources/icons/tablet_overseer.png';
import tablet_abyss from '../../../src-tauri/resources/icons/tablet_abyss.png';
import tablet_temple from '../../../src-tauri/resources/icons/tablet_temple.png';
import uncut_skill_gem from '../../../src-tauri/resources/icons/uncut_skill_gem.png';
import uncut_support_gem from '../../../src-tauri/resources/icons/uncut_support_gem.png';
import uncut_spirit_gem from '../../../src-tauri/resources/icons/uncut_spirit_gem.png';
import {
  GROUPS, HIGH, ITEMS, PAINTED_LABELS, countGroup, editStyles, groupItems, previewStyle,
  replaceGroup, selection, selectionPatch, styleOf, validLabel,
  type Art, type Group, type Override, type Overrides, type PaintedKey, type Position, type Props,
} from './itemIconOptions';

const PAINTED: Record<PaintedKey, string> = {
  waystone_white, waystone_yellow, waystone_red, waystone_t16,
  tablet_breach, tablet_delirium, tablet_expedition, tablet_ritual,
  tablet_irradiated, tablet_overseer, tablet_abyss, tablet_temple,
  uncut_skill_gem, uncut_support_gem, uncut_spirit_gem,
};
const artKeys = Object.keys(PAINTED_LABELS) as PaintedKey[];

type PricePreview = { market: MarketUpdatedPayload | null; currency: Record<string, any> };

export function ItemIconControls({ options, enabled, save, market, currency }: Props & PricePreview) {
  const [editing, setEditing] = useState(false);
  const selected = selection(options);
  const painted = ITEMS.filter(i => selected.has(i.id) &&
    previewStyle(i, 'top', (options.icon_overrides as Overrides | undefined)?.[i.id]).base).length;
  const stones = countGroup(selected, 'waystone');
  const mode = stones === 0 ? 'off' : stones === 16 ? 'all' :
    stones === 2 && HIGH.every(id => selected.has(id)) ? 'high' : 'custom';
  const position = options.icon_label_position === 'corner' ? 'corner' : 'top';
  const updateGroup = (group: Group, mode: 'all' | 'high' | 'off') =>
    save(selectionPatch(replaceGroup(selected, group, mode)));

  return <>
    <ToggleSwitch checked={enabled}
      onChange={v => save({ include_icon_overhaul: v, apply_icon_overhaul: v })}
      label="物品图标标记"
      hint={!enabled ? '已关闭，保留已选样式。不会自动移除已安装的角标。'
        : !selected.size ? '当前未选择物品，本次不生成角标。已安装的角标不会自动移除。'
        : '仅影响新生成的资源。所选图标缺失或格式不匹配时会在写入前提示，请核对覆盖范围。'} />
    {enabled && <>
      <ToggleSwitch checked={options.icon_show_price !== false}
        onChange={v => save({ icon_show_price: v })}
        label="引路石与碑牌图标显示参考底价"
        hint="同一图标共用底价，不含词缀价值。遵循标价门槛及隐藏设置；无报价只显示原标记，可在「本服单品改价」补录。" />
      <div class="grid-2">
        <select aria-label="引路石图标" class="select" value={mode}
          onChange={e => updateGroup('waystone', e.currentTarget.value as 'high' | 'all' | 'off')}>
          {mode === 'custom' && <option value="custom" disabled>引路石 · 已选 {stones}/16</option>}
          <option value="high">引路石 T15–T16</option>
          <option value="all">引路石 T1–T16</option>
          <option value="off">不标引路石</option>
        </select>
        <select aria-label="默认标记位置" class="select" value={position}
          onChange={e => save({ icon_label_position: e.currentTarget.value })}>
          <option value="top">默认 · 顶部标签</option>
          <option value="corner">默认 · 左下角标</option>
        </select>
      </div>
      {(['gem', 'tablet', 'unique'] as const).map(group => {
        const count = countGroup(selected, group);
        return <ToggleSwitch key={group} checked={count > 0}
          onChange={v => updateGroup(group, v ? 'all' : 'off')}
          label={`${GROUPS[group]} · 已选 ${count}/${groupItems(group).length}`} />;
      })}
      <button type="button" class="btn btn-sm" onClick={() => setEditing(true)}>
        逐项选择与预览 · 已选 {selected.size}/{ITEMS.length} · 精绘 {painted}
      </button>
      {editing && <ItemIconEditor initial={selected} position={position} options={options} market={market} currency={currency}
        save={save} close={() => setEditing(false)} />}
    </>}
  </>;
}

function ItemIconEditor({ initial, position, options, save, close, market, currency }: Pick<Props, 'options' | 'save'> & PricePreview & {
  initial: Set<string>; position: Position; close: () => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [selected, setSelected] = useState(initial);
  const [item, setItem] = useState(() => ITEMS.find(i => initial.has(i.id)) || ITEMS[0]);
  const [edits, setEdits] = useState<Overrides>({});
  const [saving, setSaving] = useState(false);
  const [sampling, setSampling] = useState(false);
  const [sampleNote, setSampleNote] = useState<{ id: string; message: string }>();
  const [error, setError] = useState('');
  useLayoutEffect(() => {
    const el = dialog.current!;
    el.showModal();
    return () => el.close();
  }, []);

  const stored = options.icon_overrides as Overrides | undefined;
  const current = (id: string) => styleOf(id, stored, edits);
  const style = current(item.id);
  const update = (patch: Override) => setEdits(editStyles([item.id], stored, edits, patch));
  const { corner, defaultText, color, label, art, base } = previewStyle(item, position, style);
  const quotes = useMemo(() => iconQuotes((market?.items || []).filter(q =>
    q.suppressed || q.price_source === 'custom_item' || (!market?.stale && !q.stale))), [market]);
  const quote = quotes.get(item.id);
  const priceBase = ICON_BASES.find(base => base.id === item.id);
  async function fillMissing() {
    if (sampling || !market || !priceBase || (market.realm !== 'cn' && market.realm !== 'global')
      || quote?.suppressed || (quote?.exalted ?? 0) > 0) return;
    setSampling(true);
    setSampleNote(undefined);
    try {
      const result = await api.fillMissingPrice(market.realm, priceBase.name_en);
      if (result.realm !== market.realm || result.league !== market.league || result.key !== priceBase.name_en)
        throw new Error('行情已变化，请刷新后重新查看。');
    } catch (e) {
      setSampleNote({ id: item.id, message: `${e instanceof Error ? e.message : String(e)} 可在本服单品改价中手动设置。` });
    } finally {
      setSampling(false);
    }
  }
  const showPrice = options.icon_show_price !== false && item.group !== 'gem' && selected.has(item.id);
  const price = showPrice && market && quote && !quote.suppressed
    ? itemAmount(quote.exalted, market.d2e, market.d2c, currency) : '';
  const synced = selected.size > 0 && ITEMS.every(i =>
    !selected.has(i.id) || previewStyle(i, position, current(i.id)).art === art);
  const invalid = ITEMS.find(i => !validLabel(current(i.id)?.label));
  const toggle = (id: string, on: boolean) => {
    const next = new Set(selected);
    if (on) next.add(id); else next.delete(id);
    setSelected(next);
  };
  async function persist() {
    if (saving || invalid) return;
    setSaving(true);
    try {
      if (await save({ ...selectionPatch(selected), icon_overrides: edits })) close();
      else setError('保存失败，请重试。');
    } catch {
      setError('保存失败，请重试。');
    } finally {
      setSaving(false);
    }
  }

  return (
    <dialog ref={dialog} class="modal-card" aria-label="逐项设置物品角标"
      style={{ margin: 'auto', color: 'var(--text-1)', width: 'min(690px, 94vw)' }}
      onCancel={e => { e.preventDefault(); if (!saving) close(); }}>
      <div>
        <h3 class="panel-title">逐项设置物品角标 · 已选 {selected.size}/{ITEMS.length}</h3>
        <p class="panel-sub">勾选要生成角标的物品，点名称编辑样式。保存只更新设置，重新安装时请核对覆盖提示。</p>
      </div>
      <div class="chip-row">
        <SegmentedControl<Group> value={item.group}
          options={(Object.keys(GROUPS) as Group[]).map(group => ({
            value: group, label: `${GROUPS[group]} ${countGroup(selected, group)}/${groupItems(group).length}`,
          }))}
          onChange={group => {
            const items = groupItems(group);
            setItem(items.find(i => selected.has(i.id)) || items[0]);
          }} />
        <button class="btn btn-sm" type="button" onClick={() => setSelected(replaceGroup(selected, item.group, 'all'))}>本组全选</button>
        <button class="btn btn-sm" type="button" onClick={() => setSelected(replaceGroup(selected, item.group, 'off'))}>清空本组</button>
      </div>
      <div class="chip-row">
        {groupItems(item.group).map(i => (
          <div key={i.id} class={`chip ${item.id === i.id ? 'active' : ''}`}>
            <input type="checkbox" aria-label={`启用${i.label}角标`} checked={selected.has(i.id)}
              onChange={e => { toggle(i.id, e.currentTarget.checked); setItem(i); }} />
            <button type="button" aria-pressed={item.id === i.id} aria-label={`编辑${i.name_cn || i.label}角标`} title={i.name_cn}
              style={{ border: 0, padding: 2, background: 'transparent', color: 'inherit', cursor: 'pointer' }}
              onClick={() => setItem(i)}>{i.label}</button>
          </div>
        ))}
      </div>
      <div style={{ display: 'flex', gap: 16, flexWrap: 'wrap', alignItems: 'center' }}>
        <div class="field">
          <div role="img" aria-label={`${item.label} · ${base ? PAINTED_LABELS[base] : '原版示意'} · 角标 ${label}${price ? ` · 参考底价 ${price}` : ''}`} style={{
            position: 'relative', width: 108, height: 108, outline: '1px solid var(--border-gold)',
            background: 'var(--bg-input)', display: 'grid', placeItems: 'center', borderRadius: 6,
          }}>
            {base ? <img src={PAINTED[base]} width={108} height={108} alt="" /> : (
              <svg width="68" height="68" viewBox="0 0 64 64" fill="none" stroke="var(--text-3)" strokeWidth="2" aria-hidden="true">
                {item.group === 'gem' ? <path d="M3 23 18 8H46L61 23 32 58ZM3 23H61M18 8 20 23 32 58 44 23 46 8M20 23 32 8 44 23" />
                  : item.group === 'tablet' || item.group === 'unique' ? <path d="M12 57V15L20 7H44L52 15V57ZM20 48H44M32 15 22 28 32 41 42 28Z" />
                  : <path d="M32 4 53 15 58 43 32 60 6 43 11 15ZM32 13 45 32 32 51 19 32ZM32 4V13M32 51V60" />}
              </svg>
            )}
            <span class="mono" style={{
              position: 'absolute', left: 2, ...(corner ? { bottom: 2, maxWidth: 56 } : { top: 2, right: 2 }),
              color, background: '#0a081cde', fontWeight: 700, lineHeight: '30px', padding: '0 3px',
              fontSize: corner && label.length === 3 ? 15 : 20,
            }}>{label}</span>
            {price && <span class="mono" style={{
              position: 'absolute', left: 2, ...(corner ? { top: 2, right: 2 } : { bottom: 2 }),
              color, background: '#0a081cde', fontWeight: 700, lineHeight: '26px', padding: '0 3px',
              fontSize: price.length > 5 ? 13 : 16, maxWidth: 104, overflow: 'hidden', textOverflow: 'ellipsis',
            }}>{price}</span>}
          </div>
          <span class="field-label">{base ? `精绘 · ${PAINTED_LABELS[base]}` : '原版底图示意'}</span>
        </div>
        <div class="field" style={{ flex: '1 1 250px' }}>
          <div class="choice-title">
            {GROUPS[item.group]} · {item.name_cn || item.label}
            <button type="button" class="btn btn-sm" onClick={() => setEdits({ ...edits, [item.id]: null })}>恢复此项默认</button>
          </div>
          <div class="chip-row">
            <select class="select" aria-label="此项图标底图" style={{ flex: '1 1 172px' }} value={art}
              onChange={e => update({ art: e.currentTarget.value as Art })}>
              <option value="original">原版 · 保留客户端底图</option>
              <option value="painted">精绘 · 按物品自动匹配</option>
              <optgroup label="指定精绘底图">
                {artKeys.map(key => <option key={key} value={key}>{PAINTED_LABELS[key]}</option>)}
              </optgroup>
            </select>
            <button type="button" class="btn btn-sm" disabled={!selected.size || synced}
              onClick={() => setEdits(editStyles(selected, stored, edits, { art }))}>
              {synced ? `已选 ${selected.size} 项底图已同步` : `应用底图到已选 ${selected.size} 项`}
            </button>
          </div>
          <div class="chip-row">
            <input class="input" aria-label="角标文字" style={{ flex: 1 }} maxLength={3}
              placeholder={`默认 ${defaultText}`} value={style?.label ?? ''}
              onInput={e => update({ label: e.currentTarget.value || null })} />
            <input type="color" aria-label="角标颜色" value={color} style={{ width: 40, height: 32 }}
              onInput={e => update({ color: e.currentTarget.value.toUpperCase() })} />
            <select class="select" aria-label="此项角标位置" style={{ width: 'auto' }} value={style?.position ?? ''}
              onChange={e => update({ position: (e.currentTarget.value || null) as Position | null })}>
              <option value="">跟随默认位置</option>
              <option value="top">顶部标签</option>
              <option value="corner">左下角标</option>
            </select>
          </div>
          <p class="panel-sub">支持 1–3 个汉字、英文字母或数字；留空使用默认文字。</p>
          {showPrice && <p class="panel-sub">{price
            ? `${quote?.price_source === 'trade2_sample' ? quoteInfo(quote) : quote?.price_source === 'custom_item' ? '单品自定' : '本服参考底价'} ${price}，不含词缀价值。`
            : quote?.suppressed ? '本服单品定价为 0，已隐藏。'
            : quote && quote.exalted > 0 ? '此项被标价门槛或 1 混沌隐藏设置过滤。'
            : '暂无本服报价，仅显示标记。可在「本服单品改价」补录。'}</p>}
          {showPrice && priceBase && !quote?.suppressed && !(quote && quote.exalted > 0) &&
            <button type="button" class="btn btn-sm" disabled={sampling || !market?.available || market.stale}
              onClick={fillMissing}>{sampling ? '查询中…' : !market?.available || market.stale
                ? '请先刷新本服行情' : '补齐缺价 · 仅查本件市集'}</button>}
          {showPrice && sampleNote?.id === item.id && <p class="panel-sub" role="status">{sampleNote.message}</p>}
          {!selected.has(item.id) && <p class="panel-sub">此项尚未勾选，样式会保存但本次不生成。</p>}
        </div>
      </div>
      <div class="field">
        <span class="field-label">点击指定精绘底图 · 仅更换当前物品的底图，保留角标样式</span>
        <div class="chip-row">
          {artKeys.map(key => (
            <button type="button" key={key} aria-label={`使用${PAINTED_LABELS[key]}底图`} title={PAINTED_LABELS[key]}
              aria-pressed={art === key} class={`choice-tile ${art === key ? 'selected' : ''}`}
              style={{ padding: 2, display: 'grid' }} onClick={() => update({ art: key })}>
              <img src={PAINTED[key]} width={30} height={30} alt="" />
            </button>
          ))}
        </div>
      </div>
      {invalid && <button type="button" class="btn btn-sm btn-danger" onClick={() => setItem(invalid)}>
        请检查「{invalid.label}」的角标文字
      </button>}
      {error && <div class="notice notice-danger">{error}</div>}
      <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 8 }}>
        <button type="button" class="btn" disabled={saving} onClick={close}>取消</button>
        <button type="button" class="btn btn-primary" disabled={!!invalid || saving} onClick={persist}>
          {saving ? '保存中…' : '保存选择和样式'}
        </button>
      </div>
    </dialog>
  );
}
