//! Pure Rust Custom Font Builder + Dynamic `cmap` Traditional→Simplified Remapper
//! + In-Place UTF-16LE XML Patcher + PoE2 1.0 Real INI Performance & VFX Simplifier Engine.

use regex::Regex;
use serde::{Deserialize, Serialize};
use serde_json::Value;
use std::collections::{BTreeMap, HashMap};
use std::fs;
use std::path::{Path, PathBuf};

// =========================================================================
// 1. Pure Rust SFNT Binary Parser & Dynamic `cmap` T→S Remapper
// =========================================================================

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct FontMetricsInfo {
    pub family_name_en: String,
    pub family_name_zh: String,
    pub sfnt_flavor: String,
    pub num_tables: u16,
    pub num_glyphs: u16,
    pub units_per_em: u16,
    pub hhea_ascender: i16,
    pub hhea_descender: i16,
    pub hhea_line_gap: i16,
    pub os2_win_ascent: u16,
    pub os2_win_descent: u16,
    pub win_height_ratio: f32,
    pub cjk_glyph_count: usize,
    pub total_mapped_codepoints: usize,
    pub oversized_chat_icon_warning: bool,
    pub warning_message: Option<String>,
    pub recommended_item_popup_line_spacing: i32,
    pub recommended_size_compensation: f32,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct FontRemapReport {
    pub remapped_count: usize,
    pub skipped_missing_simp: usize,
    pub total_mappings_checked: usize,
    pub format4_segments: usize,
    pub format12_groups: usize,
    pub checksum_valid: bool,
    pub output_size_bytes: usize,
}

#[derive(Debug, Clone)]
struct SfntTableRecord {
    tag: [u8; 4],
    checksum: u32,
    offset: u32,
    length: u32,
}

fn read_u16_be(data: &[u8], off: usize) -> Result<u16, String> {
    if off + 2 > data.len() {
        return Err(format!("Unexpected EOF reading u16 at {}", off));
    }
    Ok(u16::from_be_bytes([data[off], data[off + 1]]))
}

fn read_i16_be(data: &[u8], off: usize) -> Result<i16, String> {
    Ok(read_u16_be(data, off)? as i16)
}

fn read_u32_be(data: &[u8], off: usize) -> Result<u32, String> {
    if off + 4 > data.len() {
        return Err(format!("Unexpected EOF reading u32 at {}", off));
    }
    Ok(u32::from_be_bytes([
        data[off],
        data[off + 1],
        data[off + 2],
        data[off + 3],
    ]))
}

fn parse_sfnt_directory(data: &[u8]) -> Result<([u8; 4], Vec<SfntTableRecord>), String> {
    if data.len() < 12 {
        return Err("Font data too short (<12 bytes)".into());
    }
    let flavor = [data[0], data[1], data[2], data[3]];
    if flavor != [0x00, 0x01, 0x00, 0x00] && &flavor != b"OTTO" && &flavor != b"true" {
        return Err(format!("Unsupported SFNT signature: {:02X?}", flavor));
    }
    let num_tables = read_u16_be(data, 4)?;
    let dir_end = 12usize + (num_tables as usize) * 16;
    if dir_end > data.len() {
        return Err("SFNT table directory truncated".into());
    }
    let mut records = Vec::with_capacity(num_tables as usize);
    for i in 0..(num_tables as usize) {
        let base = 12 + i * 16;
        let tag = [data[base], data[base + 1], data[base + 2], data[base + 3]];
        let checksum = read_u32_be(data, base + 4)?;
        let offset = read_u32_be(data, base + 8)?;
        let length = read_u32_be(data, base + 12)?;
        if (offset as usize).saturating_add(length as usize) > data.len() {
            return Err(format!(
                "SFNT table {:?} out of bounds (off={} len={})",
                std::str::from_utf8(&tag).unwrap_or("????"),
                offset,
                length
            ));
        }
        records.push(SfntTableRecord {
            tag,
            checksum,
            offset,
            length,
        });
    }
    Ok((flavor, records))
}

fn get_table_slice<'a>(data: &'a [u8], records: &[SfntTableRecord], tag: &[u8; 4]) -> Option<&'a [u8]> {
    records.iter().find(|r| &r.tag == tag).map(|r| {
        let start = r.offset as usize;
        let end = start + r.length as usize;
        &data[start..end]
    })
}

fn calc_sfnt_table_checksum(table_bytes: &[u8]) -> u32 {
    let mut sum = 0u32;
    let mut chunks = table_bytes.chunks_exact(4);
    for c in &mut chunks {
        sum = sum.wrapping_add(u32::from_be_bytes([c[0], c[1], c[2], c[3]]));
    }
    let rem = chunks.remainder();
    if !rem.is_empty() {
        let mut pad = [0u8; 4];
        pad[..rem.len()].copy_from_slice(rem);
        sum = sum.wrapping_add(u32::from_be_bytes(pad));
    }
    sum
}

/// Verifies every SFNT table checksum AND `head.checkSumAdjustment` against OpenType specification.
pub fn verify_sfnt_checksums(data: &[u8]) -> Result<bool, String> {
    let (_flavor, records) = parse_sfnt_directory(data)?;
    let mut head_offset: Option<usize> = None;
    for rec in &records {
        let start = rec.offset as usize;
        let end = start + rec.length as usize;
        let slice = &data[start..end];
        let computed = if &rec.tag == b"head" {
            head_offset = Some(start);
            if slice.len() < 12 {
                return Ok(false);
            }
            let mut copy = slice.to_vec();
            copy[8..12].fill(0);
            calc_sfnt_table_checksum(&copy)
        } else {
            calc_sfnt_table_checksum(slice)
        };
        if computed != rec.checksum {
            return Ok(false);
        }
    }
    let Some(h_off) = head_offset else {
        return Ok(false);
    };
    let stored_adj = read_u32_be(data, h_off + 8)?;
    let mut whole = data.to_vec();
    whole[h_off + 8..h_off + 12].fill(0);
    let expected_adj = 0xB1B0_AFBAu32.wrapping_sub(calc_sfnt_table_checksum(&whole));
    Ok(stored_adj == expected_adj)
}

fn decode_utf16_be(bytes: &[u8]) -> String {
    let units: Vec<u16> = bytes
        .chunks_exact(2)
        .map(|c| u16::from_be_bytes([c[0], c[1]]))
        .collect();
    String::from_utf16_lossy(&units)
        .trim_matches('\0')
        .trim()
        .to_string()
}

fn parse_name_table(name_data: &[u8]) -> (String, String) {
    if name_data.len() < 6 {
        return (String::new(), String::new());
    }
    let count = read_u16_be(name_data, 2).unwrap_or(0) as usize;
    let string_offset = read_u16_be(name_data, 4).unwrap_or(0) as usize;

    let mut en_typographic = String::new();
    let mut en_family = String::new();
    let mut zh_typographic = String::new();
    let mut zh_family = String::new();
    let mut mac_family = String::new();

    for i in 0..count {
        let rec = 6 + i * 12;
        if rec + 12 > name_data.len() {
            break;
        }
        let platform_id = read_u16_be(name_data, rec).unwrap_or(0);
        let encoding_id = read_u16_be(name_data, rec + 2).unwrap_or(0);
        let language_id = read_u16_be(name_data, rec + 4).unwrap_or(0);
        let name_id = read_u16_be(name_data, rec + 6).unwrap_or(0);
        let length = read_u16_be(name_data, rec + 8).unwrap_or(0) as usize;
        let offset = read_u16_be(name_data, rec + 10).unwrap_or(0) as usize;

        if name_id != 1 && name_id != 16 {
            continue;
        }
        let s_start = string_offset + offset;
        let s_end = s_start + length;
        if s_end > name_data.len() {
            continue;
        }
        let raw = &name_data[s_start..s_end];

        if platform_id == 3 && (encoding_id == 1 || encoding_id == 10 || encoding_id == 0) {
            let text = decode_utf16_be(raw);
            if text.is_empty() {
                continue;
            }
            if language_id == 0x0409 {
                if name_id == 16 {
                    en_typographic = text;
                } else if en_family.is_empty() {
                    en_family = text;
                }
            } else if language_id == 0x0804 || language_id == 0x0404 || language_id == 0x0C04 {
                if name_id == 16 {
                    zh_typographic = text;
                } else if zh_family.is_empty() {
                    zh_family = text;
                }
            }
        } else if platform_id == 1 && encoding_id == 0 && name_id == 1 && mac_family.is_empty() {
            let text = String::from_utf8_lossy(raw).trim_matches('\0').trim().to_string();
            if !text.is_empty() {
                mac_family = text;
            }
        }
    }

    let en = if !en_typographic.is_empty() {
        en_typographic
    } else if !en_family.is_empty() {
        en_family
    } else {
        mac_family
    };
    let zh = if !zh_typographic.is_empty() {
        zh_typographic
    } else {
        zh_family
    };
    (en, zh)
}

fn parse_cmap_format4(sub: &[u8], out: &mut BTreeMap<u32, u16>) {
    if sub.len() < 14 {
        return;
    }
    let seg_count_x2 = read_u16_be(sub, 6).unwrap_or(0) as usize;
    let seg_count = seg_count_x2 / 2;
    let end_codes_off = 14usize;
    let start_codes_off = end_codes_off + seg_count_x2 + 2;
    let id_delta_off = start_codes_off + seg_count_x2;
    let id_range_off = id_delta_off + seg_count_x2;
    if id_range_off + seg_count_x2 > sub.len() {
        return;
    }
    for i in 0..seg_count {
        let end_code = read_u16_be(sub, end_codes_off + i * 2).unwrap_or(0);
        let start_code = read_u16_be(sub, start_codes_off + i * 2).unwrap_or(0);
        if start_code == 0xFFFF && end_code == 0xFFFF {
            break;
        }
        let id_delta = read_i16_be(sub, id_delta_off + i * 2).unwrap_or(0);
        let ro_pos = id_range_off + i * 2;
        let id_range_offset = read_u16_be(sub, ro_pos).unwrap_or(0) as usize;

        for cp in start_code..=end_code {
            let gid = if id_range_offset == 0 {
                (cp as i32 + id_delta as i32) as u16
            } else {
                let glyph_idx_off = ro_pos + id_range_offset + ((cp - start_code) as usize) * 2;
                let raw_gid = read_u16_be(sub, glyph_idx_off).unwrap_or(0);
                if raw_gid == 0 {
                    0
                } else {
                    (raw_gid as i32 + id_delta as i32) as u16
                }
            };
            if gid != 0 {
                out.insert(cp as u32, gid);
            }
        }
    }
}

fn parse_cmap_format12(sub: &[u8], out: &mut BTreeMap<u32, u16>) {
    if sub.len() < 16 {
        return;
    }
    let num_groups = read_u32_be(sub, 12).unwrap_or(0) as usize;
    for i in 0..num_groups {
        let off = 16 + i * 12;
        if off + 12 > sub.len() {
            break;
        }
        let start_char = read_u32_be(sub, off).unwrap_or(0);
        let end_char = read_u32_be(sub, off + 4).unwrap_or(0);
        let start_gid = read_u32_be(sub, off + 8).unwrap_or(0);
        if end_char < start_char || end_char - start_char > 0x20_0000 {
            continue;
        }
        for cp in start_char..=end_char {
            let gid = start_gid.saturating_add(cp - start_char);
            if gid > 0 && gid <= u16::MAX as u32 {
                out.insert(cp, gid as u16);
            }
        }
    }
}

fn extract_best_cmap(cmap_data: &[u8]) -> Result<BTreeMap<u32, u16>, String> {
    if cmap_data.len() < 4 {
        return Err("cmap table too short".into());
    }
    let num_tables = read_u16_be(cmap_data, 2)? as usize;
    let mut format12_off: Option<usize> = None;
    let mut format4_off: Option<usize> = None;

    for i in 0..num_tables {
        let rec = 4 + i * 8;
        if rec + 8 > cmap_data.len() {
            break;
        }
        let platform_id = read_u16_be(cmap_data, rec)?;
        let encoding_id = read_u16_be(cmap_data, rec + 2)?;
        let sub_off = read_u32_be(cmap_data, rec + 4)? as usize;
        if sub_off + 2 > cmap_data.len() {
            continue;
        }
        let fmt = read_u16_be(cmap_data, sub_off)?;
        if fmt == 12 && (platform_id == 3 && encoding_id == 10 || platform_id == 0) {
            if platform_id == 3 || format12_off.is_none() {
                format12_off = Some(sub_off);
            }
        } else if fmt == 4 && (platform_id == 3 && encoding_id == 1 || platform_id == 0) {
            if platform_id == 3 || format4_off.is_none() {
                format4_off = Some(sub_off);
            }
        }
    }

    let mut map = BTreeMap::new();
    if let Some(off) = format4_off {
        parse_cmap_format4(&cmap_data[off..], &mut map);
    }
    if let Some(off) = format12_off {
        parse_cmap_format12(&cmap_data[off..], &mut map);
    }
    Ok(map)
}

fn is_cjk_codepoint(cp: u32) -> bool {
    (0x4E00..=0x9FFF).contains(&cp)
        || (0x3400..=0x4DBF).contains(&cp)
        || (0xF900..=0xFAFF).contains(&cp)
        || (0x20000..=0x2A6DF).contains(&cp)
}

/// Parses SFNT font binary and extracts family names, CJK glyph coverage, `unitsPerEm`, `hhea`,
/// `OS/2 usWinAscent/usWinDescent`, `win_height_ratio`, oversized chat-icon warning, and
/// recommended `ItemPopupAdditionalLineSpacing` + size compensation.
pub fn parse_font_info(bytes: &[u8]) -> Result<FontMetricsInfo, String> {
    let (flavor, records) = parse_sfnt_directory(bytes)?;
    let sfnt_flavor = if flavor == [0x00, 0x01, 0x00, 0x00] {
        "TrueType".to_string()
    } else if &flavor == b"OTTO" {
        "OpenType-CFF".to_string()
    } else {
        "Apple-TrueType".to_string()
    };

    let (family_name_en, family_name_zh) = get_table_slice(bytes, &records, b"name")
        .map(parse_name_table)
        .unwrap_or_default();

    let units_per_em = get_table_slice(bytes, &records, b"head")
        .and_then(|t| read_u16_be(t, 18).ok())
        .unwrap_or(1000)
        .max(1);

    let num_glyphs = get_table_slice(bytes, &records, b"maxp")
        .and_then(|t| read_u16_be(t, 4).ok())
        .unwrap_or(0);

    let (hhea_ascender, hhea_descender, hhea_line_gap) =
        if let Some(hhea) = get_table_slice(bytes, &records, b"hhea") {
            (
                read_i16_be(hhea, 4).unwrap_or(0),
                read_i16_be(hhea, 6).unwrap_or(0),
                read_i16_be(hhea, 8).unwrap_or(0),
            )
        } else {
            (0, 0, 0)
        };

    let (os2_win_ascent, os2_win_descent) =
        if let Some(os2) = get_table_slice(bytes, &records, b"OS/2") {
            if os2.len() >= 78 {
                (
                    read_u16_be(os2, 74).unwrap_or(0),
                    read_u16_be(os2, 76).unwrap_or(0),
                )
            } else {
                (0, 0)
            }
        } else {
            (0, 0)
        };

    let effective_win_span = if os2_win_ascent > 0 || os2_win_descent > 0 {
        (os2_win_ascent as f32) + (os2_win_descent as f32)
    } else {
        (hhea_ascender as f32) - (hhea_descender as f32)
    };
    let win_height_ratio = effective_win_span / (units_per_em as f32);

    let cmap_map = get_table_slice(bytes, &records, b"cmap")
        .and_then(|t| extract_best_cmap(t).ok())
        .unwrap_or_default();
    let cjk_glyph_count = cmap_map.keys().filter(|&&cp| is_cjk_codepoint(cp)).count();

    let oversized_chat_icon_warning = win_height_ratio > 1.35;
    let warning_message = if oversized_chat_icon_warning {
        Some(format!(
            "字体纵向行高比 win_height_ratio = {:.2} (> 1.35)，在 PoE2 聊天框中可能导致通货/物品图标偏大或装备浮窗行距过宽，建议启用自动字号补偿与行距微调。",
            win_height_ratio
        ))
    } else {
        None
    };

    // Recommended ItemPopupAdditionalLineSpacing & size compensation
    let recommended_item_popup_line_spacing = if win_height_ratio > 1.50 {
        -4
    } else if win_height_ratio > 1.35 {
        -2
    } else if win_height_ratio < 1.05 {
        2
    } else {
        0
    };
    let recommended_size_compensation = if win_height_ratio > 1.35 {
        ((1.22 / win_height_ratio).clamp(0.78, 0.96) * 100.0).round() / 100.0
    } else {
        1.0
    };

    Ok(FontMetricsInfo {
        family_name_en,
        family_name_zh,
        sfnt_flavor,
        num_tables: records.len() as u16,
        num_glyphs,
        units_per_em,
        hhea_ascender,
        hhea_descender,
        hhea_line_gap,
        os2_win_ascent,
        os2_win_descent,
        win_height_ratio,
        cjk_glyph_count,
        total_mapped_codepoints: cmap_map.len(),
        oversized_chat_icon_warning,
        warning_message,
        recommended_item_popup_line_spacing,
        recommended_size_compensation,
    })
}

/// Looks up the glyph ID mapped to `ch` inside an SFNT binary's `cmap` table.
pub fn lookup_glyph_id(bytes: &[u8], ch: char) -> Result<Option<u16>, String> {
    let (_flavor, records) = parse_sfnt_directory(bytes)?;
    let cmap = get_table_slice(bytes, &records, b"cmap")
        .ok_or_else(|| "Font missing cmap table".to_string())?;
    let map = extract_best_cmap(cmap)?;
    Ok(map.get(&(ch as u32)).copied())
}

/// Loads `char_map` from PoE2 Lab's `poe2_t2s_glossary.json`.
pub fn load_t2s_char_map_from_glossary(path: &Path) -> Result<HashMap<char, char>, String> {
    let raw = fs::read_to_string(path)
        .map_err(|e| format!("Failed reading glossary JSON {}: {}", path.display(), e))?;
    let val: Value =
        serde_json::from_str(&raw).map_err(|e| format!("Invalid glossary JSON: {}", e))?;
    let mut out = HashMap::new();
    if let Some(obj) = val.get("char_map").and_then(|v| v.as_object()) {
        for (k, v) in obj {
            if let (Some(tc), Some(sc)) = (
                k.chars().next(),
                v.as_str().and_then(|s| s.chars().next()),
            ) {
                if tc != sc {
                    out.insert(tc, sc);
                }
            }
        }
    }
    Ok(out)
}

/// Built-in core PoE2 Traditional→Simplified single-character table (fallback when glossary JSON isn't supplied).
pub fn builtin_poe2_t2s_char_map() -> HashMap<char, char> {
    let pairs = [
        ('體', '体'), ('寶', '宝'), ('聖', '圣'), ('裝', '装'), ('備', '备'),
        ('異', '异'), ('階', '阶'), ('詞', '词'), ('綴', '缀'), ('護', '护'),
        ('閃', '闪'), ('電', '电'), ('點', '点'), ('擊', '击'), ('殺', '杀'),
        ('傷', '伤'), ('藥', '药'), ('劑', '剂'), ('賦', '赋'), ('鑄', '铸'),
        ('鍊', '链'), ('鏈', '链'), ('項', '项'), ('環', '环'), ('劍', '剑'),
        ('錘', '锤'), ('槍', '枪'), ('長', '长'), ('雙', '双'), ('單', '单'),
        ('傳', '传'), ('說', '说'), ('記', '记'), ('誌', '志'), ('圖', '图'),
        ('場', '场'), ('區', '区'), ('域', '域'), ('強', '强'), ('鐵', '铁'),
        ('銀', '银'), ('銅', '铜'), ('鋼', '钢'), ('龍', '龙'), ('鳳', '凤'),
        ('風', '风'), ('雲', '云'), ('霧', '雾'), ('靈', '灵'), ('魂', '魂'),
        ('淵', '渊'), ('獄', '狱'), ('魔', '魔'), ('獸', '兽'), ('戰', '战'),
        ('鬥', '斗'), ('試', '试'), ('煉', '炼'), ('開', '开'), ('關', '关'),
        ('門', '门'), ('鎖', '锁'), ('鑰', '钥'), ('鏡', '镜'), ('幣', '币'),
        ('貨', '货'), ('價', '价'), ('買', '买'), ('賣', '卖'), ('儲', '储'),
        ('倉', '仓'), ('庫', '库'), ('頁', '页'), ('標', '标'), ('簽', '签'),
        ('顯', '显'), ('隱', '隐'), ('過', '过'), ('濾', '滤'), ('聲', '声'),
        ('音', '音'), ('頻', '频'), ('設', '设'), ('置', '置'), ('畫', '画'),
        ('質', '质'), ('效', '效'), ('動', '动'), ('靜', '静'), ('速', '速'),
        ('運', '运'), ('轉', '转'), ('換', '换'), ('還', '还'), ('復', '复'),
        ('複', '复'), ('製', '制'), ('創', '创'), ('建', '建'), ('刪', '删'),
        ('確', '确'), ('認', '认'), ('選', '选'), ('擇', '择'), ('無', '无'),
        ('萬', '万'), ('億', '亿'), ('個', '个'), ('為', '为'), ('與', '与'),
        ('於', '于'), ('從', '从'), ('來', '来'), ('時', '时'), ('間', '间'),
        ('後', '后'), ('發', '发'), ('現', '现'), ('經', '经'), ('驗', '验'),
        ('級', '级'), ('數', '数'), ('額', '额'), ('滿', '满'), ('減', '减'),
        ('額', '额'), ('機', '机'), ('會', '会'), ('能', '能'), ('氣', '气'),
        ('熱', '热'), ('燒', '烧'), ('凍', '冻'), ('緩', '缓'), ('暈', '晕'),
        ('癱', '瘫'), ('瘓', '痪'), ('詛', '诅'), ('咒', '咒'), ('預', '预'),
        ('兆', '兆'), ('喚', '唤'), ('驅', '驱'), ('儀', '仪'), ('祭', '祭'),
        ('壇', '坛'), ('遺', '遗'), ('墳', '坟'), ('掘', '掘'), ('礦', '矿'),
        ('島', '岛'), ('嶼', '屿'), ('嶼', '屿'), ('斷', '断'), ('裂', '裂'),
        ('縫', '缝'), ('蝕', '蚀'), ('腐', '腐'), ('潰', '溃'), ('純', '纯'),
        ('粹', '粹'), ('華', '华'), ('麗', '丽'), ('輝', '辉'), ('耀', '耀'),
        ('熾', '炽'), ('凜', '凛'), ('滄', '沧'), ('瀾', '澜'), ('颶', '飓'),
    ];
    let mut m = HashMap::new();
    for (t, s) in pairs {
        if t != s {
            m.insert(t, s);
        }
    }
    m
}

fn build_cmap_format12_subtable(map: &BTreeMap<u32, u16>) -> (Vec<u8>, usize) {
    // Group sequential (cp, gid) runs into (startCharCode, endCharCode, startGlyphID)
    let mut groups: Vec<(u32, u32, u32)> = Vec::new();
    for (&cp, &gid) in map {
        if gid == 0 {
            continue;
        }
        let g32 = gid as u32;
        if let Some(last) = groups.last_mut() {
            if cp == last.1 + 1 && g32 == last.2 + (cp - last.0) {
                last.1 = cp;
                continue;
            }
        }
        groups.push((cp, cp, g32));
    }
    let length = 16u32 + (groups.len() as u32) * 12;
    let mut buf = Vec::with_capacity(length as usize);
    buf.extend_from_slice(&12u16.to_be_bytes());
    buf.extend_from_slice(&0u16.to_be_bytes());
    buf.extend_from_slice(&length.to_be_bytes());
    buf.extend_from_slice(&0u32.to_be_bytes()); // language
    buf.extend_from_slice(&(groups.len() as u32).to_be_bytes());
    for (s, e, g) in &groups {
        buf.extend_from_slice(&s.to_be_bytes());
        buf.extend_from_slice(&e.to_be_bytes());
        buf.extend_from_slice(&g.to_be_bytes());
    }
    (buf, groups.len())
}

enum Fmt4Seg {
    Delta { start: u16, end: u16, delta: i16 },
    Array { start: u16, end: u16, glyphs: Vec<u16> },
}

fn build_cmap_format4_subtable(map: &BTreeMap<u32, u16>) -> (Vec<u8>, usize) {
    // First coalesce contiguous delta runs in BMP (< 0xFFFF)
    let bmp: Vec<(u16, u16)> = map
        .iter()
        .filter(|(&cp, &g)| cp < 0xFFFF && g != 0)
        .map(|(&cp, &g)| (cp as u16, g))
        .collect();

    let mut delta_runs: Vec<(u16, u16, i16)> = Vec::new();
    for &(cp, gid) in &bmp {
        let delta = gid.wrapping_sub(cp) as i16;
        if let Some(last) = delta_runs.last_mut() {
            if cp == last.1 + 1 && delta == last.2 {
                last.1 = cp;
                continue;
            }
        }
        delta_runs.push((cp, cp, delta));
    }

    // Merge consecutive small runs (len <= 3) with small gaps (<= 2) into glyphIdArray segments
    // so the Format 4 subtable stays compact and ALWAYS fits inside u16 length (<= 65535 bytes)!
    let mut segs: Vec<Fmt4Seg> = Vec::new();
    let mut i = 0usize;
    while i < delta_runs.len() {
        let (s0, e0, d0) = delta_runs[i];
        let run_len0 = (e0 - s0) as usize + 1;
        if run_len0 >= 4 {
            segs.push(Fmt4Seg::Delta {
                start: s0,
                end: e0,
                delta: d0,
            });
            i += 1;
            continue;
        }
        // Check if next run is adjacent or within gap <= 2 and also short
        let mut j = i;
        while j + 1 < delta_runs.len() {
            let (_s_cur, e_cur, _) = delta_runs[j];
            let (s_nxt, e_nxt, _) = delta_runs[j + 1];
            let gap = s_nxt.saturating_sub(e_cur + 1);
            let next_len = (e_nxt - s_nxt) as usize + 1;
            if gap <= 2 && next_len <= 4 {
                j += 1;
            } else {
                break;
            }
        }
        if j == i {
            segs.push(Fmt4Seg::Delta {
                start: s0,
                end: e0,
                delta: d0,
            });
            i += 1;
        } else {
            let start = delta_runs[i].0;
            let end = delta_runs[j].1;
            let span = (end - start) as usize + 1;
            let mut glyphs = vec![0u16; span];
            for &(rs, re, rd) in &delta_runs[i..=j] {
                for cp in rs..=re {
                    glyphs[(cp - start) as usize] = cp.wrapping_add(rd as u16);
                }
            }
            segs.push(Fmt4Seg::Array { start, end, glyphs });
            i = j + 1;
        }
    }

    // Safety cap: Format 4 length is u16 (max 65535 bytes). Compute byte size and drop tail non-essential if needed.
    let calc_len = |slice: &[Fmt4Seg]| -> usize {
        let sc = slice.len() + 1; // +1 for 0xFFFF sentinel
        let array_words: usize = slice
            .iter()
            .map(|s| match s {
                Fmt4Seg::Delta { .. } => 0,
                Fmt4Seg::Array { glyphs, .. } => glyphs.len(),
            })
            .sum();
        16 + sc * 8 + array_words * 2
    };
    while calc_len(&segs) > 65530 && !segs.is_empty() {
        segs.pop();
    }

    let seg_count = segs.len() + 1;
    let seg_count_x2 = (seg_count * 2) as u16;
    let mut max_pow2 = 1u16;
    let mut entry_selector = 0u16;
    while (max_pow2 << 1) <= seg_count as u16 {
        max_pow2 <<= 1;
        entry_selector += 1;
    }
    let search_range = max_pow2 * 2;
    let range_shift = seg_count_x2.saturating_sub(search_range);

    let mut end_codes: Vec<u16> = Vec::with_capacity(seg_count);
    let mut start_codes: Vec<u16> = Vec::with_capacity(seg_count);
    let mut id_deltas: Vec<i16> = Vec::with_capacity(seg_count);
    let mut id_range_offsets: Vec<u16> = Vec::with_capacity(seg_count);
    let mut glyph_array: Vec<u16> = Vec::new();

    for (idx, seg) in segs.iter().enumerate() {
        match seg {
            Fmt4Seg::Delta { start, end, delta } => {
                start_codes.push(*start);
                end_codes.push(*end);
                id_deltas.push(*delta);
                id_range_offsets.push(0);
            }
            Fmt4Seg::Array { start, end, glyphs } => {
                start_codes.push(*start);
                end_codes.push(*end);
                id_deltas.push(0);
                // Distance in bytes from this idRangeOffset entry to the start of its glyphs in glyphIdArray
                let remaining_ro_words = seg_count - idx;
                let byte_off = (remaining_ro_words + glyph_array.len()) * 2;
                id_range_offsets.push(byte_off as u16);
                glyph_array.extend_from_slice(glyphs);
            }
        }
    }
    // Sentinel segment 0xFFFF
    start_codes.push(0xFFFF);
    end_codes.push(0xFFFF);
    id_deltas.push(1);
    id_range_offsets.push(0);

    let total_len = (16 + seg_count * 8 + glyph_array.len() * 2) as u16;
    let mut buf = Vec::with_capacity(total_len as usize);
    buf.extend_from_slice(&4u16.to_be_bytes());
    buf.extend_from_slice(&total_len.to_be_bytes());
    buf.extend_from_slice(&0u16.to_be_bytes()); // language
    buf.extend_from_slice(&seg_count_x2.to_be_bytes());
    buf.extend_from_slice(&search_range.to_be_bytes());
    buf.extend_from_slice(&entry_selector.to_be_bytes());
    buf.extend_from_slice(&range_shift.to_be_bytes());
    for v in &end_codes {
        buf.extend_from_slice(&v.to_be_bytes());
    }
    buf.extend_from_slice(&0u16.to_be_bytes()); // reservedPad
    for v in &start_codes {
        buf.extend_from_slice(&v.to_be_bytes());
    }
    for v in &id_deltas {
        buf.extend_from_slice(&v.to_be_bytes());
    }
    for v in &id_range_offsets {
        buf.extend_from_slice(&v.to_be_bytes());
    }
    for v in &glyph_array {
        buf.extend_from_slice(&v.to_be_bytes());
    }
    (buf, seg_count)
}

fn build_complete_cmap_table(map: &BTreeMap<u32, u16>) -> (Vec<u8>, usize, usize) {
    let (fmt4, f4_segs) = build_cmap_format4_subtable(map);
    let (fmt12, f12_groups) = build_cmap_format12_subtable(map);

    // 4 encoding records sharing Format 4 & Format 12 subtables:
    // (0, 3) Unicode BMP -> fmt4
    // (0, 4) Unicode Full -> fmt12
    // (3, 1) Windows BMP -> fmt4
    // (3, 10) Windows UCS-4 -> fmt12
    let header_len = 4u32 + 4 * 8;
    let fmt4_off = header_len;
    let fmt4_padded_len = (fmt4.len() + 3) & !3;
    let fmt12_off = fmt4_off + fmt4_padded_len as u32;

    let mut out = Vec::with_capacity(fmt12_off as usize + fmt12.len());
    out.extend_from_slice(&0u16.to_be_bytes()); // version
    out.extend_from_slice(&4u16.to_be_bytes()); // numTables
    let encs: [(u16, u16, u32); 4] = [
        (0, 3, fmt4_off),
        (0, 4, fmt12_off),
        (3, 1, fmt4_off),
        (3, 10, fmt12_off),
    ];
    for (p, e, off) in encs {
        out.extend_from_slice(&p.to_be_bytes());
        out.extend_from_slice(&e.to_be_bytes());
        out.extend_from_slice(&off.to_be_bytes());
    }
    out.extend_from_slice(&fmt4);
    while out.len() < fmt12_off as usize {
        out.push(0);
    }
    out.extend_from_slice(&fmt12);
    (out, f4_segs, f12_groups)
}

fn assemble_sfnt(flavor: [u8; 4], mut tables: Vec<([u8; 4], Vec<u8>)>) -> Result<Vec<u8>, String> {
    // OpenType spec requires table records sorted ascending by 4-byte ASCII tag!
    tables.sort_by_key(|(tag, _)| *tag);
    let num_tables = tables.len() as u16;
    if num_tables == 0 {
        return Err("Cannot assemble SFNT with zero tables".into());
    }

    let mut max_pow2 = 1u16;
    let mut entry_selector = 0u16;
    while (max_pow2 << 1) <= num_tables {
        max_pow2 <<= 1;
        entry_selector += 1;
    }
    let search_range = max_pow2 * 16;
    let range_shift = num_tables * 16 - search_range;

    let dir_size = 12usize + (num_tables as usize) * 16;
    let mut cur_offset = (dir_size + 3) & !3;
    let mut records: Vec<(SfntTableRecord, usize)> = Vec::with_capacity(tables.len());
    let mut head_offset_in_file: Option<usize> = None;

    for (idx, (tag, data)) in tables.iter_mut().enumerate() {
        if tag == b"head" {
            if data.len() < 12 {
                return Err("SFNT head table too short".into());
            }
            data[8..12].fill(0);
            head_offset_in_file = Some(cur_offset);
        }
        let checksum = calc_sfnt_table_checksum(data);
        let length = data.len() as u32;
        records.push((
            SfntTableRecord {
                tag: *tag,
                checksum,
                offset: cur_offset as u32,
                length,
            },
            idx,
        ));
        cur_offset += (data.len() + 3) & !3;
    }

    let mut out = Vec::with_capacity(cur_offset);
    out.extend_from_slice(&flavor);
    out.extend_from_slice(&num_tables.to_be_bytes());
    out.extend_from_slice(&search_range.to_be_bytes());
    out.extend_from_slice(&entry_selector.to_be_bytes());
    out.extend_from_slice(&range_shift.to_be_bytes());

    for (rec, _) in &records {
        out.extend_from_slice(&rec.tag);
        out.extend_from_slice(&rec.checksum.to_be_bytes());
        out.extend_from_slice(&rec.offset.to_be_bytes());
        out.extend_from_slice(&rec.length.to_be_bytes());
    }
    while out.len() < (dir_size + 3) & !3 {
        out.push(0);
    }
    for (_, idx) in &records {
        let data = &tables[*idx].1;
        out.extend_from_slice(data);
        while out.len() % 4 != 0 {
            out.push(0);
        }
    }

    if let Some(h_off) = head_offset_in_file {
        let whole_sum = calc_sfnt_table_checksum(&out);
        let adj = 0xB1B0_AFBAu32.wrapping_sub(whole_sum);
        out[h_off + 8..h_off + 12].copy_from_slice(&adj.to_be_bytes());
    }
    Ok(out)
}

/// Universal Dynamic `cmap` Traditional→Simplified Remapper.
///
/// Takes ANY `.ttf` binary + a Traditional→Simplified character map (from `poe2_t2s_glossary.json`
/// or `builtin_poe2_t2s_char_map()`), remaps Traditional Unicode codepoints in `cmap` Format 12 & 4
/// directly to their Simplified glyph IDs, recalculates all OpenType checksums + `head.checkSumAdjustment`,
/// and returns a valid clean-room Pseudo-SC `.ttf`!
pub fn remap_ttf_traditional_to_simplified(
    ttf_bytes: &[u8],
    t2s_map: &HashMap<char, char>,
) -> Result<(Vec<u8>, FontRemapReport), String> {
    let (flavor, records) = parse_sfnt_directory(ttf_bytes)?;
    let cmap_slice = get_table_slice(ttf_bytes, &records, b"cmap")
        .ok_or_else(|| "Input TTF is missing a cmap table".to_string())?;
    let mut map = extract_best_cmap(cmap_slice)?;

    let mut remapped_count = 0usize;
    let mut skipped_missing_simp = 0usize;
    for (&trad_ch, &simp_ch) in t2s_map {
        if trad_ch == simp_ch {
            continue;
        }
        if let Some(&simp_gid) = map.get(&(simp_ch as u32)) {
            if simp_gid != 0 {
                map.insert(trad_ch as u32, simp_gid);
                remapped_count += 1;
            } else {
                skipped_missing_simp += 1;
            }
        } else {
            skipped_missing_simp += 1;
        }
    }

    let (new_cmap, f4_segs, f12_groups) = build_complete_cmap_table(&map);
    let mut rebuilt_tables: Vec<([u8; 4], Vec<u8>)> = Vec::with_capacity(records.len());
    for rec in &records {
        if &rec.tag == b"cmap" {
            rebuilt_tables.push((*b"cmap", new_cmap.clone()));
        } else {
            let start = rec.offset as usize;
            let end = start + rec.length as usize;
            rebuilt_tables.push((rec.tag, ttf_bytes[start..end].to_vec()));
        }
    }

    let out_bytes = assemble_sfnt(flavor, rebuilt_tables)?;
    let checksum_valid = verify_sfnt_checksums(&out_bytes)?;

    Ok((
        out_bytes.clone(),
        FontRemapReport {
            remapped_count,
            skipped_missing_simp,
            total_mappings_checked: t2s_map.len(),
            format4_segments: f4_segs,
            format12_groups: f12_groups,
            checksum_valid,
            output_size_bytes: out_bytes.len(),
        },
    ))
}

// =========================================================================
// 2. In-Place UTF-16LE BOM + CRLF XML Patcher (uisettings*.xml)
// =========================================================================

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct UiSettingsFontPatchConfig {
    /// Custom font id registered in `<InstalledFont id="...">`, default `"PoE2LabCustomFont"`.
    #[serde(default = "default_font_id")]
    pub installed_font_id: String,
    /// Virtual path inside bundle, default `"Art/2DArt/Fonts/poe2lab_custom.ttf"`.
    #[serde(default = "default_font_vpath")]
    pub font_vpath: String,
    /// Font family/typeface name applied to `<Font typeface="...">`.
    #[serde(default = "default_font_id")]
    pub typeface_name: String,
    /// Global UI font scale multiplier (e.g. `1.0`, `1.1`, `0.92`).
    #[serde(default = "default_scale")]
    pub ui_scale: f32,
    /// Tooltip / item popup font scale multiplier.
    #[serde(default = "default_scale")]
    pub tooltip_scale: f32,
    /// Quad stash / stack count font scale multiplier.
    #[serde(default = "default_scale")]
    pub quad_stash_scale: f32,
    /// `ItemPopupAdditionalLineSpacing` integer delta.
    #[serde(default)]
    pub line_spacing: i32,
}

fn default_font_id() -> String {
    "PoE2LabCustomFont".to_string()
}
fn default_font_vpath() -> String {
    "Art/2DArt/Fonts/poe2lab_custom.ttf".to_string()
}
fn default_scale() -> f32 {
    1.0
}

impl Default for UiSettingsFontPatchConfig {
    fn default() -> Self {
        Self {
            installed_font_id: default_font_id(),
            font_vpath: default_font_vpath(),
            typeface_name: default_font_id(),
            ui_scale: 1.0,
            tooltip_scale: 1.0,
            quad_stash_scale: 1.0,
            line_spacing: 0,
        }
    }
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct UiSettingsPatchReport {
    pub installed_font_updated: bool,
    pub fallback_fonts_updated: usize,
    pub font_nodes_scaled: usize,
    pub line_spacing_updated: bool,
    pub preserved_wegame_filter_colour: bool,
    pub preserved_markup_colours: bool,
    pub preserved_combobox: bool,
    pub output_bytes_len: usize,
}

pub fn decode_utf16le_or_utf8(raw: &[u8]) -> String {
    if raw.len() >= 2 && raw[0] == 0xFF && raw[1] == 0xFE {
        let units: Vec<u16> = raw[2..]
            .chunks_exact(2)
            .map(|c| u16::from_le_bytes([c[0], c[1]]))
            .collect();
        return String::from_utf16_lossy(&units);
    }
    if raw.len() >= 3 && raw[0] == 0xEF && raw[1] == 0xBB && raw[2] == 0xBF {
        return String::from_utf8_lossy(&raw[3..]).into_owned();
    }
    // Heuristic: UTF-16LE without BOM has many 0x00 high bytes
    if raw.len() >= 4 && raw[1] == 0x00 && raw[3] == 0x00 {
        let units: Vec<u16> = raw
            .chunks_exact(2)
            .map(|c| u16::from_le_bytes([c[0], c[1]]))
            .collect();
        return String::from_utf16_lossy(&units);
    }
    String::from_utf8_lossy(raw).into_owned()
}

pub fn encode_utf16le_bom_crlf(text: &str) -> Vec<u8> {
    let normalized = text.replace("\r\n", "\n").replace('\r', "\n").replace('\n', "\r\n");
    let mut out = Vec::with_capacity(2 + normalized.len() * 2);
    out.extend_from_slice(&[0xFF, 0xFE]);
    for u in normalized.encode_utf16() {
        out.extend_from_slice(&u.to_le_bytes());
    }
    out
}

/// Surgically patches `uisettings.xml`, `uisettings.tencent.xml`, or `uisettings.traditional chinese.xml`
/// in-place, preserving 100% of `WeGameFilterColour`, `MarkupColours`, `ComboBox`, and all other sections,
/// outputting UTF-16LE BOM + CRLF!
pub fn patch_uisettings_xml(
    raw_xml_bytes: &[u8],
    cfg: &UiSettingsFontPatchConfig,
) -> Result<(Vec<u8>, UiSettingsPatchReport), String> {
    let mut xml = decode_utf16le_or_utf8(raw_xml_bytes);
    if !xml.contains('<') {
        return Err("Invalid uisettings XML input".into());
    }

    let font_id = cfg.installed_font_id.trim();
    let vpath = cfg.font_vpath.trim();
    let typeface = cfg.typeface_name.trim();

    // 1) Surgically insert or update <InstalledFont id="PoE2LabCustomFont" ... value="Art/2DArt/Fonts/poe2lab_custom.ttf"/>
    let installed_tag = format!(
        "<InstalledFont id=\"{}\" value=\"{}\"/>",
        font_id, vpath
    );
    let re_existing_inst = Regex::new(&format!(
        r#"<InstalledFont\b[^>]*\bid="{}"[^>]*/>"#,
        regex::escape(font_id)
    ))
    .unwrap();
    let installed_font_updated = if re_existing_inst.is_match(&xml) {
        xml = re_existing_inst
            .replace_all(&xml, installed_tag.as_str())
            .into_owned();
        true
    } else if let Some(pos) = xml.find("<InstalledFont ") {
        let insertion = format!("{}\n\t\t", installed_tag);
        xml.insert_str(pos, &insertion);
        true
    } else if let Some(pos) = xml.find("</InstalledFonts>") {
        let insertion = format!("\t{}\n", installed_tag);
        xml.insert_str(pos, &insertion);
        true
    } else {
        false
    };

    // 2) Surgically update <FallbackFont id="CJK|Any" ... value="..."/>
    let mut fallback_fonts_updated = 0usize;
    let re_fallback =
        Regex::new(r#"(<FallbackFont\b[^>]*\bid="(?:CJK|Any)"[^>]*\bvalue=")([^"]*)("[^>]*/>)"#)
            .unwrap();
    xml = re_fallback
        .replace_all(&xml, |caps: &regex::Captures| {
            fallback_fonts_updated += 1;
            format!("{}{}{}", &caps[1], typeface, &caps[3])
        })
        .into_owned();

    // Also handle `<FallbackFont id="CJK|Any" typeface="..."/>` variant
    let re_fallback_tf = Regex::new(
        r#"(<FallbackFont\b[^>]*\bid="(?:CJK|Any)"[^>]*\btypeface=")([^"]*)("[^>]*/>)"#,
    )
    .unwrap();
    xml = re_fallback_tf
        .replace_all(&xml, |caps: &regex::Captures| {
            fallback_fonts_updated += 1;
            format!("{}{}{}", &caps[1], typeface, &caps[3])
        })
        .into_owned();

    // 3) Surgically update <Font ... typeface="..." size="..."/> applying ui_scale / tooltip_scale / quad_stash_scale
    let mut font_nodes_scaled = 0usize;
    let re_font_node = Regex::new(r#"<Font\b[^>]*/>"#).unwrap();
    let re_tf_attr = Regex::new(r#"\btypeface="[^"]*""#).unwrap();
    let re_sz_attr = Regex::new(r#"\bsize="(\d+(?:\.\d+)?)""#).unwrap();
    let re_id_attr = Regex::new(r#"\bid="([^"]*)""#).unwrap();

    xml = re_font_node
        .replace_all(&xml, |caps: &regex::Captures| {
            let mut node = caps[0].to_string();
            let id_lower = re_id_attr
                .captures(&node)
                .and_then(|c| c.get(1))
                .map(|m| m.as_str().to_ascii_lowercase())
                .unwrap_or_default();

            let scale = if id_lower.contains("quad") || id_lower.contains("stack") || id_lower.contains("stash") {
                cfg.quad_stash_scale
            } else if id_lower.contains("tooltip") || id_lower.contains("popup") || id_lower.contains("hover") || id_lower.contains("item") {
                cfg.tooltip_scale
            } else {
                cfg.ui_scale
            };

            if re_tf_attr.is_match(&node) {
                node = re_tf_attr
                    .replace(&node, format!("typeface=\"{}\"", typeface).as_str())
                    .into_owned();
            }
            if let Some(sz_cap) = re_sz_attr.captures(&node) {
                if let Ok(orig_sz) = sz_cap[1].parse::<f32>() {
                    let scaled = (orig_sz * scale.clamp(0.5, 2.0)).round().clamp(8.0, 96.0) as i32;
                    node = re_sz_attr
                        .replace(&node, format!("size=\"{}\"", scaled).as_str())
                        .into_owned();
                }
            }
            font_nodes_scaled += 1;
            node
        })
        .into_owned();

    // 4) Update ItemPopupAdditionalLineSpacing if present
    let re_spacing = Regex::new(
        r#"(<(?:Prop|Int|Property)\b[^>]*\bid="ItemPopupAdditionalLineSpacing"[^>]*\bvalue=")([^"]*)("[^>]*/>)"#,
    )
    .unwrap();
    let mut line_spacing_updated = false;
    if re_spacing.is_match(&xml) {
        xml = re_spacing
            .replace_all(&xml, |caps: &regex::Captures| {
                line_spacing_updated = true;
                format!("{}{}{}", &caps[1], cfg.line_spacing, &caps[3])
            })
            .into_owned();
    }

    let preserved_wegame_filter_colour = xml.contains("WeGameFilterColour");
    let preserved_markup_colours = xml.contains("MarkupColours");
    let preserved_combobox = xml.contains("ComboBox");

    let encoded = encode_utf16le_bom_crlf(&xml);
    Ok((
        encoded.clone(),
        UiSettingsPatchReport {
            installed_font_updated,
            fallback_fonts_updated,
            font_nodes_scaled,
            line_spacing_updated,
            preserved_wegame_filter_colour,
            preserved_markup_colours,
            preserved_combobox,
            output_bytes_len: encoded.len(),
        },
    ))
}

// =========================================================================
// 3. Windows Installed Font Enumerator
// =========================================================================

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct SystemFontEntry {
    pub display_name: String,
    pub file_path: String,
    pub extension: String,
    pub size_bytes: u64,
}

/// Enumerates installed Windows fonts via Registry `SOFTWARE\Microsoft\Windows NT\CurrentVersion\Fonts`
/// + `C:\Windows\Fonts` & `%LOCALAPPDATA%\Microsoft\Windows\Fonts`.
pub fn enumerate_windows_fonts() -> Vec<SystemFontEntry> {
    let mut by_path: BTreeMap<String, SystemFontEntry> = BTreeMap::new();
    let win_fonts_dir = PathBuf::from(r"C:\Windows\Fonts");
    let user_fonts_dir = std::env::var("LOCALAPPDATA")
        .ok()
        .map(|d| PathBuf::from(d).join(r"Microsoft\Windows\Fonts"));

    #[cfg(windows)]
    {
        use windows_sys::Win32::System::Registry::{
            RegCloseKey, RegEnumValueW, RegOpenKeyExW, HKEY, HKEY_CURRENT_USER, HKEY_LOCAL_MACHINE,
            KEY_READ, REG_SZ,
        };

        let subkey_utf16: Vec<u16> = "SOFTWARE\\Microsoft\\Windows NT\\CurrentVersion\\Fonts\0"
            .encode_utf16()
            .collect();

        for (root, base_dir) in [
            (HKEY_LOCAL_MACHINE, Some(win_fonts_dir.clone())),
            (HKEY_CURRENT_USER, user_fonts_dir.clone()),
        ] {
            let mut hkey: HKEY = std::ptr::null_mut();
            let status = unsafe {
                RegOpenKeyExW(root, subkey_utf16.as_ptr(), 0, KEY_READ, &mut hkey)
            };
            if status != 0 {
                continue;
            }
            let mut idx = 0u32;
            loop {
                let mut name_buf = [0u16; 512];
                let mut name_len = name_buf.len() as u32;
                let mut data_buf = [0u8; 1024];
                let mut data_len = data_buf.len() as u32;
                let mut val_type = 0u32;

                let rc = unsafe {
                    RegEnumValueW(
                        hkey,
                        idx,
                        name_buf.as_mut_ptr(),
                        &mut name_len,
                        std::ptr::null_mut(),
                        &mut val_type,
                        data_buf.as_mut_ptr(),
                        &mut data_len,
                    )
                };
                if rc != 0 {
                    break;
                }
                idx += 1;
                if val_type != REG_SZ {
                    continue;
                }
                let display_name = String::from_utf16_lossy(&name_buf[..name_len as usize]);
                let raw_val_u16: Vec<u16> = data_buf[..data_len as usize]
                    .chunks_exact(2)
                    .map(|c| u16::from_le_bytes([c[0], c[1]]))
                    .collect();
                let val_str = String::from_utf16_lossy(&raw_val_u16)
                    .trim_matches('\0')
                    .trim()
                    .to_string();
                if val_str.is_empty() {
                    continue;
                }
                let p = PathBuf::from(&val_str);
                let full_path = if p.is_absolute() {
                    p
                } else if let Some(ref bd) = base_dir {
                    bd.join(&val_str)
                } else {
                    win_fonts_dir.join(&val_str)
                };
                let ext = full_path
                    .extension()
                    .and_then(|e| e.to_str())
                    .unwrap_or("")
                    .to_ascii_lowercase();
                if !matches!(ext.as_str(), "ttf" | "otf" | "ttc") {
                    continue;
                }
                if let Ok(meta) = fs::metadata(&full_path) {
                    let key = full_path.to_string_lossy().to_ascii_lowercase();
                    by_path.insert(
                        key,
                        SystemFontEntry {
                            display_name,
                            file_path: full_path.to_string_lossy().into_owned(),
                            extension: ext,
                            size_bytes: meta.len(),
                        },
                    );
                }
            }
            unsafe {
                RegCloseKey(hkey);
            }
        }
    }

    // Fallback/supplement directory scan for C:\Windows\Fonts & user fonts
    for dir_opt in [Some(win_fonts_dir), user_fonts_dir] {
        let Some(dir) = dir_opt else { continue };
        if let Ok(rd) = fs::read_dir(&dir) {
            for ent in rd.flatten() {
                let p = ent.path();
                let ext = p
                    .extension()
                    .and_then(|e| e.to_str())
                    .unwrap_or("")
                    .to_ascii_lowercase();
                if !matches!(ext.as_str(), "ttf" | "otf" | "ttc") {
                    continue;
                }
                let key = p.to_string_lossy().to_ascii_lowercase();
                by_path.entry(key).or_insert_with(|| SystemFontEntry {
                    display_name: p
                        .file_stem()
                        .and_then(|s| s.to_str())
                        .unwrap_or("Unknown")
                        .to_string(),
                    file_path: p.to_string_lossy().into_owned(),
                    extension: ext,
                    size_bytes: ent.metadata().map(|m| m.len()).unwrap_or(0),
                });
            }
        }
    }

    by_path.into_values().collect()
}

// =========================================================================
// 4. PoE2 1.0 Real INI Performance Engine
// =========================================================================

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum IniPerfPreset {
    Balanced,
    HighFps,
    UltraPotatoJuiced,
    Custom,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct Poe2IniPerfConfig {
    pub preset: IniPerfPreset,
    pub use_dynamic_particle_culling2: bool,
    pub framerate_limit_enabled: bool,
    pub framerate_limit: u32,
    pub background_framerate_limit_enabled: bool,
    pub background_framerate_limit: u32,
    pub engine_multithreading_mode: String, // "enabled"
    pub hide_all_filtered_ground_items: bool,
    pub light_quality: u8,                  // 0..=2
    pub screenspace_effects: u8,            // 0..=2
    pub time_manipulation_effects: bool,
    pub reduce_user_interface_animations: bool,
    pub show_enemy_mini_life_bars: bool,
    pub show_ally_mini_life_bars: bool,
}

impl Poe2IniPerfConfig {
    pub fn from_preset(preset: IniPerfPreset) -> Self {
        match preset {
            IniPerfPreset::Balanced => Self {
                preset,
                use_dynamic_particle_culling2: true,
                framerate_limit_enabled: true,
                framerate_limit: 144,
                background_framerate_limit_enabled: true,
                background_framerate_limit: 30,
                engine_multithreading_mode: "enabled".into(),
                hide_all_filtered_ground_items: true,
                light_quality: 1,
                screenspace_effects: 1,
                time_manipulation_effects: false,
                reduce_user_interface_animations: false,
                show_enemy_mini_life_bars: true,
                show_ally_mini_life_bars: false,
            },
            IniPerfPreset::HighFps => Self {
                preset,
                use_dynamic_particle_culling2: true,
                framerate_limit_enabled: true,
                framerate_limit: 120,
                background_framerate_limit_enabled: true,
                background_framerate_limit: 20,
                engine_multithreading_mode: "enabled".into(),
                hide_all_filtered_ground_items: true,
                light_quality: 0,
                screenspace_effects: 0,
                time_manipulation_effects: false,
                reduce_user_interface_animations: true,
                show_enemy_mini_life_bars: false,
                show_ally_mini_life_bars: false,
            },
            IniPerfPreset::UltraPotatoJuiced => Self {
                preset,
                use_dynamic_particle_culling2: true,
                framerate_limit_enabled: true,
                framerate_limit: 60,
                background_framerate_limit_enabled: true,
                background_framerate_limit: 15,
                engine_multithreading_mode: "enabled".into(),
                hide_all_filtered_ground_items: true,
                light_quality: 0,
                screenspace_effects: 0,
                time_manipulation_effects: false,
                reduce_user_interface_animations: true,
                show_enemy_mini_life_bars: false,
                show_ally_mini_life_bars: false,
            },
            IniPerfPreset::Custom => Self::from_preset(IniPerfPreset::HighFps),
        }
    }
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct IniPatchReport {
    pub ini_path: String,
    pub backup_path: String,
    pub keys_updated: usize,
    pub keys_inserted: usize,
}

/// Detects both Global `poe2_production_Config.ini` and CN `poe2_production1_tc_Config.ini`.
pub fn detect_poe2_ini_paths(poe2_docs_dir: &Path) -> Vec<PathBuf> {
    let candidates = [
        poe2_docs_dir.join("poe2_production_Config.ini"),
        poe2_docs_dir.join("poe2_production1_tc_Config.ini"),
    ];
    candidates.into_iter().filter(|p| p.is_file()).collect()
}

/// Non-destructive section-aware INI merger (pure string transform) preserving comments & unrelated keys.
pub fn merge_poe2_ini_text(raw_ini: &str, cfg: &Poe2IniPerfConfig) -> (String, usize, usize) {
    let mut desired: BTreeMap<String, Vec<(&'static str, String)>> = BTreeMap::new();
    desired.insert(
        "DISPLAY".to_string(),
        vec![
            (
                "use_dynamic_particle_culling2",
                cfg.use_dynamic_particle_culling2.to_string(),
            ),
            (
                "framerate_limit_enabled",
                cfg.framerate_limit_enabled.to_string(),
            ),
            ("framerate_limit", cfg.framerate_limit.to_string()),
            (
                "background_framerate_limit_enabled",
                cfg.background_framerate_limit_enabled.to_string(),
            ),
            (
                "background_framerate_limit",
                cfg.background_framerate_limit.to_string(),
            ),
            (
                "engine_multithreading_mode",
                cfg.engine_multithreading_mode.clone(),
            ),
            ("light_quality", cfg.light_quality.to_string()),
            ("screenspace_effects", cfg.screenspace_effects.to_string()),
            (
                "time_manipulation_effects",
                cfg.time_manipulation_effects.to_string(),
            ),
        ],
    );
    desired.insert(
        "UI".to_string(),
        vec![
            (
                "hide_all_filtered_ground_items",
                cfg.hide_all_filtered_ground_items.to_string(),
            ),
            (
                "reduce_user_interface_animations",
                cfg.reduce_user_interface_animations.to_string(),
            ),
            (
                "show_enemy_mini_life_bars",
                cfg.show_enemy_mini_life_bars.to_string(),
            ),
            (
                "show_ally_mini_life_bars",
                cfg.show_ally_mini_life_bars.to_string(),
            ),
        ],
    );

    let mut applied: HashMap<(String, String), bool> = HashMap::new();
    let mut current_section = String::new();
    let mut out_lines: Vec<String> = Vec::new();
    let mut keys_updated = 0usize;
    let mut keys_inserted = 0usize;

    let flush_missing_in_section = |sec: &str,
                                    out: &mut Vec<String>,
                                    applied_map: &mut HashMap<(String, String), bool>,
                                    inserted_cnt: &mut usize| {
        if let Some(kv_list) = desired.get(sec) {
            for (k, v) in kv_list {
                let key_tuple = (sec.to_string(), (*k).to_string());
                if !applied_map.contains_key(&key_tuple) {
                    out.push(format!("{}={}", k, v));
                    applied_map.insert(key_tuple, true);
                    *inserted_cnt += 1;
                }
            }
        }
    };

    for raw_line in raw_ini.lines() {
        let trimmed = raw_line.trim();
        if trimmed.starts_with('[') && trimmed.ends_with(']') && trimmed.len() >= 2 {
            if !current_section.is_empty() {
                flush_missing_in_section(
                    &current_section,
                    &mut out_lines,
                    &mut applied,
                    &mut keys_inserted,
                );
            }
            current_section = trimmed[1..trimmed.len() - 1].trim().to_ascii_uppercase();
            out_lines.push(raw_line.to_string());
            continue;
        }
        if !trimmed.is_empty() && !trimmed.starts_with('#') && !trimmed.starts_with(';') {
            if let Some((k, _v)) = trimmed.split_once('=') {
                let k_trim = k.trim();
                if let Some(kv_list) = desired.get(&current_section) {
                    if let Some((_, new_val)) =
                        kv_list.iter().find(|(dk, _)| dk.eq_ignore_ascii_case(k_trim))
                    {
                        out_lines.push(format!("{}={}", k_trim, new_val));
                        applied.insert((current_section.clone(), k_trim.to_ascii_lowercase()), true);
                        keys_updated += 1;
                        continue;
                    }
                }
            }
        }
        out_lines.push(raw_line.to_string());
    }

    if !current_section.is_empty() {
        flush_missing_in_section(
            &current_section,
            &mut out_lines,
            &mut applied,
            &mut keys_inserted,
        );
    }

    // Append any missing section entirely
    for (sec, kv_list) in &desired {
        let any_written = kv_list
            .iter()
            .any(|(k, _)| applied.contains_key(&(sec.clone(), (*k).to_string())));
        if !any_written {
            if !out_lines.is_empty() && !out_lines.last().unwrap().is_empty() {
                out_lines.push(String::new());
            }
            out_lines.push(format!("[{}]", sec));
            for (k, v) in kv_list {
                out_lines.push(format!("{}={}", k, v));
                keys_inserted += 1;
            }
        }
    }

    (out_lines.join("\r\n") + "\r\n", keys_updated, keys_inserted)
}

/// Applies PoE2 1.0 INI performance settings with automatic `.poe2lab.bak` backup.
pub fn apply_poe2_ini_perf(
    ini_path: &Path,
    cfg: &Poe2IniPerfConfig,
) -> Result<IniPatchReport, String> {
    let orig = fs::read_to_string(ini_path)
        .map_err(|e| format!("Failed reading INI {}: {}", ini_path.display(), e))?;
    let bak_path = PathBuf::from(format!("{}.poe2lab.bak", ini_path.display()));
    if !bak_path.is_file() {
        fs::write(&bak_path, orig.as_bytes())
            .map_err(|e| format!("Failed writing INI backup: {}", e))?;
    }
    let (merged, updated, inserted) = merge_poe2_ini_text(&orig, cfg);
    fs::write(ini_path, merged.as_bytes())
        .map_err(|e| format!("Failed writing INI {}: {}", ini_path.display(), e))?;
    Ok(IniPatchReport {
        ini_path: ini_path.to_string_lossy().into_owned(),
        backup_path: bak_path.to_string_lossy().into_owned(),
        keys_updated: updated,
        keys_inserted: inserted,
    })
}

pub fn restore_poe2_ini_backup(ini_path: &Path) -> Result<bool, String> {
    let bak_path = PathBuf::from(format!("{}.poe2lab.bak", ini_path.display()));
    if !bak_path.is_file() {
        return Ok(false);
    }
    let raw = fs::read(&bak_path).map_err(|e| format!("Failed reading backup: {}", e))?;
    fs::write(ini_path, &raw).map_err(|e| format!("Failed restoring INI: {}", e))?;
    Ok(true)
}

// =========================================================================
// 5. PoE2 1.0 VFX Simplifier (`.ao` v3 AST, `.pet` GPU/CPU, `.env` JSON, 8 BD Presets)
// =========================================================================

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct VfxBdSkillPreset {
    pub id: String,
    pub name: String,
    pub summary: String,
    pub target_path_prefixes: Vec<String>,
    pub recommended_density: f32,
}

/// Built-in 8 laggy PoE2 1.0 BD skill VFX presets.
pub fn list_vfx_bd_presets() -> Vec<VfxBdSkillPreset> {
    vec![
        VfxBdSkillPreset {
            id: "lightning_arrow_rod".into(),
            name: "电箭电杆 (Lightning Arrow / Rod)".into(),
            summary: "削减闪电箭连锁电弧与电杆高频雷暴粒子，保留地面落雷圈边界。".into(),
            target_path_prefixes: vec![
                "metadata/effects/spells/lightning_arrow/".into(),
                "metadata/effects/spells/lightning_rod/".into(),
            ],
            recommended_density: 0.25,
        },
        VfxBdSkillPreset {
            id: "lightning_spear_whirlwind".into(),
            name: "闪电矛旋风 (Lightning Spear / Twister)".into(),
            summary: "精简闪电长矛分裂电弧与旋风持续风尘粒子，团战帧率暴涨。".into(),
            target_path_prefixes: vec![
                "metadata/effects/spells/lightning_spear/".into(),
                "metadata/effects/spells/whirlwind/".into(),
                "metadata/effects/spells/twister/".into(),
            ],
            recommended_density: 0.20,
        },
        VfxBdSkillPreset {
            id: "spark_comet".into(),
            name: "电球冰彗星 (Spark / Comet)".into(),
            summary: "限制满屏电球曳光弹尾迹与冰彗星陨落碎冰雾效，避免显存爆掉。".into(),
            target_path_prefixes: vec![
                "metadata/effects/spells/spark/".into(),
                "metadata/effects/spells/comet/".into(),
                "metadata/effects/spells/cold_comet/".into(),
            ],
            recommended_density: 0.15,
        },
        VfxBdSkillPreset {
            id: "monk_bell_herald".into(),
            name: "武僧古钟捷 (Tempest Bell / Heralds)".into(),
            summary: "收敛敲钟冲击波与冰雷双捷连环炸屏闪光，护眼防掉帧。".into(),
            target_path_prefixes: vec![
                "metadata/effects/spells/tempest_bell/".into(),
                "metadata/effects/spells/herald_of_ice/".into(),
                "metadata/effects/spells/herald_of_thunder/".into(),
            ],
            recommended_density: 0.25,
        },
        VfxBdSkillPreset {
            id: "crossbow_grenades".into(),
            name: "战弩手雷 (Explosive / Gas / Cluster Grenades)".into(),
            summary: "压制连发手雷爆炸火光与厚重烟雾，地面视野更通透。".into(),
            target_path_prefixes: vec![
                "metadata/effects/spells/grenade/".into(),
                "metadata/effects/spells/crossbow_grenade/".into(),
                "metadata/effects/spells/gas_grenade/".into(),
            ],
            recommended_density: 0.20,
        },
        VfxBdSkillPreset {
            id: "minion_dd".into(),
            name: "召唤爆尸 (Arsonist Minions / Detonate Dead)".into(),
            summary: "降低骷髅纵火犯漫天火球与爆尸黑烟密度，告别幻灯片。".into(),
            target_path_prefixes: vec![
                "metadata/effects/spells/detonate_dead/".into(),
                "metadata/effects/spells/skeleton_arsonist/".into(),
                "metadata/effects/spells/flame_wall/".into(),
            ],
            recommended_density: 0.20,
        },
        VfxBdSkillPreset {
            id: "poison_prolif".into(),
            name: "毒气蔓延 (Gas Arrow / Plague Bearer)".into(),
            summary: "将浓密毒雾降至 20% 轮廓保留模式，既不遮怪也不漏看脚下地板。".into(),
            target_path_prefixes: vec![
                "metadata/effects/spells/gas_arrow/".into(),
                "metadata/effects/spells/poison_cloud/".into(),
                "metadata/effects/spells/plague_bearer/".into(),
            ],
            recommended_density: 0.20,
        },
        VfxBdSkillPreset {
            id: "warrior_fissure".into(),
            name: "战士裂地 (Stampede / Volcanic Fissure / Sunder)".into(),
            summary: "清理裂地熔岩飞溅碎片与高频震屏 (ScreenShake)，流畅打击感拉满。".into(),
            target_path_prefixes: vec![
                "metadata/effects/spells/volcanic_fissure/".into(),
                "metadata/effects/spells/sunder/".into(),
                "metadata/effects/spells/stampede/".into(),
            ],
            recommended_density: 0.25,
        },
    ]
}

/// Hard safety gate: STRICTLY NEVER touches `shaders/*.hlsl`, `*.ffx`, or `fogofwar/delirium.fxgraph`!
pub fn is_vfx_path_safe(vpath: &str) -> bool {
    let norm = vpath.replace('\\', "/").to_ascii_lowercase();
    if norm.starts_with("shaders/") || norm.ends_with(".hlsl") || norm.ends_with(".ffx") {
        return false;
    }
    if norm.contains("fogofwar/delirium.fxgraph") || norm.ends_with("delirium.fxgraph") {
        return false;
    }
    true
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct AoTrimConfig {
    pub clear_particles: bool,
    pub clear_trails: bool,
    pub clear_lights: bool,
    pub clear_wind_events: bool,
    pub clear_screen_shake: bool,
    /// ONLY applied under `metadata/effects/` — NEVER under `metadata/monsters/`!
    pub clear_effect_skin_mesh: bool,
}

impl Default for AoTrimConfig {
    fn default() -> Self {
        Self {
            clear_particles: true,
            clear_trails: true,
            clear_lights: true,
            clear_wind_events: true,
            clear_screen_shake: true,
            clear_effect_skin_mesh: false,
        }
    }
}

/// Pure Rust `.ao` v3 safe AST trimmer.
/// ALWAYS preserves top-level `AnimationController` and `client.ClientAnimationController`!
/// Selectively clears `ParticleEffects`, `TrailsEffects`, `Lights`, `WindEvents`, `ScreenShake`,
/// and optional `SkinMesh` ONLY when `vpath` is under `metadata/effects/` (NEVER `metadata/monsters/`!).
pub fn trim_ao_v3(vpath: &str, raw_text: &str, cfg: &AoTrimConfig) -> Result<(String, usize), String> {
    if !is_vfx_path_safe(vpath) {
        return Err(format!("Blocked unsafe VFX path: {}", vpath));
    }
    let norm_path = vpath.replace('\\', "/").to_ascii_lowercase();
    let is_monster_path = norm_path.starts_with("metadata/monsters/");
    let is_effect_path = norm_path.starts_with("metadata/effects/");

    let mut drop_blocks: Vec<&str> = Vec::new();
    if cfg.clear_particles {
        drop_blocks.push("ParticleEffects");
    }
    if cfg.clear_trails {
        drop_blocks.push("TrailsEffects");
    }
    if cfg.clear_lights {
        drop_blocks.push("Lights");
    }
    if cfg.clear_wind_events {
        drop_blocks.push("WindEvents");
    }
    if cfg.clear_screen_shake {
        drop_blocks.push("ScreenShake");
    }
    if cfg.clear_effect_skin_mesh && is_effect_path && !is_monster_path {
        drop_blocks.push("SkinMesh");
    }

    let lines: Vec<&str> = raw_text.lines().collect();
    let mut out: Vec<String> = Vec::with_capacity(lines.len());
    let mut cleared_blocks = 0usize;
    let mut i = 0usize;

    while i < lines.len() {
        let line = lines[i];
        let trim = line.trim();

        // Check if this line opens a top-level block `BlockName` followed by `{` (same line or next line)
        let block_header = trim
            .trim_end_matches('{')
            .trim()
            .split_whitespace()
            .next()
            .unwrap_or("");

        // ALWAYS keep AnimationController & client.ClientAnimationController!
        let is_protected = block_header == "AnimationController"
            || block_header == "client.ClientAnimationController";

        let should_clear = !is_protected && drop_blocks.iter().any(|&b| b == block_header);

        if should_clear {
            // Find matching closing brace
            let mut depth: i32 = 0;
            let mut saw_open = false;
            let mut j = i;
            while j < lines.len() {
                let l = lines[j];
                let mut in_str = false;
                for ch in l.chars() {
                    if ch == '"' {
                        in_str = !in_str;
                    } else if !in_str {
                        if ch == '{' {
                            depth += 1;
                            saw_open = true;
                        } else if ch == '}' {
                            depth -= 1;
                        }
                    }
                }
                if saw_open && depth <= 0 {
                    break;
                }
                if !saw_open && j > i + 1 {
                    break;
                }
                j += 1;
            }
            if saw_open {
                // Keep empty valid block so PoE2 v3 AO parser never errors on missing section
                out.push(format!("{} {{}}", block_header));
                cleared_blocks += 1;
                i = j + 1;
                continue;
            }
        }

        out.push(line.to_string());
        i += 1;
    }

    Ok((out.join("\r\n") + "\r\n", cleared_blocks))
}

#[derive(Debug, Clone, Copy, PartialEq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum PetProcessMode {
    /// Sets GPU JSON `"culling_prio": "Cosmetic"` (official smart culling boost!).
    SmartCulling,
    /// Scales particle emission/count by `0.0..=1.0` (e.g., `0.20` for ground-effect outline-preserving smoke!).
    DensityScale(f32),
    /// Replaces `.pet` with the 4-byte official null (`"0\r\n"` or UTF-16LE `0`).
    OfficialNull,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct PetProcessReport {
    pub is_gpu_json: bool,
    pub modified: bool,
    pub mode_applied: String,
}

fn scale_json_particle_fields(val: &mut Value, scale: f32) -> bool {
    let mut changed = false;
    match val {
        Value::Object(map) => {
            for (k, v) in map.iter_mut() {
                let kl = k.to_ascii_lowercase();
                if matches!(
                    kl.as_str(),
                    "emission_rate"
                        | "max_particles"
                        | "spawn_rate"
                        | "particle_count"
                        | "burst_count"
                        | "rate"
                        | "count"
                ) {
                    if let Some(n) = v.as_f64() {
                        let new_n = (n * (scale as f64)).max(if scale > 0.0 { 1.0 } else { 0.0 });
                        if v.is_i64() || v.is_u64() {
                            *v = Value::from(new_n.round() as i64);
                        } else {
                            *v = Value::from((new_n * 100.0).round() / 100.0);
                        }
                        changed = true;
                    }
                } else {
                    if scale_json_particle_fields(v, scale) {
                        changed = true;
                    }
                }
            }
        }
        Value::Array(arr) => {
            for item in arr.iter_mut() {
                if scale_json_particle_fields(item, scale) {
                    changed = true;
                }
            }
        }
        _ => {}
    }
    changed
}

/// Pure Rust `.pet` dual-gen processor (v4/v5 GPU JSON + v1–v4 CPU curve scaler).
pub fn process_pet_file(
    vpath: &str,
    raw_bytes: &[u8],
    mode: PetProcessMode,
    outline_preserving_ground: bool,
) -> Result<(Vec<u8>, PetProcessReport), String> {
    if !is_vfx_path_safe(vpath) {
        return Err(format!("Blocked unsafe VFX path: {}", vpath));
    }
    let norm = vpath.replace('\\', "/").to_ascii_lowercase();
    let is_ground_hazard = outline_preserving_ground
        && (norm.contains("ground")
            || norm.contains("burning")
            || norm.contains("shocked")
            || norm.contains("chilled")
            || norm.contains("desecrat")
            || norm.contains("caustic")
            || norm.contains("poison_cloud")
            || norm.contains("gas_arrow"));

    // Ground-effect safe mode enforces 20% outline-preserving smoke instead of full nulling!
    let effective_mode = if is_ground_hazard && matches!(mode, PetProcessMode::OfficialNull) {
        PetProcessMode::DensityScale(0.20)
    } else if let PetProcessMode::DensityScale(s) = mode {
        if is_ground_hazard && s < 0.20 {
            PetProcessMode::DensityScale(0.20)
        } else {
            PetProcessMode::DensityScale(s.clamp(0.0, 1.0))
        }
    } else {
        mode
    };

    let was_utf16le = raw_bytes.len() >= 2 && raw_bytes[0] == 0xFF && raw_bytes[1] == 0xFE;
    let text = decode_utf16le_or_utf8(raw_bytes);
    let trimmed = text.trim();

    if matches!(effective_mode, PetProcessMode::OfficialNull) {
        let nulled = if was_utf16le {
            // 4-byte UTF-16LE BOM + '0' (0xFF 0xFE 0x30 0x00)
            vec![0xFF, 0xFE, b'0', 0x00]
        } else {
            b"0\r\n".to_vec()
        };
        return Ok((
            nulled,
            PetProcessReport {
                is_gpu_json: trimmed.starts_with('{'),
                modified: true,
                mode_applied: "official_null".into(),
            },
        ));
    }

    // GPU v4/v5 JSON path
    if trimmed.starts_with('{') {
        let mut json: Value = serde_json::from_str(trimmed)
            .map_err(|e| format!("Invalid GPU .pet JSON {}: {}", vpath, e))?;
        let mut modified = false;
        let mode_label: String;
        match effective_mode {
            PetProcessMode::SmartCulling => {
                if let Some(obj) = json.as_object_mut() {
                    obj.insert("culling_prio".into(), Value::String("Cosmetic".into()));
                    modified = true;
                }
                mode_label = "gpu_smart_culling_cosmetic".into();
            }
            PetProcessMode::DensityScale(scale) => {
                modified = scale_json_particle_fields(&mut json, scale);
                if let Some(obj) = json.as_object_mut() {
                    obj.insert("culling_prio".into(), Value::String("Cosmetic".into()));
                    modified = true;
                }
                mode_label = format!("gpu_density_{:.2}", scale);
            }
            PetProcessMode::OfficialNull => unreachable!(),
        }
        let serialized = serde_json::to_string_pretty(&json)
            .map_err(|e| format!("Failed serializing GPU .pet JSON: {}", e))?;
        let out_bytes = if was_utf16le {
            encode_utf16le_bom_crlf(&serialized)
        } else {
            serialized.into_bytes()
        };
        return Ok((
            out_bytes,
            PetProcessReport {
                is_gpu_json: true,
                modified,
                mode_applied: mode_label,
            },
        ));
    }

    // CPU v1–v4 text curve scaler path
    let scale = match effective_mode {
        PetProcessMode::SmartCulling => 0.45,
        PetProcessMode::DensityScale(s) => s,
        PetProcessMode::OfficialNull => 0.0,
    };
    let re_cpu_curve =
        Regex::new(r#"(?i)^(\s*(?:emission_rate|max_particles|spawn_count|burst_count|rate)\s*[=:]?\s*)(\d+(?:\.\d+)?)(.*)$"#)
            .unwrap();
    let mut modified = false;
    let mut out_lines = Vec::new();
    for line in text.lines() {
        if let Some(caps) = re_cpu_curve.captures(line) {
            if let Ok(v) = caps[2].parse::<f64>() {
                let scaled = (v * scale as f64).max(if scale > 0.0 { 1.0 } else { 0.0 });
                let fmt_val = if caps[2].contains('.') {
                    format!("{:.2}", scaled)
                } else {
                    format!("{}", scaled.round() as i64)
                };
                out_lines.push(format!("{}{}{}", &caps[1], fmt_val, &caps[3]));
                modified = true;
                continue;
            }
        }
        out_lines.push(line.to_string());
    }
    let joined = out_lines.join("\r\n") + "\r\n";
    let out_bytes = if was_utf16le {
        encode_utf16le_bom_crlf(&joined)
    } else {
        joined.into_bytes()
    };
    Ok((
        out_bytes,
        PetProcessReport {
            is_gpu_json: false,
            modified,
            mode_applied: format!("cpu_curve_scale_{:.2}", scale),
        },
    ))
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct EnvOptimizeConfig {
    pub disable_screenspace_fog: bool,
    pub disable_clouds: bool,
    pub disable_player_environment_ao: bool,
    pub disable_rain: bool,
    pub disable_directional_shadows: bool,
    pub disable_global_illumination: bool,
}

impl Default for EnvOptimizeConfig {
    fn default() -> Self {
        Self {
            disable_screenspace_fog: true,
            disable_clouds: true,
            disable_player_environment_ao: true,
            disable_rain: true,
            disable_directional_shadows: true,
            disable_global_illumination: true,
        }
    }
}

/// Pure Rust `.env` JSON optimizer — disables fog/clouds/AO/rain/shadows/GI without ever corrupting JSON!
pub fn optimize_env_json(
    vpath: &str,
    raw_bytes: &[u8],
    cfg: &EnvOptimizeConfig,
) -> Result<(Vec<u8>, usize), String> {
    if !is_vfx_path_safe(vpath) {
        return Err(format!("Blocked unsafe VFX path: {}", vpath));
    }
    let was_utf16le = raw_bytes.len() >= 2 && raw_bytes[0] == 0xFF && raw_bytes[1] == 0xFE;
    let text = decode_utf16le_or_utf8(raw_bytes);
    let mut json: Value = serde_json::from_str(text.trim())
        .map_err(|e| format!("Invalid .env JSON {}: {}", vpath, e))?;
    let mut changes = 0usize;

    if let Some(root) = json.as_object_mut() {
        if cfg.disable_screenspace_fog && root.remove("screenspace_fog").is_some() {
            changes += 1;
        }
        if cfg.disable_clouds && root.remove("clouds").is_some() {
            changes += 1;
        }
        if cfg.disable_rain && root.remove("rain").is_some() {
            changes += 1;
        }
        if cfg.disable_global_illumination && root.remove("global_illumination").is_some() {
            changes += 1;
        }
        if cfg.disable_player_environment_ao {
            if let Some(area) = root.get_mut("area").and_then(|v| v.as_object_mut()) {
                if area.remove("player_environment_ao").is_some() {
                    changes += 1;
                }
            }
        }
        if cfg.disable_directional_shadows {
            if let Some(dl) = root
                .get_mut("directional_light")
                .and_then(|v| v.as_object_mut())
            {
                if dl.contains_key("shadows_enabled") {
                    dl.insert("shadows_enabled".into(), Value::Bool(false));
                    changes += 1;
                }
            }
        }
    }

    let serialized = serde_json::to_string_pretty(&json)
        .map_err(|e| format!("Failed serializing .env JSON: {}", e))?;
    let out_bytes = if was_utf16le {
        encode_utf16le_bom_crlf(&serialized)
    } else {
        serialized.into_bytes()
    };
    Ok((out_bytes, changes))
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct VfxStagingConfig {
    pub ao_config: AoTrimConfig,
    pub pet_mode: PetProcessMode,
    pub env_config: EnvOptimizeConfig,
    /// When true, ground hazard `.pet` files keep minimum 20% density for outline visibility!
    pub outline_preserving_ground_smoke: bool,
    /// Selected BD preset IDs from `list_vfx_bd_presets()` (empty = apply to all staged files).
    #[serde(default)]
    pub enabled_bd_presets: Vec<String>,
}

impl Default for VfxStagingConfig {
    fn default() -> Self {
        Self {
            ao_config: AoTrimConfig::default(),
            pet_mode: PetProcessMode::SmartCulling,
            env_config: EnvOptimizeConfig::default(),
            outline_preserving_ground_smoke: true,
            enabled_bd_presets: Vec::new(),
        }
    }
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct VfxStagingReport {
    pub processed_ao: usize,
    pub processed_pet: usize,
    pub processed_env: usize,
    pub skipped_unsafe: usize,
    pub output_files: Vec<String>,
}

/// Compiles a VFX staging directory from extracted virtual files `(vpath -> raw_bytes)` into `out_stage_dir`.
pub fn compile_vfx_staging(
    extracted_files: &BTreeMap<String, Vec<u8>>,
    out_stage_dir: &Path,
    cfg: &VfxStagingConfig,
) -> Result<VfxStagingReport, String> {
    fs::create_dir_all(out_stage_dir)
        .map_err(|e| format!("Failed creating VFX stage dir: {}", e))?;

    let bd_presets = list_vfx_bd_presets();
    let allowed_prefixes: Vec<String> = if cfg.enabled_bd_presets.is_empty() {
        Vec::new()
    } else {
        bd_presets
            .into_iter()
            .filter(|p| cfg.enabled_bd_presets.contains(&p.id))
            .flat_map(|p| p.target_path_prefixes)
            .collect()
    };

    let mut report = VfxStagingReport {
        processed_ao: 0,
        processed_pet: 0,
        processed_env: 0,
        skipped_unsafe: 0,
        output_files: Vec::new(),
    };

    for (vpath, raw) in extracted_files {
        let norm = vpath.replace('\\', "/").to_ascii_lowercase();
        if !is_vfx_path_safe(&norm) {
            report.skipped_unsafe += 1;
            continue;
        }
        if !allowed_prefixes.is_empty()
            && !norm.ends_with(".env")
            && !allowed_prefixes.iter().any(|pfx| norm.starts_with(pfx))
        {
            continue;
        }

        let maybe_out: Option<Vec<u8>> = if norm.ends_with(".ao") {
            let was_u16 = raw.len() >= 2 && raw[0] == 0xFF && raw[1] == 0xFE;
            let text = decode_utf16le_or_utf8(raw);
            let (trimmed, count) = trim_ao_v3(&norm, &text, &cfg.ao_config)?;
            if count > 0 {
                report.processed_ao += 1;
                Some(if was_u16 {
                    encode_utf16le_bom_crlf(&trimmed)
                } else {
                    trimmed.into_bytes()
                })
            } else {
                None
            }
        } else if norm.ends_with(".pet") {
            let (out, rep) = process_pet_file(
                &norm,
                raw,
                cfg.pet_mode,
                cfg.outline_preserving_ground_smoke,
            )?;
            if rep.modified {
                report.processed_pet += 1;
                Some(out)
            } else {
                None
            }
        } else if norm.ends_with(".env") {
            let (out, changes) = optimize_env_json(&norm, raw, &cfg.env_config)?;
            if changes > 0 {
                report.processed_env += 1;
                Some(out)
            } else {
                None
            }
        } else {
            None
        };

        if let Some(bytes) = maybe_out {
            let dst = out_stage_dir.join(norm.replace('/', std::path::MAIN_SEPARATOR_STR));
            if let Some(parent) = dst.parent() {
                fs::create_dir_all(parent)
                    .map_err(|e| format!("Failed creating parent dir: {}", e))?;
            }
            fs::write(&dst, &bytes)
                .map_err(|e| format!("Failed writing staged VFX file {}: {}", norm, e))?;
            report.output_files.push(norm);
        }
    }

    Ok(report)
}

// =========================================================================
// Unit Tests
// =========================================================================

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn sfnt_parser_and_dynamic_cmap_remapper_on_real_chillroundm_ttf() {
        let font_path = Path::new(env!("CARGO_MANIFEST_DIR"))
            .join("../../src-tauri/resources/fonts/ChillRoundM.ttf");
        assert!(
            font_path.is_file(),
            "Expected SIL OFL 1.1 ChillRoundM.ttf at {}",
            font_path.display()
        );
        let bytes = fs::read(&font_path).unwrap();

        let info = parse_font_info(&bytes).unwrap();
        assert!(info.units_per_em >= 256);
        assert!(info.cjk_glyph_count > 5000, "Expected >5000 CJK glyphs, got {}", info.cjk_glyph_count);
        assert!(!info.family_name_en.is_empty() || !info.family_name_zh.is_empty());

        let t2s = builtin_poe2_t2s_char_map();
        let (remapped_bytes, report) = remap_ttf_traditional_to_simplified(&bytes, &t2s).unwrap();
        assert!(report.checksum_valid, "SFNT checksums & head.checkSumAdjustment must be valid!");
        assert!(verify_sfnt_checksums(&remapped_bytes).unwrap());
        assert!(report.remapped_count > 100);

        // Verify `體` -> `体` glyph aliasing!
        let gid_trad = lookup_glyph_id(&remapped_bytes, '體').unwrap().expect("體 mapped");
        let gid_simp = lookup_glyph_id(&remapped_bytes, '体').unwrap().expect("体 mapped");
        assert_eq!(gid_trad, gid_simp, "Traditional '體' must alias to Simplified '体' glyph ID!");

        // Also test full poe2_t2s_glossary.json (2,600+ T->S mappings) on real ChillRoundM.ttf!
        let glossary_path = Path::new(env!("CARGO_MANIFEST_DIR"))
            .join("../../../overlay_desktop/assets/poe2_t2s_glossary.json");
        if glossary_path.is_file() {
            let full_t2s = load_t2s_char_map_from_glossary(&glossary_path).unwrap();
            assert!(full_t2s.len() > 1500);
            let (full_out, full_rep) =
                remap_ttf_traditional_to_simplified(&bytes, &full_t2s).unwrap();
            assert!(full_rep.checksum_valid);
            assert!(full_rep.remapped_count > 1500);
            assert_eq!(
                lookup_glyph_id(&full_out, '體').unwrap(),
                lookup_glyph_id(&full_out, '体').unwrap()
            );
            assert_eq!(
                lookup_glyph_id(&full_out, '寶').unwrap(),
                lookup_glyph_id(&full_out, '宝').unwrap()
            );
        }
    }

    #[test]
    fn vfx_staging_compiler_and_windows_font_enumerator() {
        let tmp = std::env::temp_dir().join("poe2lab_test_vfx_stage");
        let _ = fs::remove_dir_all(&tmp);
        let mut extracted = BTreeMap::new();
        extracted.insert(
            "metadata/effects/spells/spark/spark.ao".to_string(),
            b"version 3\nAnimationController { s = 1 }\nParticleEffects { p = 1 }\n".to_vec(),
        );
        extracted.insert(
            "metadata/effects/spells/spark/ball.pet".to_string(),
            br#"{"version":5,"emission_rate":80}"#.to_vec(),
        );
        extracted.insert(
            "metadata/environmentsettings/test.env".to_string(),
            br#"{"clouds":{"on":true},"rain":{"on":true}}"#.to_vec(),
        );
        extracted.insert("shaders/blocked.hlsl".to_string(), b"float4 main(){}".to_vec());
        extracted.insert(
            "metadata/effects/fogofwar/delirium.fxgraph".to_string(),
            b"{}".to_vec(),
        );

        let rep = compile_vfx_staging(&extracted, &tmp, &VfxStagingConfig::default()).unwrap();
        assert_eq!(rep.processed_ao, 1);
        assert_eq!(rep.processed_pet, 1);
        assert_eq!(rep.processed_env, 1);
        assert_eq!(rep.skipped_unsafe, 2);
        assert_eq!(rep.output_files.len(), 3);
        let _ = fs::remove_dir_all(&tmp);

        let sys_fonts = enumerate_windows_fonts();
        #[cfg(windows)]
        assert!(!sys_fonts.is_empty(), "Expected Windows system fonts to be enumerated");
        let _ = sys_fonts;
    }

    #[test]
    fn utf16le_xml_font_patcher_preserves_wegame_and_markup_colours() {
        let sample_xml = r#"<?xml version="1.0" encoding="utf-16"?>
<UISettings>
    <InstalledFonts>
        <InstalledFont id="Fontin" value="Art/2DArt/Fonts/Fontin-Regular.ttf"/>
    </InstalledFonts>
    <FallbackFonts>
        <FallbackFont id="CJK" value="NotoSansCJK"/>
        <FallbackFont id="Any" value="NotoSans"/>
    </FallbackFonts>
    <Fonts>
        <Font id="MainUI" typeface="Fontin" size="20"/>
        <Font id="ItemTooltip" typeface="Fontin" size="18"/>
        <Font id="QuadStashStack" typeface="Fontin" size="14"/>
    </Fonts>
    <Prop id="ItemPopupAdditionalLineSpacing" value="0"/>
    <Props id="WeGameFilterColour">
        <Colour id="Tier1" value="0xFFFFD700"/>
    </Props>
    <Props id="MarkupColours">
        <Colour id="brequelwarning" value="0xFFFF3737"/>
    </Props>
    <ComboBox id="LeagueSelector" height="28"/>
</UISettings>
"#;
        let orig_u16 = encode_utf16le_bom_crlf(sample_xml);
        let cfg = UiSettingsFontPatchConfig {
            installed_font_id: "PoE2LabCustomFont".into(),
            font_vpath: "Art/2DArt/Fonts/poe2lab_custom.ttf".into(),
            typeface_name: "PoE2LabCustomFont".into(),
            ui_scale: 1.1,
            tooltip_scale: 1.2,
            quad_stash_scale: 0.9,
            line_spacing: -2,
        };
        let (patched_bytes, rep) = patch_uisettings_xml(&orig_u16, &cfg).unwrap();
        assert_eq!(&patched_bytes[0..2], &[0xFF, 0xFE]);
        assert!(rep.installed_font_updated);
        assert_eq!(rep.fallback_fonts_updated, 2);
        assert_eq!(rep.font_nodes_scaled, 3);
        assert!(rep.line_spacing_updated);
        assert!(rep.preserved_wegame_filter_colour);
        assert!(rep.preserved_markup_colours);
        assert!(rep.preserved_combobox);

        let decoded = decode_utf16le_or_utf8(&patched_bytes);
        assert!(decoded.contains("Art/2DArt/Fonts/poe2lab_custom.ttf"));
        assert!(decoded.contains("WeGameFilterColour"));
        assert!(decoded.contains("MarkupColours"));
        assert!(decoded.contains("ComboBox"));
        assert!(decoded.contains("value=\"-2\""));
        assert!(decoded.contains("\r\n"));
    }

    #[test]
    fn ao_v3_trimmer_preserves_animation_controller_and_guards_monsters() {
        let sample_ao = r#"version 3
extends "Metadata/Parent"

AnimationController
{
    skeleton = "Art/Models/test.ast"
}

client.ClientAnimationController
{
    enabled = true
}

ParticleEffects
{
    effect = "Metadata/Particles/heavy_lag.pet"
}

Lights
{
    radius = 20
}

SkinMesh
{
    skin = "Art/Models/effect_mesh.sm"
}
"#;
        let cfg = AoTrimConfig {
            clear_effect_skin_mesh: true,
            ..AoTrimConfig::default()
        };

        // Under metadata/effects/ -> clears ParticleEffects, Lights, AND SkinMesh while keeping AnimationControllers!
        let (eff_out, cnt) = trim_ao_v3("metadata/effects/spells/spark/spark.ao", sample_ao, &cfg).unwrap();
        assert_eq!(cnt, 3);
        assert!(eff_out.contains("AnimationController"));
        assert!(eff_out.contains("client.ClientAnimationController"));
        assert!(eff_out.contains("skeleton = \"Art/Models/test.ast\""));
        assert!(eff_out.contains("ParticleEffects {}"));
        assert!(eff_out.contains("SkinMesh {}"));
        assert!(!eff_out.contains("heavy_lag.pet"));

        // Under metadata/monsters/ -> NEVER clears SkinMesh!
        let (mon_out, cnt_mon) = trim_ao_v3("metadata/monsters/boss/arbiter.ao", sample_ao, &cfg).unwrap();
        assert_eq!(cnt_mon, 2);
        assert!(mon_out.contains("effect_mesh.sm"));
    }

    #[test]
    fn pet_gpu_smart_culling_and_env_json_and_safety_guards() {
        assert!(!is_vfx_path_safe("shaders/lighting.hlsl"));
        assert!(!is_vfx_path_safe("metadata/effects/post.ffx"));
        assert!(!is_vfx_path_safe("metadata/effects/fogofwar/delirium.fxgraph"));
        assert_eq!(list_vfx_bd_presets().len(), 8);

        let gpu_pet = r#"{"version": 5, "emission_rate": 100, "culling_prio": "Always"}"#;
        let (pet_out, rep) = process_pet_file(
            "metadata/effects/spells/spark/ball.pet",
            gpu_pet.as_bytes(),
            PetProcessMode::SmartCulling,
            true,
        )
        .unwrap();
        assert!(rep.is_gpu_json);
        assert!(rep.modified);
        let parsed_pet: Value = serde_json::from_slice(&pet_out).unwrap();
        assert_eq!(parsed_pet["culling_prio"], "Cosmetic");

        // Ground hazard outline-preserving 20% smoke test
        let (ground_out, grep) = process_pet_file(
            "metadata/effects/spells/gas_arrow/burning_ground.pet",
            gpu_pet.as_bytes(),
            PetProcessMode::OfficialNull,
            true,
        )
        .unwrap();
        assert!(grep.mode_applied.contains("0.20"));
        let parsed_ground: Value = serde_json::from_slice(&ground_out).unwrap();
        assert_eq!(parsed_ground["emission_rate"], 20);

        // .env JSON optimizer
        let env_json = r#"{
            "screenspace_fog": {"density": 0.8},
            "clouds": {"enabled": true},
            "rain": {"intensity": 1.0},
            "global_illumination": {"bounces": 2},
            "area": {"player_environment_ao": 0.9, "name": "Clearfell"},
            "directional_light": {"shadows_enabled": true, "color": [1,1,1]}
        }"#;
        let (env_out, changes) = optimize_env_json(
            "metadata/environmentsettings/clearfell.env",
            env_json.as_bytes(),
            &EnvOptimizeConfig::default(),
        )
        .unwrap();
        assert_eq!(changes, 6);
        let parsed_env: Value = serde_json::from_slice(&env_out).unwrap();
        assert!(parsed_env.get("clouds").is_none());
        assert!(parsed_env.get("rain").is_none());
        assert_eq!(parsed_env["area"]["name"], "Clearfell");
        assert!(parsed_env["area"].get("player_environment_ao").is_none());
        assert_eq!(parsed_env["directional_light"]["shadows_enabled"], false);
    }

    #[test]
    fn ini_perf_merger_updates_real_1_0_keys_non_destructively() {
        let orig = "# User comment\r\n[DISPLAY]\r\nresolution_width=2560\r\nlight_quality=2\r\n[SOUND]\r\nmaster_volume=80\r\n";
        let cfg = Poe2IniPerfConfig::from_preset(IniPerfPreset::HighFps);
        let (merged, updated, inserted) = merge_poe2_ini_text(orig, &cfg);
        assert!(updated >= 1);
        assert!(inserted >= 10);
        assert!(merged.contains("resolution_width=2560"));
        assert!(merged.contains("master_volume=80"));
        assert!(merged.contains("use_dynamic_particle_culling2=true"));
        assert!(merged.contains("engine_multithreading_mode=enabled"));
        assert!(merged.contains("hide_all_filtered_ground_items=true"));
        assert!(merged.contains("light_quality=0"));
        assert!(merged.contains("show_enemy_mini_life_bars=false"));
    }
}
