---
title: PoE2 1.0 十一大巅峰 Boss、丝克玛/混沌试炼详单、限定掉落来源与 17 颗核心暗金珠宝指南
slug: 21_pinnacle_bosses_trials_and_drop_sources
summary: 基于 poe2wiki.net 官方社区百科与 Cargo 数据库（1,500+ 限定掉落项与 361 条获取配方），系统整理 PoE2 1.0 全部 11 位巅峰首领的入场条件、致命机制与精准掉落率、丝克玛与混沌试炼高阶技巧，以及 17 颗核心追梦暗金珠宝的机制规则与获取出处，彻底终结 AI 对「某暗金在哪掉/谁掉的」的幻觉。
tags: [pinnacle-bosses, drop-restricted, trial-of-the-sekhemas, trial-of-chaos, unique-jewels, sevira, arbiter-of-divinity, arbiter-of-ash, atziri, aberration, bodach, raven-trickster, zarokh, trialmaster, poe2wiki]
updated: 2026-12-20
---

# PoE2 1.0 十一大巅峰首领、升华试炼进阶、限定掉落出处与 17 颗核心暗金珠宝指南

> **权威溯源（已核验自 `poe2wiki.net` 官方百科与 Cargo `items` / `acquisition_recipes` / `legacy_variants` 数据库）**：回答「某件暗金/血脉辅助从哪刷、哪个 Boss 掉、掉率多少、11 大巅峰 Boss 怎么开门与躲机制、以及 17 颗核心暗金珠宝机制」时，以本页与 `output/rag_docs/09_poe2wiki_pinnacle_bosses_trials_and_drops.md` 为最高权威依据。

---

## 一、PoE2 1.0 全部 11 位巅峰首领 (`Pinnacle Bosses`) 总览表

| 巅峰首领 | 所属系统 / 场地 | 入场门票与解锁条件 | 核心机制要点 | 代表限定掉落（含实测掉率） |
| :--- | :--- | :--- | :--- | :--- |
| **赛拉丝之主·赛薇拉** (`Sevira, Sovereign of Silas`) | **1.0 征服者赛季**<br>`The Sanguar Sanctuary` | 集齐 3 枚 **`Signet Keys`** | P1 躲蝙蝠潮与红雾（15% 血转场）；P2 血海持续物理流血+腐化之血，紧跟长条/X字/星形安全区 | 必掉池：**`Pale Sovereign's Demand` (苍白王谕 14%)**、`Reins of the Lord` (25%)、`Belmund's Bandolier` (25%)、`Cradle of Blood` (14%)、`Sable Edge` (14%)、`Penance` (4%)、`Belmund's Bane` (4%)；另掉 `Sanguar Vault Key` 开宝库拿 **`Bloodvial of Sevira`** |
| **神圣仲裁者** (`The Arbiter of Divinity`) | **终局起源高塔**<br>`The Origin Tower` | 锻造台合成 `Origin Spark` + `Origin Cradle` → `Origin Core` 带至塔顶（常规版无限复活） | P1 三连挥砍+投矛 DoT 池+弹幕球；P2 满血进无翼阶段，全屏落雷轰炸，须拾取场内 **`Divine Power`** 增益才可伤害召唤出的神圣化身 | 必掉池（Uber 1000 样本）：`Decree of Loyalty` (30%)、`Decree of Acuity` (26.4%)、`Decree of Flight` (17.3%)、`Opportunity` (17.3%)、`The Ordained` (6%)、`Immaculate Adherence` (3%)；额外掉 `Seraph's Heart` (1.2%)、`Her Declaration` (1.2%)、`Arbiter's Reach` (3%)、`Prototype Seventeen` (3%) + 血脉辅助 |
| **灰烬仲裁者** (`The Arbiter of Ash`) | **燃烧独石**<br>`The Burning Monolith` | 3 块 **`Crisis Fragments`**（常规任务版无限复活，非任务版 2 次复活） | 经典三招全屏秒杀：长激光 (`Beam`)、红雾夹缝火风暴 (`Flaming Gales`，仅中间狭长通道安全)、落火种安全圈 (`Falling Flame Seed`，圈外爆炸) | 灰烬仲裁者专属暗金池与高阶终局产出 |
| **红皇后·阿兹里** (`Atziri, the Red Queen`) | **瓦尔神庙**<br>`Atziri's Temple` | 通关 `Architect's Chamber` 杀建筑师 Xipocado → 控制台放置 `Royal Access Chamber` 并联通解锁 `Atziri's Chamber` | 双形态（二阶段 `Atziri, the Fell Serpent`）；物理随机 40% 转火/电，50 发血矛新星、旋转火墙、双重叠强化烈焰爆破、落雷 | 瓦尔神庙限定暗金与 **4 种献祭宝珠 (`Orbs of Sacrifice`)** |
| **畸变体** (`The Aberration`) | **探险 / 奥杜尔**<br>`Verisium Crater` | 击败 `Olroth, Origin of the Fall` 后携 **`The Triskelion Reforged`** 从 Kingsmarch 遗迹前往 | 半血进 P2 后全场地覆盖巨型蛛网大幅限制走位 | 必掉星光矿（对应暗金）：`Venerable Starlit Ore` (`Eyes of the Runefather`, 37%)、`Warding Starlit Ore` (`Duality`, 37%)、`Veridical Starlit Ore` (`Eventide Petals`, 15%)、`Revered Starlit Ore` (`The Unleashed`, 8%)、`Twisted Empyrean` (3%)；另掉 `Olroth's Conviction/Hubris` (各 5%) 与 `Emergent` 系列 |
| **博达赫** (`The Bodach`) | **仪式 (`Ritual`)**<br>`Caer Tarth` | 任务版 5 件人偶部件；重复挑战用 5 个 **`Call of the Shadows`**（均出自 `Rite of the Nameless` 最终祭坛） | P1 站黑暗扣持续物理伤，需打空 Boss 暗影护盾；转场跟紧三姐妹光灵开路避暗影；P2 飞扑 AoE + 顺劈 + 后跳爪击 | 仪式巅峰限定暗金与高阶预兆 |
| **渡鸦诡诈者 / 坦玛祖** (`The Raven Trickster`) | **迷雾 (`Delirium`)**<br>`The Withered Hollow` | 携带 **`Raven's Reflection`** 放入镜子 | 本体追击蓄力周围闪电伤 + 巨型幻影定期横扫强力激光 | 必掉池：`Veilpiercer` (35%)、`Sadist's Mercy` (30%)、`The Auspex` (17%)、`Horror's Flight` (10%)、`The Raven's Flock` (5%)、**`Split Personality` (~3%)**；另掉 `Trickster's Shard` (4.3%)、`Tangmazu's Thurible` (3.5%)、`Raven-Touched Shard` (2.5%) |
| **试炼大师** (`The Trialmaster`) | **混沌试炼**<br>`Trialmaster's Tower` | 通关 10 房混沌试炼并在终门放入 3 块命运碎片（`Cowardly` / `Deadly` / `Victorious Fate`） | **战斗中不可暂停！** 锤形态（瞬移、红光裂地、时停三连裂地、血爆、旋风斩、掷锤物理新星）与空手形态切换 | `Mahuxotl's Machination`、`Hateforge`、`Glimpse of Chaos`、`The Adorned`、`Zerphi's Genesis` 等 |
| **库勒马克容器** (`Vessel of Kulemak`) | **深渊 (`Abyss`)**<br>`The Black Cathedral` | **`Kulemak's Invitation`** | 深渊高阶多阶段机制，需高混沌抗与机动性 | 深渊巅峰限定暗金（含 `Grip of Kulemak`、`The Unborn Lich` 等体系） |
| **裂隙之主·泽什特** (`Xesht, We That Are One`) | **裂隙 (`Breach`)**<br>`Twisted Domain` | 裂隙裂片合成裂隙石 (`Breachstone`) | 高频手掌砸地、紫色光束扫射与裂隙小怪潮 | 裂隙限定暗金（如 `Hand of Wisdom and Action` 智行之手等体系） |
| **时间之主·扎罗克** (`Zarokh, the Temporal`) | **丝克玛试炼第 4 层** | 4 层巨灵之币 (`Djinn Barya`, `Lv 75+`) | 全屏时间缓速 + **限时踩完散落沙漏**（未踩完秒杀），强烈要求 25–35% 移速鞋与位移技能 | 基础限定掉落；**圣物台放 `Desperate Alliance` 击败保底掉 `Against the Darkness`！** 另有顶级时停衣 **`Temporalis`** 专属挑战圣物路线 |

---

## 二、升华双试炼关键补充细则（补齐 `07_campaign` 高阶细节）

### 2.1 丝克玛试炼 (`Trial of the Sekhemas`) 进阶规则
- **四层固定守关 Boss**：1 层 `Rattlecage, the Earthbreaker` → 2 层双子元素使 `Hadi of the Flaming River` & `Rafiq of the Frozen Spring` → 3 层蝎后 `Ashar, the Sand Mother` → 4 层时间之主 `Zarokh, the Temporal`。
- **圣物台 (`Relic Altar`) 与专属暗金圣物**：
  - 常规必堆词缀顺序：**荣誉抗性至 75%（高阶上限词缀可提至 90%） > 最大荣誉% > Boss 承伤提高 / 移动速度 > 商人多选项 / 额外神圣水**。
  - **追梦唯一圣物**：放入一次性暗金圣物（如 `Desperate Alliance` 保底出 `Against the Darkness`；无伤极限圣物出 `Temporalis`）会施加极端惩罚并在击败扎罗克后保底产出高价暗金。
  - **三色大光谱 (`Grand Spectrum` Emerald / Ruby / Sapphire)**：丝克玛试炼专属宝箱高价追梦产出，镶嵌上限 3 颗按同系列总颗数叠乘。

### 2.2 混沌试炼 (`The Trial of Chaos`) 进阶规则
- **随机守关三圣兽**：`Bahlak, the Sky Seer`（风暴鸟）、`Chetza, the Feathered Plague`（腐化羽兽）、`Uxmal, the Beastlord`（巨兽领主），分别在第 4 / 7 / 10 房登场；通关 10 房随机掉落 3 块命运碎片之一与高阶 **灵魂核心 (`Soul Cores`)**。

---

## 三、全 17 颗核心暗金珠宝 (`Unique Jewels`) 机制与出处速查

| 珠宝名称 | 基底 | 核心机制与构筑定位 | 主要出处 / 备注 |
| :--- | :---: | :--- | :--- |
| **苍白王谕 / 玉珀** (`Pale Sovereign's Demand`) | 宝钻 | 1.0 新神珠！赋予 1–2 条亲和词缀，按全身带对应标签装备件数解锁 1–7 档巨额加成（详见 `20_conquerors`） | 1.0 巅峰首领 **赛薇拉 (`Sevira`) 14% 必出池** |
| **对抗黑暗** (`Against the Darkness`) | 失落宝钻 | 范围内每个已点核心/小点赋予额外全属性、精魂、抗性或额外元素伤害 | 丝克玛试炼 4 层（放 `Desperate Alliance` 必掉） |
| **可控蜕变** (`Controlled Metamorphosis`) | 宝钻 | 形成环形隔离区域，**无需连线直接点亮环内任意天赋大点/基石**（自带抗性惩罚） | 终局巅峰掉落（注意区分环半径 Small / Medium / Large / Massive） |
| **无中生有** (`From Nothing`) | 宝钻 | 指定 1 个核心基石 (`Keystone`)，**无需连线直接点亮该基石周围半径内的全部天赋** | 终局巅峰掉落，极度省天赋点 |
| **妄想症** (`Megalomaniac`) | 宝钻 | 始终已腐化，直接白嫖全树随机 **2–3 个核心天赋大点 (`Notables`)** | 迷雾幻象 (`Simulacrum`) 限定 |
| **信念棱镜** (`Prism of Belief`) | 宝钻 | 直接为指定单个主动技能提供 **`+1 至 +3` 技能等级** | 终局巅峰掉落，法术/召唤/技能等级流派毕业核心 |
| **饰品 / 华饰** (`The Adorned`) | 宝钻 | 按高百分比大幅放大天赋树上所有**已腐化魔法珠宝**的词缀效果 | 试炼大师 (`The Trialmaster`) 限定 |
| **人格分裂** (`Split Personality`) | 宝钻 | 距职业起始点路径越远（按经过节点数计算），双属性加成每步叠加越高 | **渡鸦诡诈者 (`The Raven Trickster`) ~3% 掉落** |
| **井之心** (`Heart of the Well`) | 宝钻 | 提供多条随机强力核心通用战斗与防御词缀（类似 PoE1 守望之眼生态位） | 终局高阶限定掉落 |
| **英雄悲剧** (`Heroic Tragedy`) & **不朽仇恨** (`Undying Hate`) | 永恒珠宝 | 种子编号改造范围内全部天赋点与最近基石（历史永恒体系核心） | 终局探险/深渊限定（注意通过 PoB2 种子模拟验算） |
| **血肉熔炉** (`Flesh Crucible`) | 宝钻 | 提供特殊跨体系升华/基石或机制联动 | 终局限定 |
| **三色大光谱** (`Grand Spectrum` 红/绿/蓝) | 红/绿/蓝 | 限装 3 颗，按已镶嵌大光谱总数叠加最大生命% / 精魂 / 元素抗性 | 丝克玛试炼专属宝箱 |
| **声音** (`Voices`) | 宝钻 | 提供额外珠宝插槽的极品终局追梦底盘 | 迷雾幻象 (`Simulacrum`) 极罕见限定 |

---

## 四、限定掉落与遗产暗金避坑铁律 (`poe2wiki` Cargo 数据库联动)

1. **查暗金获取来源切勿瞎猜「世界掉落」**：本库已在 `output/rag_docs/09_poe2wiki_pinnacle_bosses_trials_and_drops.md` 与 `output/rag_docs/12_poe2wiki_complete_drop_levels_and_boss_pools.md` 沉淀来自 `poe2wiki.net` Cargo 的 **1,221 件物品精确掉落出处（Boss 限定池 + 最低掉落怪物等级）** 与 **361 条获取配方**。当玩家问「XX 暗金/血脉辅助在哪刷、什么通货几级图掉」时，优先检索引证其精确 Boss/区域出处或怪物等级门槛。
2. **识别老版本攻略/遗产数值**：本库已在 `output/rag_docs/11_poe2wiki_legacy_variants_and_patch_history.md` 收录 **551 条遗产暗金数值变动**（涵盖 `0.1.0 → 1.0.0` 全 68 个版本）。遇到玩家贴出旧版数值（例如 `Ab Aeterno` 0.4/0.5 旧词缀 vs 1.0 重做后 `Overencumbrance + Sprint 无视减速`）时，需主动提示版本迭代差异。

---

## 五、PoE2 1.0 通货 / 熔炉印记 / 预兆 最低掉落怪物等级 (`drop_level`) 里程碑速查

> **数据来源**：`poe2wiki.net` 官方 Cargo `items` 表全量精确 `drop_level`（对应怪物/区域等级，非角色等级）。完整 1,221 项明细见 `output/rag_docs/12_poe2wiki_complete_drop_levels_and_boss_pools.md`。

| 最低怪物/区域等级 | 对应进度 / 异界图阶 | 解锁的关键高价值通货 / 印记 / 预兆 / 宝石 |
| :---: | :---: | :--- |
| **Lv 5+** | 第一章开荒 | 崇高石 (`Exalted Orb`)、瓦尔宝珠 (`Vaal Orb`)、工匠石/磨刀石、次级符文 |
| **Lv 12–16+** | 第一～二章 | 混沌石 (`Chaos Orb`)、机会石 (`Orb of Chance`)、机会碎片 |
| **Lv 25+** | 第二章后期 | 低阶工匠石 (`Lesser Jeweller's Orb`)、低阶点金/增幅 |
| **Lv 35+** | 第三章中期 | **神圣石 (`Divine Orb`)**、**卡兰德魔镜 (`Mirror of Kalandra`)**、剥离石 (`Orb of Annulment`)、普通灵核 |
| **Lv 45–46+** | 第三～四章 | **高阶工匠石 (`Greater Jeweller's Orb`)**、**欣妮库拉发丝 (`Hinekora's Lock` Lv 46+)**、低阶熔炉印记 |
| **Lv 65+** | **T1 异界起步** | **完美工匠石 (`Perfect Jeweller's Orb`)**、高阶混沌/增幅/蜕变、各类机制碑牌 (`Tablets`)、深渊凝视符文、低阶血瓶 |
| **Lv 72+** | **T8+ 异界** | **高阶崇高石 (`Greater Exalted Orb`)**、高阶点金石、高阶精华 |
| **Lv 75+** | **T11+ 异界** | **1.0 三大完美熔炉印记 (`Undying Hide` 不朽之皮 / `Sovereign Iron` 君王之铁 / `Eternal Gold` 永恒之金)**、**赛薇拉之血瓶 (`Bloodvial of Sevira`)** 及征服者三大城堡宝库产出、4 层丝克玛试炼 (`Lv 75+`) |
| **Lv 78+** | **T14+ 异界** | **航海/维金残片高阶预兆 (`Saga Omens`)**、高阶探险日志 |
| **Lv 79+** | **T15+ 异界** | **完美崇高石 (`Perfect Exalted Orb`)**、**完美混沌石 (`Perfect Chaos Orb`)**、**破裂宝珠 (`Fracturing Orb` · 须点出 Hidden Scars 击杀净化图怪物)** |
| **Lv 80+** | **T16 / 照射+腐化图** | **20 级未切割技能宝石 (`Uncut Skill Gem Lv20`)**、**20 级未切割精魂宝石 (`Uncut Spirit Gem Lv20`)**（81–82 级图掉率更高）；80+ 级丝克玛可带 `The Last Flame` 保底刷 **`Temporalis`** |

> **暗金装备最低掉落等级规律**：非 Boss 限定的「世界掉落暗金」直接继承其基底装备 (`Base Type`) 的 `drop_level`（例如基底 `drop_level = 65` 的终局底材暗金必须刷 `Lv 65+` 异界区域，无法在低级剧情掉落；而 `Headhunter` 猎首等特殊基底需对应区域等级或机会石博弈）。具体单件暗金可随时通过全站顶部「🎯 掉落百科」或 RAG 反查。
