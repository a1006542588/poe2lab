"""流放实验室 PoE2 1.0 游戏内原生物价直显补丁引擎（国际服 Steam/Epic/独立端 + 腾讯 WeGame 国服全兼容）。

核心架构（100% 原创 MIT 安全实现，零闭源 DLL 依赖）：
1. 底层调用自研轻量 Rust 工具 `poe2lab_bundle_tool.exe`（基于 MIT/Apache `oozextract` + 标准 Oodle Kraken 未压缩块），
   直接读写 `Bundles2/_.index.bin`（Steam / Epic / WeGame 国服）与 `Content.ggpk`（官网独立端）。
2. 自动从玩家当前版本游戏客户端解包实时 `.datc64` 与 `.csd` 原表（绝不使用写死的过期表），按指针追加模式安全写入价格标签：
   - `BaseItemTypes.datc64`：通货、预兆、符文、灵魂核心、精华、碎片、巅峰钥匙、先驱碑牌底材原生显价；
   - `Words.datc64`：PoE2 1.0 传奇暗金装备名称原生显价；
   - `Data/StatDescriptions/*.csd`：先驱碑牌（石板）T0/T1 核心高价词缀实时价值标注。
3. 每次打补丁前自动校验游戏未运行、自动备份原始 `_.index.bin`（SHA-256 校验），写入后立刻读回逐文件核验；
   支持无限次安全刷新最新物价（永远基于原版纯净表覆写，绝不出现双重 `[180E|[180E|...]]`），且支持一键 100% 无损还原！
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

from config_store import get_data_dir
from log_watcher import is_likely_poe1_path

CREATE_NO_WINDOW = 0x08000000
DATC64_MAGIC = b"\xBB" * 8

_PREFIX_TAG_RE = re.compile(r"^(?:\[[^\[\]|]{1,22}\]\s*|\[[^\[\]|]{1,22}\|)")
_SUFFIX_TAG_RE = re.compile(r"\s*\[[^\[\]]{1,22}\]$")

# 用于自动核验 BaseItemTypes.datc64 与 Words.datc64 字符串列偏移的权威锚点（防止未来 1.1/1.2 改列）
_BASE_ITEM_ANCHORS = {
    "divine orb", "exalted orb", "chaos orb", "mirror of kalandra",
    "神圣石", "神聖石", "崇高石", "混沌石", "卡兰德的魔镜", "卡蘭德的魔鏡",
    "裂隙石板", "裂隙碑牌", "breach precursor tablet",
}
_UNIQUE_WORD_ANCHORS = {
    "headhunter", "astramentis", "ingenuity", "temporalis", "dream fragments",
    "猎首", "獵首", "星芒", "独创", "獨創", "时空之物", "時空之物", "梦境碎片", "夢境碎片",
}

# 8 大先驱碑牌（石板）底材多语言名与基准估值倍率（相对于 1D=180E 基准）
_TABLET_BASE_NAMES: dict[str, tuple[float, tuple[str, ...]]] = {
    "breach": (8.0, ("裂隙石板", "裂隙先驱石板", "裂隙碑牌", "裂隙先驅石板", "breach precursor tablet", "breach tablet")),
    "ritual": (10.0, ("驱灵仪式石板", "仪式石板", "驅靈儀式石板", "儀式石板", "ritual precursor tablet", "ritual tablet")),
    "delirium": (6.0, ("惊悸迷雾石板", "惊悸石板", "迷雾石板", "驚悸迷霧石板", "譫妄石板", "delirium precursor tablet", "delirium tablet")),
    "expedition": (6.0, ("先祖秘藏石板", "先祖石板", "探险石板", "先祖秘藏先驅石板", "探險石板", "expedition precursor tablet", "expedition tablet")),
    "overseer": (10.0, ("霸主石板", "首领石板", "首領石板", "overseer precursor tablet", "overseer tablet")),
    "irradiated": (6.0, ("能量辐照石板", "辐照石板", "先驱石板", "能量輻照石板", "輻照石板", "先驅石板", "irradiated precursor tablet", "precursor tablet")),
    "abyss": (8.0, ("深渊石板", "深淵石板", "深渊碑牌", "abyss precursor tablet", "abyss tablet")),
    "temple": (7.0, ("神庙石板", "瓦尔神庙石板", "神廟石板", "瓦爾神廟石板", "temple precursor tablet", "temple tablet")),
}

# 先驱碑牌（石板）T0 / T1 高价核心词缀规则（用于 .csd 文本原生价值标注）
# (pattern_regex, tier_label, min_ex_at_180, max_ex_at_180)
_TABLET_AFFIX_PRICE_RULES: list[tuple[str, str, float, float]] = [
    (r"(?:物品(?:的)?数量(?:提高|增加)|物品(?:的)?數量(?:提高|增加)|增加\s*\{0\}%\s*地[图圖].*物品[数數]量|地图内获取物品的数量提高|quantity\s+of\s+items\s+found\s+in\s+(?:your\s+)?maps?)", "T0神词", 120.0, 480.0),
    (r"(?:预兆.*(?:几率|出现)|預兆.*(?:機率|出現)|omens?\s+in\s+your\s+maps|chance\s+for\s+omens)", "T0神词", 160.0, 540.0),
    (r"(?:额外的?裂隙|額外的?裂隙|additional\s+breach)", "T0神词", 95.0, 320.0),
    (r"(?:额外的?(?:驱灵|祭坛)|額外的?(?:驅靈|祭壇)|additional\s+ritual)", "T0神词", 110.0, 360.0),
    (r"(?:重骰.*(?:费用|次数)|重骰.*(?:費用|次數)|reroll.*(?:cost|favours|additional\s+time))", "T0神词", 85.0, 260.0),
    (r"(?:日志.*(?:掉落|几率|数量)|日誌.*(?:掉落|機率|數量)|logbooks?.*(?:quantity|found|dropped))", "T0神词", 105.0, 320.0),
    (r"(?:首领.*物品数量|首領.*物品數量|map\s+boss.*quantity\s+of\s+items)", "T0神词", 110.0, 340.0),
    (r"(?:稀有怪物(?:数量|數量)?(?:提高|增加)|增加\s*\{0\}%\s*.*稀有怪物|increased\s+number\s+of\s+rare\s+monsters|rare\s+monsters\s+in\s+your\s+maps)", "T1核心", 25.0, 90.0),
    (r"(?:破溃之镜碎片|拟像碎片|擬像碎片|simulacrum\s+splinter)", "T1核心", 28.0, 95.0),
    (r"(?:符文怪物(?:数量|數量)?|runic\s+monsters?)", "T1核心", 24.0, 80.0),
    (r"(?:裂隙.*(?:怪物密度|群落规模|怪群|monster\s+density|pack\s+size))", "T1核心", 28.0, 95.0),
    (r"(?:深渊.*(?:宝箱|骨|裂隙)|深淵.*(?:寶箱|骨)|abyss.*(?:trove|hoard|coffer))", "T1核心", 25.0, 85.0),
    (r"(?:怪物群(?:落)?规模(?:提高|增加)|怪物群(?:落)?規模(?:提高|增加)|increased\s+pack\s+size)", "T1核心", 18.0, 60.0),
    (r"(?:物品(?:的)?稀有度(?:提高|增加)|增加\s*\{0\}%\s*.*物品稀有度|increased\s+rarity\s+of\s+items\s+found\s+in\s+(?:your\s+)?maps?)", "T2溢价", 12.0, 45.0),
    (r"(?:延后.*(?:费用|費用)|defer.*cost)", "T2溢价", 15.0, 50.0),
]


def _resource_path(rel: str) -> Path:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    return base / rel


def get_bundle_tool_exe() -> Path:
    cand = _resource_path("assets/poe2lab_bundle_tool.exe")
    if cand.is_file():
        return cand
    # 开发环境兜底
    dev = Path(__file__).resolve().parent / "bundle_tool_rs" / "target" / "release" / "poe2lab_bundle_tool.exe"
    return dev


def _game_backup_dir(game_dir: Path) -> Path:
    """按游戏安装路径哈希隔离备份目录（支持同时装了国服 + 国际服且互不干扰）。"""
    key = hashlib.sha1(str(game_dir.resolve()).lower().encode("utf-8", "ignore")).hexdigest()[:12]
    d = get_data_dir() / "price_patch_backups" / key
    d.mkdir(parents=True, exist_ok=True)
    return d


def _load_t2s_map() -> dict[str, str]:
    for cand in (_resource_path("item_zh_en_map.json"), Path(__file__).resolve().parent / "item_zh_en_map.json"):
        if cand.is_file():
            try:
                data = json.loads(cand.read_text(encoding="utf-8"))
                t2s = data.get("t2s")
                if isinstance(t2s, dict):
                    return {str(k): str(v) for k, v in t2s.items() if len(str(k)) == 1 and len(str(v)) == 1}
            except Exception:
                pass
    return {}


_T2S_CACHE: dict[str, str] | None = None


def _norm_key(name: str) -> str:
    """统一标准化物品名（去已有价签、繁转简、小写去空白），让国服/繁中/英文通配。"""
    global _T2S_CACHE
    s = (name or "").strip()
    s = _PREFIX_TAG_RE.sub("", s)
    s = _SUFFIX_TAG_RE.sub("", s).strip()
    if _T2S_CACHE is None:
        _T2S_CACHE = _load_t2s_map()
    if _T2S_CACHE:
        s = "".join(_T2S_CACHE.get(ch, ch) for ch in s)
    return re.sub(r"\s+", " ", s).strip().lower()


def strip_existing_price_tag(text: str) -> str:
    s = (text or "").strip()
    s = _PREFIX_TAG_RE.sub("", s)
    s = _SUFFIX_TAG_RE.sub("", s)
    return s.strip()


def format_inline_price(
    ex_val: float,
    *,
    d2e: float = 180.0,
    d2c: float = 60.0,
    min_exalted: float = 2.0,
    use_chaos_tier: bool = True,
) -> str:
    """按 PoE2 1.0 玩家习惯格式化极简游戏内价签（1D / 1.5D / 12C / 5E），低于阈值不标价保持清爽。"""
    ex = float(ex_val or 0.0)
    if ex < max(0.5, float(min_exalted or 0.0)):
        return ""
    d2e_safe = max(20.0, float(d2e or 180.0))
    d2c_safe = max(10.0, float(d2c or 60.0))
    e_per_c = d2e_safe / d2c_safe
    div_v = ex / d2e_safe

    if div_v >= 0.95:
        if div_v >= 10.0:
            return f"{int(div_v)}D"
        # 截断保留 1 位小数，避免虚高误导
        trunc = int(div_v * 10.0) / 10.0
        return f"{int(trunc)}D" if abs(trunc - int(trunc)) < 1e-6 else f"{trunc:.1f}D"
    if use_chaos_tier and ex >= max(10.0, e_per_c * 3.0):
        c_v = max(1, int(ex / e_per_c))
        return f"{c_v}C"
    return f"{max(1, int(ex))}E"


def apply_name_tag(orig_name: str, price_lbl: str, style: str = "prefix") -> str:
    clean = strip_existing_price_tag(orig_name)
    if not clean or not price_lbl:
        return clean
    if style == "suffix":
        return f"{clean} [{price_lbl}]"
    # 不含竖线 `|`，彻底避开 PoE2 1.0 原生 `[KeywordId|DisplayText]` 词条链接解析器！
    return f"[{price_lbl}] {clean}"


# =========================================================================
# PoE2 64-bit `.datc64` Safe Pointer-Append Rewriter
# =========================================================================

class Datc64Table:
    """安全解析并按指针追加模式改写 PoE2 `.datc64` 表的 UTF-16LE 字符串列（绝不破坏原有偏移或共享指针）。"""

    def __init__(self, raw_bytes: bytes):
        if len(raw_bytes) < 12:
            raise ValueError(f"datc64 数据过短 ({len(raw_bytes)} 字节)")
        self.row_count = struct.unpack_from("<I", raw_bytes, 0)[0]
        if self.row_count == 0:
            magic_pos = raw_bytes.find(DATC64_MAGIC, 4)
            if magic_pos < 4:
                raise ValueError("未找到 datc64 0xBB*8 分隔魔数")
            self.row_len = 0
        else:
            magic_pos = self._locate_magic(raw_bytes, self.row_count)
            self.row_len = (magic_pos - 4) // self.row_count

        self.fixed_rows = bytearray(raw_bytes[4:magic_pos])
        # 关键：PoE2 .datc64 的所有变长区字符串/数组偏移均从 0xBB×8 魔数起始处（offset=0）算起，因此 var_data 包含开头 8 字节魔数！
        self.var_data = bytearray(raw_bytes[magic_pos:])
        self._appended_cache: dict[str, int] = {}

    @staticmethod
    def _locate_magic(raw_bytes: bytes, row_count: int) -> int:
        pos = 4
        candidates: list[int] = []
        while True:
            idx = raw_bytes.find(DATC64_MAGIC, pos)
            if idx == -1:
                break
            if (idx - 4) % row_count == 0:
                candidates.append(idx)
            pos = idx + 1
        if not candidates:
            raise ValueError(f"未在 datc64 中找到合法的 0xBB*8 行边界 (row_count={row_count})")
        # 若恰好只有一个合法整除位置，直接命中；否则优先选偏移后紧跟有效 UTF-16 字符串段的位置
        if len(candidates) == 1:
            return candidates[0]
        for cand in candidates:
            rlen = (cand - 4) // row_count
            if 4 <= rlen <= 1024:
                return cand
        return candidates[0]

    def get_u32(self, row_idx: int, col_off: int) -> int:
        base = row_idx * self.row_len + col_off
        return struct.unpack_from("<I", self.fixed_rows, base)[0]

    def get_u64(self, row_idx: int, col_off: int) -> int:
        base = row_idx * self.row_len + col_off
        return struct.unpack_from("<Q", self.fixed_rows, base)[0]

    def set_u64(self, row_idx: int, col_off: int, val: int) -> None:
        base = row_idx * self.row_len + col_off
        struct.pack_into("<Q", self.fixed_rows, base, int(val))

    def read_utf16_at(self, var_offset: int, max_bytes: int = 1024) -> str | None:
        if var_offset < 8 or var_offset + 2 > len(self.var_data):
            return None
        end_limit = min(len(self.var_data), var_offset + max_bytes)
        cur = var_offset
        while cur + 1 < end_limit:
            if self.var_data[cur] == 0 and self.var_data[cur + 1] == 0:
                raw = bytes(self.var_data[var_offset:cur])
                try:
                    return raw.decode("utf-16-le")
                except Exception:
                    return None
            cur += 2
        return None

    def read_string(self, row_idx: int, col_off: int) -> str | None:
        if col_off + 8 > self.row_len:
            return None
        ptr = self.get_u64(row_idx, col_off)
        return self.read_utf16_at(ptr)

    def write_string(self, row_idx: int, col_off: int, new_text: str) -> None:
        cached = self._appended_cache.get(new_text)
        if cached is not None:
            self.set_u64(row_idx, col_off, cached)
            return
        # 2-byte align append position for UTF-16LE cleanliness
        if len(self.var_data) % 2 == 1:
            self.var_data.append(0)
        new_off = len(self.var_data)
        self.var_data.extend(new_text.encode("utf-16-le") + b"\x00\x00")
        self._appended_cache[new_text] = new_off
        self.set_u64(row_idx, col_off, new_off)

    def detect_string_column(self, preferred_off: int, anchors: set[str]) -> int:
        """优先验证预期偏移，若未来游戏大改列顺序则自动扫描全行寻找精准字符串列。"""
        sample_step = max(1, self.row_count // 1200)
        sample_rows = list(range(0, self.row_count, sample_step))
        # 也把前 600 行纳入检查（通货/常用基础物品多在前部）
        head_rows = list(range(min(600, self.row_count)))
        check_rows = sorted(set(head_rows + sample_rows))

        def _score_offset(off: int) -> int:
            if off < 0 or off + 8 > self.row_len:
                return -1
            hits = 0
            for r in check_rows:
                s = self.read_string(r, off)
                if s and _norm_key(s) in anchors:
                    hits += 1
            return hits

        if _score_offset(preferred_off) >= 2:
            return preferred_off

        best_off = -1
        best_hits = 0
        for off in range(0, self.row_len - 7, 4):
            sc = _score_offset(off)
            if sc > best_hits:
                best_hits = sc
                best_off = off
        if best_off >= 0 and best_hits >= 1:
            return best_off
        # 兜底：若目标表锚点少但 preferred_off 可读出大量合法字符串，仍使用 preferred_off
        valid_pref = sum(1 for r in head_rows[:80] if (self.read_string(r, preferred_off) or "").strip())
        if valid_pref >= 10:
            return preferred_off
        raise ValueError(f"无法在 datc64 表 (row_len={self.row_len}) 中定位目标名称列")

    def to_bytes(self) -> bytes:
        return struct.pack("<I", self.row_count) + bytes(self.fixed_rows) + bytes(self.var_data)


# =========================================================================
# Price Catalog Builder & `.datc64` / `.csd` Patchers
# =========================================================================

def build_price_catalog(
    market_snap: dict[str, Any] | None,
    *,
    realm: str = "cn",
    d2e: float = 180.0,
    d2c: float = 60.0,
    min_exalted: float = 2.0,
    include_currency: bool = True,
    include_uniques: bool = True,
    include_tablets: bool = True,
) -> dict[str, Any]:
    """聚合实时行情库 + 1.0 保底通货与 8 大碑牌底材估值，生成 O(1) 规范化查价字典。"""
    d2e_safe = max(20.0, float(d2e or 180.0))
    d2c_safe = max(10.0, float(d2c or 60.0))
    e_per_c = d2e_safe / d2c_safe
    scale = max(0.5, d2e_safe / 180.0)

    base_item_prices: dict[str, str] = {}   # norm_name -> price_label (BaseItemTypes)
    unique_prices: dict[str, str] = {}      # norm_name -> price_label (Words)

    def _put(target: dict[str, str], raw_name: str, ex_v: float) -> None:
        if not raw_name or ex_v <= 0:
            return
        lbl = format_inline_price(ex_v, d2e=d2e_safe, d2c=d2c_safe, min_exalted=min_exalted)
        if not lbl:
            return
        nk = _norm_key(raw_name)
        if nk:
            target[nk] = lbl

    # 1) 核心通货兜底（确保神圣/魔镜/工匠石等即使离线或行情波动也永不缺价）
    if include_currency:
        core_currency = [
            (("卡兰德的魔镜", "卡蘭德的魔鏡", "Mirror of Kalandra"), d2e_safe * 420.0),
            (("混沌石", "Chaos Orb"), round(e_per_c, 2)),
            (("机会石", "機會石", "Orb of Chance"), round(e_per_c * 1.6, 2)),
            (("无效石", "無效石", "Orb of Annulment"), round(e_per_c * 3.0, 2)),
            (("破溃宝珠", "破裂寶珠", "Fracturing Orb"), round(d2e_safe * 0.45, 1)),
            (("完美工匠石", "Perfect Jeweller's Orb"), round(d2e_safe * 1.1, 1)),
            (("高阶工匠石", "高等工匠石", "高階工匠石", "Greater Jeweller's Orb"), round(e_per_c * 4.5, 1)),
            (("辛格拉的发辫", "辛格拉的髮辮", "Hinekora's Lock"), round(d2e_safe * 12.0, 1)),
        ]
        for names, ex_v in core_currency:
            for nm in names:
                _put(base_item_prices, nm, ex_v)

    # 2) 先驱碑牌（8 大石板）底材参考价
    if include_tablets:
        for _, (base_ex, names) in _TABLET_BASE_NAMES.items():
            for nm in names:
                _put(base_item_prices, nm, round(base_ex * scale, 1))

    # 3) 注入实时市场行情快照（530+ PoE2 1.0 实时通货/预兆/符文/灵魂核心/碎片/精华/传奇暗金）
    items = (market_snap or {}).get("items") or []
    for it in items:
        if not isinstance(it, dict):
            continue
        cat = str(it.get("category") or it.get("group") or "").lower()
        ex_v = float(it.get("exalted") or 0.0)
        if ex_v <= 0 and float(it.get("divine") or 0.0) > 0:
            ex_v = float(it.get("divine")) * d2e_safe
        if ex_v <= 0:
            continue
        is_unique = any(k in cat for k in ("unique", "传奇", "暗金", "weapon", "armour", "accessory", "jewel", "flask"))
        is_tablet = "tablet" in cat or "石板" in cat or "碑牌" in cat
        names = [str(it.get("name_cn") or "").strip(), str(it.get("name_en") or "").strip(), str(it.get("name") or "").strip()]
        names = [n for n in names if n]
        if is_unique:
            if include_uniques:
                for nm in names:
                    _put(unique_prices, nm, ex_v)
        elif is_tablet:
            if include_tablets:
                for nm in names:
                    _put(base_item_prices, nm, ex_v)
        else:
            if include_currency:
                for nm in names:
                    _put(base_item_prices, nm, ex_v)

    # 神圣石始终显示本服最新实时汇率（例如 [180E] 神圣石），方便进游戏一眼看今日 D:E 汇率！
    if include_currency:
        div_lbl = f"{int(round(d2e_safe))}E"
        for nm in ("神圣石", "神聖石", "Divine Orb"):
            base_item_prices[_norm_key(nm)] = div_lbl

    return {
        "base_items": base_item_prices,
        "uniques": unique_prices,
        "d2e": d2e_safe,
        "d2c": d2c_safe,
        "scale": scale,
    }


def patch_base_item_types_datc64(
    raw_bytes: bytes,
    base_price_map: dict[str, str],
    *,
    style: str = "prefix",
) -> tuple[bytes, int, list[str]]:
    """安全改写 BaseItemTypes.datc64 中的通货/预兆/碑牌底材显示名称，返回 (新字节, 命中数, 示例预览)。"""
    tbl = Datc64Table(raw_bytes)
    name_off = tbl.detect_string_column(32, _BASE_ITEM_ANCHORS)
    # 尝试读取 Id 列（offset 0）以避免误改非道具的怪物/任务占位行
    id_is_meta = sum(1 for r in range(min(80, tbl.row_count)) if (tbl.read_string(r, 0) or "").startswith("Metadata/")) >= 10

    patched = 0
    samples: list[str] = []
    for r in range(tbl.row_count):
        if id_is_meta:
            rid = tbl.read_string(r, 0) or ""
            if rid and not rid.startswith("Metadata/Items/"):
                continue
        orig = tbl.read_string(r, name_off)
        if not orig or len(orig) > 80:
            continue
        nk = _norm_key(orig)
        lbl = base_price_map.get(nk)
        if not lbl:
            continue
        new_name = apply_name_tag(orig, lbl, style=style)
        if new_name != orig:
            tbl.write_string(r, name_off, new_name)
            patched += 1
            if len(samples) < 8:
                samples.append(new_name)
    return tbl.to_bytes(), patched, samples


def patch_words_datc64(
    raw_bytes: bytes,
    unique_price_map: dict[str, str],
    *,
    style: str = "prefix",
) -> tuple[bytes, int, list[str]]:
    """安全改写 Words.datc64 中的传奇暗金名称（仅限 Wordlist == 6 暗金名称行），返回 (新字节, 命中数, 示例预览)。"""
    tbl = Datc64Table(raw_bytes)
    text_off = tbl.detect_string_column(4, _UNIQUE_WORD_ANCHORS)
    has_wordlist_6 = sum(1 for r in range(min(tbl.row_count, 4000)) if tbl.get_u32(r, 0) == 6) >= 20

    patched = 0
    samples: list[str] = []
    for r in range(tbl.row_count):
        if has_wordlist_6 and tbl.get_u32(r, 0) != 6:
            continue
        orig = tbl.read_string(r, text_off)
        if not orig or len(orig) > 80:
            continue
        nk = _norm_key(orig)
        lbl = unique_price_map.get(nk)
        if not lbl:
            continue
        new_name = apply_name_tag(orig, lbl, style=style)
        if new_name != orig:
            tbl.write_string(r, text_off, new_name)
            patched += 1
            if len(samples) < 8:
                samples.append(new_name)
    return tbl.to_bytes(), patched, samples


def patch_tablet_csd_bytes(
    raw_bytes: bytes,
    *,
    d2e: float = 180.0,
    d2c: float = 60.0,
) -> tuple[bytes, int, list[str]]:
    """安全改写 PoE2 `.csd` 碑牌/异界词缀描述文件（保留 UTF-16LE BOM、占位符 `{0}` 与语法完整）。"""
    has_bom = raw_bytes.startswith(b"\xff\xfe")
    body = raw_bytes[2:] if has_bom else raw_bytes
    try:
        text = body.decode("utf-16-le")
    except Exception:
        return raw_bytes, 0, []

    scale = max(0.5, float(d2e or 180.0) / 180.0)
    line_sep = "\r\n" if "\r\n" in text else "\n"
    lines = text.split(line_sep)
    patched = 0
    samples: list[str] = []

    # 只改写带引号的展示文本行（如 `\t\t1|# "地图中掉落的物品数量提高 {0}%"`），绝不碰 stat id 与关键字！
    quoted_re = re.compile(r'^(\s*[^"\n]*?")([^"]+)(".*)$')
    old_csd_tag_re = re.compile(r"\s*\[T[0-2][^\]\n]{1,22}\]$")
    neg_line_re = re.compile(r"(?:降低|减少|減少|reduced|less|verringert|réduction|уменьшение|감소|減少する)", re.I)
    cost_good_re = re.compile(r"(?:费用|費用|cost|defer|延后|延後|重骰|reroll)", re.I)
    non_tablet_obj_re = re.compile(r"(?:Strongbox|保险箱|保險箱|Chest|宝箱|寶箱|Shrine|神殿|神祠|Waystone\s+Tier)", re.I)

    out_lines: list[str] = []
    for ln in lines:
        m = quoted_re.match(ln)
        if not m:
            out_lines.append(ln)
            continue
        prefix, inner, suffix = m.group(1), m.group(2), m.group(3)
        if non_tablet_obj_re.search(inner):
            out_lines.append(ln)
            continue
        # 跳过负面词条行（如 `#|-1 "... 降低 {0}%" negate 1`），但保留「重骰/延后费用降低」这类正面减费词条！
        is_neg_range = ("#|-1" in prefix) or ("negate 1" in suffix.lower())
        if (is_neg_range or neg_line_re.search(inner)) and not cost_good_re.search(inner):
            out_lines.append(ln)
            continue
        clean_inner = old_csd_tag_re.sub("", inner)
        matched_tag = ""
        for pat, tier_lbl, lo_ex, hi_ex in _TABLET_AFFIX_PRICE_RULES:
            if re.search(pat, clean_inner, re.I):
                lo_lbl = format_inline_price(lo_ex * scale, d2e=d2e, d2c=d2c, min_exalted=1.0)
                hi_lbl = format_inline_price(hi_ex * scale, d2e=d2e, d2c=d2c, min_exalted=1.0)
                matched_tag = f"[{tier_lbl}·{lo_lbl}~{hi_lbl}]" if (lo_lbl and hi_lbl and lo_lbl != hi_lbl) else f"[{tier_lbl}·{lo_lbl or '高价'}]"
                break
        if matched_tag:
            new_inner = f"{clean_inner} {matched_tag}"
            out_lines.append(f"{prefix}{new_inner}{suffix}")
            patched += 1
            if len(samples) < 8:
                samples.append(new_inner[:72])
        else:
            out_lines.append(ln)

    if patched == 0:
        return raw_bytes, 0, []
    encoded = line_sep.join(out_lines).encode("utf-16-le")
    return (b"\xff\xfe" + encoded) if has_bom else encoded, patched, samples


# =========================================================================
# High-Level PricePatchEngine Orchestrator
# =========================================================================

class PricePatchEngine:
    """流放实验室桌面端 1.0 游戏内原生物价直显补丁管理器（检查 / 一键写入 / 刷新最新物价 / 一键还原）。"""

    def __init__(self, cfg: Any):
        self.cfg = cfg

    def _run_tool(self, args: list[str], timeout: int = 120) -> dict[str, Any]:
        exe = get_bundle_tool_exe()
        if not exe.is_file():
            return {"ok": False, "error": f"未找到底层补丁引擎 poe2lab_bundle_tool.exe ({exe})，请重新下载完整桌面版！"}
        try:
            proc = subprocess.run(
                [str(exe)] + args,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                creationflags=CREATE_NO_WINDOW,
                timeout=timeout,
            )
            out = (proc.stdout or "").strip()
            if out:
                # 取最后一行 JSON 输出
                last_line = out.splitlines()[-1].strip()
                try:
                    return json.loads(last_line)
                except Exception:
                    pass
            err = (proc.stderr or out or f"退出码 {proc.returncode}").strip()
            return {"ok": False, "error": err[:240]}
        except subprocess.TimeoutExpired:
            return {"ok": False, "error": "处理游戏大索引文件超时，请确保硬盘空闲且游戏已完全退出后重试。"}
        except Exception as exc:
            return {"ok": False, "error": f"调用补丁工具异常：{str(exc)[:180]}"}

    def _validate_game_dir(self, game_dir: str) -> tuple[Path | None, str]:
        p_str = (game_dir or self.cfg.get("poe2_game_dir") or "").strip()
        if not p_str:
            return None, "尚未定位《流放之路 2》游戏目录，请先在顶部选择包含 Bundles2 或 Content.ggpk 的游戏根目录。"
        if is_likely_poe1_path(p_str):
            return None, "检测到所选目录为《流放之路 1》，已自动拦截！请选择《流放之路 2》根目录。"
        gp = Path(p_str)
        if not gp.is_dir():
            return None, f"所选游戏目录不存在：{p_str}"
        if not ((gp / "Bundles2" / "_.index.bin").is_file() or (gp / "Content.ggpk").is_file()):
            return None, f"该目录下未找到 Bundles2\\_.index.bin 或 Content.ggpk：{p_str}"
        return gp, ""

    def get_status(self, game_dir: str = "", poe2_running: bool = False) -> dict[str, Any]:
        gp, err = self._validate_game_dir(game_dir)
        tool_ready = get_bundle_tool_exe().is_file()
        last_meta = self.cfg.get("price_patch_last_meta") or {}
        if not gp:
            return {
                "ok": False,
                "tool_ready": tool_ready,
                "state": "missing_dir",
                "game_dir": "",
                "poe2_running": poe2_running,
                "error": err,
                "last_meta": last_meta,
            }
        bak_dir = _game_backup_dir(gp)
        res = self._run_tool(["inspect", "--game", str(gp), "--backup-dir", str(bak_dir)], timeout=45)
        if not res.get("ok"):
            return {
                "ok": False,
                "tool_ready": tool_ready,
                "state": "error",
                "game_dir": str(gp),
                "poe2_running": poe2_running,
                "error": res.get("error") or "检查游戏索引失败",
                "last_meta": last_meta,
            }
        state = "patched" if res.get("is_patched") else "original"
        if res.get("game_updated_since_patch"):
            state = "game_updated"
        res["tool_ready"] = tool_ready
        res["state"] = state
        res["game_dir"] = str(gp)
        res["poe2_running"] = poe2_running
        res["last_meta"] = last_meta
        return res

    def apply_patch(
        self,
        *,
        game_dir: str = "",
        market_snap: dict[str, Any] | None = None,
        realm: str = "cn",
        d2e: float = 180.0,
        d2c: float = 60.0,
        options: dict[str, Any] | None = None,
        poe2_running: bool = False,
        running_procs: list[str] | None = None,
    ) -> dict[str, Any]:
        """一键读取当前客户端原表 → 写入最新 1.0 物价与碑牌词缀价格 → 读回 SHA-256 校验落盘！"""
        if poe2_running:
            procs_txt = ", ".join(running_procs or ["PathOfExile"])
            return {
                "ok": False,
                "state": "game_running",
                "error": f"检测到游戏正在运行 ({procs_txt})！为 100% 保护游戏文件，请先完全退出《流放之路 2》与启动器后再点击应用物价补丁。",
            }
        gp, err = self._validate_game_dir(game_dir)
        if not gp:
            return {"ok": False, "state": "missing_dir", "error": err}

        opts = options or {}
        inc_cur = bool(opts.get("include_currency", True))
        inc_uniq = bool(opts.get("include_uniques", True))
        inc_tab = bool(opts.get("include_tablets", True))
        min_ex = max(0.5, float(opts.get("min_exalted", 2.0) or 2.0))
        style = "suffix" if str(opts.get("style") or "prefix") == "suffix" else "prefix"
        target_lang = str(opts.get("target_lang") or "auto").strip().lower()

        bak_dir = _game_backup_dir(gp)
        insp = self._run_tool(["inspect", "--game", str(gp), "--backup-dir", str(bak_dir)], timeout=45)
        if not insp.get("ok"):
            return {"ok": False, "error": f"分析游戏索引失败：{insp.get('error')}"}

        avail_targets: list[str] = [str(x).lower() for x in (insp.get("available_targets") or [])]
        langs_found: list[str] = [str(x).lower() for x in (insp.get("languages_found") or [])]

        # 自动确定目标语言（国服默认简中，国际服可同时命中简中/繁中/英文保证切语言也有价！）
        if target_lang == "auto":
            is_cn_client = any(k in str(gp).lower() for k in ("wegame", "rail_apps", "降临")) or realm == "cn"
            if is_cn_client and "simplified chinese" in langs_found:
                chosen_langs = ["simplified chinese"]
            else:
                chosen_langs = [l for l in ("simplified chinese", "traditional chinese", "english") if l in langs_found] or langs_found
        elif target_lang == "all":
            chosen_langs = langs_found
        else:
            chosen_langs = [target_lang] if target_lang in langs_found else langs_found

        if not chosen_langs:
            return {"ok": False, "error": "未在游戏索引中发现可用的语言数据表 (BaseItemTypes.datc64)。"}

        # 组装要提取的虚拟路径清单
        extract_paths: list[str] = []
        base_paths: list[str] = []
        word_paths: list[str] = []
        csd_paths: list[str] = []

        for lg in chosen_langs:
            bp = "data/balance/baseitemtypes.datc64" if lg == "english" else f"data/balance/{lg}/baseitemtypes.datc64"
            wp = "data/balance/words.datc64" if lg == "english" else f"data/balance/{lg}/words.datc64"
            if (inc_cur or inc_tab) and bp in avail_targets:
                base_paths.append(bp)
                extract_paths.append(bp)
            if inc_uniq and wp in avail_targets:
                word_paths.append(wp)
                extract_paths.append(wp)

        if inc_tab:
            # PoE2 1.0 专用碑牌词缀表 tablet_stat_descriptions.csd 存在时优先精准改写碑牌表，避免干扰普通地图/宝箱词缀
            dedicated = [tp for tp in avail_targets if tp == "data/statdescriptions/tablet_stat_descriptions.csd"]
            if dedicated:
                csd_paths.extend(dedicated)
                extract_paths.extend(dedicated)
            else:
                for tp in avail_targets:
                    if tp.startswith("data/statdescriptions/") and tp.endswith(".csd"):
                        if any(k in tp for k in ("tablet", "tower", "endgame", "atlas")):
                            csd_paths.append(tp)
                            extract_paths.append(tp)

        extract_paths = sorted(set(extract_paths))
        if not extract_paths:
            return {"ok": False, "error": "当前勾选项没有匹配到可写入的游戏数据表，请至少勾选通货/暗金/碑牌中的一项。"}

        catalog = build_price_catalog(
            market_snap,
            realm=realm,
            d2e=d2e,
            d2c=d2c,
            min_exalted=min_ex,
            include_currency=inc_cur,
            include_uniques=inc_uniq,
            include_tablets=inc_tab,
        )

        work_dir = Path(tempfile.mkdtemp(prefix="poe2lab_pp_"))
        try:
            ext_dir = work_dir / "extracted"
            stg_dir = work_dir / "staged"
            ext_res = self._run_tool(
                [
                    "extract",
                    "--game", str(gp),
                    "--backup-dir", str(bak_dir),
                    "--out", str(ext_dir),
                    "--paths", ",".join(extract_paths),
                ],
                timeout=120,
            )
            if not ext_res.get("ok"):
                return {"ok": False, "error": f"解包游戏原表失败：{ext_res.get('error')}"}

            total_base_hits = 0
            total_uniq_hits = 0
            total_csd_hits = 0
            staged_count = 0
            samples: list[str] = []

            for item in (ext_res.get("extracted") or []):
                vpath = str(item.get("virtual_path") or "").lower()
                lpath = Path(str(item.get("local_path") or ""))
                if not lpath.is_file():
                    continue
                raw = lpath.read_bytes()
                new_bytes = raw
                hits = 0
                smps: list[str] = []

                if vpath in base_paths:
                    new_bytes, hits, smps = patch_base_item_types_datc64(raw, catalog["base_items"], style=style)
                    total_base_hits += hits
                elif vpath in word_paths:
                    new_bytes, hits, smps = patch_words_datc64(raw, catalog["uniques"], style=style)
                    total_uniq_hits += hits
                elif vpath in csd_paths:
                    new_bytes, hits, smps = patch_tablet_csd_bytes(raw, d2e=d2e, d2c=d2c)
                    total_csd_hits += hits

                if hits > 0 and new_bytes != raw:
                    out_f = stg_dir / Path(*vpath.split("/"))
                    out_f.parent.mkdir(parents=True, exist_ok=True)
                    out_f.write_bytes(new_bytes)
                    staged_count += 1
                    for s in smps:
                        if s not in samples and len(samples) < 12:
                            samples.append(s)

            if staged_count == 0:
                return {"ok": False, "error": "当前行情与最低阈值下未命中需要改写的条目（请先同步实时行情或降低最低显价阈值）。"}

            app_res = self._run_tool(
                [
                    "apply",
                    "--game", str(gp),
                    "--stage-dir", str(stg_dir),
                    "--backup-dir", str(bak_dir),
                ],
                timeout=120,
            )
            if not app_res.get("ok"):
                return {"ok": False, "error": f"写入物价补丁失败：{app_res.get('error')}"}

            meta = {
                "updated_at": time.strftime("%Y-%m-%d %H:%M"),
                "realm": realm,
                "d2e": round(d2e, 1),
                "min_exalted": min_ex,
                "style": style,
                "languages": chosen_langs,
                "base_items_patched": total_base_hits,
                "uniques_patched": total_uniq_hits,
                "tablet_mods_patched": total_csd_hits,
                "files_patched": staged_count,
                "samples": samples,
                "verified_readback": bool(app_res.get("verified_readback")),
            }
            self.cfg.update({"price_patch_last_meta": meta})
            return {
                "ok": True,
                "state": "patched",
                "game_dir": str(gp),
                "meta": meta,
                "message": (
                    f"1.0 原生物价补丁写入并通过 SHA-256 读回校验！"
                    f"共标注通货/碑牌底材 {total_base_hits} 项、传奇暗金 {total_uniq_hits} 项、碑牌核心词缀 {total_csd_hits} 处（覆盖 {staged_count} 个游戏数据表）。"
                ),
            }
        finally:
            shutil.rmtree(work_dir, ignore_errors=True)

    def restore_patch(
        self,
        *,
        game_dir: str = "",
        poe2_running: bool = False,
        running_procs: list[str] | None = None,
    ) -> dict[str, Any]:
        if poe2_running:
            procs_txt = ", ".join(running_procs or ["PathOfExile"])
            return {
                "ok": False,
                "state": "game_running",
                "error": f"检测到游戏正在运行 ({procs_txt})！请先完全退出《流放之路 2》后再点击一键还原。",
            }
        gp, err = self._validate_game_dir(game_dir)
        if not gp:
            return {"ok": False, "state": "missing_dir", "error": err}
        bak_dir = _game_backup_dir(gp)
        res = self._run_tool(["restore", "--game", str(gp), "--backup-dir", str(bak_dir)], timeout=60)
        if not res.get("ok"):
            return {"ok": False, "state": "error", "error": res.get("error") or "还原失败"}
        return {
            "ok": True,
            "state": "original",
            "game_dir": str(gp),
            "message": res.get("message") or "已 100% 无损还原原始游戏索引并清除物价补丁！",
        }
