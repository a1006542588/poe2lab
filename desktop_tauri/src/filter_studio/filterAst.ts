import {
  DEFAULT_CORE_EN_TO_CN,
  DEFAULT_CLASSES,
  EFFECT_COLOR_CN,
  pickDefaultVoiceCueForRule,
  RARITY_CN_MAP,
  SHAPE_CN,
} from './catalogData.ts';
import type {
  CompareOp,
  FilterCategoryId,
  FilterConditions,
  FilterRuleAction,
  FilterStyle,
  LocalSimResult,
  NumericCondition,
  RgbaTuple,
  SandboxDropSample,
  StudioCatalog,
  StyleCluster,
  VisualFilterRule,
  VoiceCueItem,
} from './types';

/** Parses bundled `voice_manifest.cues` whether serialized as an Object map (112 cues) or Array. */
export function parseVoiceManifestCues(rawCues: any): VoiceCueItem[] {
  if (!rawCues) return [];
  const items: VoiceCueItem[] = [];
  if (Array.isArray(rawCues)) {
    for (const c of rawCues) {
      if (!c) continue;
      const id = String(c.id || String(c.file || '').replace(/\.mp3$/i, '')).trim();
      if (!id) continue;
      items.push({
        id,
        file: String(c.file || `${id}.mp3`),
        label_cn: String(c.label_cn || c.name || id),
        category: c.category ? String(c.category) : undefined,
        tier: c.tier ? String(c.tier) : undefined,
      });
    }
  } else if (typeof rawCues === 'object') {
    for (const [key, val] of Object.entries(rawCues)) {
      const c = val as any;
      if (!c || typeof c !== 'object') continue;
      const id = String(c.id || key).trim();
      if (!id) continue;
      items.push({
        id,
        file: String(c.file || `${id}.mp3`),
        label_cn: String(c.label_cn || c.name || id),
        category: c.category ? String(c.category) : undefined,
        tier: c.tier ? String(c.tier) : undefined,
      });
    }
  }
  const tierRank = (t?: string) =>
    t === 'T0' ? 0 : t === 'T1' ? 1 : t === 'T2' ? 2 : t === 'T3' ? 3 : 4;
  items.sort((a, b) => tierRank(a.tier) - tierRank(b.tier) || a.label_cn.localeCompare(b.label_cn, 'zh-CN'));
  return items;
}

let ruleUidSeq = 1;
export function nextRuleId(prefix = 'r'): string {
  return `${prefix}_${Date.now().toString(36)}_${ruleUidSeq++}`;
}

/** Splits a PoE2 filter argument line into tokens while respecting double quotes. */
export function tokenizeFilterLine(raw: string): string[] {
  const out: string[] = [];
  let cur = '';
  let inQuotes = false;
  for (let i = 0; i < raw.length; i++) {
    const ch = raw[i];
    if (ch === '#' && !inQuotes) break;
    if (ch === '"') {
      inQuotes = !inQuotes;
      if (!inQuotes) {
        out.push(cur);
        cur = '';
      }
      continue;
    }
    if (!inQuotes && /\s/.test(ch)) {
      if (cur.length > 0) {
        out.push(cur);
        cur = '';
      }
    } else {
      cur += ch;
    }
  }
  if (cur.length > 0) out.push(cur);
  return out;
}

function parseOp(tok: string): CompareOp | null {
  if (tok === '>=' || tok === '<=' || tok === '==' || tok === '>' || tok === '<') return tok;
  if (tok === '=') return '==';
  return null;
}

function parseNumericCond(tokens: string[]): NumericCondition | undefined {
  if (!tokens.length) return undefined;
  const op = parseOp(tokens[0]);
  if (op && tokens.length >= 2) {
    const n = Number(tokens[1]);
    if (Number.isFinite(n)) return { op, value: n };
  }
  const n = Number(tokens[0]);
  if (Number.isFinite(n)) return { op: '==', value: n };
  return undefined;
}

function parseBoolCond(tokens: string[]): boolean | undefined {
  if (!tokens.length) return undefined;
  const v = tokens[0].toLowerCase();
  if (v === 'true') return true;
  if (v === 'false') return false;
  return undefined;
}

function parseRgba(tokens: string[]): RgbaTuple | undefined {
  if (tokens.length < 3) return undefined;
  const r = Math.max(0, Math.min(255, Math.round(Number(tokens[0]) || 0)));
  const g = Math.max(0, Math.min(255, Math.round(Number(tokens[1]) || 0)));
  const b = Math.max(0, Math.min(255, Math.round(Number(tokens[2]) || 0)));
  const a = tokens.length >= 4 ? Math.max(0, Math.min(255, Math.round(Number(tokens[3]) || 255))) : 255;
  return [r, g, b, a];
}

export function translateNameToCn(raw: string, catalog?: StudioCatalog): string {
  const s = raw.trim();
  if (!s) return '';
  if (/[\u4e00-\u9fff]/.test(s)) return s;
  if (catalog?.enToCn?.[s]) return catalog.enToCn[s];
  if (DEFAULT_CORE_EN_TO_CN[s]) return DEFAULT_CORE_EN_TO_CN[s];
  const cls = (catalog?.classes || DEFAULT_CLASSES).find((c) => c.en.toLowerCase() === s.toLowerCase());
  if (cls) return cls.cn;
  return s;
}

export function translateNameToEn(raw: string, catalog?: StudioCatalog): string {
  const s = raw.trim();
  if (!s) return '';
  if (!/[\u4e00-\u9fff]/.test(s)) return s;
  if (catalog?.cnToEn?.[s]) return catalog.cnToEn[s];
  const cls = (catalog?.classes || DEFAULT_CLASSES).find((c) => c.cn === s);
  if (cls) return cls.en;
  for (const [en, cn] of Object.entries(DEFAULT_CORE_EN_TO_CN)) {
    if (cn === s) return en;
  }
  return s;
}

export function classifyRuleCategory(
  conditions: FilterConditions,
  comment: string,
): Exclude<FilterCategoryId, 'all'> {
  const cmtLow = comment.toLowerCase();
  const classesLow = (conditions.classes || []).join(' ').toLowerCase();
  const basesLow = (conditions.baseTypes || []).join(' ').toLowerCase();
  const blob = [cmtLow, classesLow, basesLow, ...conditions.rawExtraConditions.map((s) => s.toLowerCase())].join(' ');

  if (conditions.rarity?.value === 'Unique' && !blob.includes('tablet') && !blob.includes('jewel') && !blob.includes('flask')) {
    return 'uniques';
  }
  // Explicit price-tiered currency rules (T0/T1/T2/T3, 神圣级, 高价通货, 主力通货, 消耗通货, 金币) stay in 通货
  // even when they bundle high-value fragments/tablets/omens in the same price bucket
  const isCurrencyTierComment =
    /神圣级|巅峰级|高价通货|主力通货|消耗通货|其余未列出的通货|常用做装.*通货|大额金币|隐藏.*金币|\bcurrency\b/.test(cmtLow) &&
    !/引路石|碑牌|石板|丝克玛|试炼|日志/.test(cmtLow);
  if (isCurrencyTierComment) {
    return 'currency';
  }
  if (
    conditions.waystoneTier ||
    /\bwaystone|引路石|tablet|碑牌|石板|logbook|秘藏日志|pinnacle|fragment|splinter|地图碎片|试炼|ultimatum|barya|baryas|钥匙/.test(blob)
  ) {
    return 'waystones';
  }
  // Core currency tiers (T0/T1/T2/T3/高价通货/神圣/崇高/混沌/金币/Stackable Currency) stay in 通货 even if combined with Omens/Essences
  const isCoreCurrency =
    /\bstackable currency\b|\bdivine orb\b|\bmirror of kalandra\b|\bchaos orb\b|\bexalted orb\b|\borb of annulment\b|\bfracturing orb\b|\bregal orb\b|\borb of alchemy\b|\bvaal orb\b|\bjeweller'?s orb\b|\bgold\b/.test(
      `${classesLow} ${basesLow}`,
    ) || /通货|神圣|魔镜|混沌|崇高|剥离|金币/.test(cmtLow);
  const isDedicatedLeague =
    /\bomen|预兆|essence|精髓|精华|catalyst|催化剂|emotion|情感|distilled|liquid|delirium|breach|ritual|expedition|abyss|深渊|锻印|forgemark|socketable|rune|符文|soul core|灵核/.test(
      blob,
    );
  if (isCoreCurrency && !/预兆|精髓|精华|裂隙|迷雾|先祖|深渊|符文|灵核|催化剂|锻印/.test(cmtLow)) {
    return 'currency';
  }
  if (isDedicatedLeague) {
    return 'league';
  }
  if (isCoreCurrency || /\bcurrency\b/.test(blob)) {
    return 'currency';
  }
  if (/\bjewel|珠宝/.test(blob)) return 'jewels';
  if (conditions.gemLevel || /\bgem|宝石|skill gem|support gem|spirit gem|未切割/.test(blob)) return 'gems';
  if (/\bflask|charm|药剂|咒符|护符/.test(blob)) return 'flasks';
  if (/\bquest|任务|scroll|卷轴/.test(blob)) return 'misc';
  if (
    conditions.unidentifiedItemTier ||
    conditions.sockets ||
    conditions.baseArmour ||
    conditions.baseEvasion ||
    conditions.baseEnergyShield ||
    conditions.fracturedItem ||
    /\bbow|crossbow|wand|staff|stave|mace|sword|dagger|spear|sceptre|talisman|armour|helmet|glove|boot|shield|buckler|foci|focus|quiver|ring|amulet|belt|底材|装备|武器|防具|饰品|白胚|卓越/.test(
      blob,
    )
  ) {
    return 'equipment';
  }
  if (conditions.rarity?.value === 'Unique') return 'uniques';
  return 'misc';
}

function inferGroupAndTitle(
  action: FilterRuleAction,
  comment: string,
  conditions: FilterConditions,
  category: Exclude<FilterCategoryId, 'all'>,
  catalog?: StudioCatalog,
): { group: string; title: string } {
  const cleanComment = comment
    .replace(/^#+\s*/, '')
    .replace(/^\[?PoE2\s*Lab\]?\s*[-·:：]?\s*/i, '')
    .trim();

  // Extract sub-group from "Group - Title" or "Group · Title" or "[Group] Title"
  let group = '';
  let title = cleanComment;

  const bracketMatch = cleanComment.match(/^\[([^\]]+)\]\s*(.+)$/);
  if (bracketMatch) {
    group = bracketMatch[1].trim();
    title = bracketMatch[2].trim();
  } else {
    // Only split on explicit group separators (·, —, |, " - ", : / ：), NEVER on "/" or inside unclosed parentheses!
    const sepMatch = cleanComment.match(/^([^·—:|：()（）]{2,16})(?:\s*[·—|]\s*|\s+-\s+|\s*[:：]\s+)(.+)$/);
    if (sepMatch) {
      group = sepMatch[1].trim();
      title = sepMatch[2].trim();
    }
  }

  // Synthesize readable Chinese title if comment is empty or pure English code
  if (!title || title.length < 2) {
    const parts: string[] = [];
    if (action === 'Hide') parts.push('隐藏');
    if (conditions.rarity) parts.push(RARITY_CN_MAP[conditions.rarity.value] || conditions.rarity.value);
    if (conditions.baseTypes?.length) {
      const first = translateNameToCn(conditions.baseTypes[0], catalog);
      parts.push(conditions.baseTypes.length > 1 ? `${first} 等 ${conditions.baseTypes.length} 项` : first);
    } else if (conditions.classes?.length) {
      const first = translateNameToCn(conditions.classes[0], catalog);
      parts.push(conditions.classes.length > 1 ? `${first} 等 ${conditions.classes.length} 类` : first);
    }
    if (conditions.waystoneTier) parts.push(`T${conditions.waystoneTier.value}+引路石`);
    if (conditions.unidentifiedItemTier) parts.push(`未鉴${conditions.unidentifiedItemTier.value}阶`);
    if (conditions.itemLevel) parts.push(`物等${conditions.itemLevel.op}${conditions.itemLevel.value}`);
    if (conditions.stackSize) parts.push(`堆叠${conditions.stackSize.op}${conditions.stackSize.value}`);
    title = parts.join(' · ') || (action === 'Hide' ? '兜底隐藏规则' : '通用显示规则');
  }

  if (!group) {
    if (action === 'Hide') {
      group = '屏蔽与隐藏规则';
    } else if (/t0|魔镜|神圣|mirror|divine|巅峰/i.test(cleanComment)) {
      group = 'T0 · 巅峰与神圣';
    } else if (/t1|高价|完美|预兆|perfect/i.test(cleanComment)) {
      group = 'T1 · 高价值核心';
    } else if (/t2|混沌|chaos/i.test(cleanComment)) {
      group = 'T2 · 混沌与中高阶';
    } else if (/t3|崇高|exalt/i.test(cleanComment)) {
      group = 'T3 · 常规通货';
    } else {
      const catDefaultGroup: Record<Exclude<FilterCategoryId, 'all'>, string> = {
        currency: '通货分层',
        waystones: '引路石与碑牌',
        uniques: '传奇暗金分层',
        equipment: '做装底材与装备',
        league: '预兆与赛季机制',
        gems: '技能与精魂宝石',
        jewels: '珠宝规则',
        flasks: '药剂与咒符',
        misc: '任务与通用规则',
      };
      group = catDefaultGroup[category];
    }
  }

  return { group, title };
}

/** Parses ANY PoE2 1.0 `.filter` text into a structured, lossless array of VisualFilterRules. */
export function parseFilterToAst(filterText: string, catalog?: StudioCatalog): VisualFilterRule[] {
  const lines = filterText.replace(/^\uFEFF/, '').split(/\r?\n/);
  const rules: VisualFilterRule[] = [];

  let pendingComments: string[] = [];
  let curAction: FilterRuleAction | null = null;
  let curInlineComment = '';
  let curLeadingComments: string[] = [];
  let curConds: FilterConditions = { rawExtraConditions: [] };
  let curStyle: FilterStyle = {};
  let curContinue = false;

  const flush = () => {
    if (!curAction) return;
    const sectionHeader = [...curLeadingComments]
      .reverse()
      .map((l) => l.replace(/^#+\s*/, '').trim())
      .find((l) => l.length >= 2 && !/^[-=━─*#]+$/.test(l) && !/^PoE2 Lab/i.test(l));
    const effectiveComment = curInlineComment || sectionHeader || '';
    const category = classifyRuleCategory(curConds, effectiveComment);
    const { group, title } = inferGroupAndTitle(curAction, effectiveComment, curConds, category, catalog);
    rules.push({
      id: nextRuleId('rule'),
      action: curAction,
      enabled: true,
      continueFlow: curContinue,
      category,
      group,
      title,
      comment: effectiveComment,
      leadingComments: curLeadingComments,
      conditions: curConds,
      style: curStyle,
    });
    curAction = null;
    curInlineComment = '';
    curLeadingComments = [];
    curConds = { rawExtraConditions: [] };
    curStyle = {};
    curContinue = false;
  };

  for (const rawLine of lines) {
    const trimmed = rawLine.trim();
    if (!trimmed) {
      if (curAction) flush();
      continue;
    }
    if (trimmed.startsWith('#')) {
      if (!curAction) {
        pendingComments.push(trimmed);
      }
      continue;
    }

    const headMatch = trimmed.match(/^(Show|Hide|Minimal)\b(.*)$/);
    if (headMatch) {
      flush();
      curAction = headMatch[1] as FilterRuleAction;
      const tail = headMatch[2].trim();
      const hashIdx = tail.indexOf('#');
      curInlineComment = hashIdx >= 0 ? tail.slice(hashIdx + 1).trim() : '';
      curLeadingComments = pendingComments;
      pendingComments = [];
      continue;
    }

    if (!curAction) continue;

    // Parse condition or style action line
    const tokens = tokenizeFilterLine(trimmed);
    if (!tokens.length) continue;
    const kw = tokens[0];
    const args = tokens.slice(1);

    switch (kw) {
      case 'Class': {
        let exact = false;
        let rest = args;
        if (rest[0] === '==') {
          exact = true;
          rest = rest.slice(1);
        }
        curConds.classExact = exact;
        curConds.classes = [...(curConds.classes || []), ...rest];
        break;
      }
      case 'BaseType': {
        let exact = false;
        let rest = args;
        if (rest[0] === '==') {
          exact = true;
          rest = rest.slice(1);
        }
        curConds.baseTypeExact = exact;
        curConds.baseTypes = [...(curConds.baseTypes || []), ...rest];
        break;
      }
      case 'Rarity': {
        if (args.length >= 2 && parseOp(args[0])) {
          curConds.rarity = { op: parseOp(args[0])!, value: args[1] as any };
        } else if (args.length >= 1) {
          curConds.rarity = { op: '==', value: args[0] as any };
        }
        break;
      }
      case 'HasExplicitMod': {
        let op: CompareOp = '>=';
        let count = 1;
        let rest = args;
        const parsedOp = rest[0] ? parseOp(rest[0]) : null;
        if (parsedOp && rest.length >= 2 && Number.isFinite(Number(rest[1]))) {
          op = parsedOp;
          count = Number(rest[1]);
          rest = rest.slice(2);
        } else if (rest[0] && /^\d+$/.test(rest[0])) {
          count = Number(rest[0]);
          rest = rest.slice(1);
        }
        curConds.explicitMods = { op, count, mods: rest };
        break;
      }
      case 'ItemLevel':
        curConds.itemLevel = parseNumericCond(args);
        break;
      case 'AreaLevel':
        curConds.areaLevel = parseNumericCond(args);
        break;
      case 'DropLevel':
        curConds.dropLevel = parseNumericCond(args);
        break;
      case 'Quality':
        curConds.quality = parseNumericCond(args);
        break;
      case 'StackSize':
        curConds.stackSize = parseNumericCond(args);
        break;
      case 'Sockets':
        curConds.sockets = parseNumericCond(args);
        break;
      case 'WaystoneTier':
        curConds.waystoneTier = parseNumericCond(args);
        break;
      case 'UnidentifiedItemTier':
        curConds.unidentifiedItemTier = parseNumericCond(args);
        break;
      case 'GemLevel':
        curConds.gemLevel = parseNumericCond(args);
        break;
      case 'BaseArmour':
        curConds.baseArmour = parseNumericCond(args);
        break;
      case 'BaseEvasion':
        curConds.baseEvasion = parseNumericCond(args);
        break;
      case 'BaseEnergyShield':
        curConds.baseEnergyShield = parseNumericCond(args);
        break;
      case 'Width':
        curConds.width = parseNumericCond(args);
        break;
      case 'Height':
        curConds.height = parseNumericCond(args);
        break;
      case 'CorruptedMods':
        curConds.corruptedMods = parseNumericCond(args);
        break;
      case 'Corrupted':
        curConds.corrupted = parseBoolCond(args);
        break;
      case 'TwiceCorrupted':
        curConds.twiceCorrupted = parseBoolCond(args);
        break;
      case 'Identified':
        curConds.identified = parseBoolCond(args);
        break;
      case 'FracturedItem':
        curConds.fracturedItem = parseBoolCond(args);
        break;
      case 'Mirrored':
        curConds.mirrored = parseBoolCond(args);
        break;
      case 'AnyEnchantment':
        curConds.anyEnchantment = parseBoolCond(args);
        break;
      case 'IsVaalUnique':
        curConds.isVaalUnique = parseBoolCond(args);
        break;
      case 'HasVaalUniqueMod':
        curConds.hasVaalUniqueMod = parseBoolCond(args);
        break;
      case 'SetTextColor':
        curStyle.textColor = parseRgba(args);
        break;
      case 'SetBackgroundColor':
        curStyle.bgColor = parseRgba(args);
        break;
      case 'SetBorderColor':
        curStyle.borderColor = parseRgba(args);
        break;
      case 'SetFontSize': {
        const fs = Math.max(18, Math.min(45, Math.round(Number(args[0]) || 32)));
        curStyle.fontSize = fs;
        break;
      }
      case 'MinimapIcon': {
        if (args[0] === '-1') {
          curStyle.minimapIcon = { enabled: false, size: 1, color: 'Yellow', shape: 'Circle' };
        } else if (args.length >= 3) {
          const sz = Math.max(0, Math.min(2, Number(args[0]) || 0)) as 0 | 1 | 2;
          curStyle.minimapIcon = { enabled: true, size: sz, color: args[1], shape: args[2] };
        }
        break;
      }
      case 'PlayEffect': {
        if (args[0]?.toLowerCase() === 'none') {
          curStyle.playEffect = { enabled: false, color: 'Yellow', temp: false };
        } else if (args.length >= 1) {
          curStyle.playEffect = {
            enabled: true,
            color: args[0],
            temp: args.some((t) => t.toLowerCase() === 'temp'),
          };
        }
        break;
      }
      case 'PlayAlertSound':
      case 'PlayAlertSoundPositional': {
        if (args[0]?.toLowerCase() === 'none') {
          curStyle.alertSound = { enabled: false, id: '1', volume: 220 };
        } else if (args.length >= 1) {
          curStyle.alertSound = {
            enabled: true,
            id: args[0],
            volume: Math.max(0, Math.min(300, Math.round(Number(args[1] ?? 220)))),
            positional: kw === 'PlayAlertSoundPositional',
          };
        }
        break;
      }
      case 'CustomAlertSound':
      case 'CustomAlertSoundOptional': {
        if (args[0]?.toLowerCase() === 'none') {
          curStyle.customSound = { enabled: false, path: '', volume: 260, optional: true };
        } else if (args.length >= 1) {
          curStyle.customSound = {
            enabled: true,
            path: args[0],
            volume: Math.max(0, Math.min(300, Math.round(Number(args[1] ?? 260)))),
            optional: kw === 'CustomAlertSoundOptional',
          };
        }
        break;
      }
      case 'DisableDropSound':
        curStyle.disableDropSound = args[0]?.toLowerCase() !== 'false';
        break;
      case 'Continue':
        curContinue = true;
        break;
      default:
        curConds.rawExtraConditions.push(trimmed);
        break;
    }
  }

  flush();
  return rules;
}

function quoteList(items: string[]): string {
  return items.map((s) => `"${s.replace(/"/g, '')}"`).join(' ');
}

function fmtNum(kw: string, cond?: NumericCondition): string | null {
  if (!cond) return null;
  const op = cond.op === '==' ? '==' : cond.op;
  return `    ${kw} ${op} ${cond.value}`;
}

/** Serializes a single VisualFilterRule back to valid PoE2 1.0 `.filter` syntax. */
export function serializeSingleRule(
  rule: VisualFilterRule,
  opts?: { soundMode?: 'voice' | 'builtin'; compatPricePatch?: boolean },
): string {
  const lines: string[] = [];
  const headerComment = rule.comment || `${rule.group} · ${rule.title}`;
  lines.push(`${rule.action} # ${headerComment.replace(/[\r\n]+/g, ' ')}`);

  const c = rule.conditions;
  if (c.classes?.length) {
    lines.push(`    Class ${c.classExact ? '== ' : ''}${quoteList(c.classes)}`);
  }
  if (c.baseTypes?.length) {
    const exactFlag = c.baseTypeExact && !opts?.compatPricePatch;
    lines.push(`    BaseType ${exactFlag ? '== ' : ''}${quoteList(c.baseTypes)}`);
  }
  if (c.rarity) {
    lines.push(`    Rarity ${c.rarity.op === '==' ? '' : `${c.rarity.op} `}${c.rarity.value}`);
  }
  if (c.explicitMods && c.explicitMods.mods.length > 0) {
    lines.push(`    HasExplicitMod ${c.explicitMods.op}${c.explicitMods.count} ${quoteList(c.explicitMods.mods)}`);
  }

  const numPairs: Array<[string, NumericCondition | undefined]> = [
    ['ItemLevel', c.itemLevel],
    ['AreaLevel', c.areaLevel],
    ['DropLevel', c.dropLevel],
    ['WaystoneTier', c.waystoneTier],
    ['UnidentifiedItemTier', c.unidentifiedItemTier],
    ['StackSize', c.stackSize],
    ['Quality', c.quality],
    ['GemLevel', c.gemLevel],
    ['Sockets', c.sockets],
    ['BaseArmour', c.baseArmour],
    ['BaseEvasion', c.baseEvasion],
    ['BaseEnergyShield', c.baseEnergyShield],
    ['Width', c.width],
    ['Height', c.height],
    ['CorruptedMods', c.corruptedMods],
  ];
  for (const [kw, nc] of numPairs) {
    const line = fmtNum(kw, nc);
    if (line) lines.push(line);
  }

  const boolPairs: Array<[string, boolean | undefined]> = [
    ['Corrupted', c.corrupted],
    ['TwiceCorrupted', c.twiceCorrupted],
    ['Identified', c.identified],
    ['FracturedItem', c.fracturedItem],
    ['Mirrored', c.mirrored],
    ['AnyEnchantment', c.anyEnchantment],
    ['IsVaalUnique', c.isVaalUnique],
    ['HasVaalUniqueMod', c.hasVaalUniqueMod],
  ];
  for (const [kw, bv] of boolPairs) {
    if (bv !== undefined) lines.push(`    ${kw} ${bv ? 'True' : 'False'}`);
  }

  for (const extra of c.rawExtraConditions || []) {
    if (extra.trim()) lines.push(`    ${extra.trim()}`);
  }

  const st = rule.style;
  if (st.textColor) lines.push(`    SetTextColor ${st.textColor.join(' ')}`);
  if (st.borderColor) lines.push(`    SetBorderColor ${st.borderColor.join(' ')}`);
  if (st.bgColor) lines.push(`    SetBackgroundColor ${st.bgColor.join(' ')}`);
  if (st.fontSize) lines.push(`    SetFontSize ${Math.max(18, Math.min(45, Math.round(st.fontSize)))}`);
  if (st.minimapIcon?.enabled) {
    lines.push(`    MinimapIcon ${st.minimapIcon.size} ${st.minimapIcon.color} ${st.minimapIcon.shape}`);
  }
  if (st.playEffect?.enabled) {
    lines.push(`    PlayEffect ${st.playEffect.color}${st.playEffect.temp ? ' Temp' : ''}`);
  }

  const forceBuiltin = opts?.soundMode === 'builtin';
  if (!forceBuiltin && st.customSound?.enabled && st.customSound.path.trim()) {
    const kw = st.customSound.optional ? 'CustomAlertSoundOptional' : 'CustomAlertSound';
    lines.push(`    ${kw} "${st.customSound.path.trim()}" ${Math.max(0, Math.min(300, st.customSound.volume))}`);
  } else if (st.alertSound?.enabled) {
    const kw = st.alertSound.positional ? 'PlayAlertSoundPositional' : 'PlayAlertSound';
    lines.push(`    ${kw} ${st.alertSound.id} ${Math.max(0, Math.min(300, st.alertSound.volume))}`);
  } else if (forceBuiltin && st.customSound?.enabled) {
    // Graceful downgrade when user exports "System Sound Only" mode
    const fallbackId = (st.fontSize || 32) >= 44 ? '6' : (st.fontSize || 32) >= 40 ? '1' : '2';
    lines.push(`    PlayAlertSound ${fallbackId} ${Math.max(80, Math.min(300, st.customSound.volume || 220))}`);
  }

  if (st.disableDropSound) {
    lines.push('    DisableDropSound');
  }
  if (rule.continueFlow) {
    lines.push('    Continue');
  }
  return lines.join('\n');
}

/** Serializes the entire ordered AST back to a full PoE2 1.0 `.filter` document. */
export function serializeAstToFilter(
  rules: VisualFilterRule[],
  opts?: {
    title?: string;
    soundMode?: 'voice' | 'builtin';
    compatPricePatch?: boolean;
  },
): string {
  const header = [
    `# ====================================================================`,
    `# 流放实验室 PoE2 Lab 1.0 可视化过滤工坊导出 (${opts?.title || '定制方案'})`,
    `# 生成时间: ${new Date().toISOString().slice(0, 19).replace('T', ' ')}`,
    `# ====================================================================`,
    '',
  ];
  const body = rules
    .filter((r) => r.enabled)
    .map((r) => serializeSingleRule(r, opts))
    .join('\n\n');
  return header.join('\n') + body + '\n';
}

/** Groups rules with identical visual color signature for the Theme Cluster Editor! */
export function clusterRuleStyles(rules: VisualFilterRule[]): StyleCluster[] {
  const map = new Map<string, StyleCluster>();
  for (const r of rules) {
    if (r.action === 'Hide') continue;
    const t = r.style.textColor ? r.style.textColor.join(',') : 'def';
    const bg = r.style.bgColor ? r.style.bgColor.join(',') : 'def';
    const bd = r.style.borderColor ? r.style.borderColor.join(',') : 'def';
    const key = `${t}|${bg}|${bd}`;
    const existing = map.get(key);
    if (existing) {
      existing.ruleIds.push(r.id);
    } else {
      map.set(key, {
        key,
        label: r.group || r.title,
        sampleTitle: r.title,
        style: {
          textColor: r.style.textColor ? [...r.style.textColor] : [240, 232, 210, 255],
          bgColor: r.style.bgColor ? [...r.style.bgColor] : [16, 18, 26, 235],
          borderColor: r.style.borderColor ? [...r.style.borderColor] : [180, 150, 90, 220],
          fontSize: r.style.fontSize || 34,
          minimapIcon: r.style.minimapIcon ? { ...r.style.minimapIcon } : undefined,
          playEffect: r.style.playEffect ? { ...r.style.playEffect } : undefined,
        },
        ruleIds: [r.id],
      });
    }
  }
  return Array.from(map.values()).sort((a, b) => b.ruleIds.length - a.ruleIds.length);
}

/** Applies global or scoped batch operations cleanly across Show/Minimal rules (never enlarges Hide). */
export function applyGlobalOperation(
  rules: VisualFilterRule[],
  op:
    | { type: 'font_delta'; delta: number }
    | { type: 'box_preset'; preset: 'compact' | 'standard' | 'comfort_large' | 'elder_xl' }
    | {
        type: 'box_tune';
        offset: number;
        minFloor: number;
        jackpotFloor: number;
        category?: FilterCategoryId;
        group?: string;
      }
    | { type: 'set_group_font_size'; group: string; fontSize: number }
    | {
        type: 'set_group_sound';
        group: string;
        alertSound?: FilterStyle['alertSound'];
        customSound?: FilterStyle['customSound'];
        disableDropSound?: boolean;
      }
    | {
        type: 'batch_sound';
        category?: FilterCategoryId;
        target:
          | { kind: 'voice'; voicePackId: string; cueFile?: string; volume: number }
          | { kind: 'custom'; voiceFile: string; volume: number }
          | { kind: 'builtin'; soundId: string; volume: number }
          | { kind: 'mute' };
      }
    | { type: 'beams'; enabled: boolean }
    | { type: 'icons'; enabled: boolean }
    | { type: 'sound_mode'; mode: 'voice' | 'builtin' | 'mute'; voicePackId?: string },
): VisualFilterRule[] {
  return rules.map((r) => {
    if (r.action === 'Hide') return r;
    const nextStyle: FilterStyle = { ...r.style };
    if (op.type === 'font_delta') {
      const cur = nextStyle.fontSize ?? 32;
      nextStyle.fontSize = Math.max(18, Math.min(45, cur + op.delta));
    } else if (op.type === 'box_preset') {
      const cur = nextStyle.fontSize ?? 32;
      const floor = op.preset === 'elder_xl' ? 42 : op.preset === 'comfort_large' ? 36 : op.preset === 'compact' ? 24 : 28;
      const delta = op.preset === 'elder_xl' ? 8 : op.preset === 'comfort_large' ? 4 : op.preset === 'compact' ? -4 : 0;
      nextStyle.fontSize = Math.max(floor, Math.min(45, cur + delta));
    } else if (op.type === 'box_tune') {
      if (op.category && op.category !== 'all' && r.category !== op.category) return r;
      if (op.group && r.group !== op.group) return r;
      const cur = nextStyle.fontSize ?? 32;
      const isJackpot = cur >= 40 || Boolean(nextStyle.playEffect?.enabled && !nextStyle.playEffect.temp);
      let next = Math.max(18, Math.min(45, Math.round(cur + op.offset)));
      next = Math.max(op.minFloor, next);
      if (isJackpot) next = Math.max(op.jackpotFloor, next);
      nextStyle.fontSize = Math.max(18, Math.min(45, next));
    } else if (op.type === 'set_group_font_size') {
      if (r.group !== op.group) return r;
      nextStyle.fontSize = Math.max(18, Math.min(45, Math.round(op.fontSize)));
    } else if (op.type === 'set_group_sound') {
      if (r.group !== op.group) return r;
      nextStyle.alertSound = op.alertSound ? { ...op.alertSound } : undefined;
      nextStyle.customSound = op.customSound ? { ...op.customSound } : undefined;
      nextStyle.disableDropSound = op.disableDropSound;
    } else if (op.type === 'batch_sound') {
      if (op.category && op.category !== 'all' && r.category !== op.category) return r;
      if (op.target.kind === 'mute') {
        if (nextStyle.alertSound) nextStyle.alertSound = { ...nextStyle.alertSound, enabled: false };
        if (nextStyle.customSound) nextStyle.customSound = { ...nextStyle.customSound, enabled: false };
      } else if (op.target.kind === 'builtin') {
        nextStyle.alertSound = {
          enabled: true,
          id: op.target.soundId,
          volume: Math.max(0, Math.min(300, Math.round(op.target.volume))),
        };
        if (nextStyle.customSound) nextStyle.customSound = { ...nextStyle.customSound, enabled: false };
      } else if (op.target.kind === 'custom') {
        nextStyle.customSound = {
          enabled: true,
          path: op.target.voiceFile,
          volume: Math.max(0, Math.min(300, Math.round(op.target.volume))),
          optional: true,
        };
        nextStyle.disableDropSound = true;
        if (nextStyle.alertSound) nextStyle.alertSound = { ...nextStyle.alertSound, enabled: false };
      } else if (op.target.kind === 'voice') {
        const prevPath = nextStyle.customSound?.path || '';
        const prevFile = prevPath.startsWith('PoE2Lab_Custom/')
          ? ''
          : prevPath.split(/[\\/]/).pop() || '';
        const cueFile = op.target.cueFile || (prevFile.startsWith('poe2lab_') ? prevFile : pickDefaultVoiceCueForRule(r));
        nextStyle.customSound = {
          enabled: true,
          path: `PoE2Lab_${op.target.voicePackId}/${cueFile}`,
          volume: Math.max(0, Math.min(300, Math.round(op.target.volume))),
          optional: true,
        };
        nextStyle.disableDropSound = true;
        if (nextStyle.alertSound) nextStyle.alertSound = { ...nextStyle.alertSound, enabled: false };
      }
    } else if (op.type === 'beams') {
      if (nextStyle.playEffect) {
        nextStyle.playEffect = { ...nextStyle.playEffect, enabled: op.enabled };
      } else if (op.enabled && (nextStyle.fontSize ?? 32) >= 38) {
        nextStyle.playEffect = { enabled: true, color: 'Yellow', temp: false };
      }
    } else if (op.type === 'icons') {
      if (nextStyle.minimapIcon) {
        nextStyle.minimapIcon = { ...nextStyle.minimapIcon, enabled: op.enabled };
      }
    } else if (op.type === 'sound_mode') {
      if (op.mode === 'mute') {
        if (nextStyle.alertSound) nextStyle.alertSound = { ...nextStyle.alertSound, enabled: false };
        if (nextStyle.customSound) nextStyle.customSound = { ...nextStyle.customSound, enabled: false };
      } else if (op.mode === 'builtin') {
        if (nextStyle.customSound?.enabled) {
          const vol = nextStyle.customSound.volume || 220;
          const id = (nextStyle.fontSize ?? 32) >= 44 ? '6' : (nextStyle.fontSize ?? 32) >= 40 ? '1' : '2';
          nextStyle.customSound = { ...nextStyle.customSound, enabled: false };
          nextStyle.alertSound = { enabled: true, id, volume: vol };
        }
      } else if (op.mode === 'voice' && op.voicePackId) {
        if (nextStyle.customSound?.path) {
          const isCustomLib = nextStyle.customSound.path.startsWith('PoE2Lab_Custom/');
          const baseFile = isCustomLib
            ? pickDefaultVoiceCueForRule(r)
            : nextStyle.customSound.path.split(/[\\/]/).pop() || pickDefaultVoiceCueForRule(r);
          nextStyle.customSound = {
            ...nextStyle.customSound,
            enabled: true,
            path: `PoE2Lab_${op.voicePackId}/${baseFile}`,
          };
          if (nextStyle.alertSound) nextStyle.alertSound = { ...nextStyle.alertSound, enabled: false };
        }
      }
    }
    return { ...r, style: nextStyle };
  });
}

function cmpNum(actual: number, cond?: NumericCondition): boolean {
  if (!cond) return true;
  switch (cond.op) {
    case '>=': return actual >= cond.value;
    case '<=': return actual <= cond.value;
    case '>': return actual > cond.value;
    case '<': return actual < cond.value;
    case '==': return actual === cond.value;
  }
}

const RARITY_ORDER: Record<string, number> = { Normal: 1, Magic: 2, Rare: 3, Unique: 4 };

function matchList(actual: string, list?: string[], exact?: boolean): boolean {
  if (!list || list.length === 0) return true;
  const aLow = actual.toLowerCase();
  return list.some((entry) => {
    const eLow = entry.toLowerCase();
    return exact ? aLow === eLow : aLow.includes(eLow);
  });
}

/** Instant 0ms offline PoE2 1.0 drop simulator with full Continue-chain tracing! */
export function simulateDropLocal(rules: VisualFilterRule[], drop: SandboxDropSample): LocalSimResult {
  let finalAction: FilterRuleAction = 'Show';
  const matchedRuleIds: string[] = [];
  const matchedIndices: number[] = [];
  const trace: string[] = [];
  let finalRuleTitle = '默认显示（未命中任何规则）';
  let fontSize = 32;
  let textColor: RgbaTuple | undefined;
  let bgColor: RgbaTuple | undefined;
  let borderColor: RgbaTuple | undefined;
  let minimapIcon = undefined as FilterStyle['minimapIcon'];
  let playEffect = undefined as FilterStyle['playEffect'];
  let soundLabel = '无提示音';

  for (let i = 0; i < rules.length; i++) {
    const r = rules[i];
    if (!r.enabled) continue;
    const c = r.conditions;
    if (!matchList(drop.class_en, c.classes, c.classExact)) continue;
    if (!matchList(drop.name_en, c.baseTypes, c.baseTypeExact)) continue;
    if (c.rarity) {
      const aR = RARITY_ORDER[drop.rarity] || 1;
      const tR = RARITY_ORDER[c.rarity.value] || 1;
      if (!cmpNum(aR, { op: c.rarity.op, value: tR })) continue;
    }
    if (!cmpNum(drop.ilvl, c.itemLevel)) continue;
    if (!cmpNum(drop.area_level ?? drop.ilvl, c.areaLevel)) continue;
    if (!cmpNum(drop.stack, c.stackSize)) continue;
    if (!cmpNum(drop.waystone_tier, c.waystoneTier)) continue;
    if (!cmpNum(drop.unid_tier, c.unidentifiedItemTier)) continue;
    if (!cmpNum(drop.sockets, c.sockets)) continue;
    if (!cmpNum(drop.quality, c.quality)) continue;
    if (!cmpNum(drop.gem_level ?? 0, c.gemLevel)) continue;
    if (!cmpNum(drop.base_es ?? 0, c.baseEnergyShield)) continue;
    if (c.corrupted !== undefined && drop.corrupted !== c.corrupted) continue;
    if (c.identified !== undefined && Boolean(drop.identified) !== c.identified) continue;
    if (c.explicitMods && c.explicitMods.mods.length > 0) {
      const itemMods = (drop.explicit_mods || []).map((m) => m.toLowerCase());
      const hitCnt = c.explicitMods.mods.filter((m) => itemMods.some((im) => im.includes(m.toLowerCase()))).length;
      if (!cmpNum(hitCnt, { op: c.explicitMods.op, value: c.explicitMods.count })) continue;
    }

    matchedRuleIds.push(r.id);
    matchedIndices.push(i);
    finalAction = r.action;
    finalRuleTitle = `#${i + 1} · ${r.title}`;
    if (r.style.fontSize) fontSize = r.style.fontSize;
    if (r.style.textColor) textColor = r.style.textColor;
    if (r.style.bgColor) bgColor = r.style.bgColor;
    if (r.style.borderColor) borderColor = r.style.borderColor;
    if (r.style.minimapIcon) minimapIcon = r.style.minimapIcon;
    if (r.style.playEffect) playEffect = r.style.playEffect;
    if (r.style.customSound?.enabled) {
      soundLabel = `自定义语音: ${r.style.customSound.path}`;
    } else if (r.style.alertSound?.enabled) {
      soundLabel = `系统音效 #${r.style.alertSound.id} (音量 ${r.style.alertSound.volume})`;
    }
    trace.push(`命中 #${i + 1} [${r.action === 'Hide' ? '隐藏' : '显示'}] ${r.title}${r.continueFlow ? ' (Continue 穿透)' : ''}`);
    if (!r.continueFlow) break;
  }

  return {
    matched: matchedRuleIds.length > 0,
    action: finalAction,
    matchedRuleIds,
    matchedIndices,
    finalRuleTitle,
    fontSize,
    textColor,
    bgColor,
    borderColor,
    minimapIcon,
    playEffect,
    soundLabel,
    trace,
  };
}

export function describeIconCn(icon?: FilterStyle['minimapIcon']): string {
  if (!icon?.enabled) return '无图标';
  const sz = icon.size === 0 ? '大' : icon.size === 1 ? '中' : '小';
  return `${sz}${EFFECT_COLOR_CN[icon.color] || icon.color}${SHAPE_CN[icon.shape] || icon.shape}`;
}

export function describeBeamCn(beam?: FilterStyle['playEffect']): string {
  if (!beam?.enabled) return '无光柱';
  return `${EFFECT_COLOR_CN[beam.color] || beam.color}${beam.temp ? '短暂光柱' : '常驻光柱'}`;
}
