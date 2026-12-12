---
title: 构筑数值引擎核心伤害、防御、技能与基石算法全典
slug: 13_pob2_calc_engine_and_formulas
summary: PoE2 Lab 内置 PoB2 实时计算引擎（同步 PathOfBuilding-PoE2 v0.25.0+ / PoE2 1.0.0）完整数学管线：全 10 职业基础成长、装备品质独立 MORE、1.0 法杖/长杖/法器总增法伤前缀、附加攻击时间与双持平均攻速、死亡凋零 DoT/暴击弱点最终暴率/必爆 -50%/25% 破甲/-30% 曝露/流血 30%/PoE2 1s 偷取、PoB2 精确偏转公式、护甲 10×、50% 格挡、混沌 2× 伤 ES 及拥抱黑夜/凋零衰解/重做苦痛灵曲等基石算法。
tags: [pob, pob2, calc, algorithm, dps, ehp, formula, quality-more, crit-200, armour-10x, block-50, deflection, chaos-es, keystone, ai-calc, patch-1.0, pob-v0.25]
updated: 2026-12-12
---

# PoB2 核心伤害、防御、技能与基石数值算法全典 (PoB2 Calculation Engine Spec)

> **本页定位**：本页沉淀了 `PoE2 Lab · 流放实验室` 内置 PoB2 实时计算引擎（`server/pob2_calc.py` 与 `POST /api/pob/calculate` / AI 工具 `calculate_build_stats`）所采用的完整 **PoE2 `1.0.0` & `PathOfBuilding-PoE2 v0.25.0+`** 官方数学算法。**无论是玩家在天赋盘手动点选、导入 PoB2 角色（含 `pobb.in` / `pob.codes` / `maxroll.gg` / 第 3 套武器组 / 6 护符槽）、做装台算成装面板，还是 AI 生成/对比构筑方案，全部共享这一套严格一致的数学管线。**

---

## 一、角色基础属性与裸身成长曲线 (PoE2 Base Character Curves)

与《流放之路 1》存在根本区别，PoE2 彻底简化了属性附带收益，严禁混用 PoE1 规则：

| 属性 / 资源 | PoE2 精确公式 (0.1–1.0) | 常见 PoE1 误区警示（严禁触犯） |
| :--- | :--- | :--- |
| **基础生命 (Life)** | `28 + 12 × Level + 2 × Strength` | PoE2 每级 `+12` 生命且 **1 力量 = +2 生命**（PoE1 仅 +0.5 生命）；**PoE2 力量不再送近战物理伤害%**！ |
| **基础魔力 (Mana)** | `34 + 4 × Level + 2 × Intelligence` | PoE2 **1 智慧 = +2 魔力**；**PoE2 智慧不再送 % 能量护盾**！ |
| **基础命中 (Accuracy)** | `6 × Dexterity` | **PoE2 敏捷不再送 % 闪避值**！ |
| **基础精魂 (Spirit)** | `100`（剧情 Boss 永久赠送 `30 + 30 + 40`） | 无装备/升华时角色异界默认拥有 `100` 基础精魂。 |
| **异界抗性惩罚** | 火 / 冰 / 电初始 **`-60%`**，混沌 **`0%`** | 满三系 75% 抗性需要 **135% 裸抗**；元素最大抗性硬上限 **90%**。 |
| **基础暴击倍率** | **`200%`**（即默认暴击伤害加成 **`+100%`**） | PoE1 是 150%（+50%），PoE2 暴击天生高一大截，基础暴击率极其值钱！ |
| **默认格挡上限** | **`50%`**（0.3.0 起下调） | 严禁默认按 75% 算！仅靠最大格挡词缀或战争使者「灵龟护符」可突破至最高 75%。 |

---

## 二、装备本地结算公式（PoE2 品质 = 独立总增 More！）

在仿真做装台与 PoB2 穿戴装备结算中，**本地词缀（Local Mods）必须先在装备自身上结算完成，再参与全局池计算**：

### 2.1 攻击武器本地伤害与 DPS 管线
```text
QualMult    = 1 + Quality / 100              # PoE2 品质 +20% 是独立 1.20x MORE，而非加法！
FinalPhys   = (BasePhys + LocalFlatPhys) × (1 + LocalPhysInc / 100) × QualMult
FinalEle    = (BaseEle  + LocalFlatEle)      # 武器本地附加火/冰/电点伤
FinalChaos  = (BaseChaos + LocalFlatChaos)
FinalAPS    = BaseAPS × (1 + LocalAtkSpeedInc / 100)
FinalCrit   = (BaseCrit + LocalFlatCrit) × (1 + LocalCritInc / 100)

pDPS = avg(FinalPhys) × FinalAPS
eDPS = (avg(FinalFire) + avg(FinalCold) + avg(FinalLight)) × FinalAPS
cDPS = avg(FinalChaos) × FinalAPS
TotalWeaponDPS = pDPS + eDPS + cDPS
```
- **为什么品质在 PoE2 极值钱**：假设一把 170% 本地物伤的底材打上 `+20%` 品质，PoE1 里只从 `2.70×` 变 `2.90×`（净增 `+7.4%`）；但在 PoE2 里直接是 `2.70 × 1.20 = 3.24×`（**纯 20% 独立总增**）！1.0.0 的裂隙精华突破至 `+30% / +40%` 品质更是直接独立乘算 `1.30× / 1.40×`。

### 2.2 防具 / 盾牌 / 法器本地防御管线
```text
FinalArmour  = (BaseArmour  + LocalFlatArmour)  × (1 + LocalArmourInc / 100)  × QualMult
FinalEvasion = (BaseEvasion + LocalFlatEvasion) × (1 + LocalEvasionInc / 100) × QualMult
FinalES      = (BaseES      + LocalFlatES)      × (1 + LocalESInc / 100)      × QualMult
```
- **注意**：防具上的本地 `+护甲 / +闪避 / +ES` 与 `% 护甲 / % 闪避 / % ES` 只作用于该件防具自身，结算后的 `FinalArmour / FinalEvasion / FinalES` 才汇总进角色的总基础护甲/闪避/ES池，再乘以天赋树与饰品的全局 `% 提高`！

---

## 三、PoB2 进攻与技能 DPS 精确计算管线

### 3.1 技能等级指数成长规律（Lv.1 → Lv.20 → Lv.36）
- **法术技能**：基础点伤按宝石 1–20 级曲线线性/分段插值；**超过 20 级后每 `+1 技能等级` 约带来 `1.115×`（+11.5%）独立指数成长**：
  - `+3 技能等级` ≈ **`1.39×`**（+39% 独立总增）
  - `+4 技能等级`（1.0 法杖单系 T1 前缀）≈ **`1.55×`**（+55% 独立总增）
  - `+5 技能等级`（1.0 长杖单系 T1 前缀）≈ **`1.72×`**（+72% 独立总增）
  - `+7 技能等级`（1.0 法杖 +4 前缀 + 项链 +3 后缀）≈ **`2.14×`**（+114% 独立总增）
  - `+10 技能等级` ≈ **`2.97×`**（接近翻 3 倍，但需同步核算暴涨的魔力消耗！）
- **1.0 施法武器总增前缀 (`MORE`)**：1.0 起法杖/长杖/法器上的法术/单系伤害前缀不再进 `% 提高` 加法桶，而是**独立 `MORE` 乘区**（`GearMore`）！
- **1.0 攻击技能与附加攻击时间 (`Added Attack Time`)**：
  - `BaseHit = (WeaponAvgDmg + GlobalFlatAtkDmg) × SkillAttackDamageEffectiveness% × LevelScale`（双持双武器同时击中统一取两把武器平均攻速与均伤）；
  - `EffBaseAttackTime = WeaponSwingTime + AddedAttackTime`，最终频率 `ActionRate = (1 / EffBaseAttackTime) × (1 + SpeedInc% / 100)`（1.0 废除旧版总攻击时间，全局攻速完整缩放整段动作时间）。

### 3.2 标签精准匹配与八大独立乘区
```text
ApplicableInc% = inc_all
               + (inc_spell if Spell else inc_attack)
               + (inc_proj  if Projectile) + (inc_area if AoE) + (inc_melee if Melee)
               + (inc_minion if Minion)
               + inc_final_damage_type   # 仅吃最终伤害类型，转化后彻底遗忘原类型！

GainExtraMult  = 1 + Sum(Gain_X%_as_Extra) / 100
SupportMore    = Product(1 + Support_More_i / 100) × Product(1 - Support_Less_j / 100) × GearMore
EnemyResMult   = (1 - EffEnemyRes / 100) / (1 - BaseEnemyRes / 100)
                 # 1.0 曝露默认 -30%（对首领 -15%）；穿透止步 0%：EffRes_pen = max(0%, BossRes - Exposure - Pen%)
EnemyTakenMult = 1 + (25% if 完全破甲物理击中) + (5% × 凋零层数 if 凋零衰解混沌击中)

NonCritHit     = BaseHit × (1 + ApplicableInc% / 100) × SupportMore × GainExtraMult × EnemyResMult × EnemyTakenMult
# 1.0 暴击弱点 (PR #2659)：直接加在最终暴击率上（+1%/层，上限 10 层 8s），不再吃 IncCritChance% 放大！
EffCritChance  = clamp((BaseCrit + FlatCrit) × (1 + IncCritChance% / 100) + CritWeaknessStacks × 1%, 0%, 100%)
CritBonus      = 1.0 × (1 + IncCritBonus% / 100)
# 1.0 必爆 (PR #2692)：每次非暴击重掷叠加 -50% 暴伤加成 -> ExpBonusRatio = 1.0*p + 0.5*(1-p)*p
CritMult       = 1 + CritBonus   # 若开启必爆则为 1 + CritBonus × ExpBonusRatio
AvgHit         = NonCritHit × (1 - EffCritChance + EffCritChance × CritMult)
ActionRate     = BaseRate × (1 + SpeedInc% / 100)
TotalDPS       = AvgHit × ActionRate
```

---

## 四、PoB2 防御、减伤、Max Hit 与综合 EHP 算法

### 4.1 护甲 `10×` 减伤公式速查表（参考物理击中）
公式：`PDR = min(0.90, Armour / (Armour + 10 × RawHit))`

| 玩家总护甲 (Armour) | 面对 1,000 小怪击中 | 面对 2,500 T15 重击 | 面对 5,000 巅峰 Boss 大招 |
| :---: | :---: | :---: | :---: |
| **5,000** | 33.3% | 16.7% | 9.1% |
| **15,000** | 60.0% | 37.5% | 23.1% |
| **25,000** | 71.4% | **50.0%** | 33.3% |
| **50,000** | 83.3% | 66.7% | **50.0%** |
| **100,000** | **90.0% (满)** | 80.0% | 66.7% |

> **工程结论**：护甲应对高频中小伤害极强，但对 `5,000+` 单次物理大招收益衰减严重；必须同时关注 **`PhysMaxHit = EffPool / (1 - PDR)`** 而不能只看面板减伤百分比。

### 4.2 闪避熵模型与偏转 (Deflection)
- **闪避率**：`EvadeChance = clamp(1 - MonsterAcc / (MonsterAcc + (Evasion / 4)^0.9), 5%, 95%)`（Lv.82 基准怪物命中约 `1,800`；PoE2 采用伪随机熵系统，保证不会连续倒霉暴毙，且原生可躲所有非红光攻击与法术）。
- **偏转（Deflection，PoB2 `CalcDefence.lua` 精确公式）**：在闪避判定之后触发，**直接减免 40% 击中伤害**，概率公式为 `chanceToNotDeflect = MonsterAcc / (MonsterAcc + Deflection × 0.12) × 150 - 50`，`DeflectChance = clamp(100 - round(chanceToNotDeflect), 0%, 95%)`（面对 2,000 命中 Boss 约需 28,800 偏转值满 95% 上限，等效平均承伤乘数 `1 - 0.40 × DeflectChance`）。

### 4.3 混沌击中 2× 伤 ES 与核心基石重算规则
- **有效承伤池 (`EffPool`)**：
  - 常规 / 物理 / 元素击中：`EffPool = Life + ES + (Mana if 心灵升华 MoM else 0)`
  - **混沌击中（PoE2 铁律！）**：因为混沌击中对 ES 造成 **2× 双倍伤害**，护盾等效抗混承伤折半：
    `EffChaosPool = Life + (ES / 2) + (Mana if MoM else 0)`
    `ChaosMaxHit = ∞ (若点出异灵之体 CI) else EffChaosPool / (1 - EffChaosRes / 100)`
- **核心基石自动重算清单**：
  1. **异灵之体 (`Chaos Inoculation / CI`)**：`Life = 1`，`ChaosRes = 100%`（同时免疫混沌击中、中毒与流血）；
  2. **心灵升华 (`Mind Over Matter / MoM`)**：100% 伤害先扣魔力，魔力全额计入 `EffPool`；
  3. **异能魔力 (`Eldritch Battery / EB`)**：全部 `ES` 转化为 `Mana`（`Mana += ES; ES = 0`）；
  4. **钢铁反射 (`Iron Reflexes / IR`)**：全部基础与局部闪避转为护甲，且同时吃护甲%与闪避%提高；
  5. **祭血术 (`Blood Magic`)**：`Mana = 0`，技能改耗生命；
  6. **苦痛灵曲 (`Pain Attunement`，1.0.0 重做)**：不再给低血法术 1.30× 暴伤！改为 **低血时被敌人击中后，造成的伤害总增 `20%`（持续 8 秒）**，代价是击中你的伤害暴击伤害加成总增 50%；
  7. **坚毅之心 (`Resolute Technique`)**：无法暴击（`Crit = 0%`），攻击必中；
  8. **灵龟护符 (`Turtle Charm`，战争使者升华)**：最大格挡上限由 `50%` 抬升至 **`75%`**；
  9. **拥抱黑夜 (`Embrace the Night`，1.0.0 新增暗影基石)**：`Spirit = 0`，获得 **`夜卫 Nightguard = 100 + 10 × Level`**，受伤时优先保留夜卫（持续 5 秒）后再扣生命/ES；
  10. **凋零衰解 (`Withering Disintegration`，1.0.0 新增基石)**：将 1.0 死亡凋零（原 DoT 易伤 +5%/层）转为 **提高目标受到的混沌击中伤害 +5%/层**，代价是**无法造成持续伤害 (DoT = 0)**；
  11. **秘能箭术 (`Arcane Archery`，1.0.0 新增基石)**：持弓时可同时装备副手法杖，但从该法杖获得的加成降低 50%。

### 4.5 PoE2 1.0.0 & PoB2 `v0.25.0` 异常 DoT 与偷取精确常数 (`src/Data/Misc.lua`)
- **流血 (`Bleed`)**：基础 **`30%/秒`**（`BleedingHitDamagePercentPerMinute = 1800`，1.0 翻倍），对怪物基础持续 **`8 秒`**（玩家 5 秒）。
- **中毒 (`Poison`)**：基础 **`20%/秒`**（`1200%/分`），基础持续 **`4 秒`**（1.0 翻倍）；新增不占常规层数上限的**腐化中毒**。
- **点燃 (`Ignite`)**：基础 **`20%/秒`**（`1200%/分`），基础持续 **`5 秒`**（原 4 秒）。
- **死亡凋零 (`Withered`)**：`+5%/层` **持续伤害 (DoT) 易伤**（上限 10 层 `+50%`），全面加成流血/中毒/点燃/混沌 DoT。
- **PoE2 真实偷取 (`Leech`，PoB2 PR `#2626`)**：基础持续 **`1 秒`**、**仅保留回复速率最高的单个活跃实例**、单次有效偷取伤害基数封顶 `EffectiveMaxDamageForLeech = 40,000`（彻底告别 PoE1 多实例叠加上限模型）。
- **起手打击 (`Opening Blows`)**：取代满血条件，阈值按目标稀有度分别为 **普通 65% / 魔法 80% / 稀有 90% / 传奇 95%** 生命。

### 4.4 综合有效生命 (EHP)
```text
PhysMaxHit = EffPool / max(0.10, 1 - PDR)
EleMaxHit  = EffPool / max(0.10, 1 - EffEleRes / 100)
AvgTaken   = (0.35 × (1 - PDR) + 0.65 × AvgEleTaken) × (1 - 0.40 × DeflectionChance)
AvoidMult  = min(4.5, 1 / ((1 - BlockChance) × (1 - EvadeChance × 0.65)))
EHP        = (EffPool / AvgTaken) × AvoidMult
```

---

## 五、AI 与玩家如何使用 `calculate_build_stats` 做 A/B 量化决策

每当遇到以下 4 类高频决策，**严禁拍脑袋口算**，必须调用 `calculate_build_stats` 进行 **基准 (A) vs 方案 (B)** 双次对比：
1. **换装 / 做装边际收益对比**：例如对比 1.0 法杖「前缀 `所有闪电法术技能等级 +4` + `法术伤害总增 23%`」vs 另一套词缀方案，把两组词缀分别传入 `extra_stat_lines`（还可传 `combat_config` 模拟 1.0 死亡凋零/暴击弱点/完全破甲/曝露/必爆）即可秒出精确 DPS 百分比差距。
2. **天赋路线性价比（每点天赋收益 %/pt）**：对比点 5 点拿大点 A 还是拿大点 B，同时看 `total_dps` 增幅与 `ehp / phys_max_hit` 增幅，用 `(Δ% / 消耗点数)` 给出无可辩驳的排序。
3. **防御转型安全校验（开不开 CI / MoM / EB）**：把 `异灵之体` 或 `心灵升华` 节点 ID 传入 `main_node_ids`，立刻对比开启前后 `life / energy_shield / ehp / phys_max_hit / chaos_max_hit` 是否真的变肉还是反而暴毙。
4. **进异界体检**：自动按 `-60%` 异界惩罚输出 `fire_res / cold_res / light_res / chaos_res` 实际缺口，直接给出补抗优先级。
