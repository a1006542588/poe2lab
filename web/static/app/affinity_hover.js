/* 流放实验室 · PoE2 1.0 苍白王谕（玉珀 / Pale Sovereign's Demand）97 条亲和词缀悬停卡片 & 离线词典 */
(function (global) {
  "use strict";
  if (global.PoE2Affinity) return;

  // Compact tuples: [en, cn, tier, tag, stat_id, steps[]]
  const RAW = [["Lesser Molten Affinity","低阶熔火亲和","lesser","火焰","explicit.stat_1867001943|1",["火焰伤害提高 10%","火焰抗性 +12%","+1% 火焰抗性上限"]],["Lesser Glacial Affinity","低阶冰川亲和","lesser","冰霜","explicit.stat_1867001943|2",["冰霜伤害提高 10%","冰霜抗性 +12%","+1% 冰霜抗性上限"]],["Lesser Fulmination Affinity","低阶雷鸣亲和","lesser","闪电","explicit.stat_1867001943|3",["闪电伤害提高 10%","闪电抗性 +12%","+1%闪电抗性上限"]],["Lesser Entropy Affinity","低阶熵增亲和","lesser","混沌","explicit.stat_1867001943|4",["混沌抗性 +11%","+1% 混沌抗性上限","受到击中物理伤害的 5% 转化为混沌伤害"]],["Lesser Impact Affinity","低阶冲击亲和","lesser","物理","explicit.stat_1867001943|5",["物理伤害提高 12%","晕眩积蓄值提高 20%","起手打击会碾压目标"]],["Lesser Leadership Affinity","低阶统御亲和","lesser","召唤生物","explicit.stat_1867001943|6",["召唤生物有 +12% 元素抗性","召唤生物的伤害提高 12%","召唤生物的复活速度加快 8%"]],["Lesser Vitae Affinity","低阶生机亲和","lesser","生命","explicit.stat_1867001943|7",["+30 生命上限","将所受伤害的8%吸纳为生命","生命每秒再生 0.2%"]],["Lesser Anima Affinity","低阶灵魄亲和","lesser","魔力","explicit.stat_1867001943|8",["+30 魔力上限","将所受伤害的8%吸纳为魔力","魔力再生率提高 20%"]],["Lesser Resilience Affinity","低阶坚韧亲和","lesser","护甲","explicit.stat_1867001943|9",["护甲提高 12%","+100 护甲","阻挡的物理伤害的 2% 吸纳为生命"]],["Lesser Elusion Affinity","低阶闪避亲和","lesser","闪避","explicit.stat_1867001943|10",["闪避值提高 12%","+100 点闪避值","获得相当于闪避值 12% 的偏转值"]],["Lesser Aegis Affinity","低阶护盾亲和","lesser","能量护盾","explicit.stat_1867001943|11",["能量护盾上限提高 12%","+50 能量护盾上限","能量护盾充能时间提前 8%"]],["Lesser Menace Affinity","低阶威慑亲和","lesser","暴击","explicit.stat_1867001943|12",["暴击伤害加成提高 10%","对你的击中的暴击伤害加成降低 15%","暴击率提高 8%"]],["Lesser Agility Affinity","低阶灵巧亲和","lesser","速度","explicit.stat_1867001943|13",["技能速度提高 4%","移动速度提高 2%","冷却回复速度提高 8%"]],["Lesser Influence Affinity","低阶影响亲和","lesser","光环","explicit.stat_1867001943|14",["在场范围提高 12%","光环技能的保留效能提高 4%","光环技能的强度提高 8%"]],["Lesser Assault Affinity","低阶强袭亲和","lesser","攻击","explicit.stat_1867001943|15",["攻击伤害提高 8%","攻击速度提高 2%","攻击的消耗效能提高 8%"]],["Lesser Arcana Affinity","低阶秘法亲和","lesser","施法","explicit.stat_1867001943|16",["施法速度提高 2%","法术伤害提高 8%","法术的消耗效能提高 8%"]],["Lesser Defiance Affinity","低阶抗争亲和","lesser","抗性","explicit.stat_1867001943|17",["所有元素抗性 +8%","元素异常状态阈值提高 14%","混沌抗性 +11%"]],["Lesser Wasting Affinity","低阶耗散亲和","lesser","异常状态","explicit.stat_1867001943|18",["敌人受到伤害性异常状态的持续时间延长 12%","造成异常状态的几率提高 8%","伤害型异常状态生效速度加快 6%"]],["Lesser Bewitchment Affinity","低阶蛊惑亲和","lesser","诅咒","explicit.stat_1867001943|19",["你受到的诅咒效果降低 25%","诅咒激活速度加快 8%","诅咒的效果范围提高 10%"]],["Moderate Molten Affinity","中阶熔火亲和","moderate","火焰","explicit.stat_3850797892|1",["+1% 火焰抗性上限","你受到的点燃强度降低 20%","火焰技能的攻击和施法速度提高 5%","火焰伤害提高 12%","将避免的火焰伤害的 1% 吸纳为生命"]],["Moderate Scorching Affinity","中阶酷热亲和","moderate","火焰","explicit.stat_3850797892|2",["+1% 火焰抗性上限","你受到的点燃强度降低 20%","你造成的点燃的伤害生效速度加快 12%","敌人被点燃的持续时间延长 12%","被你点燃的敌人 -5% 火焰抗性"]],["Moderate Infernal Affinity","中阶狱炎亲和","moderate","火焰","explicit.stat_3850797892|3",["+1% 火焰抗性上限","你受到的点燃强度降低 20%","元素灌注持续时间延长 20%","火焰伤害提高 12%","火焰灌注上限 +1"]],["Moderate Glacial Affinity","中阶冰川亲和","moderate","冰霜","explicit.stat_3850797892|4",["+1% 冰霜抗性上限","你被冻结的持续时间缩短 20%","冻结积蓄值提高 20%","敌人被冻结的持续时间延长 12%","若过去 8 秒内你冻结过目标，每秒回复 1% 魔力上限"]],["Moderate Arctic Affinity","中阶极地亲和","moderate","冰霜","explicit.stat_3850797892|5",["+1% 冰霜抗性上限","你受到的冰缓效果降低 20%","敌人被冰缓的持续时间延长 20%","你造成的冰缓强度提高 30%","敌人每受一秒你造成的冰缓影响，其受到的伤害永久提高 2%，上限为 10%"]],["Moderate Gelid Affinity","中阶冰寒亲和","moderate","冰霜","explicit.stat_3850797892|6",["+1% 冰霜抗性上限","你被冻结的持续时间缩短 20%","元素灌注持续时间延长 20%","冰霜伤害提高 12%","冰霜灌注上限 +1"]],["Moderate Fulmination Affinity","中阶雷鸣亲和","moderate","闪电","explicit.stat_3850797892|7",["+1%闪电抗性上限","你受到的感电效果降低 20%","闪电技能的攻击和施法速度提高 5%","闪电伤害提高 12%","近期每受到过 50 点击中闪电伤害，闪避值 +5"]],["Moderate Static Affinity","中阶静电亲和","moderate","闪电","explicit.stat_3850797892|8",["+1%闪电抗性上限","你受到的感电效果降低 20%","感电几率提高 20%","你造成的感电强度提高 20%","被你感电的敌人被致盲 4 秒"]],["Moderate Charged Affinity","中阶充能亲和","moderate","闪电","explicit.stat_3850797892|9",["+1%闪电抗性上限","你受到的感电效果降低 20%","元素灌注持续时间延长 20%","闪电伤害提高 12%","闪电灌注上限 +1"]],["Moderate Entropy Affinity","中阶熵增亲和","moderate","混沌","explicit.stat_3850797892|10",["+1% 混沌抗性上限","混沌抗性 +13%","施加的腐蚀提高 23%","死亡凋零强度提高 11%","你施加的死亡凋零具有无限持续时间"]],["Moderate Viscera Affinity","中阶脏腑亲和","moderate","物理","explicit.stat_3850797892|11",["攻击击中流血的敌人有 25% 的几率造成瘫痪","物理伤害提高 12%","你造成的流血强度提高 12%","你造成的流血伤害生效速度加快 12%","你对低血目标施加的流血为恶性"]],["Moderate Lancing Affinity","中阶突刺亲和","moderate","物理","explicit.stat_3850797892|12",["从目标身上提取穿刺时，使其瘫痪，持续  秒","物理伤害提高 12%","穿刺强度提高 12%","你可以对目标施加的穿刺上限 +3","有 50% 溢出几率额外提取一层穿刺"]],["Moderate Subdual Affinity","中阶压制亲和","moderate","物理","explicit.stat_3850797892|13",["敌人解除定身后受到 4 秒瘫痪","物理伤害提高 12%","定身积蓄值提高 33%","定身持续时间提高 12%","对被定身目标的暴击击中伤害为幸运"]],["Moderate Crushing Affinity","中阶碾压亲和","moderate","物理","explicit.stat_3850797892|14",["粉碎的护甲提高 30%","物理伤害提高 12%","晕眩积蓄值提高 30%","护甲完全破损效果提高 20%","重度晕眩一名敌人会粉碎 33% 的护甲"]],["Moderate Osteomancy Affinity","中阶白骨法术亲和","moderate","物理","explicit.stat_3850797892|15",["污染的强度提高 10%","物理伤害提高 12%","骸骨技能的伤害提高 12%","污染上限 +2","用骸骨技能击中稀有或传奇目标时，有 10% 的几率获得 1 层污染"]],["Moderate Root Affinity","中阶根须亲和","moderate","物理","explicit.stat_3850797892|16",["植物技能的效果持续时间延长 12%","物理伤害提高 12%","植物技能的伤害提高 12%","植物有 12% 的几率立即蔓生","植物技能的物理伤害会定身敌人"]],["Moderate Leadership Affinity","中阶统御亲和","moderate","召唤生物","explicit.stat_3850797892|17",["召唤生物的生命上限提高 12%","召唤生物有 15% 额外物理伤害减免","召唤生物每秒回复 0.1% 生命","召唤生物有 +11% 混沌抗性","召唤生物技能的保留效能提高 12%"]],["Moderate Horde Affinity","中阶部族亲和","moderate","召唤生物","explicit.stat_3850797892|18",["召唤生物持续时间延长 20%","召唤生物的移动速度提高 12%","临时召唤生物技能的召唤生物上限 +1","召唤生物的伤害提高 20%","临时召唤生物技能的召唤生物上限 +2"]],["Moderate Bond Affinity","中阶羁绊亲和","moderate","召唤生物","explicit.stat_3850797892|19",["伙伴的移动速度提高 5%","伙伴的所有元素抗性 +22%","伙伴的生命上限提高 30%","伙伴技能的保留效能提高 18%","你的伙伴复活时，在 4 秒内回复 15% 生命上限"]],["Moderate Adjuration Affinity","中阶号令亲和","moderate","召唤生物","explicit.stat_3850797892|20",["召唤生物使用命令技能造成的伤害提高 20%","每层傀儡大师的持续时间延长 20%","使用命令技能时，有 35% 的溢出几率获得一层傀儡大师","召唤生物使用命令技能造成的伤害提高 12%","+1 傀儡大师层数上限"]],["Moderate Vitae Affinity","中阶生机亲和","moderate","生命","explicit.stat_3850797892|21",["生命每秒再生 0.5%","生命上限提高 4%","将所受伤害的10%吸纳为生命","生命再生率提高 25%","你处于低血时，视作满血"]],["Moderate Thirst Affinity","中阶渴求亲和","moderate","生命","explicit.stat_3850797892|22",["药剂的生命回复提高 20%","生命上限提高 4%","获得的生命药剂充能提高 33%","生命再生率提高 25%","生命药剂每秒获得 1 次充能"]],["Moderate Hunger Affinity","中阶饥饿亲和","moderate","生命","explicit.stat_3850797892|23",["生命偷取量提高 33%","生命上限提高 4%","生命在击败敌人时恢复 2%","偷取生命时伤害提高 30%","生命偷取速度加快 12%"]],["Moderate Sanguimancy Affinity","中阶血咒亲和","moderate","生命","explicit.stat_3850797892|24",["法术魔力消耗的 25% 转化为生命消耗","生命上限提高 4%","将所受伤害的10%吸纳为生命","生命再生率提高 25%","生命消耗效能提高 20%"]],["Moderate Anima Affinity","中阶灵魄亲和","moderate","魔力","explicit.stat_3850797892|25",["魔力消耗效能提高 12%","魔力上限提高 4%","8% 的伤害优先从魔力扣除","魔力回复率提高 8%","你处于低魔时，视作满魔"]],["Moderate Welling Affinity","中阶涌流亲和","moderate","魔力","explicit.stat_3850797892|26",["药剂的魔力回复提高 20%","魔力上限提高 4%","获得的魔力药剂充能提高 33%","魔力再生率提高 30%","魔力药剂每秒获得 1 次充能"]],["Moderate Satiety Affinity","中阶饱足亲和","moderate","魔力","explicit.stat_3850797892|27",["魔力偷取量提高 33%","魔力上限提高 4%","魔力在击败敌人时恢复 2%","偷取魔力时伤害提高 30%","魔力偷取速度加快 12%"]],["Moderate Resilience Affinity","中阶坚韧亲和","moderate","护甲","explicit.stat_3850797892|28",["+12% 的护甲同样作用于元素伤害","护甲提高 16%","晕眩阈值提高 30%","装备身体护甲的护甲提高 30%","处于低血时，以 150% 的护甲进行防御"]],["Moderate Elusion Affinity","中阶闪避亲和","moderate","闪避","explicit.stat_3850797892|29",["获得相当于闪避值 16% 的偏转值","闪避值提高 16%","阻挡+1%受到的偏转击中伤害","来自你身体护甲的闪避值提高 30%","你偏转击中时，在 4 秒内将已装备物品总闪避值的 2% 回复为生命"]],["Moderate Aegis Affinity","中阶护盾亲和","moderate","能量护盾","explicit.stat_3850797892|30",["能量护盾充能时间提前 12%","能量护盾上限提高 16%","最大能量护盾的 20% 加入你的异常状态阈值","最大能量护盾的 20% 加入你的晕眩阈值","受到的物理伤害的 10% 被吸纳为能量护盾"]],["Moderate Initiative Affinity","中阶先机亲和","moderate","暴击","explicit.stat_3850797892|31",["起手重击的暴击伤害加成提高 15%","对你的击中的暴击伤害加成降低 20%","起手重击的暴击率提高 12%","暴击伤害加成提高 15%","起手打击的暴击率 +2%"]],["Moderate Marksman Affinity","中阶神射亲和","moderate","暴击","explicit.stat_3850797892|32",["你的印记技能效果提高 15%","对你的击中的暴击伤害加成降低 20%","暴击伤害加成提高 15%","对被标记的敌人造成的暴击率 +1%","你的标记目标受到的暴击伤害提高 7%"]],["Moderate Reaper Affinity","中阶收割亲和","moderate","暴击","explicit.stat_3850797892|33",["若你近期曾终结敌人，暴击伤害加成提高 15%","对你的击中的暴击伤害加成降低 20%","若你近期曾终结敌人，暴击率提高 15%","终结阈值提高 12%","每有 5% 的终结阈值提高，暴击伤害加成提高 1%"]],["Moderate Skulking Affinity","中阶匿踪亲和","moderate","暴击","explicit.stat_3850797892|34",["伏击技能的暴击伤害加成提高 15%","对你的击中的暴击伤害加成降低 20%","伏击技能的暴击率提高 15%","暴击伤害加成提高 12%","伏击技能的暴击率 +2%"]],["Moderate Agility Affinity","中阶灵巧亲和","moderate","速度","explicit.stat_3850797892|35",["移动速度提高 3%","你受到的增益消减速度加快 10%","开始冲刺时，随机移除一个异常状态","奔跑时移动速度提高 8%","若你近期被击中过，冲刺时无法被重度晕眩"]],["Moderate Tumble Affinity","中阶翻滚亲和","moderate","速度","explicit.stat_3850797892|36",["移动速度提高 3%","若你近期未闪避翻滚，闪避翻滚速度提高 12%","若你近期未闪避翻滚，则在闪避翻滚时随机移除一个异常状态","若你近期未进行闪避翻滚，闪避翻滚距离 +1 米","闪避翻滚时，你的速度不受减速影响"]],["Moderate Alacrity Affinity","中阶迅捷亲和","moderate","速度","explicit.stat_3850797892|37",["移动速度提高 3%","你受到的异常状态的减速强度提高 10%","冷却回复速度提高 10%","近期每使用一种拥有冷却的不同技能，冷却回复速度提高 5%","每有一种不同的技能处于冷却中，击中造成的伤害提高 10%"]],["Moderate Influence Affinity","中阶影响亲和","moderate","光环","explicit.stat_3850797892|38",["光环技能的保留效能提高 6%","光环技能的强度提高 12%","在场友军的混沌抗性 +11%","在场范围提高 16%","在场的友军的所有元素抗性 +12%"]],["Moderate Vigour Affinity","中阶活力亲和","moderate","光环","explicit.stat_3850797892|39",["光环技能的保留效能提高 6%","光环技能的强度提高 12%","在场有友军时，每秒再生 1% 生命上限","在场范围提高 16%","在场的友军每秒再生生命上限 1% 的生命"]],["Moderate Morale Affinity","中阶士气亲和","moderate","光环","explicit.stat_3850797892|40",["光环技能的保留效能提高 6%","光环技能的强度提高 12%","在场有友军时，魔力再生速度提高 50%","在场范围提高 16%","在场友军的魔力再生速度提高 50%"]],["Moderate Enhancement Affinity","中阶强化亲和","moderate","攻击","explicit.stat_3850797892|41",["攻击伤害提高 14%","+0.1 米近战打击范围","攻击速度提高 4%","+0.2 米近战打击范围","打击造成溅射伤害"]],["Moderate Bastion Affinity","中阶堡垒亲和","moderate","攻击","explicit.stat_3850797892|42",["格挡几率提高 15%","你的重度晕眩积蓄清空速度加快 25%","攻击速度提高 4%","+1% 格挡几率上限","若你近期使用格挡技能格挡过一次击中，攻击伤害提高 30%"]],["Moderate Berserk Affinity","中阶盛怒亲和","moderate","攻击","explicit.stat_3850797892|43",["被敌人击中时获得 5 点怒火","击中时获得 2 点怒火","击中获得怒火时，有 6% 的几率改为获得达到层数上限的怒火","+3 怒火上限","处于怒火上限时，技能速度提高 6%"]],["Moderate Flow Affinity","中阶流转亲和","moderate","攻击","explicit.stat_3850797892|44",["技能失去连击的速度提高 20%","击中时有 20% 的几率额外积累一次连击","攻击速度提高 4%","每消耗一个连击，技能伤害提高 4%","使用技能时每消耗一点连击，在 4 秒内回复 1% 生命上限"]],["Moderate Boast Affinity","中阶夸耀亲和","moderate","攻击","explicit.stat_3850797892|45",["强化攻击造成的伤害提高 20%","战吼计入的总威力值提高 12%","战吼额外被强化 1 次攻击","战吼技能的效果范围提高 20%","被强化攻击获得等同于 8% 伤害的额外物理伤害"]],["Moderate Monument Affinity","中阶丰碑亲和","moderate","攻击","explicit.stat_3850797892|46",["攻击的消耗效能提高 12%","图腾所使用攻击的攻击速度提高 6%","当你有图腾存在时，攻击速度提高 6%","当你有图腾存在时，攻击伤害提高 12%","+1 使用攻击的召唤图腾数量上限"]],["Moderate Siege Affinity","中阶攻城亲和","moderate","施法","explicit.stat_3850797892|47",["法术技能的效果区域提高 12%","施法速度提高 4%","范围技能击中时，有 20% 的几率击退敌人","法术范围伤害提高 12%","若你近期未施放过法术，法术的效果区域提高 30%"]],["Moderate Slinger Affinity","中阶投射亲和","moderate","施法","explicit.stat_3850797892|48",["法术技能的投射物速度提高 15%","施法速度提高 4%","法术技能有 15% 的几率发射 2 个额外投射物","法术伤害提高 12%","法术的投射物会额外连锁 1 次"]],["Moderate Idolatry Affinity","中阶偶像崇拜亲和","moderate","施法","explicit.stat_3850797892|49",["法术的消耗效能提高 12%","图腾所使用法术的施法速度提高 6%","当你有图腾存在时，施法速度提高 6%","当你有图腾存在时，法术伤害提高 12%","+1 施放法术的召唤图腾数量上限"]],["Moderate Principle Affinity","中阶信条亲和","moderate","施法","explicit.stat_3850797892|50",["非凡技能获得的能量提高 12%","祈求法术的暴击伤害加成提高 12%","祈唤法术有 20% 的几率消耗一半能量","祈唤法术伤害提高 12%","祈唤技能的能量上限提高 20%"]],["Moderate Dispersion Affinity","中阶弥散亲和","moderate","抗性","explicit.stat_3850797892|51",["火焰抗性 +15%","+1% 火焰抗性上限","你受到的点燃强度降低 30%","元素异常状态阈值提高 16%","受到的冰霜和闪电伤害的 5% 转化为火焰伤害"]],["Moderate Insulation Affinity","中阶隔绝亲和","moderate","抗性","explicit.stat_3850797892|52",["冰霜抗性 +15%","+1% 冰霜抗性上限","你受到的冰缓效果降低 30%","元素异常状态阈值提高 16%","受到的火焰和闪电伤害的 5% 转化为冰霜伤害"]],["Moderate Conduction Affinity","中阶传导亲和","moderate","抗性","explicit.stat_3850797892|53",["闪电抗性 +15%","+1%闪电抗性上限","你受到的感电效果降低 30%","元素异常状态阈值提高 16%","受到的火焰和冰霜伤害的 5% 转化为闪电伤害"]],["Moderate Order Affinity","中阶秩序亲和","moderate","抗性","explicit.stat_3850797892|54",["混沌抗性 +13%","+1% 混沌抗性上限","你受到的死亡凋零效果降低 30%","元素异常状态阈值提高 16%","受到混沌击中伤害的 5% 转化为一种随机元素伤害"]],["Moderate Virulence Affinity","中阶毒力亲和","moderate","异常状态","explicit.stat_3850797892|55",["击中时有 20% 的几率使目标中毒","中毒持续时间延长 12%","你造成的中毒强度提高 8%","你处于异常状态的时间降低12%","目标可以同时受到你造成的 +1 个中毒效果影响"]],["Moderate Anemia Affinity","中阶贫血亲和","moderate","异常状态","explicit.stat_3850797892|56",["你造成的流血伤害生效速度加快 8%","流血持续时间延长 12%","你造成的流血强度提高 8%","你处于异常状态的时间降低12%","攻击击中有 20% 的几率使目标身上的流血效果变为恶性"]],["Moderate Bewitchment Affinity","中阶蛊惑亲和","moderate","诅咒","explicit.stat_3850797892|57",["诅咒的魔力消耗效能提高 12%","诅咒技能的施法速度提高 12%","受到你诅咒的敌人所有抗性 -5%","诅咒强度提高 12%","你能施加一个额外诅咒"]],["Moderate Ruination Affinity","中阶毁灭亲和","moderate","诅咒","explicit.stat_3850797892|58",["诅咒激活速度加快 15%","诅咒技能的施法速度提高 12%","诅咒的持续时间总降 20%","诅咒强度提高 12%","若你近期施加过诅咒，每秒回复 1% 魔力上限"]],["Moderate Liturgy Affinity","中阶圣礼亲和","moderate","诅咒","explicit.stat_3850797892|59",["诅咒的魔力消耗效能提高 12%","诅咒的效果范围提高 12%","诅咒技能的上限 +1","诅咒强度提高 12%","处于诅咒之地上时获得秘术增强"]],["Greater Molten Affinity","高阶熔火亲和","greater","火焰","explicit.stat_2541588780|1",["火焰抗性 +20%","你受到的点燃强度降低 33%","+1% 火焰抗性上限","获得等同于10%伤害的额外火焰伤害","被辅助技能的击中无视敌人的火焰抗性","火焰技能击中敌人时，施加灰烬缠身，持续 4 秒","所有火焰技能等级 +1"]],["Greater Glacial Affinity","高阶冰川亲和","greater","冰霜","explicit.stat_2541588780|2",["冰霜抗性 +20%","你被冻结的持续时间缩短 33%","+1% 冰霜抗性上限","获得等同于10%伤害的额外冰霜伤害","击中无视敌人的冰霜抗性","被你冻结的敌人受到的伤害提高 12%","所有冰霜技能等级 +1"]],["Greater Fulmination Affinity","高阶雷鸣亲和","greater","闪电","explicit.stat_2541588780|3",["闪电抗性 +20%","你受到的感电效果降低 33%","+1%闪电抗性上限","获得等同于10%伤害的额外闪电伤害","击中无视敌人的闪电抗性","对被触电的目标造成的闪电伤害为幸运","所有闪电技能等级 +1"]],["Greater Entropy Affinity","高阶熵增亲和","greater","混沌","explicit.stat_2541588780|4",["死亡凋零强度提高 11%","混沌抗性 +17%","+1% 混沌抗性上限","获得等同于11%伤害的额外混沌伤害","施加的腐蚀提高 37%","你在场范围内敌人的混沌抗性为 0","所有混沌技能等级 +1"]],["Greater Impact Affinity","高阶冲击亲和","greater","物理","explicit.stat_2541588780|5",["受到流血的持续时间延长 50%","晕眩积蓄值提高 40%","物理伤害提高 20%","获得等同于10%伤害的额外物理伤害","击中有 20% 的几率忽略敌方怪物的物理伤害减免","晕眩阈值提高 30%","所有物理技能等级 +1"]],["Greater Leadership Affinity","高阶统御亲和","greater","召唤生物","explicit.stat_2541588780|6",["召唤生物有 +20% 元素抗性","召唤生物的生命上限提高 16%","召唤生物的伤害提高 18%","召唤生物的复活速度加快 12%","召唤生物在生命降至 0 后的 4 秒内不会死亡","召唤生物技能的保留效能提高 6%","你的召唤生物为庞然大物"]],["Greater Vitae Affinity","高阶生机亲和","greater","生命","explicit.stat_2541588780|7",["+60 生命上限","将所受伤害的12%吸纳为生命","生命每秒再生 1%","每失去 5% 未保留生命，生命回复速度提高 3%","生命上限提高 6%","当你消灭敌人时有 2% 的几率恢复全部生命","进入低血时，回复最大生命值的 100%，每 30 秒最多触发一次"]],["Greater Anima Affinity","高阶灵魄亲和","greater","魔力","explicit.stat_2541588780|8",["+60 魔力上限","将所受伤害的20%吸纳为魔力","12% 的伤害优先从魔力扣除","每损失 10% 魔力，魔力再生速度提高 3%","魔力上限提高 6%","魔力回复率提高 20%","总共消耗魔力上限 100% 的魔力后，获得秘术增强，持续 8 秒"]],["Greater Resilience Affinity","高阶坚韧亲和","greater","护甲","explicit.stat_2541588780|9",["+20% 的护甲同样作用于混沌伤害","+200 护甲","无视护甲所带来的移动速度降低效果","+300 晕眩阈值","你每有一种元素抗性低于 50%，护甲的 20% 也作用于元素伤害","装备身体护甲的护甲提高 50%","每 8 秒，获得等同于你已装备物品总护甲 6% 的防卫，持续 8 秒"]],["Greater Elusion Affinity","高阶闪避亲和","greater","闪避","explicit.stat_2541588780|10",["致盲效果提高 30%","+200 点闪避值","偏转值提高 10%","阻挡+2%受到的偏转击中伤害","若所有已装备护甲物品都提供闪避值，移动速度提高 5%","来自你身体护甲的闪避值提高 50%","若近期曾偏转过一次击中，闪避值 +400"]],["Greater Aegis Affinity","高阶护盾亲和","greater","能量护盾","explicit.stat_2541588780|11",["将所受元素伤害的 15% 吸纳为能量护盾","+100 能量护盾上限","能量护盾充能率提高 20%","能量护盾充能时间提前 16%","若所有已装备护甲物品都提供能量护盾，能量护盾充能延迟 -0.3 秒","装备身体护甲的能量护盾提高 70%","每损失 5% 能量护盾，能量护盾充能率提高 3%"]],["Greater Menace Affinity","高阶威慑亲和","greater","暴击","explicit.stat_2541588780|12",["对你的击中的暴击伤害加成降低 25%","暴击率提高 12%","命中值提高 20%","暴击伤害加成提高 12%","每有 333 点命中值，暴击伤害加成提高 1%","暴击几率 +2%","暴击具有终结效果"]],["Greater Agility Affinity","高阶灵巧亲和","greater","速度","explicit.stat_2541588780|13",["你受到的异常状态的减速强度提高 15%","你身上的减益消失速度加快 20%","移动速度提高 4%","你受到的增益消减速度加快 20%","无视护甲所带来的移动速度降低效果","技能速度提高 6%","停止冲刺时，若此前已持续冲刺至少 4 秒，则获得持续 4 秒的猛攻"]],["Greater Influence Affinity","高阶影响亲和","greater","光环","explicit.stat_2541588780|14",["在场友军身上的异常状态持续时间降低 50%","在场范围提高 20%","在场友军的晕眩和异常状态阈值提高 50%","光环技能的保留效能提高 8%","在场友军的元素抗性上限 +2%","光环技能的强度提高 16%","+1 所有光环技能等级"]],["Greater Assault Affinity","高阶强袭亲和","greater","攻击","explicit.stat_2541588780|15",["攻击伤害提高 16%","攻击的消耗效能提高 16%","命中值提高 20%","攻击技能的效果区域提高 12%","近期每使用一次攻击，攻击速度提高 1%，上限为 12%","攻击时无法被轻度晕眩","所有攻击技能等级 +1"]],["Greater Arcana Affinity","高阶秘法亲和","greater","施法","explicit.stat_2541588780|16",["法术伤害提高 16%","法术的消耗效能提高 16%","施法速度提高 8%","技能效果持续时间延长 16%","过去 8 秒内每施放一个不同的法术，施法速度提高 4%","每 7 秒你施放的下一个法术可忽略初始消耗","所有法术技能等级 +1"]],["Greater Defiance Affinity","高阶抗争亲和","greater","抗性","explicit.stat_2541588780|17",["所有元素抗性 +12%","元素异常状态阈值提高 20%","+1% 全部抗性上限","你处于异常状态的时间降低30%","你的元素抗性无法被诅咒降低","元素抗性提高 33%","受到击中物理伤害的 5% 转化为随机元素伤害"]],["Greater Wasting Affinity","高阶耗散亲和","greater","异常状态","explicit.stat_2541588780|18",["你处于异常状态的时间降低18%","伤害型异常状态生效速度加快 10%","敌人受到伤害性异常状态的持续时间延长 12%","对稀有或传奇敌人造成异常状态的几率提高 20%","你以起手打击施加的伤害性异常状态的强度提高 33%","进入低血时，移除所有伤害性异常状态","你对低血目标施加的伤害性异常状态的强度提高 33%"]],["Greater Bewitchment Affinity","高阶蛊惑亲和","greater","诅咒","explicit.stat_2541588780|19",["诅咒的魔力消耗效能提高 15%","你受到的诅咒效果降低 35%","诅咒强度提高 12%","你诅咒的敌人被击败时，其灵柩会被摧毁","诅咒的效果范围提高 18%","处于低魔时，诅咒没有激活延迟","所有诅咒技能等级 +1"]]];

  const ENTRIES = RAW.map(([en, cn, tier, tag, stat_id, steps]) => ({
    en,
    cn,
    tier,
    tag,
    stat_id,
    steps,
    _hay: ("获得 " + cn + " grants " + en + " " + tag + " " + steps.join(" ")).toLowerCase(),
  }));

  const BY_EN = new Map();
  const BY_STAT_ID = new Map();
  const LOOKUP = new Map();

  function cleanKey(s) {
    return String(s || "").toLowerCase().replace(/[\s\u200b-\u200d\ufeff]+/g, "");
  }

  for (const e of ENTRIES) {
    BY_EN.set(e.en.toLowerCase(), e);
    if (e.stat_id) BY_STAT_ID.set(e.stat_id, e);
    LOOKUP.set(cleanKey(e.en), e);
    LOOKUP.set(cleanKey(e.cn), e);
  }

  // Sort longer keys first so regex always prefers exact match
  const ALL_KEYS = Array.from(LOOKUP.keys()).sort((a, b) => b.length - a.length);
  const ESC_RE = /[.*+?^${}()|[\]\\]/g;
  const PATTERN = new RegExp(ALL_KEYS.map((k) => k.replace(ESC_RE, "\\$&")).join("|"), "g");

  function esc(s) {
    return String(s ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function findByStatId(sid) {
    return sid ? (BY_STAT_ID.get(String(sid).trim()) || null) : null;
  }

  function findInText(text) {
    if (!text) return null;
    const c = cleanKey(text);
    if (!c) return null;
    PATTERN.lastIndex = 0;
    const m = PATTERN.exec(c);
    return m ? (LOOKUP.get(m[0]) || null) : null;
  }

  function tierLabel(tier) {
    if (tier === "lesser") return "低阶";
    if (tier === "moderate") return "中阶";
    if (tier === "greater") return "高阶";
    return "";
  }

  function ensureStyles() {
    if (document.getElementById("poe2-affinity-styles")) return;
    const st = document.createElement("style");
    st.id = "poe2-affinity-styles";
    st.textContent = `
      .aff-hover-tip {
        position: fixed;
        inset: auto;
        margin: 0;
        padding: 0;
        border: none;
        background: transparent;
        pointer-events: none;
        z-index: 2147483646;
        width: min(392px, calc(100vw - 20px));
        overflow: visible;
      }
      .aff-hover-tip::backdrop { background: transparent; pointer-events: none; }
      .aff-card {
        color: #EFE8D8;
        background: linear-gradient(180deg, #171D24 0%, #11161C 100%);
        border: 1px solid rgba(216, 168, 90, 0.72);
        border-radius: 10px;
        box-shadow: 0 14px 40px rgba(0, 0, 0, 0.82), 0 0 0 1px rgba(216, 168, 90, 0.16) inset;
        font-family: "Microsoft YaHei", "PingFang SC", "Segoe UI", system-ui, sans-serif;
        font-size: 13px;
        line-height: 1.5;
        text-align: left;
        overflow: hidden;
      }
      .aff-card-head {
        display: flex;
        align-items: flex-start;
        justify-content: space-between;
        gap: 10px;
        padding: 11px 14px 10px;
        background: linear-gradient(180deg, #212A32 0%, #1B232A 100%);
        border-bottom: 1px solid rgba(216, 168, 90, 0.28);
      }
      .aff-card-titles { min-width: 0; }
      .aff-card-cn {
        font-size: 15.5px;
        font-weight: 800;
        color: #F4D28E;
        letter-spacing: 0.3px;
        line-height: 1.3;
      }
      .aff-card-en {
        font-size: 12px;
        color: #B6C2C9;
        font-family: Georgia, "Times New Roman", serif;
        margin-top: 2px;
      }
      .aff-card-right {
        display: flex;
        align-items: center;
        gap: 6px;
        flex: none;
      }
      .aff-tag-pill {
        padding: 2px 9px;
        border-radius: 999px;
        font-size: 12px;
        font-weight: 700;
        color: #8CECE4;
        background: rgba(92, 199, 191, 0.14);
        border: 1px solid rgba(92, 199, 191, 0.45);
        white-space: nowrap;
      }
      .aff-tier-pill {
        padding: 1px 6px;
        border-radius: 4px;
        font-size: 10.5px;
        font-weight: 700;
        border: 1px solid rgba(216, 168, 90, 0.35);
        color: #D8B878;
        background: rgba(216, 168, 90, 0.1);
      }
      .aff-tier-pill.t-greater { color: #FFB98A; border-color: rgba(242, 140, 74, 0.55); background: rgba(242, 140, 74, 0.14); }
      .aff-tier-pill.t-moderate { color: #C5A8FF; border-color: rgba(164, 128, 255, 0.48); background: rgba(164, 128, 255, 0.12); }
      .aff-steps { padding: 4px 14px 2px; }
      .aff-step {
        display: flex;
        align-items: flex-start;
        gap: 10px;
        padding: 6.5px 0;
        border-bottom: 1px solid rgba(255, 255, 255, 0.065);
        color: #ECE7DC;
        font-size: 13px;
      }
      .aff-step:last-child { border-bottom: none; }
      .aff-step-num {
        flex: none;
        width: 21px;
        height: 21px;
        border-radius: 50%;
        background: rgba(216, 168, 90, 0.22);
        border: 1px solid rgba(240, 202, 137, 0.48);
        color: #F4D28E;
        font-family: Georgia, "Consolas", serif;
        font-size: 12px;
        font-weight: 800;
        display: inline-flex;
        align-items: center;
        justify-content: center;
        margin-top: 1px;
      }
      .aff-card-foot {
        padding: 8px 14px 10px;
        background: rgba(8, 11, 15, 0.55);
        border-top: 1px solid rgba(255, 255, 255, 0.06);
        color: #9FB1B9;
        font-size: 11.5px;
        line-height: 1.45;
      }
      .aff-card-foot strong { color: #8CECE4; font-weight: 700; }
      /* Subtle hover affordance badge on affinity mod lines */
      .aff-hint-chip {
        display: inline-flex;
        align-items: center;
        gap: 3px;
        margin-left: 6px;
        padding: 0 6px;
        border-radius: 4px;
        font-size: 10.5px;
        font-weight: 700;
        color: #8CECE4;
        background: rgba(92, 199, 191, 0.13);
        border: 1px solid rgba(92, 199, 191, 0.36);
        vertical-align: middle;
        white-space: nowrap;
      }
      .has-affinity { cursor: help; }
      .has-affinity .mkt-mod-cn,
      .has-affinity .mod-txt {
        text-decoration: underline dotted rgba(140, 236, 228, 0.55);
        text-underline-offset: 3px;
      }
      /* Compact inline affinity breakdown inside Ctrl+D seller listing hovercards */
      .aff-inline-box {
        margin: 4px 0 6px 4px;
        padding: 6px 9px;
        border-radius: 7px;
        background: rgba(20, 28, 35, 0.88);
        border: 1px solid rgba(92, 199, 191, 0.34);
        border-left: 3px solid #5CC7BF;
      }
      .aff-inline-head {
        display: flex;
        align-items: center;
        justify-content: space-between;
        gap: 8px;
        font-size: 11px;
        color: #F4D28E;
        font-weight: 700;
        margin-bottom: 3px;
      }
      .aff-inline-tag {
        color: #8CECE4;
        font-weight: 700;
        font-size: 10.5px;
      }
      .aff-inline-steps {
        display: flex;
        flex-direction: column;
        gap: 2px;
      }
      .aff-inline-step {
        display: flex;
        align-items: baseline;
        gap: 6px;
        font-size: 11px;
        line-height: 1.38;
        color: #DCD6C8;
      }
      .aff-inline-idx {
        flex: none;
        width: 15px;
        height: 15px;
        border-radius: 50%;
        background: rgba(216, 168, 90, 0.22);
        color: #F4D28E;
        font-size: 10px;
        font-weight: 800;
        display: inline-flex;
        align-items: center;
        justify-content: center;
      }
      /* Built-in 97-Affinity Dictionary Modal */
      .aff-dict-backdrop {
        position: fixed;
        inset: 0;
        z-index: 2147483640;
        background: rgba(6, 8, 12, 0.78);
        backdrop-filter: blur(4px);
        display: flex;
        align-items: center;
        justify-content: center;
        padding: 18px;
      }
      .aff-dict-backdrop[hidden] { display: none !important; }
      .aff-dict-modal {
        width: min(920px, calc(100vw - 32px));
        height: min(680px, calc(100vh - 36px));
        display: flex;
        flex-direction: column;
        background: #12161D;
        border: 1px solid rgba(216, 168, 90, 0.55);
        border-radius: 14px;
        box-shadow: 0 24px 70px rgba(0, 0, 0, 0.85);
        overflow: hidden;
        color: #EFE8D8;
        font-family: "Microsoft YaHei", "PingFang SC", "Segoe UI", sans-serif;
      }
      .aff-dict-top {
        display: flex;
        align-items: center;
        justify-content: space-between;
        gap: 12px;
        padding: 14px 18px;
        background: linear-gradient(180deg, #1B212A 0%, #151A22 100%);
        border-bottom: 1px solid rgba(216, 168, 90, 0.28);
      }
      .aff-dict-title { font-size: 16px; font-weight: 800; color: #F4D28E; }
      .aff-dict-sub { font-size: 11.5px; color: #9FB1B9; margin-top: 2px; }
      .aff-dict-close {
        width: 30px; height: 30px; border-radius: 8px; border: 1px solid rgba(255,255,255,0.14);
        background: rgba(255,255,255,0.05); color: #DCD6C8; cursor: pointer; font-size: 15px;
      }
      .aff-dict-close:hover { background: rgba(214,69,80,0.28); border-color: rgba(214,69,80,0.6); color: #fff; }
      .aff-dict-controls {
        padding: 12px 18px 10px;
        background: #141921;
        border-bottom: 1px solid rgba(255,255,255,0.06);
        display: flex;
        flex-direction: column;
        gap: 8px;
      }
      .aff-dict-search-row { display: flex; gap: 8px; align-items: center; }
      .aff-dict-input {
        flex: 1;
        padding: 9px 12px;
        border-radius: 8px;
        border: 1px solid rgba(216, 168, 90, 0.42);
        background: #0D1117;
        color: #FFF4DC;
        font-size: 13.5px;
        outline: none;
      }
      .aff-dict-input:focus { border-color: #F2CE84; box-shadow: 0 0 0 2px rgba(216, 168, 90, 0.2); }
      .aff-dict-count { font-size: 12px; color: #9FB1B9; white-space: nowrap; }
      .aff-dict-filters { display: flex; flex-wrap: wrap; gap: 6px; align-items: center; }
      .aff-fbtn {
        padding: 3px 10px; border-radius: 999px; font-size: 11.5px; font-weight: 700;
        border: 1px solid rgba(255,255,255,0.13); background: rgba(255,255,255,0.04);
        color: #CFC9BC; cursor: pointer;
      }
      .aff-fbtn:hover { border-color: rgba(216,168,90,0.5); color: #F4D28E; }
      .aff-fbtn.active { background: rgba(216,168,90,0.22); border-color: #E2B665; color: #FFE6AC; }
      .aff-fbtn.tag-chip.active { background: rgba(92,199,191,0.2); border-color: #5CC7BF; color: #9CF6EE; }
      .aff-dict-grid {
        flex: 1;
        min-height: 0;
        overflow-y: auto;
        padding: 14px 18px 18px;
        display: grid;
        grid-template-columns: repeat(auto-fill, minmax(360px, 1fr));
        grid-auto-rows: max-content;
        gap: 12px;
        align-content: start;
        align-items: start;
      }
      .aff-dict-grid .aff-card { height: auto; overflow: visible; }
      .aff-dict-action-bar {
        display: flex;
        align-items: center;
        justify-content: space-between;
        gap: 8px;
        padding: 7px 14px 9px;
        background: rgba(8, 11, 15, 0.65);
        border-top: 1px solid rgba(255, 255, 255, 0.06);
      }
      .aff-dict-search-btn {
        padding: 4px 11px;
        border-radius: 6px;
        border: 1px solid rgba(216, 168, 90, 0.58);
        background: rgba(216, 168, 90, 0.16);
        color: #FFE4A6;
        font-size: 11.5px;
        font-weight: 700;
        cursor: pointer;
        white-space: nowrap;
      }
      .aff-dict-search-btn:hover { background: rgba(216, 168, 90, 0.32); color: #fff; }
    `;
    document.head.appendChild(st);
  }

  function renderCardHtml(entry, opts = {}) {
    if (!entry) return "";
    const showAction = Boolean(opts.showSearchBtn && entry.stat_id);
    const stepsHtml = entry.steps
      .map((s, i) => `<div class="aff-step"><span class="aff-step-num">${i + 1}</span><span>${esc(s)}</span></div>`)
      .join("");
    const footHtml = showAction
      ? `<div class="aff-dict-action-bar">
           <span style="font-size:11px;color:#9FB1B9">计件标签：<strong style="color:#8CECE4">「${esc(entry.tag)}」</strong>（同件仅计1次）</span>
           <button type="button" class="aff-dict-search-btn" data-aff-search-en="${esc(entry.en)}">⚖ 去市集搜此亲和</button>
         </div>`
      : `<div class="aff-card-foot">数字表示带有<strong>「${esc(entry.tag)}」</strong>词缀的已装备物品件数。同一件装备只计一次。</div>`;
    return `
      <div class="aff-card">
        <div class="aff-card-head">
          <div class="aff-card-titles">
            <div class="aff-card-cn">${esc(entry.cn)}</div>
            <div class="aff-card-en">${esc(entry.en)}</div>
          </div>
          <div class="aff-card-right">
            <span class="aff-tier-pill t-${esc(entry.tier)}">${esc(tierLabel(entry.tier))}</span>
            <span class="aff-tag-pill">${esc(entry.tag)}</span>
          </div>
        </div>
        <div class="aff-steps">${stepsHtml}</div>
        ${footHtml}
      </div>`;
  }

  function renderInlineBreakdownHtml(entry) {
    if (!entry) return "";
    const rows = entry.steps
      .map((s, i) => `<div class="aff-inline-step"><span class="aff-inline-idx">${i + 1}</span><span>${esc(s)}</span></div>`)
      .join("");
    return `
      <div class="aff-inline-box">
        <div class="aff-inline-head">
          <span>${esc(entry.cn)} · ${esc(entry.en)}</span>
          <span class="aff-inline-tag">标签：${esc(entry.tag)}</span>
        </div>
        <div class="aff-inline-steps">${rows}</div>
      </div>`;
  }

  function matchPointerEvent(e) {
    // Do not popup over our own dictionary modal cards
    if (e.target && e.target.closest && e.target.closest(".aff-dict-modal")) return null;
    // Fast path: explicit data attribute
    const tagged = e.target && e.target.closest && e.target.closest("[data-affinity-en]");
    if (tagged) {
      const hit = BY_EN.get(String(tagged.getAttribute("data-affinity-en") || "").toLowerCase());
      if (hit) return hit;
    }
    for (let el = e.target, depth = 0; el && depth < 7; el = el.parentElement, depth++) {
      if (el === document.body || el.childElementCount > 36) break;
      const t = (typeof el.value === "string" && el.value) ? el.value : el.textContent;
      if (!t) continue;
      if (t.length > 1400) break;
      const c = cleanKey(t);
      PATTERN.lastIndex = 0;
      const hits = c.match(PATTERN);
      if (!hits) continue;
      if (hits.length === 1 && t.length < 130 && el.getBoundingClientRect().height < 78) {
        return LOOKUP.get(hits[0]) || null;
      }
      // Multi-line block fallback via caretRangeFromPoint
      if (document.caretRangeFromPoint) {
        try {
          const pos = document.caretRangeFromPoint(e.clientX, e.clientY);
          const node = pos && pos.startContainer;
          if (node && node.nodeType === 3 && el.contains(node)) {
            const offsets = [];
            for (let i = 0; i < node.length; i++) if (cleanKey(node.data[i])) offsets.push(i);
            const nc = cleanKey(node.data);
            PATTERN.lastIndex = 0;
            let m;
            while ((m = PATTERN.exec(nc)) !== null) {
              const r = document.createRange();
              r.setStart(node, offsets[m.index]);
              r.setEnd(node, offsets[m.index + m[0].length - 1] + 1);
              const rects = Array.from(r.getClientRects());
              if (rects.some((b) => e.clientY >= b.top - 4 && e.clientY <= b.bottom + 4 && e.clientX >= b.left - 44 && e.clientX <= b.right + 12)) {
                return LOOKUP.get(m[0]) || null;
              }
            }
          }
        } catch {}
      }
      break;
    }
    return null;
  }

  let _attached = false;
  let _tipEl = null;
  let _curEntry = null;
  let _raf = 0;
  let _blockedTarget = null;

  function hideTip() {
    if (_raf) { cancelAnimationFrame(_raf); _raf = 0; }
    if (_tipEl) {
      try {
        if (typeof _tipEl.hidePopover === "function" && _tipEl.matches(":popover-open")) {
          _tipEl.hidePopover();
        }
      } catch {}
      _tipEl.hidden = true;
    }
    _curEntry = null;
  }

  function showTipFor(entry, clientX, clientY) {
    ensureStyles();
    if (!_tipEl) {
      _tipEl = document.createElement("div");
      _tipEl.id = "poe2-affinity-hover-tip";
      _tipEl.className = "aff-hover-tip";
      _tipEl.setAttribute("popover", "manual");
      _tipEl.setAttribute("role", "tooltip");
      _tipEl.hidden = true;
      document.body.appendChild(_tipEl);
    }
    if (_curEntry !== entry) {
      _curEntry = entry;
      _tipEl.innerHTML = renderCardHtml(entry);
    }
    _tipEl.hidden = false;
    try {
      if (typeof _tipEl.showPopover === "function" && !_tipEl.matches(":popover-open")) {
        _tipEl.showPopover();
      }
    } catch {}
    const w = _tipEl.offsetWidth || 384;
    const h = _tipEl.offsetHeight || 220;
    const vw = window.innerWidth;
    const vh = window.innerHeight;
    let left = clientX + 18;
    if (left + w > vw - 10) left = Math.max(10, clientX - 18 - w);
    let top = clientY - 26;
    if (top + h > vh - 10) top = Math.max(10, vh - h - 10);
    if (top < 10) top = 10;
    _tipEl.style.left = Math.round(left) + "px";
    _tipEl.style.top = Math.round(top) + "px";
  }

  function attachAutoHover() {
    ensureStyles();
    if (_attached) return;
    _attached = true;
    document.addEventListener("pointermove", (e) => {
      if (_raf) cancelAnimationFrame(_raf);
      _raf = requestAnimationFrame(() => {
        _raf = 0;
        if (_blockedTarget && _blockedTarget === e.target) return;
        _blockedTarget = null;
        const entry = matchPointerEvent(e);
        if (!entry) { hideTip(); return; }
        showTipFor(entry, e.clientX, e.clientY);
      });
    }, true);
    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape" && _curEntry) {
        const hovered = document.querySelectorAll(":hover");
        _blockedTarget = hovered.length ? hovered[hovered.length - 1] : null;
        hideTip();
      }
    }, true);
    document.addEventListener("pointerout", (e) => {
      if (!e.relatedTarget) hideTip();
    }, true);
    window.addEventListener("blur", hideTip);
    window.addEventListener("scroll", hideTip, true);
  }

  // Built-in searchable 97-Affinity Dictionary Modal
  let _dictBackdrop = null;
  let _dictCallback = null;
  let _dictTier = "all";
  let _dictTag = "";

  const QUICK_TAGS = ["火焰", "冰霜", "闪电", "混沌", "物理", "生命", "魔力", "护甲", "闪避", "能量护盾", "暴击", "速度", "抗性", "光环", "攻击", "施法", "召唤生物"];

  function renderDictList() {
    if (!_dictBackdrop) return;
    const q = (_dictBackdrop.querySelector(".aff-dict-input")?.value || "").trim().toLowerCase();
    const words = q ? q.split(/\s+/).filter(Boolean) : [];
    const filtered = ENTRIES.filter((e) => {
      if (_dictTier !== "all" && e.tier !== _dictTier) return false;
      if (_dictTag && e.tag !== _dictTag) return false;
      if (words.length && !words.every((w) => e._hay.includes(w))) return false;
      return true;
    });
    const cntEl = _dictBackdrop.querySelector(".aff-dict-count");
    if (cntEl) cntEl.textContent = `共 ${filtered.length} / ${ENTRIES.length} 条`;
    const grid = _dictBackdrop.querySelector(".aff-dict-grid");
    if (!grid) return;
    if (!filtered.length) {
      grid.innerHTML = `<div style="grid-column:1/-1;text-align:center;padding:42px 16px;color:#9FB1B9">没有匹配的亲和词缀，试试换个关键词或清空标签筛选</div>`;
      return;
    }
    grid.innerHTML = filtered.map((e) => renderCardHtml(e, { showSearchBtn: Boolean(_dictCallback) })).join("");
  }

  function closeDictionaryModal() {
    if (_dictBackdrop) _dictBackdrop.hidden = true;
  }

  function openDictionaryModal(opts = {}) {
    ensureStyles();
    hideTip();
    _dictCallback = typeof opts.onSearchMarket === "function" ? opts.onSearchMarket : null;
    if (!_dictBackdrop) {
      _dictBackdrop = document.createElement("div");
      _dictBackdrop.id = "poe2-affinity-dict-modal";
      _dictBackdrop.className = "aff-dict-backdrop";
      _dictBackdrop.hidden = true;
      _dictBackdrop.innerHTML = `
        <div class="aff-dict-modal" role="dialog" aria-modal="true" aria-label="苍白王谕亲和词典">
          <div class="aff-dict-top">
            <div>
              <div class="aff-dict-title">💎 苍白王谕（玉珀）· 亲和词典</div>
              <div class="aff-dict-sub">Pale Sovereign's Demand · PoE2 1.0 全 97 条亲和词缀（支持中英文名 / 装备标签 / 效果关键词反查）</div>
            </div>
            <button type="button" class="aff-dict-close" aria-label="关闭">✕</button>
          </div>
          <div class="aff-dict-controls">
            <div class="aff-dict-search-row">
              <input type="search" class="aff-dict-input" placeholder="输入关键词搜索，多词用空格分隔：如 闪避 偏转、抗性上限、技能等级、低阶闪避、Elusion…" />
              <span class="aff-dict-count"></span>
            </div>
            <div class="aff-dict-filters" data-role="tiers">
              <button type="button" class="aff-fbtn active" data-tier="all">全部 (97)</button>
              <button type="button" class="aff-fbtn" data-tier="lesser">低阶 (19)</button>
              <button type="button" class="aff-fbtn" data-tier="moderate">中阶 (59)</button>
              <button type="button" class="aff-fbtn" data-tier="greater">高阶 (19)</button>
              <span style="width:1px;height:14px;background:rgba(255,255,255,0.12);margin:0 2px"></span>
              ${QUICK_TAGS.map((tg) => `<button type="button" class="aff-fbtn tag-chip" data-tag="${esc(tg)}">${esc(tg)}</button>`).join("")}
            </div>
          </div>
          <div class="aff-dict-grid"></div>
        </div>`;
      document.body.appendChild(_dictBackdrop);

      _dictBackdrop.addEventListener("click", (ev) => {
        if (ev.target === _dictBackdrop || ev.target.closest(".aff-dict-close")) {
          closeDictionaryModal();
          return;
        }
        const tBtn = ev.target.closest("[data-tier]");
        if (tBtn) {
          _dictTier = tBtn.getAttribute("data-tier") || "all";
          _dictBackdrop.querySelectorAll("[data-tier]").forEach((b) => b.classList.toggle("active", b === tBtn));
          renderDictList();
          return;
        }
        const gBtn = ev.target.closest("[data-tag]");
        if (gBtn) {
          const tg = gBtn.getAttribute("data-tag") || "";
          _dictTag = (_dictTag === tg) ? "" : tg;
          _dictBackdrop.querySelectorAll("[data-tag]").forEach((b) => b.classList.toggle("active", b.getAttribute("data-tag") === _dictTag));
          renderDictList();
          return;
        }
        const sBtn = ev.target.closest("[data-aff-search-en]");
        if (sBtn && _dictCallback) {
          const hit = BY_EN.get(String(sBtn.getAttribute("data-aff-search-en") || "").toLowerCase());
          if (hit) {
            closeDictionaryModal();
            _dictCallback(hit);
          }
        }
      });
      _dictBackdrop.querySelector(".aff-dict-input").addEventListener("input", renderDictList);
      document.addEventListener("keydown", (ev) => {
        if (ev.key === "Escape" && _dictBackdrop && !_dictBackdrop.hidden) {
          ev.stopPropagation();
          closeDictionaryModal();
        }
      });
    }
    if (typeof opts.initialQuery === "string") {
      const inp = _dictBackdrop.querySelector(".aff-dict-input");
      if (inp) inp.value = opts.initialQuery;
    }
    _dictBackdrop.hidden = false;
    renderDictList();
    setTimeout(() => _dictBackdrop.querySelector(".aff-dict-input")?.focus(), 40);
  }

  global.PoE2Affinity = {
    ENTRIES,
    findInText,
    findByStatId,
    renderCardHtml,
    renderInlineBreakdownHtml,
    showTipFor,
    hideTip,
    attachAutoHover,
    openDictionaryModal,
    closeDictionaryModal,
  };

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", attachAutoHover, { once: true });
  } else {
    attachAutoHover();
  }
})(window);
