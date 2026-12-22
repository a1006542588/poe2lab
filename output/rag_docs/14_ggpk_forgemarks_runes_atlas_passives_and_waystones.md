---
title: PoE2 1.0 客户端解包权威全典：33 航海符文与 324 符文之语、20 海洋传闻、8 大先驱碑牌与 86 词缀池、引路石四维洗图、17 熔炉血瓶与 1.0 异界天赋树
tags: [ggpk, 1.0, expedition2, sailing-runes, runewords, ocean-rumors, aldurs-saga, precursor-tablets, tablet-mods, waystones, waystone-hazards, forgemarks, bloodvials, bloodforged, atlas-passive-tree, 航海符文, 海洋传闻, 奥杜尔之传说, 先驱碑牌, 引路石, 熔炉印记, 异界天赋树]
updated: 2026-12-22 16:39
---

# PoE2 1.0 客户端解包终局全典：33 航海符文、20 海洋传闻、8 大碑牌 86 词缀、引路石、17 熔炉血瓶与异界天赋树

> **权威数据溯源**：全部词条、Stat ID、数值档位与双语文本均直接提取并交叉核验自 PoE2 1.0 实机客户端 `Content.ggpk` / `Bundles2`（`expedition2runes.datc64`、`expedition2recipes.datc64`、`keywordpopups.datc64`、`endgamemaps.datc64`、`tablet_stat_descriptions.csd`、`map_stat_descriptions.csd`、`stat_descriptions.csd`、`currencyitems.datc64`、`passiveskills.datc64`）、项目核心引擎（`overlay_desktop/price_patch_engine.py`、`tablet_engine.py`、`icon_patcher.py`、`waystone_grid.py`、`patch_custom_catalog.py`）以及 `poe2wiki.net` 1.0 实时 Cargo 表。

## 一、航海先祖秘藏全 33 枚符文 (`Expedition2Runes`) 与 324 条符文之语配方体系

### 1.1 10 枚稀有大符文 (`Rare Sailing Runes` · 紫金高危/高收益核心)

经核验 `expedition2runes.datc64` 与 `keywordpopups.datc64` (rows 1032–1064)，航海挖坟遗物石碑（维金残片 `Verisium Remnant`）共含 **33 枚符文**（**10 枚稀有大符文** + **23 枚普通符文**；另含 1 枚彩蛋钓鱼符文 `Bait` 用于 10 槽 `Krillson's Bay Key`）。高槽位追梦符文之语（如 9 槽魔镜/发丝、6 槽神圣/20 级宝石）几乎全部依赖 10 枚稀有大符文参与组合。

| 键名 (`Key`) | 简中官方名 / 繁中 / 英文名 | 补丁短标 & 色阶 | 简中官方精确效果 (`keywordpopups`) | 英文官方原文 | 实战优先级与风险提示 |
| :--- | :--- | :---: | :--- | :--- | :--- |
| `death` | **死亡符文** / 合怪 / `Death Rune` | `合怪` (`#FF5666`) | 死亡符文 怪物获得： 被击败的怪物偶尔会融合成更强的怪物 | Death Rune Monsters gain: Slain Monsters may merge into stronger Monsters | 高槽魔镜/发丝/神圣核心材料；合怪会令后期怪极肉，爆发不足慎叠 |
| `power` | **力量符文** / 強化 / `Power Rune` | `强化` (`#FF6E4A`) | 力量符文 符文获得： 被强化 | Power Rune Runes gain: Empowered | 【全场最核心】强化同一遗物上所有其他符文，欧罗什传说/发丝/魔镜/神圣必用 |
| `bond` | **团结符文** / 詞綴 / `Bond Rune` | `词缀` (`#F87CD4`) | 团结符文 怪物获得： 稀有怪物死亡时会转移一条词缀 残片获得： 稀有怪物生成几率提高 稀有怪物拥有更多怪物词缀 | Bond Rune Monsters gain: Rare Monsters may transfer a Mod on death Remnant gains: Increased chance to spawn Rare Monsters Rare Monsters have more Monster Modifiers | 稀有怪群+转移词缀；发丝 9 槽需 2 枚 Bond，高掉落但极易滚出词缀怪物 |
| `time` | **时间符文** / 升稀 / `Time Rune` | `升稀` (`#FDE047`) | 时间符文 怪物获得： 被击败的怪物偶尔会以更高稀有度重生 | Time Rune Monsters gain: Slain Monsters may respawn as a higher Rarity | 怪物升稀有度重生；四大先祖 Boss 传说与高阶通货配方的核心枢纽 |
| `soul` | **灵魂符文** / 聚魂 / `Soul Rune` | `聚魂` (`#FF668A`) | 灵魂符文 怪物获得： 聚魂 | Soul Rune Monsters gain: Union of Souls | 聚魂（吞噬灵魂强化，类似噬魂者）；伤害爆炸，务必先清小怪防养出无敌怪 |
| `life` | **生命符文** / 共血 / `Life Rune` | `共血` (`#D88CFF`) | 生命符文 怪物获得： 共享生命 | Life Rune Monsters gain: Shared Life | 怪物共享生命；魔镜/发丝/神圣/奥杜尔均需用到，极利好高穿透 AoE 构筑 |
| `oath` | **誓约符文** / 召友 / `Oath Rune` | `召友` (`#FCC84C`) | 誓约符文 怪物获得： 一只召唤友军的怪物 | Oath Rune Monsters gain: A Monster summons Allies | 召唤友方增援；完美崇高/完美混沌/20 级精魂宝石核心材料 |
| `ward` | **结界符文** / 結界 / `Ward Rune` | `结界` (`#6EBAFF`) | 结界符文 怪物获得： 受符文结界保护 | Ward Rune Monsters gain: Protected by Runic Ward | 怪物获得符文保护结界（【防坑】拥有活跃结界的怪无法被终结 Cull！） |
| `sky` | **天空符文** / 風柱 / `Sky Rune` | `风柱` (`#FCB83E`) | 天空符文 残片获得： 召唤元素龙卷风 | Sky Rune Remnant gains: Conjures Elemental Tornados | 遗物引导元素龙卷风；高移速走位易躲，各类 20 级结界技能与机会石配方材料 |
| `earth` | **大地符文** / 尖塔 / `Earth Rune` | `尖塔` (`#FAB242`) | 大地符文 残片获得： 召唤大地尖塔 | Earth Rune Remnant gains: Conjures Earthly Spires | 遗物引导大地尖塔；完美崇高石与火焰流核心配方材料 |

### 1.2 23 枚普通航海符文 (`Normal Sailing Runes`) 全表

| 键名 (`Key`) | 简中官方名 / 英文名 | 补丁短标 & 色阶 | 简中官方精确效果 (`keywordpopups`) | 英文官方原文 | 挖坟危险度/用途 |
| :--- | :--- | :---: | :--- | :--- | :--- |
| `opulent` | **丰收符文** / `Opulent Rune` | `掉宝` (`#FFE248`) | 丰收符文 怪物获得： 怪物稀有度提高 | Opulent Rune Monsters gain: Increased Monster Rarity | ★T0 必追！直接提升怪物稀有度，且为魔镜/发丝/完美通货核心材料 |
| `wisdom` | **智慧符文** / `Wisdom Rune` | `经验` (`#5EF098`) | 智慧符文 怪物获得： 获得的经验值提高 | Wisdom Rune Monsters gain: Increased Experience | ★经验增益 + 全部 4 大先祖传说/奥杜尔/20 级宝石高频刚需材料 |
| `rebirth` | **重生符文** / `Rebirth Rune` | `重生` (`#5EF098`) | 重生符文 怪物获得： 死亡时几率复活 | Rebirth Rune Monsters gain: Chance to Rebirth on death | ★双倍怪刷爆掉落！魔镜/发丝/奥杜尔/无效石高频核心材料 |
| `protective` | **防护符文** / `Protective Rune` | `护盾` (`#74C2FF`) | 防护符文 怪物获得： 怪物周期性获得维金相位护罩 | Protective Rune Monsters gain: Periodically gain Verisium Proximity Shields | 怪物间歇获得维里西姆防护罩（注意高爆发破罩） |
| `stone` | **磐石符文** / `Stone Rune` | `护甲` (`#98CEFF`) | 磐石符文 怪物获得： 重甲 晕眩阈值提高 大地囚笼 | Stone Rune Monsters gain: Armoured Increased Stun Threshold Earthly Prison | 护甲+晕眩门槛+大地牢狱（近战/物理需注意被大地牢狱框死） |
| `arcane` | **奥术符文** / `Arcane Rune` | `能盾` (`#72F0FC`) | 奥术符文 怪物获得： 额外能量护盾 能量护盾耗尽时，触发昏厥新星 | Arcane Rune Monsters gain: Extra Energy Shield Trigger a Stunning nova when Energy Shield is depleted | 额外能量护盾 + 破盾触发晕眩新星（近战防被连续破盾炸晕） |
| `adaptive` | **自适应符文** / `Adaptive Rune` | `适应` (`#9ED6FF`) | 自适应符文 怪物获得： 适应 | Adaptive Rune Monsters gain: Adaptation | 怪物获得适应减伤（单元素/单伤害高频率流派会越打越刮） |
| `bloodletting` | **放血符文** / `Bloodletting Rune` | `腐血` (`#FF606A`) | 放血符文 怪物获得： 生命吸取 生命无法被吸取 击中施加腐化之血 | Bloodletting Rune Monsters gain: Life Leech Cannot have Life Leeched from Inflicts Corrupted Blood on Hit | ☠高危！怪物吸血+禁偷取+腐化之血（吸血 BD 避雷，或配解腐化护符） |
| `cyclonic` | **旋风符文** / `Cyclonic Rune` | `破防` (`#FECC48`) | 旋风符文 怪物获得： 击中几率施加曝露 击中施加护甲粉碎 击中施加死亡凋零 | Cyclonic Rune Monsters gain: Chance to inflict Exposure on Hit Armour Break on Hit Wither on Hit | ☠高危！击中施加曝晒(-30%抗)+破甲(+25%物易伤)+凋零，脆皮极易暴毙 |
| `toxic` | **剧毒符文** / `Toxic Rune` | `剧毒` (`#80F89C`) | 剧毒符文 怪物获得： 击中几率施加中毒 死亡时几率释放毒性挥发物 来自击中的所有伤害均可作用于中毒强度 | Toxic Rune Monsters gain: Chance to Poison on Hit Chance for Toxic Volatiles on death All Damage from Hits Contributes to Poison Magnitude | ⚠中危！全伤中毒+死亡中毒易爆体（非 CI 须防尸爆与叠毒） |
| `enrage` | **怒火符文** / `Rage Rune` | `激怒` (`#FF8848`) | 怒火符文 怪物获得： 怪物周期性狂暴 | Rage Rune Monsters gain: Periodically Enrage | ⚠周期性激怒（伤害/攻速陡增，莫站撸） |
| `fire` | **烈焰符文** / `Fire Rune` | `火伤` (`#FF944C`) | 烈焰符文 怪物获得： 额外火焰伤害 | Fire Rune Monsters gain: Extra Fire Damage | 额外火焰伤害（常规基础材料） |
| `cold` | **冰霜符文** / `Cold Rune` | `冰伤` (`#66D0FF`) | 冰霜符文 怪物获得： 额外冰霜伤害 | Cold Rune Monsters gain: Extra Cold Damage | 额外冰霜伤害（常规基础材料） |
| `lightning` | **雷霆符文** / `Lightning Rune` | `电伤` (`#FFE856`) | 雷霆符文 怪物获得： 额外闪电伤害 | Lightning Rune Monsters gain: Extra Lightning Damage | 额外闪电伤害（常规基础材料） |
| `tempest` | **风暴符文** / `Tempest Rune` | `风暴` (`#68D8FF`) | 风暴符文 怪物获得： 无法被感电或冰缓 所有伤害均作用于感电和冰缓几率强度 | Tempest Rune Monsters gain: Cannot be Shocked or Chilled All Damage contributes to chance to Shock and Chill Magnitude | ⚠免感电冰缓 + 全伤感电冰缓（依赖感电/冰缓增伤控场的 BD 慎选！） |
| `electrocuting` | **触电符文** / `Electrocuting Rune` | `触电` (`#FFDA4C`) | 触电符文 怪物获得： 额外闪电伤害 闪电伤害可施加触电 留下感电地面 | Electrocuting Rune Monsters gain: Extra Lightning Damage Lightning Damage Electrocutes Shocked Ground Trails | ⚠额外电伤+触电控制+感电地面（防被连续触电定身秒杀） |
| `gasp` | **气息符文** / `Gasp Rune` | `燃地` (`#FF8648`) | 火山符文 怪物获得： 额外火焰伤害 所有伤害均可施加点燃 留下点燃地面 | Volcanic Rune Monsters gain: Extra Fire Damage All Damage can Ignite Ignited Ground Trails | ⚠额外火伤+全伤点燃+燃烧地面（低生命恢复 BD 注意走位） |
| `prismatic` | **棱镜符文** / `Prismatic Rune` | `三相` (`#DEA6FF`) | 棱镜符文 怪物获得： 所有伤害均可施加感电 所有伤害均可施加冰缓 所有伤害均可施加点燃 元素抗性提高 | Prismatic Rune Monsters gain: All Damage can Shock All Damage can Chill All Damage can Ignite Increased Elemental Resistances | ⚠全伤感电/冰缓/点燃 + 全元素抗性（单元素 BD 需备减抗） |
| `celestial` | **天界符文** / `Celestial Rune` | `死爆` (`#FF5C68`) | 天界符文 怪物获得： 死亡时几率爆炸，造成火焰伤害 死亡时几率爆炸，造成冰霜伤害 死亡时几率爆炸，造成闪电伤害 | Celestial Rune Monsters gain: Chance for a Fire Explosion on Death Chance for a Cold Explosion on Death Chance for a Lightning Explosion on Death | ☠高危尸爆！死亡几率火/冰/电爆炸（打完怪立刻翻滚离尸，且为神圣/魔镜材料） |
| `momentum` | **动能符文** / `Momentum Rune` | `加速` (`#FECE52`) | 动能符文 怪物获得： 移动速度提高 移动速度无法被减缓至基础值以下 | Momentum Rune Monsters gain: Increased Movement Speed Movement Speed Cannot be Slowed below base | ⚠怪加速且无法减速至基础以下（冰缓/时空锁链控场失效） |
| `vision` | **幻象符文** / `Vision Rune` | `反诅` (`#FF7AA0`) | 幻象符文 怪物获得： 反射诅咒 反射感电 反射冰缓 | Vision Rune Monsters gain: Reflect Curses Chance to Reflect Shock Chance to Reflect Chill | ☠高危反诅！反射诅咒+反射感电冰缓（手动诅咒流极易自挂元素要害暴毙；奥杜尔/神圣必用） |
| `tidal` | **潮汐符文** / `Tidal Rune` | `浪潮` (`#62CEFF`) | 潮汐符文 残片获得： 召唤潮汐之力 | Tidal Rune Remnant gains: Conjures Tidal Waves | 遗物引导浪潮（注意走位避浪） |
| `moon` | **暗月符文** / `Moon Rune` | `月光` (`#BCE6FF`) | 暗月符文 残片获得： 召唤月光束 | Moon Rune Remnant gains: Conjures moon beams | 遗物引导映月光束（注意激光扫射） |

### 1.3 符文之语组合机制与全 324 条配方结构 (`expedition2recipes.datc64`)

- **组合机制**：在宏大先祖秘藏 (`Grand Expedition`) 中，引爆带多符文槽位的 **维金残片 (`Verisium Remnant`)** 或按序串接符文激活对应槽位数的 **符文之语 (`Runeword`)**，击败对应强化波次后直接掉落指定通货/传说/合金/20 级技能宝石/追梦暗金！
- **全 324 条配方槽位分布**：**2 槽**: `50` 条、**3 槽**: `81` 条、**4 槽**: `71` 条、**5 槽**: `50` 条、**6 槽**: `34` 条、**7 槽**: `11` 条、**8 槽**: `13` 条、**9 槽**: `8` 条、**10 槽**: `6` 条。
- **冲高槽（7–10 槽）核心前置**：常规挖坟残片极难自然出 8–9 槽，**必须使用 `奥杜尔之传说 (Aldur's Saga)`** 或直接进入 **`天陨荒原 (Moor of Fallen Skies)`**（原生 10 符文残片岛！）才能稳定拼出 7–10 槽天价符文之语！

#### 顶级 7–10 槽追梦符文之语全表（含魔镜、发丝、奥杜尔、克里尔森彩蛋）

| 槽位 | 配方 ID | 目标奖励 | 精确符文组合序列 (`expedition2recipes.datc64`) |
| :---: | :--- | :--- | :--- |
| **10 槽** | `10SlotBait` | **克里尔森海湾钥匙** | 鱼饵(`Bait`) + 鱼饵(`Bait`) + 鱼饵(`Bait`) + 鱼饵(`Bait`) + 鱼饵(`Bait`) + 鱼饵(`Bait`) + 鱼饵(`Bait`) + 鱼饵(`Bait`) + 鱼饵(`Bait`) + 鱼饵(`Bait`) |
| **10 槽** | `10SlotMedvedsBoon1` | **MedvedsBoon** | 激怒(`Rage`) + 经验(`Wisdom`) + 强化(`Power`) + 三相(`Prismatic`) + 激怒(`Rage`) + 燃地(`Gasp`) + 共血(`Life`) + 护盾(`Protective`) + 升稀(`Time`) + 词缀(`Bond`) |
| **10 槽** | `10SlotOlrothsBoon1` | **OlrothsBoon** | 召友(`Oath`) + 经验(`Wisdom`) + 强化(`Power`) + 三相(`Prismatic`) + 冰伤(`Cold`) + 重生(`Rebirth`) + 适应(`Adaptive`) + 护盾(`Protective`) + 升稀(`Time`) + 词缀(`Bond`) |
| **10 槽** | `10SlotOlrothsLegacyRune1` | **OlrothsLegacyRune** | 死爆(`Celestial`) + 经验(`Wisdom`) + 强化(`Power`) + 三相(`Prismatic`) + 火伤(`Fire`) + 合怪(`Death`) + 尖塔(`Earth`) + 护盾(`Protective`) + 升稀(`Time`) + 词缀(`Bond`) |
| **10 槽** | `10SlotUhtredsBoon1` | **UhtredsBoon** | 结界(`Ward`) + 经验(`Wisdom`) + 强化(`Power`) + 三相(`Prismatic`) + 电伤(`Lightning`) + 聚魂(`Soul`) + 能盾(`Arcane`) + 护盾(`Protective`) + 升稀(`Time`) + 词缀(`Bond`) |
| **10 槽** | `10SlotVoranasBoon1` | **VoranasBoon** | 合怪(`Death`) + 经验(`Wisdom`) + 强化(`Power`) + 三相(`Prismatic`) + 剧毒(`Toxic`) + 月光(`Moon`) + 浪潮(`Tidal`) + 护盾(`Protective`) + 升稀(`Time`) + 词缀(`Bond`) |
| **9 槽** | `9SlotDivineOrb10` | **DivineOrb** | 合怪(`Death`) + 聚魂(`Soul`) + 强化(`Power`) + 共血(`Life`) + 反诅(`Vision`) + 死爆(`Celestial`) + 剧毒(`Toxic`) + 三相(`Prismatic`) + 浪潮(`Tidal`) |
| **9 槽** | `9SlotExtremelyRareUnique1` | **罕见传奇物品** | 死爆(`Celestial`) + 经验(`Wisdom`) + 月光(`Moon`) + 强化(`Power`) + 尖塔(`Earth`) + 护盾(`Protective`) + 三相(`Prismatic`) + 重生(`Rebirth`) + 火伤(`Fire`) |
| **9 槽** | `9SlotHinekorasLock1` | **HinekorasLock** | 掉宝(`Opulent`) + 强化(`Power`) + 结界(`Ward`) + 重生(`Rebirth`) + 词缀(`Bond`) + 共血(`Life`) + 升稀(`Time`) + 合怪(`Death`) + 词缀(`Bond`) |
| **9 槽** | `9SlotMirrorofKalandra1` | **MirrorofKalandra** | 强化(`Power`) + 掉宝(`Opulent`) + 升稀(`Time`) + 召友(`Oath`) + 合怪(`Death`) + 聚魂(`Soul`) + 词缀(`Bond`) + 尖塔(`Earth`) + 护甲(`Stone`) |
| **9 槽** | `9SlotOrbofAnnulment3` | **OrbofAnnulment** | 破防(`Cyclonic`) + 能盾(`Arcane`) + 反诅(`Vision`) + 重生(`Rebirth`) + 破防(`Cyclonic`) + 电伤(`Lightning`) + 三相(`Prismatic`) + 触电(`Electrocuting`) + 强化(`Power`) |
| **9 槽** | `9SlotOrbofChance3` | **OrbofChance** | 死爆(`Celestial`) + 掉宝(`Opulent`) + 月光(`Moon`) + 结界(`Ward`) + 尖塔(`Earth`) + 护盾(`Protective`) + 三相(`Prismatic`) + 重生(`Rebirth`) + 火伤(`Fire`) |
| **9 槽** | `9SlotPerfectChaosOrb3` | **PerfectChaosOrb** | 适应(`Adaptive`) + 风柱(`Sky`) + 召友(`Oath`) + 激怒(`Rage`) + 尖塔(`Earth`) + 强化(`Power`) + 风暴(`Tempest`) + 共血(`Life`) + 燃地(`Gasp`) |
| **9 槽** | `9SlotPerfectExaltedOrb3` | **PerfectExaltedOrb** | 适应(`Adaptive`) + 共血(`Life`) + 聚魂(`Soul`) + 护甲(`Stone`) + 词缀(`Bond`) + 召友(`Oath`) + 强化(`Power`) + 合怪(`Death`) + 剧毒(`Toxic`) |
| **8 槽** | `8SlotAldurAlloy1` | **AldurAlloy** | 结界(`Ward`) + 重生(`Rebirth`) + 聚魂(`Soul`) + 破防(`Cyclonic`) + 强化(`Power`) + 电伤(`Lightning`) + 腐血(`Bloodletting`) + 经验(`Wisdom`) |
| **8 槽** | `8SlotAncientAlloy1` | **AncientAlloy** | 结界(`Ward`) + 重生(`Rebirth`) + 升稀(`Time`) + 冰伤(`Cold`) + 强化(`Power`) + 三相(`Prismatic`) + 月光(`Moon`) + 经验(`Wisdom`) |
| **8 槽** | `8SlotCurrencyPerfectFlux1` | **CurrencyPerfectFlux** | 经验(`Wisdom`) + 掉宝(`Opulent`) + 召友(`Oath`) + 共血(`Life`) + 强化(`Power`) + 升稀(`Time`) + 死爆(`Celestial`) + 电伤(`Lightning`) |
| **8 槽** | `8SlotKatlasGloom1` | **KatlasGloom** | 剧毒(`Toxic`) + 词缀(`Bond`) + 合怪(`Death`) + 重生(`Rebirth`) + 强化(`Power`) + 反诅(`Vision`) + 掉宝(`Opulent`) + 死爆(`Celestial`) |
| **8 槽** | `8SlotKolrsHunt1` | **KolrsHunt** | 加速(`Momentum`) + 词缀(`Bond`) + 风柱(`Sky`) + 风暴(`Tempest`) + 强化(`Power`) + 激怒(`Rage`) + 掉宝(`Opulent`) + 月光(`Moon`) |
| **8 槽** | `8SlotMedvedsTending1` | **MedvedsTending** | 尖塔(`Earth`) + 词缀(`Bond`) + 护盾(`Protective`) + 三相(`Prismatic`) + 强化(`Power`) + 共血(`Life`) + 掉宝(`Opulent`) + 适应(`Adaptive`) |
| **8 槽** | `8SlotPerfectOrbofAugmentation3` | **PerfectOrbofAugmentation** | 适应(`Adaptive`) + 升稀(`Time`) + 掉宝(`Opulent`) + 火伤(`Fire`) + 升稀(`Time`) + 反诅(`Vision`) + 腐血(`Bloodletting`) + 重生(`Rebirth`) |
| **8 槽** | `8SlotPerfectOrbofTransmutation3` | **PerfectOrbofTransmutation** | 适应(`Adaptive`) + 合怪(`Death`) + 掉宝(`Opulent`) + 风暴(`Tempest`) + 升稀(`Time`) + 共血(`Life`) + 月光(`Moon`) + 冰伤(`Cold`) |
| **8 槽** | `8SlotPerfectRegalOrb3` | **PerfectRegalOrb** | 风暴(`Tempest`) + 剧毒(`Toxic`) + 聚魂(`Soul`) + 月光(`Moon`) + 适应(`Adaptive`) + 重生(`Rebirth`) + 掉宝(`Opulent`) + 强化(`Power`) |
| **8 槽** | `8SlotSerlesTriumph1` | **SerlesTriumph** | 经验(`Wisdom`) + 加速(`Momentum`) + 护盾(`Protective`) + 月光(`Moon`) + 强化(`Power`) + 召友(`Oath`) + 风柱(`Sky`) + 浪潮(`Tidal`) |
| **8 槽** | `8SlotThrudsMight1` | **ThrudsMight** | 风暴(`Tempest`) + 词缀(`Bond`) + 尖塔(`Earth`) + 合怪(`Death`) + 强化(`Power`) + 结界(`Ward`) + 掉宝(`Opulent`) + 重生(`Rebirth`) |
| **8 槽** | `8SlotUhtredsSidereus1` | **UhtredsSidereus** | 升稀(`Time`) + 词缀(`Bond`) + 月光(`Moon`) + 破防(`Cyclonic`) + 强化(`Power`) + 燃地(`Gasp`) + 掉宝(`Opulent`) + 冰伤(`Cold`) |
| **8 槽** | `8SlotVoranasCarnage1` | **VoranasCarnage** | 激怒(`Rage`) + 词缀(`Bond`) + 冰伤(`Cold`) + 火伤(`Fire`) + 强化(`Power`) + 腐血(`Bloodletting`) + 掉宝(`Opulent`) + 护甲(`Stone`) |
| **7 槽** | `7SlotAldursLogbook1` | **AldursLogbook** | 经验(`Wisdom`) + 反诅(`Vision`) + 共血(`Life`) + 结界(`Ward`) + 强化(`Power`) + 能盾(`Arcane`) + 升稀(`Time`) |
| **7 槽** | `7SlotAstridsCreativity1` | **AstridsCreativity** | 经验(`Wisdom`) + 能盾(`Arcane`) + 升稀(`Time`) + 适应(`Adaptive`) + 强化(`Power`) + 燃地(`Gasp`) + 合怪(`Death`) |
| **7 槽** | `7SlotBetrayalofAldur1` | **BetrayalofAldur** | 聚魂(`Soul`) + 剧毒(`Toxic`) + 词缀(`Bond`) + 合怪(`Death`) + 强化(`Power`) + 经验(`Wisdom`) + 燃地(`Gasp`) |
| **7 槽** | `7SlotBreathofAldur1` | **BreathofAldur** | 聚魂(`Soul`) + 冰伤(`Cold`) + 破防(`Cyclonic`) + 浪潮(`Tidal`) + 强化(`Power`) + 经验(`Wisdom`) + 词缀(`Bond`) |
| **7 槽** | `7SlotCadigansEpiphany1` | **CadigansEpiphany** | 经验(`Wisdom`) + 风柱(`Sky`) + 召友(`Oath`) + 护盾(`Protective`) + 强化(`Power`) + 聚魂(`Soul`) + 腐血(`Bloodletting`) |
| **7 槽** | `7SlotCelestialAlloy1` | **CelestialAlloy** | 尖塔(`Earth`) + 重生(`Rebirth`) + 死爆(`Celestial`) + 适应(`Adaptive`) + 强化(`Power`) + 聚魂(`Soul`) + 破防(`Cyclonic`) |
| **7 槽** | `7SlotChaosOrb10` | **ChaosOrb** | 经验(`Wisdom`) + 反诅(`Vision`) + 重生(`Rebirth`) + 激怒(`Rage`) + 强化(`Power`) + 能盾(`Arcane`) + 适应(`Adaptive`) |
| **7 槽** | `7SlotIreofAldur1` | **IreofAldur** | 聚魂(`Soul`) + 电伤(`Lightning`) + 触电(`Electrocuting`) + 风柱(`Sky`) + 强化(`Power`) + 经验(`Wisdom`) + 死爆(`Celestial`) |
| **7 槽** | `7SlotKalguuranAlloy1` | **KalguuranAlloy** | 风柱(`Sky`) + 重生(`Rebirth`) + 加速(`Momentum`) + 激怒(`Rage`) + 强化(`Power`) + 触电(`Electrocuting`) + 合怪(`Death`) |
| **7 槽** | `7SlotOrbofAnnulment2` | **OrbofAnnulment** | 破防(`Cyclonic`) + 能盾(`Arcane`) + 反诅(`Vision`) + 重生(`Rebirth`) + 破防(`Cyclonic`) + 电伤(`Lightning`) + 强化(`Power`) |
| **7 槽** | `7SlotPassionofAldur1` | **PassionofAldur** | 聚魂(`Soul`) + 火伤(`Fire`) + 激怒(`Rage`) + 共血(`Life`) + 强化(`Power`) + 经验(`Wisdom`) + 尖塔(`Earth`) |

#### 热门 6 槽高价值符文之语精选（神圣石、完美崇高/混沌、20 级未切割宝石、四大先祖传说与合金）

| 配方 ID | 目标奖励 | 精确 6 槽符文组合序列 |
| :--- | :--- | :--- |
| `6SlotBlazingFlux1` | **BlazingFlux** | 火伤(`Fire`) + 尖塔(`Earth`) + 三相(`Prismatic`) + 聚魂(`Soul`) + 激怒(`Rage`) + 重生(`Rebirth`) |
| `6SlotChillingFlux1` | **ChillingFlux** | 冰伤(`Cold`) + 破防(`Cyclonic`) + 三相(`Prismatic`) + 合怪(`Death`) + 浪潮(`Tidal`) + 月光(`Moon`) |
| `6SlotCountessSeskesRuneofArchery1` | **CountessSeskesRuneofArchery** | 升稀(`Time`) + 风暴(`Tempest`) + 风柱(`Sky`) + 经验(`Wisdom`) + 结界(`Ward`) + 召友(`Oath`) |
| `6SlotCracklingFlux1` | **CracklingFlux** | 电伤(`Lightning`) + 死爆(`Celestial`) + 三相(`Prismatic`) + 触电(`Electrocuting`) + 召友(`Oath`) + 风暴(`Tempest`) |
| `6SlotDivineOrb3` | **DivineOrb** | 合怪(`Death`) + 聚魂(`Soul`) + 强化(`Power`) + 共血(`Life`) + 反诅(`Vision`) + 死爆(`Celestial`) |
| `6SlotFarrulsRuneoftheChase1` | **FarrulsRuneoftheChase** | 升稀(`Time`) + 腐血(`Bloodletting`) + 破防(`Cyclonic`) + 经验(`Wisdom`) + 合怪(`Death`) + 召友(`Oath`) |
| `6SlotGreaterChaosOrb3` | **GreaterChaosOrb** | 召友(`Oath`) + 结界(`Ward`) + 激怒(`Rage`) + 燃地(`Gasp`) + 掉宝(`Opulent`) + 升稀(`Time`) |
| `6SlotGreaterExaltedOrb3` | **GreaterExaltedOrb** | 召友(`Oath`) + 能盾(`Arcane`) + 词缀(`Bond`) + 触电(`Electrocuting`) + 掉宝(`Opulent`) + 三相(`Prismatic`) |
| `6SlotGreaterRegalOrb3` | **GreaterRegalOrb** | 召友(`Oath`) + 破防(`Cyclonic`) + 加速(`Momentum`) + 月光(`Moon`) + 掉宝(`Opulent`) + 腐血(`Bloodletting`) |
| `6SlotHedgewitchAssandrasRuneofWisdom1` | **HedgewitchAssandrasRuneofWisdom** | 升稀(`Time`) + 结界(`Ward`) + 能盾(`Arcane`) + 经验(`Wisdom`) + 风柱(`Sky`) + 召友(`Oath`) |
| `6SlotLevel20AnimusExchange1` | **Level20AnimusExchange** | 能盾(`Arcane`) + 三相(`Prismatic`) + 触电(`Electrocuting`) + 结界(`Ward`) + 经验(`Wisdom`) + 召友(`Oath`) |
| `6SlotLevel20AnimusSplinters1` | **Level20AnimusSplinters** | 腐血(`Bloodletting`) + 风柱(`Sky`) + 适应(`Adaptive`) + 激怒(`Rage`) + 聚魂(`Soul`) + 结界(`Ward`) |
| `6SlotLevel20ExplosiveTransmutation1` | **Level20ExplosiveTransmutation** | 燃地(`Gasp`) + 风柱(`Sky`) + 火伤(`Fire`) + 燃地(`Gasp`) + 词缀(`Bond`) + 结界(`Ward`) |
| `6SlotLevel20Flux1` | **Level20Flux** | 加速(`Momentum`) + 尖塔(`Earth`) + 结界(`Ward`) + 护甲(`Stone`) + 能盾(`Arcane`) + 召友(`Oath`) |
| `6SlotLevel20HollowShell1` | **Level20HollowShell** | 能盾(`Arcane`) + 风柱(`Sky`) + 腐血(`Bloodletting`) + 三相(`Prismatic`) + 共血(`Life`) + 结界(`Ward`) |
| `6SlotLevel20Leylines1` | **Level20Leylines** | 能盾(`Arcane`) + 死爆(`Celestial`) + 重生(`Rebirth`) + 结界(`Ward`) + 经验(`Wisdom`) + 共血(`Life`) |
| `6SlotLevel20RainOfBlades` | **Level20RainOfBlades** | 风暴(`Tempest`) + 风柱(`Sky`) + 结界(`Ward`) + 能盾(`Arcane`) + 护甲(`Stone`) + 激怒(`Rage`) |
| `6SlotLevel20RuneWard1` | **Level20RuneWard** | 腐血(`Bloodletting`) + 三相(`Prismatic`) + 重生(`Rebirth`) + 结界(`Ward`) + 经验(`Wisdom`) + 聚魂(`Soul`) |
| `6SlotLevel20TriskelionCascade1` | **Level20TriskelionCascade** | 能盾(`Arcane`) + 死爆(`Celestial`) + 护甲(`Stone`) + 结界(`Ward`) + 经验(`Wisdom`) + 词缀(`Bond`) |
| `6SlotLevel20VerisiumComet1` | **Level20VerisiumComet** | 风暴(`Tempest`) + 死爆(`Celestial`) + 护盾(`Protective`) + 结界(`Ward`) + 经验(`Wisdom`) + 召友(`Oath`) |
| `6SlotLevel20VoltaicBarrier1` | **Level20VoltaicBarrier** | 护盾(`Protective`) + 风柱(`Sky`) + 尖塔(`Earth`) + 护甲(`Stone`) + 合怪(`Death`) + 结界(`Ward`) |
| `6SlotLevel20WardboundMinions1` | **Level20WardboundMinions** | 重生(`Rebirth`) + 风柱(`Sky`) + 剧毒(`Toxic`) + 护盾(`Protective`) + 召友(`Oath`) + 结界(`Ward`) |
| `6SlotMedvedsLogbook1` | **MedvedsLogbook** | 激怒(`Rage`) + 反诅(`Vision`) + 腐血(`Bloodletting`) + 月光(`Moon`) + 升稀(`Time`) + 经验(`Wisdom`) |
| `6SlotOlrothsLogbook1` | **OlrothsLogbook** | 风暴(`Tempest`) + 反诅(`Vision`) + 升稀(`Time`) + 死爆(`Celestial`) + 经验(`Wisdom`) + 强化(`Power`) |
| `6SlotOrbofAnnulment1` | **OrbofAnnulment** | 破防(`Cyclonic`) + 加速(`Momentum`) + 重生(`Rebirth`) + 升稀(`Time`) + 月光(`Moon`) + 反诅(`Vision`) |
| `6SlotOrbofChance2` | **OrbofChance** | 死爆(`Celestial`) + 聚魂(`Soul`) + 腐血(`Bloodletting`) + 激怒(`Rage`) + 风柱(`Sky`) + 风暴(`Tempest`) |
| `6SlotPerfectChaosOrb1` | **PerfectChaosOrb** | 适应(`Adaptive`) + 死爆(`Celestial`) + 召友(`Oath`) + 强化(`Power`) + 掉宝(`Opulent`) + 死爆(`Celestial`) |
| `6SlotPerfectExaltedOrb1` | **PerfectExaltedOrb** | 适应(`Adaptive`) + 共血(`Life`) + 尖塔(`Earth`) + 强化(`Power`) + 掉宝(`Opulent`) + 召友(`Oath`) |
| `6SlotSovereignAlloy1` | **SovereignAlloy** | 适应(`Adaptive`) + 重生(`Rebirth`) + 月光(`Moon`) + 剧毒(`Toxic`) + 强化(`Power`) + 召友(`Oath`) |
| `6SlotUhtredsLogbook1` | **UhtredsLogbook** | 结界(`Ward`) + 反诅(`Vision`) + 护甲(`Stone`) + 能盾(`Arcane`) + 经验(`Wisdom`) + 升稀(`Time`) |
| `6SlotUncutSkillGemLevel201` | **UncutSkillGemLevel** | 加速(`Momentum`) + 火伤(`Fire`) + 合怪(`Death`) + 经验(`Wisdom`) + 护盾(`Protective`) + 聚魂(`Soul`) |
| `6SlotUncutSpiritGemLevel201` | **UncutSpiritGemLevel** | 加速(`Momentum`) + 能盾(`Arcane`) + 聚魂(`Soul`) + 经验(`Wisdom`) + 三相(`Prismatic`) + 召友(`Oath`) |
| `6SlotVoidFlux1` | **VoidFlux** | 剧毒(`Toxic`) + 升稀(`Time`) + 适应(`Adaptive`) + 聚魂(`Soul`) + 强化(`Power`) + 合怪(`Death`) |
| `6SlotVoranasLogbook1` | **VoranasLogbook** | 月光(`Moon`) + 反诅(`Vision`) + 词缀(`Bond`) + 升稀(`Time`) + 经验(`Wisdom`) + 剧毒(`Toxic`) |

## 二、航海全 20 条海洋传闻 (`Ocean Rumors`)、岛屿类型与奥杜尔之传说 (`Aldur's Saga`) 叠加强化规则

### 2.1 全 20 条海洋传闻精确对照表 (`EndgameMaps.datc64 col[25]`)

在齐格拉特营地东南海域（从 `Ruins of Kingsmarch` 出发），消耗 **先祖秘藏日志 (`Expedition Logbook`)** 揭示一片海域前，界面会展示最多 **3 条海洋传闻 (`Island Rumours`)**。全游戏共 **20 个海洋岛屿节点**：**11 座宏大先祖秘藏挖坟岛**（吃奥杜尔之传说强化）、**4 座先祖首领岛**（不吃奥杜尔，占岛位）、**5 座传奇/商人/城塞岛**。

#### A. 11 座宏大先祖秘藏挖坟岛 (`Grand Expedition` — 享受奥杜尔之传说强化)（11 个）

| 原版传闻 (简中 / 繁中 / EN) | 岛屿名 (简中 / 繁中 / EN) | `WorldAreas.Id` | 核心机制与实战价值 |
| :--- | :--- | :--- | :--- |
| **有点可疑……** / 有點可疑…… / `Somethin' fishy...` | **贫瘠环礁** / 貧瘠環礁 / `Barren Atoll` | `ExpeditionLogBook_Atoll` | 埋藏大量 **保险箱 (`Buried Strongboxes`)**、高额金币箱与埃佐麦符文残片 |
| **没东西喝……** / 沒東西可喝…… / `Nothin' to drink...` | **死水盆地** / 靜滯盆地 / `Stagnant Basin` | `ExpeditionLogBook_Basin` | 含 **油井 (`Oil Derricks`)**，引爆触发超大范围连环爆炸，极速圈爆海量残片与宝箱 |
| **未知的废墟……** / 未知的遺跡…… / `Unknown ruins...` | **掘尸遗迹** / 廢棄挖掘場 / `Exhumed Ruins` | `ExpeditionLogBook_Digsite` | 内含 **先驱高塔 (`Precursor Tower`)**，激活后如同消耗日志一样免费揭示周边海域（**⚠️激活时会消耗背包里已开启的传说预兆！**） |
| **至少很干燥……** / 至少很乾燥…… / `It's dry at least...` | **脱落沟壑** / 滑塌溪谷 / `Sloughed Gully` | `ExpeditionLogBook_Gully` | 多处 **伐木工储物箱 (`Woodman's Locker`)** 与休眠掘虫（1.0.0 已移除休眠掘虫碰撞体积，不再卡路） |
| **坠落的星辰……** / 殞落群星…… / `Fallen stars...` | **天陨荒原** / 殞空荒原 / `Moor of Fallen Skies` | `ExpeditionLogBook_Heath` | ★T0 必冲！原生含 **10 槽维金残片**，全游戏拼 9–10 槽追梦符文之语与冲奥杜尔之传说的核心主战场 |
| **无尽的悬崖……** / 無盡懸崖…… / `Endless cliffs...` | **乱石半岛** / 崎嶇半島 / `Craggy Peninsula` | `ExpeditionLogBook_Peninsula` | 高频刷出 **盗贼流亡者 (`Rogue Exiles`)** 与高稀有度装备掉落 |
| **温暖但危险……** / 溫暖但危險…… / `Warm but risky...` | **牧野荒原** / 闊牧遼原 / `Grazed Prairie` | `ExpeditionLogBook_Prairie` | 大量 **阿兹莫里鬼灵 (`Azmerian Wisps`)** 附身强化怪物与产出 |
| **荒凉而可怕……** / 荒涼又糟糕…… / `Bleak and awful...` | **褪色浅滩** / 白化淺灘 / `Bleached Shoals` | `ExpeditionLogBook_Reef` | 高频产出大量 **金币 (`Gold` / 蛤蜊宝箱)**，适合补强 1.0 征服者招兵与市集金币缺口 |
| **肆意奔走的野性……** / 野性自由遊蕩…… / `Wild roaming free...` | **笼葱海岛** / 蓊鬱群島 / `Lush Isle` | `ExpeditionLogBook_Tropical` | 含 **聚合腐化 (`Coalesced Corruption`) / 卡鲁雕塑**，提供极高经验加成与特殊残片 |
| **寒冷如冰……** / 冷如寒冰…… / `Cold as ice...` | **凛风悬崖** / 寒風峭壁 / `Frigid Bluffs` | `ExpeditionLogBook_Tundra` | 含 **瓦尔遗物 (`Vaal Remnants`)**，对引爆链内怪物附加经典远征增益与丰厚奖励 |
| **亚硫酸！** / 硫酸！ / `Sulphite!` | **焦灼小岛** / 焦灼孤島 / `Scorched Cay` | `ExpeditionLogBook_Wastes` | 埋藏 **亚硫酸矿脉 (`Sulphite`)**，可释放隐藏 Boss 吞噬已掘出的亚硫酸矿脉获得高阶奖励 |

#### B. 4 座先祖首领岛 (`Ancestor Boss Islands` — 不吃奥杜尔，占岛位)（4 个）

| 原版传闻 (简中 / 繁中 / EN) | 岛屿名 (简中 / 繁中 / EN) | `WorldAreas.Id` | 核心机制与实战价值 |
| :--- | :--- | :--- | :--- |
| **循环的尽头……** / 圓環的終點…… / `End of the circle...` | **蔓生丛林** / 蔓延叢林 / `Sprawling Jungle` | `ExpeditionSubArea_MedvedBoss` | ☠先祖首领：**堕落先知·梅德维德 (`Medved`)**（0抗+60%护甲；+6 点先祖异界天赋） |
| **最后一个倒下……** / 最後倒下者…… / `The last to fall...` | **恸哭悬崖** / 哀泣崖壁 / `Mournful Cliffside` | `ExpeditionSubArea_VoranaBoss` | ☠先祖首领：**最后生还·沃拉娜 (`Vorana`)**（轻度冰抗+50%护甲+40%闪避；+6 点先祖异界天赋） |
| **吞星者……** / 飲星者…… / `Stardrinker...` | **静谧神庙** / 隱密神廟 / `Secluded Temple` | `ExpeditionSubArea_UhtredBoss` | ☠先祖首领：**饮星者·乌崔德 (`Uhtred`)**（轻度冰抗+50%护甲+15%ES；+6 点先祖异界天赋） |
| **陨落的源头……** / 墮落的起源…… / `Origin of the fall...` | **无名之岛** / 幽隱島嶼 / `Obscure Island` | `ExpeditionSubArea_OlrothBoss` | ☠先祖首领：**陨落之源·欧罗什 (`Olroth`)**（轻度冰抗+80%护甲；击败后可获 6 点先祖异界天赋并推进异变体前置） |

#### C. 5 座传奇 / 商人 / 异象城塞岛 (`Unique / Merchant / Citadel`)（5 个）

| 原版传闻 (简中 / 繁中 / EN) | 岛屿名 (简中 / 繁中 / EN) | `WorldAreas.Id` | 核心机制与实战价值 |
| :--- | :--- | :--- | :--- |
| **所有闪闪发光之物……** / 閃光的未必是金…… / `All that glitters...` | **颠沛领域** / 漂流者之所 / `Castaway` | `MapUniqueCastaway` | ✦传奇金币图：海量金币掉落，极速回血金币库 |
| **近乎天堂。** / 近乎天堂。 / `Almost paradise.` | **纯净乐园** / 純淨樂園 / `Untainted Paradise` | `MapUniqueUntaintedParadise` | ✦传奇经验图：无掉落但提供超高经验倍率，冲 95–100 级绝佳圣地 |
| **一个好人……** / 好人一個…… / `A good fellow...` | **顿悟时刻** / 禪意時刻 / `Moment of Zen` | `MapUniqueMerchant03_Raft` | ✦免费暗金商人岛：无战斗，游商直接免费赠送自选暗金装备 |
| **倒映的水面……** / 映照水域…… / `Reflective waters...` | **千裂泽** / 破裂迷湖 / `The Fractured Lake` | `MapUniqueLake` | ✦传奇镜湖图：千裂泽，魔镜/复制主题传奇机制图 |
| **疯狂的酋长……** / 瘋狂酋長…… / `Crazed Chieftain...` | **青玉群岛** / 翠玉群島 / `The Jade Isles` | `MapUberBoss_JadeCitadel` | ☠异象首领图：**天选者马诺基 (`Manoki, the Chosen`)**；**1.0.0 起死亡不可重试（可失败）**！ |

### 2.2 五大航海传说预兆 (`Sagas`) 与奥杜尔之传说 (`Aldur's Saga`) 叠加强化法则

| 传说预兆 (中 / 英) | `Metadata ID` | 官方精确机制 |
| :--- | :--- | :--- |
| **奥杜尔之传说** (`Aldur's Saga`) | `Metadata/Items/Expedition/Expedition2LogbookSpecial` | 当此物品在你的物品栏中激活时， 你的下一本日志会为已揭示的宏大先祖秘藏区域添加特殊词缀。（EN: While this item is active in your inventory your next Logbook adds special modifiers to revealed Grand Expedition areas） |
| **梅德维德之传说** (`Medved's Saga`) | `Metadata/Items/Expedition/Expedition2LogbookMedved` | 当此物品在你的物品栏中激活时， 你的下一本日志可确保在已揭示的地貌中遇到梅德韦德。（EN: While this item is active in your inventory your next Logbook guarantees a Medved encounter in the revealed Biome） |
| **沃拉娜之传说** (`Vorana's Saga`) | `Metadata/Items/Expedition/Expedition2LogbookVorana` | 当此物品在你的物品栏中激活时， 你的下一本日志可确保在已揭示的地貌中遇到沃拉娜。（EN: While this item is active in your inventory your next Logbook guarantees a Vorana encounter in the revealed Biome） |
| **乌崔德之传说** (`Uhtred's Saga`) | `Metadata/Items/Expedition/Expedition2LogbookUhtred` | 当此物品在你的物品栏中激活时， 你的下一本日志可确保在已揭示的地貌中遇到乌崔德。（EN: While this item is active in your inventory your next Logbook guarantees an Uhtred encounter in the revealed Biome） |
| **欧罗什之传说** (`Olroth's Saga`) | `Metadata/Items/Expedition/Expedition2LogbookOlroth` | 当此物品在你的物品栏中激活时， 你的下一本日志可确保在已揭示的地貌中遇到欧罗什。（EN: While this item is active in your inventory your next Logbook guarantees an Olroth encounter in the revealed Biome） |

- **奥杜尔之传说 (`Aldur's Saga`) 精确 4 大 Stat ID 与 8 档随机强化池（核验自 `stat_descriptions.csd` + `poe2wiki`）**：
  - `map_expedition2_remnants_have_at_least_x_slots`：**所有维金残片至少拥有 {0} 个符文栏位**（EN: `All Verisium Remnants have at least {0} Rune slots`）
  - `map_logbook_has_at_least_1_expedition2_remnant_with_at_least_x_slots`：**+1 至少拥有 {0} 个符文栏位的维金残片**（EN: `+1 Verisium Remnant with at least {0} Rune slots`）
  - `map_logbook_has_at_least_1_expedition2_remnant_with_a_power_rune`：**区域内的一个维金残片会包含一个威能符文**（EN: `A Verisium Remnant in Area will contain a Power Rune`）
  - `map_expedition2_remnant_generation_has_x_lucky_rolls`：**1: 区域内的维金残片为幸运; 区域内的维金残片额外选取 {0} 次，保留最稀有的结果**（EN: `1: Verisium Remnants in Area are Lucky; Verisium Remnants in Area are rolled {0} times, keeping the rarest outcome`）
  - **8 档概率池**（槽位越高越稀有）：全残片保底 `5 / 6 / 7 / 8` 槽（4 档）；区域内至少 1 处残片保底 `7 / 8 / 9` 槽（3 档）；至少 1 处残片必带 `力量符文 (Power Rune)`；残片生成额外重骰 1 次并保留最稀有结果（**幸运双骰 `Lucky Roll`**）。
- **四大必记实战规则**：
  1. **日志不内循环**：宏大先祖秘藏 (`Grand Expedition`) **内部不会掉落先祖日志**，日志只能由普通异界图中的卡古兰先祖秘藏遭遇产出。
  2. **偷看隐藏传闻顺序技巧**：海域最多同时显示 3 条传闻，若某海域实际含超过 3 条传闻，**在背包中右键切换激活/关闭传说预兆 (`Saga`) 会刷新当前显示的 3 条传闻排序**（不改变真实池子，但可帮你偷看其余岛屿类型再决定是否开海！）。
  3. **⚠️ 掘尸遗迹 (`Exhumed Ruins`) 血亏防坑**：在 `掘尸遗迹` 内激活先驱高塔免费揭示周边海域时，**会同步消耗背包中处于激活状态的传说预兆 (`Aldur's / Boss Sagas`)**！进 `掘尸遗迹` 前务必确认背包里没有误开高价 `Aldur's Saga`。
  4. **单次单传说生效逻辑**：在背包右键激活传说后，下次消耗日志揭示海域（或激活掘尸遗迹高塔）即刻消耗生效，切勿在仅有 Boss 岛/传奇岛的海域盲目激活奥杜尔之传说。

## 三、全 8 大先驱碑牌 (`Precursor Tablets`)、9 块传奇碑牌与 1.0 活跃 86+ 词缀池全典

### 3.1 八大先驱碑牌底层规则、剩余次数与槽位机制

- **与高塔彻底解耦**：自 0.3.1 起碑牌与引路石一同**直接插入地图仪**生效；标准普通/魔法/稀有碑牌拥有 **`10` 次使用次数**，传奇碑牌为 **`5` 次**（部分一次性特殊传奇为 `1` 次）；使用锻造台 3 合 1 会将旧版高次数碑牌统一重置为 `10 / 5` 次。
- **地图仪槽位解锁公式**：引路石显式词缀 **`1–2` 条 → 开 1 槽**；**`3–5` 条 → 开 2 槽**；**`6+` 条 → 开 3 槽**；点出异界天赋 **`工业改良 (Industrial Improvements)`** 后，在 **城市地貌 (`City Maps`)** 中可解锁 **第 `4` 个碑牌槽位**！
- **同类型叠层与百搭锁池规则**：支持插入 **3 块完全同类型碑牌**（暴力放大该机制出现次数或怪物密度）；填满所有槽位可阻断其他随机机制生成——**但「能量辐照石板 (`Irradiated`)」与「霸主石板 (`Overseer`)」被视为百搭空位 (`Wild Card`)，不会锁死其他随机机制！**
- **4 词缀稀有碑牌与腐化规则**：碑牌默认最高魔法（2 词）且不可直接点富豪；需解锁异界天赋 **`逆向转录 (Reverse Transcription)`** 与 **`局部翻译 (Partial Translation)`**（及终局 5 杀神性仲裁官）解锁**升级稀有与词缀上限 `+1/+1`（满配 `4` 词缀毕业碑牌！）**。碑牌**不可用瓦尔宝珠腐化**，必须使用 **`远古灌注器 (Ancient Infuser)`** 腐化！
- **剩余次数估值乘数 (`tablet_engine.py`)**：以 `10` 次为 `1.0×` 基准，残次数线性折价（最低 `0.45×`），经远古灌注器扩充至 `15–20` 次的满词碑牌溢价高达 `1.55×`。

| 碑牌类型 (中 / 英) | `Metadata ID` | 基准底价权重 (`base_ex`) | 核心追梦词缀方向 | 1.0 打造与出货建议 |
| :--- | :--- | :---: | :--- | :--- |
| **裂隙石板** (`Breach Tablet`) | `Metadata/Items/TowerAugment/BreachAugment` | `20.0` E | 额外裂隙几率(×1.35)、孕育赠礼数量(×1.45)、虫巢之血数量(×1.25)、裂隙怪物密度(×1.05) | 裂隙石板 T0 目标：【物品数量% (Quant)】+【孕育赠礼% / 虫巢之血% / 额外裂隙几率% / 裂隙怪群密度%】+【稀有怪数量%】。剩余次数 ≥10 才值得洗，双金词建议 Ctrl+D 实盘核价！ |
| **驱灵仪式石板** (`Ritual Tablet`) | `Metadata/Items/TowerAugment/RitualAugment` | `28.0` E | 预兆出现几率(×1.55)、重骰次数翻倍(×2.2)、免费/减费重骰(×1.25)、额外驱灵祭坛(×1.4) | 仪式石板 T0 目标：【预兆出现几率%】+【重骰次数翻倍 / 免费重骰】+【物品数量% / 延时减费】。双机制词价值极高，务必 Ctrl+D 实盘核价！ |
| **惊悸迷雾石板** (`Delirium Tablet`) | `Metadata/Items/TowerAugment/DeliriumAugment` | `35.0` E | 破溃之镜碎片(×1.4)、迷雾永不消散(×2.0)、拟像裂片数量(×1.15)、亢奋度/奖励进度(×1.0) | 惊悸石板 1.0 底价极高，主打【物品数量%】+【破溃之镜碎片% / 迷雾永不消散 / 拟像裂片%】，高价牌务必 Ctrl+D 实盘核价！ |
| **先祖秘藏石板** (`Expedition Tablet`) | `Metadata/Items/TowerAugment/ExpeditionAugment` | `10.0` E | 探险日志掉率(×1.4)、符文怪物复制/数量(×1.25)、维金残片/哨兵(×1.1)、先祖神器数量(×0.95) | 先祖石板 T0 目标：【探险日志掉率%】+【符文怪物复制/数量%】+【物品数量%】，日志单本高价，双核心极易卖出高价。 |
| **霸主石板** (`Overseer Tablet`) | `Metadata/Items/TowerAugment/MapBossAugment` | `12.0` E | 首领物品数量(×1.45)、首领物品稀有度(×1.05)、首领掉落引路石(×0.9)、首领阿兹莫里/词缀(×1.1) | 霸主石板专攻首领速刷与高阶引路石续航，核心词：【首领物品数量%】+【全局物品数量%】+【稀有怪%】，高次数满词极值钱！ |
| **深渊石板** (`Abyss Tablet`) | `Metadata/Items/TowerAugment/AbyssAugment` | `28.0` E | 深渊巨坑双倍奖励(×2.2)、渎灵通货掉率(×1.5)、深渊侵占/额外深渊(×1.65)、绝望深渊/深渊首领(×1.35) | 深渊石板 1.0 底价高企，T0 目标：【深渊巨坑双倍奖励】+【渎灵通货掉率%】+【物品数量% / 额外深渊】，高价牌务必 Ctrl+D 实盘核价！ |
| **神庙石板** (`Temple Tablet`) | `Metadata/Items/TowerAugment/IncursionAugment` | `12.0` E | 瓦尔灯塔怪群/召唤(×1.25)、瓦尔灯塔水晶/宝箱/传奇(×1.2)、神庙/瓦尔收益(×1.0) | 神庙石板配【物品数量% + 瓦尔灯塔怪群/宝箱 + 稀有怪物%】收益最佳，单废词建议 3 合 1 重铸台洗新牌。 |
| **能量辐照石板** (`Irradiated Tablet`) | `Metadata/Items/TowerAugment/GenericAugment` | `22.0` E | 区域等级+1 / 光耀(×1.45)、神龛/保险箱/精华(×1.0) | 能量辐照石板（通用先驱碑牌）用来给全图+1 区域等级（刷 82 物等底材必备）并叠【物品数量% + 稀有怪%】，单出 T1 数量建议 Ctrl+D 实盘核价！ |

### 3.2 全 9 块传奇先驱碑牌 (`Unique Precursor Tablets`) 总表

| 传奇碑牌名 | 基底碑牌 | 精确词缀与核心用途 |
| :--- | :---: | :--- |
| **Clear Skies** | `Delirium Tablet` | Adds a Mirror of Delirium] to a Map ；5 uses remaining[Delirium] Fog in your Maps never dissipates；Delirium] in Map increases (-10-10)% faster with distance from the mirror |
| **Cruel Hegemony** | `Overseer Tablet` | Empowers] the [Map Boss] of a Map ；5 uses remaining[Map Boss]es have 1 additional Modifier] |
| **Freedom of Faith** | `Ritual Tablet` | Adds Ritual Altars] to a Map ；5 uses remainingFavours at Ritual Altars] in Area costs (10-15)% increased Tribute；Can Reroll Favours at Ritual Altars] in your Maps twice as many times |
| **Mastered Domain** | `Irradiated Tablet` | Adds [Irradiated] to a Map ；1 use remainingArea counts as BiomeArea also counts as a Desert] AreaArea also counts as a Forest] AreaArea also counts as a Grass] AreaArea also counts as a Mountain] AreaArea also counts as a Swamp] AreaArea also counts as a Water] Area |
| **Season of the Hunt** | `Overseer Tablet` | Empowers] the [Map Boss] of a Map ；5 uses remaining[Map Boss]es are Hunted by [Azmeri Spirit]s |
| **The Grand Project** | `Irradiated Tablet` | Adds [Irradiated] to a Map ；1 use remainingCan only be applied to Precursor Tower Maps]；Completing the Tower makes all nearby Maps accessible |
| **Unforeseen Consequences** | `Abyss Tablet` | Adds [Abyss]es to a Map ；1 use remainingMap contains (14-18) additional [Abyss]es；Map is overrun by the [Abyss]al |
| **Visions of Paradise** | `Irradiated Tablet` | Adds [Irradiated] to a Map ；1 use remainingIf Map was not previously [Irradiated], completing Map adds Irradiation] instead |
| **Wraeclast Besieged** | `Breach Tablet` | Adds an Otherworldy Breach] to a Map ；5 uses remainingUnstable [Breach]es in Map take 120 additional seconds to collapse after timer is filled；[Breach]es in Map have (-20-10)% increased Monster density |

### 3.3 PoE2 1.0 全活跃碑牌词缀池 (`tablet_stat_descriptions.csd` + T0/T1/T2 估值与 8 大满 Roll 阈值)

下表收录全部经 PoE2 1.0 客户端 `tablet_stat_descriptions.csd` 与 `price_patch_engine.py` 逐条校准的 **T0 神词 (`24` 条)**、**T1 核心 (`34` 条)**、**T2 溢价 (`20` 条)** 及 **其余 `tablet_stat_descriptions.csd` 活跃机制词缀 (`41` 条)**（共覆盖全部 86+ 活跃 1.0 碑牌词缀）。基准估价 `lo–hi` 按 `1D = 180E` 归一化标定。

#### T0 耀金神词（24 条 — 满 Roll 单词即值神圣！）

| Stat ID | 分级短标 | 参考区间 (`@180E/D`) | 满 Roll 耀金分界 | 简中官方词缀模板 | 英文官方词缀模板 |
| :--- | :---: | :---: | :---: | :--- | :--- |
| `map_item_drop_quantity_+%` | **T0神词·数量** | `120–480 E` | — | 1／#: 地图内获取物品的数量提高 {0}% / #／-1: 地图内获取物品的数量降低 {0}% | 1／#: {0}% increased Quantity of Items found in Map / #／-1: {0}% reduced Quantity of Items found in Map |
| `map_monster_potency_+%` | **T0神词·效能** | `85–320 E` | `14|#`→T0满效能 / `1|13`→T1效能 | 1／#: 怪物的效能提高 {0}% / #／-1: 怪物的效能提高 {0}% | 1／#: Monsters have {0}% increased Effectiveness / #／-1: Monsters have {0}% increased Effectiveness |
| `map_number_of_rare_packs_+%` | **T0神词·稀有怪** | `90–340 E` | `32|#`→T0满稀有怪 / `#|31`→T1稀有怪 | 地图内稀有怪物数量提高 {0}% | Map has {0}% increased number of Rare Monsters |
| `map_ritual_omen_chance_+%` | **T0神词·预兆** | `160–540 E` | `60|#`→T0满预兆 / `1|59`→T0预兆 | 1／#: 地图内驱灵恩典为预兆的几率提高 {0}% / #／-1: 地图内的驱灵恩典为预兆的几率降低 {0}% | 1／#: Ritual Favours in Map have {0}% increased chance to be Omens / #／-1: Ritual Favours in Map have {0}% reduced chance |
| `map_ritual_additional_reward_rerolls` | **T0神词·多刷** | `130–380 E` | — | 1: 地图内的驱灵祭坛可以额外重置恩典一次 / 2／#: 地图内的驱灵祭坛可以额外重置恩典 {0} 次 | 1: Ritual Altars in Map allow rerolling Favours an additional time / 2／#: Ritual Altars in Map allow rerolling Favours { |
| `map_ritual_rewards_reroll_cost_+%_final` | **T0神词·减重骰** | `95–280 E` | — | 1／#: 地图内在驱灵祭坛重置恩典消耗的贡品提高 {0}% / #／-1: 地图内在驱灵祭坛重置恩典消耗的贡品降低 {0}% | 1／#: Rerolling Favours at Ritual Altars in Map costs {0}% increased Tribute / #／-1: Rerolling Favours at Ritual Altars i |
| `map_ritual_offered_rewards_from_rerolls_have_permyriad_chance_to_cost_no_tribute` | **T0神词·免费刷** | `95–300 E` | — | 1／#: 地图内在驱灵祭坛重置恩典有 {0}% 几率不消耗贡品 | 1／#: Favours Rerolled at Ritual Altars in Map have {0}% chance to cost no Tribute |
| `map_breach_wombgift_quantity_+%` | **T0神词·胎赠** | `100–340 E` | `50|#`→T0满胎赠 / `1|49`→T0胎赠 | 1／#: 地图中孕育赠礼的掉落数量提高 {0}% / #／-1: 地图中孕育赠礼的掉落数量降低 {0}% | 1／#: {0}% increased Quantity of Wombgifts found in Map / #／-1: {0}% reduced Quantity of Wombgifts found in Map |
| `map_breach_wombgift_additional_item_level_chance_%` | **T0神词·赠礼+级** | `80–260 E` | — | 地图中掉落的孕育赠礼有 {0}% 的几率高一级 | Wombgifts have {0}% chance to drop one Level higher in Map |
| `map_chance_for_breaches_to_contain_boss_+%` | **T0神词·裂隙王** | `85–260 E` | — | 地图中的不稳定裂隙包含薛斯的元帅弗伦的几率提高 {0}% | Unstable Breaches in Map have {0}% increased chance to contain Vruun, Marshal of Xesht |
| `map_breach_%_chance_for_3_additional_breach` | **T0神词·3裂隙** | `120–380 E` | — | 1／99: 地图有 {0}% 的几率包含三个额外的裂隙 / 100／#: 地图包含三个额外的裂隙 | 1／99: Map has {0}% chance to contain three additional Breaches / 100／#: Map contains three additional Breaches |
| `map_breach_%_chance_for_1_additional_breach` | **T0神词·+裂隙** | `85–240 E` | — | 1／99: 地图有 {0}% 的几率包含一个额外的裂隙 / 100／#: 地图包含一个额外的裂隙 | 1／99: Map has {0}% chance to contain an additional Breach / 100／#: Map contains an additional Breach |
| `expedition_monsters_logbook_chance_+%` | **T0神词·日志** | `105–320 E` | `22|#`→T0满日志 / `1|21`→T0日志 | 1／#: 地图内的符文怪物掉落的先祖秘藏日志数量提高 {0}% / #／-1: 地图内的符文怪物掉落的先祖秘藏日志数量降低 {0}% | 1／#: {0}% increased Quantity of Expedition Logbooks dropped by Runic Monsters in Map / #／-1: {0}% reduced Quantity of Ex |
| `map_expedition_twinned_elites_surpassing_chance_%` | **T0神词·双符文** | `95–290 E` | — | 1／#: 地图内的先祖秘藏有 +{0}% 的溢出几率复制符文怪物 | 1／#: Expeditions have +{0}% Surpassing chance to Duplicate Runic Monsters in Map |
| `map_expedition_twinned_elites` | **T0神词·双符文** | `95–280 E` | — | 1／#: 你地图中的符文怪物被复制 | 1／#: Runic Monsters in your Maps are Duplicated |
| `map_chance_for_4_additional_abysses_%` | **T0神词·4深渊** | `110–340 E` | — | 1／99: 地图有 {0}% 的几率额外包含四个深渊 / 100／#: 地图额外包含四个深渊 | 1／99: Map has {0}% chance to contain four additional Abysses / 100／#: Map contains four additional Abysses |
| `map_abyss_overrun_extra_pits` | **T0神词·+深渊** | `80–220 E` | — | 1: 地图额外包含一个深渊 / 2／#: 地图额外包含 {0} 个深渊 | 1: Map contains an additional Abyss / 2／#: Map contains {0} additional Abysses |
| `map_num_extra_abysses` | **T0神词·+深渊** | `80–220 E` | — | 1: 地图额外包含一个深渊 / 2／#: 地图额外包含 {0} 个深渊 | 1: Map contains an additional Abyss / 2／#: Map contains {0} additional Abysses |
| `map_abyss_no_reward_chance_+%` | **T0神词·双倍奖** | `95–280 E` | — | -50: 地图中的深渊巨坑有双倍几率有奖励 / -100: 地图中的深渊巨坑必定有奖励 | -50: Abyss Pits in Map are twice as likely to have Rewards / -100: Abyss Pits in Map always have Rewards |
| `map_abyss_ticket_chance_+%` | **T0神词·亵渎币** | `95–290 E` | — | 1／#: 地图中的深渊掉落渎灵通货的几率提高 {0}% / #／-1: 地图中的深渊掉落渎灵通货的几率降低 {0}% | 1／#: {0}% increased chance for Desecrated Currency from Abysses in Map / #／-1: {0}% reduced chance for Desecrated Curren |
| `map_boss_dropped_item_quantity_+%` | **T0神词·王数量** | `110–340 E` | `18|#`→T0满王数量 / `1|17`→T0王数量 | 1／#: 地图首领掉落的物品数量提高 {0}% / #／-1: 地图首领掉落的物品数量降低 {0}% | 1／#: {0}% increased Quantity of Items dropped by Map Bosses / #／-1: {0}% reduced Quantity of Items dropped by Map Bosses |
| `map_delirium_splinter_stack_size_+%` | **T0神词·拟像片** | `85–260 E` | — | 1／#: 地图内的梦魇拟像裂片堆叠数量提高 {0}% / #／-1: 地图内的梦魇拟像裂片堆叠数量降低 {0}% | 1／#: {0}% increased Stack size of Simulacrum Splinters found in Map / #／-1: {0}% reduced Stack size of Simulacrum Splint |
| `map_delirium_special_event_all_chance_+%` | **T0神词·破溃镜** | `80–240 E` | — | 1／#: 地图中的惊悸迷雾生成的破溃之镜碎片提高 {0}% / #／-1: 地图中的惊悸迷雾生成的破溃之镜碎片降低 {0}% | 1／#: Delirium Fog in Map spawns {0}% increased Mirror Shards / #／-1: Delirium Fog in Map spawns {0}% reduced Mirror Shar |
| `map_incursion_token_chance_+%` | **T0神词·水晶** | `85–260 E` | — | 有 {0}% 的几率从地图中的瓦尔灯塔获得一个额外的水晶 | {0}% chance to gain an additional Crystal from Vaal Beacons in Map |

#### T1 亮紫核心词（34 条 — 双金/三金协同主力）

| Stat ID | 分级短标 | 参考区间 (`@180E/D`) | 满 Roll 耀金分界 | 简中官方词缀模板 | 英文官方词缀模板 |
| :--- | :---: | :---: | :---: | :--- | :--- |
| `map_pack_size_+%` | **T1核心·怪群** | `26–85 E` | `7|#`→T0满怪群 / `1|6`→T1怪群 | 1／#: 地图内怪物群规模提高 {0}% / 地图内怪物群规模降低 {0}% | 1／#: {0}% increased Pack Size in Map / {0}% reduced Pack Size in Map |
| `map_number_of_magic_and_rare_packs_+%_and_rare_monster_modifiers_chance_%` | **T1核心·怪稀有** | `28–90 E` | — | 地图上的怪物稀有度提高 {0}% | Map has {0}% increased Monster Rarity |
| `map_item_drop_rarity_+%` | **T1核心·稀有度** | `24–80 E` | `11|#`→T0满稀有度 / `1|10`→T1稀有度 | 1／#: 地图内获取物品的稀有度提高 {0}% / #／-1: 地图内获取物品的稀有度降低 {0}% | 1／#: {0}% increased Rarity of Items found in Map / #／-1: {0}% reduced Rarity of Items found in Map |
| `map_breach_monster_quantity_+%` | **T1核心·裂隙群** | `28–95 E` | — | 1／#: 地图裂隙中的怪物群落规模提高 {0}% / #／-1: 地图裂隙中的怪物群落规模降低 {0}% | 1／#: Breaches in Map have {0}% increased Pack Size / #／-1: Breaches in Map have {0}% reduced Pack Size |
| `map_breach_rare_monster_potency_+%` | **T1核心·裂隙效** | `25–85 E` | — | 1／#: 地图中稀有裂隙怪物的效能提高 {0}% / #／-1: 地图中稀有裂隙怪物的效能降低 {0}% | 1／#: {0}% increased Effectiveness of Rare Breach Monsters in Map / #／-1: {0}% reduced Effectiveness of Rare Breach Monst |
| `map_breach_hiveblood_quantity_+%` | **T1核心·巢血** | `22–75 E` | — | 1／#: 地图中虫巢之血的掉落数量提高 {0}% / #／-1: 地图中虫巢之血的掉落数量降低 {0}% | 1／#: {0}% increased Quantity of Hiveblood found in Map / #／-1: {0}% reduced Quantity of Hiveblood found in Map |
| `map_unstable_breach_enrage_x_additional_rare_monsters` | **T1核心·裂隙稀** | `24–80 E` | — | 1: 地图中的不稳定裂隙在稳定时会生成一个额外的稀有怪物 / 地图中的不稳定裂隙在稳定时会生成 {0} 个额外的稀有怪物 | 1: Unstable Breaches in Map spawn an additional Rare Monster when Stabilised / Unstable Breaches in Map spawn {0} additi |
| `map_breach_monster_splinter_quantity_+%` | **T1核心·裂隙片** | `24–85 E` | — | 1／#: 地图内裂隙怪物掉落的裂隙碎片数量提高 {0}% / #／-1: 地图内裂隙怪物掉落的裂隙碎片数量降低 {0}% | 1／#: {0}% increased Quantity of Breach Splinters dropped by Breach Monsters in Map / #／-1: {0}% reduced Quantity of Brea |
| `map_ritual_defer_reward_tribute_cost_+%` | **T1核心·减延后** | `25–85 E` | — | 1／#: 地图内在驱灵祭坛延时恩典消耗的贡品提高 {0}% / #／-1: 地图内在驱灵祭坛延时恩典消耗的贡品降低 {0}% | 1／#: Deferring Favours at Ritual Altars in Map costs {0}% increased Tribute / #／-1: Deferring Favours at Ritual Altars i |
| `map_ritual_offered_rewards_amount_+%` | **T1核心·多恩典** | `26–90 E` | — | 1／#: 区域内的驱灵祭坛提供的恩典数量提高 {0}% / #／-1: 区域内的驱灵祭坛提供的恩典数量降低 {0}% | 1／#: Ritual Altars in Area offer {0}% increased number of Favours / #／-1: Ritual Altars in Area offer {0}% reduced numbe |
| `map_ritual_tribute_+%` | **T1核心·多贡品** | `20–68 E` | — | 1／#: 地图内在驱灵祭坛献祭怪物提供的贡品提高 {0}% / #／-1: 地图内在驱灵祭坛献祭怪物提供的贡品降低 {0}% | 1／#: Monsters Sacrificed at Ritual Altars in Map grant {0}% increased Tribute / #／-1: Monsters Sacrificed at Ritual Alta |
| `map_ritual_rare_monsters_+%` | **T1核心·仪式稀** | `22–75 E` | — | 1／#: 地图内的驱灵祭坛再生怪物为稀有怪物的几率提高 {0}% / #／-1: 地图内的驱灵祭坛再生怪物为稀有怪物的几率降低 {0}% | 1／#: Revived Monsters from Ritual Altars in Map have {0}% increased chance to be Rare / #／-1: Revived Monsters from Ritu |
| `map_delirium_doodads_+%_final` | **T1核心·破溃镜** | `26–85 E` | — | 1／#: 地图内的惊悸迷雾生成的破溃之镜数量提高 {0}% / #／-1: 地图内的惊悸迷雾生成的破溃之镜数量降低 {0}% | 1／#: Delirium Fog in Map spawns {0}% increased Fracturing Mirrors / #／-1: Delirium Fog in Map spawns {0}% reduced Fractu |
| `map_affliction_encounter_boss_chance_+%` | **T1核心·迷雾王** | `24–80 E` | — | 1／#: 地图内的惊悸迷雾遭遇战生成传奇首领的几率总增 {0}% / #／-1: 地图内的惊悸迷雾遭遇战生成传奇首领的几率总降 {0}% | 1／#: Delirium Encounters in Map are {0}% more likely to spawn Unique Bosses / #／-1: Delirium Encounters in Map are {0}%  |
| `map_affliction_pack_size_+%` | **T1核心·迷雾群** | `22–70 E` | — | 1／#: 地图内惊悸迷雾怪物的怪物群规模提高 {0}% / #／-1: 地图内惊悸迷雾怪物的怪物群规模降低 {0}% | 1／#: Delirium Monsters in Map have {0}% increased Pack Size / #／-1: Delirium Monsters in Map have {0}% reduced Pack Size |
| `map_affliction_encounter_monster_depth_+%` | **T1核心·亢奋度** | `20–68 E` | — | 1／#: 地图中的惊悸迷雾使玩家的亢奋度提高 {0}% / #／-1: 地图中的惊悸迷雾使玩家的亢奋度降低 {0}% | 1／#: Delirium Fog in Map applies {0}% increased Deliriousness to Players / #／-1: Delirium Fog in Map applies {0}% reduce |
| `map_delirium_additional_reward_type_chance_%` | **T1核心·额外奖** | `24–80 E` | — | 1／#: 受影响的地图内的惊悸迷雾遭遇战有 {0}% 的几率产生一个额外奖励 | 1／#: Delirium Encounters in affected Map have {0}% chance to generate an additional Reward |
| `map_expedition_elite_marker_count_+%` | **T1核心·符文标** | `24–80 E` | — | 1／#: 地图内符文怪物标记的数量提高 {0}% / #／-1: 地图内符文怪物标记的数量降低 {0}% | 1／#: Map contains {0}% increased number of Runic Monster Markers / #／-1: Map contains {0}% reduced number of Runic Monst |
| `map_expedition_remnants_surpassing_chance_%` | **T1核心·维金片** | `24–80 E` | — | 1／#: 先祖秘藏有 +{0}% 的溢出几率包含一个额外的维金残片 | 1／#: Expeditions have +{0}% Surpassing chance to contain an additional Verisium Remnant |
| `map_expedition_remnants_pass_2_runic_modifiers_chance_%` | **T1核心·双符文词** | `22–75 E` | — | 地图内的维金残片有 +{0}% 的几率添加一个额外的符文词缀 | Verisium Remnants have +{0}% chance to add an additional Runic Modifier in Map |
| `map_expedition_number_of_magic_and_rare_packs_+%_and_rare_monster_modifiers_chance_%` | **T1核心·探险稀** | `22–75 E` | — | 地图内的先祖秘藏怪物稀有度提高 {0}% | {0}% increased Expedition Monster Rarity in Map |
| `map_expedition_num_vaal_relics_+` | **T1核心·瓦尔遗物** | `22–75 E` | — | 1: 地图内的先祖秘藏包含 1 个瓦尔遗物 / 2／#: 地图内的先祖秘藏包含 {0} 个瓦尔遗物 | 1: Expeditions contain 1 Vaal Relic in Map / 2／#: Expeditions contain {0} Vaal Relics in Map |
| `map_expedition_num_frozen_bosses_+` | **T1核心·冰封王** | `20–68 E` | — | 1: 地图内的先祖秘藏额外包含 1 个被坚冰包裹的首领 / 2／#: 地图内的先祖秘藏额外包含 {0} 个被坚冰包裹的首领 | 1: Expeditions contain 1 Additional Boss encased in ice in Map / 2／#: Expeditions contain {0} Additional Bosses encased  |
| `map_expedition_rare_monsters_+%` | **T1核心·探险稀** | `22–75 E` | — | 1／#: 地图内稀有先祖秘藏怪物数量提高 {0}% / #／-1: 地图内稀有先祖秘藏怪物数量降低 {0}% | 1／#: {0}% increased number of Rare Expedition Monsters in Map / #／-1: {0}% reduced number of Rare Expedition Monsters in |
| `map_expedition_artifact_quantity_+%` | **T1核心·神器量** | `18–60 E` | — | 1／#: 地图内怪物掉落的先祖秘藏神器数量提高 {0}% / #／-1: 地图内怪物掉落的先祖秘藏神器数量降低 {0}% | 1／#: {0}% increased quantity of Expedition Artifacts dropped by Monsters in Map / #／-1: {0}% reduced quantity of Expedit |
| `map_abyss_depths_chance_+%` | **T1核心·深渊穴** | `26–90 E` | — | 1／#: 地图中的深渊通往绝望深渊的几率提高 {0}% / #／-1: 地图中的深渊通往绝望深渊的几率降低 {0}% | 1／#: Abysses in Map have {0}% increased chance to lead to an Abyssal Depths / #／-1: Abysses in Map have {0}% reduced cha |
| `map_abyss_num_additional_rare_monsters` | **T1核心·深渊稀** | `24–80 E` | — | 地图中的深渊额外生成 {0} 个稀有怪物 | {0} additional Rare Monsters are spawned from Abysses in Map |
| `map_abyss_monster_spawn_amount_+%` | **T1核心·深渊怪** | `22–75 E` | — | 1／#: 地图中的深渊生成的怪物数量提高 {0}% / #／-1: 地图中的深渊生成的怪物数量降低 {0}% | 1／#: Abysses in Map spawn {0}% increased Monsters / #／-1: Abysses in Map spawn {0}% reduced Monsters |
| `map_abyss_monster_potency_+%_per_chasm_closed` | **T1核心·深渊效** | `22–75 E` | — | 1／#: 每关闭一个巨坑，深渊怪物的效能提高 {0}%，最高可达 100% / #／-1: 每关闭一个巨坑，深渊怪物的效能降低 {0}% | 1／#: Abyssal Monsters have {0}% increased Effectiveness for each closed Pit, up to 100% / #／-1: Abyssal Monsters have {0 |
| `map_abyss_monster_abyssal_modifier_chance_+%` | **T1核心·深渊词** | `20–68 E` | — | 1／#: 地图中的深渊怪物带有深渊词缀的几率提高 {0}% / #／-1: 地图中的深渊怪物带有深渊词缀的几率降低 {0}% | 1／#: {0}% increased chance for Abyssal monsters in Map to have Abyssal Modifiers / #／-1: {0}% reduced chance for Abyssal |
| `map_boss_item_rarity_+%` | **T1核心·王稀有** | `22–75 E` | — | 1／#: 地图首领掉落的物品稀有度提高 {0}% / #／-1: 地图首领掉落的物品稀有度降低 {0}% | 1／#: {0}% increased Rarity of Items dropped by Map Bosses / #／-1: {0}% reduced Rarity of Items dropped by Map Bosses |
| `map_incursion_vaal_beacon_boss_added_to_area_chance_%` | **T1核心·灯塔王** | `22–75 E` | — | 有 {0}% 的几率为地图增加一个瓦尔灯塔传奇怪物 | {0}% chance to add a Vaal Beacon Unique Monster to the Map |
| `map_incursion_vaal_beacon_pack_size_+%` | **T1核心·灯塔群** | `20–68 E` | — | 地图中的瓦尔灯塔附近的怪物群落规模提高 {0}% | {0}% increased Pack Size for Monsters around Vaal Beacons in Map |
| `map_rare_monster_additional_modifier_chance_%_with_rollover` | **T1核心·稀有词** | `28–90 E` | — | 地图中的稀有怪物有 {0}% 的溢出几率有一个额外词缀 | Rare Monsters in Map have a {0}% Surpassing chance to have an additional Modifier |

#### T2 亮青溢价词（20 条 — 稳定增益与续航补强）

| Stat ID | 分级短标 | 参考区间 (`@180E/D`) | 满 Roll 耀金分界 | 简中官方词缀模板 | 英文官方词缀模板 |
| :--- | :---: | :---: | :---: | :--- | :--- |
| `map_number_of_magic_packs_+%` | **T2溢价·魔法怪** | `12–38 E` | — | 地图内魔法怪物数量提高 {0}% | Map has {0}% increased Magic Monsters |
| `map_experience_gain_+%` | **T2溢价·经验** | `12–40 E` | — | 1／#: 地图内的经验值获取提高 {0}% / #／-1: 地图内的经验值获取降低 {0}% | 1／#: {0}% increased Experience gain in Map / #／-1: {0}% reduced Experience gain in Map |
| `map_extra_gold_piles_chance_%` | **T2溢价·金币** | `10–32 E` | — | 1／#: 地图内找到的金币数量提高 {0}% / #／-1: 地图内找到的金币数量降低 {0}% | 1／#: {0}% increased Gold found in Map / #／-1: {0}% reduced Gold found in Map |
| `map_map_item_drop_chance_+%` | **T2溢价·引路石** | `12–38 E` | — | 地图内找到的引路石数量提高 {0}% | {0}% increased Quantity of Waystones found in Map |
| `map_map_boss_bonus_map_drop_chance_+%` | **T2溢价·王掉图** | `12–38 E` | — | 1／#: 地图首领掉落的引路石数量提高 {0}% / #／-1: 地图首领掉落的引路石数量降低 {0}% | 1／#: {0}% increased Quantity of Waystones dropped by Map Bosses / #／-1: {0}% reduced Quantity of Waystones dropped by Ma |
| `map_boss_experience_+%_final` | **T2溢价·王经验** | `10–32 E` | — | 1／#: 地图首领提供的经验值提高 {0}% / #／-1: 地图首领提供的经验值降低 {0}% | 1／#: Map Bosses grant {0}% increased Experience / #／-1: Map Bosses grant {0}% reduced Experience |
| `map_extra_monoliths` | **T2溢价·+精髓** | `12–35 E` | — | 1: 地图包含一个额外的精华 / 2／#: 地图包含 {0} 个额外的精华 | 1: Map contains an additional Essence / 2／#: Map contains {0} additional Essences |
| `map_spawn_extra_exiles` | **T2溢价·+流亡** | `12–35 E` | — | 1: 地图内会出现 {0} 个额外的盗贼流放者 / 2／#: 地图内会出现 {0} 个额外的盗贼流放者 | 1: Map is inhabited by {0} additional Rogue Exile / 2／#: Map is inhabited by {0} additional Rogue Exiles |
| `map_spawn_extra_torment_spirits` | **T2溢价·+魂灵** | `12–35 E` | — | 1: 地图包含 {0} 个额外的阿兹莫里之灵 / 2／#: 地图包含 {0} 个额外的阿兹莫里之灵 | 1: Map contains {0} additional Azmeri Spirit / 2／#: Map contains {0} additional Azmeri Spirits |
| `map_num_extra_strongboxes` | **T2溢价·+保险箱** | `12–38 E` | — | 1: 地图包含一个额外的保险箱 / 2／#: 地图包含 {0} 个额外的保险箱 | 1: Map contains an additional Strongbox / 2／#: Map contains {0} additional Strongboxes |
| `map_num_extra_shrines` | **T2溢价·+神殿** | `10–30 E` | — | 1: 地图包含一个额外的神龛 / 2／#: 地图包含 {0} 个额外的神龛 | 1: Map contains an additional Shrine / 2／#: Map contains {0} additional Shrines |
| `map_number_of_additional_mods` | **T2溢价·+图词** | `12–38 E` | — | 1: 地图拥有 {0} 个额外的随机词缀 / 2／#: 地图拥有 {0} 个额外的随机词缀 | 1: Map has {0} additional random Modifier / 2／#: Map has {0} additional random Modifiers |
| `map_breach_X_additional_rare_monsters` | **T2溢价·裂隙稀** | `14–42 E` | — | 1: 地图内的裂隙生成一个额外的稀有怪物 / 2／#: 地图内的裂隙生成 {0} 个额外的稀有怪物 | 1: Breaches in Map spawn an additional Rare Monster / 2／#: Breaches in Map spawn {0} additional Rare Monsters |
| `map_expedition_relic_mod_effect_+%` | **T2溢价·魔符效** | `14–45 E` | — | 1／#: 地图内先祖秘藏残骸效果提高 {0}% / #／-1: 地图内先祖秘藏残骸效果降低 {0}% | 1／#: {0}% increased Effect of Expedition Remnants in Map / #／-1: {0}% reduced Effect of Expedition Remnants in Map |
| `map_ritual_deferred_rewards_are_offered_again_+%_sooner` | **T2溢价·延后快** | `12–38 E` | — | 1／#: 地图内驱灵祭坛上延时的恩典重现速度加快 {0}% | 1／#: Favours Deferred at Ritual Altars in Map reappear {0}% sooner |
| `map_ritual_magic_monsters_+%` | **T2溢价·仪式魔** | `10–32 E` | — | 1／#: 地图内驱灵祭坛再生怪物为魔法怪物的几率提高 {0}% / #／-1: 地图内驱灵祭坛再生怪物为魔法怪物的几率降低 {0}% | 1／#: Revived Monsters from Ritual Altars in Map have {0}% increased chance to be Magic / #／-1: Revived Monsters from Rit |
| `map_killing_rare_monsters_pauses_delirium_mirror_timer_for_x_seconds` | **T2溢价·停雾秒** | `12–38 E` | — | 1: 击败地图内的稀有怪物使惊悸迷雾之镜的倒计时暂停 1 秒 / 击败地图内的稀有怪物使惊悸迷雾之镜的倒计时暂停 {0} 秒 | 1: Slaying Rare Monsters in Map pauses the Delirium Mirror Timer for 1 second / Slaying Rare Monsters in Map pauses the  |
| `map_affliction_secondary_wave_acceleration_+%` | **T2溢价·慢消雾** | `12–38 E` | — | 1／#: 地图内惊悸迷雾消散速度加快 {0}% / #／-1: 地图内惊悸迷雾消散速度减慢 {0}% | 1／#: Delirium Fog in Map dissipates {0}% faster / #／-1: Delirium Fog in Map dissipates {0}% slower |
| `map_incursion_vaal_beacon_chest_rare_chance_+%` | **T2溢价·灯塔箱** | `12–36 E` | — | 地图中的瓦尔灯塔宝箱为稀有的几率提高 {0}% | {0}% increased chance Vaal Beacon Chests are Rare in Map |
| `map_incursion_vaal_beacon_extra_packs_+` | **T2溢价·灯塔怪** | `12–36 E` | — | 1: 地图中的瓦尔灯塔附近出现 {0} 个额外怪物群落 / 地图中的瓦尔灯塔附近出现 {0} 个额外怪物群落 | 1: {0} extra pack of Monsters around Vaal Beacons in Map / {0} extra packs of Monsters around Vaal Beacons in Map |

#### 其余 `tablet_stat_descriptions.csd` 活跃机制/地貌词缀（41 条）

| Stat ID | 简中官方词缀模板 | 英文官方词缀模板 |
| :--- | :--- | :--- |
| `map_abyss_monster_lichborn_modifier_chance_+%` | 1／#: 深渊怪物有巫妖血脉词缀的几率提高 {0}% / #／-1: 深渊怪物有巫妖血脉词缀的几率降低 {0}% | 1／#: {0}% increased chance for Abyssal monsters in Map to have Lichborn Modifiers / #／-1: {0}% reduced chance for Abyssal monsters |
| `map_abyss_monsters_enhanced_per_chasm_closed` | 每关闭一个巨坑，地图中的深渊怪物的难度与奖励都会提高 | Abyssal Monsters in Map have increased Difficulty and Reward for each closed Pit |
| `map_abyss_overrun_no_monsters` | 地图被深渊侵占 | Map is overrun by the Abyssal |
| `map_addtional_rare_chest_amount` | 1: 地图包含一个额外的稀有宝箱 / 地图包含 {0} 个额外的稀有宝箱 | 1: Map contains an additional Rare Chest / Map contains {0} additional Rare Chests |
| `map_affliction_reward_progress_on_kill_+%` | 地图内击败的惊悸迷雾怪物提供的奖励进度提高 {0}% | Delirious Monsters Killed in Map provide {0}% increased Reward Progress |
| `map_affliction_secondary_wave_delay_ms_+` | 地图内的惊悸迷雾在消散前额外持续 {0} 秒 | Delirium Fog in Map lasts {0} additional seconds before dissipating |
| `map_affliction_secondary_wave_delay_seconds_+` | 地图内的惊悸迷雾在消散前额外持续 {0} 秒 | Delirium Fog in Map lasts {0} additional seconds before dissipating |
| `map_breach_hives_additional_waves_+` | 1: 地图中的裂隙巢穴拥有一个额外的裂隙虫群怪物波次 / 地图中的裂隙巢穴拥有 {0} 个额外的裂隙虫群怪物波次 | 1: Breach Hives in Map have an additional wave of Hiveborn Monsters / Breach Hives in Map have {0} additional waves of Hiveborn Mo |
| `map_breach_number_of_magic_packs_+%` | 1／#: 地图内的裂隙生成的魔法怪物数量提高 {0}% / #／-1: 地图内的裂隙生成的魔法怪物数量降低 {0}% | 1／#: Breaches in Map spawn {0}% increased Magic Monsters / #／-1: Breaches in Map spawn {0}% reduced Magic Monsters |
| `map_breach_time_passed_+%` | 1／#: 地图内裂隙开合速度加快 {0}% / #／-1: 地图内裂隙开合速度减慢 {0}% | 1／#: Breaches in Map open and close {0}% faster / #／-1: Breaches in Map open and close {0}% slower |
| `map_breaches_num_additional_chests_to_spawn` | 1: 地图内的裂隙额外包含 {0} 个紧握之手 / 地图内的裂隙额外包含 {0} 个紧握之手 | 1: Breaches in Map contain {0} additional Clasped Hand / Breaches in Map contain {0} additional Clasped Hands |
| `map_desert_biome` | 地图也视为沙漠地图 | Map also counts as a Desert Map |
| `map_expedition_explosion_area_of_effect_+%` | 1／#: 地图内先祖秘藏爆炸范围提高 {0}% | 1／#: {0}% increased Expedition Explosive Area of Effect in Map |
| `map_expedition_explosion_radius_+%` | 1／#: 地图内先祖秘藏爆炸范围提高 {0}% | 1／#: {0}% increased Expedition Explosive Radius in Map |
| `map_expedition_first_X_unearthed_runic_monsters_are_rare` | 1: 地图内最先被开掘的符文怪物将为稀有怪物 / 2／#: 地图内最先被开掘的 {0} 个符文怪物将为稀有怪物 | 1: The first unearthed Runic Monster will be a Rare Monster in Map / 2／#: The first {0} unearthed Runic Monsters will be Rare Mons |
| `map_expedition_maximum_placement_distance_+%` | 1／#: 地图内先祖秘藏炸药放置范围提高 {0}% / #／-1: 地图内先祖秘藏炸药放置范围降低 {0}% | 1／#: {0}% increased Expedition Explosive Placement Range in Map / #／-1: {0}% reduced Expedition Explosive Placement Range in Map |
| `map_expedition_num_buried_strongboxes_+` | 1: 地图内的先祖秘藏包含 1 个埋藏的保险箱 / 2／#: 地图内的先祖秘藏包含 {0} 个埋藏的保险箱 | 1: Expeditions contain 1 buried Strongbox in Map / 2／#: Expeditions contain {0} buried Strongboxes in Map |
| `map_expedition_num_sentinels_+` | 1: 地图内的先祖秘藏额外包含 1 个维金哨兵 / 2／#: 地图内的先祖秘藏额外包含 {0} 个维金哨兵 | 1: Expeditions contain 1 Additional Verisium Sentry in Map / 2／#: Expeditions contain {0} Additional Verisium Sentries in Map |
| `map_expedition_relics_+` | 1: 地图内的先祖秘藏残骸 {0:+d} / 地图内的先祖秘藏残骸 {0:+d} | 1: Expeditions in Map have {0:+d} Remnant / Expeditions in Map have {0:+d} Remnants |
| `map_ezomyte_city_biome` | 地图也视为艾兹麦城市地图 | Map also counts as a Ezomyte City Map |
| `map_faridun_city_biome` | 地图也视为法里顿城市地图 | Map also counts as a Faridun City Map |
| `map_forest_biome` | 地图也视为森林地图 | Map also counts as a Forest Map |
| `map_grass_biome` | 地图也视为草原地图 | Map also counts as a Grass Map |
| `map_incursion_vaal_beacon_extra_packs_chance_%` | 地图中的瓦尔灯塔附近有 {0}% 的几率出现一个额外怪物群落 | {0}% chance for an extra packs of Monsters around Vaal Beacons in Map |
| `map_incursion_vaal_beacon_secondary_encounter_chance_+%` | 地图中的瓦尔灯塔召唤额外怪物的几率提高 {0}% | {0}% increased chance Vaal Beacons summon additional Monsters in Map |
| `map_monolith_chance_+%` | 1／#: 地图包含精华的几率提高 {0}% / #／-1: 地图包含精华的几率降低 {0}% | 1／#: Map has {0}% increased chance to contain Essences / #／-1: Map has {0}% reduced chance to contain Essences |
| `map_mountain_biome` | 地图也视为高山地图 | Map also counts as a Mountain Map |
| `map_num_extra_stone_circles` | 1: 地图包含一个额外的召唤法阵 / 2／#: 地图包含 {0} 个额外的召唤法阵 | 1: Map contains an additional Summoning Circle / 2／#: Map contains {0} additional Summoning Circles |
| `map_rogue_exile_chance_+%` | 1／#: 地图有盗贼流放者的几率提高 {0}% / #／-1: 地图有盗贼流放者的几率降低 {0}% | 1／#: Map has {0}% increased chance to contain Rogue Exiles / #／-1: Map has {0}% reduced chance to contain Rogue Exiles |
| `map_shrine_chance_+%` | 1／#: 地图包含神龛的几率提高 {0}% / #／-1: 地图包含神龛的几率降低 {0}% | 1／#: Map has {0}% increased chance to contain Shrines / #／-1: Map has {0}% reduced chance to contain Shrines |
| `map_stone_circle_chance_+%` | 1／#: 地图包含召唤法阵的几率提高 {0}% / #／-1: 地图包含召唤法阵的几率降低 {0}% | 1／#: Map has {0}% increased chance to contain a Summoning Circle / #／-1: Map has {0}% reduced chance to contain a Summoning Circle |
| `map_strongbox_chance_+%` | 1／#: 地图包含保险箱的几率提高 {0}% / #／-1: 地图包含保险箱的几率降低 {0}% | 1／#: Map has {0}% increased chance to contain Strongboxes / #／-1: Map has {0}% reduced chance to contain Strongboxes |
| `map_swamp_biome` | 地图也视为沼泽地图 | Map also counts as a Swamp Map |
| `map_tormented_spirit_chance_+%` | 1／#: 地图有阿兹莫里之灵的几率提高 {0}% / #／-1: 地图有阿兹莫里之灵的几率降低 {0}% | 1／#: Map has {0}% increased chance to contain Azmeri Spirits / #／-1: Map has {0}% reduced chance to contain Azmeri Spirits |
| `map_unstable_breach_additional_x_seconds_before_collapse` | 1: 地图中的不稳定裂隙在计时器填满后，会额外延迟一秒塌缩 / 地图中的不稳定裂隙在计时器填满后，会额外延迟 {0} 秒塌缩 | 1: Unstable Breaches in Map take an additional second to collapse after timer is filled / Unstable Breaches in Map take {0} additi |
| `map_vaal_city_biome` | 地图也视为瓦尔城市地图 | Map also counts as a Vaal City Map |
| `map_water_biome` | 地图也视为水域地图 | Map also counts as a Water Map |
| `maps_with_powerful_bosses_additional_essence_+` | 1: 地图包含一个额外的精华 / 地图包含 {0} 个额外的精华 | 1: Map contains an additional Essence / Map contains {0} additional Essences |
| `maps_with_powerful_bosses_additional_shrine_+` | 1: 地图包含一个额外的神龛 / 地图包含 {0} 个额外的神龛 | 1: Map contains an additional Shrine / Map contains {0} additional Shrines |
| `maps_with_powerful_bosses_additional_spirit_+` | 1: 地图包含一个额外的阿兹莫里之灵 / 地图包含 {0} 个额外的阿兹莫里之灵 | 1: Map contains an additional Azmeri Spirit / Map contains {0} additional Azmeri Spirits |
| `maps_with_powerful_bosses_additional_strongbox_+` | 1: 地图包含一个额外的保险箱 / 地图包含 {0} 个额外的保险箱 | 1: Map contains an additional Strongbox / Map contains {0} additional Strongboxes |

## 四、引路石 (`Waystone T1–T16`) 四维收益体系、复活机制、54 组高危词缀池与 8词/9词瓦尔策略

### 4.1 四维核心收益指标、复活次数反比与碑牌槽位解锁公式

- **引路石四维核心收益指标 (`map_stat_descriptions.csd`)**：
  1. **物品稀有度 (`Item Rarity %`)** — PoE2 终局通货升阶与暗金掉率的核心乘区（单图 `90%+` 即溢价，`130%+` 搭配高怪群无致命词直冲神圣价！）。
  2. **怪物群落规模 (`Pack Size %`)** — 直接放大全图总怪数与赛季机制产怪量（`25%+` 显著抬升价值，与裂隙/深渊/仪式乘法叠加）。
  3. **怪物稀有度与效能 (`Monster Rarity / Rare Packs % / Monster Potency %`)** — 提高魔法/稀有怪占比、稀有怪额外词缀溢出率及单怪基础掉落效能（`map_monster_potency_+%`）。
  4. **引路石掉落几率 (`Waystone Drop Chance %`)** — 决定红图续航与强力首领跳阶掉图；**1.0.0 关键规则：危机碎片与起源碎片 (`Crisis / Origin Fragments`) 仅吃引路石自身掉率词缀，不再吃碑牌引路石掉率！**
- **可用复活次数 (`Revives Available`) 与词缀数严格反比（1.0 铁律）**：
  - **0 词（白图）**: `6` 次复活 → **1–5 词**: 随显式词缀数递减 → **6+ 词（满词稀有/8词瓦尔图）**: **`0` 次复活（一命通关！）**。
  - **碑牌槽位对应**：`1–2` 词开 `1` 槽，`3–5` 词开 `2` 槽，**`6+` 词开满 `3` 槽**（城市图+工业改良开 `4` 槽）。
- **综合效能评估权重 (`tablet_engine.py`)**：`效能分 = 稀有度%×0.55 + 怪群%×1.4 + 物品数量%×2.5 + 惊悸亢奋%×0.6`；若含 2 条及以上致命高危词缀，市场实际成交估值立打 **`0.65×`** 折价！

| 高收益 Stat ID (`map_stat_descriptions.csd`) | 分类标识 | 简中模板 | 英文模板 |
| :--- | :---: | :--- | :--- |
| `map_item_drop_quantity_+%` | **★高收益·数量** | 1／#: 地图内获取物品的数量提高 {0}% / #／-1: 地图内获取物品的数量降低 {0}% | 1／#: {0}% increased Quantity of Items found in Map / #／-1: {0}% reduced Quantity of Items found in M |
| `map_item_drop_rarity_+%` | **★高收益·稀有度** | 1／#: 地图内获取物品的稀有度提高 {0}% / #／-1: 地图内获取物品的稀有度降低 {0}% | 1／#: {0}% increased Rarity of Items found in Map / #／-1: {0}% reduced Rarity of Items found in Map |
| `map_item_drop_rarity_+%_final_from_map` | **★高收益·稀有度** | 1／#: 该区域内物品稀有度总增 {0}% / #／-1: 该区域内物品稀有度总降 {0}% | 1／#: {0}% more Rarity of Items found in this Area / #／-1: {0}% less Rarity of Items found in this Ar |
| `map_pack_size_+%` | **★高收益·怪群** | 1／#: 地图内怪物群规模提高 {0}% / 地图内怪物群规模降低 {0}% | 1／#: {0}% increased Pack Size in Map / {0}% reduced Pack Size in Map |
| `map_pack_size_+%_final_from_map` | **★高收益·怪群** | 1／#: 怪物群规模总增 {0}% / #／-1: 怪物群规模总降 {0}% | 1／#: {0}% more Pack size / #／-1: {0}% less Pack size |
| `map_monster_potency_+%` | **★高收益·效能** | 1／#: 怪物的效能提高 {0}% / #／-1: 怪物的效能提高 {0}% | 1／#: Monsters have {0}% increased Effectiveness / #／-1: Monsters have {0}% increased Effectiveness |
| `map_monster_potency_+%_final_from_map` | **★高收益·效能** | 1／#: 怪物的效能总增 {0}% / #／-1: 怪物的效能总降 {0}% | 1／#: Monsters have {0}% more Effectiveness / #／-1: Monsters have {0}% less Effectiveness |
| `map_number_of_rare_packs_+%` | **★高收益·稀有怪** | 地图内稀有怪物数量提高 {0}% | Map has {0}% increased number of Rare Monsters |
| `map_number_of_magic_and_rare_packs_+%_final_and_rare_monster_modifiers_chance_+%_final_from_map` | **★高收益·魔稀+词** | 1／#: 魔法和稀有怪物总增 {0}%\n稀有怪物有怪物词缀的几率总增 {0}% / #／-1: 魔法和稀有怪物总降 {0}%\n稀有怪物有怪物词缀的几率总降 {0}% | 1／#: {0}% more Magic and Rare Monsters\nRare Monsters have {0}% more chance of Monster Modifiers / # |
| `map_number_of_magic_and_rare_packs_+%_and_rare_monster_modifiers_chance_%` | **★高收益·怪稀有** | 地图上的怪物稀有度提高 {0}% | Map has {0}% increased Monster Rarity |
| `map_rare_monster_modifiers_chance_%` | **★高收益·稀有词** | 稀有怪物有怪物词缀的几率提高 {0}% | Rare Monsters have a {0}% increased chance of Monster Modifiers |
| `map_number_of_magic_packs_+%` | **✦收益·魔法怪** | 地图内魔法怪物数量提高 {0}% | Map has {0}% increased Magic Monsters |
| `map_map_item_drop_chance_+%` | **★收益·引路石** | 地图内找到的引路石数量提高 {0}% | {0}% increased Quantity of Waystones found in Map |
| `map_map_item_drop_chance_+%_final_from_map` | **★收益·引路石** | 区域内找到的引路石数量总增 {0}% | {0}% more Waystones found in Area |
| `map_dropped_maps_rarity_+%` | **✦收益·图稀有** | 1／#: 区域内找到的引路石稀有度提高 {0}% / #／-1: 区域内找到的引路石稀有度降低 {0}% | 1／#: {0}% increased Rarity of Waystones found in this Area / #／-1: {0}% reduced Rarity of Waystones  |
| `map_tower_augment_quantity_+%` | **★高收益·碑牌** | 区域内的石板数量提高 {0}% | {0}% increased Tablets found in Area |
| `map_map_boss_bonus_map_drop_chance_+%` | **✦收益·王掉图** | 1／#: 地图首领掉落的引路石数量提高 {0}% / #／-1: 地图首领掉落的引路石数量降低 {0}% | 1／#: {0}% increased Quantity of Waystones dropped by Map Bosses / #／-1: {0}% reduced Quantity of Way |

### 4.2 引路石 37 组 / 54+ Stat ID 致命红危与注意橙危避坑总表 (`stat_descriptions.csd`)

| 风险等级 | 分类 | 词缀名称 | 实战危害与 BD 免疫/避坑说明 | 核心 Stat ID |
| :---: | :---: | :--- | :--- | :--- |
| **☠致命红危** | 反伤与回复 | **怪物反射物理伤害** (`物反`) | 物理攻击/法术直伤秒反暴毙（示例：怪物反射 18% 物理伤害） | `map_monsters_reflect_%_physical_damage` |
| **☠致命红危** | 反伤与回复 | **怪物反射元素伤害** (`元反`) | 火/冰/电直伤技能瞬秒自己（示例：怪物反射 18% 元素伤害） | `map_monsters_reflect_%_elemental_damage` |
| **☠致命红危** | 反伤与回复 | **玩家无法再生生命/护盾/魔力** (`禁回复`) | 断蓝/断回血/断盾回复，大部分 BD 毁图（示例：玩家无法再生生命、魔力或能量护盾） | `map_players_no_regeneration_including_es`, `map_player_no_regeneration` |
| **☠致命红危** | 反伤与回复 | **玩家生命与护盾回复速度总降** (`降回复`) | 血瓶、再生、偷取、充能全面腰斩（示例：玩家的生命和能量护盾回复速度总降 60%） | `map_player_life_and_es_recovery_speed_+%_final`, `map_player_status_recovery_speed_+%` |
| **☠致命红危** | 反伤与回复 | **怪物无法被偷取生命/魔力** (`禁偷取`) | 依赖吸血/吸蓝续航的攻击流天敌（示例：无法从怪物身上偷取生命） | `map_monsters_cannot_be_leeched_from`, `map_monsters_life_leech_resistance_permyriad` |
| **☠致命红危** | 反伤与回复 | **吸蓝地面 / 魔力虹吸** (`吸蓝地`) | 脚下蓝圈极速抽干魔力并掉血（示例：区域内有虹吸地面） | `map_ground_mana_siphoning` |
| **☠致命红危** | 抗性与爆发 | **玩家最大元素抗性降低** (`降抗上限`) | 75% 抗降到 63% 等于承受元素伤害暴增 48%（示例：玩家的最大抗性 -12%） | `map_additional_player_maximum_resistances_%` |
| **☠致命红危** | 抗性与爆发 | **怪物伤害穿透元素抗性** (`怪元穿`) | 高额元素穿透，极易被元素怪一击秒杀（示例：怪物伤害穿透 25% 元素抗性） | `map_monsters_penetrate_elemental_resistances_%` |
| **☠致命红危** | 抗性与爆发 | **怪物获得额外混沌伤害** (`额外混伤`) | 非 CI 流派极度致命，CI 纯盾流 100% 免疫（示例：怪物获得相当于伤害 35% 的额外混沌伤害） | `map_monsters_%_all_damage_to_gain_as_chaos` |
| **☠致命红危** | 抗性与爆发 | **怪物混沌穿透 / 降混沌抗** (`怪混穿`) | 非 CI 流派混伤翻倍，CI 纯盾流 100% 免疫（示例：怪物降低敌人混沌抗性） | `map_monsters_reduce_enemy_chaos_resistance_%` |
| **☠致命红危** | 抗性与爆发 | **怪物必暴 / 高暴击率与暴伤** (`怪暴击`) | 无暴伤减免时极易吃满一刀暴毙（示例：怪物的暴击率提高 350% 且暴击伤害加成提高 40%） | `map_monsters_always_crit`, `map_monsters_critical_strike_chance_+%`, `map_monsters_critical_strike_multiplier_+` |
| **⚠注意橙危** | 抗性与爆发 | **怪物伤害提高** (`怪增伤`) | 全伤害直接放大，叠多条增伤极危险（示例：怪物的伤害提高 32%） | `map_monsters_damage_+%` |
| **⚠注意橙危** | 抗性与爆发 | **怪物获得额外火 / 冰 / 电伤** (`额外元素`) | 附加高额元素伤害并伴随点燃/冻结/感电（示例：怪物获得相当于伤害 35% 的额外闪电伤害） | `map_monsters_%_all_damage_to_gain_as_fire`, `map_monsters_%_all_damage_to_gain_as_cold`, `map_monsters_%_all_damage_to_gain_as_lightning` |
| **⚠注意橙危** | 抗性与爆发 | **怪物攻速 / 施法 / 移速加快** (`怪加速`) | 高危冲脸与裂隙围殴暴毙元凶（示例：怪物的攻击、施法和移动速度提高 25%） | `map_monster_attack_cast_and_movement_speed_+%` |
| **⚠注意橙危** | 抗性与爆发 | **怪物额外投射物 / 技能连锁 / 范围扩大** (`多投连锁`) | 召唤/图腾怕连锁，近战怕贴脸霰弹吃满（示例：怪物额外发射 2 个投射物） | `map_monsters_additional_number_of_projecitles`, `map_monster_skills_chain_X_additional_times`, `map_monsters_area_of_effect_+%` |
| **⚠注意橙危** | 抗性与爆发 | **怪物高流血 / 中毒 / 异常 / 晕眩** (`异常流毒`) | 无解流血/解毒/免晕时极易被连控致死（示例：怪物击中时有 25% 几率造成流血） | `map_monsters_chance_to_inflict_bleeding_%`, `map_monsters_chance_to_poison_on_hit_%`, `map_monsters_elemental_ailment_chance_+%` |
| **☠致命红危** | 防御与诅咒 | **玩家受到元素要害诅咒** (`元素要害`) | 抗性未溢出时直接掉抗暴毙（示例：玩家受到元素要害诅咒） | `map_elemental_weakness_curse_zones`, `map_player_has_level_X_elemental_weakness` |
| **☠致命红危** | 防御与诅咒 | **玩家受到时空锁链诅咒** (`时空锁链`) | 大幅减速且负面状态延长，刷图极其折磨（示例：玩家受到时空锁链诅咒） | `map_temporal_chains_curse_zones`, `map_player_has_level_X_temporal_chains` |
| **⚠注意橙危** | 防御与诅咒 | **玩家受到衰弱 / 脆弱诅咒** (`衰弱脆弱`) | 衰弱降输出与命中，脆弱增受物理伤（示例：玩家受到衰弱诅咒） | `map_enfeeble_curse_zones`, `map_player_has_level_X_enfeeble`, `map_player_has_level_X_vulnerability` |
| **☠致命红危** | 防御与诅咒 | **怪物攻击无法被闪避 / 高命中** (`怪必中`) | 纯闪避/锐眼流天敌！护甲/纯盾流完全无视（示例：怪物的攻击无法被闪避） | `map_monsters_always_hit`, `map_monsters_accuracy_rating_+%` |
| **☠致命红危** | 防御与诅咒 | **怪物破甲 / 玩家护甲总降** (`破甲降甲`) | 战士/护甲流核心防御直接清零，盾/闪流无感（示例：玩家的护甲总降 40%） | `map_players_armour_+%_final`, `map_monsters_armour_break_physical_damage_%_dealt_as_armour_break` |
| **☠致命红危** | 防御与诅咒 | **玩家全部防御属性总降** (`防具总降`) | 护甲、闪避、能量护盾同步总降（示例：玩家的全局防御总降 35%） | `map_player_global_armour_evasion_energy_shield_+%_final_from_sanctum_boon` |
| **⚠注意橙危** | 防御与诅咒 | **玩家冷却回复速度总降** (`降冷却`) | 依赖触发/战吼/位移冷却的 BD 手感大降（示例：玩家的冷却回复速度总降 35%） | `map_player_cooldown_speed_+%_final` |
| **⚠注意橙危** | 防御与诅咒 | **玩家药剂充能获取降低** (`降药充`) | 药侠或依赖红蓝药续航的流派需注意（示例：玩家获得的药剂充能降低 40%） | `map_player_charges_gained_+%` |
| **☠致命红危** | 地面与机制 | **感电地面** (`感电地`) | 踩上去承受伤害直接提高 20%–50%，暴毙重灾区（示例：区域内有感电地面） | `map_ground_lightning`, `map_ground_lightning_base_magnitude`, `map_tempest_ground_lightning` |
| **☠致命红危** | 地面与机制 | **燃烧地面 / 怪物死后留下火地** (`燃烧地`) | 持续高额火伤并打断能量护盾自动充能！（示例：区域内有燃烧地面） | `map_base_ground_fire_damage_to_deal_per_10_seconds`, `map_base_ground_fire_damage_to_deal_per_minute`, `map_tempest_base_ground_fire_damage_to_deal_per_minute` |
| **⚠注意橙危** | 地面与机制 | **冰缓地面 / 击中附加缓速藤蔓** (`冰缓藤蔓`) | 移动和攻击变慢，走位闪技能吃亏（示例：区域内有冰缓地面） | `map_ground_ice`, `map_ground_ice_base_magnitude`, `map_tempest_ground_ice` |
| **☠致命红危** | 地面与机制 | **稀有怪物拥有噬魂者** (`怪噬魂`) | 高密图吃满魂后攻速移速减伤拉满，秒杀大爹（示例：区域内的自然稀有怪物拥有噬魂者） | `map_natural_rare_monsters_have_soul_eater` |
| **☠致命红危** | 地面与机制 | **击杀稀有/传奇时施加死亡印记** (`死亡印记`) | 1.0 高危亵渎机制，承伤大增（示例：击败稀有或传奇怪物时受到死亡印记影响） | `map_player_death_mark_on_rare_unique_kill_ms` |
| **☠致命红危** | 地面与机制 | **近期每使用技能降低行动速度** (`施法减速`) | 高频攻速/施法 BD 越打越慢直接卡死（示例：近期内每使用过一次技能，速度总降） | `map_player_speed_+%_final_per_recent_skill_use` |
| **☠致命红危** | 地面与机制 | **周期性 3 秒无伤窗口** (`3秒无伤`) | 每 10 秒有 3 秒无法造成伤害，断偷取极危险（示例：玩家每 10 秒有 3 秒无法造成伤害） | `map_uber_map_player_damage_cycle` |
| **⚠注意橙危** | 怪物肉度 | **怪物受到的暴击额外伤害降低** (`怪抗暴`) | 纯暴击 BD 输出腰斩；持续伤/非暴击流完全无视（示例：怪物受到的暴击额外伤害降低 60%） | `map_monsters_base_self_critical_strike_multiplier_-%` |
| **⚠注意橙危** | 怪物肉度 | **怪物生命提高 / 获得额外能量护盾** (`怪血盾厚`) | 刷图变慢，爆发不足时易被反打（示例：怪物获得相当于生命上限 40% 的额外能量护盾） | `map_monsters_life_+%`, `map_watchstone_monsters_life_+%_final`, `map_monsters_maximum_life_%_to_add_to_maximum_energy_shield` |
| **⚠注意橙危** | 怪物肉度 | **怪物元素抗性大幅提高** (`怪高抗`) | 缺穿透/降抗的元素流打起来像刮痧（示例：+40% 怪物元素抗性） | `map_monsters_additional_elemental_resistance` |
| **⚠注意橙危** | 怪物肉度 | **怪物高异常阈值 / 高晕眩阈值 / 降诅咒效果** (`怪免控`) | 冰冻/感电/重度晕眩/诅咒流派体验直线下降（示例：怪物元素异常状态阈值提高 80%） | `map_monsters_ailment_threshold_+%`, `map_monsters_stun_threshold_+%`, `map_monsters_curse_effect_on_self_+%_final` |
| **⚠注意橙危** | 怪物肉度 | **怪物高护甲 / 高闪避** (`怪甲闪`) | 纯物理小伤怕高甲，缺命中攻击流怕高闪（示例：怪物护甲与闪避提高） | `map_monsters_additional_strength_ratio_%_for_armour`, `map_monsters_additional_dexterity_ratio_%_for_evasion` |
| **⚠注意橙危** | 怪物肉度 | **怪物偷球 / 得三球 / 稀有怪额外词缀** (`怪球加词`) | 依赖三球的 BD 怕偷球；稀有加词高收益但更硬（示例：怪物击中时偷取充能球） | `map_monsters_steal_charges`, `map_monsters_gain_x_frenzy_charges_every_20_seconds`, `map_monsters_gain_x_endurance_charges_every_20_seconds` |

- **高收益安全亵渎前缀 (`★深渊收益绿`)**：`map_abyss_overrun_no_monsters`（地图被深渊侵占）、`map_contains_abyss_depths`（含深渊地穴）、`map_monster_additional_abyssal_monolithic_slug_packs`（额外深渊母虫群）、`map_player_soul_eater_souls_stolen_on_rare_kill`（击杀稀有怪玩家获噬魂者增益）。

### 4.3 8 词/9 词瓦尔腐化策略、液化情感灌注与 1.0.0 重大洗图纠偏

- **瓦尔宝珠 (`Vaal Orb`) 腐化引路石 4 等分精确概率表（`25% / 25% / 25% / 25%`）**：
  1. **`25%` 无变化**：仅加上「已腐化」标记，保留原有 6 词可直接自刷或出售。
  2. **`25%` 阶位 `±1` 并重骰全部词缀**：这是获取 **T16 顶级引路石**（由 T15 瓦出，怪物等级跃升至 Lv 80，叠加辐照/腐化可达 Lv 82 掉全毕业 82 底材！）的**主要来源**。
  3. **`25%` 锁前翻后 / 锁后翻前（无视 3 前 3 后上限）**：保留所有前缀并把全部后缀重铸为额外前缀（造出 **6 纯收益前缀图**），或保留后缀把全部前缀重铸为后缀（造出 **6 后缀超高引路石掉率图**）！
  4. **`25%` 保留全部原词缀并额外新增 `0–4` 条随机词缀（最高冲上 `8` 词！）**：**8 词瓦尔神图**直接拉爆怪群与稀有度；若瓦尔前先经深渊亵渎或附带特殊隐式/涂油情感，叠加 **惊悸液化情感灌注 (`Delirium Instilling`)** 与异界基石 **`腐化灌输 (Corrupted Infusion)`**（进图时对已腐化引路石再额外腐化一次！），可实现顶级 **8 词/9 词满油核弹图**。
- **标准工业化流水线（中后期最优解）**：批量收 T15 白图 → 点金/富豪+崇高补满 **6 词** → （可选）上 **3 枚液化情感灌注**（如 `3× 偏执/贪婪` 堆稀有怪或稀有度）→ 批量使用 **瓦尔宝珠** → 分拣 4 个仓库页：① **T16 神图页**；② **8 词无致命红危自刷页**；③ **6 纯前缀暴富页**；④ **含反伤/禁回/降抗上限的废图页**（卖给对应免疫 BD，如 CI 纯盾流专收「额外混伤+混穿」图！）。
- **⚠️ Patch 1.0.0 重大洗图纠偏（切勿被 0.4/0.5 旧视频误导！）**：
  - **`Omen of Chaotic Rarity`（图洗稀有度）、`Omen of Chaotic Quantity`（图洗数量）、`Omen of Chaotic Monsters`（图洗怪稀）、`Omen of Chaotic Effectiveness`（图洗效能）** 四大仪式洗图预兆自 **Patch 1.0.0 起已正式停止掉落（绝版）**！1.0 洗图完全回归「满 6 词 + 情感灌注 + 瓦尔批量分拣 + 3 合 1 升阶」。

## 五、1.0《瓦尔克拉斯征服者》全 17 枚活跃熔炉印记与领主血瓶 + 72 条专属血铸词缀池

### 5.1 全 17 枚活跃熔炉印记与领主血瓶精确规格表 (`currencyitems.datc64` + `poe2wiki`)

> **17 vs 18 实机核验注记**：`baseitemtypes.datc64` 共收录 18 个 `ConquerorsReforge*` ID，其中第 18 项 `Bloodstone of Sevira (ConquerorsReforgeVampireJewel)` 在 1.0.0 客户端 `currencyitems.datc64` 中描述为空白占位（暂未开放掉落），实际活跃流通为 **17 枚**（3 升级 + 4 普通 + 3 高阶 + 3 完美 + 4 领主血瓶）。另注：Patch **1.0.0c** 将 3 枚升级印记由 `Crimson Copper / Leather / Silver` 正式更名为 **`Sanguar Resin / Thread / Oil`**。

| 印记阶位 | 简中名 (`EN Name`) | 适用部位 | 物品等级 / 最低词缀等级 | 前/后缀限制 | 精确机制与来源 |
| :--- | :--- | :---: | :---: | :---: | :--- |
| 升级印记 (`Upgrading`) | **血兽树脂 (`Sanguar Resin`)** | 武器 / 箭袋 | `ilvl ≤ 35` / 无视物等升阶 | 前/后缀均可 | 不随机重骰，重铸后将被选词缀（含精华词！）**直接升级 `+1` 阶**并破裂；Act 1–3 征服者遭遇 |
| 升级印记 (`Upgrading`) | **血兽丝线 (`Sanguar Thread`)** | 护甲 / 腰带 | `ilvl ≤ 35` / 无视物等升阶 | 前/后缀均可 | 同上；护甲/腰带低物等开荒词缀定向升阶破裂 |
| 升级印记 (`Upgrading`) | **血兽油脂 (`Sanguar Oil`)** | 项链 / 戒指 | `ilvl ≤ 35` / 无视物等升阶 | 前/后缀均可 | 同上；饰品低物等定向升阶破裂 |
| 普通印记 (`Regular`) | **赤红之铁 (`Crimson Iron`)** | 武器 / 箭袋 | `ilvl ≤ 64` / 通用词缀池 | 仅限后缀 | 随机重骰为通用破裂后缀；Lv 30+ 城堡宝库 |
| 普通印记 (`Regular`) | **猩红之皮 (`Scarlet Hide`)** | 护甲 / 腰带 | `ilvl ≤ 64` / 通用词缀池 | 仅限后缀 | 随机重骰为通用破裂后缀；Lv 30+ 城堡宝库 |
| 普通印记 (`Regular`) | **赤红之金 (`Vermilion Gold`)** | 项链 / 戒指 | `ilvl ≤ 64` / 通用词缀池 | 仅限后缀 | 随机重骰为通用破裂后缀；Lv 30+ 城堡宝库 |
| 普通印记 (`Jewel`) | **原生血石 (`Raw Bloodstone`)** | **珠宝专用** | **无 ilvl 64 上限！** | **前/后缀均可！** | 唯一可用于终局珠宝的常规印记，随机重骰为通用破裂词缀；Lv 65+ 征服者遭遇 |
| 高阶印记 (`Greater`) | **血色之铁 (`Sanguine Iron`)** | 武器 / 箭袋 | 无上限 / **词缀等级 ≥ 35** | 仅限后缀 | 重铸后保底生成词缀等级 ≥ 35 的通用破裂后缀；Lv 65+ 城堡宝库 |
| 高阶印记 (`Greater`) | **无愈之皮 (`Incurable Hide`)** | 护甲 / 腰带 | 无上限 / **词缀等级 ≥ 35** | 仅限后缀 | 同上；护甲/腰带高阶破裂后缀 |
| 高阶印记 (`Greater`) | **纯黄之金 (`Auric Gold`)** | 项链 / 戒指 | 无上限 / **词缀等级 ≥ 35** | 仅限后缀 | 同上；饰品高阶破裂后缀 |
| 完美印记 (`Perfect`) | **君王之铁 (`Sovereign Iron`)** | 武器 / 箭袋 | 无上限 / **词缀等级 ≥ 50** | 仅限后缀 | 终局顶配武器/箭袋保底 Lv 50+ 高阶破裂后缀；Lv 75+ 城堡宝库 |
| 完美印记 (`Perfect`) | **不朽之皮 (`Undying Hide`)** | 护甲 / 腰带 | 无上限 / **词缀等级 ≥ 50** | 仅限后缀 | 终局顶配护甲/腰带保底 Lv 50+ 高阶破裂后缀；Lv 75+ 城堡宝库 |
| 完美印记 (`Perfect`) | **永恒之金 (`Eternal Gold`)** | 项链 / 戒指 | 无上限 / **词缀等级 ≥ 50** | 仅限后缀 | 终局顶配饰品保底 Lv 50+ 高阶破裂后缀；Lv 75+ 城堡宝库 |
| 领主血瓶 (`Bloodmark`) | **科马基血瓶 (`Bloodvial of Komaki`)** | 武器 / 箭袋 | Lv 75+ / **30 条专属血铸池** | 仅限后缀 | 击败卡鲁军阀拉科托 (`Laukoto`) 于 Morukoa 宝库获取；生成专属卡鲁血铸破裂后缀 |
| 领主血瓶 (`Bloodmark`) | **艾德拉血瓶 (`Bloodvial of Eldra`)** | 护甲 / 腰带 | Lv 75+ / **17 条专属血铸池** | 仅限后缀 | 击败艾兹麦军阀艾德拉 (`Eldra`) 于 Rathmire 宝库获取；生成专属艾兹麦血铸破裂后缀 |
| 领主血瓶 (`Bloodmark`) | **里斯瓦血瓶 (`Bloodvial of Rithva`)** | 项链 / 戒指 | Lv 75+ / **12 条专属血铸池** | 仅限后缀 | 击败马拉克斯军阀里斯瓦 (`Rithva`) 于 Lazarin 宝库获取；生成专属马拉克斯血铸破裂后缀 |
| 巅峰血瓶 (`Bloodmark`) | **塞维拉血瓶 (`Bloodvial of Sevira`)** | 项链 / 腰带 | Lv 75+ / **13 条专属血铸池** | 仅限后缀 | 击败 1.0 巅峰赛薇拉开启圣物室必掉；含 **法血药剂常驻 (`Legacy of <Utility Flask>`)** 逆天血铸词！ |

- **重铸台 (`Reforging Bench`) 三大核心做装铁律**：
  1. **多印记同铸但终身仅限 1 次**：可在同一件未破裂装备上打入多枚不同类型印记，在重铸台一次性全部转为破裂词缀；**但装备一旦已有破裂词缀，即永久不可再施加任何熔炉印记**。
  2. **终局「二次亵渎」超级技巧**：经重铸台转化后，装备获得 `Conquerors of Wraeclast` 属性图标——**该标记直接覆盖原有的 `Desecrated`（已亵渎）属性状态**，允许你在原本已留有深渊渎灵词缀的装备上**再次使用远古/保存骨头进行第二次深渊亵渎**！
  3. **升级印记去亵渎属性**：若使用升级印记 (`Sanguar Resin/Thread/Oil`) 将一条渎灵词缀破裂，重铸后该词缀不再被视为渎灵词缀。

### 5.2 四大领主血瓶全 72 条专属血铸词缀池 (`Bloodforged Modifiers` · Cargo `mods.domain=30`)

#### A. 科马基血瓶 (`Bloodvial of Komaki` · 武器/箭袋 · 30 条)

| 词缀 ID | 需求物等 | 血铸破裂后缀精确效果 (`poe2wiki` 1.0) |
| :--- | :---: | :--- |
| `ConquerorsBowAttacksRepeat1` | Lv 65 | Repeatable] [Attack]s have (15-25)% chance to [Repeat] an additional time |
| `ConquerorsBowNaturesArchonOnOvergrow1` | Lv 65 | (20-30)% chance to gain [Nature's Archon] when your Plants] Overgrow |
| `ConquerorsBowPoisonOnHit1` | Lv 65 | Always Poison on Hit with [Attack]s |
| `ConquerorsCasterPhysicalSpellsInflictBleed1` | Lv 65 | [Physical] [Spell] Hits] inflict [Bleeding] |
| `ConquerorsCrossbowLastBoltBleeds1` | Lv 65 | The final bolt of [Crossbow] [Attack]s inflicts [Bleeding] on [Hit] |
| `ConquerorsCrossbowMergingProjectiles1` | Lv 65 | (15-25)% chance to double [Projectile]s of [Merging] Skills |
| `ConquerorsDaggerAmbushingCorruptedBlood1` | Lv 65 | [Ambushing] Hits] inflict [Corrupted Blood] equal to (30-50)% of Damage |
| `ConquerorsDaggerEngulfInDarknessChaosSkills1` | Lv 65 | [Trigger] Engulf In Darkness on [Hit] with [Chaos] Skills |
| `ConquerorsGrantsSpendEnduranceChargeToTriggerCraterOnSlamLanding1` | Lv 65 | Spend an [Endurance Charge] if able when you [Slam] to [Trigger] Crater |
| `ConquerorsGrantsSpendFrenzyChargeToTriggerBuriedBladeOnHit1` | Lv 65 | Spend a [Frenzy Charge] if able when Hitting] an enemy to [Trigger] Buried Blade |
| `ConquerorsGrantsSpendPowerChargeToTriggerMoonbeamOnHit1` | Lv 65 | Spend a [Power Charge] if able when you [Hit] an enemy to [Trigger] Moonbeams |
| `ConquerorsGrantsTriggerAcceleratedGrowthOnDrench1` | Lv 65 | [Trigger] Accelerated Growth when you Drench] an enemy |
| `ConquerorsGrantsTriggerBoneShrapnelOnPin1` | Lv 65 | [Trigger] Bone Shrapnel when Pinning] an enemy |
| `ConquerorsGrantsTriggerElementalDischargeOnConsumeIgnite1` | Lv 65 | [Trigger] Elemental Discharge when you [Consume] [Ignite] |
| `ConquerorsGrantsTriggerFleshChunksOnKill1` | Lv 65 | [Trigger] Flesh Chunks on kill |
| `ConquerorsGrantsTriggerIceFragmentsOnHitVsFrozenEnemy1` | Lv 65 | [Trigger] Ice Fragments when you [Hit] a [Frozen] enemy |
| `ConquerorsGrantsTriggerImpalingBladeOnHeavyStun1` | Lv 65 | [Trigger] Impaling Blade when you [Heavy Stun] an enemy |
| `ConquerorsGrantsTriggerSkitteringStoneOnSlam1` | Lv 65 | [Trigger] Skittering Stone on [Slam] |
| `ConquerorsGrantsTriggerToxicPustuleOnPoison1` | Lv 65 | [Trigger] Toxic Pustule when you [Poison] an enemy |
| `ConquerorsMaceSlamsInflictImpales1` | Lv 65 | [Impales] (1-2) times on [Hit] with [Slam] Skills |
| `ConquerorsMeleeStrikesSplash1` | Lv 65 | [Strike]s deal [Splash Damage] |
| `ConquerorsQuarterstaffDazeOnHitChance1` | Lv 65 | (10-20)% chance to [Daze] on [Hit] |
| `ConquerorsQuarterstaffFreezeConsumption1` | Lv 65 | [Freeze] you inflict can be Consumed] +1 times before being removed |
| `ConquerorsSceptreAlliesGainRage1` | Lv 65 | （触发/专属技能加成，详见游戏内预览） |
| `ConquerorsSceptrePuppetMasterEffect1` | Lv 65 | (20-30)% increased Effect of [Puppet Master] |
| `ConquerorsSpearCorruptedBlood1` | Lv 65 | Inflicts [Corrupted Blood] equal to (25-35)% of [Physical] [Hit] Damage |
| `ConquerorsSwordVampiricSandDisks1` | Lv 65 | Your Sand Disks are Vampiric]；[Trigger] Blood Pool when your Sand Disks expire |
| `ConquerorsTalismanAllFormsLunarBlessing1` | Lv 65 | Lunar Blessing remains active in [Bear] and [Wyvern] Forms |
| `ConquerorsTalismanAllFormsWalkingCalamity1` | Lv 65 | Walking Calamity remains active in [Werewolf] and [Wyvern] Forms |
| `ConquerorsTrapExtractAdditionalImpale1` | Lv 65 | (25-40)% [Surpassing] chance to extract an additional [Impale] |

#### B. 艾德拉血瓶 (`Bloodvial of Eldra` · 护甲/腰带 · 17 条)

| 词缀 ID | 需求物等 | 血铸破裂后缀精确效果 (`poe2wiki` 1.0) |
| :--- | :---: | :--- |
| `ConquerorsBodyArmourAvoidArmourBreak1` | Lv 65 | 100% reduced [Armour Break] taken |
| `ConquerorsBodyArmourDexAppliesToEle1` | Lv 65 | (10-15)% of [Evasion Rating] also grants [Elemental Damage] reduction |
| `ConquerorsBodyArmourGainLifeAsEnergyShield1` | Lv 65 | [Gain] (5-10)% of maximum Life as Extra maximum [Energy Shield] |
| `ConquerorsBodyArmourHeartOfIce1` | Lv 65 | Grants Skill: Heart of Ice |
| `ConquerorsBodyArmourImmuneToCorruptedBlood1` | Lv 65 | [Corrupted Blood] cannot be inflicted on you |
| `ConquerorsBodyArmourManaRecoupFromEle1` | Lv 65 | (15-20)% of [Elemental Damage] taken [Recoup]ed as Life |
| `ConquerorsBodyArmourWitheringPresence1` | Lv 65 | Grants Skill: Withering Presence |
| `ConquerorsBootsDecompose1` | Lv 65 | Grants Skill: Decompose |
| `ConquerorsBootsImmuneToChill1` | Lv 65 | Immune to Chill |
| `ConquerorsBootsImmuneToFreeze1` | Lv 65 | Cannot be [Frozen] |
| `ConquerorsGlovesApplyHauntedOnBlind1` | Lv 65 | Inflict [Haunted] for 6 seconds on [Blind]ing an enemy |
| `ConquerorsGlovesBlindEffect1` | Lv 65 | (40-50)% increased [Blind] Effect |
| `ConquerorsGlovesCriticalCullingStrike1` | Lv 65 | [Critical] Strikes have [Culling Strike] |
| `ConquerorsGlovesPinConsumption1` | Lv 65 | [Pinned] you inflict on [Rare] or [Unique] targets can be Consumed] +1 time before being removed |
| `ConquerorsHelmetGainGloryOnWarcry1` | Lv 65 | Skills generate (3-5) [Glory] when you [Warcry] |
| `ConquerorsHelmetReducedCurseDuration1` | Lv 65 | [Curse] Skills have (-30-50)% increased Skill Effect Duration |
| `ConquerorsHelmetVampireShrines1` | Lv 65 | [Shrine] [Buffs] you gain become Vampiric Shrine] [Buffs] |

#### C. 里斯瓦血瓶 (`Bloodvial of Rithva` · 项链/戒指 · 12 条)

| 词缀 ID | 需求物等 | 血铸破裂后缀精确效果 (`poe2wiki` 1.0) |
| :--- | :---: | :--- |
| `ConquerorsAmuletBlindOnWarcry1` | Lv 65 | [Warcries] inflict [Blind] |
| `ConquerorsAmuletImpurty1` | Lv 65 | Grants Skill: Impurity |
| `ConquerorsAmuletNewDazeOnBlind1` | Lv 65 | （触发/专属技能加成，详见游戏内预览） |
| `ConquerorsAmuletSigilOfPower1` | Lv 65 | Grants Skill: Sigil of Power |
| `ConquerorsAmuletSpellslinger1` | Lv 65 | Grants Skill: Spellslinger |
| `ConquerorsAmuletUnleash1` | Lv 65 | Grants Skill: Unleash |
| `ConquerorsAmuletWarcrySkillLevels1` | Lv 65 | +(2-3) to Level of all [Warcry] Skill Gems |
| `ConquerorsMarakethRingBreakArmourOnStun1` | Lv 65 | [Break] (10-25)% of [Armour] on [Heavy Stun]ning an Enemy |
| `ConquerorsMarakethRingEnemyStormElementalResistance1` | Lv 65 | Enemies in your Storms] have -(25-15)% to all [Elemental] [Resistances] |
| `ConquerorsMarakethRingReservationEfficiency1` | Lv 65 | (5-10)% increased [Reservation] [Efficiency] of Skills |
| `ConquerorsMarakethRingSkillSpeedInStorm1` | Lv 65 | (10-12)% increased [Skill Speed] while in [Storm Skills] you use yourself |
| `ConquerorsMarakethRingWindSkillLevel1` | Lv 65 | +1 to Level of all [Wind] Skill Gems |

#### D. 塞维拉血瓶 (`Bloodvial of Sevira` · 项链/腰带 · 13 条，含法血常驻药效！)

| 词缀 ID | 需求物等 | 血铸破裂后缀精确效果 (`poe2wiki` 1.0) |
| :--- | :---: | :--- |
| `ConquerorsAmuletBloodGroundBoost1` | Lv 65 | Skills which can be boosted by [Elemental Ground Surfaces] can；also be [Boosted by Blood Ground] |
| `ConquerorsAmuletGainDarknessChaosSkills1` | Lv 65 | Gain 1 [Darkness] on [Hit] with [Chaos] Skills |
| `ConquerorsAmuletImpurty1` | Lv 65 | Grants Skill: Impurity |
| `ConquerorsAmuletOpeningStrikeLeech1` | Lv 65 | [Opening Blows] [Leech] 30% of [Physical] [Attack] Damage as Life |
| `ConquerorsAmuletUnleash1` | Lv 65 | Grants Skill: Unleash |
| `ConquerorsBeltAdditionalCharmSlot1` | Lv 65 | +1 [Charm] Slot |
| `ConquerorsBeltGrantsTriggerBloodNovaOnUsingLifeFlask1` | Lv 65 | [Trigger] Blood Nova when you use a Life Flask |
| `ConquerorsBeltLeftRingEffect1` | Lv 65 | (15-20)% increased bonuses gained from left Equipped Ring |
| `ConquerorsBeltMagebloodLegacy1` | Lv 65 | Legacy of Legacy of &lt;Utility Flask&gt; |
| `ConquerorsBeltPurityOfFire1` | Lv 65 | Grants Skill: Purity of Fire |
| `ConquerorsBeltPurityOfIce1` | Lv 65 | Grants Skill: Purity of Ice |
| `ConquerorsBeltPurityOfLightning1` | Lv 65 | Grants Skill: Purity of Lightning |
| `ConquerorsBeltRightRingEffect1` | Lv 65 | (15-20)% increased bonuses gained from right Equipped Ring |

## 六、PoE2 1.0 异界天赋树全览 (`Atlas Passive Tree` — 75 点核心树、三大异界大师与六大机制副树)

### 6.1 1.0 异界点数获取、多选基石与三大异界大师 (`Atlas Masters`) 规则

- **1.0.0 精简 75 点核心异界树 (`Core Atlas Tree`)**：重做并合并了冗杂旧节点，**点满整棵核心树仅需 `75` 点**；点数来源于先驱要塞内带图标的地图（击败带「远古词缀 `Ancient Modifiers`」的地图首领激活 `Precursor Relay`）及主线任务目标，可用点数远超 75 点，允许玩家跳过不喜欢的高难图快速满树！高区节点受最低区域等级约束。
- **六大赛季机制专精副树 (`Side Trees`)**：通过完成各机制枢纽周边的对应机制图获取基础点，击败对应巅峰首领每次获得 **`+3` 点**（**先祖秘藏例外**：击败 4 位先祖 Boss 每位直接奖励 **`+6` 点**！）。
- **多选自由切换基石 (`Multi-Choice Keystones`)**：1.0 异界树上的绝大多数基石与专精节点均支持**随时免费切换子选项**（但已分配点数本身不可退点洗掉）。
- **三大异界大师 (`Atlas Masters` — 随时免费切换 1 位，4 选 12 专精，可同行多选！)**：
  - **多里亚尼 (`Doryani's Science`)**：净化腐蚀枢纽解锁；专精腐化、精华腐化（1.0.0 `Archaic Corruption` 新增 13% 几率二次腐化精华）、阿兹莫里鬼灵影响稀有怪（`Dam the River`）、`Stitch the Flesh`（复活上限不超 6）与 `Head of the Snake`（巅峰 Boss 不可复活换高额增产）。
  - **希尔达 (`Hilda's Hunting`)**：西南角拜访希尔达营地、狩猎巨兽首领解锁；专精地图首领增产、流亡者与追梦暗金掉率。
  - **贾多 (`Jado's Spycraft`)**：完成异象图解锁；专精保险箱（1.0.0 `Stolen Relics` 改为华丽保险箱不被 `Intriguing Designs` 禁用）与 `Secrets of the Azmeri`（1.0.0 取代旧 `Eastern Knowledge`，击杀附身怪使玩家被 1 个鬼灵附身增强）。

### 6.2 全异界天赋树 47 个核心基石 (`All Atlas Keystones` — 核心树 + 六大副树)

| 所属天赋树 | 基石名称 (简中 / 英文) | 内部 ID | 1.0 精确效果与可选机制 |
| :---: | :--- | :--- | :--- |
| 核心树 (Core) | **隐秘之流** (`Unseen Rivers`) | `AtlasAzmeriSpiritNotable15` | 100% increased chance to encounter certain [Azmeri Spirit]s；Does not impact chance to encounter Sacred Spirits |
| 核心树 (Core) | **神圣树液** (`Sacred Sap`) | `AtlasAzmeriSpiritNotable16__` | Select a Sacred or Empowered [Azmeri Spirit]s Bonus |
| 核心树 (Core) | **随风而行** (`On the Wind`) | `AtlasAzmeriSpiritNotable17` | Select between faster or stable [Azmeri Spirit]s |
| 核心树 (Core) | **法里顿历史** (`History of the Faridun`) | `AtlasBiomeCityNotable10` | Faridun Cities] are also considered to be another Biome |
| 核心树 (Core) | **艾兹麦历史** (`History of the Ezomytes`) | `AtlasBiomeCityNotable11` | Ezomyte Cities] are also considered to be another Biome |
| 核心树 (Core) | **瓦尔历史** (`History of the Vaal`) | `AtlasBiomeCityNotable12` | Vaal Cities] are also considered to be another Biome |
| 核心树 (Core) | **沙漠专精** (`Desert Mastery`) | `AtlasBiomeDesertNotable4` | Select a bonus within Desert] Areas |
| 核心树 (Core) | **森林专精** (`Forest Mastery`) | `AtlasBiomeForestNotable4_` | Select a bonus within Forest] Areas |
| 核心树 (Core) | **草原专精** (`Grass Mastery`) | `AtlasBiomeGrassNotable4` | Select a bonus within Grass] Areas |
| 核心树 (Core) | **山地专精** (`Mountain Mastery`) | `AtlasBiomeMountainNotable4` | Select a bonus within Mountain] Areas |
| 核心树 (Core) | **沼泽专精** (`Swamp Mastery`) | `AtlasBiomeSwampNotable4` | Select a bonus within Swamp] Areas |
| 核心树 (Core) | **水域专精** (`Water Mastery`) | `AtlasBiomeWaterNotable4` | Select a bonus within Water] Areas |
| 核心树 (Core) | **选中之路** (`The Chosen Path`) | `AtlasContentTypeSelector1` | 100% increased chance of a certain content type |
| 核心树 (Core) | **精华探源** (`Essence Dowsing`) | `AtlasEssenceNotable11` | 100% increased chance to find certain [Essence] types |
| 核心树 (Core) | **腐化晶格** (`Corrupted Lattices`) | `AtlasEssenceNotable12` | Select a bonus when Corrupting Essence] Monsters |
| 核心树 (Core) | **水晶纹样** (`Crystalline Patterns`) | `AtlasEssenceNotable13` | 100% increased chance to find certain [Essence] types |
| 核心树 (Core) | **腐化灌输** (`Corrupted Infusion`) | `AtlasGenericKeystone1` | [Corrupted] [Waystone]s are [Corrupted] an additional time when used to traverse a Map |
| 核心树 (Core) | **不稳定的能量** (`Unstable Energies`) | `AtlasGenericKeystone2` | [Waystone]s have 25% more effect of Prefix Modifiers or 25% more effect of Suffix Modifiers when opening Maps |
| 核心树 (Core) | **生态圈变动** (`Ecological Shift`) | `AtlasGenericKeystone3` | 40% more chance of Random Extra Content]；20% less number of Monster Packs in your Maps |
| 核心树 (Core) | **演化蜂群** (`Evolving Throngs`) | `AtlasMagicMonsterNotable6` | Select a bonus for [Magic] [Pack]s |
| 核心树 (Core) | **霸主领域** (`Overlord's Domain`) | `AtlasMapBossNotable1_` | Add additional content to areas with [Powerful Map Boss]es |
| 核心树 (Core) | **霸主影响** (`Overlord's Influence`) | `AtlasMapBossNotable5` | Add additional content to areas with [Powerful Map Boss]es |
| 核心树 (Core) | **前方旅途** (`The Journey Ahead`) | `AtlasMonsterPackSizeSelector1` | Select between Pack Size, Effectiveness or Rarity |
| 核心树 (Core) | **宿敌崛起** (`Nemesis Rising`) | `AtlasRareNotable5` | Select a bonus for [Rare] Monsters |
| 核心树 (Core) | **传奇决斗** (`Legendary Duels`) | `AtlasRogueExilesNotable12` | [Rogue Exiles] have 100% increased chance to have certain types of uniques |
| 核心树 (Core) | **精良对手** (`Well-equipped Opponents`) | `AtlasRogueExilesNotable13` | [Rogue Exiles] have 100% increased chance to be using items requiring certain attributes |
| 核心树 (Core) | **神圣祝福** (`Divined Blessing`) | `AtlasShrinesNotable11` | 100% increased chance to encounter certain [Shrine]s |
| 核心树 (Core) | **传说对决** (`Fabled Showdown`) | `AtlasShrinesNotable4_` | Gain a [Shrine] bonus for [Map Boss]es |
| 核心树 (Core) | **石上鲜血** (`Blood on the Stones`) | `AtlasStoneCircleNotable6` | [Summoning Circle]s summon packs or a more powerful Boss |
| 核心树 (Core) | **工匠信条** (`Craftsman's Creed`) | `AtlasStrongboxNotable10` | Allows Blacksmith's, Armourer's and Basic] [Strongbox]es to roll Prefix Modifiers that cause dropped items to require particular Attributes |
| 裂隙 (Breach) | **唯一目的** (`Sole Purpose`) | `AtlasBreachNotable13` | Specialise in skills created by Ailith within [Breach] Hives；Versatility: 100% increased damage of skills created by Ailith within [Breach] Hives；Destruction: 50% increased number of skills created by Ailith within [Breach] Hives |
| 裂隙 (Breach) | **繁育计划** (`Breeding Program`) | `AtlasBreachNotable16` | 100% increased chance to find selected Wombgifts]；Lavish Wombgifts；Ornate Wombgifts；Banded Wombgifts；Signet Wombgifts |
| 裂隙 (Breach) | **撕开裂隙** (`Tear Open the Rift`) | `AtlasBreachNotable5` | Revealing Breach Strongholds] will add Modifiers to revealed Maps；Major Breach: Revealing Breach Strongholds] will consume an additional Breachstone if able to add Modifiers to revealed Maps；Minor Breach: Add a Modifier to one revealed Map |
| 裂隙 (Breach) | **塑造锁链** (`Shape the Chains`) | `AtlasBreachNotable6` | Select [Breach] Monster Bonus；Empower Rares: 30% increased [Effectiveness] of [Rare] [Breach] Monsters；Bolster Strength: [Breach]es have 20% reduced Pack Size; 20% increased [Effectiveness] of [Breach] Monsters；Grow Quantity: [Breach]es hav |
| 驱灵仪式 (Ritual) | **活力献祭** (`Invigorated Sacrifices`) | `AtlasRitualNotable2` | Alter the difficulty and rewards of [Ritual]s |
| 驱灵仪式 (Ritual) | **旅者之灾** (`Traveller's Woe`) | `AtlasRitualNotable6` | 100% increased chance to find certain [Ritual] types |
| 惊悸迷雾 (Delirium) | **噩梦循环** (`Recurring Nightmares`) | `AtlasDeliriumNotable10` | Adjust the way Delirium Fog] spreads from [Grand Mirror]s throughout the world |
| 先祖秘藏 (Expedition) | **耕耘海洋** (`Cultivate the Sea`) | `AtlasExpeditionNotable1` | Ocean] and Island Areas are also considered to be another Biome；Water；Mountain；Grass；Forest；Swamp；Desert |
| 先祖秘藏 (Expedition) | **孤注一掷** (`Double or Nothing`) | `AtlasExpeditionNotable2_` | Adjust how Verisium Remnants within Expeditions and Grand Expeditions add Runic Modifiers] to future Remnants；Double: Verisium Remnants have +25% chance to add an additional Runic Modifier in Map；Nothing: Will not add Runic Modifiers；Defaul |
| 先祖秘藏 (Expedition) | **精算投资** (`Calculated Investment`) | `AtlasExpeditionNotable6` | Select an additional bonus for Runic Modifiers]；Power: 25% chance Verisium Remnants count as affected by a Power Rune；Experience: 5% increased Experience from Monsters per Runic Modifier；Quantity: 1% increased Quantity of Items dropped by M |
| 先祖秘藏 (Expedition) | **稳步发展** (`Steady Development`) | `AtlasExpeditionNotable7_` | Add an Explosive or Verisium Remnant to Expeditions；Remnant；Explosive |
| 先祖秘藏 (Expedition) | **战略优势** (`Strategic Advantage`) | `AtlasExpeditionNotable8` | Improve Explosives used within Expeditions and Grand Expeditions；Speed: Explosives only wait for 50% of Monsters to be slain before continuing；Impact: Runic Monsters spawn with an additional 20% of Life missing |
| 先祖秘藏 (Expedition) | **领土扩张** (`Expanding Territory`) | `AtlasExpeditionNotable9_` | Select additional Verisium Remnant or Expedition chance；Remnants: 10% chance for an additional Verisium Remnant Encounter；Expeditions: 25% increased chance of Expedition Encounters |
| 深渊 (Abyss) | **深坑主宰** (`Lord of the Pit`) | `AtlasAbyssNotable14__` | Manipulate [Abyss] Pits throughout Areas |
| 深渊 (Abyss) | **力量平衡** (`Balance of Power`) | `AtlasAbyssNotable8` | Select an [Abyss] Faction to always encounter |
| 深渊 (Abyss) | **污秽宝藏** (`Vile Treasures`) | `AtlasAbyssNotable9` | 50% increased chance to find Abyssal Items |
| 瓦尔神庙 (Incursion) | **阿兹里资产** (`Atziri's Assets`) | `AtlasIncursionNotable10` | Atziri's Vault will contain an additional reward |

### 6.3 裂隙专精副树大点 (`Breach Atlas Notables` · 12 个)

| 大点名称 (简中 / 英文) | 精确词缀效果 (`poe2wiki` 1.0) |
| :--- | :--- |
| **反应蜂籽** (`Reactive Hiveseeding`) | Completing [Breach]es has a 10% chance to add a Hive to a nearby map |
| **血肉之花** (`Flesh Flower`) | Killing Vruun will allow you to return his Head to The Genesis Tree；to unlock the Grasping Orchid |
| **多样控制** (`Diverse Control`) | The Genesis Tree has 2 extra passive points for each Womb |
| **挑衅虫群** (`Provoke the Swarm`) | Ailith gains skills which can summon additional [Breach] Monsters；25% increased number of skills created by Ailith within [Breach] Hives |
| **现实创伤** (`Reality Wound`) | Unstable [Breach]es take 10 additional seconds to collapse after timer is filled |
| **风险时刻** (`Moment of Risk`) | Unstable [Breach]es spawn 2 additional [Rare] Monsters when Stabilised；Wombgifts] have 5% chance to drop one Level higher per Explicit Modifier on the Map |
| **增长财富** (`Growing Wealth`) | The Genesis Tree has 5 extra passive points for the Currency Womb |
| **精华转移** (`Essence Transference`) | Essences] near [Breach]es or in areas with Hives have 20% chance to gain an Essence of the Breach |
| **精致设计** (`Exquisite Design`) | The Genesis Tree has 5 extra passive points for the Amulet Womb |
| **肿胀虫巢** (`Swelling Hives`) | [Breach] Hives have an additional wave of Hiveborn Monsters |
| **狂乱侵袭** (`Frantic Invasion`) | Unstable [Breach]es have 100% increased chance to contain Vruun, Marshal of Xesht |
| **锁链研究** (`Study the Chains`) | Vruun, Marshal of Xesht has 50% increased chance to drop [Lineage Supports] |

### 6.4 驱灵仪式专精副树大点 (`Ritual Atlas Notables` · 20 个)

| 大点名称 (简中 / 英文) | 精确词缀效果 (`poe2wiki` 1.0) |
| :--- | :--- |
| **迷雾之嗣** (`From the Mists`) | [Ritual]s contain an additional pack of Wildwood Monsters |
| **远古仇怨** (`Ancient Enmities`) | 25% increased Tribute from [Spirit-Influenced] or [Possessed] Monsters Sacrificed at Ritual Altars]；[Azmeri Spirit]s prefer to materialise within Ritual Circles] |
| **召来未见之物** (`Bring Forth the Unseen`) | Ritual Altars] have 15% chance to be built on [Summoning Circle]s, summoning an additional Boss when activated |
| **皇家什一税** (`Royal Tithe`) | 15% increased progress towards an Audience With The King] when offering Tribute |
| **祈祷与誓约** (`Prayer and Pledge`) | 10% of Tribute spent also provides progress towards an Audience With The King] |
| **绵延吟唱** (`Ongoing Chants`) | The [Rite of the Nameless] lasts 1 additional map |
| **暗影集会** (`Umbral Gathering`) | [Rite of the Nameless] Map options have a 20% chance to have an additional Modifier |
| **慷慨奉献** (`Magnanimous Offerings`) | Rerolling Favours at Ritual Altars] has 20% chance to be a Free Reroll] |
| **死亡即献祭** (`In Death, All is Given`) |  |
| **神秘仪式** (`Mysterious Rites`) | [Ritual]s have a 8% chance to be the Queen's Ritual；The Queen's Ritual has more Favours to choose from；The Queen's Ritual has 10 additional [Omen]s in the first set of Favours；The Queen's Ritual has an additional Idol from the Queen |
| **无名者时刻** (`Hour of the Nameless`) | The Rite of the Nameless can rarely offer specific valuable Unique Items |
| **活力献祭：反复** (`Invigorated Sacrifices: Repetition`) | Revived monsters from [Ritual]s have 5% reduced penalty to Tribute granted |
| **活力献祭：悔悟** (`Invigorated Sacrifices: Contrition`) | Skills from Ritual Altars] deal 50% increased Damage；Ritual Altars] offer 10% increased number of Favours |
| **活力献祭：忏悔** (`Invigorated Sacrifices: Attrition`) | Revived monsters from [Ritual]s have 20% increased [Toughness]；and 10% increased Damage for each time they have been Revived；Revived monsters from [Ritual]s have 50% reduced penalty to Tribute granted |
| **弥漫黑暗** (`Spreading Darkness`) | Unique Items have 50% chance to be specific item types, depending on the type of Ritual:；- Contaminated: Weapons and Offhands；- Infested: Body and Boots；- Sapping: Gloves and Rings；- Smothered: Helmets and Amulets；- Tainted: Belts, Charms and Flasks |
| **诱惑供奉** (`Tempting Offers`) | Ritual Altars] allow rerolling Favours an additional time |
| **暗影重生** (`Reborn in Shadow`) | Revived Monsters from Ritual Altars] have 40% increased chance to be [Magic]；Revived Monsters from Ritual Altars] have 40% increased chance to be [Rare] |
| **双界的间隙** (`Between Two Worlds`) | Ritual Altars] spawn a [Wildwood Wisp] |
| **耐心的奉献** (`Patient Devotion`) | Favours Deferred at Ritual Altars] in your Maps reappear 50% sooner；Deferring Favours at Ritual Altars] in your Maps costs 50% reduced Tribute |
| **异变信仰** (`Altered Faith`) | Ritual Tablets also provide 15% increased Rarity of Items Dropped to [Ritual] Monsters；10% reduced [Toughness] of [Ritual] Monsters from randomly appearing Ritual Altars in your Maps |

### 6.5 惊悸迷雾专精副树大点 (`Delirium Atlas Notables` · 16 个)

| 大点名称 (简中 / 英文) | 精确词缀效果 (`poe2wiki` 1.0) |
| :--- | :--- |
| **镜子……那些镜子！** (`The mirrors... the mirrors!`) | 50% increased [Fracturing Mirrors] manifested within Delirium Fog] |
| **这关于我……还是你？** (`Is this about me... or you?`) | Megalomaniac Jewels found have a 10% chance to allocate 3 notable passive skills；Simulacrum Splinters can drop from [Delirium] Monsters in level 75+ Map Areas |
| **我现在看清了你的真面目！** (`I see your true nature now!`) | Delirium Fog] may now manifest Shards] which add an additional Boss to the [Map Boss] arena or a guaranteed [Grand Mirror] |
| **你真觉得你自由了？** (`You thought you were free?`) | 25% chance for an additional Simulacrum when Delirium Fog] is spread from [Grand Mirror]s |
| **无处可藏……** (`There's nowhere to hide...`) | [Delirium] Fog always spreads to all maps surrounding Simulacrums |
| **你确定你想这么做？** (`Are you sure you want to do that?`) | Tablets] have double Effect in areas with a [Grand Mirror] |
| **我知道你儿时的恐惧……** (`I know your childhood fears...`) | [Liquid Emotion]s found have a 20% chance to be [Ancient Liquid Emotions]；25% increased [Liquid Emotion]s dropped by Monsters |
| **你再也吓不倒我了！** (`You can't scare me anymore!`) | [Unique] Monsters have a chance to drop Potent Emotions when slain within Delirium Fog]:；5% chance for Humanoids] to drop Potent Liquid Melancholy；5% chance for Beasts] to drop Potent Liquid Ferocity；5% chance for Constructs] to drop Potent Liquid Contempt |
| **你就这点本事吗？** (`Is that the best you've got?!`) | 50% increased chance to manifest additional Escalation Shards] within Delirium Fog] |
| **苏醒也无法逃离这梦魇。** (`You can't just wake up from this one.`) | Delirium Fog] dissipates 30% slower |
| **我不畏惧你！** (`I'm not afraid of you!`) | [Delirium] Bosses in your Maps drop 100% increased Simulacrum Splinters；[Delirium] Bosses in your Maps have 50% increased maximum Life |
| **来啊！面对我！** (`Come on! Face me!`) | 25% increased chance to manifest additional [Unique] Boss Shards] within Delirium Fog]；Slaying [Unique] Monsters pauses the [Delirium] Mirror Timer for 10 seconds |
| **滚出我的脑袋！** (`Get out of my head!`) | Magic Monsters within Delirium Fog] have 25% chance to have an additional [Delirium] Modifier |
| **这些恶魔，全都是你自己的……** (`These demons are all your own...`) | Rare Monsters always Manifest [Delirium] Demons when within Fog |
| **不是很诱人吗？** (`Isn't it tempting?`) | Currency which drops from [Delirium] Monsters in your Maps is stolen by the Map Boss；Each stolen Currency has a +20% chance to be Duplicated upon defeating the Map Boss if under the effects of [Delirium] |
| **我不再是孤身一人！** (`I'm not alone anymore!`) | [Azmeri Spirit]s within Delirium Fog] manifest a Fracturing Mirror] every 10 seconds |

### 6.6 先祖秘藏与航海专精副树大点 (`Expedition Atlas Notables` · 6 个)

| 大点名称 (简中 / 英文) | 精确词缀效果 (`poe2wiki` 1.0) |
| :--- | :--- |
| **播撒种子** (`Sown Seeds`) | Runic Monsters have 50% increased chance to drop Logbooks per Runic Modifier] |
| **直面过往** (`Face the Past`) | The Tomb of the Fallen Knight can be found in Expeditions |
| **获得动力** (`Gaining Traction`) | Verisium Remnants have 50% increased Monster Rarity per Remnant Completed in Area |
| **任务继续** (`The Quest Continues`) | Grand Expeditions may have up to 3 Modifiers；Grand Expeditions have +1 Area Level |
| **碰碰运气？** (`Feeling Lucky?`) | Farrow now sells Liquid Verisium in exchange for Verisium |
| **隐秘野心** (`Buried Ambition`) | Expeditions may now contain Verisium Sentries |

### 6.7 深渊专精副树大点 (`Abyss Atlas Notables` · 25 个)

| 大点名称 (简中 / 英文) | 精确词缀效果 (`poe2wiki` 1.0) |
| :--- | :--- |
| **惊扰虫群** (`Stir the Swarm`) | 5% chance on completing [Abyss]es in your Maps for a nearby map to be Overrun by the Abyssal |
| **恐怖遗物** (`Ghastly Relics`) | Large [Abyss]al Chests from the final Pit are instead an Abyssal [Strongbox] |
| **源之祝福** (`Blessing of the Source`) | Heart of the Well Jewels found have a 5% chance to have an additional Desecrated Modifier] |
| **来自深渊** (`From Below`) | [Abyss]es contain an additional Pit |
| **幽暗深处** (`Dark Depths`) | [Abyss]es have a 30% chance to contain 2 additional Pits；[Abyss]es have a 20% chance to contain 3 additional Pits；[Abyss]es have a 10% chance to contain 4 additional Pits |
| **深坑主宰：增生** (`Lord of the Pit: Proliferation`) | [Abyss] Pits are scattered throughout Areas with Abysses |
| **深坑主宰：搅动** (`Lord of the Pit: Agitation`) | [Abyss]al Monsters have 10% increased Effectiveness] for each closed Pit, up to 100% |
| **深坑主宰：延伸** (`Lord of the Pit: Extension`) | [Abyss]es have a 20% chance to contain an additional Abyss |
| **异样憎恶** (`Strange Aversions`) | [Abyss]al Factions now only have different types of chests:；- Ulaman may have Currency Chests；- Kurgal may have Weapons Chests；- Amanamu may have Armour Chests；- Any Faction may have Basic and Jewellery Chests |
| **腐烂骸骨** (`Rotting Bones`) | 25% increased chance to find Ancient [Desecrate]d Currency |
| **邪恶武装** (`Armaments of Evil`) | Tier 5 [Rare] [Equipment] dropped by [Abyss]al monsters have a Desecrated Modifier] |
| **无尽战争** (`Endless War`) | 50% chance on completing Overrun [Abyss]es for an adjacent map to be Overrun by the Abyssal |
| **深渊之怒** (`Abyssal Ire`) | 25% chance for [Abyssal Depths] in Level 78+ Areas to contain a Boss；25% chance for an Ulaman pit near the [Map Boss] to have the Incubator Queen |
| **接近地表** (`Close to the Surface`) | Explicit Modifiers on your [Waystone]s apply to [Abyss]al Depths in the Map area |
| **蔓生裂隙** (`Sprawling Rupture`) | [Abyss]es spawn 25% increased Monsters |
| **不洁影响** (`Unholy Influence`) | 100% increased chance for [Abyss]al monsters to have [Abyssal Modifiers]；100% increased chance for [Abyss]al monsters to have Lichborn Modifiers |
| **黑暗血脉** (`Dark Bloodlines`) | [Abyss] Pits have 25% chance to spawn all Monsters as at least Magic；[Abyss] Cracks have 25% chance to spawn all Monsters as at least Magic |
| **亡灵阴影** (`Shadow of Undeath`) | 50% increased chance of Essences] being influenced by [Abyss]es；50% increased chance of [Rogue Exiles] being influenced by [Abyss]es |
| **力量平衡：阿曼娜姆** (`Balance of Power: Amanamu`) | [Abyss]al monsters are loyal to Amanamu |
| **力量平衡：古加尔** (`Balance of Power: Kurgal`) | [Abyss]al monsters are loyal to Kurgal |
| **力量平衡：乌拉曼** (`Balance of Power: Ulaman`) | [Abyss]al monsters are loyal to Ulaman |
| **力量平衡：混乱** (`Balance of Power: Anarchy`) | [Abyss]al monsters may be loyal to any faction |
| **污秽宝藏：眼目** (`Vile Treasures: Eyes`) | 50% increased chance to find [Abyssal Eye]s |
| **污秽宝藏：预兆** (`Vile Treasures: Omens`) | 50% increased chance to find Abyss [Omen]s |
| **污秽宝藏：血脉辅助** (`Vile Treasures: Lineage Supports`) | 50% increased chance to find Abyss [Lineage Supports] |

### 6.8 瓦尔神庙专精副树大点 (`Incursion / Atziri's Temple Atlas Notables` · 22 个)

| 大点名称 (简中 / 英文) | 精确词缀效果 (`poe2wiki` 1.0) |
| :--- | :--- |
| **训练与准备** (`Training and Preparation`) | Atziri's Temple has +1 Area Level |
| **阿兹里资产：贡品** (`Atziri's Assets: Offerings`) | Vaal] [Unique] Item |
| **阿兹里资产：设计** (`Atziri's Assets: Designs`) | Medallion] |
| **阿兹里资产：财富** (`Atziri's Assets: Wealth`) | [Temple Currency] |
| **阿兹里资产：传家宝** (`Atziri's Assets: Heirlooms`) | 20% chance of an extra Atziri [Unique] |
| **血祭法衣** (`Bloodrite Vestments`) | Atziri's Vault will drop a Sacrificial Regalia |
| **领土财富** (`Territorial Wealth`) |  |
| **军事增援** (`Military Reinforcements`) | 50% increased chance [Vaal Beacon]s summon additional Monsters |
| **女王祭品** (`Offerings to the Queen`) | 50% chance [Rare] [Vaal Beacon] chests contain an additional random [Temple Currency] Item；25% chance [Vaal Beacon] [Unique] Monsters drop an additional random [Temple Currency] |
| **忠诚门卫** (`Loyal Gatekeepers`) | 50% chance [Vaal Beacon] [Unique] Monsters have an Essence] Modifier |
| **帝国财富** (`Riches of the Empire`) | [Temple Currency] found inside the Temple has 15% chance to be duplicated |
| **高效动脉** (`Efficient Arteries`) | 15% increased effect of Room Temple Modifiers from Rooms with 4 adjacent rooms |
| **巡逻军团** (`Patrolling Legions`) | 20% chance [Vaal Beacon] [Unique] Monsters are added to the Area for each [Vaal Beacon] in an Area |
| **失落筑师** (`The Lost Architect`) | [Zantipi's Medallion] can be found from [Unique] Monsters in the Temple |
| **窃取权威** (`Stolen Authority`) | 35% increased [Medallions] found |
| **夏波卡多的阴谋** (`Xipocado's Machinations`) | 1% increased effect of Room Temple Modifiers for each different Room in the Temple |
| **力量中继** (`Power Relays`) | 10% increased effect of Room Temple Modifiers |
| **超凡进展** (`Transcendent Progress`) | Temple Rooms may now be upgraded to Tier 4 |
| **远古秘密** (`Secrets of the Ancients`) | Adds Terraforming Research [Restricted Room]s which add [Biome] Bonuses to the Temple |
| **受护宝藏** (`Protected Treasures`) | [Restricted Room]s have 50% chance to contain additional chests or drop additional items |
| **王权特权** (`Royal Prerogative`) | [Restricted Room]s have 15% chance to avoid Destabilisation] |
| **扩展设计** (`Expanded Designs`) | Defeating the Architect allows placement of an additional [Restricted Room] |

### 6.9 核心异界树高价值必读大点集群 (`Core Atlas Tree Key Clusters`)

#### 碑牌与引路石集群 (`Precursor Tablets & Waystones`)（30 个）

| 大点名称 (简中 / 英文) | 精确词缀效果 |
| :--- | :--- |
| **工业改进** (`Industrial Improvements`) | An additional [Tablet] may be used on City] Maps |
| **山地专精：石板** (`Mountain Mastery: Tablets`) | 50% increased Quantity of Tablets] found in Mountain] Areas |
| **光耀的引路石** (`Radiant Waystones`) | 10% increased Quantity of [Waystone]s dropped by [Map Boss]es |
| **中央地貌改造者** (`Central Terraformer`) | Arbiter drops an additional [Corrupted] [Rare] Tablets] |
| **好运之路** (`Fortunate Path`) | 100% increased [Rarity] of [Waystone]s found |
| **条条大路** (`The High Road`) | 10% chance for [Waystone]s found in your Maps to be [Rare] and [Corrupted] |
| **艰辛的旅途** (`Grueling Journey`) | 2% increased effect of Explicit Modifiers on your [Waystone]s for each Explicit Modifier |
| **岔路遍地** (`Constant Crossroads`) | 10% increased Quantity of [Waystone]s found |
| **先驱的影响** (`Precursor Influence`) | 30% increased Quantity of Tablets] found |
| **力量的残骸** (`Remnants of Power`) | 20% chance for double effect of Explicit Modifiers on Tablets] |
| **神秘强化** (`Enigmatic Intensification`) | 3% increased effect of Explicit Modifiers on your [Waystone]s for each [Tablet] affecting Map area |
| **霸主珍藏** (`Overlord's Hoard`) | Overseer Precursor Tablets also provide 20% increased Rarity of Items Dropped to the Map Boss |
| **道途守护** (`Pathkeepers`) | 15% increased Quantity of [Waystone]s dropped by [Map Boss]es |
| **竞争性考古** (`Competitive Archaeology`) | 5% chance for [Rogue Exiles] to drop an additional [Tablet] |
| **竞争探险者** (`Competing Explorers`) | 10% chance for [Rogue Exiles] to drop an additional [Waystone] |
| **符文之主** (`Lord of the Runes`) | Overseer Tablets also provide 20% increased Effectiveness] to [Summoning Circle] Bosses |
| **受控天气** (`Controlled Climates`) | 5% increased effect of Explicit Modifiers on Tablets] for each Tablet affecting Map area |
| **万古统治** (`Eons of Domination`) | Overseer Precursor Tablets can drop from [Powerful Map Boss]es |
| **未触景观** (`Untouched Landscapes`) | 50% increased Quantity of Tablets] found；15% reduced Quantity of Tablets] found for each Tablet affecting Map area |
| **考古兴趣** (`Archaeological Interest`) | 15% increased Quantity of Tablets] found；10% increased Quantity of [Waystone]s dropped by [Map Boss]es |
| **传播秘密** (`Propagating Secrets`) | 8% increased Quantity of Tablets] found for each Tablet affecting Map area |
| **专业搜集者** (`Specialised Seeker`) | Tablets] also provide 10% increased Rarity of Items Dropped to；Monsters from their mechanic |
| **逆转录** (`Reverse Transcription`) | Your Tablets] may be upgraded to Rare and have +1 Maximum Modifier |
| **部分翻译** (`Partial Translation`) | Your Tablets] may be upgraded to Rare and have +1 Maximum Modifier |
| **皮实顽石** (`Curiously Durable Stone`) | 8% chance to not consume [Tablet] uses when opening Maps |
| **万古污染** (`Eons of Contamination`) | Irradiated Precursor Tablets may now be found |
| **世界之巅** (`Atop the World`) | 33% increased Precursor Tower] reveal radius；10% increased Quantity of [Waystone]s dropped by [Map Boss]es |
| **神秘强化** (`Enigmatic Intensification`) | 3% increased effect of Explicit Modifiers on your [Waystone]s for each [Tablet] affecting Map area |
| **珍贵路径** (`Valuable Paths`) | 50% increased [Rarity] of [Waystone]s found；10% increased Quantity of [Waystone]s dropped by [Map Boss]es |
| **风险与回报** (`Risk and Reward`) | 2% increased Rarity of Items Dropped by Monsters per Explicit Modifier on the Map |

#### 地图首领与巅峰增产集群 (`Map Boss & Citadel/Fortress`)（26 个）

| 大点名称 (简中 / 英文) | 精确词缀效果 |
| :--- | :--- |
| **惨痛的教训** (`Brutal Lessons`) | [Map Boss]es grant 50% increased Experience |
| **超越现实** (`Beyond Reality`) | Areas with [Powerful Map Boss]es have 30% chance to contain [Corruption] when entered |
| **失传秘艺** (`Lost Techniques`) | Arbiter has 10% chance to drop a valuable Gem |
| **模块化仆从** (`Modular Servant`) | Arbiter has 10% chance to drop a valuable Socket Currency |
| **历史见证人** (`Witness to History`) | [Pinnacle Boss]es have 20% chance to drop an additional [Unique] item |
| **光明的吸引** (`Drawn to the Light`) | Areas with [Powerful Map Boss]es contain an additional [Azmeri Spirit] |
| **王者之享** (`Fit for a King`) | 15% increased [Rarity] of Items dropped by [Map Boss]es |
| **战利品** (`Spoils of War`) | 15% increased Quantity of Items dropped by [Map Boss]es |
| **上古遗物** (`Ancient Relics`) | 25% increased [Rarity] of Items dropped by the Arbiter |
| **年迈水手的把戏** (`Old Pirate's Trick`) | Areas with [Powerful Map Boss]es contain an additional [Strongbox] |
| **定向崇拜** (`Directed Worship`) | Areas with [Powerful Map Boss]es contain an additional [Shrine] |
| **有条不紊的军势** (`Organised Forces`) | Non-Irradiated] Areas with [Powerful Map Boss]es have +1 Level |
| **水晶国度** (`Crystal Realm`) | Areas with [Powerful Map Boss]es contain an additional Essence] |
| **瓦尔回忆** (`Memories of the Vaal`) | 15% chance for the Sealed Vault Boss to drop an extra [Anomaly Map] Lineage Support] |
| **马拉克斯回忆** (`Memories of the Maraketh`) | 15% chance for the Sacred Reservoir Boss to drop an extra [Anomaly Map] Lineage Support] |
| **艾兹麦回忆** (`Memories of the Ezomytes`) | 15% chance for the Derelict Mansion Boss to drop an extra [Anomaly Map] Lineage Support] |
| **卡鲁回忆** (`Memories of the Karui`) | 15% chance for the Jade Isles Boss to drop an extra [Anomaly Map] Lineage Support] |
| **霸主领域：精华** (`Overlord's Domain: Essence`) | Areas with [Powerful Map Boss]es contain an additional Essence] |
| **霸主领域：召唤法阵** (`Overlord's Domain: Summoning Circle`) | Areas with [Powerful Map Boss]es contain a [Summoning Circle] |
| **霸主领域：盗贼流放者** (`Overlord's Domain: Rogue Exile`) | Areas with [Powerful Map Boss]es contain an additional [Rogue Exile] |
| **王者之享** (`Fit for a King`) | 20% increased [Rarity] of Items dropped by [Map Boss]es |
| **难得之宝** (`Hard-Won Treasures`) | 15% increased Quantity of Items dropped by [Map Boss]es |
| **霸主影响：保险箱** (`Overlord's Influence: Strongbox`) | Areas with [Powerful Map Boss]es contain an additional [Strongbox] |
| **霸主影响：神龛** (`Overlord's Influence: Shrine`) | Areas with [Powerful Map Boss]es contain an additional [Shrine] |
| **霸主影响：阿兹莫里之灵** (`Overlord's Influence: Azmeri Spirit`) | Areas with [Powerful Map Boss]es contain an additional [Azmeri Spirit] |
| **灾变之后** (`Cataclysm's Wake`) | Areas with [Powerful Map Boss]es have 20% chance to contain [Corruption] when entered |

#### 保险箱、精华与神龛集群 (`Strongboxes, Essences & Shrines`)（59 个）

| 大点名称 (简中 / 英文) | 精确词缀效果 |
| :--- | :--- |
| **能量爆发** (`Burst of Energy`) | [Possessed] Essence] Monsters release Spirits] on death |
| **巨型水晶** (`Massive Crystals`) | 25% chance for Essence] Monsters to have double [Pack] Size |
| **神秘炼金术** (`Inexplicable Alchemy`) | Exalted Orbs may be used to add an additional Essence] to Essence Monsters |
| **精华探源：躯体** (`Essence Dowsing: Body`) | 100% increased chance for Essences] found in your Maps to add Life modifiers |
| **精华探源：心智** (`Essence Dowsing: Mind`) | 100% increased chance for Essences] found in your Maps to add Mana modifiers |
| **精华探源：强化** (`Essence Dowsing: Enhancement`) | 100% increased chance for Essences] found in your Maps to add [Armour], [Evasion] and [Energy Shield] modifiers |
| **精华探源：磨损** (`Essence Dowsing: Abrasion`) | 100% increased chance for Essences] found in your Maps to add [Physical] modifiers |
| **精华探源：烈焰** (`Essence Dowsing: Flames`) | 100% increased chance for Essences] found in your Maps to add [Fire] modifiers |
| **精华探源：寒冰** (`Essence Dowsing: Ice`) | 100% increased chance for Essences] found in your Maps to add [Cold] modifiers |
| **精华探源：雷霆** (`Essence Dowsing: Electricity`) | 100% increased chance for Essences] found in your Maps to add [Lightning] modifiers |
| **精华探源：毁灭** (`Essence Dowsing: Ruin`) | 100% increased chance for Essences] found in your Maps to add [Chaos] modifiers |
| **腐化晶格：稳定囚笼** (`Corrupted Lattices: Stable Prison`) | Corrupting Essence] Monsters cannot immediately release them and will always change their Essences |
| **腐化晶格：复制** (`Corrupted Lattices: Duplication`) | Corrupted Essence] Monsters have 25% chance to be Duplicated when released |
| **腐化晶格：深度腐化** (`Corrupted Lattices: Deepened Corruption`) | Corrupting Essence] Monsters Corrupts them an additional time |
| **腐化晶格：血肉破裂** (`Corrupted Lattices: Ruptured Flesh`) | When Corrupting [Rare] Essence] Monsters immediately releases them they are instead immediately killed |
| **水晶纹样：战斗** (`Crystalline Patterns: Battle`) | 100% increased chance for Essences] found in your Maps to add [Attack] modifiers |
| **水晶纹样：巫术** (`Crystalline Patterns: Sorcery`) | 100% increased chance for Essences] found in your Maps to add Caster] modifiers |
| **水晶纹样：迅捷** (`Crystalline Patterns: Alacrity`) | 100% increased chance for Essences] found in your Maps to add Speed modifiers |
| **水晶纹样：无限** (`Crystalline Patterns: Infinite`) | 100% increased chance for Essences] found in your Maps to add [Attribute] modifiers |
| **水晶纹样：寻觅** (`Crystalline Patterns: Seeking`) | 100% increased chance for Essences] found in your Maps to add [Critical] modifiers |
| **水晶纹样：奢华** (`Crystalline Patterns: Opulence`) | 100% increased chance for Essences] found in your Maps to add [Rarity] modifiers |
| **水晶纹样：号令** (`Crystalline Patterns: Command`) | 100% increased chance for Essences] found in your Maps to add [Ally] modifiers |
| **被囚巨兽** (`Imprisoned Monstrosities`) | [Rare] Essence] Monsters have a 40% increased chance of [Monster Modifier]s |
| **被困下属** (`Trapped Subordinate`) | Essence] Monster [Pack]s have a 50% increased chance to have an Additional Rare Monster] |
| **宏大图景** (`Greater Pattern`) | Minions of Essence] Monsters are Empowered]；2% chance for minions of Essence] Monsters to drop a random Greater Essence |
| **多维晶格** (`Multi-Dimensional Lattice`) |  |
| **完美图景** (`Flawless Patterns`) | 30% increased chance to find Perfect Essences] |
| **蔓生晶体** (`Crystalline Overgrowth`) | Essence] Monsters have 15% chance to have an additional Essence |
| **捕人陷阱** (`Man Trap`) | 10% chance for Essence] Monsters to be [Rogue Exiles] |
| **强化能量** (`Intensifying Energies`) | Essence] Monsters have 10% Surpassing] chance to have an；additional Essence per Explicit Modifier on the Map |
| **未知祭品** (`Offerings to the Unknown`) | 20% increased Rarity of Items Dropped [Shrine] Worshippers] |
| **神圣祝福：寻宝神龛** (`Divined Blessing: Seeking Shrine`) | 100% increased chance for [Shrine]s to be [Seeking Shrine]s |
| **神圣祝福：启迪神龛** (`Divined Blessing: Enlightening Shrine`) | 100% increased chance for [Shrine]s to be [Enlightening Shrine]s |
| **神圣祝福：隐忍神龛** (`Divined Blessing: Gloom Shrine`) | 100% increased chance for [Shrine]s to be [Gloom Shrine]s |
| **季节祝福** (`Seasonal Blessing`) | 50% increased Duration of [Buffs] granted by [Shrine]s |
| **便利信仰** (`Convenient Beliefs`) | [Shrine]s have 10% chance to be be Worshipped] by a [Rogue Exile] |
| **青睐英雄** (`Favour the Hero`) | 25% chance [Shrine] Buffs are reapplied when entering the Boss] arena |
| **青睐恶徒** (`Favour the Villain`) | 25% chance [Shrine] Buffs are instead applied to the Boss] when activated, granting an additional reward |
| **乌合之众** (`Gathered Masses`) | Shrines are Worshipped] by an additional Pack of Monsters |
| **好奇万灵** (`Curious Spirits`) | [Shrine]s have a 10% chance to release an [Azmeri Spirit], the Shrine Buff is reapplied when it Possesses] a monster |
| **憧憬财富** (`Drawn to Riches`) | [Strongbox]es have 50% increased chance to be guarded by [Magic] Monster Packs |
| **工匠信条：臂膀之力** (`Craftsman's Creed: Strength of Arm`) | Blacksmith's, Armourer's and Basic] [Strongbox]es can roll additional Prefix Modifiers that cause dropped items to require Strength if possible |
| **工匠信条：巧手之技** (`Craftsman's Creed: Skill of Hand`) | Blacksmith's, Armourer's and Basic] [Strongbox]es can roll additional Prefix Modifiers that cause dropped items to require Dexterity if possible |
| **工匠信条：理智锐利** (`Craftsman's Creed: Sharpness of Mind`) | Blacksmith's, Armourer's and Basic] [Strongbox]es can roll additional Prefix Modifiers that cause dropped items to require Intelligence if possible |
| **工匠信条：心之荒芜** (`Craftsman's Creed: Starkness of Heart`) |  |
| **诱人设计** (`Intriguing Designs`) | [Strongbox]es cannot be [Basic Strongbox]es |
| **专用容器** (`Specialised Containers`) | Arcane, Cartographer's, Jeweller's and Researcher's [Strongbox]es can roll additional Prefix Modifiers that change the types of items they contain |
| **适宜宝库** (`An Appropriate Vault`) | [Strongbox]es have 2% increased Item Quantity per Modifier |
| **镶嵌铭文** (`Inlaid Inscriptions`) | +1 to maximum Suffixes and total Modifiers on [Rare] [Strongbox]es |
| **皇家工艺** (`Royal Craftsmanship`) | [Strongbox]es may roll Greater versions of existing Suffix Modifiers |
| **潘多拉魔盒** (`Pandora's Box`) | [Possessed] [Strongbox]es release the [Azmeri Spirit] when opened |
| **受护财富** (`Guarded Wealth`) | [Strongbox]es are guarded by an additional monster pack |
| **附魔之锁** (`Enchanted Locks`) | +1 to maximum Prefixes and total Modifiers on [Rare] [Strongbox]es |
| **活体金属** (`Living Metal`) | [Azmeri Spirit]s may seek out and Possess] [Strongbox]es |
| **共生保险箱** (`Symbiotic Strongboxes`) | 20% chance for [Strongbox]es to be [Secured Strongbox]es |
| **感染脓疱** (`Infected Pustules`) |  |
| **巴迪亚工艺** (`Bardiyan Craftsmanship`) | +1 to maximum Suffixes and total Modifiers on [Rare] [Strongbox]es |
| **敌之宝库** (`Enemy's Hoard`) | [Strongbox]es have 25% increased chance to be guarded by [Rare] Monster Packs |
| **两应祈祷** (`Twice-Answered Prayers`) | 25% chance for [Shrine]s to have an additional Effect |

#### 盗贼流亡者、阿兹莫里鬼灵与召唤圈集群 (`Exiles, Wisps & Summoning Circles`)（42 个）

| 大点名称 (简中 / 英文) | 精确词缀效果 |
| :--- | :--- |
| **加速流动** (`Quickened Flow`) | [Possessed] Monsters have 25% chance to release Spirits] on death |
| **树液流出** (`Spill the Sap`) | 50% increased [Azmeri Spirit] empowerment when defeating [Spirit-Influenced] [Magic] Monsters |
| **天选之子** (`The Chosen Children`) | [Possessed] Monsters have 50% increased chance to drop a Rite of Passage |
| **倾听者** (`Those Who Hear`) | [Possessed] Monsters have 50% increased chance to drop [Idol]s |
| **猎取巅峰** (`Hunt the Apex`) | [Azmeri Spirit]s may Possess] [Map Boss]es |
| **隐秘之流：原始** (`Unseen Rivers: Primal`) | 100% increased chance for [Azmeri Spirit]s to be Primal Spirits |
| **隐秘之流：狂野** (`Unseen Rivers: Wild`) | 100% increased chance for [Azmeri Spirit]s to be Wild Spirits |
| **隐秘之流：活性** (`Unseen Rivers: Vivid`) | 100% increased chance for [Azmeri Spirit]s to be Vivid Spirits |
| **神圣树液：净化** (`Sacred Sap: Purified`) | 25% increased chance for [Azmeri Spirit]s in your Maps to be Sacred Spirits |
| **神圣树液：混合** (`Sacred Sap: Commingled`) | When a Monster is [Possessed] by a Sacred Spirit] it is also [Possessed] by another random Spirit] |
| **神圣树液：精馏** (`Sacred Sap: Distilled`) | 50% increased [Azmeri Spirit] empowerment when defeating [Spirit-Influenced] Monsters |
| **随风而行：速度** (`On the Wind: Speed`) |  |
| **随风而行：稳性** (`On the Wind: Stability`) |  |
| **灵触战利品** (`Spirit-Touched Spoils`) | 20% increased Rarity of Items dropped by [Possessed] Monsters |
| **德莱契之光** (`Light of the Draíocht`) | [Azmeri Spirit]s have 50% increased Influence] Area；25% increased [Azmeri Spirit] empowerment when defeating [Spirit-Influenced] Monsters |
| **邪兽本性** (`Nature of the Beast`) | 10% chance for Rare Beasts] in Forest] Areas to be [Possessed] by a random [Azmeri Spirit] |
| **荒野之握** (`Grip of the Wilds`) | 50% increased maximum empowerment of [Azmeri Spirit]s |
| **维里迪的牺牲** (`Viridi's Sacrifice`) | +50% to minimum empowerment of [Azmeri Spirit]s |
| **称职猎手** (`Worthy Hunter`) | [Azmeri Spirit]s may be the Sacred Cunning Fox |
| **狩猎战利品** (`Spoils of the Hunt`) | 15% increased Rarity of Items dropped by [Spirit-Influenced] Monsters |
| **殊途同归** (`Here for the Same Reason`) | 6% increased Rarity of Items Dropped by [Rogue Exiles] per Explicit Modifier on the Map |
| **传奇决斗：知名武器** (`Legendary Duels: Renowned Weapons`) | [Rogue Exiles] have 100% increased chance to have equipped [Unique] Weapons |
| **传奇决斗：知名护甲** (`Legendary Duels: Renowned Armours`) | [Rogue Exiles] have 100% increased chance to have equipped [Unique] Armour |
| **传奇决斗：知名首饰** (`Legendary Duels: Renowned Jewelry`) | [Rogue Exiles] have 100% increased chance to have equipped [Unique] Jewellery |
| **精良对手：力量** (`Well-equipped Opponents: Strength`) | [Rogue Exiles] have 100% increased chance to wear Items requiring [Strength] |
| **精良对手：敏捷** (`Well-equipped Opponents: Dexterity`) | [Rogue Exiles] have 100% increased chance to wear Items requiring [Dexterity] |
| **精良对手：智慧** (`Well-equipped Opponents: Intelligence`) | [Rogue Exiles] have 100% increased chance to wear Items requiring [Intelligence] |
| **身着华服** (`Dressed in Fineries`) | [Rogue Exiles] have 100% increased chance to drop [Exceptional Item]s |
| **罕见联盟** (`Uncommon Alliances`) | 10% chance for Rogue Exiles to appear in Pairs |
| **著名乡愿** (`Famous Locals`) | 15% chance for Rogue Exiles in City] Areas to appear in Pairs |
| **精进对抗** (`Escalating Rivalry`) | [Rogue Exiles] have 5% chance to Flee to an adjacent Map and upgrade their [Equipment] |
| **必死狩猎** (`The Deadliest Hunt`) | [Azmeri Spirit]s Possess] a [Rogue Exile] in the area when Possessed Non-Unique Monsters are slain |
| **富有流放者** (`Wealthy Exiles`) | 25% increased Rarity of Items Dropped by [Rogue Exiles] |
| **充能沉淀** (`Energised Precipitate`) | [Summoning Circle]s have a 10% chance to be encrusted with Essences], adding multiple Essences to the boss |
| **渺远起源** (`Distant Origins`) | 10% chance to reveal a distant The Ezomyte Megaliths] Map when completing [Summoning Circle]s |
| **棘手劲敌** (`Challenging Foe`) | [Summoning Circle] Bosses have a 25% chance to have an additional [Monster Modifier] |
| **窃听召唤** (`Overheard Summons`) | [Summoning Circle]s have 10% chance to summon an additional boss |
| **石上鲜血：首领** (`Blood on the Stones: Bosses`) | [Summoning Circle] Bosses are Powerful] |
| **石上鲜血：守卫** (`Blood on the Stones: Guardians`) | [Summoning Circle] Runes are guarded by 2 Packs of Random Monsters |
| **荒野险境** (`Danger in the Wilds`) | [Summoning Circle]s in Non-City] Areas have 5% chance to instead；summon a random [Deadly Map Boss] |
| **Civil Defense** | [Summoning Circle]s in City] Areas have 5% chance to instead summon a random [Citadel] Boss |
| **符文闪光** (`Runic Flare`) | 10% chance to upgrade the boss of a nearby Map into a [Powerful Map Boss] when completing [Summoning Circle]s |

#### 怪群规模、稀有怪与地貌生态集群 (`Packs, Rare Monsters & Biomes`)（73 个）

| 大点名称 (简中 / 英文) | 精确词缀效果 |
| :--- | :--- |
| **法里顿历史：瓦斯提里之灾** (`History of the Faridun: Vastiri Woes`) | Faridun Cities] are also considered Desert] Areas |
| **法里顿历史：静风联盟** (`History of the Faridun: Mutewind Alliance`) | Faridun Cities] are also considered Mountain] Areas |
| **艾兹麦历史：东法瑞欧** (`History of the Ezomytes: Eastern Phaaryl`) | Ezomyte Cities] are also considered Grass] Areas |
| **艾兹麦历史：北艾兹麦** (`History of the Ezomytes: Northern Ezomyr`) | Ezomyte Cities] are also considered Swamp] Areas |
| **瓦尔历史：初代女王统治时期** (`History of the Vaal: Reign of the First Queen`) | Vaal Cities] are also considered Forest] Areas |
| **瓦尔历史：宏伟水道** (`History of the Vaal: Grand Waterways`) | Vaal Cities] are also considered Water] Areas |
| **绝望中的希望** (`Hope in Despair`) | Faridun Cities] contain an additional [Shrine] |
| **瑟尔的遗产** (`Serle's Legacy`) | Ezomyte Cities] contain a [Summoning Circle] |
| **时光纪念碑** (`Monuments in Time`) | Vaal Cities] contain an additional Essence] |
| **可怖副官** (`Dread Lieutenants`) | [Rare] Monster [Pack]s in City] Areas have a 75% increased chance to have an Additional Rare Monster] |
| **瓦尔克拉斯的日常** (`Just Another Day in Wraeclast`) | City] Areas have 15% chance to be Abandoned] and occupied by the Undead |
| **城市扩张** (`Urban Sprawl`) | 6% increased Pack Size in City] Areas |
| **争战幸存者** (`Warring Survivors`) | City] Areas have a 20% chance to be Invaded] by another faction |
| **军阀世仇** (`Warlord's Vendetta`) | Invaded] Cities] have a 20% chance to include an invading [Citadel] Boss fighting the [Map Boss] |
| **我要见你们的头** (`Bring Me Your Leader`) | [Summoning Circle]s in City] Areas have 5% chance to instead summon a random [Citadel] Boss |
| **公会工匠** (`Guild Craftsmen`) | Humanoids] have 30% increased chance to drop [Exceptional Item]s in City] Areas |
| **乏味稳定** (`Arid Stability`) | Essences] found in Desert] Areas have 50% increased chance to be Perfect Essences] |
| **适者生存** (`Survival of the Fittest`) | [Rare] Monster [Pack]s in Desert] Areas with [Additional Rare Monsters] instead have a single [Rare] Monster with doubled Effectiveness；[Rare] Monster [Pack]s in Desert] Areas have a 100% increased chance to have an Additional Rare Monster] |
| **严酷适应** (`Harsh Adaptations`) | [Rare] Monsters in Desert] Areas have a 50% increased chance of [Monster Modifier]s |
| **沙漠专精：点金石** (`Desert Mastery: Alchemy`) | 15% chance base Regal Orbs drop as Alchemy Orbs in Desert] Areas |
| **沙漠专精：富豪石** (`Desert Mastery: Regal`) | 15% chance Alchemy Orbs drop as base Regal Orbs in Desert] Areas |
| **沙漠专精：效能** (`Desert Mastery: Effectiveness`) | 15% increased Effectiveness] of Monsters in Desert] Areas |
| **进化压力** (`Evolutionary Pressures`) | 25% increased [Rare] Monsters in Forest] Areas |
| **万灵召唤** (`Call of the Spirit`) | 10% chance for Forest] Areas to be a [Rogue Exile Hunting Ground] |
| **狩猎继续** (`The Hunt Goes On`) | 10% chance for Rare Beasts] in Forest] Areas to be [Possessed] by a random [Azmeri Spirit] |
| **森林专精：未切割的宝石** (`Forest Mastery: Uncut Gems`) | 50% increased chance to find Uncut Gems in Forest] Areas |
| **森林专精：血脉宝石** (`Forest Mastery: Lineage Gems`) | 50% increased chance to find [Lineage Supports] in Forest] Areas |
| **森林专精：稀有怪物** (`Forest Mastery: Rare Monsters`) | 15% increased [Rare] Monsters in Forest] Areas |
| **巅峰掠食者** (`Apex Predators`) | 20% increased [Rare] Monsters in Forest] Areas；20% increased [Rare] Monsters in Desert] Areas |
| **丰饶之地** (`Plentiful Lands`) | 20% increased [Magic] Monsters in Water] Areas；20% increased [Magic] Monsters in Grass] Areas |
| **沙海之间** (`Between Sand and Sea`) | 5% increased Pack Size in Desert] Areas；5% increased Pack Size in Water] Areas |
| **高低之地** (`Highs and Lows`) | 10% increased [Rarity] of Items found in Mountain] Areas；10% increased [Rarity] of Items found in Swamp] Areas |
| **隐蔽藏物** (`Hidden Things in Shaded Places`) | 10% increased [Rarity] of Items Dropped by Unique Monsters in Forest] Areas；10% increased [Rarity] of Items Dropped by Unique Monsters in Swamp] Areas |
| **飞蛾扑火** (`Moths to the Flame`) | [Summoning Circle]s in Grass] Areas have a 20% chance to also summon an [Azmeri Spirit] |
| **摇曳谷物的低语** (`Whispers of the Waving Grains`) | 50% increased chance for [Azmeri Spirit]s in Grass] Areas to be Sacred Spirits |
| **田野馈赠** (`Bounty of the Fields`) | 6% increased Pack Size in Grass] Areas |
| **草原专精：高级通货** (`Grass Mastery: Greater Currency`) | 10% chance Basic Currencies are upgraded to Greater Currencies in Grass] Areas |
| **草原专精：完美通货** (`Grass Mastery: Perfect Currency`) | 5% chance Greater Currencies are upgraded to Perfect Currencies in Grass] Areas |
| **草原专精：效能** (`Grass Mastery: Effectiveness`) | 15% increased Effectiveness] of Monsters in Grass] Areas |
| **遗忘高地** (`Forgotten Heights`) | 20% increased Quantity of Items found in Chests in Mountain] Areas |
| **更近天穹** (`Closer to the Heavens`) | 60% increased Effect] of [Buffs] granted by [Shrine]s in Mountain] Areas |
| **受宠宝藏** (`Favoured Treasures`) | [Strongbox]es in Mountain] Areas grant a random [Shrine] [Buff] |
| **山地专精：符文** (`Mountain Mastery: Runes`) | 50% increased Quantity of [Rune]s found in Mountain] Areas |
| **山地专精：稀有度** (`Mountain Mastery: Rarity`) | 6% increased [Rarity] of Items found in Mountain] Areas |
| **神秘转移** (`Mysterious Transference`) | Essences] in Swamp] Areas have 25% chance to transfer to a random [Unique] Monster when the Essence Monster is slain |
| **沼泽之主** (`Boss of the Bog`) | 1 [Rare] Monster in Swamp] Areas has 15% chance to be replaced by a random [Map Boss] |
| **神秘咒符与小饰品** (`Mysterious Charms and Trinkets`) | 5% increased Rarity of Items Dropped by [Unique] Monsters in Swamp] Areas per [Monster Modifier] |
| **沼泽专精：崇高石** (`Swamp Mastery: Exalted`) | 25% chance Chaos Orbs drop as Exalted Orbs in Swamp] Areas |
| **沼泽专精：混沌石** (`Swamp Mastery: Chaos`) | 10% chance Exalted Orbs drop as Chaos Orbs in Swamp] Areas |
| **沼泽专精：怪物群规模** (`Swamp Mastery: Pack Size`) | 6% increased Pack Size in Swamp] Areas |
| **繁荣水域** (`Thriving Waters`) | 20% increased [Magic] Monsters in Water] Areas |
| **水中有物** (`Something in the Water`) | [Magic] Monster [Pack]s in Water] Areas have a 25% chance to have an additional Modifier |
| **雨之邪教** (`Cult of the Rains`) | [Shrine]s in Water] Areas are Worshipped] by an additional [Pack] of Monsters |
| **水域专精：通货** (`Water Mastery: Currency`) | Chests in Water] Areas contain 15% increased Currency |
| **水域专精：首饰** (`Water Mastery: Jewellery`) | Chests in Water] Areas contain 15% increased Jewellery |
| **水域专精：金币** (`Water Mastery: Gold`) | 50% increased Gold found in Water] Areas |
| **倍增怪物** (`Multiplying Monstrosities`) | 10% increased [Magic] Pack Size |
| **灌注血肉** (`Infused Flesh`) | [Magic] Monster [Pack]s have 5% chance to have an additional Modifier] |
| **顺应挑战** (`Befit the Challenge`) | 5% increased [Rarity] of Items Dropped by Magic Monsters per [Monster Modifier] |
| **演化蜂群：调试** (`Evolving Throngs: Adaptation`) | [Magic] Monster [Pack]s have 15% chance to have an additional Modifier] |
| **演化蜂群：集群** (`Evolving Throngs: Swarm`) | 10% increased [Magic] Pack Size |
| **前方旅途：怪物群规模** (`The Journey Ahead: Pack Size`) | 6% increased [Pack] Size |
| **前方旅途：效能** (`The Journey Ahead: Effectiveness`) | 15% increased Effectiveness] of Monsters in your Maps |
| **前方旅途：稀有度** (`The Journey Ahead: Rarity`) | 10% increased [Rarity] of Items found |
| **适应生物学** (`Adaptive Biology`) | +1 to maximum [Monster Modifier]s on [Rare] Monsters；Each [Monster Modifier] grants at least 100% increased Rarity of Items Dropped；[Rare] Monsters have 10% increased chance of [Monster Modifier]s |
| **变异怪物** (`Mutating Monsters`) | +1 to maximum [Monster Modifier]s on [Rare] Monsters；Each [Monster Modifier] grants at least 100% increased Rarity of Items Dropped；[Rare] Monsters have 10% increased chance of [Monster Modifier]s |
| **艰难之战** (`No Simple Battles`) | [Rare] Monsters have at least 3 [Monster Modifier]s；Each [Monster Modifier] grants at least 100% increased Rarity of Items Dropped |
| **强者得利** (`To the Strong Go the Spoils`) | 2% increased Rarity of Items Dropped by Monsters per [Monster Modifier] |
| **致命变体** (`Lethal Variants`) | [Rare] Monsters have 30% increased chance of [Monster Modifier]s |
| **宿敌崛起：效能** (`Nemesis Rising: Effectiveness`) | 15% increased Effectiveness] of [Rare] Monsters in your Maps |
| **宿敌崛起：怪物词缀** (`Nemesis Rising: Monster Modifiers`) | [Rare] Monsters have 30% increased chance of [Monster Modifier]s |
| **宿敌崛起：额外稀有怪物** (`Nemesis Rising: Additional Rare Monster`) | [Rare] Monster [Pack]s in your Maps have a 50% increased chance to have an Additional Rare Monster] |
| **宿敌崛起：稀有度** (`Nemesis Rising: Rarity`) | 10% increased Rarity of Items Dropped by [Rare] Monsters |
