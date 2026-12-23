import { lazy, Suspense } from 'preact/compat';
import { useAppStore, type WorkshopSubTabId } from '../state/appStore';
import { SectionHeader } from '../components/UiKit';

const PatchAffixTab = lazy(() => import('./workshop/PatchAffixTab').then((m) => ({ default: m.PatchAffixTab })));
const FilterProTab = lazy(() => import('./workshop/FilterProTab').then((m) => ({ default: m.FilterProTab })));
const FontScaleTab = lazy(() => import('./workshop/FontScaleTab').then((m) => ({ default: m.FontScaleTab })));
const VfxPerfTab = lazy(() => import('./workshop/VfxPerfTab').then((m) => ({ default: m.VfxPerfTab })));
const CustomPricesTab = lazy(() => import('./workshop/CustomPricesTab').then((m) => ({ default: m.CustomPricesTab })));
const AffixEncyclopediaTab = lazy(() =>
  import('./workshop/AffixEncyclopediaTab').then((m) => ({ default: m.AffixEncyclopediaTab })),
);

const WORKSHOP_TABS: Array<{ id: WorkshopSubTabId; label: string }> = [
  { id: 'patch', label: '补丁与词缀自定义' },
  { id: 'filter', label: '过滤 Pro 与第三方导入' },
  { id: 'font', label: '字体与 UI 字号缩放' },
  { id: 'vfx', label: '技能特效简化与稳帧' },
  { id: 'prices', label: '自定义国服物价工坊' },
  { id: 'affix', label: '词缀与权重百科 (Ctrl+K)' },
];

export function WorkshopPage() {
  const { workshopTab, setWorkshopTab } = useAppStore();

  return (
    <div class="stage-inner">
      <SectionHeader
        title="进阶自定义工坊"
        description="专为进阶与极客玩家打造的细粒度调控台，所有修改均与一键安装中心完全隔离、按需启用。"
      />

      <div class="subtabs" role="tablist">
        {WORKSHOP_TABS.map((t) => (
          <button
            key={t.id}
            type="button"
            role="tab"
            aria-selected={workshopTab === t.id}
            class={`subtab ${workshopTab === t.id ? 'active' : ''}`}
            onClick={() => setWorkshopTab(t.id)}
          >
            {t.label}
          </button>
        ))}
      </div>

      <Suspense fallback={<div class="notice">正在载入工坊面板...</div>}>
        {workshopTab === 'patch' && <PatchAffixTab />}
        {workshopTab === 'filter' && <FilterProTab />}
        {workshopTab === 'font' && <FontScaleTab />}
        {workshopTab === 'vfx' && <VfxPerfTab />}
        {workshopTab === 'prices' && <CustomPricesTab />}
        {workshopTab === 'affix' && <AffixEncyclopediaTab />}
      </Suspense>
    </div>
  );
}
