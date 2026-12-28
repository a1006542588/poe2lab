import { useEffect, useMemo, useState } from 'preact/hooks';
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
import { api, patchGameDir } from '../../api/tauri';
import { usePatchConfirmation } from '../../components/PatchConfirmation';
import { PatchDialog } from '../../patch_studio/components/PatchDialogs';
import { PatchStudio } from '../../patch_studio/PatchStudio';
import type { PatchFontConfig, PatchModEntry, PatchStudioAdapter } from '../../patch_studio/types';
import { useAppStore } from '../../state/appStore';
import { hasRates, marketInfo } from '../../state/realmMarket';
import type { VfxBdSkillPreset } from '../../types/ipc';
import type { PaintedKey } from './itemIconOptions';
import { LocalPatchPanel } from './LocalPatchPanel';
import {
  readVfxPreferences,
  saveVfxPreferences,
  vfxPatchOptions,
  vfxProfile,
  type VfxPreferences,
} from './vfxPreferences';

const PAINTED_ICONS: Record<PaintedKey, string> = {
  waystone_white,
  waystone_yellow,
  waystone_red,
  waystone_t16,
  tablet_breach,
  tablet_delirium,
  tablet_expedition,
  tablet_ritual,
  tablet_irradiated,
  tablet_overseer,
  tablet_abyss,
  tablet_temple,
  uncut_skill_gem,
  uncut_support_gem,
  uncut_spirit_gem,
};

const DEFAULT_FONT: PatchFontConfig = {
  mode: 'preset',
  preset_id: 'chill_round_m',
  family_name: '寒蝉半圆体',
  local_path: '',
  ui_scale: 1.0,
  tooltip_scale: 1.0,
  quad_stash_scale: 1.0,
  line_spacing: 1.2,
  pseudo_sc: false,
};

export function PatchAffixTab() {
  const { config, market, patchConfig, setWorkshopTab, pushToast } = useAppStore();
  const realm = config?.realm === 'cn' ? 'cn' : 'global';
  const activeGameDir = patchGameDir(config, realm);
  const target = `${realm}:${activeGameDir}`;
  const { runPatch, stage, confirmation } = usePatchConfirmation(target);

  const [vfxPresets, setVfxPresets] = useState<VfxBdSkillPreset[]>([]);
  const [vfxState, setVfxState] = useState<VfxPreferences>(() => vfxProfile('conservative'));
  const [localModalOpen, setLocalModalOpen] = useState(false);
  const [installedSlots, setInstalledSlots] = useState<{ zh: boolean; price: boolean; vfx: boolean; loading?: boolean }>({
    zh: false,
    price: false,
    vfx: false,
    loading: false,
  });

  const refreshInstalledSlots = async (dir: string) => {
    if (!dir.trim()) {
      setInstalledSlots({ zh: false, price: false, vfx: false, loading: false });
      return;
    }
    setInstalledSlots((prev) => ({ ...prev, loading: true }));
    try {
      const ins: any = await api.patchInspectGame(dir);
      setInstalledSlots({
        zh: Boolean(ins?.is_zh_patched),
        price: Boolean(ins?.is_price_patched),
        vfx: Boolean(ins?.is_vfx_patched),
        loading: false,
      });
    } catch {
      setInstalledSlots((prev) => ({ ...prev, loading: false }));
    }
  };

  useEffect(() => {
    void refreshInstalledSlots(activeGameDir);
  }, [activeGameDir, realm]);

  useEffect(() => {
    let alive = true;
    api
      .vfxGetPresets()
      .then((list) => {
        if (!alive || !Array.isArray(list)) return;
        setVfxPresets(list);
        setVfxState(readVfxPreferences(realm, list).prefs);
      })
      .catch(() => {});
    return () => {
      alive = false;
    };
  }, [realm]);

  const showRates = market?.realm === realm && hasRates(market);
  const ppo: Record<string, any> = config?.price_patch_options || {};
  const rawFont = config?.custom_font;
  const font: PatchFontConfig = {
    ...DEFAULT_FONT,
    ...(rawFont || {}),
    mode: rawFont?.mode === 'default' || rawFont?.mode === 'custom' ? rawFont.mode : 'preset',
  };

  const adapter: PatchStudioAdapter = useMemo(
    () => ({
      platform: 'desktop',
      realm,
      d2e: market?.d2e || 0,
      d2c: market?.d2c || 0,
      hasRates: showRates,
      marketInfoText: marketInfo(market?.realm === realm ? market : null),
      market: showRates ? market : null,
      paintedIcons: PAINTED_ICONS,
      state: { ppo, vfx: vfxState, font },
      busyStage: stage || undefined,
      installedSlots,
      vfxPresets,

      async onPatchPpo(patch) {
        await patchConfig({ price_patch_options: patch });
      },

      onUpdateVfx(next) {
        setVfxState(next);
        saveVfxPreferences(realm, next);
      },

      async onUpdateFont(patch) {
        await patchConfig({ custom_font: { ...font, ...patch } });
      },

      async onRealmSwitch(next) {
        await patchConfig({ realm: next });
      },

      async onApplyMainPatch(options) {
        if (!activeGameDir.trim()) {
          pushToast('请先在设置中配置游戏目录。', 'err');
          return { ok: false, message: '请先在左侧「账号与设置」中配置游戏安装目录。' };
        }
        try {
          const res = await runPatch('安装工坊自定义补丁', (token, mode) =>
            api.patchApplyBundle(activeGameDir, 'custom', options, token, mode),
          );
          if (!res) return { ok: true, message: '已取消安装。' };
          if (!res.ok) {
            const msg = res.error || res.message || '自定义补丁应用失败';
            pushToast(msg, 'err');
            return { ok: false, message: msg, suggestion: res.suggestion };
          }
          const msg = res.message || '自定义补丁方案已编译写入！';
          pushToast(msg, 'ok');
          void refreshInstalledSlots(activeGameDir);
          return { ok: true, message: msg };
        } catch (err: any) {
          const msg = `自定义补丁应用失败：${String(err)}`;
          pushToast(msg, 'err');
          return { ok: false, message: msg };
        }
      },

      async onUninstallSlot(slot, withPrice = false) {
        if (!activeGameDir.trim()) {
          pushToast('请先在设置中配置游戏目录。', 'err');
          return { ok: false, message: '未配置游戏目录' };
        }
        try {
          const res = await api.patchUninstallSlot(activeGameDir, slot, withPrice);
          const msg = res?.error || res?.message || (res?.ok ? '补丁层已单独卸载。' : '卸载失败');
          pushToast(msg, res?.ok ? 'ok' : 'err');
          if (res?.ok) void refreshInstalledSlots(activeGameDir);
          return { ok: Boolean(res?.ok), message: msg };
        } catch (err: any) {
          const msg = `卸载失败：${String(err)}`;
          pushToast(msg, 'err');
          return { ok: false, message: msg };
        }
      },

      async onRefreshPricesOnly() {
        if (!activeGameDir.trim()) {
          pushToast('请先在设置中配置游戏目录。', 'err');
          return { ok: false, message: '未配置游戏目录' };
        }
        try {
          const res = await runPatch('仅刷新本服实时物价', (token) =>
            api.patchSyncPricesOnly(activeGameDir, token),
          );
          if (!res) return { ok: true, message: '已取消' };
          const msg = res.error || res.message || (res.ok ? '本服物价刷新成功！' : '刷新失败');
          pushToast(msg, res.ok ? 'ok' : 'err');
          return { ok: Boolean(res.ok), message: msg };
        } catch (err: any) {
          const msg = `刷新失败：${String(err)}`;
          pushToast(msg, 'err');
          return { ok: false, message: msg };
        }
      },

      async onApplyVfxPatch(nextVfx) {
        if (!activeGameDir.trim()) {
          pushToast('请先配置游戏目录。', 'err');
          return { ok: false, message: '未配置游戏目录' };
        }
        const opts = vfxPatchOptions(nextVfx, vfxPresets);
        if (!opts) {
          pushToast('请先勾选至少 1 组 BD 技能或 1 项环境稳帧选项。', 'info');
          return { ok: false, message: '未选择特效精简项' };
        }
        try {
          const res = await runPatch(`${realm === 'cn' ? '国服' : '国际服'}技能特效精简`, (token) =>
            api.vfxApplyPatch(activeGameDir, opts, token),
          );
          if (!res) return { ok: true, message: '已取消' };
          const msg = res.error || res.message || (res.ok ? '特效精简已完成！' : '特效精简已停止');
          pushToast(msg, res.ok ? 'ok' : 'err');
          return { ok: Boolean(res.ok), message: msg };
        } catch (err: any) {
          const msg = `特效精简失败：${String(err)}`;
          pushToast(msg, 'err');
          return { ok: false, message: msg };
        }
      },

      async onRestoreVfxOnly() {
        if (!activeGameDir.trim()) {
          pushToast('请先配置游戏目录。', 'err');
          return { ok: false, message: '未配置游戏目录' };
        }
        const res = await api.vfxRestoreOnly(activeGameDir);
        const msg = res?.error || res?.message || (res?.ok ? '已卸载技能特效层。' : '卸载失败');
        pushToast(msg, res?.ok ? 'ok' : 'err');
        return { ok: Boolean(res?.ok), message: msg };
      },

      async onBrowseLocalFont() {
        const p = await api.pickFile('选择本地 TrueType / OpenType 字体文件', ['ttf', 'otf']);
        if (!p) return;
        const name = p.split(/[\\/]/).pop() || '自定义字体';
        await patchConfig({ custom_font: { ...font, mode: 'custom', local_path: p, family_name: name } });
        try {
          await api.fontInspectFile(p);
          pushToast(`字体「${name}」体检通过并已保存设置！`, 'ok');
        } catch (err: any) {
          pushToast(`字体体检提示：${String(err)}`, 'info');
        }
      },

      onOpenCustomPricesTab: () => setWorkshopTab('prices'),
      onOpenAffixEncyclopediaTab: () => setWorkshopTab('affix'),
      onOpenLocalThirdPartyPanel: () => setLocalModalOpen(true),

      async onFillMissingIconPrice(baseNameEn) {
        try {
          await api.fillMissingPrice(realm, baseNameEn);
          pushToast(`已刷新「${baseNameEn}」的实时参考底价`, 'ok');
        } catch (err: any) {
          pushToast(`${String(err)} 可在「本服单品改价」手动设定。`, 'info');
        }
      },

      async queryAffixMods(slotSlug, searchText): Promise<PatchModEntry[]> {
        try {
          const res = await api.affixQuery({
            category: slotSlug,
            attribute_variant: 'all',
            tags: [],
            source: 'all',
            ilvl_bracket: 'all',
            search_text: searchText.trim() || null,
            sort_by: 'ilvl_desc',
          });
          return (res?.families || []).slice(0, 120).map((f) => ({
            id: `${f.source}:${f.family_id}`,
            name: f.mod_family || f.family_id,
            text: f.top_tier_text || f.family_id,
            affixType: f.affix_type === 'prefix' || f.affix_type === '前缀' ? 'prefix' : 'suffix',
            category: f.category || slotSlug,
            maxIlvl: f.max_ilvl || 82,
            tierCount: f.tier_count || 1,
          }));
        } catch {
          return [];
        }
      },

      async onCloudPush() {
        try {
          const res = await api.cloudVaultPush();
          return { ok: Boolean(res?.ok), message: res?.message || '已将补丁方案安全备份至云端！' };
        } catch (err: any) {
          return { ok: false, message: `云端上传失败：${String(err)}` };
        }
      },

      async onCloudPull() {
        try {
          const res = await api.cloudVaultPull();
          const remotePpo = res?.vault?.overlay_prefs?.price_patch_options;
          if (remotePpo) await patchConfig({ price_patch_options: remotePpo });
          return {
            ok: Boolean(res?.ok),
            ppo: remotePpo,
            message: res?.message || '已从云端拉取最新补丁配置！',
          };
        } catch (err: any) {
          return { ok: false, message: `云端拉取失败：${String(err)}` };
        }
      },

      onToast: pushToast,
    }),
    [realm, activeGameDir, market, showRates, ppo, vfxState, font, stage, installedSlots, vfxPresets],
  );

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
      {confirmation}
      <PatchStudio adapter={adapter} />

      <PatchDialog
        open={localModalOpen}
        onClose={() => setLocalModalOpen(false)}
        title="📦 本地第三方补丁包导入与安全兼容层"
        subtitle="安全检验并叠加本地第三方 .zip / 散文件补丁包，绝不破坏流放实验室官方安全层"
        width={820}
      >
        <LocalPatchPanel key={target} gameDir={activeGameDir} stage={stage} runPatch={runPatch} />
      </PatchDialog>
    </div>
  );
}
