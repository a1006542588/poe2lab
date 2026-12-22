---
title: PoE2 1.0 巅峰首领抗性、怪物曲线、全 318 增幅物、珠宝药剂精华、异界图谱与 1.0.0–1.0.0c 官方补丁全典 (poe2wiki + GGPK)
tags: [poe2wiki, 1.0, monsters, monster-resistances, pinnacle-bosses, augments, runes, soul-cores, idols, jewels, flasks, charms, essences, atlas-maps, quest-rewards, vendor-rewards, patch-1.0.0, 1.0.0b, 1.0.0c]
updated: 2026-12-22 16:37
---

# PoE2 1.0 怪物抗性与首领数值、全 318 增幅物、珠宝药剂精华、异界地图与 1.0.x 补丁权威全典

> **权威数据溯源**：本百科全量采自 `poe2wiki.net` 实时 Cargo API（`augments` 318 条、`jewels` 25 件、`flasks` 53 条 + 护符、`items` 精华 86 条、`areas` 200 张异界图、`maps` T1–T16、`Version 1.0.0 / 1.0.0b / 1.0.0c` 官方补丁与 37 篇核心条目）并针对 `poe2wiki.net` 当前 0 行占位的 PoE1 遗产 Cargo 表（`monsters`、`monster_resistances`、`monster_map_multipliers`、`essences`、`quest_rewards`、`vendor_rewards`），直连实机 PoE2 1.0 `Content.ggpk`（`monsterresistances.datc64` 24 组、`monstertypes.datc64` 1,926 类、`monstervarieties.datc64` 3,465 变体、`defaultmonsterstats.datc64` 1–100 级曲线、`essences.datc64` 95 条）完成双源零幻觉校验。

## 一、PoE2 1.0 巅峰首领与异界 Boss 抗性、防御体系与怪物等级曲线

### 1.1 PoE2 1.0 全 24 组怪物抗性档案 (`MonsterResistances.datc64`)

PoE2 怪物抗性与 PoE1 不同，采用**随区域等级分段递增的抗性曲线**（元素抗性节点 `[Lv0, Lv45, Lv64, Lv76]`，混沌抗性节点 `[Lv0, Lv30, Lv45, Lv50]`）叠加异界基础抗性档位。**元素曝露 (`Exposure`) 自 1.0.0 起默认 `-30%` 全元素抗性**（原 -20%），可与诅咒（元素要害 / 绝望）叠加并将怪物抗性压至负值。

| 抗性档案 ID | 火焰 (异界 / 曲线) | 冰霜 (异界 / 曲线) | 闪电 (异界 / 曲线) | 混沌 (异界 / 曲线) | 实战应对要点 |
| :--- | :---: | :---: | :---: | :---: | :--- |
| `None` | +0% (`0%`) | +0% (`0%`) | +0% (`0%`) | +0% (`0%`) | 无天生抗性，纯靠血量/护甲/护盾承伤 |
| `MinorColdResist` | +0% (`0%`) | +30% (`15→45%`) | +0% (`0%`) | +0% (`0%`) | 轻度冰抗（欧罗什/沃拉娜/乌崔德典型配置） |
| `MajorColdResist` | +0% (`0%`) | +50% (`30→90%`) | +0% (`0%`) | +0% (`0%`) | 高额冰抗（异界 50%，76+ 级曲线可达 90%） |
| `MinorColdVuln` | +0% (`0%`) | -30% (`-15%`) | +0% (`0%`) | +0% (`0%`) | 天生冰霜易伤 (-30% 异界，灰烬仲裁官/贾曼拉核心弱点!) |
| `MajorColdVuln` | +0% (`0%`) | -50% (`-30%`) | +0% (`0%`) | +0% (`0%`) | 天生重度冰霜易伤 (-50% 异界) |
| `MinorFireResist` | +30% (`15→45%`) | +0% (`0%`) | +0% (`0%`) | +0% (`0%`) | 轻度火抗（76+ 级曲线可达 45%），需曝露/诅咒减抗 |
| `MajorFireResist` | +50% (`30→90%`) | +0% (`0%`) | +0% (`0%`) | +0% (`0%`) | 高额火抗（异界 50%，76+ 级曲线可达 90%），纯火 BD 必带穿透+曝露+易燃 |
| `MinorFireVuln` | -30% (`-15%`) | +0% (`0%`) | +0% (`0%`) | +0% (`0%`) | 天生火焰易伤 (-30% 异界，神性仲裁官核心弱点!) |
| `MajorFireVuln` | -50% (`-15%`) | +0% (`0%`) | +0% (`0%`) | +0% (`0%`) | 天生重度火焰易伤 (-50% 异界) |
| `MinorLightningResist` | +0% (`0%`) | +0% (`0%`) | +30% (`15→45%`) | +0% (`0%`) | 轻度电抗（神性仲裁官/多里亚尼配置） |
| `MajorLightningResist` | +0% (`0%`) | +0% (`0%`) | +50% (`30→90%`) | +0% (`0%`) | 高额电抗（异界 50%，76+ 级曲线可达 90%） |
| `MinorLightningVuln` | +0% (`0%`) | +0% (`0%`) | -30% (`-15%`) | +0% (`0%`) | 天生闪电易伤 (-30% 异界) |
| `MajorLightningVuln` | +0% (`0%`) | +0% (`0%`) | -50% (`-30%`) | +0% (`0%`) | 天生重度闪电易伤 (-50% 异界) |
| `MinorAllElementalResists` | +30% (`15%`) | +30% (`15%`) | +30% (`15%`) | +0% (`0%`) | 全元素轻度抗性（谢什/阿兹里/扎罗克典型配置，+30% 异界） |
| `MajorAllElementalResists` | +50% (`30%`) | +50% (`30%`) | +50% (`30%`) | +0% (`0%`) | 全元素高抗（试炼大师典型配置，+50% 异界 / 75% 初始） |
| `MinionLowAll` | +10% (`10%`) | +10% (`10%`) | +10% (`10%`) | +0% (`0%`) | 召唤生物/特殊怪物抗性档位 |
| `MinionHighAll` | +25% (`25%`) | +25% (`25%`) | +25% (`25%`) | +0% (`0%`) | 召唤生物/特殊怪物抗性档位 |
| `MinionLightning` | +0% (`0%`) | +0% (`0%`) | +50% (`50%`) | +0% (`0%`) | 召唤生物/特殊怪物抗性档位 |
| `MinionCold` | +0% (`0%`) | +50% (`50%`) | +0% (`0%`) | +0% (`0%`) | 召唤生物/特殊怪物抗性档位 |
| `MinionFire` | +50% (`50%`) | +0% (`0%`) | +0% (`0%`) | +0% (`0%`) | 召唤生物/特殊怪物抗性档位 |
| `MinorChaosResist` | +0% (`0%`) | +0% (`0%`) | +0% (`0%`) | +20% (`10→30%`) | 轻度混抗（异界 20% / 50+ 级曲线 30%） |
| `MajorChaosResist` | +0% (`0%`) | +0% (`0%`) | +0% (`0%`) | +35% (`20→60%`) | 高额混抗（迷雾之王巅峰版，异界 35% / 50+ 级曲线 60%） |
| `MinorChaosVuln` | +0% (`0%`) | +0% (`0%`) | +0% (`0%`) | -20% (`-10%`) | 天生混沌易伤 (-20% 异界) |
| `MajorChaosVuln` | +0% (`0%`) | +0% (`0%`) | +0% (`0%`) | -35% (`-20%`) | 天生重度混沌易伤 (-35% 异界) |

### 1.2 全巅峰首领 & 终局核心 Boss 抗性、护甲/闪避/护盾与 1.0 入场门票总表

1.0 巅峰首领机制铁律：**初次任务门票提供无限复活，可交易重复门票固定仅限 `2` 次复活且怪物等级更高**；击杀后获得对应专精副树 **`3` 点异界天赋**（仅先祖秘藏例外，每击败 1 位先祖 Boss 获 **`6` 点**）；巅峰首领战内默认**不获取经验且死亡不扣经验**。

| 首领名称 (中 / 英) | 所属玩法 & 门票/地点 | 天生抗性档案 (异界基准 火/冰/电/混) | 护甲 / 闪避 / ES% | 1.0 关键弱点与攻略提示 |
| :--- | :--- | :--- | :---: | :--- |
| **灰烬仲裁官** (`The Arbiter of Ash`) | 主线巅峰 · 燃烧独石 (3块危机碎片) | `MinorFireResist, MinorColdVuln` (30/-30/0/0%) | 护甲 20 / 闪避 0 / ES 0% | 火抗+冰易伤 (-30%冰)！冰系直伤有天然乘区优势，红光秒杀技不可格挡需翻滚躲避 |
| **神性仲裁官** (`The Arbiter of Divinity`) | 最高巅峰 · 起源之塔 (`Origin Core` = Spark + Cradle) | `MinorLightningResist, MinorFireVuln` (-30/0/30/0%) | 护甲 40 / 闪避 0 / ES 10% | 电抗+火易伤 (-30%火)！自带 40% 护甲与 10% ES；累计击杀 5 次解锁 4 词缀毕业碑牌 |
| **赛拉丝之主·赛薇拉** (`Sevira, Sovereign of Silas`) | 1.0 征服者巅峰 · `The Sanguar Sanctuary` (3枚 Signet Keys) | `None` (0/0/0/0%) | 护甲 0 / 闪避 0 / ES 0% | 全 0 基准抗；P2 环形血海叠加流血/腐化之血，需紧跟变换白区；必掉暗金+赛薇拉圣物室血瓶 |
| **裂隙之主·谢什** (`Xesht, We That Are One`) | 裂隙巅峰 · `Breachlord Sac` / 裂隙石 | `MinorAllElementalResists` (30/30/30/0%) | 护甲 0 / 闪避 0 / ES 5% | 全元素轻度抗性 (+30%全元) + 5% ES，必带减抗/曝露 |
| **渡鸦诡诈者 (坦格马祖)** (`The Raven Trickster`) | 惊悸迷雾巅峰 · 枯萎空洞 (`Raven's Reflection`) | 待实机补充 (Wiki 机制核验) | — | 1.0 惊悸巅峰 Boss（即迷雾旁白“奇异之声”）；追击蓄力大范围雷击 + 巨型分身光束，掉落 `Raven-Touched Shard` / `Split Personality` |
| **博达赫 (幽暗魔主)** (`The Bodach`) | 驱灵仪式巅峰 · 凯尔塔斯 (`5× Call of the Shadows`) | `None` (0/0/0/0%) | 护甲 75 / 闪避 0 / ES 0% | 1.0 仪式巅峰 Boss；P1 黑暗护盾缓冲 + 踩暗影持续物理掉血，转阶段跟三姐妹光灵跑路，P2 拾取蓝/绿/红光点冻结/回血/点燃 Boss |
| **异变体 (维金畸变)** (`The Aberration`) | 先祖秘藏巅峰 · 维金陨坑 (`The Triskelion Reforged`) | `MinorFireResist, MinorColdResist` (30/30/0/0%) | 护甲 50 / 闪避 0 / ES 0% | 1.0 先祖终极巅峰（击败欧罗什后前往）；P1 冰霜射线+剪刀斩，P2 回满血破土突进，P3 50% 血蛛网旋转利刃；掉四大星光矿石与 `Twisted Empyrean` |
| **猩红女王·阿兹里** (`Atziri, the Red Queen`) | 瓦尔神庙巅峰 · `Atziri's Chamber` (神庙皇家通道) | `MinorAllElementalResists` (30/30/30/0%) | 护甲 33 / 闪避 0 / ES 33% | 全元素 +30% 抗 + 33% 护甲 + 33% 超厚护盾！高爆发需破盾/穿透，宝库产献祭宝珠与建筑师宝珠 |
| **库勒马克容器** (`Vessel of Kulemak`) | 深渊巅峰 · 灵魂之井 (`Kulemak's Invitation`) | `None` (0/0/0/0%) | 护甲 50 / 闪避 0 / ES 10% | 0 基准抗 + 50% 护甲 + 10% ES；选归还手指挑战满强度可解锁女巫隐藏升华「深渊巫妖」 |
| **迷雾之王** (`The King in the Mists`) | 仪式/剧情 · 虚无枢纽 (`An Audience with the King`) | `MajorChaosResist` (0/0/0/35%) | 护甲 65 / 闪避 0 / ES 10% | 巅峰版自带 `MajorChaosResist` (+35% 混抗) + 高护甲 + 10% ES；纯混伤 BD 务必带绝望诅咒 |
| **陨落之源·欧罗什** (`Olroth, Origin of the Fall`) | 航海先祖 Boss 岛 · 无名之岛 (`Obscure Island`) | `MinorColdResist` (0/30/0/0%) | 护甲 80 / 闪避 0 / ES 0% | 轻度冰抗 (+30% 冰) + 极高 80% 护甲！物理直伤务必配合破甲/穿甲 |
| **最后生还·沃拉娜** (`Vorana, Last to Fall`) | 航海先祖 Boss 岛 · 恸哭悬崖 (`Mournful Cliffside`) | `MinorColdResist` (0/30/0/0%) | 护甲 50 / 闪避 40 / ES 0% | 轻度冰抗 (+30% 冰) + 50% 护甲 + 40% 高闪避，攻击 BD 需足额命中 |
| **饮星者·乌崔德** (`Uhtred, the Stardrinker`) | 航海先祖 Boss 岛 · 静谧神庙 (`Secluded Temple`) | `MinorColdResist` (0/30/0/0%) | 护甲 50 / 闪避 0 / ES 15% | 轻度冰抗 (+30% 冰) + 50% 护甲 + 15% ES |
| **堕落先知·梅德维德** (`Medved, the Fallen Seer`) | 航海先祖 Boss 岛 · 蔓生丛林 (`Sprawling Jungle`) | `None` (0/0/0/0%) | 护甲 60 / 闪避 0 / ES 0% | 0 基准抗 + 60% 护甲，物理直伤推荐破甲 |
| **启示录·科西斯** (`Kosis, The Revelation`) | 幻象异界 (`Simulacrum`) 双子首领 | `None` (0/0/0/0%) | 护甲 0 / 闪避 0 / ES 10% | 0 基准抗 + 10% ES，注意高波次场地增伤与技能连招 |
| **全知恐惧** (`Omniphobia, Fear Manifest`) | 幻象异界 (`Simulacrum`) 双子首领 | `None` (0/0/0/0%) | 护甲 0 / 闪避 0 / ES 0% | 0 基准抗、无额外护甲护盾，偏向高机动物理爆发 |
| **时空之主·扎罗克** (`Zarokh, the Temporal`) | 丝克玛试炼第 4 层巅峰首领 | `MinorAllElementalResists` (30/30/30/0%) | 护甲 0 / 闪避 0 / ES 7% | 全元素轻度抗性 (+30%全元) + 7% ES；1.0 起符文结界承伤同样扣除荣誉值！ |
| **试炼大师** (`The Trialmaster`) | 混沌试炼第 10 层巅峰首领 | `MajorAllElementalResists` (50/50/50/0%) | 护甲 50 / 闪避 0 / ES 0% | `MajorAllElementalResists` (+50%全元高抗!) + 50% 护甲，元素 BD 务必拉满曝露+诅咒+穿透 |
| **莫鲁克亚军阀·拉科托** (`Laukoto, Warlord of Morukoa`) | 1.0 征服者卡鲁要塞军阀 | `None` (0/0/0/0%) | 护甲 30 / 闪避 0 / ES 0% | 0 基准抗 + 30% 护甲；击败后开启 Morukoa 宝库获取 `Bloodvial of Komaki` |
| **拉斯米尔军阀·艾德拉** (`Eldra, Warlord of Rathmire`) | 1.0 征服者艾兹麦要塞军阀 | `None` (0/0/0/0%) | 护甲 0 / 闪避 0 / ES 0% | 0 基准抗；击败后开启 Rathmire 宝库获取 `Bloodvial of Eldra` |
| **拉萨林军阀·里斯瓦** (`Rithva, Warlord of Lazarin`) | 1.0 征服者马拉克斯要塞军阀 | `None` (0/0/0/0%) | 护甲 0 / 闪避 20 / ES 0% | 0 基准抗 + 20% 闪避；击败后开启 Lazarin 宝库获取 `Bloodvial of Rithva` |
| **奇才·多里亚尼** (`Doryani, the Prodigium`) | 巨石城堡 (`The Stone Citadel`) 首领 | `MinorLightningResist, MinorFireResist` (30/0/30/0%) | 护甲 20 / 闪避 0 / ES 20% | 火+电双轻抗 (+30%火 / +30%电) + 20% 护甲 + 20% ES；掉落危机碎片 |
| **皇家建筑师·希波卡多** (`Xipocado, Royal Architect`) | 瓦尔神庙中枢首领 | `None` (0/0/0/0%) | 护甲 0 / 闪避 0 / ES 0% | 0 基准抗，击杀打通阿兹里皇家通道 |

### 1.3 异界 T1–T16 (Lv 65–85) 怪物基础血量、伤害、护甲、闪避与经验曲线 (`DefaultMonsterStats.datc64`)

> **PoE2 vs PoE1 底层架构核验**：经直查 PoE2 1.0 `monstermapdifficulty.datc64`（25 行，Lv 66–90）与 `monstermapbossdifficulty.datc64`（90 行，Lv 1–90，含 `ailment_threshold_pluspercent_final_for_map_boss`），PoE1 式的隐藏分阶全局 `%_final` 加成栏在 PoE2 1.0 中为 `0`——PoE2 改为直接通过 **`DefaultMonsterStats.datc64` (Lv 1–100)** 的陡峭连续指数曲线 + 怪物变体倍率 + 引路石词缀缩放血量与伤害！注意：**T15 (Lv 79) 升至 T16 辐照腐化 (Lv 82)** 仅差 3 级，普通白怪基础血量就从 `24,852` 暴涨至 `32,956` (**+32.6%**)！

| 区域等级 | 对应引路石阶位 | 基础生命 (`Life`) | 基础伤害 (`Damage`) | 基础护甲 (`Armour`) | 基础闪避 (`Evasion`) | 基础命中 (`Accuracy`) | 基础经验 (`XP`) | 相对 T1 (Lv65) 血量倍率 |
| :---: | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Lv 65** | T1 | `6,555` | `212.36` | `2,023` | `663` | `1,114` | `24,494` | **1.00×** |
| **Lv 66** | T2 | `7,079` | `219.11` | `2,146` | `677` | `1,158` | `25,211` | **1.08×** |
| **Lv 67** | T3 | `7,646` | `226.03` | `2,276` | `692` | `1,204` | `26,020` | **1.17×** |
| **Lv 68** | T4 | `8,257` | `233.12` | `2,413` | `708` | `1,251` | `28,634` | **1.26×** |
| **Lv 69** | T5 | `8,918` | `240.4` | `2,558` | `723` | `1,300` | `31,491` | **1.36×** |
| **Lv 70** | T6 | `11,148` | `247.86` | `2,712` | `738` | `1,351` | `34,639` | **1.70×** |
| **Lv 71** | T7 | `11,984` | `255.52` | `2,874` | `754` | `1,403` | `38,100` | **1.83×** |
| **Lv 72** | T8 | `12,882` | `263.37` | `3,044` | `770` | `1,457` | `41,931` | **1.97×** |
| **Lv 73** | T9 | `13,849` | `271.42` | `3,225` | `786` | `1,514` | `46,103` | **2.11×** |
| **Lv 74** | T10 | `14,887` | `279.68` | `3,416` | `803` | `1,572` | `50,688` | **2.27×** |
| **Lv 75** | T11 | `18,609` | `288.14` | `3,617` | `819` | `1,632` | `55,765` | **2.84×** |
| **Lv 76** | T12 | `20,005` | `296.82` | `3,829` | `836` | `1,694` | `61,373` | **3.05×** |
| **Lv 77** | T13 | `21,505` | `305.72` | `4,053` | `853` | `1,758` | `67,522` | **3.28×** |
| **Lv 78** | T14 | `23,118` | `314.84` | `4,290` | `870` | `1,824` | `74,226` | **3.53×** |
| **Lv 79** | T15 | `24,852` | `324.19` | `4,540` | `887` | `1,893` | `81,664` | **3.79×** |
| **Lv 80** | T16 | `31,065` | `333.78` | `4,803` | `905` | `1,964` | `100,000` | **4.74×** |
| **Lv 81** | T16 + 辐照/腐化 (+1) | `31,997` | `343.6` | `5,081` | `923` | `2,038` | `100,000` | **4.88×** |
| **Lv 82** | T16 + 辐照/腐化 (+2) | `32,956` | `353.67` | `5,375` | `941` | `2,114` | `100,000` | **5.03×** |
| **Lv 83** | 巅峰/超阶 Lv83 | `33,945` | `364.0` | `5,684` | `959` | `2,192` | `100,000` | **5.18×** |
| **Lv 84** | 巅峰/超阶 Lv84 | `34,963` | `374.58` | `6,011` | `977` | `2,273` | `100,000` | **5.33×** |
| **Lv 85** | 巅峰/超阶 Lv85 | `36,012` | `385.42` | `6,355` | `996` | `2,357` | `100,000` | **5.49×** |

- **异界首领掉落物等红线**：异界地图首领 (`Map Boss`) 作为传奇怪物，掉落物品的 **物品等级 (`ilvl`) 恒定为区域等级 `+2`**（例如 Lv 79 T15 地图首领必掉 `ilvl 81` 装备，Lv 80 T16/辐照图首领必掉 **`ilvl 82`** 顶阶词缀毕业底材！）；强力首领 (`Powerful Map Boss`) 掉落的引路石恒定高 1 阶。
- **1.0.0 不可重试（死亡即失败）的 6 张特殊首领图**：`The Jade Isles`（青玉群岛）、`Sacred Reservoir`（神圣蓄水池）、`Derelict Mansion`（荒废庄园）、`Sealed Vault`（封印宝库）、`The Patriarch Halls`、`The Matriarch Halls`——进图前务必拉满抗性与防暴毙词缀！

## 二、PoE2 1.0 全 318 枚可镶嵌增幅物权威总表 (`poe2wiki` Cargo `augments`)

PoE2 1.0 装备插槽增幅物 (`Augments`) 共 **318** 枚，分为五大类：**符文 (`Rune`, 224 枚)**、**灵魂核心 (`Soul Core`, 53 枚)**、**神像 (`Idol`, 36 枚)**、**深渊凝视 (`Abyssal Eye`, 4 枚)** 与 **凝雾 (`Congealed Mist`, 1 枚)**。每枚增幅物依镶嵌部位（武器/护甲/盾牌/法器/权杖/头盔/手套/鞋子/魔符等）生效不同词缀；**带「萨满绑定 (`Bonded`)」行的词缀仅对德鲁伊·萨满「众神之智」或特定暗金生效**。

### 2.1 追梦/远古/势力/结界与命名特殊符文 (`Ancient / Faction / Warding / Named Runes`)（共 154 枚）
包含卡古兰势力插槽绑定符文（`Thrud's Might / Vorana's Carnage / Kolr's Hunt / Katla's Gloom / Medved's Tending / Uhtred's Sidereus`）、四大元工艺追梦符文（`Aldur's Legacy / Astrid's Creativity / Serle's Triumph / Raven-Touched Shard`）、1.0 新增剑/匕首/陷阱/魔符专属 `Ancient Rune` 及全套结界符文。

| 名称 (中 / 英) | 需求/掉落 | 限装 | 各部位镶嵌效果 (`Weapon / Armour / Shield / Focus...`) | 萨满绑定 (`Bonded`) |
| :--- | :---: | :---: | :--- | :--- |
| **奥杜尔的遗产** (`Aldur's Legacy`) | Req 1/Drop 65 | — | All Equipment: When socketed into a Unique Kalguuran or Ezomyte item, destroys the item to create a Rune imbued with that item's power | — |
| **憎恨之远古符文** (`Ancient Rune of Animosity`) | Req 30/Drop 12 | 1 | Talismans: Gain 2 Druidic Prowess when you Heavy Stun a Rare or Unique Enemy | Talismans: 40% increased Stun Buildup |
| **利刃之远古符文** (`Ancient Rune of Blades`) | Req 30/Drop 12 | 1 | Sword: 20% reduced Movement Speed Penalty while Readied | Sword: Sword Skills used from Ready Stance have 10% chance to be Echoed |
| **操控之远古符文** (`Ancient Rune of Control`) | Req 30/Drop 12 | 1 | Quarterstaves: 50% increased Immobilisation Buildup | Quarterstaves: 30% increased Damage against Immobilised Enemies |
| **腐朽之远古符文** (`Ancient Rune of Decay`) | Req 30/Drop 12 | 1 | Wands: 25% increased Withered Magnitude | Wands: 15% increased Decay inflicted |
| **引爆之远古符文** (`Ancient Rune of Detonation`) | Req 30/Drop 12 | 1 | Crossbows: Grenades have 10% chance to activate a second time | Crossbows: 40% increased Crossbow Reload speed |
| **披露之远古符文** (`Ancient Rune of Discovery`) | Req 30/Drop 12 | 1 | Staves: 30% chance to create an additional Remnant | Staves: +1 to maximum number of Elemental Infusions |
| **决斗之远古符文** (`Ancient Rune of Dueling`) | Req 30/Drop 12 | 1 | Parrying Shields: 30% increased Parried Debuff Magnitude | Parrying Shields: 15% increased Block chance |
| **提取之远古符文** (`Ancient Rune of Extraction`) | Req 30/Drop 12 | 1 | Daggers: 30% Surpassing chance to extract an additional Impale | Daggers: Break 30% increased Armour |
| **机关之远古符文** (`Ancient Rune of Mechanism`) | Req 30/Drop 12 | 1 | Traps: Traps have 15% Surpassing Chance to Rearm | Traps: 20% increased Impale Magnitude |
| **英勇之远古符文** (`Ancient Rune of Prowess`) | Req 30/Drop 12 | 1 | Spears: 30% chance when you gain a Charge to gain an additional Charge | Spears: 30% increased Endurance, Frenzy and Power Charge Duration |
| **报复之远古符文** (`Ancient Rune of Retaliation`) | Req 30/Drop 12 | 1 | Shields: 8% increased Attack Speed if you have Blocked Recently | Shields: +3% to maximum Block chance |
| **碎离之远古符文** (`Ancient Rune of Shattering`) | Req 30/Drop 12 | 1 | One Hand Maces: 40% increased effect of Fully Broken Armour | One Hand Maces: Break 50% increased Armour |
| **碎片之远古符文** (`Ancient Rune of Splinters`) | Req 30/Drop 12 | 1 | Bows: Bow Attacks have +50% Surpassing chance to fire an additional Projectile | Bows: 30% increased Projectile Speed |
| **部落之远古符文** (`Ancient Rune of the Horde`) | Req 30/Drop 12 | 1 | Sceptres: Minions have 8% increased Attack and Cast Speed | Sceptres: Minions have 10% increased Movement Speed |
| **泰坦之远古符文** (`Ancient Rune of the Titan`) | Req 30/Drop 12 | 1 | Two Hand Maces: 10% Surpassing chance for Slam Skills you use yourself to cause an Aftershock | Two Hand Maces: 15% increased Area of Effect for Attacks |
| **巫术之远古符文** (`Ancient Rune of Witchcraft`) | Req 30/Drop 12 | 1 | Foci: 40% increased Area of Effect of Curses | Foci: 15% faster Curse Activation |
| **阿斯特丽德的创造** (`Astrid's Creativity`) | Req 1/Drop 65 | 1 | All Equipment: Can have 1 additional Crafted Modifier | — |
| **奥杜尔之背叛** (`Betrayal of Aldur`) | Req 1/Drop 65 | — | Weapon: Transforms all Fire, Cold and Lightning modifiers on the item into equivalent Chaos modifiers | Weapon: 25% increased Chaos Damage |
| **奥杜尔之呼吸** (`Breath of Aldur`) | Req 1/Drop 65 | — | Weapon: When socketed, transforms all Fire and Lightning modifiers to equivalent Cold modifiers | Weapon: 25% increased Cold Damage |
| **卡迪甘的顿悟** (`Cadigan's Epiphany`) | Req 1/Drop 65 | 1 | Gloves: Destroys all Augment Sockets on the item to create a Jewel Socket | — |
| **塞丝克伯爵夫人的箭术符文** (`Countess Seske's Rune of Archery`) | Req 50/Drop 65 | 1 | Bows: Bow Attacks fire an additional Arrow | Bows: 20% increased Projectile Speed |
| **交际花曼南的残酷符文** (`Courtesan Mannan's Rune of Cruelty`) | Req 50/Drop 65 | 1 | Gloves: 20% increased Magnitude of Damaging Ailments you inflict | Gloves: 15% increased Duration of Damaging Ailments on Enemies |
| **克林斯昂的回复符文** (`Craiceann's Rune of Recovery`) | Req 50/Drop 65 | 1 | Body Armours: 30% increased Energy Shield Recharge Rate | Body Armours: Add 50% of maximum Energy Shield to your Stun Threshold；Add 50% of maximum Energy Shield to your Ailment Threshold |
| **克林斯昂的守护符文** (`Craiceann's Rune of Warding`) | Req 50/Drop 65 | 1 | Body Armours: 50% reduced effect of Curses on you | Body Armours: 8% increased Curse Magnitudes |
| **法瑞尔的优雅符文** (`Farrul's Rune of Grace`) | Req 50/Drop 65 | 1 | Boots: 8% increased Deflection Rating while moving | Boots: Prevent +3% of Damage from Deflected Hits |
| **法瑞尔的追逐符文** (`Farrul's Rune of the Chase`) | Req 50/Drop 65 | 1 | Boots: 5% increased Movement Speed | Boots: 10% increased Cooldown Recovery Rate |
| **法瑞尔的狩猎符文** (`Farrul's Rune of the Hunt`) | Req 50/Drop 65 | 1 | Martial Weapon: 50% increased Attack Damage against Rare or Unique Enemies | Martial Weapon: +1 to Level of all Attack Skills |
| **费努姆斯的痛苦符文** (`Fenumus' Rune of Agony`) | Req 50/Drop 65 | 1 | Martial Weapon: Gain 13% of Damage as Extra Chaos Damage；Wand or Staff: Gain 13% of Damage as Extra Chaos Damage | Martial Weapon: Gain 8% of Damage as Extra Physical Damage；Wand or Staff: Gain 8% of Damage as Extra Physical Damage |
| **费努姆斯的流失符文** (`Fenumus' Rune of Draining`) | Req 50/Drop 65 | 1 | Gloves: 20% increased Withered Magnitude | Gloves: +7% to Chaos Resistance |
| **费努姆斯的飞旋符文** (`Fenumus' Rune of Spinning`) | Req 50/Drop 65 | 1 | Gloves: 8% increased Cast Speed | Gloves: 20% increased Mana Cost Efficiency while on Low Mana |
| **女巫阿桑德拉的智慧符文** (`Hedgewitch Assandra's Rune of Wisdom`) | Req 50/Drop 65 | 1 | Wand or Staff: +1 to Level of all Spell Skills | Wand or Staff: Archon recovery period expires 30% faster |
| **奥杜尔之忿怒** (`Ire of Aldur`) | Req 1/Drop 65 | — | Weapon: Transforms all Fire and Cold modifiers on the item into equivalent Lightning modifiers | Weapon: 25% increased Lightning Damage |
| **卡塔拉的阴霾** (`Katla's Gloom`) | Req 1/Drop 65 | 1 | Gloves: Can roll Decay modifiers | Gloves: 25% reduced Effect of Non-Damaging Ailments on you |
| **克尔的狩猎** (`Kolr's Hunt`) | Req 1/Drop 65 | 1 | Gloves: Can roll Marksman modifiers | Gloves: 20% increased Projectile Damage |
| **赫丝特拉女士的寒冬符文** (`Lady Hestra's Rune of Winter`) | Req 50/Drop 65 | 1 | Martial Weapon: Adds 19 to 28 Cold Damage against Chilled Enemies | Martial Weapon: +2% to Maximum Cold Resistance |
| **阿多尼娅的自我之遗产** (`Legacy of Adonia's Ego`) | Req 65/Drop 65 | 1 Aldur's Legacy | Wands: +1 to Maximum Power Charges | Wands: +65 to maximum Mana |
| **幻芒圣盾之遗产** (`Legacy of Aegis Aurora`) | Req 65/Drop 65 | 1 Aldur's Legacy | Shields: +5% Chance to Block | Shields: 20% increased Energy Shield Recharge Rate |
| **神谕之遗产** (`Legacy of Alkem Eira`) | Req 65/Drop 65 | 1 Aldur's Legacy | Shields: 30% of damage Blocked is Recouped as Mana | Shields: 20% of damage Blocked is Recouped as Mana |
| **爱神曼陀罗之遗产** (`Legacy of Amor Mandragora`) | Req 65/Drop 65 | 1 Aldur's Legacy | Talismans: Gain 1 Druidic Prowess for every 20 total Rage spent | Talismans: Enemies in your Presence are Hindered |
| **拂烬之遗产** (`Legacy of Ashrend`) | Req 65/Drop 65 | 1 Aldur's Legacy | Body Armours: Cannot be Ignited；-10 Physical Damage taken from Attack Hits | Body Armours: +35% to Fire Resistance |
| **黑髻之遗产** (`Legacy of Blackbraid`) | Req 65/Drop 65 | 1 Aldur's Legacy | Body Armours: +50% of Armour also applies to Elemental Damage | Body Armours: +15% to all Elemental Resistances |
| **幽蓝毒舌之遗产** (`Legacy of Bluetongue`) | Req 65/Drop 65 | 1 Aldur's Legacy | One Hand Swords: 75% increased Damage while on Low Mana | One Hand Swords: 5% increased maximum Mana |
| **脑乱者之遗产** (`Legacy of Brain Rattler`) | Req 65/Drop 65 | 1 Aldur's Legacy | Two Hand Maces: All damage with this Weapon causes Electrocution buildup | Two Hand Maces: Damage Penetrates 10% Lightning Resistance |
| **刺棘宝甲之遗产** (`Legacy of Bramblejack`) | Req 65/Drop 65 | 1 Aldur's Legacy | Body Armours: 250% of Melee Physical Damage taken reflected to Attacker | Body Armours: Regenerate 3% of maximum Life per second while Surrounded |
| **荆皮护靴之遗产** (`Legacy of Briarpatch`) | Req 65/Drop 65 | 1 Aldur's Legacy | Boots: +15% to Thorns Critical Hit Chance | Boots: 15% increased Thorns Critical Damage Bonus |
| **荒途之遗产** (`Legacy of Briskwrap`) | Req 65/Drop 65 | 1 Aldur's Legacy | Body Armours: Gain Deflection Rating equal to 30% of Evasion Rating | Body Armours: 35% increased Flask Mana Recovery rate |
| **棘体猪肤之遗产** (`Legacy of Bristleboar`) | Req 65/Drop 65 | 1 Aldur's Legacy | Body Armours: Every Rage also grants 1 Life Regeneration per second；Gain 5 Rage when Hit by an Enemy | Body Armours: +3 to Maximum Rage |
| **布琳翰德印记之遗产** (`Legacy of Brynhand's Mark`) | Req 65/Drop 65 | 1 Aldur's Legacy | One Hand Maces: Causes Double Stun Buildup | One Hand Maces: Adds 14 to 20 Physical Damage |
| **踏林长靴之遗产** (`Legacy of Bushwhack`) | Req 65/Drop 65 | 1 Aldur's Legacy | Boots: Physical Damage is Pinning | Boots: +20 to Dexterity |
| **塑烛者之遗产** (`Legacy of Candlemaker`) | Req 65/Drop 65 | 1 Aldur's Legacy | Gloves: 40% increased Fire Damage；Flammability Magnitude is doubled | Gloves: 20% increased Ignite Duration on Enemies |
| **五芒屏障之遗产** (`Legacy of Chernobog's Pillar`) | Req 65/Drop 65 | 1 Aldur's Legacy | Shields: Gain 1% of damage as Fire damage per 2% Chance to Block | Shields: +30% to Chaos Resistance |
| **刺棘之冠之遗产** (`Legacy of Crown of Thorns`) | Req 65/Drop 65 | 1 Aldur's Legacy | Helmets: Pain Attunement | Helmets: 17 to 26 Physical Thorns damage |
| **刻咒之遗产** (`Legacy of Cursecarver`) | Req 65/Drop 65 | 1 Aldur's Legacy | Wands: +3 to Level of all Curse Skills | Wands: 35% increased Mana Regeneration Rate |
| **死神的袭击之遗产** (`Legacy of Deathblow`) | Req 65/Drop 65 | 1 Aldur's Legacy | Gloves: Culling Strike | Gloves: Gain 30 Life per enemy killed |
| **丧钟之遗产** (`Legacy of Deidbell`) | Req 65/Drop 65 | 1 Aldur's Legacy | Helmets: Warcries Explode Corpses dealing 10% of their Life as Physical Damage | Helmets: Warcry Skills have 20% increased Area of Effect |
| **御身守卫之遗产** (`Legacy of Dionadair`) | Req 65/Drop 65 | 1 Aldur's Legacy | Shields: Stun Threshold is Doubled while Blocking | Shields: 15% increased Stun Threshold |
| **二元一体之遗产** (`Legacy of Duality`) | Req 65/Drop 65 | 1 Aldur's Legacy | Quarterstaves: Gain 250 Guard for 0.5 seconds per Combo expended when using Skills | Quarterstaves: Gain Finality for 0.2 seconds per Combo expended when using Skills |
| **黑暗止步之遗产** (`Legacy of Dunkelhalt`) | Req 65/Drop 65 | 1 Aldur's Legacy | Bucklers: 50% increased Parried Debuff Magnitude | Bucklers: 50% increased Parry Damage |
| **暮色守望之遗产** (`Legacy of Dusk Vigil`) | Req 65/Drop 65 | 1 Aldur's Legacy | Staves: Gain 30% of Physical Damage as Extra Fire Damage | Staves: Triggered Spells deal 20% increased Spell Damage |
| **艾丁的獠牙之遗产** (`Legacy of Edyrn's Tusks`) | Req 65/Drop 65 | 1 Aldur's Legacy | Body Armours: 120 to 160 Physical Thorns damage | Body Armours: 35% increased Thorns damage |
| **艾尔弗雷之遗产** (`Legacy of Elevore`) | Req 65/Drop 65 | 1 Aldur's Legacy | Helmets: Use a Random Charm when you Deflect a Hit | Helmets: Charms gain 0.5 charges per Second |
| **阿里安的拼凑之遗产** (`Legacy of Erian's Cobble`) | Req 65/Drop 65 | 1 Aldur's Legacy | Helmets: +30 to Accuracy Rating；+10 to maximum Life；+10 to maximum Mana；10% increased Rarity of Items found；10% increased Critical Hit Chance；+5 to all Attributes；+5% to all Elemental Resistances；3 Life Regeneration per second | Helmets: +20 to Armour；+20 to Evasion Rating；+20 to maximum Energy Shield |
| **厄维格之杖之遗产** (`Legacy of Ervig's Cane`) | Req 65/Drop 65 | 1 Aldur's Legacy | Staves: Enemies you Heavy Stun are permanently Crushed | Staves: Cannot be Light Stunned while Channeling |
| **符父之眼之遗产** (`Legacy of Eyes of the Runefather`) | Req 65/Drop 65 | 1 Aldur's Legacy | Shields: Off-hand Hits inflict Runefather's Challenge | Shields: +45% to Cold Resistance |
| **艾兹麦的荣光之遗产** (`Legacy of Ezomyte Peak`) | Req 65/Drop 65 | 1 Aldur's Legacy | Helmets: 15% increased Area of Effect；Unwavering Stance | Helmets: 50% reduced Slowing Potency of Debuffs on You |
| **毁面者之遗产** (`Legacy of Facebreaker`) | Req 65/Drop 65 | 1 Aldur's Legacy | Gloves: +1 to Armour per Strength | Gloves: 1% increased Damage per 15 Strength |
| **狐毛铠之遗产** (`Legacy of Foxshade`) | Req 65/Drop 65 | 1 Aldur's Legacy | Body Armours: 10% increased Movement Speed when on Full Life；100% increased Evasion Rating when on Full Life | Body Armours: 20% increased Evasion Rating |
| **破门者之遗产** (`Legacy of Gatecrasher`) | Req 65/Drop 65 | 1 Aldur's Legacy | Crossbows: Physical Damage from Hits also Contributes to Shock Chance | Crossbows: Loads an additional bolt |
| **翠绿獠牙之遗产** (`Legacy of Greentusk`) | Req 65/Drop 65 | 1 Aldur's Legacy | One Hand Swords: Parried Debuff lasts for an additional +1 second | One Hand Swords: 20% increased Parry Hit Area of Effect |
| **苍髯皓首之遗产** (`Legacy of Greymake`) | Req 65/Drop 65 | 1 Aldur's Legacy | Helmets: +50 to all Attributes | Helmets: +1 Maximum Life per Level |
| **猎猪大棒之遗产** (`Legacy of Hoghunt`) | Req 65/Drop 65 | 1 Aldur's Legacy | Two Hand Maces: +3% to Critical Hit Chance；Maim on Critical Hit | Two Hand Maces: 25% increased Attack Damage against Maimed Enemies |
| **柏安登的犄角之遗产** (`Legacy of Horns of Brynden`) | Req 65/Drop 65 | 1 Aldur's Legacy | Helmets: Gain 1 Rage on Melee Hit；Every Rage also grants 1% increased Armour | Helmets: +3 to Maximum Rage |
| **雷姆诺的夺命凶器之遗产** (`Legacy of Hrimnor's Hymn`) | Req 65/Drop 65 | 1 Aldur's Legacy | Two Hand Maces: 40% Surpassing chance for Slam Skills you use yourself to cause an Aftershock | Two Hand Maces: 15% Surpassing chance for Slam Skills you use yourself to cause an Aftershock |
| **铁箍战弓之遗产** (`Legacy of Ironbound`) | Req 65/Drop 65 | 1 Aldur's Legacy | Bows: Hits with this weapon have 1 to 3 Added Physical Damage per 1% Block Chance | Bows: 3% increased Block chance per 100 total Item Armour on Equipped Armour Items |
| **弧光守护者之遗产** (`Legacy of Keeper of the Arc`) | Req 65/Drop 65 | 1 Aldur's Legacy | Helmets: Runic Influx | Helmets: 25% increased Mana Regeneration Rate |
| **皇家卫甲之遗产** (`Legacy of Kingsguard`) | Req 65/Drop 65 | 1 Aldur's Legacy | Body Armours: Recover 5% of maximum Life for each Endurance Charge consumed | Body Armours: +30 to maximum Life |
| **军团的进击之遗产** (`Legacy of Legionstride`) | Req 65/Drop 65 | 1 Aldur's Legacy | Boots: +10% to Block chance | Boots: 10% reduced Damage taken from Projectile Hits |
| **生机之记之遗产** (`Legacy of Lifesprig`) | Req 65/Drop 65 | 1 Aldur's Legacy | Wands: After spending 200 mana your next Plant skill will be Overgrown | Wands: Leeches 1% of maximum Life when you Cast a Spell |
| **沉默之雷之遗产** (`Legacy of Mjölner`) | Req 65/Drop 65 | 1 Aldur's Legacy | One Hand Maces: +200 Intelligence Requirement；+3 to Level of all Lightning Skills | One Hand Maces: +1 to Level of all Lightning Skills |
| **北境凶爪之遗产** (`Legacy of Northpaw`) | Req 65/Drop 65 | 1 Aldur's Legacy | Gloves: Base Critical Hit Chance for Attacks with Weapons is 7% | Gloves: 15% increased Critical Damage Bonus |
| **橡木盟誓之遗产** (`Legacy of Oaksworn`) | Req 65/Drop 65 | 1 Aldur's Legacy | Shields: 50% increased Life Regeneration rate | Shields: 50 Life Regeneration per second |
| **欧本的壁垒之遗产** (`Legacy of Obern's Bastion`) | Req 65/Drop 65 | 1 Aldur's Legacy | Boots: 200% increased Stun Recovery | Boots: 40% reduced Chill Duration on you；40% reduced Freeze Duration on you |
| **欧罗瓦萨拉之遗产** (`Legacy of Olrovasara`) | Req 65/Drop 65 | 1 Aldur's Legacy | One Hand Maces: On Hitting an enemy, gains maximum added Lightning damage equal to；the enemy's Power for 20 seconds, up to a total of 120 | One Hand Maces: 15% increased Attack Speed |
| **骤雨之弦之遗产** (`Legacy of Quill Rain`) | Req 65/Drop 65 | 1 Aldur's Legacy | Bows: 50% increased Attack Speed；20% less Attack Damage | Bows: 70% increased Arrow Speed |
| **赤红短刃之遗产** (`Legacy of Redbeak`) | Req 65/Drop 65 | 1 Aldur's Legacy | One Hand Swords: 75% increased Damage while on Low Life | One Hand Swords: 5% increased maximum Life |
| **艾佐的诗篇之遗产** (`Legacy of Rondel de Ezo`) | Req 65/Drop 65 | 1 Aldur's Legacy | Bucklers: Curse Enemies with Enfeeble on Block | Bucklers: 100% increased Block chance against Projectiles |
| **符文猎手的呼唤之遗产** (`Legacy of Runeseeker's Call`) | Req 65/Drop 65 | 1 Aldur's Legacy | Wands: 65% increased effect of Socketed Runes | Wands: +100 to maximum Mana |
| **瑟尔的坚毅之遗产** (`Legacy of Serle's Grit`) | Req 65/Drop 65 | 1 Aldur's Legacy | One Hand Maces: Maximum Quality is 40% | One Hand Maces: Skills which Empower an Attack have 20% chance to not count that Attack |
| **塞丝克的汤匙之遗产** (`Legacy of Seske's Spoon`) | Req 65/Drop 65 | 1 Aldur's Legacy | Daggers: Hits Daze enemies that are on full life | Daggers: 25% increased Critical Hit chance with Ambushing Skills |
| **寒光剑之遗产** (`Legacy of Shiversting`) | Req 65/Drop 65 | 1 Aldur's Legacy | Two Hand Swords: Cannot be Frozen | Two Hand Swords: Gain 20% of Damage as Extra Cold Damage |
| **怨毒之花之遗产** (`Legacy of Spiteful Floret`) | Req 65/Drop 65 | 1 Aldur's Legacy | Talismans: Every 5 Rage also grants 5% of Damage taken Recouped as Life | Talismans: +10 to Strength |
| **斯塔空加之首之遗产** (`Legacy of Starkonja's Head`) | Req 65/Drop 65 | 1 Aldur's Legacy | Helmets: 100% increased Global Evasion Rating when on Low Life；5% of Damage from Hits is taken from your Damageable Companion's Life before you | Helmets: 5% of Damage from Hits is taken from your Damageable Companion's Life before you |
| **斯瓦林之遗产** (`Legacy of Svalinn`) | Req 65/Drop 65 | 1 Aldur's Legacy | Shields: Chance to Block Damage is Lucky；You take 20% of damage from Blocked Hits | Shields: +50 to maximum Runic Ward |
| **血棘之遗产** (`Legacy of The Blood Thorn`) | Req 65/Drop 65 | 1 Aldur's Legacy | Quarterstaves: Adds 10 to 17 Physical Damage | Quarterstaves: +5% to Thorns Critical Hit Chance |
| **溃灭之阵之遗产** (`Legacy of The Fallen Formation`) | Req 65/Drop 65 | 1 Aldur's Legacy | Body Armours: Allies in your Presence Regenerate Life equal to 2% of your maximum Life per second；Allies in your Presence Regenerate Mana equal to 2% of your maximum Mana per second | Body Armours: Banner Skills have 12% increased Aura Magnitudes |
| **豪侠骑士之遗产** (`Legacy of The Knight-errant`) | Req 65/Drop 65 | 1 Aldur's Legacy | Boots: Iron Reflexes | Boots: 25% increased Elemental Ailment Threshold |
| **哨望之遗产** (`Legacy of The Sentry`) | Req 65/Drop 65 | 1 Aldur's Legacy | Quarterstaves: Adds 23 to 34 Fire damage to Attacks；100% increased Flammability Magnitude | Quarterstaves: +2% to Maximum Fire Resistance |
| **笑面骑士之遗产** (`Legacy of The Smiling Knight`) | Req 65/Drop 65 | 1 Aldur's Legacy | Helmets: 50% chance to Aggravate Bleeding on targets you Critically Hit with Attacks | Helmets: 15% increased Critical Hit Chance |
| **破禁者之遗产** (`Legacy of The Unleashed`) | Req 65/Drop 65 | 1 Aldur's Legacy | Body Armours: 20% of Damage taken from Hits bypasses Energy Shield if Energy Shield is below half | Body Armours: 20% increased Armour while Shapeshifted |
| **厄难骑士之遗产** (`Legacy of The Vile Knight`) | Req 65/Drop 65 | 1 Aldur's Legacy | Helmets: Deal 4% increased Damage with Hits to Rare or Unique Enemies for each second they've ever been in your Presence, up to a maximum of 200% | Helmets: 20% increased Presence Area of Effect |
| **踏趾靴之遗产** (`Legacy of Trampletoe`) | Req 65/Drop 65 | 1 Aldur's Legacy | Boots: Deal 10% of Overkill damage to enemies within 2 metres of the enemy killed | Boots: 15% increased Global Physical Damage |
| **战壕砥柱之遗产** (`Legacy of Trenchtimbre`) | Req 65/Drop 65 | 1 Aldur's Legacy | One Hand Maces: Increases and Reductions to Minion Attack Speed also affect you | One Hand Maces: +1 to Level of all Minion Skills |
| **扭曲天穹之遗产** (`Legacy of Twisted Empyrean`) | Req 65/Drop 65 | 1 Aldur's Legacy | Two Hand Maces: Attacks with this Weapon have Added Cold Damage equal to 6% to 10% of maximum Mana | Two Hand Maces: 15% of Damage is taken from Mana before Life |
| **暴政之握之遗产** (`Legacy of Tyranny's Grip`) | Req 65/Drop 65 | 1 Aldur's Legacy | Spears: Strikes deal Splash Damage | Spears: Knocks Enemies Back on Hit |
| **苦行之履之遗产** (`Legacy of Wanderlust`) | Req 65/Drop 65 | 1 Aldur's Legacy | Boots: 66% reduced Slowing Potency of Debuffs on You | Boots: 5% increased Movement Speed |
| **凯琳飞翼之遗产** (`Legacy of Wings of Caelyn`) | Req 65/Drop 65 | 1 Aldur's Legacy | Helmets: Gain 1 Rage on Melee Hit；Every Rage also grants 1% increased Stun Threshold | Helmets: Every five Rage also grants you 1% increased Movement Speed |
| **寒冬噬咬之遗产** (`Legacy of Winter's Bite`) | Req 65/Drop 65 | 1 Aldur's Legacy | Daggers: Treat Cold Damage as though it was Physical for determining Impale Magnitude | Daggers: 40% increased Freeze Buildup |
| **伍夫之难之遗产** (`Legacy of Wulfsbane`) | Req 65/Drop 65 | 1 Aldur's Legacy | Shields: Intimidate Enemies on Block for 8 seconds | Shields: +25 to Strength |
| **梅德维德的照料** (`Medved's Tending`) | Req 1/Drop 65 | 1 | Body Armours: Can roll Soul modifiers | Body Armours: 3% increased maximum Life；3% increased maximum Mana |
| **奥杜尔之热情** (`Passion of Aldur`) | Req 1/Drop 65 | — | Weapon: Transforms all Cold and Lightning modifiers on the item into equivalent Fire modifiers | Weapon: 25% increased Fire Damage |
| **积累符文** (`Rune of Accumulation`) | Req 15/Drop 15 | 1 | Gloves: Gain 3 Life per Enemy Hit with Attacks；Gain 1 Mana per Enemy Hit with Attacks；Crossbow, Bow or Spear: On Hitting an enemy, gains maximum added Cold damage equal to the enemy's Power for 20 seconds, up to a total of 32 | Gloves: +30 to maximum Life；+30 to maximum Mana；Crossbow, Bow or Spear: 30% increased Freeze Buildup |
| **冲突符文** (`Rune of Confrontation`) | Req 15/Drop 15 | 1 | Quarterstaff or Spear: Gain 4 Rage on Melee Hit；-10 to Maximum Rage | Quarterstaff or Spear: 10% increased effects of Rage |
| **连贯符文** (`Rune of Consistency`) | Req 15/Drop 15 | 1 | Helmets: 200% increased Critical Hit Chance；You have no Critical Damage Bonus；Caster Weapon: 50% increased Spell Damage while your Companion is in your Presence | Helmets: Hits against you have 25% reduced Critical Damage Bonus；Caster Weapon: 8% increased Mana Recovery rate while your Companion is in your Presence |
| **巅峰符文** (`Rune of Culmination`) | Req 15/Drop 15 | 1 | Gloves: 50% chance to build an additional Combo on Hit；One Hand Mace or Quarterstaff: Rolls only the minimum or maximum Damage value for Physical Damage | Gloves: 5% increased Attack Speed；One Hand Mace or Quarterstaff: 20% increased Bleeding Duration |
| **根基符文** (`Rune of Foundations`) | Req 15/Drop 15 | 1 | Body Armours: +30 to Armour；+30 to Evasion Rating；+10 to maximum Energy Shield | Body Armours: +20 to maximum Life；+20 to maximum Mana |
| **解放符文** (`Rune of Liberation`) | Req 15/Drop 15 | 1 | Weapon: +1 Charm Slot；Boots: +0.3 metres to Dodge Roll distance | Weapon: Charms gain 0.25 charges per Second；Boots: 30% increased Armour if you haven't Dodge Rolled Recently |
| **延伸符文** (`Rune of Reach`) | Req 15/Drop 15 | 1 | Helmets: Remnants you create have 15% increased effect；Wand or Staff: Remnants you create have 25% reduced effect；Remnants can be collected from 50% further away | Helmets: Recover 3% of Maximum Mana when you collect a Remnant；Wand or Staff: 20% increased Exposure Effect |
| **声望符文** (`Rune of Renown`) | Req 15/Drop 15 | 1 | Gloves: 50% increased Glory generation；Caster Weapon: Archon recovery period expires 30% faster | Gloves: Banner Skills have 20% increased Aura Magnitudes；Caster Weapon: 30% increased Archon Buff duration |
| **绽放符文** (`Rune of the Blossom`) | Req 15/Drop 15 | 1 | Body Armours: +50 to Spirit；-1 to Spirit per 2 Levels | Body Armours: 5% increased Spirit Reservation Efficiency of Skills |
| **狩猎符文** (`Rune of the Hunt`) | Req 15/Drop 15 | 1 | Boots: 8% increased Movement Speed while Sprinting；Sceptres: Companions deal 30% increased Damage | Boots: 50% increased Stun Recovery；Sceptres: 8% increased Mana Recovery rate while your Companion is in your Presence |
| **棱镜符文** (`Rune of the Prism`) | Req 15/Drop 15 | 1 | Body Armours: -10% to all Maximum Elemental Resistances；+20% to all Elemental Resistances | Body Armours: 20% of Damage is taken from Mana before Life |
| **命焰符文** (`Rune of Vital Flame`) | Req 15/Drop 15 | 1 | One Hand Mace, Two Hand Mace or Talisman: Adds 13 to 16 Fire Damage；15% of Skill Mana Costs Converted to Life Costs | One Hand Mace, Two Hand Mace or Talisman: 30% increased Ignite Magnitude |
| **活力符文** (`Rune of Vitality`) | Req 15/Drop 15 | 1 | Weapon: +80 to maximum Life；Shields: Recover 15 Life when you Block | Weapon: 15% increased amount of Life Leeched；Shields: 5% increased maximum Life |
| **萨奇沃的碎砾符文** (`Saqawal's Rune of Erosion`) | Req 50/Drop 65 | 1 | Helmets: 25% increased Exposure Effect | Helmets: 15% increased Magnitude of Non-Damaging Ailments you inflict |
| **萨奇沃的回忆符文** (`Saqawal's Rune of Memory`) | Req 50/Drop 65 | 1 | Helmets: 2% increased Experience gain | Helmets: +10% to all Elemental Resistances |
| **萨奇沃的苍空符文** (`Saqawal's Rune of the Sky`) | Req 50/Drop 65 | 1 | Martial Weapon: Gain 5% of Damage as Extra Damage of all Elements；Wand or Staff: Gain 7% of Damage as Extra Damage of all Elements | Martial Weapon: 8% chance to gain an additional random Charge when you gain a Charge；Wand or Staff: 12% chance when collecting an Elemental Infusion to gain an；additional Elemental Infusion of the same type |
| **瑟尔的凯旋** (`Serle's Triumph`) | Req 1/Drop 65 | 1 | All Equipment: +1 Suffix Modifier allowed | — |
| **吉尔特领主的荒野符文** (`Thane Girt's Rune of Wildness`) | Req 50/Drop 65 | 1 | Wand or Staff: 25% chance for Spell Skills to fire 2 additional Projectiles | Wand or Staff: Every Rage also grants 1% increased Spell Damage |
| **格兰内尔领主的掌控符文** (`Thane Grannell's Rune of Mastery`) | Req 50/Drop 65 | 1 | Gloves: 30% increased Magnitude of Non-Damaging Ailments you inflict | Gloves: 15% increased Duration of Elemental Ailments on Enemies |
| **雷尔德领主的春光符文** (`Thane Leld's Rune of Spring`) | Req 50/Drop 65 | 1 | Martial Weapon: Adds 1 to 60 Lightning Damage against Shocked Enemies | Martial Weapon: +2% to Maximum Lightning Resistance |
| **默克领主的仲夏符文** (`Thane Myrk's Rune of Summer`) | Req 50/Drop 65 | 1 | Martial Weapon: Adds 23 to 34 Fire Damage to Attacks against Ignited Enemies | Martial Weapon: +2% to Maximum Fire Resistance |
| **巨狼之利爪符文** (`The Greatwolf's Rune of Claws`) | Req 50/Drop 65 | 1 | Gloves: Adds 5 to 12 Physical Damage to Attacks | Gloves: Fissure Skills have +2 to Limit |
| **巨狼之意志符文** (`The Greatwolf's Rune of Willpower`) | Req 50/Drop 65 | 1 | Body Armours: 15% of Damage is taken from Mana before Life | Body Armours: 8% of Maximum Life Converted to Energy Shield |
| **斯鲁德的神力** (`Thrud's Might`) | Req 1/Drop 65 | 1 | Weapon: Can roll Destruction modifiers | Weapon: +5% to all Elemental Resistances |
| **乌崔德的星辰** (`Uhtred's Sidereus`) | Req 1/Drop 65 | 1 | Boots: Can roll Chronomancy modifiers | Boots: 10% increased Cooldown Recovery Rate |
| **沃拉娜的屠戮** (`Vorana's Carnage`) | Req 1/Drop 65 | 1 | Helmets: Can roll Berserking modifiers | Helmets: Gain 2 Rage on Melee Hit |
| **湮灭之结界符文** (`Warding Rune of Annihilation`) | Req 30/Drop 30 | 1 | Martial Weapon: Attacks spend 5% of your maximum Runic Ward if possible to gain that much added Physical damage | Martial Weapon: 10% reduced Runic Ward Cost Efficiency |
| **电枢之结界符文** (`Warding Rune of Armature`) | Req 45/Drop 45 | 1 | Martial Weapon: Gain maximum Runic Ward equal to 15% of this Weapon's maximum damage | Martial Weapon: 5% increased Attack Speed while missing Runic Ward |
| **护卫之结界符文** (`Warding Rune of Bodyguards`) | Req 45/Drop 45 | 1 | Sceptres: Minions in your Presence have Onslaught while you are on Low Runic Ward | Sceptres: Damage of Enemies Hitting you is Unlucky if；your Runic Ward has been damaged Recently |
| **勇气之结界符文** (`Warding Rune of Courage`) | Req 15/Drop 15 | — | Helmets: 25% increased Armour and Evasion Rating while on Low Runic Ward | Helmets: 20% increased Armour and Evasion Rating when on Low Life |
| **绝望之结界符文** (`Warding Rune of Desperation`) | Req 15/Drop 15 | — | Wand or Staff: Spell damage Penetrates 25% of enemy Elemental Resistances while on Low Runic Ward | Wand or Staff: 12% increased Elemental Damage |
| **瓦解之结界符文** (`Warding Rune of Disintegration`) | Req 15/Drop 15 | — | Martial Weapon: Attacks Break Armour equal to 15% of maximum Runic Ward | Martial Weapon: Break 10% increased Armour |
| **分点之结界符文** (`Warding Rune of Equinox`) | Req 45/Drop 45 | 1 | Caster Weapon: 60% less Mana Regeneration Rate；Mana Recovery from Regeneration is also applied to Runic Ward | Caster Weapon: 20% increased Runic Ward Regeneration Rate if you've dealt a Critical Hit Recently |
| **瞥视之结界符文** (`Warding Rune of Glancing`) | Req 30/Drop 30 | — | Body Armours: +3 to Deflection Rating per 10 maximum Runic Ward | Body Armours: Prevent +1% of Damage from Deflected Hits |
| **心脏之结界符文** (`Warding Rune of Heart`) | Req 30/Drop 30 | 1 | Body Armours: Gain 5% of maximum Life as Extra maximum Runic Ward | Body Armours: 1% more Runic Ward Regeneration rate per 2% of maximum Runic Ward lost from Hits Recently, up to 100% more |
| **虚化之结界符文** (`Warding Rune of Hollowing`) | Req 45/Drop 45 | 1 | Caster Weapon: Gain 15% of maximum Life as Extra maximum Runic Ward；15% less maximum Life | Caster Weapon: +1% to all Maximum Elemental Resistances while on full Runic Ward |
| **滋养之结界符文** (`Warding Rune of Nourishment`) | Req 15/Drop 15 | 1 | Armour: 15% Life Recovery from Flasks also applies to Runic Ward | Armour: 15% increased Life Recovery from Flasks |
| **痴迷之结界符文** (`Warding Rune of Obsession`) | Req 45/Drop 45 | 1 | Wands: All damage taken bypasses Runic Ward；Runic Ward Regeneration Rate is doubled | Wands: 12% increased maximum Runic Ward |
| **保护之结界符文** (`Warding Rune of Protection`) | Req 15/Drop 15 | 1 | Armour: Every 4 seconds, gain Guard equal to 20% of maximum Runic Ward for 2 seconds | Armour: 8% increased Guard gained |
| **巩固之结界符文** (`Warding Rune of Reinforcement`) | Req 15/Drop 15 | — | Armour: 20% increased Runic Ward | Armour: Gain 2% of maximum Life as Extra maximum Runic Ward |
| **回收之结界符文** (`Warding Rune of Salvaging`) | Req 30/Drop 30 | 1 | Sceptres: Recover 3% of maximum Runic Ward when one of your Reviving Minions is Killed | Sceptres: Recover 3% of maximum Life when one of your Minions is Revived |
| **稳定之结界符文** (`Warding Rune of Stability`) | Req 30/Drop 30 | — | Shields: +4 to Stun Threshold per 10 maximum Runic Ward | Shields: 15% increased Stun buildup while Shapeshifted |
| **共生之结界符文** (`Warding Rune of Symbiosis`) | Req 30/Drop 30 | 1 | Boots: 1% increased Energy Shield Recharge Rate per 30 maximum Runic Ward | Boots: Regenerate 1% of maximum Energy Shield per second |

### 2.2 高阶与完美常规符文 (`Greater & Perfect Runes`)（共 34 枚）

| 名称 (中 / 英) | 需求/掉落 | 限装 | 各部位镶嵌效果 (`Weapon / Armour / Shield / Focus...`) | 萨满绑定 (`Bonded`) |
| :--- | :---: | :---: | :--- | :--- |
| **高级行家符文** (`Greater Adept Rune`) | Req 30/Drop 52 | — | All Equipment: +12 to Dexterity | Martial Weapon: Adds 6 to 10 Physical Damage to Attacks；Adds 1 to 16 Lightning damage to Attacks；Wand or Staff: +80 to Evasion Rating；Armour: +20 to maximum Life；+20 to maximum Mana |
| **高级身躯符文** (`Greater Body Rune`) | Req 30/Drop 57 | — | Martial Weapon: Leeches 7% of Physical Damage as Life；Wand or Staff: +60 to maximum Energy Shield；Armour: +75 to maximum Life | Martial Weapon: 5% increased maximum Life；Wand or Staff: 5% increased maximum Life；Armour: +20 to maximum Life；+20 to maximum Mana |
| **高级充能符文** (`Greater Charging Rune`) | Req 30/Drop 52 | — | Armour: 16% increased Runic Ward Regeneration Rate | Armour: Regenerate 20 Runic Ward per second |
| **高级沙漠符文** (`Greater Desert Rune`) | Req 30/Drop 52 | — | Martial Weapon: Adds 13 to 16 Fire Damage；Wand or Staff: Gain 16% of Damage as Extra Fire Damage；Armour: +18% to Fire Resistance | Martial Weapon: 30% increased Ignite Magnitude；Wand or Staff: 30% increased Ignite Magnitude；Armour: +20 to maximum Life；+20 to maximum Mana |
| **高级冰川符文** (`Greater Glacial Rune`) | Req 30/Drop 52 | — | Martial Weapon: Adds 9 to 15 Cold Damage；Wand or Staff: Gain 16% of Damage as Extra Cold Damage；Armour: +18% to Cold Resistance | Martial Weapon: 30% increased Freeze Buildup；Wand or Staff: 30% increased Freeze Buildup；Armour: +20 to maximum Life；+20 to maximum Mana |
| **高级启迪符文** (`Greater Inspiration Rune`) | Req 30/Drop 62 | — | Martial Weapon: Gain 30 Mana per enemy killed；Wand or Staff: 30% increased Mana Regeneration Rate；Armour: 18% increased Mana Regeneration Rate | Martial Weapon: 12% of Skill Mana Costs Converted to Life Costs；Wand or Staff: 16% increased Mana Cost Efficiency；Armour: +20 to maximum Life；+20 to maximum Mana |
| **高级钢铁符文** (`Greater Iron Rune`) | Req 30/Drop 52 | — | Martial Weapon: 18% increased Physical Damage；Wand or Staff: 50% increased Spell Damage；Armour: 18% increased Armour, Evasion and Energy Shield | Martial Weapon: 20% increased effect of Fully Broken Armour；Wand or Staff: 15% increased Immobilisation Buildup；Armour: +20 to maximum Life；+20 to maximum Mana |
| **高级心灵符文** (`Greater Mind Rune`) | Req 30/Drop 57 | — | Martial Weapon: Leeches 7% of Physical Damage as Mana；Wand or Staff: +75 to maximum Mana；Armour: +40 to maximum Mana | Martial Weapon: 5% increased maximum Mana；Wand or Staff: 5% increased maximum Mana；Armour: +20 to maximum Life；+20 to maximum Mana |
| **高级重生符文** (`Greater Rebirth Rune`) | Req 30/Drop 62 | — | Martial Weapon: Gain 35 Life per enemy killed；Wand or Staff: 10% increased Energy Shield Recharge Rate；Armour: Regenerate 0.45% of maximum Life per second | Martial Weapon: Regenerate 0.4% of maximum Life per second；Wand or Staff: 8% of Damage taken Recouped as Life；Armour: +20 to maximum Life；+20 to maximum Mana |
| **高级坚毅符文** (`Greater Resolve Rune`) | Req 30/Drop 52 | — | All Equipment: +12 to Intelligence | Martial Weapon: Adds 6 to 10 Physical Damage to Attacks；Adds 5 to 8 Cold damage to Attacks；Wand or Staff: +50 to maximum Energy Shield；Armour: +20 to maximum Life；+20 to maximum Mana |
| **高级健壮符文** (`Greater Robust Rune`) | Req 30/Drop 52 | — | All Equipment: +12 to Strength | Martial Weapon: Adds 6 to 10 Physical Damage to Attacks；Adds 6 to 10 Fire damage to Attacks；Wand or Staff: +100 to Armour；Armour: +20 to maximum Life；+20 to maximum Mana |
| **高级迅捷符文** (`Greater Rune of Alacrity`) | Req 1/Drop 65 | — | Martial Weapon: 8% increased Skill Speed；Armour: Debuffs on you expire 8% faster | Martial Weapon: 15% increased Reservation Efficiency of Herald Skills；Armour: 15% increased Elemental Ailment Threshold |
| **高级领袖符文** (`Greater Rune of Leadership`) | Req 1/Drop 65 | — | Martial Weapon: Minions Gain 10% of their Physical Damage as Extra Lightning Damage；Armour: Minions take 10% of Physical Damage as Lightning Damage | Martial Weapon: Minions deal 20% increased Damage；Armour: Minions have +10% to all Elemental Resistances |
| **高级尊贵符文** (`Greater Rune of Nobility`) | Req 1/Drop 65 | — | Martial Weapon: Attacks with this Weapon have 10% chance to inflict Exposure；Armour: 10% reduced effect of Shock on you | Martial Weapon: 20% increased Exposure Effect；Armour: 10% reduced Shock duration on you |
| **高级奉纳符文** (`Greater Rune of Tithing`) | Req 1/Drop 65 | — | Martial Weapon: Meta Skills gain 10% increased Energy；Armour: 1 to 100 Lightning Thorns damage | Martial Weapon: Invocated Spells have 25% chance to consume half as much Energy；Armour: 15% increased Thorns damage |
| **高级磐石符文** (`Greater Stone Rune`) | Req 30/Drop 59 | — | Martial Weapon: Causes 40% increased Stun Buildup；Wand or Staff: Add 14% of maximum Energy Shield to your Stun Threshold；Armour: +110 to Stun and Ailment Threshold | Martial Weapon: 40% increased Damage against Immobilised Enemies；Wand or Staff: 30% increased Immobilisation Buildup；Armour: +20 to maximum Life；+20 to maximum Mana |
| **高级风暴符文** (`Greater Storm Rune`) | Req 30/Drop 52 | — | Martial Weapon: Adds 1 to 30 Lightning Damage；Wand or Staff: Gain 16% of Damage as Extra Lightning Damage；Armour: +18% to Lightning Resistance | Martial Weapon: 30% increased Magnitude of Shock you inflict；Wand or Staff: 30% increased Magnitude of Shock you inflict；Armour: +20 to maximum Life；+20 to maximum Mana |
| **高级幻象符文** (`Greater Vision Rune`) | Req 30/Drop 59 | — | Martial Weapon: +120 to Accuracy Rating；Wand or Staff: 24% increased Critical Hit Chance for Spells；Armour: 16% increased Life and Mana Recovery from Flasks | Martial Weapon: Attacks have +1% to Critical Hit Chance；Wand or Staff: 25% increased Critical Damage Bonus；Armour: +20 to maximum Life；+20 to maximum Mana |
| **高级结界符文** (`Greater Ward Rune`) | Req 30/Drop 52 | — | Armour: +25 to maximum Runic Ward | Armour: 15% increased Global Armour, Evasion and Energy Shield |
| **完美行家符文** (`Perfect Adept Rune`) | Req 50/Drop 65 | — | All Equipment: +15 to Dexterity | Martial Weapon: Adds 6 to 10 Physical Damage to Attacks；Adds 1 to 16 Lightning damage to Attacks；Wand or Staff: +80 to Evasion Rating；Armour: +20 to maximum Life；+20 to maximum Mana |
| **完美身躯符文** (`Perfect Body Rune`) | Req 50/Drop 65 | — | Martial Weapon: Leeches 8% of Physical Damage as Life；Wand or Staff: +75 to maximum Energy Shield；Armour: +90 to maximum Life | Martial Weapon: 5% increased maximum Life；Wand or Staff: 5% increased maximum Life；Armour: +20 to maximum Life；+20 to maximum Mana |
| **完美充能符文** (`Perfect Charging Rune`) | Req 50/Drop 65 | — | Armour: 20% increased Runic Ward Regeneration Rate | Armour: Regenerate 25 Runic Ward per second |
| **完美沙漠符文** (`Perfect Desert Rune`) | Req 50/Drop 65 | — | Martial Weapon: Adds 17 to 20 Fire Damage；Wand or Staff: Gain 18% of Damage as Extra Fire Damage；Armour: +22% to Fire Resistance | Martial Weapon: 30% increased Ignite Magnitude；Wand or Staff: 30% increased Ignite Magnitude；Armour: +20 to maximum Life；+20 to maximum Mana |
| **完美冰川符文** (`Perfect Glacial Rune`) | Req 50/Drop 65 | — | Martial Weapon: Adds 16 to 20 Cold Damage；Wand or Staff: Gain 18% of Damage as Extra Cold Damage；Armour: +22% to Cold Resistance | Martial Weapon: 30% increased Freeze Buildup；Wand or Staff: 30% increased Freeze Buildup；Armour: +20 to maximum Life；+20 to maximum Mana |
| **完美启迪符文** (`Perfect Inspiration Rune`) | Req 50/Drop 65 | — | Martial Weapon: Gain 40 Mana per enemy killed；Wand or Staff: 35% increased Mana Regeneration Rate；Armour: 21% increased Mana Regeneration Rate | Martial Weapon: 12% of Skill Mana Costs Converted to Life Costs；Wand or Staff: 16% increased Mana Cost Efficiency；Armour: +20 to maximum Life；+20 to maximum Mana |
| **完美钢铁符文** (`Perfect Iron Rune`) | Req 50/Drop 65 | — | Martial Weapon: 20% increased Physical Damage；Wand or Staff: 60% increased Spell Damage；Armour: 20% increased Armour, Evasion and Energy Shield | Martial Weapon: 20% increased effect of Fully Broken Armour；Wand or Staff: 15% increased Immobilisation Buildup；Armour: +20 to maximum Life；+20 to maximum Mana |
| **完美心灵符文** (`Perfect Mind Rune`) | Req 50/Drop 65 | — | Martial Weapon: Leeches 8% of Physical Damage as Mana；Wand or Staff: +90 to maximum Mana；Armour: +50 to maximum Mana | Martial Weapon: 5% increased maximum Mana；Wand or Staff: 5% increased maximum Mana；Armour: +20 to maximum Life；+20 to maximum Mana |
| **完美重生符文** (`Perfect Rebirth Rune`) | Req 50/Drop 65 | — | Martial Weapon: Gain 45 Life per enemy killed；Wand or Staff: 12% increased Energy Shield Recharge Rate；Armour: Regenerate 0.5% of maximum Life per second | Martial Weapon: Regenerate 0.4% of maximum Life per second；Wand or Staff: 8% of Damage taken Recouped as Life；Armour: +20 to maximum Life；+20 to maximum Mana |
| **完美坚毅符文** (`Perfect Resolve Rune`) | Req 50/Drop 65 | — | All Equipment: +15 to Intelligence | Martial Weapon: Adds 6 to 10 Physical Damage to Attacks；Adds 5 to 8 Cold damage to Attacks；Wand or Staff: +50 to maximum Energy Shield；Armour: +20 to maximum Life；+20 to maximum Mana |
| **完美健壮符文** (`Perfect Robust Rune`) | Req 50/Drop 65 | — | All Equipment: +15 to Strength | Martial Weapon: Adds 6 to 10 Physical Damage to Attacks；Adds 6 to 10 Fire damage to Attacks；Wand or Staff: +100 to Armour；Armour: +20 to maximum Life；+20 to maximum Mana |
| **完美磐石符文** (`Perfect Stone Rune`) | Req 50/Drop 65 | — | Martial Weapon: Causes 50% increased Stun Buildup；Wand or Staff: Add 16% of maximum Energy Shield to your Stun Threshold；Armour: +140 to Stun and Ailment Threshold | Martial Weapon: 40% increased Damage against Immobilised Enemies；Wand or Staff: 30% increased Immobilisation Buildup；Armour: +20 to maximum Life；+20 to maximum Mana |
| **完美风暴符文** (`Perfect Storm Rune`) | Req 50/Drop 65 | — | Martial Weapon: Adds 1 to 40 Lightning Damage；Wand or Staff: Gain 18% of Damage as Extra Lightning Damage；Armour: +22% to Lightning Resistance | Martial Weapon: 30% increased Magnitude of Shock you inflict；Wand or Staff: 30% increased Magnitude of Shock you inflict；Armour: +20 to maximum Life；+20 to maximum Mana |
| **完美幻象符文** (`Perfect Vision Rune`) | Req 50/Drop 65 | — | Martial Weapon: +150 to Accuracy Rating；Wand or Staff: 28% increased Critical Hit Chance for Spells；Armour: 20% increased Life and Mana Recovery from Flasks | Martial Weapon: Attacks have +1% to Critical Hit Chance；Wand or Staff: 25% increased Critical Damage Bonus；Armour: +20 to maximum Life；+20 to maximum Mana |
| **完美结界符文** (`Perfect Ward Rune`) | Req 50/Drop 65 | — | Armour: +30 to maximum Runic Ward | Armour: 15% increased Global Armour, Evasion and Energy Shield |

### 2.3 标准基础符文 (`Regular Runes`)（共 20 枚）

| 名称 (中 / 英) | 需求/掉落 | 限装 | 各部位镶嵌效果 (`Weapon / Armour / Shield / Focus...`) | 萨满绑定 (`Bonded`) |
| :--- | :---: | :---: | :--- | :--- |
| **行家符文** (`Adept Rune`) | Req 15/Drop 31 | — | All Equipment: +9 to Dexterity | Martial Weapon: Adds 6 to 10 Physical Damage to Attacks；Adds 1 to 16 Lightning damage to Attacks；Wand or Staff: +80 to Evasion Rating；Armour: +20 to maximum Life；+20 to maximum Mana |
| **身躯符文** (`Body Rune`) | Req 15/Drop 37 | — | Martial Weapon: Leeches 6% of Physical Damage as Life；Wand or Staff: +45 to maximum Energy Shield；Armour: +60 to maximum Life | Martial Weapon: 5% increased maximum Life；Wand or Staff: 5% increased maximum Life；Armour: +20 to maximum Life；+20 to maximum Mana |
| **充能符文** (`Charging Rune`) | Req 15/Drop 31 | — | Armour: 12% increased Runic Ward Regeneration Rate | Armour: Regenerate 15 Runic Ward per second |
| **沙漠符文** (`Desert Rune`) | Req 15/Drop 31 | — | Martial Weapon: Adds 7 to 11 Fire Damage；Wand or Staff: Gain 14% of Damage as Extra Fire Damage；Armour: +14% to Fire Resistance | Martial Weapon: 30% increased Ignite Magnitude；Wand or Staff: 30% increased Ignite Magnitude；Armour: +20 to maximum Life；+20 to maximum Mana |
| **新生本能** (`Emergent Instinct`) | Req 60/Drop 65 | 1 Ancient Augment | Helmets: Targets that are Blinded, Maimed, and Bleeding cannot Evade your Hits；Gloves: Regenerate 5% of maximum Life per Second if you have used a Command Skill Recently；Body Armours: Thorns Damage is Lucky against targets with Fully Broken Armour | Helmets: 30% increased Immobilisation Buildup；Gloves: 20% increased Life Regeneration rate；Body Armours: 30% increased Thorns damage |
| **新生可能** (`Emergent Possibility`) | Req 60/Drop 65 | 1 Ancient Augment | Body Armours: 15% of Chaos Damage from Hits taken as Damage of a random Element；Gloves: Gain 1% of Damage as Extra Damage of a random Element per；Rune Socketed in Equipped Items；Boots: 50% increased Runic Ward Regeneration Rate while Sprinting | Body Armours: +13% to Chaos Resistance；Gloves: 20% increased Elemental Damage；Boots: 15% increased Runic Ward Cost Efficiency |
| **新生防护** (`Emergent Protection`) | Req 60/Drop 65 | 1 Ancient Augment | Helmets: Gain 1 Endurance Charge on reaching Low Life, only once every 2 seconds；Gloves: Banners also grant 2% of Life Regenerated per second to affected targets；Boots: When you stop Sprinting, gain Guard equal to 4% of maximum Life per second spent Sprinting, up to a maximum of 20%, for 4 seconds | Helmets: 40% increased Endurance Charge Duration；Gloves: Regenerate 0.5% of maximum Life per second；Boots: 20% increased Guard gained |
| **新生活力** (`Emergent Vigour`) | Req 60/Drop 65 | 1 Ancient Augment | Helmets: +1 to maximum Life per 8 Armour on Equipped Helmet；Body Armours: Gain Maximum Energy Shield equal to 50% of total；Strength Requirements of Equipped Armour Items；Boots: Hits against you have no Critical Damage Bonus while on Consecrated Ground | Helmets: +20 to Spirit；Body Armours: +20 to Strength；Boots: 20% increased Effect of Consecrated Ground you create |
| **冰川符文** (`Glacial Rune`) | Req 15/Drop 31 | — | Martial Weapon: Adds 6 to 10 Cold Damage；Wand or Staff: Gain 14% of Damage as Extra Cold Damage；Armour: +14% to Cold Resistance | Martial Weapon: 30% increased Freeze Buildup；Wand or Staff: 30% increased Freeze Buildup；Armour: +20 to maximum Life；+20 to maximum Mana |
| **启迪符文** (`Inspiration Rune`) | Req 15/Drop 45 | — | Martial Weapon: Gain 20 Mana per enemy killed；Wand or Staff: 25% increased Mana Regeneration Rate；Armour: 15% increased Mana Regeneration Rate | Martial Weapon: 12% of Skill Mana Costs Converted to Life Costs；Wand or Staff: 16% increased Mana Cost Efficiency；Armour: +20 to maximum Life；+20 to maximum Mana |
| **钢铁符文** (`Iron Rune`) | Req 15/Drop 31 | — | Martial Weapon: 16% increased Physical Damage；Wand or Staff: 40% increased Spell Damage；Armour: 16% increased Armour, Evasion and Energy Shield | Martial Weapon: 20% increased effect of Fully Broken Armour；Wand or Staff: 15% increased Immobilisation Buildup；Armour: +20 to maximum Life；+20 to maximum Mana |
| **大师符文** (`Masterwork Rune`) | Req 1/Drop 37 | — | All Equipment: Upgrades a socketed Rune | — |
| **心灵符文** (`Mind Rune`) | Req 15/Drop 37 | — | Martial Weapon: Leeches 6% of Physical Damage as Mana；Wand or Staff: +60 to maximum Mana；Armour: +30 to maximum Mana | Martial Weapon: 5% increased maximum Mana；Wand or Staff: 5% increased maximum Mana；Armour: +20 to maximum Life；+20 to maximum Mana |
| **重生符文** (`Rebirth Rune`) | Req 15/Drop 45 | — | Martial Weapon: Gain 25 Life per enemy killed；Wand or Staff: 8% increased Energy Shield Recharge Rate；Armour: Regenerate 0.4% of maximum Life per second | Martial Weapon: Regenerate 0.4% of maximum Life per second；Wand or Staff: 8% of Damage taken Recouped as Life；Armour: +20 to maximum Life；+20 to maximum Mana |
| **坚毅符文** (`Resolve Rune`) | Req 15/Drop 31 | — | All Equipment: +9 to Intelligence | Martial Weapon: Adds 6 to 10 Physical Damage to Attacks；Adds 5 to 8 Cold damage to Attacks；Wand or Staff: +50 to maximum Energy Shield；Armour: +20 to maximum Life；+20 to maximum Mana |
| **健壮符文** (`Robust Rune`) | Req 15/Drop 31 | — | All Equipment: +9 to Strength | Martial Weapon: Adds 6 to 10 Physical Damage to Attacks；Adds 6 to 10 Fire damage to Attacks；Wand or Staff: +100 to Armour；Armour: +20 to maximum Life；+20 to maximum Mana |
| **磐石符文** (`Stone Rune`) | Req 15/Drop 41 | — | Martial Weapon: Causes 30% increased Stun Buildup；Wand or Staff: Add 12% of maximum Energy Shield to your Stun Threshold；Armour: +80 to Stun and Ailment Threshold | Martial Weapon: 40% increased Damage against Immobilised Enemies；Wand or Staff: 30% increased Immobilisation Buildup；Armour: +20 to maximum Life；+20 to maximum Mana |
| **风暴符文** (`Storm Rune`) | Req 15/Drop 31 | — | Martial Weapon: Adds 1 to 20 Lightning Damage；Wand or Staff: Gain 14% of Damage as Extra Lightning Damage；Armour: +14% to Lightning Resistance | Martial Weapon: 30% increased Magnitude of Shock you inflict；Wand or Staff: 30% increased Magnitude of Shock you inflict；Armour: +20 to maximum Life；+20 to maximum Mana |
| **幻象符文** (`Vision Rune`) | Req 15/Drop 41 | — | Martial Weapon: +90 to Accuracy Rating；Wand or Staff: 20% increased Critical Hit Chance for Spells；Armour: 12% increased Life and Mana Recovery from Flasks | Martial Weapon: Attacks have +1% to Critical Hit Chance；Wand or Staff: 25% increased Critical Damage Bonus；Armour: +20 to maximum Life；+20 to maximum Mana |
| **结界符文** (`Ward Rune`) | Req 15/Drop 31 | — | Armour: +20 to maximum Runic Ward | Armour: 15% increased Global Armour, Evasion and Energy Shield |

### 2.4 低阶开荒符文 (`Lesser Runes`)（共 15 枚）

| 名称 (中 / 英) | 需求/掉落 | 限装 | 各部位镶嵌效果 (`Weapon / Armour / Shield / Focus...`) | 萨满绑定 (`Bonded`) |
| :--- | :---: | :---: | :--- | :--- |
| **次级行家符文** (`Lesser Adept Rune`) | Req 1/Drop 5 | — | All Equipment: +6 to Dexterity | Martial Weapon: Adds 6 to 10 Physical Damage to Attacks；Adds 1 to 16 Lightning damage to Attacks；Wand or Staff: +80 to Evasion Rating；Armour: +20 to maximum Life；+20 to maximum Mana |
| **次级身躯符文** (`Lesser Body Rune`) | Req 1/Drop 11 | — | Martial Weapon: Leeches 5% of Physical Damage as Life；Wand or Staff: +30 to maximum Energy Shield；Armour: +30 to maximum Life | Martial Weapon: 5% increased maximum Life；Wand or Staff: 5% increased maximum Life；Armour: +20 to maximum Life；+20 to maximum Mana |
| **次级充能符文** (`Lesser Charging Rune`) | Req 1/Drop 5 | — | Armour: 8% increased Runic Ward Regeneration Rate | Armour: Regenerate 10 Runic Ward per second |
| **次级沙漠符文** (`Lesser Desert Rune`) | Req 1/Drop 5 | — | Martial Weapon: Adds 4 to 6 Fire Damage；Wand or Staff: Gain 12% of Damage as Extra Fire Damage；Armour: +10% to Fire Resistance | Martial Weapon: 30% increased Ignite Magnitude；Wand or Staff: 30% increased Ignite Magnitude；Armour: +20 to maximum Life；+20 to maximum Mana |
| **次级冰川符文** (`Lesser Glacial Rune`) | Req 1/Drop 5 | — | Martial Weapon: Adds 3 to 5 Cold Damage；Wand or Staff: Gain 12% of Damage as Extra Cold Damage；Armour: +10% to Cold Resistance | Martial Weapon: 30% increased Freeze Buildup；Wand or Staff: 30% increased Freeze Buildup；Armour: +20 to maximum Life；+20 to maximum Mana |
| **次级启迪符文** (`Lesser Inspiration Rune`) | Req 1/Drop 21 | — | Martial Weapon: Gain 10 Mana per enemy killed；Wand or Staff: 20% increased Mana Regeneration Rate；Armour: 12% increased Mana Regeneration Rate | Martial Weapon: 12% of Skill Mana Costs Converted to Life Costs；Wand or Staff: 16% increased Mana Cost Efficiency；Armour: +20 to maximum Life；+20 to maximum Mana |
| **次级钢铁符文** (`Lesser Iron Rune`) | Req 1/Drop 5 | — | Martial Weapon: 14% increased Physical Damage；Wand or Staff: 25% increased Spell Damage；Armour: 14% increased Armour, Evasion and Energy Shield | Martial Weapon: 20% increased effect of Fully Broken Armour；Wand or Staff: 15% increased Immobilisation Buildup；Armour: +20 to maximum Life；+20 to maximum Mana |
| **次级心灵符文** (`Lesser Mind Rune`) | Req 1/Drop 11 | — | Martial Weapon: Leeches 5% of Physical Damage as Mana；Wand or Staff: +45 to maximum Mana；Armour: +20 to maximum Mana | Martial Weapon: 5% increased maximum Mana；Wand or Staff: 5% increased maximum Mana；Armour: +20 to maximum Life；+20 to maximum Mana |
| **次级重生符文** (`Lesser Rebirth Rune`) | Req 1/Drop 21 | — | Martial Weapon: Gain 15 Life per enemy killed；Wand or Staff: 6% increased Energy Shield Recharge Rate；Armour: Regenerate 0.35% of maximum Life per second | Martial Weapon: Regenerate 0.4% of maximum Life per second；Wand or Staff: 8% of Damage taken Recouped as Life；Armour: +20 to maximum Life；+20 to maximum Mana |
| **次级坚毅符文** (`Lesser Resolve Rune`) | Req 1/Drop 5 | — | All Equipment: +6 to Intelligence | Martial Weapon: Adds 6 to 10 Physical Damage to Attacks；Adds 5 to 8 Cold damage to Attacks；Wand or Staff: +50 to maximum Energy Shield；Armour: +20 to maximum Life；+20 to maximum Mana |
| **次级健壮符文** (`Lesser Robust Rune`) | Req 1/Drop 5 | — | All Equipment: +6 to Strength | Martial Weapon: Adds 6 to 10 Physical Damage to Attacks；Adds 6 to 10 Fire damage to Attacks；Wand or Staff: +100 to Armour；Armour: +20 to maximum Life；+20 to maximum Mana |
| **次级磐石符文** (`Lesser Stone Rune`) | Req 1/Drop 16 | — | Martial Weapon: Causes 20% increased Stun Buildup；Wand or Staff: Add 10% of maximum Energy Shield to your Stun Threshold；Armour: +50 to Stun and Ailment Threshold | Martial Weapon: 40% increased Damage against Immobilised Enemies；Wand or Staff: 30% increased Immobilisation Buildup；Armour: +20 to maximum Life；+20 to maximum Mana |
| **次级风暴符文** (`Lesser Storm Rune`) | Req 1/Drop 5 | — | Martial Weapon: Adds 1 to 10 Lightning Damage；Wand or Staff: Gain 12% of Damage as Extra Lightning Damage；Armour: +10% to Lightning Resistance | Martial Weapon: 30% increased Magnitude of Shock you inflict；Wand or Staff: 30% increased Magnitude of Shock you inflict；Armour: +20 to maximum Life；+20 to maximum Mana |
| **次级幻象符文** (`Lesser Vision Rune`) | Req 1/Drop 16 | — | Martial Weapon: +60 to Accuracy Rating；Wand or Staff: 16% increased Critical Hit Chance for Spells；Armour: 8% increased Life and Mana Recovery from Flasks | Martial Weapon: Attacks have +1% to Critical Hit Chance；Wand or Staff: 25% increased Critical Damage Bonus；Armour: +20 to maximum Life；+20 to maximum Mana |
| **次级结界符文** (`Lesser Ward Rune`) | Req 1/Drop 5 | — | Armour: +15 to maximum Runic Ward | Armour: 15% increased Global Armour, Evasion and Energy Shield |

### 2.5 全灵魂核心 (`Soul Cores` — 混沌试炼与 1.0 新增 `Soul Core of Vizoma`)（共 52 枚）
灵魂核心主要产自混沌试炼 (`Trial of Chaos`) 与瓦尔终局；Patch 1.0.0 新增 `Soul Core of Vizoma`。

| 名称 (中 / 英) | 需求/掉落 | 限装 | 各部位镶嵌效果 (`Weapon / Armour / Shield / Focus...`) | 萨满绑定 (`Bonded`) |
| :--- | :---: | :---: | :--- | :--- |
| **阿特莫瓦的退却灵核** (`Atmohua's Soul Core of Retreat`) | Req 50/Drop 65 | 1 | Body Armours: 40% increased Energy Shield from Equipped Focus；Foci: 30% increased Energy Shield from Equipped Body Armour | — |
| **阿兹里的敏捷灵核** (`Atziri's Soul Core of Alacrity`) | Req 50/Drop 65 | 1 | Gloves: 1% increased Skill Speed for each Corrupted Item Equipped；Corrupting will always result in change | — |
| **阿兹里的奉献灵核** (`Atziri's Soul Core of Devotion`) | Req 50/Drop 65 | 1 | Helmets: 1% increased Spirit for each Corrupted Item Equipped；Corrupting will always result in change | — |
| **阿兹里的免疫灵核** (`Atziri's Soul Core of Inoculation`) | Req 50/Drop 65 | 1 | Boots: +2% to Chaos Resistance for each Corrupted Item Equipped；Corrupting will always result in change | — |
| **阿兹里的活力灵核** (`Atziri's Soul Core of Vitality`) | Req 50/Drop 65 | 1 | Body Armours: 1% increased Maximum Life for each Corrupted Item Equipped；Corrupting will always result in change | — |
| **查罗特的战争灵核** (`Cholotl's Soul Core of War`) | Req 50/Drop 65 | 1 | Bows: Projectiles have 20% chance to Chain an additional time from terrain | — |
| **奇塔夸雷特的腐秽灵核** (`Citaqualotl's Soul Core of Foulness`) | Req 50/Drop 65 | 1 | Martial Weapon: Adds 19 to 29 Chaos damage | — |
| **奇塔夸雷特的圣典** (`Citaqualotl's Thesis`) | Req 60/Drop 65 | 1 Ancient Augment | Body Armours: You Recoup 50% of Damage taken by your Offerings as Life；Gloves: One of your Persistent Minions revives when an Offering expires；Boots: Sacrifice 10% of maximum Life to gain that much Guard when you Dodge Roll | — |
| **埃斯塔祖提的康复灵核** (`Estazunti's Soul Core of Convalescence`) | Req 50/Drop 65 | 1 | Boots: 15% increased speed of Recoup Effects；Helmets: 10% of Damage taken Recouped as Life | — |
| **瓜铁雷兹的耐力灵核** (`Guatelitzi's Soul Core of Endurance`) | Req 50/Drop 65 | 1 | Martial Weapon: 50% chance when you gain an Endurance Charge to gain an additional Endurance Charge；Wand or Staff: 50% chance when you gain an Endurance Charge to gain an additional Endurance Charge | — |
| **瓜铁雷兹的圣典** (`Guatelitzi's Thesis`) | Req 60/Drop 65 | 1 Ancient Augment | Helmets: Gain Armour equal to 35% of Life Lost from Hits in the past 8 seconds；Body Armours: 10% of Physical Damage prevented Recouped as Life；Boots: Lose 5% of maximum Life per second while Sprinting；25% increased Movement Speed while Sprinting | — |
| **海幽夏的耐热灵核** (`Hayoxi's Soul Core of Heatproofing`) | Req 50/Drop 65 | 1 | Helmets: +40% of Armour also applies to Cold Damage | — |
| **佳华尼的丰饶灵核** (`Jiquani's Soul Core of Abundance`) | Req 50/Drop 65 | 1 | Weapon: +1 to Level of all Plant Skill Gems | — |
| **佳华尼的自动灵核** (`Jiquani's Soul Core of Automation`) | Req 50/Drop 65 | 1 | Weapon: +1 to Level of all Totem Skill Gems | — |
| **佳华尼的诅咒灵核** (`Jiquani's Soul Core of Malediction`) | Req 50/Drop 65 | 1 | Weapon: +1 to Level of all Curse Skills | — |
| **佳华尼的弹药灵核** (`Jiquani's Soul Core of Munitions`) | Req 50/Drop 65 | 1 | Weapon: +1 to Level of all Grenade Skill Gems | — |
| **佳华尼的震颤灵核** (`Jiquani's Soul Core of Quaking`) | Req 50/Drop 65 | 1 | Weapon: +1 to Level of all Slam Skill Gems | — |
| **佳华尼的辐照灵核** (`Jiquani's Soul Core of Radiance`) | Req 50/Drop 65 | 1 | Weapon: +1 to Level of all Herald Skill Gems | — |
| **佳华尼的集结灵核** (`Jiquani's Soul Core of Rallying`) | Req 50/Drop 65 | 1 | Weapon: +1 to Level of all Warcry Skill Gems | — |
| **佳华尼的涟漪灵核** (`Jiquani's Soul Core of Rippling`) | Req 50/Drop 65 | 1 | Weapon: +1 to Level of all Nova Skill Gems | — |
| **佳华尼的切断灵核** (`Jiquani's Soul Core of Severing`) | Req 50/Drop 65 | 1 | Weapon: +1 to Level of all Strike Skill Gems | — |
| **佳华尼的陷阱灵核** (`Jiquani's Soul Core of Snares`) | Req 50/Drop 65 | 1 | Weapon: +1 to Level of all Hazard Skill Gems | — |
| **佳华尼的暴风灵核** (`Jiquani's Soul Core of Squalls`) | Req 50/Drop 65 | 1 | Weapon: +1 to Level of all Wind Skill Gems | — |
| **佳华尼的瞄准灵核** (`Jiquani's Soul Core of Targeting`) | Req 50/Drop 65 | 1 | Weapon: +1 to Level of all Mark Skills | — |
| **佳华尼的雷鸣灵核** (`Jiquani's Soul Core of Thundering`) | Req 50/Drop 65 | 1 | Weapon: +1 to Level of all Storm Skill Gems | — |
| **佳华尼的圣典** (`Jiquani's Thesis`) | Req 60/Drop 65 | 1 Ancient Augment | Helmets: +1 to maximum Mana per 3 Item Armour on Equipped Helmet；Gloves: Energy Shield Recharge starts after spending a total of； 2000 Mana, no more than once every 2 seconds；Boots: Increases and Reductions to Movement Speed also； apply to Energy Shield Recharge Rate | — |
| **欧佩罗蒂的突袭灵核** (`Opiloti's Soul Core of Assault`) | Req 50/Drop 65 | 1 | Martial Weapon: 50% chance when you gain a Frenzy Charge to gain an additional Frenzy Charge；Wand or Staff: 50% chance when you gain a Frenzy Charge to gain an additional Frenzy Charge | — |
| **奎波拉特尔的波流灵核** (`Quipolatl's Soul Core of Flow`) | Req 50/Drop 65 | 1 | Helmets: 8% increased Skill Effect Duration；8% increased Cooldown Recovery Rate | — |
| **奎波拉特尔的圣典** (`Quipolatl's Thesis`) | Req 60/Drop 65 | 1 Ancient Augment | Helmets: A random Skill that requires Glory generates 50% of its maximum Glory when your Marks Activate；Gloves: Your Energy Shield Recharge starts when your Minions are Revived by the timer；Body Armours: +75% of Armour also applies to Chaos Damage while on full Energy Shield | — |
| **阿特莫瓦的灵核** (`Soul Core of Atmohua`) | Req 1/Drop 35 | — | Martial Weapon: Convert 40% of Requirements to Strength；Armour: Convert 40% of Requirements to Strength | — |
| **阿兹卡帕的灵核** (`Soul Core of Azcapa`) | Req 1/Drop 35 | — | Martial Weapon: +15 to Spirit；Gloves: 10% increased Quantity of Gold Dropped by Slain Enemies | — |
| **查罗特的灵核** (`Soul Core of Cholotl`) | Req 1/Drop 35 | — | Martial Weapon: Convert 40% of Requirements to Dexterity；Armour: Convert 40% of Requirements to Dexterity | — |
| **奇塔夸雷特的灵核** (`Soul Core of Citaqualotl`) | Req 1/Drop 35 | — | Martial Weapon: 40% increased Elemental Damage with Attacks；Armour: +6% to all Elemental Resistances | — |
| **佳华尼的灵核** (`Soul Core of Jiquani`) | Req 1/Drop 35 | 1 | Martial Weapon: Recover 5% of maximum Life on Kill；Body Armours: 5% increased maximum Life | — |
| **欧佩罗蒂的灵核** (`Soul Core of Opiloti`) | Req 1/Drop 35 | 1 | Martial Weapon: 40% increased Magnitude of Bleeding you inflict；Helmets: 25% increased Pin Duration | — |
| **普华特的灵核** (`Soul Core of Puhuarte`) | Req 1/Drop 35 | 1 | Martial Weapon: 40% increased Ignite Magnitude；Gloves: +2% to Maximum Fire Resistance | — |
| **奎波拉特尔的灵核** (`Soul Core of Quipolatl`) | Req 1/Drop 35 | 1 | Martial Weapon: 5% increased Attack Speed；Boots: 15% reduced Slowing Potency of Debuffs on You | — |
| **塔卡提的灵核** (`Soul Core of Tacati`) | Req 1/Drop 35 | — | Martial Weapon: 25% increased Magnitude of Poison you inflict；Armour: +13% to Chaos Resistance | — |
| **提卡巴的灵核** (`Soul Core of Ticaba`) | Req 1/Drop 35 | 1 | Martial Weapon: +5% to Critical Damage Bonus；Body Armours: Hits against you have 50% reduced Critical Damage Bonus；Shields: Hits against you have 50% reduced Critical Damage Bonus | — |
| **托钵塔特的灵核** (`Soul Core of Topotante`) | Req 1/Drop 35 | 1 | Martial Weapon: Attacks with this Weapon Penetrate 25% Elemental Resistances；Boots: 25% reduced Effect of Non-Damaging Ailments on you | — |
| **提扎墨脱的灵核** (`Soul Core of Tzamoto`) | Req 1/Drop 35 | 1 | Martial Weapon: 60% increased Freeze Buildup；Helmets: +2% to Maximum Cold Resistance | — |
| **维佐马的灵核** (`Soul Core of Vizoma`) | Req 1/Drop 35 | 1 | Martial Weapon: +150 to Accuracy Rating；Wand or Staff: 20% increased Critical Hit Chance for Spells | — |
| **肖佩克的灵核** (`Soul Core of Xopec`) | Req 1/Drop 35 | 1 | Martial Weapon: 25% increased Magnitude of Shock you inflict；Boots: +2% to Maximum Lightning Resistance | — |
| **扎拉迪的灵核** (`Soul Core of Zalatl`) | Req 1/Drop 35 | 1 | Martial Weapon: Recover 4% of maximum Mana on Kill；Helmets: 5% increased maximum Mana | — |
| **赞提佩的灵核** (`Soul Core of Zantipi`) | Req 1/Drop 35 | — | Martial Weapon: Convert 40% of Requirements to Intelligence；Armour: Convert 40% of Requirements to Intelligence | — |
| **塔卡提的折磨灵核** (`Tacati's Soul Core of Affliction`) | Req 50/Drop 65 | 1 | Helmets: Enemies you Curse have -5% to Chaos Resistance | — |
| **托钵塔特的抑制灵核** (`Topotante's Soul Core of Dampening`) | Req 50/Drop 65 | 1 | Gloves: +40% of Armour also applies to Fire Damage | — |
| **提扎墨脱的狂暴灵核** (`Tzamoto's Soul Core of Ferocity`) | Req 50/Drop 65 | 1 | Helmets: +4 to Maximum Rage | — |
| **武罗摩提的弱化灵核** (`Uromoti's Soul Core of Attenuation`) | Req 50/Drop 65 | 1 | Boots: 20% increased Curse Duration；20% increased Poison Duration | — |
| **夏波卡多的统御灵核** (`Xipocado's Soul Core of Dominion`) | Req 50/Drop 65 | 1 | Wand or Staff: Minions deal 40% increased Damage with Command Skills；Sceptres: Minions deal 40% increased Damage with Command Skills | — |
| **肖佩克的力量灵核** (`Xopec's Soul Core of Power`) | Req 50/Drop 65 | 1 | Martial Weapon: 50% chance when you gain a Power Charge to gain an additional Power Charge；Wand or Staff: 50% chance when you gain a Power Charge to gain an additional Power Charge | — |
| **扎拉迪的绝缘灵核** (`Zalatl's Soul Core of Insulation`) | Req 50/Drop 65 | 1 | Boots: +40% of Armour also applies to Lightning Damage | — |

### 2.6 全神像增幅物 (`Idols`)（共 36 枚）
镶嵌于对应护甲/武器槽位，提供大量萨满绑定协同与特定构筑加成。

| 名称 (中 / 英) | 需求/掉落 | 限装 | 各部位镶嵌效果 (`Weapon / Armour / Shield / Focus...`) | 萨满绑定 (`Bonded`) |
| :--- | :---: | :---: | :--- | :--- |
| **Bat Idol** | Req 1/Drop 65 | 1 | TBA | TBA |
| **巨熊雕像** (`Bear Idol`) | Req 1/Drop 35 | — | Helmets: 10% increased Area of Effect；Sceptres: Allies in your Presence deal 12 to 18 added Attack Physical Damage | Helmets: 12% increased Reservation Efficiency of Companion Skills；Sceptres: 40% increased Attack Damage while Shapeshifted |
| **野猪雕像** (`Boar Idol`) | Req 1/Drop 35 | — | Gloves: Gain 1 Rage on Melee Hit；Sceptres: Allies in your Presence Regenerate 0.5% of your Maximum Life per second | Gloves: 25% increased Warcry Cooldown Recovery Rate；Sceptres: 25% increased Life Regeneration rate while Shapeshifted |
| **雕琢诡诈** (`Carved Cunning`) | Req 60/Drop 65 | 1 Ancient Augment | Helmets: Enemies which are on Full Life cannot Evade your Hits；Body Armours: Prevent +5% of Damage from Deflected Hits if you've；Deflected no Hits Recently；Boots: Gain Onslaught for 4 seconds when your Marks Activate | Helmets: 30% increased Accuracy Rating；Body Armours: 8% increased Deflection Rating；Boots: Buffs on you expire 10% slower |
| **雕琢威严** (`Carved Majesty`) | Req 60/Drop 65 | 1 Ancient Augment | Body Armours: +3 to Spirit per Idol socketed in your Equipment；Gloves: Companions gain Onslaught for 4 seconds on Hitting your Marked targets；Boots: 1% increased Movement Speed while Sprinting per Persistent Minion | Body Armours: 5% increased Spirit；Gloves: Companions deal 30% increased Damage；Boots: Minions have 12% increased maximum Life |
| **雕琢祸心** (`Carved Mischief`) | Req 60/Drop 65 | 1 Ancient Augment | Helmets: Gain Guard equal to 10% of maximum Life for 4 seconds on taking Savage Hit；Gloves: +5% to maximum Block chance if you've Blocked a Hit with a Blocking Skill Recently；Body Armours: 200% increased Stun Threshold if you've been Stunned Recently | Helmets: Buffs on you expire 10% slower；Gloves: 20% increased Block chance；Body Armours: 25% increased Stun Threshold |
| **雕琢坚韧** (`Carved Tenacity`) | Req 60/Drop 65 | 1 Ancient Augment | Helmets: Enemies have no Critical Damage Bonus for 4 seconds after you Blind them；Gloves: Enemies you Critically Hit get 100% reduced Life Regeneration Rate for 4 seconds；Boots: Your speed is unaffected by Slows while Sprinting | Helmets: 20% increased Blind Effect；Gloves: 15% increased Critical Hit Chance；Boots: 8% increased Movement Speed while Sprinting |
| **灵猫雕像** (`Cat Idol`) | Req 1/Drop 35 | — | Gloves: 25% increased Accuracy Rating；Sceptres: Allies in your Presence have 14% increased Critical Hit Chance | Gloves: 30% increased Charm Charges gained；Sceptres: 25% increased Critical Hit Chance while Shapeshifted |
| **狐狸雕像** (`Fox Idol`) | Req 1/Drop 65 | 1 | Body Armours: Other Idols socketed in this item gain the benefits of their Bonded modifiers；Sceptres: 50% increased Presence Area of Effect | Body Armours: +5% to Quality of all Skills；Sceptres: Minions have 30% increased Area of Effect |
| **鹰隼雕像** (`Hawk Idol`) | Req 50/Drop 65 | 1 | Body Armours: 10% increased Deflection Rating；Sceptres: Companions have 12% increased Attack Speed | Body Armours: +12% to Cold Resistance；Sceptres: 8% increased Attack Speed while your Companion is in your Presence |
| **阿莉亚之雕像** (`Idol of Alira`) | Req 50/Drop 65 | 1 | Helmets: 15% chance when you gain a Power Charge to gain an additional Power Charge；Sceptres: If you would gain a Power Charge, Allies in your Presence gain that Charge instead | Helmets: +1 to Maximum Power Charges；Sceptres: 40% increased maximum Energy Shield if you've consumed a Power Charge Recently |
| **埃什塔之雕像** (`Idol of Eeshta`) | Req 50/Drop 65 | 1 | Helmets: 15% increased Cost Efficiency；Sceptres: 15% increased Mana Recovery rate while your Companion is in your Presence | Helmets: Meta Skills have 15% increased Reservation Efficiency；Sceptres: 8% increased Life Recovery Rate while your Companion is in your Presence |
| **艾格林之雕像** (`Idol of Egrin`) | Req 50/Drop 65 | 1 | Helmets: Enemies you Curse take 6% increased Damage；Sceptres: 20% increased Curse Duration | Helmets: 20% increased Area of Effect of Curses；Sceptres: Curse zones erupt after 20% reduced delay |
| **艾米尔之雕像** (`Idol of Eramir`) | Req 50/Drop 65 | 1 | Body Armours: Skills have 10% chance to not remove Charges but still count as consuming them；Sceptres: Allies in your Presence share Charges with you | Body Armours: 15% chance for Charms you use to not consume Charges；Sceptres: 25% increased Endurance, Frenzy and Power Charge Duration |
| **古斯特之雕像** (`Idol of Greust`) | Req 50/Drop 65 | 1 | Parrying Shields: Gain Deflection Rating equal to 20% of Evasion Rating；Other Shields: +25% of Armour also applies to Elemental Damage；Sceptres: Companions deal 10% more Damage for each different type of dead Companion you have | Parrying Shields: 12% increased Damage for each type of Elemental Ailment on Enemy；Other Shields: 12% increased Damage for each type of Elemental Ailment on Enemy；Sceptres: Recover 3% of maximum Life when one of your Minions is Revived |
| **格罗尔德之雕像** (`Idol of Grold`) | Req 50/Drop 65 | 1 | Boots: 50% increased total Power counted by Warcries；Sceptres: 15% increased Damage per each different Companion in your Presence | Boots: 30% increased Glory generation；Sceptres: 15% increased Reservation Efficiency of Companion Skills |
| **克雷顿之雕像** (`Idol of Kraityn`) | Req 50/Drop 65 | 1 | Gloves: 15% chance when you gain a Frenzy Charge to gain an additional Frenzy Charge；Sceptres: If you would gain a Frenzy Charge, Allies in your Presence gain that Charge instead | Gloves: +1 to Maximum Frenzy Charges；Sceptres: 40% increased Evasion Rating if you've consumed a Frenzy Charge Recently |
| **玛萨留斯之雕像** (`Idol of Maxarius`) | Req 50/Drop 65 | 1 | Body Armours: +1 Charm Slot；Sceptres: Flasks gain 0.3 charges per Second | Body Armours: Storm Skills have +1 to Limit；Sceptres: 20% increased Life and Mana Recovery from Flasks |
| **欧克之雕像** (`Idol of Oak`) | Req 50/Drop 65 | 1 | Boots: 15% chance when you gain an Endurance Charge to gain an additional Endurance Charge；Sceptres: If you would gain an Endurance Charge, Allies in your Presence gain that Charge instead | Boots: +1 to Maximum Endurance Charges；Sceptres: 40% increased Armour if you've consumed an Endurance Charge Recently |
| **拉克斯之雕像** (`Idol of Ralakesh`) | Req 50/Drop 65 | 1 | Helmets: 8% increased Reservation Efficiency of Minion Skills；Sceptres: 40% increased Armour, Evasion and Energy Shield while your Companion is in your Presence | Helmets: Minions Revive 8% faster；Sceptres: Companions have 25% increased maximum Life |
| **流丝之雕像** (`Idol of Silk`) | Req 50/Drop 65 | 1 | Shields: 15% increased Block chance while your Companion is in your Presence；Sceptres: Companions in your Presence gain 1 Rage on hit | Shields: +3% to maximum Block chance；Bucklers: 30% increased Parry Range；Sceptres: Companions have 30% increased Area of Effect |
| **西里乌斯之雕像** (`Idol of Sirrius`) | Req 50/Drop 65 | 1 | Gloves: 8% increased Attack Speed；Sceptres: Allies in your Presence have 8% increased Movement Speed | Gloves: 20% reduced Slowing Potency of Debuffs on You；Sceptres: 4% increased Movement Speed |
| **殉道者之雕像** (`Idol of the Martyr`) | Req 50/Drop 65 | 1 | Martial Weapon, Wand or Staff: 25% reduced Spirit；Meta Skills gain 40% increased Energy；Sceptres: 40% reduced Presence Area of Effect；Aura Skills have 25% increased Magnitudes | Martial Weapon, Wand or Staff: Invocated skills have 25% increased Maximum Energy；Meta Skills have 25% reduced Reservation Efficiency；Sceptres: Allies in your Presence Regenerate 3% of your Maximum Life per second；25% reduced Life Regeneration rate |
| **法利赛之雕像** (`Idol of the Pharisee`) | Req 50/Drop 65 | 1 | Martial Weapon, Wand or Staff: Gain 2% of Damage as Extra Physical Damage per ten percent missing Mana；30% reduced maximum Mana；Sceptres: 30% reduced Mana Cost Efficiency of Command Skills；Minions deal 60% increased Damage with Command Skills | Martial Weapon, Wand or Staff: 30% reduced Mana Cost Efficiency；12% increased Skill Speed while on Low Mana；Sceptres: Temporary Minion Skills have +2 to Limit of Minions summoned；25% reduced Reservation Efficiency of Minion Skills |
| **谄媚者之雕像** (`Idol of the Sycophant`) | Req 50/Drop 65 | 1 | Martial Weapon, Wand or Staff: Gain 20% of Damage as Extra Damage of a random Element；-20% to all Elemental Resistances；Sceptres: Companions in your Presence have -20% to all Elemental Resistances；Companions in your Presence Gain 20% of Damage as Extra Damage of a random Element | Martial Weapon, Wand or Staff: Gain 20% of Damage as Extra Chaos Damage；-20% to Chaos Resistance；Sceptres: Allies in your Presence Gain 20% of Damage as Extra Chaos Damage；Companions in your Presence have -20% to Chaos Resistance |
| **舒尔达纳之雕像** (`Idol of Thruldana`) | Req 50/Drop 65 | 1 | Martial Weapon: Poisons you inflict deal Damage 10% slower；Targets can be affected by +1 of your Poisons at the same time；Sceptres: Allies in your Presence deal 13 to 27 added Attack Chaos Damage | Martial Weapon: Gain 13% of Physical Damage as extra Chaos Damage；Sceptres: 15% increased Withered Magnitude |
| **伊娜之雕像** (`Idol of Yeena`) | Req 50/Drop 65 | 1 | Boots: 30% increased Skill Effect Duration for Plant Skills；Sceptres: Plants have a 25% chance to immediately Overgrow when they enter your Presence for the first time | Boots: Plants have a 25% chance to immediately Overgrow when they enter your Presence for the first time；Sceptres: 30% increased Skill Effect Duration for Plant Skills |
| **猫头鹰雕像** (`Owl Idol`) | Req 1/Drop 35 | — | Foci: 12% increased Cooldown Recovery Rate；Sceptres: Allies in your Presence have 10% increased Cast Speed | Foci: 20% increased effect of Archon Buffs on you；Sceptres: 10% increased Skill Speed while Shapeshifted |
| **公牛雕像** (`Ox Idol`) | Req 1/Drop 35 | — | Shields: 15% increased Block chance；Sceptres: Allies in your Presence have +12% to all Elemental Resistances | Shields: 15% chance for Damage of Enemies Hitting you to be Unlucky；Sceptres: +20% of Armour also applies to Elemental Damage while Shapeshifted |
| **黑豹雕像** (`Panther Idol`) | Req 50/Drop 65 | 1 | Body Armours: +10% of Armour also applies to Chaos Damage；Sceptres: Minions have +20% to Chaos Resistance | Body Armours: +8% to Chaos Resistance；Sceptres: Minions have 20% additional Physical Damage Reduction |
| **狂猿雕像** (`Primate Idol`) | Req 1/Drop 35 | — | Helmets: Minions have 15% increased maximum Life；Sceptres: Allies in your Presence deal 40% increased Damage | Helmets: Remnants can be collected from 30% further away；Sceptres: 40% increased Damage while Shapeshifted |
| **狡兔雕像** (`Rabbit Idol`) | Req 1/Drop 65 | 1 | Body Armours: 12% increased Rarity of Items found；Sceptres: 15% increased Spirit | Body Armours: 10% increased Quantity of Gold Dropped by Slain Enemies；Sceptres: Minions have 30% increased Cooldown Recovery Rate for Command Skills |
| **毒蛇雕像** (`Snake Idol`) | Req 1/Drop 35 | — | Gloves: 8% increased Curse Magnitudes；Sceptres: Allies in your Presence have 10% increased Attack Speed | Gloves: Remnants you create have 15% increased effect；Sceptres: 10% increased Skill Speed while Shapeshifted |
| **雄鹿雕像** (`Stag Idol`) | Req 1/Drop 35 | 1 | Helmets: Projectiles have 15% chance to Fork；Sceptres: Allies in your Presence deal 1 to 40 added Attack Lightning Damage | Helmets: Projectiles have 25% chance for an additional Projectile when Forking；Sceptres: 40% increased Attack Damage while Shapeshifted |
| **白鼬雕像** (`Stoat Idol`) | Req 50/Drop 65 | 1 | Body Armours: 5% of Damage taken bypasses Energy Shield；Sceptres: Companions have 25% increased maximum Life | Body Armours: +12% to Lightning Resistance；Sceptres: 25% increased Damage while your Companion is in your Presence |
| **恶狼雕像** (`Wolf Idol`) | Req 1/Drop 35 | — | Gloves: 15% increased Magnitude of Bleeding you inflict；Sceptres: Allies in your Presence have 20% increased Critical Damage Bonus | Gloves: 25% reduced Magnitude of Bleeding on You；Sceptres: 25% increased Critical Hit Chance while Shapeshifted |

### 2.7 深渊凝视 (`Abyssal Eyes`) 与凝雾 (`Congealed Mist`)（共 5 枚）
深渊巫妖裔稀有怪专属高价追梦增幅物（`Amanamu's / Kurgal's / Tecrod's / Ulaman's Gaze`）与凝雾。

| 名称 (中 / 英) | 需求/掉落 | 限装 | 各部位镶嵌效果 (`Weapon / Armour / Shield / Focus...`) | 萨满绑定 (`Bonded`) |
| :--- | :---: | :---: | :--- | :--- |
| **埃曼纳姆的凝视** (`Amanamu's Gaze`) | Req 60/Drop 65 | 1 Ancient Augment | Helmets: Remove a Damaging Ailment when you use a Command Skill；Body Armours: +2 to Armour per 1 Spirit；Boots: 1% increased Movement Speed per 15 Spirit, up to a maximum of 40%；Other Modifiers to Movement Speed except for Sprinting do not apply | — |
| **古加尔的凝视** (`Kurgal's Gaze`) | Req 60/Drop 65 | 1 Ancient Augment | Helmets: Increases and Reductions to Life Regeneration Rate also apply to Mana Regeneration Rate；Gloves: 40% increased effect of Arcane Surge on you；Boots: 15% increased Mana Cost Efficiency if you haven't Dodge Rolled Recently | — |
| **渡鸦之触碎片** (`Raven-Touched Shard`) | Req 60/Drop 65 | 1 | Helmets: Raven-Touched | — |
| **特克罗的凝视** (`Tecrod's Gaze`) | Req 60/Drop 65 | 1 Ancient Augment | Body Armours: Regenerate 1.5% of maximum Life per second；Gloves: 25% increased Life Cost Efficiency；Boots: 10% increased Movement Speed when on Low Life | — |
| **乌拉曼的凝视** (`Ulaman's Gaze`) | Req 60/Drop 65 | 1 Ancient Augment | Helmets: +1 to Accuracy Rating per 1 Item Evasion Rating on Equipped Helmet；Gloves: Critical Hit chance is Lucky against Parried enemies；Body Armours: Prevent +3% of Damage from Deflected Hits | — |

## 三、PoE2 1.0 全珠宝 (`Jewels`)、药剂与护符 (`Flasks & Charms`) 与全精华 (`Essences`)

### 3.1 PoE2 1.0 全珠宝与传奇宝钻总表（共 25 件）

| 珠宝名称 (中 / 英) | 稀有度 / 基底 | 限装 / 半径 | 获取来源 | 核心词缀与功能 |
| :--- | :---: | :---: | :--- | :--- |
| **Against the Darkness** | Unique / `Time-Lost Diamond` | 1 / Small | Drops from Zarokh, the Eternal when completing a run using The Desperate AllianceThe Desperate Alliance；Vase RelicRequir | +(2-3)% to Chaos Resistance+(2-4)% to Cold ResistanceGain (2-4)% of Damage as Extra Chaos DamageGain (2-4)% of Damage as Extra Cold DamageGain (2-4)% of Damage as Extra Fire DamageGain (2-4)% of Damage as Extra Lightning |
| **Controlled Metamorphosis** | Unique / `Diamond` | 1 / Variable | Drops from Xesht, We That Are One. | Only affects Passives in (Very Small-Massive) Ring；Passives in Radius can be Allocated without being connected to your tree；-(20-5)% to all Elemental Resistances |
| **Flesh Crucible** | Unique / `Diamond` | 1 / — | Can drop from Atziri's Vault in Atziri's Temple after defeating Atziri, the Red Queen. | &lt;Keystone Passive Skill&gt;；(20-10)% less Damage(20-10)% less Armour, Evasion and Energy Shield(20-10)% less maximum Life(20-10)% less maximum Mana(20-10)% less Movement Speed(20-10)% less SpiritCorrupted |
| **From Nothing** | Unique / `Diamond` | 1 / Small | Drops from The King in the Mists at the Crux of Nothingness. | Passives in Radius of can be Allocated without being connected to your treeCorrupted |
| **Grand Spectrum** | Unique / `Emerald` | — / — | Obtained from a "Gold Spectrum Cache" chest in the Trial of the Sekhemas. | 2% increased Spirit per socketed Grand Spectrum |
| **Grand Spectrum** | Unique / `Ruby` | — / — | Obtained from a "Gold Spectrum Cache" chest in the Trial of the Sekhemas. | 2% increased Maximum Life per socketed Grand Spectrum |
| **Grand Spectrum** | Unique / `Sapphire` | — / — | Obtained from a "Gold Spectrum Cache" chest in the Trial of the Sekhemas. | +6% to all Elemental Resistances per socketed Grand Spectrum |
| **Heart of the Well** | Unique / `Diamond` | 1 / — | Drops from Lichborn exiles in Abyss encounters. | ；；；；(5-10)% chance to Aggravate Bleeding on targets you Hit with Attacks(5-8)% increased Attack Speed while a Rare or Unique Enemy is in your Presence(40-60)% increased Armour from Equipped Body Armour(30-50)% chance to  |
| **Heroic Tragedy** | Unique / `Timeless Jewel` | 1 Historic / Very Large | Drops from Olroth, Origin of the Fall. | Remembering (100-8000) songworthy deeds by the line of (Vorana-Medved-Olroth)；Passives in radius are Conquered by the Kalguur；Historic |
| **Megalomaniac** | Unique / `Diamond` | 1 / — | Drops in the Simulacrum. | Allocates Corrupted |
| **Pale Sovereign's Demand** | Unique / `Diamond` | 1 / — | Drops from Sevira, Sovereign of Silas. | Grants &lt;random Lesser Affinity&gt;；Grants &lt;random Moderate Affinity&gt;；Grants |
| **Prism of Belief** | Unique / `Diamond` | 1 / — | Drops from The Arbiter of Ash. | +(1-3) to Level of all SkillsCorrupted |
| **Split Personality** | Unique / `Ruby` | 1 / — | Drops from The Raven Trickster. | Can Allocate Passive Skills from the starting pointCan Allocate Passive Skills from the Warrior's starting pointCan Allocate Passive Skills from the Ranger's starting pointCan Allocate Passive Skills from the Sorceress's |
| **The Adorned** | Unique / `Diamond` | 1 / — | Drops from The Trialmaster. | (0-150)% increased Effect of Jewel Socket Passive Skills；containing Corrupted Magic JewelsCorrupted |
| **Undying Hate** | Unique / `Timeless Jewel` | 1 Historic / Very Large | Drops from Vessel of Kulemak. | Glorifying the defilement of (79-30977) souls in tribute to (Amanamu-Ulaman-Kurgal-Tecrod-Kulemak)；Passives in radius are Conquered by the Abyssals；Desecration makes this item Unstable；Historic； (Hidden) |
| **Voices** | Unique / `Sapphire` | 1 / — | Drops in the Simulacrum. | Allocates (2-4) Sinister Jewel socketsAllocates 2 Sinister Jewel socketsAllocates 3 Sinister Jewel socketsAllocates 4 Sinister Jewel socketsCorrupted |
| **宝钻** (`Diamond`) | Normal / `Base` | — / — | Can be created by reforging a Ruby, Emerald and Sapphire in the Forgemaster's Bench. | 可洗出 4 条（或失落珠宝半径增益）稀有词缀 |
| **翡翠** (`Emerald`) | Normal / `Base` | — / — | 全局掉落/特定机制 | 可洗出 4 条（或失落珠宝半径增益）稀有词缀 |
| **红玉** (`Ruby`) | Normal / `Base` | — / — | 全局掉落/特定机制 | 可洗出 4 条（或失落珠宝半径增益）稀有词缀 |
| **蓝玉** (`Sapphire`) | Normal / `Base` | — / — | 全局掉落/特定机制 | 可洗出 4 条（或失落珠宝半径增益）稀有词缀 |
| **失落的宝钻** (`Time-Lost Diamond`) | Normal / `Base` | — / Small | Can be created by reforging a Time-Lost Ruby, Time-Lost Emerald and Time-Lost Sapphire in the Forgemaster's Bench. | 可洗出 4 条（或失落珠宝半径增益）稀有词缀 |
| **失落的翡翠** (`Time-Lost Emerald`) | Normal / `Base` | — / Small | Drops in the Trial of the Sekhemas from a "Time-Lost Cache". | 可洗出 4 条（或失落珠宝半径增益）稀有词缀 |
| **失落的红玉** (`Time-Lost Ruby`) | Normal / `Base` | — / Small | Drops in the Trial of the Sekhemas from a "Time-Lost Cache". | 可洗出 4 条（或失落珠宝半径增益）稀有词缀 |
| **失落的蓝玉** (`Time-Lost Sapphire`) | Normal / `Base` | — / Small | Drops in the Trial of the Sekhemas from a "Time-Lost Cache". | 可洗出 4 条（或失落珠宝半径增益）稀有词缀 |
| **永恒珠宝** (`Timeless Jewel`) | Normal / `Base` | — / — | 全局掉落/特定机制 | 可洗出 4 条（或失落珠宝半径增益）稀有词缀 |

### 3.2 PoE2 1.0 全生命/魔力药剂与护符总表 (`Flasks & Charms`)

- **Patch 1.0.0 重大系统升级**：角色**最大护符栏位上限由 `3` 提升至 `6`**（剧情/腰带/天赋解锁）；同时 1.0.0 全面强化药剂充能续航投资，使其在长线 Boss 战中可与吸血/吸蓝续航平起平坐。

#### 生命与魔力药剂（共 26 种）

| 药剂名称 (中 / 英) | 类型 / 稀有度 | 需求等级 | 回复量 (生命/魔力) | 持续 / 充能 (每次/上限) | 核心词缀 / 出处 |
| :--- | :---: | :---: | :---: | :---: | :--- |
| **Blood of the Warrior** | Life Flask / Unique | Lv 40 | 710 / — | 5s / 10÷75 | 90% less Life Recovered；Effect is not removed when Unreserved Life is Filled；Gain (3-5) Rage when Hit by an Enemy during effect；No Inherent loss of Rage during effect；(15-30)% of Damage taken during e |
| **Olroth's Resolve** | Life Flask / Unique | Lv 60 | 920 / — | 3s / 10÷75 | (100-150)% increased Charges per use；Lose 50% of current Runic Ward when Effect ends to gain；200% of that amount as Guard for 10 seconds | 出处: Drops from Olroth, Origin of the Fall. |
| **Opportunity** | Life Flask / Unique | Lv 60 | 920 / — | 3s / 10÷75 | Effect is not removed when Unreserved Life is Filled；Cannot be Used manually；Used when you release a skill with Perfect Timing；Skills have (80-120)% longer Perfect Timing window during effect；(100-150 |
| **Lavianga's Spirits** | Mana Flask / Unique | Lv 49 | — / 185 | 2s / 10÷75 | This Flask cannot be Used but applies its Effect constantly；(80-70)% reduced Amount Recovered |
| **Uhtred's Chalice** | Mana Flask / Unique | Lv 50 | — / 285 | 3.5s / 10÷75 | (200-300)% increased Amount Recovered；70% reduced Recovery rate；(60-50)% reduced Charges；Lose 5% Life per second while you have no Runic Ward during Effect；Mana Recovery from Flasks can Overflow maxim |
| **Cradle of Blood** | Mana Flask / Unique | Lv 60 | — / 333 | 3s / 10÷50 | No Mana Recovery；Gains (2-5) Charges when you use a skill per 1% of maximum Life in that Skill's Upfront Cost；(200-400)% increased maximum Charges；Requires no charge to use；Consumes all charges when u |
| **Melting Maelstrom** | Mana Flask / Unique | Lv 60 | — / 310 | 3s / 10÷75 | Effect is not removed when Unreserved Mana is Filled；(200-250)% increased Duration；Every 3 seconds during Effect, deal 100% of Mana spent in those seconds as Chaos Damage to Enemies within 3 metres；De |
| **次级生命药剂** (`Lesser Life Flask`) | Life Flask / Normal | Lv 1 | 50 / — | 3s / 10÷60 | 基础药剂 |
| **中型生命药剂** (`Medium Life Flask`) | Life Flask / Normal | Lv 4 | 90 / — | 5s / 10÷65 | 基础药剂 |
| **良质生命药剂** (`Greater Life Flask`) | Life Flask / Normal | Lv 10 | 150 / — | 4s / 10÷70 | 基础药剂 |
| **优质生命药剂** (`Grand Life Flask`) | Life Flask / Normal | Lv 16 | 260 / — | 5s / 10÷75 | 基础药剂 |
| **巨型生命药剂** (`Giant Life Flask`) | Life Flask / Normal | Lv 23 | 340 / — | 4s / 10÷75 | 基础药剂 |
| **高阶生命药剂** (`Colossal Life Flask`) | Life Flask / Normal | Lv 30 | 450 / — | 4s / 10÷75 | 基础药剂 |
| **恢弘生命药剂** (`Gargantuan Life Flask`) | Life Flask / Normal | Lv 40 | 710 / — | 5s / 10÷75 | 基础药剂 |
| **非凡生命药剂** (`Transcendent Life Flask`) | Life Flask / Normal | Lv 50 | 840 / — | 4s / 10÷75 | 基础药剂 |
| **终极生命药剂** (`Ultimate Life Flask`) | Life Flask / Normal | Lv 60 | 920 / — | 3s / 10÷75 | 基础药剂 |
| **次级魔力药剂** (`Lesser Mana Flask`) | Mana Flask / Normal | Lv 1 | — / 50 | 2s / 10÷60 | 基础药剂 |
| **中型魔力药剂** (`Medium Mana Flask`) | Mana Flask / Normal | Lv 4 | — / 70 | 3s / 10÷65 | 基础药剂 |
| **良质魔力药剂** (`Greater Mana Flask`) | Mana Flask / Normal | Lv 10 | — / 90 | 2.5s / 10÷70 | 基础药剂 |
| **优质魔力药剂** (`Grand Mana Flask`) | Mana Flask / Normal | Lv 16 | — / 110 | 2.5s / 10÷75 | 基础药剂 |
| **巨型魔力药剂** (`Giant Mana Flask`) | Mana Flask / Normal | Lv 23 | — / 165 | 3.5s / 10÷75 | 基础药剂 |
| **高阶魔力药剂** (`Colossal Mana Flask`) | Mana Flask / Normal | Lv 30 | — / 165 | 2.5s / 10÷75 | 基础药剂 |
| **恢弘魔力药剂** (`Gargantuan Mana Flask`) | Mana Flask / Normal | Lv 40 | — / 185 | 2s / 10÷75 | 基础药剂 |
| **非凡魔力药剂** (`Transcendent Mana Flask`) | Mana Flask / Normal | Lv 50 | — / 285 | 3.5s / 10÷75 | 基础药剂 |
| **贫血药剂** (`Anemic Flask`) | Mana Flask / Normal | Lv 60 | — / 333 | 3s / 10÷50 | 基础药剂 |
| **终极魔力药剂** (`Ultimate Mana Flask`) | Mana Flask / Normal | Lv 60 | — / 310 | 3s / 10÷75 | 基础药剂 |

#### 护符 (`Charms` · 共 25 种，1.0 最多可装备 6 枚)

| 护符名称 (中 / 英) | 稀有度 | 需求等级 | 持续 / 充能 (每次/上限) | 触发条件与效果 |
| :--- | :---: | :---: | :---: | :--- |
| **Arakaali's Gift** | Unique | Lv 24 | 3s / 20÷40 | Used when you become PoisonedRecover Life equal to (15-20)% of Mana Flask's Recovery Amount when used；Recover Mana equal to (15-20)% of Life Flask's Recovery Amount when used |
| **Beira's Anguish** | Unique | Lv 32 | 3s / 30÷40 | Used when you become Ignited(20-25)% Chance to gain a Charge when you kill an enemy；Creates Ignited Ground for 4 seconds when used, Igniting enemies as though dealing Fire damage equal to 500% of your maximum Life |
| **Breath of the Mountains** | Unique | Lv 5 | 4s / 20÷40 | Used when you take Cold damage from a Hit(15-10)% reduced Charges per use；Grants a Power Charge on use |
| **For Utopia** | Unique | Lv 8 | 3s / 20÷40 | Used when you become StunnedDefend with 200% of Armour during effect |
| **Forsaken Bangle** | Unique | Lv 40 | 4s / 30÷40 | Used when you take Chaos damage from a Hit(15-25)% increased Duration；50% of Chaos damage you prevent when Hit Recouped as Life and Mana during effect |
| **Nascent Hope** | Unique | Lv 12 | 3s / 40÷40 | Used when you become Frozen(20-25)% Chance to gain a Charge when you kill an enemy；Energy Shield Recharge starts on use |
| **Ngamahu's Chosen** | Unique | Lv 5 | 4s / 20÷40 | Used when you take Fire damage from a Hit(30-40)% increased Charges gained；Grants up to your maximum Rage on use |
| **Rite of Passage** | Unique | Lv 50 | 1s / 80÷80 | Used when you kill a Rare or Unique enemyPossessed by Spirit Of The for (10–20) seconds on usePossessed by Spirit Of The Bear for (10-20) seconds on usePossessed by Spirit Of The Boar for (10-20) seconds on usePossessed  |
| **Sanguis Heroum** | Unique | Lv 18 | 3s / 30÷40 | Used when you start BleedingCreates Consecrated Ground on use；Gains (0.15-0.20) Charges per Second |
| **The Black Cat** | Unique | Lv 32 | 3s / 30÷40 | Used when you become Shocked(10-20)% increased Duration；Lightning Damage of Enemies Hitting you is Unlucky during effect |
| **The Fall of the Axe** | Unique | Lv 10 | 3s / 20÷40 | Used when you are affected by a SlowGrants Onslaught during effect |
| **Valako's Roar** | Unique | Lv 5 | 4s / 20÷40 | Used when you take Lightning damage from a Hit(30-40)% increased Charges gained；Grants a Frenzy Charge on use |
| **紫晶咒符** (`Amethyst Charm`) | Normal | Lv 40 | 4s / 30÷40 | Used when you take Chaos damage from a Hit |
| **抗毒咒符** (`Antidote Charm`) | Normal | Lv 24 | 3s / 20÷40 | Used when you become Poisoned |
| **净化咒符** (`Cleansing Charm`) | Normal | Lv 40 | 3s / 20÷40 | — |
| **浸润咒符** (`Dousing Charm`) | Normal | Lv 32 | 3s / 30÷40 | Used when you become Ignited |
| **黄金咒符** (`Golden Charm`) | Normal | Lv 50 | 1s / 80÷80 | Used when you Kill a Rare or Unique Enemy |
| **根基咒符** (`Grounding Charm`) | Normal | Lv 32 | 3s / 30÷40 | Used when you become Shocked |
| **红玉咒符** (`Ruby Charm`) | Normal | Lv 5 | 4s / 20÷40 | Used when you take Fire damage from a Hit |
| **蓝玉咒符** (`Sapphire Charm`) | Normal | Lv 5 | 4s / 20÷40 | Used when you take Cold damage from a Hit |
| **真银咒符** (`Silver Charm`) | Normal | Lv 10 | 3s / 20÷40 | Used when you are affected by a Slow |
| **止血咒符** (`Staunching Charm`) | Normal | Lv 18 | 3s / 30÷40 | Used when you start Bleeding |
| **磐石咒符** (`Stone Charm`) | Normal | Lv 8 | 3s / 20÷40 | Used when you become Stunned |
| **融冰咒符** (`Thawing Charm`) | Normal | Lv 12 | 3s / 40÷40 | Used when you become Frozen |
| **黄玉咒符** (`Topaz Charm`) | Normal | Lv 5 | 4s / 20÷40 | Used when you take Lightning damage from a Hit |

### 3.3 PoE2 1.0 全精华权威目录 (`Essences` · Cargo 核验 82 枚 / GGPK 95 条)

- **1.0 核心工艺规则**：所有 **精华 (`Essences`)** 与 **13 种合金 (`Alloys`)** 共享装备上的 **唯一 1 条工艺词缀槽位**（除非镶嵌 `Astrid's Creativity` 突破 +1 工艺槽）；**裂隙精华 (`Essence of the Breach`)** 在 1.0.0 改为直接赋予项链/戒指 **破裂 `+20%` 最大品质上限**！Patch 1.0.0c 修复了部分标注可用在战斗武器上的精华无法用于新武器「陷阱 (`Traps`)」的 Bug。

#### 腐化与特殊精华 (`Corrupted & Breach/Abyss/Delirium/Horror/Hysteria/Insanity`)（6 枚）

| 精华名称 (中 / 英) | 最低掉落等级 | 作用机制与各部位保底词缀 |
| :--- | :---: | :--- |
| **谵妄精华** (`Essence of Delirium`) | Lv 1 | Removes a random modifier and augments a Rare item with a new guaranteed modifier；Body Armour: Allocates a random Notable Passive Skill |
| **极恐精华** (`Essence of Horror`) | Lv 1 | Removes a random modifier and augments a Rare item with a new guaranteed modifier；Gloves or Boots: 60% increased effect of Socketed Augment Items |
| **浮夸精华** (`Essence of Hysteria`) | Lv 1 | Removes a random modifier and augments a Rare item with a new guaranteed modifier；Helmet: +1 to Level of all Minion Skills；Body Armour: (64-97) to (98-145) Physical Thorns damage；Gloves: (25-29)% increased Critical Damage Bonus；Boots: 30% increased Movement Sp |
| **错乱精华** (`Essence of Insanity`) | Lv 1 | Removes a random modifier and augments a Rare item with a new guaranteed modifier；Belt: On Corruption, Item gains two Enchantments |
| **深渊精华** (`Essence of the Abyss`) | Lv 1 | Removes a random modifier and augments a Rare item with a new guaranteed modifier；Equipment: Mark of the Abyssal Lord |
| **裂隙精华** (`Essence of the Breach`) | Lv 1 | Removes a random modifier and augments a Rare item with a；new guaranteed Fractured Crafted modifier；Jewellery: +20% to Maximum Quality |

#### 完美精华 (`Perfect Essences` — 移除随机 1 词并保底 T1/高阶词缀)（19 枚）

| 精华名称 (中 / 英) | 最低掉落等级 | 作用机制与各部位保底词缀 |
| :--- | :---: | :--- |
| **完美磨蚀精华** (`Perfect Essence of Abrasion`) | Lv 72 | Removes a random modifier and augments a Rare item with a new guaranteed modifier；One Handed Melee Weapon or Bow: Gain (15-20)% of Damage as Extra Physical Damage；Two Handed Melee Weapon, Trap or Crossbow: Gain (25-33)% of Damage as Extra Physical Damage |
| **完美迅捷精华** (`Perfect Essence of Alacrity`) | Lv 1 | Removes a random modifier and augments a Rare item with a new guaranteed modifier；Focus or Wand: (18-20)% increased Mana Cost Efficiency；Staff: (28-32)% increased Mana Cost Efficiency |
| **完美激战精华** (`Perfect Essence of Battle`) | Lv 72 | Removes a random modifier and augments a Rare item with a new guaranteed modifier；One Handed Melee Weapon or Bow: +2 to Level of all Attack Skills；Two Handed Melee Weapon, Trap or Crossbow: +3 to Level of all Attack Skills |
| **完美命令精华** (`Perfect Essence of Command`) | Lv 1 | Removes a random modifier and augments a Rare item with a new guaranteed modifier；Sceptre: Aura Skills have (15-20)% increased Magnitudes |
| **完美电光精华** (`Perfect Essence of Electricity`) | Lv 72 | Removes a random modifier and augments a Rare item with a new guaranteed modifier；One Handed Melee Weapon or Bow: Gain (15-20)% of Damage as Extra Lightning Damage；Two Handed Melee Weapon, Trap or Crossbow: Gain (25-33)% of Damage as Extra Lightning Damage |
| **完美强化精华** (`Perfect Essence of Enhancement`) | Lv 72 | Removes a random modifier and augments a Rare item with a new guaranteed modifier；Amulet: (20-30)% increased Global Armour, Evasion and Energy Shield |
| **完美烈焰精华** (`Perfect Essence of Flames`) | Lv 72 | Removes a random modifier and augments a Rare item with a new guaranteed modifier；One Handed Melee Weapon or Bow: Gain (15-20)% of Damage as Extra Fire Damage；Two Handed Melee Weapon, Trap or Crossbow: Gain (25-33)% of Damage as Extra Fire Damage |
| **完美接地精华** (`Perfect Essence of Grounding`) | Lv 1 | Removes a random modifier and augments a Rare item with a new guaranteed modifier；Gloves: (26-30)% of Lightning Damage taken Recouped as Life |
| **完美急速精华** (`Perfect Essence of Haste`) | Lv 72 | Removes a random modifier and augments a Rare item with a new guaranteed modifier；Martial Weapon: (20-25)% chance to gain Onslaught on Killing Hits with this Weapon |
| **完美冰霜精华** (`Perfect Essence of Ice`) | Lv 72 | Removes a random modifier and augments a Rare item with a new guaranteed modifier；One Handed Melee Weapon or Bow: Gain (15-20)% of Damage as Extra Cold Damage；Two Handed Melee Weapon, Trap or Crossbow: Gain (25-33)% of Damage as Extra Cold Damage |
| **完美绝缘精华** (`Perfect Essence of Insulation`) | Lv 1 | Removes a random modifier and augments a Rare item with a new guaranteed modifier；Belt: (26-30)% of Fire Damage taken Recouped as Life |
| **完美丰裕精华** (`Perfect Essence of Opulence`) | Lv 1 | Removes a random modifier and augments a Rare item with a new guaranteed modifier；Gloves: (10-15)% increased Quantity of Gold Dropped by Slain Enemies |
| **完美摧灭精华** (`Perfect Essence of Ruin`) | Lv 72 | Removes a random modifier and augments a Rare item with a new guaranteed modifier；Body Armour: (10-15)% of Physical Damage from Hits taken as Chaos Damage |
| **完美寻觅精华** (`Perfect Essence of Seeking`) | Lv 72 | Removes a random modifier and augments a Rare item with a new guaranteed modifier；Body Armour: Hits against you have (40-50)% reduced Critical Damage Bonus |
| **完美魔法精华** (`Perfect Essence of Sorcery`) | Lv 72 | Removes a random modifier and augments a Rare item with a new guaranteed modifier；Wand: +2 to Level of all Spell Skills；Staff: +3 to Level of all Spell Skills |
| **完美熔解精华** (`Perfect Essence of Thawing`) | Lv 1 | Removes a random modifier and augments a Rare item with a new guaranteed modifier；Helmet: (26-30)% of Cold Damage taken Recouped as Life |
| **完美身躯精华** (`Perfect Essence of the Body`) | Lv 72 | Removes a random modifier and augments a Rare item with a new guaranteed modifier；Body Armour: (8-10)% increased maximum Life |
| **完美永恒精华** (`Perfect Essence of the Infinite`) | Lv 72 | Removes a random modifier and augments a Rare item with a new guaranteed modifier；Amulet: (7-10)% increased Strength, Dexterity or Intelligence |
| **完美心灵精华** (`Perfect Essence of the Mind`) | Lv 72 | Removes a random modifier and augments a Rare item with a new guaranteed modifier；Ring: (4-6)% increased maximum Mana |

#### 高阶精华 (`Greater Essences` — 蓝升金并保底高阶词缀)（19 枚）

| 精华名称 (中 / 英) | 最低掉落等级 | 作用机制与各部位保底词缀 |
| :--- | :---: | :--- |
| **强效磨蚀精华** (`Greater Essence of Abrasion`) | Lv 60 | Upgrades a Magic item to a Rare item, adding a guaranteed modifier；One Handed Melee Weapon or Bow: Adds (16-24) to (28-42) Physical Damage；Two Handed Melee Weapon, Trap or Crossbow: Adds (21-32) to (36-54) Physical Damage |
| **强效迅捷精华** (`Greater Essence of Alacrity`) | Lv 1 | Upgrades a Magic item to a Rare item, adding a guaranteed modifier；Focus or Wand: (22-24)% increased Cast Speed；Staff: (34-37)% increased Cast Speed |
| **强效激战精华** (`Greater Essence of Battle`) | Lv 60 | Upgrades a Magic item to a Rare item, adding a guaranteed modifier；Martial Weapon, Gloves or Quiver: +(237-346) to Accuracy Rating |
| **强效命令精华** (`Greater Essence of Command`) | Lv 1 | Upgrades a Magic item to a Rare item, adding a guaranteed modifier；Sceptre: Allies in your Presence deal (75-89)% increased Damage |
| **强效电光精华** (`Greater Essence of Electricity`) | Lv 60 | Upgrades a Magic item to a Rare item, adding a guaranteed modifier；One Handed Melee Weapon or Bow: Adds (1-6) to (85-107) Lightning Damage；Two Handed Melee Weapon, Trap or Crossbow: Adds (1-8) to (117-149) Lightning Damage |
| **强效强化精华** (`Greater Essence of Enhancement`) | Lv 60 | Upgrades a Magic item to a Rare item, adding a guaranteed modifier；Armour: (68-79)% increased Armour, Evasion and Energy Shield |
| **强效烈焰精华** (`Greater Essence of Flames`) | Lv 60 | Upgrades a Magic item to a Rare item, adding a guaranteed modifier；One Handed Melee Weapon or Bow: Adds (35-44) to (56-71) Fire Damage；Two Handed Melee Weapon, Trap or Crossbow: Adds (51-64) to (77-98) Fire Damage |
| **强效接地精华** (`Greater Essence of Grounding`) | Lv 1 | Upgrades a Magic item to a Rare item, adding a guaranteed modifier；Armour, Belt or Jewellery: +(31-35)% to Lightning Resistance |
| **强效急速精华** (`Greater Essence of Haste`) | Lv 60 | Upgrades a Magic item to a Rare item, adding a guaranteed modifier；Melee Weapon: (23-25)% increased Attack Speed；Ranged Weapon: (14-16)% increased Attack Speed |
| **强效冰霜精华** (`Greater Essence of Ice`) | Lv 60 | Upgrades a Magic item to a Rare item, adding a guaranteed modifier；One Handed Melee Weapon or Bow: Adds (31-38) to (47-59) Cold Damage；Two Handed Melee Weapon, Trap or Crossbow: Adds (42-53) to (64-81) Cold Damage |
| **强效绝缘精华** (`Greater Essence of Insulation`) | Lv 1 | Upgrades a Magic item to a Rare item, adding a guaranteed modifier；Armour, Belt or Jewellery: +(31-35)% to Fire Resistance |
| **强效丰裕精华** (`Greater Essence of Opulence`) | Lv 1 | Upgrades a Magic item to a Rare item, adding a guaranteed modifier；Boots, Gloves, Helmet or Jewellery: (15-18)% increased Rarity of Items found |
| **强效摧灭精华** (`Greater Essence of Ruin`) | Lv 60 | Upgrades a Magic item to a Rare item, adding a guaranteed modifier；Armour, Belt or Jewellery: +(16-19)% to Chaos Resistance |
| **强效寻觅精华** (`Greater Essence of Seeking`) | Lv 60 | Upgrades a Magic item to a Rare item, adding a guaranteed modifier；Martial Weapon: (37-46)% increased Critical Hit Chance；Focus or Wand: (47-53)% increased Critical Hit Chance for Spells；Staff: (70-79)% increased Critical Hit Chance for Spells |
| **强效魔法精华** (`Greater Essence of Sorcery`) | Lv 60 | Upgrades a Magic item to a Rare item, adding a guaranteed modifier；Wand: (42-46)% more Spell Damage；Focus: (18-19)% more Spell Damage；Staff: (67-76)% more Spell Damage |
| **强效熔解精华** (`Greater Essence of Thawing`) | Lv 1 | Upgrades a Magic item to a Rare item, adding a guaranteed modifier；Armour, Belt or Jewellery: +(31-35)% to Cold Resistance |
| **强效身躯精华** (`Greater Essence of the Body`) | Lv 60 | Upgrades a Magic item to a Rare item, adding a guaranteed modifier；Belt, Body Armour, Helmet or Shield: +(120-139) to maximum Life；Amulet, Boots or Gloves: +(100-119) to maximum Life |
| **强效永恒精华** (`Greater Essence of the Infinite`) | Lv 60 | Upgrades a Magic item to a Rare item, adding a guaranteed modifier；Equipment: +(25-27) to Strength, Dexterity or Intelligence |
| **强效心灵精华** (`Greater Essence of the Mind`) | Lv 60 | Upgrades a Magic item to a Rare item, adding a guaranteed modifier；Belt, Boots, Gloves or Helmet: +(80-89) to maximum Mana；Jewellery: +(90-104) to maximum Mana |

#### 标准精华 (`Regular Essences` — 蓝升金并保底中阶词缀)（19 枚）

| 精华名称 (中 / 英) | 最低掉落等级 | 作用机制与各部位保底词缀 |
| :--- | :---: | :--- |
| **磨蚀精华** (`Essence of Abrasion`) | Lv 40 | Upgrades a Magic item to a Rare item, adding a guaranteed modifier；One Handed Melee Weapon or Bow: Adds (10-15) to (18-26) Physical Damage；Two Handed Melee Weapon, Trap or Crossbow: Adds (13-20) to (23-34) Physical Damage |
| **迅捷精华** (`Essence of Alacrity`) | Lv 1 | Upgrades a Magic item to a Rare item, adding a guaranteed modifier；Focus or Wand: (16-18)% increased Cast Speed；Staff: (24-28)% increased Cast Speed |
| **激战精华** (`Essence of Battle`) | Lv 40 | Upgrades a Magic item to a Rare item, adding a guaranteed modifier；Martial Weapon: +(124-167) to Accuracy Rating |
| **命令精华** (`Essence of Command`) | Lv 1 | Upgrades a Magic item to a Rare item, adding a guaranteed modifier；Sceptre: Allies in your Presence deal (55-64)% increased Damage |
| **电光精华** (`Essence of Electricity`) | Lv 40 | Upgrades a Magic item to a Rare item, adding a guaranteed modifier；One Handed Melee Weapon or Bow: Adds (1-3) to (55-60) Lightning Damage；Two Handed Melee Weapon, Trap or Crossbow: Adds (1-4) to (73-81) Lightning Damage |
| **强化精华** (`Essence of Enhancement`) | Lv 40 | Upgrades a Magic item to a Rare item, adding a guaranteed modifier；Armour: (56-67)% increased Armour, Evasion and Energy Shield |
| **烈焰精华** (`Essence of Flames`) | Lv 40 | Upgrades a Magic item to a Rare item, adding a guaranteed modifier；One Handed Melee Weapon or Bow: Adds (20-24) to (32-37) Fire Damage；Two Handed Melee Weapon, Trap or Crossbow: Adds (27-34) to (41-52) Fire Damage |
| **接地精华** (`Essence of Grounding`) | Lv 1 | Upgrades a Magic item to a Rare item, adding a guaranteed modifier；Armour, Belt or Jewellery: +(21-25)% to Lightning Resistance |
| **急速精华** (`Essence of Haste`) | Lv 40 | Upgrades a Magic item to a Rare item, adding a guaranteed modifier；Melee Weapon: (17-19)% increased Attack Speed；Ranged Weapon: (11-13)% increased Attack Speed |
| **冰霜精华** (`Essence of Ice`) | Lv 40 | Upgrades a Magic item to a Rare item, adding a guaranteed modifier；One Handed Melee Weapon or Bow: Adds (17-20) to (26-32) Cold Damage；Two Handed Melee Weapon, Trap or Crossbow: Adds (23-28) to (35-43) Cold Damage |
| **绝缘精华** (`Essence of Insulation`) | Lv 1 | Upgrades a Magic item to a Rare item, adding a guaranteed modifier；Armour, Belt or Jewellery: +(21-25)% to Fire Resistance |
| **丰裕精华** (`Essence of Opulence`) | Lv 1 | Upgrades a Magic item to a Rare item, adding a guaranteed modifier；Boots, Gloves, Helmet or Jewellery: (11-14)% increased Rarity of Items found |
| **摧灭精华** (`Essence of Ruin`) | Lv 40 | Upgrades a Magic item to a Rare item, adding a guaranteed modifier；Armour, Belt or Jewellery: +(8-11)% to Chaos Resistance |
| **寻觅精华** (`Essence of Seeking`) | Lv 40 | Upgrades a Magic item to a Rare item, adding a guaranteed modifier；Martial Weapon: (27-36)% increased Critical Hit Chance；Focus or Wand: (40-46)% increased Critical Hit Chance for Spells；Staff: (60-69)% increased Critical Hit Chance for Spells |
| **魔法精华** (`Essence of Sorcery`) | Lv 40 | Upgrades a Magic item to a Rare item, adding a guaranteed modifier；Wand: (32-36)% more Spell Damage；Focus: (16-17)% more Spell Damage；Staff: (51-57)% more Spell Damage |
| **熔解精华** (`Essence of Thawing`) | Lv 1 | Upgrades a Magic item to a Rare item, adding a guaranteed modifier；Armour, Belt or Jewellery: +(21-25)% to Cold Resistance |
| **身躯精华** (`Essence of the Body`) | Lv 40 | Upgrades a Magic item to a Rare item, adding a guaranteed modifier；Belt, Body Armour, Helmet or Shield: +(100-119) to maximum Life；Amulet, Boots, Gloves or Ring: +(80-99) to maximum Life |
| **永恒精华** (`Essence of the Infinite`) | Lv 40 | Upgrades a Magic item to a Rare item, adding a guaranteed modifier；Equipment: +(17-20) to Strength, Dexterity or Intelligence |
| **心灵精华** (`Essence of the Mind`) | Lv 40 | Upgrades a Magic item to a Rare item, adding a guaranteed modifier；Belt, Boots, Gloves or Helmet: +(65-79) to maximum Mana；Jewellery: +(80-89) to maximum Mana |

#### 低阶精华 (`Lesser Essences` — 蓝升金开荒过渡)（19 枚）

| 精华名称 (中 / 英) | 最低掉落等级 | 作用机制与各部位保底词缀 |
| :--- | :---: | :--- |
| **次级磨蚀精华** (`Lesser Essence of Abrasion`) | Lv 25 | Upgrades a Magic item to a Rare item, adding a guaranteed modifier；One Handed Melee Weapon or Bow: Adds (4-6) to (7-11) Physical Damage；Two Handed Melee Weapon, Trap or Crossbow: Adds (5-8) to (9-14) Physical Damage |
| **次级迅捷精华** (`Lesser Essence of Alacrity`) | Lv 1 | Upgrades a Magic item to a Rare item, adding a guaranteed modifier；Focus or Wand: (13-15)% increased Cast Speed；Staff: (19-23)% increased Cast Speed |
| **次级激战精华** (`Lesser Essence of Battle`) | Lv 20 | Upgrades a Magic item to a Rare item, adding a guaranteed modifier；Martial Weapon: +(61-84) to Accuracy Rating |
| **次级命令精华** (`Lesser Essence of Command`) | Lv 1 | Upgrades a Magic item to a Rare item, adding a guaranteed modifier；Sceptre: Allies in your Presence deal (35-44)% increased Damage |
| **次级电光精华** (`Lesser Essence of Electricity`) | Lv 25 | Upgrades a Magic item to a Rare item, adding a guaranteed modifier；One Handed Melee Weapon or Bow: Adds 1 to (13-19) Lightning Damage；Two Handed Melee Weapon, Trap or Crossbow: Adds (1-2) to (17-25) Lightning Damage |
| **次级强化精华** (`Lesser Essence of Enhancement`) | Lv 20 | Upgrades a Magic item to a Rare item, adding a guaranteed modifier；Armour: (27-42)% increased Armour, Evasion and Energy Shield |
| **次级烈焰精华** (`Lesser Essence of Flames`) | Lv 25 | Upgrades a Magic item to a Rare item, adding a guaranteed modifier；One Handed Melee Weapon or Bow: Adds (4-6) to (7-10) Fire Damage；Two Handed Melee Weapon, Trap or Crossbow: Adds (5-9) to (9-15) Fire Damage |
| **次级接地精华** (`Lesser Essence of Grounding`) | Lv 1 | Upgrades a Magic item to a Rare item, adding a guaranteed modifier；Armour, Belt or Jewellery: +(11-15)% to Lightning Resistance |
| **次级急速精华** (`Lesser Essence of Haste`) | Lv 25 | Upgrades a Magic item to a Rare item, adding a guaranteed modifier；Melee Weapon: (11-13)% increased Attack Speed；Ranged Weapon: (8-10)% increased Attack Speed |
| **次级冰霜精华** (`Lesser Essence of Ice`) | Lv 25 | Upgrades a Magic item to a Rare item, adding a guaranteed modifier；One Handed Melee Weapon or Bow: Adds (3-5) to (6-9) Cold Damage；Two Handed Melee Weapon, Trap or Crossbow: Adds (5-8) to (8-13) Cold Damage |
| **次级绝缘精华** (`Lesser Essence of Insulation`) | Lv 1 | Upgrades a Magic item to a Rare item, adding a guaranteed modifier；Armour, Belt or Jewellery: +(11-15)% to Fire Resistance |
| **次级丰裕精华** (`Lesser Essence of Opulence`) | Lv 1 | Upgrades a Magic item to a Rare item, adding a guaranteed modifier；Boots, Gloves, Helmet or Jewellery: (6-10)% increased Rarity of Items found |
| **次级摧灭精华** (`Lesser Essence of Ruin`) | Lv 25 | Upgrades a Magic item to a Rare item, adding a guaranteed modifier；Armour, Belt or Jewellery: +(4-7)% to Chaos Resistance |
| **次级寻觅精华** (`Lesser Essence of Seeking`) | Lv 20 | Upgrades a Magic item to a Rare item, adding a guaranteed modifier；Martial Weapon: (17-26)% increased Critical Hit Chance；Focus or Wand: (34-39)% increased Critical Hit Chance for Spells；Staff: (50-59)% increased Critical Hit Chance for Spells |
| **次级魔法精华** (`Lesser Essence of Sorcery`) | Lv 20 | Upgrades a Magic item to a Rare item, adding a guaranteed modifier；Wand: (24-26)% more Spell Damage；Focus: (13-15)% more Spell Damage；Staff: (38-43)% more Spell Damage |
| **次级熔解精华** (`Lesser Essence of Thawing`) | Lv 1 | Upgrades a Magic item to a Rare item, adding a guaranteed modifier；Armour, Belt or Jewellery: +(11-15)% to Cold Resistance |
| **次级身躯精华** (`Lesser Essence of the Body`) | Lv 25 | Upgrades a Magic item to a Rare item, adding a guaranteed modifier；Armour or Belt: +(30-39) to maximum Life；Jewellery: +(20-29) to maximum Life |
| **次级永恒精华** (`Lesser Essence of the Infinite`) | Lv 20 | Upgrades a Magic item to a Rare item, adding a guaranteed modifier；Equipment: +(9-12) to Strength, Dexterity or Intelligence |
| **次级心灵精华** (`Lesser Essence of the Mind`) | Lv 25 | Upgrades a Magic item to a Rare item, adding a guaranteed modifier；Belt, Boots, Gloves, Helmet or Jewellery: +(25-34) to maximum Mana |

## 四、PoE2 1.0 异界地图图谱与传奇地图全表 (`areas` 200 张 + `1.0.0c` 新增 10 图)

### 4.1 传奇地图与特殊首领/商人区域（共 26 个）

| 地图名称 (中 / 英) | 内部 ID | 基础等级 | 地貌 (`Biomes`) | 区域背景/特色 |
| :--- | :--- | :---: | :--- | :--- |
| **远古通道** (`Ancient Gateway`) | `MapUniqueReactor_02` | Lv 65 | — | Long lost secrets lie buried beyond. |
| **颠沛领域** (`Castaway`) | `MapUniqueCastaway` | Lv 65 | — | Hulls crash and splinter upon the shores. |
| **虚无之症** (`Crux of Nothingness`) | `RitualLeagueBoss` | Lv 80 | — | On the crumbling edge of meaning, He awaits. |
| **东方通道** (`Eastern Gateway`) | `MapUniqueReactor_03` | Lv 65 | — | What kind of people could have built such a thing? |
| **连环战车** (`Freight`) | `MapUniqueFreight_` | Lv 65 | — | — |
| **希尔达营地** (`Hilda's Campsite`) | `Map_HildaCampsite` | Lv 65 | — | The hunt never ends... but it does pause for rests. |
| **贾多营地** (`Jado's Campsite`) | `MapUniqueMerchant01_Oasis` | Lv 65 | — | A travelling merchant offers wares in perilous times. |
| **卡古兰遗址** (`Kalguuran Tomb`) | `ExpeditionLeagueBoss` | Lv 80 | — | — |
| **商旅营地** (`Merchant's Campsite`) | `MapUniqueMerchant01_Chimeral` | Lv 65 | — | A travelling merchant offers wares in perilous times. |
| **商旅营地** (`Merchant's Campsite`) | `MapUniqueMerchant01_Sandswept` | Lv 65 | — | A travelling merchant offers wares in perilous times. |
| **商旅营地** (`Merchant's Campsite`) | `MapUniqueMerchant02_Crimson` | Lv 65 | — | A travelling merchant offers wares in perilous times. |
| **商旅营地** (`Merchant's Campsite`) | `MapUniqueMerchant02_Farmland` | Lv 65 | — | A travelling merchant offers wares in perilous times. |
| **商旅营地** (`Merchant's Campsite`) | `MapUniqueMerchant02_Riverbank` | Lv 65 | Forest,Swamp | A travelling merchant offers wares in perilous times. |
| **顿悟时刻** (`Moment of Zen`) | `MapUniqueMerchant03_Beach` | Lv 65 | — | A travelling merchant offers wares in perilous times. |
| **顿悟时刻** (`Moment of Zen`) | `MapUniqueMerchant03_Raft` | Lv 65 | — | A travelling merchant offers wares in perilous times. |
| **顿悟时刻** (`Moment of Zen`) | `MapUniqueMerchant03_Tropical` | Lv 65 | — | A travelling merchant offers wares in perilous times. |
| **天陨荒原** (`Moor of Fallen Skies`) | `ExpeditionLogBook_Heath` | Lv 65 | — | Traces of history remain. |
| **艾兹麦巨石碑** (`The Ezomyte Megaliths`) | `MapUniqueMegalith` | Lv 65 | — | ''"Sons from foreign shores；Took refuge from the storm；Bringing knowledge of runes；Our fate was carved soon."' |
| **千裂泽** (`The Fractured Lake`) | `MapUniqueLake` | Lv 65 | — | A mirror is a perfect prison for one's sense of self... until it cracks. |
| **圣物宝库** (`The Reliquary Vault`) | `MapVoidReliquary` | Lv 65 | — | Ancient treasures await. |
| **寂静窟** (`The Silent Cave`) | `MapUniqueSelenite` | Lv 65 | — | The prismatic patterns of Time shimmer and coalesce in vast geodes hidden from sight. |
| **翠绿荒林** (`The Viridian Wildwood`) | `MapUniqueWildwood` | Lv 65 | — | As separate worlds draw ever closer, the Nameless gather at the edge of existence. |
| **远航** (`The Voyage`) | `MapUniqueMerchant04_PirateShip` | Lv 65 | — | — |
| **Untainted Paradise** | `MapUniqueUntaintedParadise` | Lv 65 | — | Life grows strong in this realm of plenty. |
| **卡马萨的宝库** (`Vaults of Kamasa`) | `MapUniqueVault` | Lv 65 | — | By that era, Kamasa was just a name. Gold was their true god. |
| **西方通道** (`Western Gateway`) | `MapUniqueReactor_01` | Lv 65 | — | Silent and imposing, it dominates the landscape. |

### 4.2 常规异界地图按地貌分类总览（共 174 张，含 1.0.0c 新增 Act 5 终局地图）

- **Patch 1.0.0c 新增启用 10 张 Act 5 终局地图**：`Cabaret`、`Cloister`、`Colony`、`Domicile`、`Ghetto`、`Mausoleum`、`Mezzanine`、`Plaza`、`Septic`、`Wharf`（均含 Act 5 终局首领变体）；同步新增 3 座随机异界藏身处：**`Estate Hideout`、`Farmlands Hideout`、`Prison Hideout`**。

- **Special / Other 地貌（163 张）**：`[DNT-Unused] Tidal Caverns`、严寒高岭 (`Alpine Ridge`)、干渴荒漠 (`Arid Plains`)、阿罗约 (`Arroyo`)、预兆之地 (`Augury`)、阿兹莫里山区 (`Azmerian Ranges`)、逆流水道 (`Backwash`)、贫瘠环礁 (`Barren Atoll`)、幽闭监牢 (`Bastille`)、`Bastion`、集市 (`Bazaar`)、褪色浅滩 (`Bleached Shoals`)、赤染危林 (`Bloodwood`)、兴荣原野 (`Blooming Field`)、峭壁 (`Bluff`)、`Boss Rush Area 1`、`Boss Rush Area 2`、`Boss Rush Area 3`、`Boulevard`、沉沦深沼 (`Burial Bog`)、赛尔塔斯 (`Caer Tarth`)、寂灵之渊 (`Caldera`)、藏身处：运河 (`Canal Hideout`)、炙阳峡谷 (`Canyon`)、地下暗河 (`Cenotes`)、通水渠道 (`Channel`)、裂口 (`Chasm`)、崖际岛 (`Cliffside`)、汇流处 (`Confluence`)、`Crag`、乱石半岛 (`Craggy Peninsula`)、奔流溪涧 (`Creek`)、猩红海岸 (`Crimson Shores`)、`Crypt`、朽坏 (`Decay`)、毁坏的林场 (`Deforestation`)、遗弃宅邸 (`Derelict Mansion`)、荒凉废土 (`Deserted`)、挖掘遗址 (`Digsite`)、`Dry Passage`、东方谜题大厅 (`Eastern Enigma Chamber`)、纪念庭园 (`Epitaph`)、掘尸遗迹 (`Exhumed Ruins`)、藏身处：农田 (`Farmlands Hideout`)、藏身处：伐木场 (`Felled Hideout`)、漂流物 (`Flotsam`)、铸铁熔炉 (`Forge`)、`Fortress`、凛风悬崖 (`Frigid Bluffs`)、冰封瀑布 (`Frozen Falls`)、格鲁坎的安歇处 (`Garukhan's Tomb`)、水晶洞穴 (`Geode`)、牧野荒原 (`Grazed Prairie`)、温室 (`Greenhouse`)、阴霾湾 (`Grimhaven`)、海角天涯 (`Headland`)、隐世洞窟 (`Hidden Grotto`)、抚育之巢 (`Hive`)、裂隙据点 (`Hive Colony`)、裂隙要塞 (`Hive Fortress`)、冰霜洞穴 (`Ice Cave`)、炼狱火海 (`Inferno`)、喀斯特岩区 (`Karst`)、藏身处：灰岩洞窟 (`Limestone Hideout`)、憎恶泥沼 (`Loathsome Mire`)、巍峨顶峰 (`Lofty Summit`)、失落高塔 (`Lost Towers`)、笼葱海岛 (`Lush Isle`)、`Marrow`、赤红山地 (`Mesa`)、矿井 (`Mineshaft`)、泥沼 (`Mire`)、熔火宝库 (`Molten Vault`)、守护者修道院 (`Monastery of the Keepers`)、停尸间 (`Mortuary`)、恸哭悬崖 (`Mournful Cliffside`)、魔影古园 (`Necropolis`)、荒漠绿洲 (`Oasis`)、无名之岛 (`Obscure Island`)、欧巴拉渡口 (`Orbala's Crossing`)、华丽密室 (`Ornate Chambers`)、偏僻外境 (`Outlands`)、蔓林遗迹 (`Overgrown`)、悔罪监牢 (`Penitentiary`)、`Perch`、`Pit`、种植园 (`Plantation`)、中转码头 (`Port`)、`Precipice`、先驱高塔 (`Precursor Tower`)、先驱宝库 (`Precursor Vault`)、藏身处：监狱 (`Prison Hideout`)、`Qimar`、幽林溪谷 (`Ravine`)、燃烧废野 (`Razed Fields`)、`Refuge`、储水区 (`Reservoir`)、河流要塞 (`Riverhold`)、危机河畔 (`Riverside`)、蓄潮水潭 (`Rockpools`)、鲁戈萨 (`Rugosa`)、君锋镇废墟 (`Ruins of Kingsmarch`)、`Rupture`、锈蚀地带 (`Rustbowl`)、神圣水库 (`Sacred Reservoir`)、`Sanctuary`、流沙海岬 (`Sandspit`)、广袤草原 (`Savannah`)、焦灼小岛 (`Scorched Cay`)、封印宝库 (`Sealed Vault`)、静谧神庙 (`Secluded Temple`)、渗流之地 (`Seepage`)、藏身处：堂皇大殿 (`Shrine Hideout`)、梦魇拟像幻境 (`Simulacrum of Delusion`)、天坑 (`Sinkhole`)、沉没高塔 (`Sinking Spire`)、熔渣裂隙 (`Sinter Rift`)、选召之地 (`Site of the Chosen`)、`Slash`、华彩之地 (`Slick`)、脱落沟壑 (`Sloughed Gully`)、永雪冰域 (`Snowfall`)、`Spider Jungle`、蜘蛛林地 (`Spider Woods`)、蔓生丛林 (`Sprawling Jungle`)、`Spring`、死水盆地 (`Stagnant Basin`)、蒸腾清泉 (`Steaming Springs`)、干燥草原 (`Steppe`)、`Stronghold`、硝硫洞窟 (`Sulphuric Caverns`)、污水深坑 (`Sump`)、太阳大殿 (`Sun Temple`)、沉没的金字塔 (`Sunken Pyramid`)、群集聚落 (`Swarm`)、海滨台地 (`Terrace`)、集会所 (`The Assembly`)、燃石巨塔 (`The Burning Monolith`)、锁缚邪兽 (`The Chained Beast`)、古铜城塞 (`The Copper Citadel`)、陨星 (`The Fallen Star`)、钢铁城塞 (`The Iron Citadel`)、青玉群岛 (`The Jade Isles`)、主母殿堂 (`The Matriarch Halls`)、纪念碑 (`The Monument`)、起源之塔 (`The Origin Tower`)、长老殿堂 (`The Patriarch Halls`)、界域之门 (`The Realmgate`)、磐石城塞 (`The Stone Citadel`)、灵魂之井 (`The Well of Souls`)、萎败细柳 (`The Withered Willow`)、堕落骑士之墓 (`Tomb of the Fallen Knight`)、激战壕沟 (`Trenches`)、扭曲领域 (`Twisted Domain`)、瓦尔城市 (`Vaal City`)、`Vaal Outskirts`、瓦尔遗迹 (`Vaal Ruins`)、瓦尔村落 (`Vaal Village`)、遁世小岛 (`Wayward Isle`)、西方谜题大厅 (`Western Enigma Chamber`)、湿地 (`Wetlands`)、柳木密林 (`Willow`)、葱郁林荫 (`Woodland`)

## 五、PoE2 1.0 战役永久任务奖励 (`Quest Rewards`) 与全城镇商人/分解规则 (`Vendor Rewards`)

### 5.1 全战役必拿永久角色加成清单（Act 1–Act 4 + 1.0 移至 Act 5–6 提醒）

> **Patch 1.0.0 重要结构变动**：1.0 正式上线 **Act 5 与 Act 6**（共 24 个新区域、18 位新传奇 Boss、20+ 新精英稀有遭遇），并**移除了 0.3–0.5 时期的 3 个临时幕间章节 (`Interludes`)**，原幕间永久加成内容已整合迁移至新战役/游戏其他环节。

| 章节 | 区域 (`Area`) | 任务目标 (`Objective`) | 永久角色奖励 (`Permanent Reward`) |
| :---: | :--- | :--- | :--- |
| Act 1 | Clearfell (皆伐) | 击杀腐化狼群之贝拉 (`Beira of the Rotten Pack`) | **+10% 冰霜抗性** |
| Act 1 | Hunting Grounds (猎场) | 击杀鸦钟 (`The Crowbell`) | **+2 武器组天赋技能点** |
| Act 1 | Freythorn (弗雷索恩) | 击杀迷雾之王 (`The King in the Mists`) | **+30 精魂 (`Spirit`)** |
| Act 1 | Ogham Farmlands (奥格姆农田) | 寻找乌娜的鲁特琴并交给 Una | **+2 武器组天赋技能点** |
| Act 1 | Ogham Manor (奥格姆庄园) | 击杀活体仪祭·烛弥 (`Candlemass, the Living Rite`) | **+20 最大生命** |
| Act 2 | Keth (凯斯) | 击杀绞杀女王·卡巴拉 (`Kabala, Constrictor Queen`) | **+2 武器组天赋技能点** |
| Act 2 | Valley of the Titans (泰坦谷) | 向祭坛交付卡巴拉与太阳氏族遗物 | **+1 护符栏位** + 二选一（可自由切换）：`+30% 护符充能获取` 或 `+15% 药剂魔力回复` |
| Act 2 | Deshar (德沙尔) | 找回绝笔信交给 Shambrin | **+2 武器组天赋技能点** |
| Act 2 | The Spires of Deshar (德沙尔尖塔) | 互动加鲁坎姐妹纪念碑 | **+10% 闪电抗性** |
| Act 3 | Jungle Ruins (丛林遗迹) | 击杀巨力银拳 (`Mighty Silverfist`) | **+2 武器组天赋技能点** |
| Act 3 | The Azak Bog (阿扎克泥沼) | 击杀沼泽女巫·伊格纳杜克 (`Ignagduk`) | **+30 精魂 (`Spirit`)** |
| Act 3 | The Venom Crypts (剧毒墓穴) | 交付尸蛇毒液给 Servi | 三选一永久奖励：`+25% 晕眩门槛` / `+30% 元素异常门槛` / `+25% 魔力再生率` |
| Act 3 | Jiquani's Machinarium (吉卡尼机械所) | 击杀残骸·黑颚 (`Blackjaw, the Remnant`) | **+10% 火焰抗性** |
| Act 3 | Aggorat (阿戈拉特) | 击杀怪物获取献祭之心并于祭坛献祭 | **+2 武器组天赋技能点** |
| Act 4 | Journey's End (旅途终点) | 击杀哈特林船长并解救 Freya Hartlin | **+2 武器组天赋技能点** |
| Act 4 | Whakapanu Island (瓦卡帕努岛) | 击杀大白鲨并向 Kaimana 交付鲨鱼鳍 | 二选一：`+30% 护甲/闪避/护盾` 或 `15% 护甲作用于元素伤 + 12% 闪避转偏转 + 12% 护盾提早充能` |
| Act 4 | Eye of Hinekora (希内库拉之眼) | Navali's Rest | **+5% 最大魔力** |
| Act 4 | Halls of the Dead (亡者大厅) | 获取先祖纹身 (`Ancestral Tattoos`) | 三组二选一：`+5% 冰抗/智慧`、`+5% 火抗/力量`、`+5% 电抗/敏捷` |
| Act 4 | Halls of the Dead (亡者大厅) | 击杀白鸦亚玛 (`Yama the White`) | **+2 武器组天赋技能点** |
| Act 4 | Abandoned Prison (废弃监狱) | 正义女神像 (`Goddess of Justice`) | 二选一：`+30% 药剂生命回复` 或 `+30% 药剂魔力回复` |

- **抗性惩罚公式 (`Resistance Penalty`)**：每进入第 1 章之后的下一章，角色永久承受 **`-10%` 全元素抗性惩罚**，进入终局异界时累计 **`-60%` 全元素抗性惩罚**（默认抗性软上限 `75%`，硬上限 `90%`）。

### 5.2 全 Act 1–6 & 终局城镇商人 (`Vendors`)、分解 (`Disenchanting`) 与赌博 (`Gambling`) 规则

| 章节 / 城镇 | 武器与护甲商人 | 法器/饰品与分解商人 (`Disenchanter`) | 赌博商人 (`Gambler`) |
| :--- | :--- | :--- | :--- |
| **Act 1 · 皆伐营地 (`Clearfell Encampment`)** | Renly | Una | Finn |
| **Act 2 · 阿杜拉商队 (`Ardura Caravan`)** | Shambrin | Zarka（另：Keth 有 Torbik） | Risu（击败 Rudja 后解锁） |
| **Act 3 · 齐格拉特营地 (`Ziggurat Encampment`)** | Oswald | Servi（另：野外随机商人 & 污秽之巅锅守） | Alva |
| **Act 4 · 金斯马奇 (`Kingsmarch`)** | Dannig（另：Ngakanu 有 Ruhaki） | Rog（另：Arastas 有 Servitor Marius） | Tujen |
| **Act 5 · 隐秘据点 (`The Hideaway`)** | Cedrus（遭遇 Lumerius 后离队） | Elwynian | The Hooded One（兜帽人） |
| **Act 6 · 残存之地 (`All That Remains`)** | Tavakai（完成 Tavakai's Dream 解锁） | Doryani（完成 Doryani's Dream 解锁） | Sekhema Asala（完成 Asala's Dream 解锁） |
| **终局 · 齐格拉特避难所 (`Ziggurat Refuge`)** | Oswald | Sebastian Carroway | Doryani（**引路石专属商人**） |

- **分解 (`Disenchanting`) 精确产出（不可逆，无回购！）**：
  - 魔法 (`Magic`) 装备 → **`1` 枚蜕变碎片 (`Transmutation Shard`)**；
  - 稀有 (`Rare`) 装备 → **`1` 枚富豪碎片 (`Regal Shard`)**，若装备拥有 **`6+` 条词缀则产 `2` 枚**；
  - 传奇 (`Unique`) 装备 → **`1` 枚机会碎片 (`Chance Shard`)**；
  - **高阶通货降阶拆解**：分解可将 `1` 枚完美通货拆为 **`3` 枚高阶通货**，或将 `1` 枚高阶通货拆为 **`3` 枚普通通货**；
  - **灵体/野兽解绑**：分解已绑定怪物的 `Bind Spectre` 或 `Tame Beast` 宝石可**清除绑定状态**，同时保留宝石等级与孔数！
- **赌博 (`Gambling`) 次数上限**：剧情阶段每击杀 1 只传奇怪物增加 1 次赌博配额（最多存储 `100` 次）；**进入终局后解除次数限制**。商人仅在角色升级时刷新部分商品。

## 六、PoE2 官方 `Version 1.0.0`、`1.0.0b` 与 `1.0.0c` 补丁核心变更摘要

### 6.1 `Version 1.0.0`（2026-12-11 正式版上线）核心系统与玩法巨变

1. **完整 6 章战役与双新职业**：
   - 实装 **Act 5 & Act 6**（24 个新区域、18 位新传奇 Boss、20+ 新精英稀有遭遇、120+ 新底材），移除 3 个临时幕间章节。
   - 新增 **决斗者 (`Duelist`)**（升华：**断罪骁骑 `Knight`** / **万兵之主 `Master at Arms`**；新增 20+ 单手剑与 20+ 双手剑底材及 23 个全新剑盾/战技技能，含 `Cyclone`、`Arcane Parry`、`Worldcutter`、`Echoing Strikes` 等）。
   - 新增 **暗影 (`Shadow`)**（升华：**暗影大师 `Assassin`** / **潜伏者 `Infiltrator`**；新增 20+ 匕首与 20+ 陷阱底材及 29 个暗影/陷阱技能，含 `Blade Vortex`、`Ethereal Knives`、`Cobra Lash`、`Fire/Freezing/Poison/Cluster Trap`、`Whirling Blades`、`Shadow Extraction` 等）。
2. **《瓦尔克拉斯征服者》(`Conquerors of Wraeclast`) 赛季**：
   - 营救 Varric 招募军队，剧情新增 70+ 兴趣点；终局自建三大阵营城堡、**100+ 城堡全球阵营攻城战**、**指挥官托管刷图**，以及宝库产出的 **熔炉印记 (`Forgemarks`) 与领主血瓶 (`Bloodvials`)** 破裂做装体系。
3. **战斗公式与异常状态全面重构**：
   - **护符栏位上限 `3 → 6`**；新增 **第 3 套武器组**；**无常 (`Volatility`) 机制彻底移除**；丝克玛试炼中**符文结界承伤也会扣除荣誉**。
   - **起手打击 (`Opening Blows`)** 取代满血条件（白怪 `65%+` / 蓝怪 `80%+` / 稀有 `90%+` / 传奇 `95%+` 血线触发）。
   - **腐化之血 (`Corrupted Blood`)** 重做为受击按层数双倍失血减益（上限最大生命 50%，溢出生命回复可无害清除）；新增混沌减益 **腐朽 (`Decay`)**。
   - **流血**伤害翻倍至击中物理伤 `30%/s`（对怪 `8s`）；**中毒**基础 `4s` + 新增不占层数上限的 **坏死中毒 (`Necrotic Poison`)**；**点燃** `5s`；**曝露**增强至 **`-30%` 全元抗**；**完全破甲 / 护甲撕裂**物理易伤提升至 **`+25%`** (`15s`)；**穿刺**上限降至 `20` 层，从中毒敌人提取穿刺引发 1.5m 爆炸并施加 `Festering Wounds`（中毒效果 `+2%/层`，最高 20 层）。
   - **暴击弱点 (`Critical Weakness`)** 改为最终暴率 `+1%/层`（8s，上限 10 层，不再吃百分比暴率放大）；**冻结/定身**可对稀有消耗 `2` 次、对传奇消耗 `3` 次才解除。
4. **施法武器词缀体系大改**：
   - **法杖 / 长杖 / 法器 / 权杖**的所有 `+法术/召唤技能等级` **由后缀改为前缀**且上限下调（法杖全法 `+3`/单系 `+4`；长杖全法 `+4`/单系 `+5`；法器 `+1`）；同时施法武器上的法术/元素伤害前缀由 `increased` 升级为 **独立总增 (`more Spell Damage`)**（法杖最高 `52–57% more`，长杖最高 `88–99% more`，法器最高 `20–21% more`）！
   - 新增灵魂核心 **`Soul Core of Vizoma`**；`Celestial Alloy` 战斗武器改为 `5–8%` 暴击率（原攻速）；`Swift Alloy` 腰带移除每秒药剂充能。
5. **终局异界与赛季机制改动**：
   - **核心异界树重做并精简为 `75` 点**（点数改由要塞图标图与任务目标获取，溢出大量可选点；难度节点改多选开关）。
   - 赛季巅峰首领击杀奖励由 6 点下调为 **`3` 点**（**先祖秘藏不受影响，仍为每 Boss 6 点**）。
   - **四大混沌洗图预兆绝版**：`Omen of Chaotic Rarity / Quantity / Monsters / Effectiveness` **在 1.0.0 起不再掉落获取**！
   - **巅峰首领碎片 (`Crisis Fragments / Origin Cradle / Origin Spark`)** 不再吃碑牌的「引路石掉率%」词缀，仅吃引路石自身掉率词缀！
   - **拟像裂片 (`Simulacrum Splinters`)** 改为击杀实时掉落（不再拖到迷雾结束统一结算）；深渊预兆 `Amanamu's Void` 不再 100% 必掉，改为随物品数量缩放。
   - 1.0.0 热修 `Hotfix 1–9` 重点：修复 `Earthquake` 余震无伤、修复 `Titan` 巨人体魄误放大战役奖励、`Gemling Mage` 闪电猛击伤害降 `75%`、修复 `Blazing Vortex / Tornado Shot` 复制返回投射物 BUG 与 `Fragmentation Rounds` 过度消耗冻结。

### 6.2 `Version 1.0.0b`（2026-12-14）与 `Hotfix 1–3` 核心改动

- **征服者修复**：允许在终局征服者战斗中死亡后通过复活重新挑战（Hotfix 1）；修复稀有怪尸体被摧毁时不掉钥匙、修复非地图主人能放兵、修复无法重进传送门；吸血鬼兵种属性仅在加入玩家军队时生效（Hotfix 2）。
- **战斗与暗金修复**：`Festering Wounds` 持续时间翻倍（`4s → 8s`）；修复 `Forge Hammer` 余震未套用惩罚导致超高伤害；修复 `Prism of Belief` 无法洗出 1.0 新技能与 `Rhoa Mount`；修复 `Embrace the Night` 基石在丝克玛试炼阻挡荣誉损失的漏洞；修复 `The Mutable Star` 护甲加成过高；修复试炼宝箱不掉剑/匕首/陷阱；修复 `Arbiter of Ash / Divinity` 每次击杀未正确发放异界点数（Hotfix 2）与燃烧独石完成状态异常（Hotfix 3）。

### 6.3 `Version 1.0.0c`（2026-12-16）重大减负、重命名与新增 10 张终局地图

- **征服者经济大减负与兵种升级**：
  - **终局招募与升级兵种的金币消耗直接减半 (`-50%`)**！且每场终局征服者任务结束后额外刷出专属金币箱弥补战损。
  - 异界征兵前哨新增 **老兵 (`Veteran`, +50% 战力)** 与 **精英 (`Elite`, +100% 战力)** 兵种。
  - **指挥官派遣打图配「先祖秘藏碑牌 (`Expedition Tablets`)」现可带回维金合金 (`Verisium Alloys`)**！
  - **升级熔炉印记正式重命名**：`Crimson Copper` → **`Sanguar Resin`（血兽树脂）**、`Crimson Leather` → **`Sanguar Thread`（血兽丝线）**、`Crimson Silver` → **`Sanguar Oil`（血兽油脂）**。
  - 血铸词缀「起手打击物理攻击伤害偷取生命」由 `1%` 大幅加强至 **`30%`**（旧物品可用神圣石刷新）。
  - 修复赛薇拉击杀后未计入 `The Reaper` 挑战（可对话 Doryani 或输入 `/recheck_achievements` 补发）及死亡复活删除圣物室宝箱的恶性 Bug。
- **10 张 Act 5 终局地图 & 3 座新藏身处开放**：正式启用 `Cabaret / Cloister / Colony / Domicile / Ghetto / Mausoleum / Mezzanine / Plaza / Septic / Wharf` 10 张地图及 `Estate / Farmlands / Prison Hideout`。
- **异界与技能平衡**：
  - **不稳定裂隙 (`Unstable Breaches`) 现可与裂隙巢穴 (`Breach Hives`) 在同一张地图中共存**！
  - 异界大点 **`Desert Adept`（沙漠专精）重做**：移除沙漠稀有怪双倍效能与 +20% 坚韧，改为沙漠稀有怪群 `+15%` 几率额外带 1 只稀有怪 + 稀有怪 `+20%` 几率获额外词缀。
  - `Serpent Shaman` 脆弱诅咒大幅削弱（Lv80 由 `-42,000` 护甲降至 `-9,300` 护甲）；`Atsak's Sight` 暗金头改为 `Ambushing Hits inflict Poison`；`Igniferis` 项链回复重调为每 4 秒按每 0.5 秒回血回 4 血；修复 `Pale Sovereign's Demand`（苍白王谕）多项正负号反转与击中获怒火不生效 Bug；修复亵渎词缀「降低移速惩罚」反向变成增加惩罚的 Bug。
