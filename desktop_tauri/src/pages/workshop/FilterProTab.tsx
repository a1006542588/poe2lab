import { useEffect, useMemo, useRef, useState } from 'preact/hooks';
import { api, buildDefaultTiersForTheme, isTauriRuntime } from '../../api/tauri';
import { useAppStore } from '../../state/appStore';
import { FilterStudio } from '../../filter_studio/FilterStudio';
import { parseVoiceManifestCues } from '../../filter_studio/filterAst';
import {
  DEFAULT_BUILTIN_SOUNDS,
  DEFAULT_CLASSES,
  DEFAULT_CORE_EN_TO_CN,
  DEFAULT_SANDBOX_SAMPLES,
  DEFAULT_VOICE_CUES,
} from '../../filter_studio/catalogData';
import type {
  CustomSoundEntry,
  FilterStudioAdapter,
  ModOptionItem,
  StudioCatalog,
} from '../../filter_studio/types';
import type { BoxSizePreset, FilterPresetId, FilterThemeId, Realm } from '../../types/ipc';

export function FilterProTab() {
  const { config, market, patchConfig, pushToast } = useAppStore();
  const [cnEnv, setCnEnv] = useState<any>(null);
  const activeAudioRef = useRef<HTMLAudioElement | null>(null);

  const realm: Realm = config?.realm === 'cn' ? 'cn' : 'global';

  useEffect(() => {
    return () => {
      if (activeAudioRef.current) {
        activeAudioRef.current.pause();
        activeAudioRef.current = null;
      }
    };
  }, []);

  useEffect(() => {
    setCnEnv(null);
    if (realm !== 'cn' || !isTauriRuntime()) return;
    let alive = true;
    api
      .filterDetectCnEnv()
      .then((env) => alive && setCnEnv(env))
      .catch(() => {});
    return () => {
      alive = false;
    };
  }, [realm]);

  const playDataUrl = async (dataUrl: string) => {
    if (activeAudioRef.current) {
      activeAudioRef.current.pause();
      activeAudioRef.current = null;
    }
    const audio = new Audio(dataUrl);
    audio.volume = 0.85;
    activeAudioRef.current = audio;
    audio.onended = () => {
      if (activeAudioRef.current === audio) activeAudioRef.current = null;
    };
    await audio.play();
  };

  const adapter: FilterStudioAdapter = useMemo(() => {
    const d2e = market?.d2e ?? (realm === 'cn' ? 495 : 298);
    const d2c = market?.d2c ?? (realm === 'cn' ? 18.8 : 25.5);

    return {
      platform: 'desktop',
      realm,
      d2e,
      d2c,
      marketItems: (market?.items || []).map((it: any) => ({
        name_en: it.name_en || '',
        name_cn: it.name_cn || it.name_en || '',
        category: it.category || 'Currency',
        divine: Number(it.divine) || 0,
        chaos: Number(it.chaos) || 0,
        exalted: Number(it.exalted) || 0,
        price_source: it.price_source,
      })),
      voicePackId: config?.filter_voice_pack || 'xinglan_sweet',
      presetId: config?.filter_preset_id || 'speed_farm',
      themeId: config?.filter_theme_id || 'obsidian_gold',
      wegameTrapDetected: Boolean(realm === 'cn' && cnEnv?.wegame_trap_detected),
      wegameTrapMessage: cnEnv?.recommendation,

      async loadCatalog(): Promise<StudioCatalog> {
        try {
          const raw = await api.filterGetStudioCatalog();
          const enToCn: Record<string, string> = { ...DEFAULT_CORE_EN_TO_CN, ...(raw?.en_to_cn_qq || {}) };
          for (const b of raw?.bases || []) {
            if (b?.name_en && b?.name_cn) enToCn[b.name_en] = b.name_cn;
          }
          const cnToEn: Record<string, string> = {};
          for (const [en, cn] of Object.entries(enToCn)) {
            if (cn && !cnToEn[cn]) cnToEn[cn] = en;
          }
          // Parse BOTH Object map (112 bundled cues!) and Array shapes cleanly
          const parsedCues = parseVoiceManifestCues(raw?.voice_manifest?.cues);

          return {
            classes: Array.isArray(raw?.classes) && raw.classes.length ? raw.classes : DEFAULT_CLASSES,
            enToCn,
            cnToEn,
            bases: Array.isArray(raw?.bases) ? raw.bases : [],
            builtinSounds:
              Array.isArray(raw?.builtin_sounds) && raw.builtin_sounds.length
                ? raw.builtin_sounds
                : DEFAULT_BUILTIN_SOUNDS,
            voiceCues: parsedCues.length ? parsedCues : DEFAULT_VOICE_CUES,
            sandboxDrops:
              Array.isArray(raw?.default_sandbox_drops) && raw.default_sandbox_drops.length
                ? raw.default_sandbox_drops
                : DEFAULT_SANDBOX_SAMPLES,
          };
        } catch {
          return {
            classes: DEFAULT_CLASSES,
            enToCn: DEFAULT_CORE_EN_TO_CN,
            cnToEn: Object.fromEntries(Object.entries(DEFAULT_CORE_EN_TO_CN).map(([en, cn]) => [cn, en])),
            bases: [],
            builtinSounds: DEFAULT_BUILTIN_SOUNDS,
            voiceCues: DEFAULT_VOICE_CUES,
            sandboxDrops: DEFAULT_SANDBOX_SAMPLES,
          };
        }
      },

      async loadPresetFilterText(presetId, themeId, voicePackId, compatPricePatch) {
        const th = (themeId || 'obsidian_gold') as FilterThemeId;
        const savedApp: any = config?.filter_appearance || {};
        const boxPreset: BoxSizePreset = ['compact', 'standard', 'comfort_large', 'elder_xl'].includes(
          savedApp.box_size_preset,
        )
          ? savedApp.box_size_preset
          : 'standard';
        const req = {
          preset: (presetId || 'speed_farm') as FilterPresetId,
          appearance: {
            theme: th,
            box_size_preset: boxPreset,
            font_size_offset: Number.isInteger(savedApp.font_size_offset) ? savedApp.font_size_offset : 0,
            font_size_min_floor: Number.isInteger(savedApp.font_size_min_floor) ? savedApp.font_size_min_floor : 24,
            jackpot_boost: Number.isInteger(savedApp.jackpot_boost) ? savedApp.jackpot_boost : 0,
            icon_strategy: 'all' as const,
            voice_pack_id: voicePackId || 'xinglan_sweet',
            sound_volume: Number.isInteger(savedApp.sound_volume) ? savedApp.sound_volume : 260,
            compat_price_patch: compatPricePatch,
            tiers: buildDefaultTiersForTheme(th),
          },
        };
        const res = await api.filterCompilePreview(req);
        const text = res?.compiled?.filter_text || res?.filter_text || '';
        return {
          filterText: text,
          marketStatus: res?.market_status || '',
        };
      },

      async importLocalFile(restyle = false) {
        if (!isTauriRuntime()) {
          pushToast('请使用桌面客户端导入本地文件', 'err');
          return null;
        }
        const filePath = await api.pickFile('选择 .filter 或 .zip 过滤文件', ['filter', 'zip']);
        if (!filePath) return null;
        const res: any = await api.filterImportExternal(filePath, {
          strip_third_party_banners: true,
          upgrade_1_0_basetypes: true,
          upgrade_optional_sound: true,
          compat_price_patch: false,
          restyle_appearance: restyle ? null : null,
        });
        if (res?.choices?.length > 1) {
          return { filterText: '', filename: '', choices: res.choices, filePath };
        }
        const basename = filePath.split(/[\\/]/).pop() || 'PoE2Lab_Imported.filter';
        const outName = basename.toLowerCase().endsWith('.filter') ? basename : 'PoE2Lab_Imported.filter';
        return {
          filterText: res?.upgraded_filter_text || res?.filter_text || '',
          filename: outName,
          importId: res?.import_id,
          bundledCount: res?.bundled_count || 0,
          summary: `已解析 ${res?.total_rules ?? 0} 条规则（识别配套音效 ${res?.bundled_count ?? 0} 个），现可全程可视化精调！`,
        };
      },

      async importArchiveEntry(filePath, entryIndex) {
        const res: any = await (api as any).filterImportExternal(
          filePath,
          {
            strip_third_party_banners: true,
            upgrade_1_0_basetypes: true,
            upgrade_optional_sound: true,
            compat_price_patch: false,
            restyle_appearance: null,
          },
          entryIndex,
        );
        return {
          filterText: res?.upgraded_filter_text || res?.filter_text || '',
          filename: `PoE2Lab_Custom_${entryIndex + 1}.filter`,
          importId: res?.import_id,
          bundledCount: res?.bundled_count || 0,
          summary: `已从压缩包载入第 ${entryIndex + 1} 份过滤器（共 ${res?.total_rules ?? 0} 条规则）！`,
        };
      },

      async saveOrInstallFilter({ filterText, filename, voicePackId, soundMode, exportOnly, importId }) {
        const pack = soundMode === 'voice' ? voicePackId : 'builtin';
        const res: any = await (api as any).filterSaveImported(filterText, filename, pack, exportOnly, importId);
        if (res?.cancelled) return { ok: false, cancelled: true, message: '' };
        if (res?.ok === false) {
          return { ok: false, message: res?.error || '过滤语法检查未通过或保存失败' };
        }
        return {
          ok: true,
          message: exportOnly
            ? `已导出过滤器至本地！`
            : `已一键安装「${filename}」至游戏过滤目录${res?.voice_files_copied ? `（同步 ${res.voice_files_copied} 条语音/自定义音效）` : ''}，进游戏按 F6 即可生效！`,
        };
      },

      async auditionVoiceCue(packId, cueId) {
        try {
          const data = await api.filterAuditionVoiceCue(packId, cueId);
          if (data?.data_url) {
            await playDataUrl(data.data_url);
          }
        } catch (err: any) {
          pushToast(`试听失败：${String(err)}`, 'err');
        }
      },

      async listCustomSounds(): Promise<CustomSoundEntry[]> {
        if (!isTauriRuntime()) return [];
        try {
          const res = await api.filterListCustomSounds();
          return Array.isArray(res?.sounds) ? res.sounds : [];
        } catch {
          return [];
        }
      },

      async importCustomSound() {
        if (!isTauriRuntime()) {
          pushToast('请使用桌面客户端导入本地自定义音效', 'err');
          return null;
        }
        const filePath = await api.pickFile('选择自定义掉落音效 (.mp3 / .wav / .ogg)', ['mp3', 'wav', 'ogg']);
        if (!filePath) return null;
        const res = await api.filterImportCustomSound(filePath);
        if (!res?.ok || !res.sound) {
          pushToast('导入自定义音效失败，请确认文件为有效 .mp3/.wav/.ogg 且不超过 5MB。', 'err');
          return null;
        }
        return { sound: res.sound, sounds: res.sounds || [] };
      },

      async deleteCustomSound(filename: string): Promise<CustomSoundEntry[]> {
        const res = await api.filterDeleteCustomSound(filename);
        return Array.isArray(res?.sounds) ? res.sounds : [];
      },

      async auditionCustomSound(filename: string) {
        try {
          const data = await api.filterAuditionCustomSound(filename);
          if (data?.data_url) {
            await playDataUrl(data.data_url);
          }
        } catch (err: any) {
          pushToast(`自定义音效试听失败：${String(err)}`, 'err');
        }
      },

      async queryAffixMods(categorySlug, searchText): Promise<ModOptionItem[]> {
        try {
          const resp = await api.affixQuery({
            category: categorySlug || null,
            attribute_variant: 'all',
            tags: [],
            source: 'all',
            ilvl_bracket: 'all',
            max_ilvl: null,
            affix_type: null,
            search_text: searchText || '',
            sort_by: 'weight_share_desc',
          });
          return (resp?.families || []).slice(0, 120).map((f) => ({
            id: f.family_id,
            name: f.tiers?.[0]?.name || f.mod_family,
            text: f.top_tier_text,
            affixType: f.affix_type === 'suffix' ? 'suffix' : 'prefix',
            category: f.category,
            maxIlvl: f.max_ilvl,
            tierCount: f.tier_count,
          }));
        } catch {
          return [];
        }
      },

      async migrateWeGameTrap() {
        const res: any = await api.filterMigrateWeGameTrap();
        setCnEnv(null);
        return {
          ok: Boolean(res?.ok),
          message: res?.message || '国服过滤目录迁移完成！',
        };
      },

      onRealmSwitch(nextRealm) {
        void patchConfig({ realm: nextRealm });
      },

      onVoicePackChange(packId) {
        void patchConfig({ filter_voice_pack: packId });
      },

      onToast(msg, kind = 'info') {
        pushToast(msg, kind);
      },
    };
  }, [config, market, realm, cnEnv, patchConfig, pushToast]);

  return <FilterStudio adapter={adapter} />;
}
