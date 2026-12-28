use oozextract::Extractor;
use serde::{Deserialize, Serialize};
use sha2::{Digest, Sha256};
use std::collections::{BTreeMap, HashMap, HashSet};
use std::env;
use std::fs::{self, File, OpenOptions};
use std::io::{Read, Seek, SeekFrom, Write};
use std::panic::{self, AssertUnwindSafe};
use std::path::{Path, PathBuf};
use std::sync::Mutex;
use std::thread;
use std::time::Duration;

mod install;
use install::vfx_restore::cmd_restore_vfx;

const BUNDLE_HEADER_SIZE: usize = 60;
const CHUNK_SIZE: usize = 262_144; // 256 KB
const COMPRESSOR_KRAKEN: i32 = 8;
const CUSTOM_BUNDLE_REL_BUNDLES2: &str = "poe2lab/price_patch";
const CUSTOM_BUNDLE_REL_GGPK: &str = "Content/poe2lab_price";
const LEGACY_CUSTOM_BUNDLE_REL_GGPK: &str = "poe2lab_price";
const ZH_BUNDLE_REL_BUNDLES2: &str = "poe2lab/zh_patch";
const ZH_BUNDLE_REL_GGPK: &str = "Content/poe2lab_zh";
const LEGACY_ZH_BUNDLE_REL_GGPK: &str = "poe2lab_zh";
const VFX_BUNDLE_REL_BUNDLES2: &str = "poe2lab/vfx_patch";
const VFX_BUNDLE_REL_GGPK: &str = "Content/poe2lab_vfx";
const LEGACY_VFX_BUNDLE_REL_GGPK: &str = "poe2lab_vfx";

const DUMP_BASE_PATHS: [&str; 10] = [
    "data/balance/traditional chinese/baseitemtypes.datc64",
    "data/balance/traditional chinese/words.datc64",
    "data/balance/traditional chinese/clientstrings.datc64",
    "data/balance/traditional chinese/minimapicons.datc64",
    "data/balance/traditional chinese/endgamemaps.datc64",
    "data/statdescriptions/stat_descriptions.csd",
    "data/statdescriptions/tablet_stat_descriptions.csd",
    "data/statdescriptions/map_stat_descriptions.csd",
    "data/statdescriptions/expedition_relic_stat_descriptions.csd",
    "data/statdescriptions/chest_stat_descriptions.csd",
];

#[inline]
fn is_price_bundle(name: &str) -> bool {
    name == CUSTOM_BUNDLE_REL_BUNDLES2
        || name == CUSTOM_BUNDLE_REL_GGPK
        || name == LEGACY_CUSTOM_BUNDLE_REL_GGPK
}

#[inline]
fn is_zh_bundle(name: &str) -> bool {
    name == ZH_BUNDLE_REL_BUNDLES2
        || name == ZH_BUNDLE_REL_GGPK
        || name == LEGACY_ZH_BUNDLE_REL_GGPK
}

#[inline]
fn is_vfx_bundle(name: &str) -> bool {
    name == VFX_BUNDLE_REL_BUNDLES2
        || name == VFX_BUNDLE_REL_GGPK
        || name == LEGACY_VFX_BUNDLE_REL_GGPK
}

#[inline]
fn is_any_custom_bundle(name: &str) -> bool {
    is_price_bundle(name) || is_zh_bundle(name) || is_vfx_bundle(name) || name == install::LAYER
}

/// Returns true if `name` follows official GGG / Tencent PoE2 bundle naming conventions.
/// Any bundle outside both our `poe2lab/*` slots and official namespaces is flagged as a third-party patch bundle.
fn is_known_official_bundle_name(name: &str) -> bool {
    let norm = name.replace('\\', "/");
    let low = norm.to_ascii_lowercase();
    if low.starts_with("tiny.")
        || low.starts_with("folders/")
        || low.starts_with("streaming/")
        || low.starts_with("content/")
        || low.starts_with("shaders")
        || low.starts_with("shared/")
        || low == "shared"
        || low.starts_with("highq/")
        || low == "highq"
        || low.starts_with("lowq/")
        || low == "lowq"
        || low.starts_with("midq/")
        || low == "midq"
        || low.starts_with("hd/")
        || low.starts_with("sd/")
        || low.starts_with("tencent/")
        || low.starts_with("wegame/")
        || low.starts_with("localized/")
        || low.starts_with("simplified chinese/")
        || low.starts_with("traditional chinese/")
        || low.starts_with("art/")
        || low.starts_with("audio/")
        || low.starts_with("data/")
        || low.starts_with("metadata/")
        || low.starts_with("shadercache")
        || low.starts_with("characterselect/")
        || low.starts_with("videos/")
        || low.starts_with("textures/")
        || low.starts_with("bundles/")
        || low.starts_with("fmod/")
        || low.starts_with("fonts/")
        || low == "art"
        || low == "audio"
        || low == "data"
        || low == "metadata"
    {
        return true;
    }
    false
}

/// Scan index bundles + game directory for third-party patch bundles and third-party backup leftovers.
fn detect_third_party_artifacts(game_dir: &Path, bundles: &[BundleRec]) -> (Vec<String>, Vec<String>) {
    let mut tp_bundles: Vec<String> = Vec::new();
    for b in bundles {
        if !is_any_custom_bundle(&b.name) && !is_known_official_bundle_name(&b.name) {
            tp_bundles.push(b.name.clone());
        }
    }
    tp_bundles.sort();
    tp_bundles.dedup();

    let mut tp_backups: Vec<String> = Vec::new();
    let zhtw_dir = game_dir.join(".poe2-zhtw-backups");
    if zhtw_dir.is_dir() && fs::read_dir(&zhtw_dir).map(|mut it| it.next().is_some()).unwrap_or(false) {
        tp_backups.push(".poe2-zhtw-backups".to_string());
    }
    for rel in [
        "Bundles2/_.index.bin.bak",
        "Bundles2/_.index.bin.orig",
        "Bundles2/_.index.bin.backup",
        "Content.ggpk.bak",
        "Content.ggpk.orig",
        "Content.ggpk.backup",
    ] {
        let p = game_dir.join(rel.replace('/', std::path::MAIN_SEPARATOR_STR));
        if p.is_file() {
            tp_backups.push(rel.to_string());
        }
    }
    // Check game_dir for unrecognized third-party patch/backup directories
    if let Ok(rd) = fs::read_dir(game_dir) {
        for ent in rd.flatten() {
            let nm = ent.file_name().to_string_lossy().into_owned();
            let low = nm.to_ascii_lowercase();
            if low == ".poe2lab_price_backup"
                || low == ".poe2-zhtw-backups"
                || low.starts_with(".poe2-zhtw-backups.migrated")
            {
                continue;
            }
            if ent.path().is_dir()
                && (low.contains("zhtw")
                    || low.contains("zh_backup")
                    || low.contains("zh-backup")
                    || low.contains("patch_backup")
                    || low.contains("mod_backup")
                    || low.contains("poe2patch"))
            {
                tp_backups.push(nm);
            }
        }
    }
    // Check Bundles2/ top-level for stray non-official .bundle.bin files or custom folders
    let b2_dir = game_dir.join("Bundles2");
    if b2_dir.is_dir() {
        if let Ok(rd) = fs::read_dir(&b2_dir) {
            for ent in rd.flatten() {
                let nm = ent.file_name().to_string_lossy().into_owned();
                let low = nm.to_ascii_lowercase();
                if low == "_.index.bin"
                    || low.starts_with("_.index.bin.poe2lab.tmp")
                    || low.starts_with("tiny.")
                    || low == "folders"
                    || low == "streaming"
                    || low == "content"
                    || low == "shared"
                    || low == "shared.bundle.bin"
                    || low == "highq"
                    || low == "lowq"
                    || low == "midq"
                    || low == "hd"
                    || low == "sd"
                    || low == "tencent"
                    || low == "wegame"
                    || low == "localized"
                    || low == "simplified chinese"
                    || low == "traditional chinese"
                    || low == "shadercache"
                    || low == "cache"
                    || low == "temp"
                    || low == "tmp"
                    || low == "logs"
                    || low.starts_with("shaders")
                    || low == "poe2lab"
                    || low == "art"
                    || low == "audio"
                    || low == "data"
                    || low == "metadata"
                    || low == "shaders"
                    || low == "shaders4"
                    || low == "characterselect"
                    || low == "videos"
                    || low == "textures"
                    || low == "bundles"
                    || low == "fmod"
                    || low == "fonts"
                    || low.starts_with("poe2lab_")
                {
                    continue;
                }
                if low.ends_with(".bundle.bin") || ent.path().is_dir() {
                    let tag = format!("Bundles2/{}", nm);
                    if !tp_bundles.iter().any(|x| x.eq_ignore_ascii_case(&nm.trim_end_matches(".bundle.bin"))) {
                        tp_backups.push(tag);
                    }
                }
            }
        }
    }
    tp_backups.sort();
    tp_backups.dedup();
    (tp_bundles, tp_backups)
}

const MURMUR_EMPTY_HASH: u64 = 0xF42A_94E6_9CFF_42FE;
const FNV_EMPTY_HASH: u64 = 0x07E4_7507_B4A9_2E53;

#[allow(dead_code)]
#[derive(Debug, Clone)]
struct BundleHeader {
    uncompressed_size: u32,
    compressed_size: u32,
    head_size: u32,
    compressor: i32,
    unknown: u32,
    uncompressed_size_long: u64,
    compressed_size_long: u64,
    chunk_count: u32,
    chunk_size: u32,
    chunk_sizes: Vec<u32>,
}

fn sha256_hex(data: &[u8]) -> String {
    let mut h = Sha256::new();
    h.update(data);
    let dig = h.finalize();
    dig.iter().map(|b| format!("{:02x}", b)).collect()
}

fn sha256_bytes(data: &[u8]) -> [u8; 32] {
    let mut h = Sha256::new();
    h.update(data);
    let dig = h.finalize();
    let mut out = [0u8; 32];
    out.copy_from_slice(&dig);
    out
}

fn bytes32_to_hex(bytes: &[u8; 32]) -> String {
    bytes.iter().map(|b| format!("{:02x}", b)).collect()
}

fn parse_hex32(s: &str) -> Option<[u8; 32]> {
    let t = s.trim();
    if t.len() != 64 {
        return None;
    }
    let mut out = [0u8; 32];
    for i in 0..32 {
        out[i] = u8::from_str_radix(&t[i * 2..i * 2 + 2], 16).ok()?;
    }
    Some(out)
}

fn read_u32_le(buf: &[u8], off: usize) -> Result<u32, String> {
    if off + 4 > buf.len() {
        return Err(format!("EOF reading u32 at {}", off));
    }
    Ok(u32::from_le_bytes(buf[off..off + 4].try_into().unwrap()))
}

fn read_i32_le(buf: &[u8], off: usize) -> Result<i32, String> {
    if off + 4 > buf.len() {
        return Err(format!("EOF reading i32 at {}", off));
    }
    Ok(i32::from_le_bytes(buf[off..off + 4].try_into().unwrap()))
}

fn read_u64_le(buf: &[u8], off: usize) -> Result<u64, String> {
    if off + 8 > buf.len() {
        return Err(format!("EOF reading u64 at {}", off));
    }
    Ok(u64::from_le_bytes(buf[off..off + 8].try_into().unwrap()))
}

fn parse_bundle_header(data: &[u8]) -> Result<BundleHeader, String> {
    if data.len() < BUNDLE_HEADER_SIZE {
        return Err(format!("Bundle too small: {} bytes", data.len()));
    }
    let uncompressed_size = read_u32_le(data, 0)?;
    let compressed_size = read_u32_le(data, 4)?;
    let head_size = read_u32_le(data, 8)?;
    let compressor = read_i32_le(data, 12)?;
    let unknown = read_u32_le(data, 16)?;
    let uncompressed_size_long = read_u64_le(data, 20)?;
    let compressed_size_long = read_u64_le(data, 28)?;
    let chunk_count = read_u32_le(data, 36)?;
    let chunk_size = read_u32_le(data, 40)?;
    let expected_sizes_end = (chunk_count as usize)
        .checked_mul(4)
        .and_then(|v| BUNDLE_HEADER_SIZE.checked_add(v))
        .ok_or_else(|| format!("Bundle chunk_count overflow ({})", chunk_count))?;
    if expected_sizes_end > data.len() {
        return Err(format!(
            "Bundle chunk size table truncated ({} > {})",
            expected_sizes_end,
            data.len()
        ));
    }
    let mut chunk_sizes = Vec::with_capacity(chunk_count as usize);
    for i in 0..(chunk_count as usize) {
        chunk_sizes.push(read_u32_le(data, BUNDLE_HEADER_SIZE + i * 4)?);
    }
    Ok(BundleHeader {
        uncompressed_size,
        compressed_size,
        head_size,
        compressor,
        unknown,
        uncompressed_size_long,
        compressed_size_long,
        chunk_count,
        chunk_size,
        chunk_sizes,
    })
}

fn format_panic_payload(payload: &(dyn std::any::Any + Send)) -> String {
    if let Some(s) = payload.downcast_ref::<&str>() {
        (*s).to_string()
    } else if let Some(s) = payload.downcast_ref::<String>() {
        s.clone()
    } else {
        "unknown panic payload".to_string()
    }
}

#[inline]
fn is_oodle_uncompressed_block_header(slice: &[u8]) -> bool {
    slice.len() >= 2
        && (slice[0] & 0xF) == 0xC
        && ((slice[0] >> 4) & 3) == 0
        && ((slice[0] >> 6) & 1) == 1
        && matches!(slice[1] & 0x7F, 0x02 | 0x05 | 0x06 | 0x0A | 0x0B | 0x0C)
}

#[inline(never)]
fn new_boxed_extractor() -> Box<Extractor> {
    Box::new(Extractor::new())
}

fn decompress_bundle_range_with(
    extractor: &mut Extractor,
    bundle_bytes: &[u8],
    offset: usize,
    length: usize,
    ctx: &str,
) -> Result<Vec<u8>, String> {
    if length == 0 {
        return Ok(Vec::new());
    }
    let hdr = parse_bundle_header(bundle_bytes)
        .map_err(|e| format!("Bundle header error ({}): {}", ctx, e))?;
    let total_uncomp_u64 = if hdr.uncompressed_size_long > 0 {
        hdr.uncompressed_size_long
    } else {
        hdr.uncompressed_size as u64
    };
    let total_uncomp = usize::try_from(total_uncomp_u64)
        .map_err(|_| format!("Bundle uncompressed size {} overflows usize ({})", total_uncomp_u64, ctx))?;
    let req_end = offset
        .checked_add(length)
        .ok_or_else(|| format!("Requested range overflow offset={} len={} ({})", offset, length, ctx))?;
    if req_end > total_uncomp {
        return Err(format!(
            "Requested range {}..{} exceeds bundle uncompressed size {} ({})",
            offset, req_end, total_uncomp, ctx
        ));
    }
    if hdr.chunk_sizes.is_empty() {
        return Err(format!("Bundle has 0 chunks for non-empty read ({})", ctx));
    }
    let csize = (hdr.chunk_size as usize).max(1);
    let start_chunk = offset / csize;
    let end_chunk = (req_end - 1) / csize;
    let data_start = 12usize
        .checked_add(hdr.head_size as usize)
        .ok_or_else(|| format!("Bundle head_size overflow ({})", ctx))?;

    let mut chunk_data_offsets = Vec::with_capacity(hdr.chunk_sizes.len());
    let mut cur = data_start;
    for &sz in &hdr.chunk_sizes {
        chunk_data_offsets.push(cur);
        cur = cur
            .checked_add(sz as usize)
            .ok_or_else(|| format!("Bundle chunk offset overflow ({})", ctx))?;
    }

    let mut out = Vec::with_capacity(length);
    for ci in start_chunk..=end_chunk {
        if ci >= hdr.chunk_sizes.len() {
            return Err(format!(
                "Chunk index {} out of bounds (chunks={}, {})",
                ci,
                hdr.chunk_sizes.len(),
                ctx
            ));
        }
        let comp_start = chunk_data_offsets[ci];
        let comp_len = hdr.chunk_sizes[ci] as usize;
        let comp_end = comp_start
            .checked_add(comp_len)
            .ok_or_else(|| format!("Chunk {} range overflow ({})", ci, ctx))?;
        if comp_end > bundle_bytes.len() {
            return Err(format!(
                "Chunk {} truncated in bundle ({} > {}, {})",
                ci,
                comp_end,
                bundle_bytes.len(),
                ctx
            ));
        }
        let chunk_global_start = ci
            .checked_mul(csize)
            .ok_or_else(|| format!("Chunk {} global offset overflow ({})", ci, ctx))?;
        let chunk_uncomp_len = if ci + 1 == hdr.chunk_sizes.len() {
            total_uncomp.checked_sub(chunk_global_start).ok_or_else(|| {
                format!(
                    "Chunk {} size underflow (total_uncomp={}, start={}, {})",
                    ci, total_uncomp, chunk_global_start, ctx
                )
            })?
        } else {
            csize
        };
        if chunk_uncomp_len == 0 {
            continue;
        }
        let comp_slice = &bundle_bytes[comp_start..comp_end];
        let mut decomp = vec![0u8; chunk_uncomp_len];
        if hdr.compressor == 3 && comp_len == chunk_uncomp_len {
            decomp.copy_from_slice(comp_slice);
        } else if comp_len == chunk_uncomp_len + 2 && is_oodle_uncompressed_block_header(comp_slice) {
            decomp.copy_from_slice(&comp_slice[2..]);
        } else {
            if comp_len < 2 {
                return Err(format!(
                    "Compressed chunk {} too small ({} bytes, comp={}, {})",
                    ci, comp_len, hdr.compressor, ctx
                ));
            }
            let dec_res = panic::catch_unwind(AssertUnwindSafe(|| {
                extractor.read_from_slice(comp_slice, &mut decomp)
            }));
            match dec_res {
                Ok(Ok(_)) => {}
                Ok(Err(e)) => {
                    // Fallback: some third-party bundle packers store incompressible chunks raw without 2-byte header
                    if comp_len == chunk_uncomp_len {
                        decomp.copy_from_slice(comp_slice);
                    } else {
                        return Err(format!(
                            "Oodle decompress failed on chunk {} (comp={}, comp_len={}, raw_len={}, {}): {:?}",
                            ci, hdr.compressor, comp_len, chunk_uncomp_len, ctx, e
                        ));
                    }
                }
                Err(payload) => {
                    return Err(format!(
                        "Oodle decoder panic on chunk {} (comp={}, comp_len={}, raw_len={}, {}): {}",
                        ci,
                        hdr.compressor,
                        comp_len,
                        chunk_uncomp_len,
                        ctx,
                        format_panic_payload(&*payload)
                    ));
                }
            }
        }
        let slice_start = offset.saturating_sub(chunk_global_start);
        let slice_end = (req_end - chunk_global_start).min(chunk_uncomp_len);
        if slice_start > slice_end || slice_end > decomp.len() {
            return Err(format!(
                "Chunk {} slice bounds invalid ({}..{} of {}, {})",
                ci,
                slice_start,
                slice_end,
                decomp.len(),
                ctx
            ));
        }
        out.extend_from_slice(&decomp[slice_start..slice_end]);
    }
    Ok(out)
}

#[allow(dead_code)]
fn decompress_bundle_range(bundle_bytes: &[u8], offset: usize, length: usize) -> Result<Vec<u8>, String> {
    let mut extractor = new_boxed_extractor();
    decompress_bundle_range_with(&mut extractor, bundle_bytes, offset, length, "bundle")
}

fn decompress_bundle_all(bundle_bytes: &[u8]) -> Result<Vec<u8>, String> {
    let hdr = parse_bundle_header(bundle_bytes)?;
    let total_uncomp = if hdr.uncompressed_size_long > 0 {
        usize::try_from(hdr.uncompressed_size_long).map_err(|_| "Bundle too large".to_string())?
    } else {
        hdr.uncompressed_size as usize
    };
    let mut extractor = new_boxed_extractor();
    decompress_bundle_range_with(&mut extractor, bundle_bytes, 0, total_uncomp, "bundle_all")
}

/// Decompress full bundle and immediately release the compressed input Vec to cut peak RAM in half.
fn decompress_bundle_all_owned(bundle_bytes: Vec<u8>) -> Result<Vec<u8>, String> {
    let raw = decompress_bundle_all(&bundle_bytes)?;
    drop(bundle_bytes);
    Ok(raw)
}

/// Encode raw payload into a 100% valid PoE2 Oodle Kraken bundle using official
/// Oodle uncompressed Kraken blocks (`[0xCC, 0x06]` + raw <= 256KB chunk) — zero proprietary DLL needed!
fn encode_bundle_uncompressed_kraken(raw_data: &[u8]) -> Result<Vec<u8>, String> {
    let uncomp_len = raw_data.len();
    let chunk_count = if uncomp_len == 0 {
        0usize
    } else {
        (uncomp_len + CHUNK_SIZE - 1) / CHUNK_SIZE
    };
    let head_size = (48 + chunk_count * 4) as u32;
    let mut chunk_sizes: Vec<u32> = Vec::with_capacity(chunk_count);
    let mut total_comp: usize = 0;

    for ci in 0..chunk_count {
        let s = ci * CHUNK_SIZE;
        let e = (s + CHUNK_SIZE).min(uncomp_len);
        let csz = 2 + (e - s);
        chunk_sizes.push(csz as u32);
        total_comp += csz;
    }

    let total_file_len = 12 + (head_size as usize) + total_comp;
    let mut out = Vec::with_capacity(total_file_len);
    out.extend_from_slice(&(uncomp_len as u32).to_le_bytes());
    out.extend_from_slice(&(total_comp as u32).to_le_bytes());
    out.extend_from_slice(&head_size.to_le_bytes());
    out.extend_from_slice(&COMPRESSOR_KRAKEN.to_le_bytes());
    out.extend_from_slice(&1u32.to_le_bytes()); // unknown = 1
    out.extend_from_slice(&(uncomp_len as u64).to_le_bytes());
    out.extend_from_slice(&(total_comp as u64).to_le_bytes());
    out.extend_from_slice(&(chunk_count as u32).to_le_bytes());
    out.extend_from_slice(&(CHUNK_SIZE as u32).to_le_bytes());
    out.extend_from_slice(&[0u8; 16]); // unknown3..6

    for &csz in &chunk_sizes {
        out.extend_from_slice(&csz.to_le_bytes());
    }
    for ci in 0..chunk_count {
        let s = ci * CHUNK_SIZE;
        let e = (s + CHUNK_SIZE).min(uncomp_len);
        // Oodle Kraken header: 0xCC = restart_decoder(1) | uncompressed(1) | magic(0x0C), 0x06 = Kraken
        out.push(0xCC);
        out.push(0x06);
        out.extend_from_slice(&raw_data[s..e]);
    }
    Ok(out)
}

#[derive(Debug, Clone)]
struct BundleRec {
    name: String,
    uncompressed_size: u32,
}

#[derive(Debug, Clone)]
struct FileRec {
    path_hash: u64,
    bundle_index: u32,
    offset: u32,
    size: u32,
}

#[derive(Debug, Clone)]
struct DirRec {
    path_hash: u64,
    offset: u32,
    size: u32,
    recursive_size: u32,
}

struct BundleIndex {
    bundles: Vec<BundleRec>,
    files: Vec<FileRec>,
    dirs: Vec<DirRec>,
    dir_bundle_raw: Vec<u8>,
    use_murmur: bool,
}

fn murmur_hash_64a(path: &str) -> u64 {
    let lower = path.to_ascii_lowercase();
    let bytes = lower.as_bytes();
    if bytes.is_empty() {
        return MURMUR_EMPTY_HASH;
    }
    let mut len = bytes.len();
    if bytes[len - 1] == b'/' {
        len -= 1;
    }
    let m: u64 = 0xC6A4_A793_5BD1_E995;
    let r: u32 = 47;
    let seed: u64 = 0x1337_B33F;
    let mut h: u64 = seed ^ ((len as u64).wrapping_mul(m));

    let chunks = len / 8;
    for i in 0..chunks {
        let mut k = u64::from_le_bytes(bytes[i * 8..i * 8 + 8].try_into().unwrap());
        k = k.wrapping_mul(m);
        k ^= k >> r;
        k = k.wrapping_mul(m);
        h ^= k;
        h = h.wrapping_mul(m);
    }
    let rem = len % 8;
    if rem != 0 {
        let mut tail: u64 = 0;
        for i in 0..rem {
            tail |= (bytes[chunks * 8 + i] as u64) << (i * 8);
        }
        h ^= tail;
        h = h.wrapping_mul(m);
    }
    h ^= h >> r;
    h = h.wrapping_mul(m);
    h ^= h >> r;
    h
}

fn fnv1a_64(path: &str) -> u64 {
    let bytes = path.as_bytes();
    let prime: u64 = 0x0000_0100_0000_01B3;
    let mut h: u64 = 0xCBF2_9CE4_8422_2325;
    let end = if !bytes.is_empty() && bytes[bytes.len() - 1] == b'/' {
        bytes.len() - 1
    } else {
        bytes.len()
    };
    for &b in &bytes[..end] {
        let lb = if (b'A'..=b'Z').contains(&b) { b + 32 } else { b };
        h = (h ^ (lb as u64)).wrapping_mul(prime);
    }
    h = (h ^ (b'+' as u64)).wrapping_mul(prime);
    h = (h ^ (b'+' as u64)).wrapping_mul(prime);
    h
}

/// Zero-copy low-memory index scan result (avoids allocating the 118 MB Vec<FileRec> for 4.9M files!).
struct IndexScanResult {
    bundles: Vec<BundleRec>,
    file_count: usize,
    use_murmur: bool,
    matched: HashMap<u64, FileRec>,
}

fn hash_vpath_with_algo(virtual_path: &str, use_murmur: bool) -> u64 {
    let norm = virtual_path.replace('\\', "/").trim_start_matches('/').to_string();
    if use_murmur {
        murmur_hash_64a(&norm)
    } else {
        fnv1a_64(&norm)
    }
}

/// Decompress `_.index.bin` (dropping the compressed input immediately) and scan the 4.9M file table
/// in-place for only the requested 64-bit path hashes — cuts peak RAM from ~430 MB to ~195 MB!
fn scan_index_for_hashes_owned(
    index_bundle_bytes: Vec<u8>,
    wanted_hashes: &HashSet<u64>,
) -> Result<IndexScanResult, String> {
    let raw = decompress_bundle_all_owned(index_bundle_bytes)?;
    let mut pos = 0usize;

    let bundle_count = read_u32_le(&raw, pos)? as usize;
    pos += 4;
    let mut bundles = Vec::with_capacity(bundle_count);
    for _ in 0..bundle_count {
        let name_len = read_u32_le(&raw, pos)? as usize;
        pos += 4;
        if pos + name_len + 4 > raw.len() {
            return Err("Truncated bundle record in _.index.bin".into());
        }
        let name = String::from_utf8_lossy(&raw[pos..pos + name_len]).into_owned();
        pos += name_len;
        let uncompressed_size = read_u32_le(&raw, pos)?;
        pos += 4;
        bundles.push(BundleRec {
            name,
            uncompressed_size,
        });
    }

    let file_count = read_u32_le(&raw, pos)? as usize;
    pos += 4;
    let files_start = pos;
    let files_bytes_end = files_start
        .checked_add(file_count.checked_mul(20).ok_or("file_count overflow in _.index.bin")?)
        .ok_or("files_bytes_end overflow in _.index.bin")?;
    if files_bytes_end > raw.len() {
        return Err("Truncated file record in _.index.bin".into());
    }
    pos = files_bytes_end;

    let dir_count = read_u32_le(&raw, pos)? as usize;
    pos += 4;
    let dirs_bytes_end = pos
        .checked_add(dir_count.checked_mul(20).ok_or("dir_count overflow in _.index.bin")?)
        .ok_or("dirs_bytes_end overflow in _.index.bin")?;
    if dirs_bytes_end > raw.len() {
        return Err("Truncated dir record in _.index.bin".into());
    }
    let first_dir_hash = if dir_count > 0 {
        Some(read_u64_le(&raw, pos)?)
    } else {
        None
    };
    let use_murmur = first_dir_hash.map(|h| h == MURMUR_EMPTY_HASH).unwrap_or(true);
    if let Some(h0) = first_dir_hash {
        if h0 != MURMUR_EMPTY_HASH && h0 != FNV_EMPTY_HASH {
            return Err(format!("Unsupported index hash algorithm: 0x{:016x}", h0));
        }
    }

    let mut matched: HashMap<u64, FileRec> = HashMap::with_capacity(wanted_hashes.len());
    if !wanted_hashes.is_empty() {
        for chunk in raw[files_start..files_bytes_end].chunks_exact(20) {
            let ph = u64::from_le_bytes(chunk[0..8].try_into().unwrap());
            if wanted_hashes.contains(&ph) && !matched.contains_key(&ph) {
                matched.insert(
                    ph,
                    FileRec {
                        path_hash: ph,
                        bundle_index: u32::from_le_bytes(chunk[8..12].try_into().unwrap()),
                        offset: u32::from_le_bytes(chunk[12..16].try_into().unwrap()),
                        size: u32::from_le_bytes(chunk[16..20].try_into().unwrap()),
                    },
                );
                if matched.len() == wanted_hashes.len() {
                    break;
                }
            }
        }
    }

    Ok(IndexScanResult {
        bundles,
        file_count,
        use_murmur,
        matched,
    })
}

/// Decompress `_.index.bin` (dropping the compressed input immediately) and scan the 4.9M file table
/// in-place for only the requested virtual paths — cuts peak RAM from ~430 MB to ~195 MB!
fn scan_index_for_paths(index_bundle_bytes: Vec<u8>, wanted_paths: &[String]) -> Result<IndexScanResult, String> {
    let raw = decompress_bundle_all_owned(index_bundle_bytes)?;
    let mut pos = 0usize;

    let bundle_count = read_u32_le(&raw, pos)? as usize;
    pos += 4;
    let mut bundles = Vec::with_capacity(bundle_count);
    for _ in 0..bundle_count {
        let name_len = read_u32_le(&raw, pos)? as usize;
        pos += 4;
        if pos + name_len + 4 > raw.len() {
            return Err("Truncated bundle record in _.index.bin".into());
        }
        let name = String::from_utf8_lossy(&raw[pos..pos + name_len]).into_owned();
        pos += name_len;
        let uncompressed_size = read_u32_le(&raw, pos)?;
        pos += 4;
        bundles.push(BundleRec {
            name,
            uncompressed_size,
        });
    }

    let file_count = read_u32_le(&raw, pos)? as usize;
    pos += 4;
    let files_start = pos;
    let files_bytes_end = files_start
        .checked_add(file_count.checked_mul(20).ok_or("file_count overflow in _.index.bin")?)
        .ok_or("files_bytes_end overflow in _.index.bin")?;
    if files_bytes_end > raw.len() {
        return Err("Truncated file record in _.index.bin".into());
    }
    pos = files_bytes_end;

    let dir_count = read_u32_le(&raw, pos)? as usize;
    pos += 4;
    let dirs_bytes_end = pos
        .checked_add(dir_count.checked_mul(20).ok_or("dir_count overflow in _.index.bin")?)
        .ok_or("dirs_bytes_end overflow in _.index.bin")?;
    if dirs_bytes_end > raw.len() {
        return Err("Truncated dir record in _.index.bin".into());
    }
    let first_dir_hash = if dir_count > 0 {
        Some(read_u64_le(&raw, pos)?)
    } else {
        None
    };
    let use_murmur = first_dir_hash.map(|h| h == MURMUR_EMPTY_HASH).unwrap_or(true);
    if let Some(h0) = first_dir_hash {
        if h0 != MURMUR_EMPTY_HASH && h0 != FNV_EMPTY_HASH {
            return Err(format!("Unsupported index hash algorithm: 0x{:016x}", h0));
        }
    }

    let mut need: HashSet<u64> = HashSet::with_capacity(wanted_paths.len() * 2 + 8);
    for vp in wanted_paths {
        need.insert(hash_vpath_with_algo(vp, use_murmur));
    }
    let mut matched: HashMap<u64, FileRec> = HashMap::with_capacity(need.len());
    if !need.is_empty() {
        for chunk in raw[files_start..files_bytes_end].chunks_exact(20) {
            let ph = u64::from_le_bytes(chunk[0..8].try_into().unwrap());
            if need.contains(&ph) && !matched.contains_key(&ph) {
                matched.insert(
                    ph,
                    FileRec {
                        path_hash: ph,
                        bundle_index: u32::from_le_bytes(chunk[8..12].try_into().unwrap()),
                        offset: u32::from_le_bytes(chunk[12..16].try_into().unwrap()),
                        size: u32::from_le_bytes(chunk[16..20].try_into().unwrap()),
                    },
                );
                if matched.len() == need.len() {
                    break;
                }
            }
        }
    }

    Ok(IndexScanResult {
        bundles,
        file_count,
        use_murmur,
        matched,
    })
}

/// Fast check whether an `_.index.bin` contains any custom poe2lab bundle (reads ONLY the tiny bundle list header!).
fn index_has_any_custom_bundle(index_bundle_bytes: &[u8]) -> Result<bool, String> {
    let hdr = parse_bundle_header(index_bundle_bytes)?;
    let total_uncomp = if hdr.uncompressed_size_long > 0 {
        usize::try_from(hdr.uncompressed_size_long).map_err(|_| "Index too large".to_string())?
    } else {
        hdr.uncompressed_size as usize
    };
    // Bundle name table is always at the start of _.index.bin (~2 MB max for 28k bundles; fallback to full if larger)
    let probe_len = total_uncomp.min(4 * 1024 * 1024);
    let mut extractor = new_boxed_extractor();
    let probe = decompress_bundle_range_with(&mut extractor, index_bundle_bytes, 0, probe_len, "index_header_probe")?;
    let bundle_count = read_u32_le(&probe, 0)? as usize;
    let mut pos = 4usize;
    let mut checked = 0usize;
    while checked < bundle_count && pos + 4 <= probe.len() {
        let name_len = read_u32_le(&probe, pos)? as usize;
        pos += 4;
        if pos + name_len + 4 > probe.len() {
            // Bundle list exceeded 4 MB probe — fall back to full decompress
            drop(probe);
            let full = decompress_bundle_all(index_bundle_bytes)?;
            let mut fpos = 4usize;
            for _ in 0..bundle_count {
                let nl = read_u32_le(&full, fpos)? as usize;
                fpos += 4;
                if fpos + nl + 4 > full.len() {
                    return Err("Truncated bundle record in _.index.bin".into());
                }
                let nm = String::from_utf8_lossy(&full[fpos..fpos + nl]);
                if is_any_custom_bundle(&nm) {
                    return Ok(true);
                }
                fpos += nl + 4;
            }
            return Ok(false);
        }
        let nm = String::from_utf8_lossy(&probe[pos..pos + name_len]);
        if is_any_custom_bundle(&nm) {
            return Ok(true);
        }
        pos += name_len + 4;
        checked += 1;
    }
    Ok(false)
}

impl BundleIndex {
    fn parse(index_bundle_bytes: &[u8]) -> Result<Self, String> {
        Self::parse_opts(index_bundle_bytes, true)
    }

    #[allow(dead_code)]
    fn parse_light(index_bundle_bytes: &[u8]) -> Result<Self, String> {
        Self::parse_opts(index_bundle_bytes, false)
    }

    /// Low-memory parser for read-only path discovery (`list-paths`): drops compressed input immediately
    /// and skips allocating the 118 MB Vec<FileRec>, keeping only `dirs` and `dir_bundle_raw`.
    fn parse_dirs_only(index_bundle_bytes: Vec<u8>) -> Result<Self, String> {
        let raw = decompress_bundle_all_owned(index_bundle_bytes)?;
        let mut pos = 0usize;

        let bundle_count = read_u32_le(&raw, pos)? as usize;
        pos += 4;
        for _ in 0..bundle_count {
            let name_len = read_u32_le(&raw, pos)? as usize;
            pos += 4;
            if pos + name_len + 4 > raw.len() {
                return Err("Truncated bundle record in _.index.bin".into());
            }
            pos += name_len + 4;
        }

        let file_count = read_u32_le(&raw, pos)? as usize;
        pos += 4;
        let files_bytes_end = pos
            .checked_add(file_count.checked_mul(20).ok_or("file_count overflow in _.index.bin")?)
            .ok_or("files_bytes_end overflow in _.index.bin")?;
        if files_bytes_end > raw.len() {
            return Err("Truncated file record in _.index.bin".into());
        }
        pos = files_bytes_end;

        let dir_count = read_u32_le(&raw, pos)? as usize;
        pos += 4;
        let dirs_bytes_end = pos
            .checked_add(dir_count.checked_mul(20).ok_or("dir_count overflow in _.index.bin")?)
            .ok_or("dirs_bytes_end overflow in _.index.bin")?;
        if dirs_bytes_end > raw.len() {
            return Err("Truncated dir record in _.index.bin".into());
        }
        let first_dir_hash = if dir_count > 0 {
            Some(read_u64_le(&raw, pos)?)
        } else {
            None
        };
        let use_murmur = first_dir_hash
            .map(|h| h == MURMUR_EMPTY_HASH)
            .unwrap_or(true);
        if let Some(h0) = first_dir_hash {
            if h0 != MURMUR_EMPTY_HASH && h0 != FNV_EMPTY_HASH {
                return Err(format!("Unsupported index hash algorithm: 0x{:016x}", h0));
            }
        }

        let mut dirs = Vec::with_capacity(dir_count);
        for chunk in raw[pos..dirs_bytes_end].chunks_exact(20) {
            dirs.push(DirRec {
                path_hash: u64::from_le_bytes(chunk[0..8].try_into().unwrap()),
                offset: u32::from_le_bytes(chunk[8..12].try_into().unwrap()),
                size: u32::from_le_bytes(chunk[12..16].try_into().unwrap()),
                recursive_size: u32::from_le_bytes(chunk[16..20].try_into().unwrap()),
            });
        }
        let dir_bundle_raw = raw[dirs_bytes_end..].to_vec();

        Ok(BundleIndex {
            bundles: Vec::new(),
            files: Vec::new(),
            dirs,
            dir_bundle_raw,
            use_murmur,
        })
    }

    fn parse_opts(index_bundle_bytes: &[u8], keep_dir_bundle: bool) -> Result<Self, String> {
        let raw = decompress_bundle_all(index_bundle_bytes)?;
        let mut pos = 0usize;

        let bundle_count = read_u32_le(&raw, pos)? as usize;
        pos += 4;
        let mut bundles = Vec::with_capacity(bundle_count);
        for _ in 0..bundle_count {
            let name_len = read_u32_le(&raw, pos)? as usize;
            pos += 4;
            if pos + name_len + 4 > raw.len() {
                return Err("Truncated bundle record in _.index.bin".into());
            }
            let name = String::from_utf8_lossy(&raw[pos..pos + name_len]).into_owned();
            pos += name_len;
            let uncompressed_size = read_u32_le(&raw, pos)?;
            pos += 4;
            bundles.push(BundleRec {
                name,
                uncompressed_size,
            });
        }

        let file_count = read_u32_le(&raw, pos)? as usize;
        pos += 4;
        let files_bytes_end = pos
            .checked_add(file_count.checked_mul(20).ok_or("file_count overflow in _.index.bin")?)
            .ok_or("files_bytes_end overflow in _.index.bin")?;
        if files_bytes_end > raw.len() {
            return Err("Truncated file record in _.index.bin".into());
        }
        let mut files = Vec::with_capacity(file_count);
        for chunk in raw[pos..files_bytes_end].chunks_exact(20) {
            files.push(FileRec {
                path_hash: u64::from_le_bytes(chunk[0..8].try_into().unwrap()),
                bundle_index: u32::from_le_bytes(chunk[8..12].try_into().unwrap()),
                offset: u32::from_le_bytes(chunk[12..16].try_into().unwrap()),
                size: u32::from_le_bytes(chunk[16..20].try_into().unwrap()),
            });
        }
        pos = files_bytes_end;

        let dir_count = read_u32_le(&raw, pos)? as usize;
        pos += 4;
        let dirs_bytes_end = pos
            .checked_add(dir_count.checked_mul(20).ok_or("dir_count overflow in _.index.bin")?)
            .ok_or("dirs_bytes_end overflow in _.index.bin")?;
        if dirs_bytes_end > raw.len() {
            return Err("Truncated dir record in _.index.bin".into());
        }
        let first_dir_hash = if dir_count > 0 {
            Some(read_u64_le(&raw, pos)?)
        } else {
            None
        };
        let use_murmur = first_dir_hash
            .map(|h| h == MURMUR_EMPTY_HASH)
            .unwrap_or(true);
        if let Some(h0) = first_dir_hash {
            if h0 != MURMUR_EMPTY_HASH && h0 != FNV_EMPTY_HASH {
                return Err(format!("Unsupported index hash algorithm: 0x{:016x}", h0));
            }
        }

        let (dirs, dir_bundle_raw) = if keep_dir_bundle {
            let mut dirs = Vec::with_capacity(dir_count);
            for chunk in raw[pos..dirs_bytes_end].chunks_exact(20) {
                dirs.push(DirRec {
                    path_hash: u64::from_le_bytes(chunk[0..8].try_into().unwrap()),
                    offset: u32::from_le_bytes(chunk[8..12].try_into().unwrap()),
                    size: u32::from_le_bytes(chunk[12..16].try_into().unwrap()),
                    recursive_size: u32::from_le_bytes(chunk[16..20].try_into().unwrap()),
                });
            }
            (dirs, raw[dirs_bytes_end..].to_vec())
        } else {
            (Vec::new(), Vec::new())
        };

        Ok(BundleIndex {
            bundles,
            files,
            dirs,
            dir_bundle_raw,
            use_murmur,
        })
    }

    fn hash_path(&self, virtual_path: &str) -> u64 {
        let norm = virtual_path.replace('\\', "/").trim_start_matches('/').to_string();
        if self.use_murmur {
            murmur_hash_64a(&norm)
        } else {
            fnv1a_64(&norm)
        }
    }

    fn find_file_indices_batch(&self, wanted_hashes: &[u64]) -> HashMap<u64, usize> {
        let mut need: HashMap<u64, usize> = HashMap::with_capacity(wanted_hashes.len() * 2 + 8);
        for &h in wanted_hashes {
            need.insert(h, usize::MAX);
        }
        let mut remaining = need.len();
        if remaining == 0 {
            return need;
        }
        for (i, f) in self.files.iter().enumerate() {
            if let Some(slot) = need.get_mut(&f.path_hash) {
                if *slot == usize::MAX {
                    *slot = i;
                    remaining -= 1;
                    if remaining == 0 {
                        break;
                    }
                }
            }
        }
        need.retain(|_, v| *v != usize::MAX);
        need
    }

    #[allow(dead_code)]
    fn find_file(&self, virtual_path: &str) -> Option<&FileRec> {
        let h = self.hash_path(virtual_path);
        self.files.iter().find(|f| f.path_hash == h)
    }

    fn serialize(&self) -> Result<Vec<u8>, String> {
        let mut out = Vec::with_capacity(self.files.len() * 20 + self.dir_bundle_raw.len() + 65536);
        out.extend_from_slice(&(self.bundles.len() as u32).to_le_bytes());
        for b in &self.bundles {
            let nb = b.name.as_bytes();
            out.extend_from_slice(&(nb.len() as u32).to_le_bytes());
            out.extend_from_slice(nb);
            out.extend_from_slice(&b.uncompressed_size.to_le_bytes());
        }
        out.extend_from_slice(&(self.files.len() as u32).to_le_bytes());
        for f in &self.files {
            out.extend_from_slice(&f.path_hash.to_le_bytes());
            out.extend_from_slice(&f.bundle_index.to_le_bytes());
            out.extend_from_slice(&f.offset.to_le_bytes());
            out.extend_from_slice(&f.size.to_le_bytes());
        }
        out.extend_from_slice(&(self.dirs.len() as u32).to_le_bytes());
        for d in &self.dirs {
            out.extend_from_slice(&d.path_hash.to_le_bytes());
            out.extend_from_slice(&d.offset.to_le_bytes());
            out.extend_from_slice(&d.size.to_le_bytes());
            out.extend_from_slice(&d.recursive_size.to_le_bytes());
        }
        out.extend_from_slice(&self.dir_bundle_raw);
        encode_bundle_uncompressed_kraken(&out)
    }

    /// Parse embedded directory path specifications to list all virtual paths matching a predicate.
    /// Chunk-resilient & chunk-cached: if a third-party patcher left opaque/unreadable path chunks
    /// (e.g., CN V8.4 chunk 51), decodes every healthy chunk ONCE and skips only unreadable slices.
    fn list_matching_paths<F: Fn(&str) -> bool>(&self, predicate: F) -> Result<Vec<String>, String> {
        let mut results = Vec::new();
        let mut extractor = new_boxed_extractor();
        let full_opt = decompress_bundle_all(&self.dir_bundle_raw).ok();
        let mut skipped_corrupt = 0usize;
        let mut decoded_dirs = 0usize;

        // If full decompression failed (corrupt third-party chunk), decode each individual chunk at most once!
        let chunk_cache: Option<(usize, Vec<Option<Vec<u8>>>)> = if full_opt.is_none() {
            if let Ok(hdr) = parse_bundle_header(&self.dir_bundle_raw) {
                let total_uncomp = if hdr.uncompressed_size_long > 0 {
                    usize::try_from(hdr.uncompressed_size_long).unwrap_or(0)
                } else {
                    hdr.uncompressed_size as usize
                };
                let csize = (hdr.chunk_size as usize).max(1);
                let mut chunks: Vec<Option<Vec<u8>>> = Vec::with_capacity(hdr.chunk_sizes.len());
                for ci in 0..hdr.chunk_sizes.len() {
                    let c_start = ci.saturating_mul(csize);
                    if c_start >= total_uncomp {
                        chunks.push(None);
                        continue;
                    }
                    let c_len = if ci + 1 == hdr.chunk_sizes.len() {
                        total_uncomp - c_start
                    } else {
                        csize.min(total_uncomp - c_start)
                    };
                    match decompress_bundle_range_with(
                        &mut extractor,
                        &self.dir_bundle_raw,
                        c_start,
                        c_len,
                        "dir_path_chunk",
                    ) {
                        Ok(buf) => chunks.push(Some(buf)),
                        Err(_) => chunks.push(None),
                    }
                }
                Some((csize, chunks))
            } else {
                None
            }
        } else {
            None
        };

        for d in &self.dirs {
            let start = d.offset as usize;
            let len = d.size as usize;
            if len == 0 {
                continue;
            }
            let owned_slice: Vec<u8>;
            let slice: &[u8] = if let Some(ref dir_data) = full_opt {
                let end = match start.checked_add(len) {
                    Some(e) if e <= dir_data.len() => e,
                    _ => continue,
                };
                &dir_data[start..end]
            } else if let Some((csize, ref chunks)) = chunk_cache {
                let Some(end) = start.checked_add(len) else {
                    skipped_corrupt += 1;
                    continue;
                };
                let start_ci = start / csize;
                let end_ci = (end - 1) / csize;
                if start_ci == end_ci {
                    let Some(Some(ref cb)) = chunks.get(start_ci) else {
                        skipped_corrupt += 1;
                        continue;
                    };
                    let rel_s = start - start_ci * csize;
                    let rel_e = end - start_ci * csize;
                    if rel_e > cb.len() {
                        skipped_corrupt += 1;
                        continue;
                    }
                    &cb[rel_s..rel_e]
                } else {
                    let mut assembled = Vec::with_capacity(len);
                    let mut ok = true;
                    for ci in start_ci..=end_ci {
                        let Some(Some(ref cb)) = chunks.get(ci) else {
                            ok = false;
                            break;
                        };
                        let cg = ci * csize;
                        let rel_s = start.saturating_sub(cg);
                        let rel_e = (end - cg).min(cb.len());
                        if rel_s > rel_e || rel_e > cb.len() {
                            ok = false;
                            break;
                        }
                        assembled.extend_from_slice(&cb[rel_s..rel_e]);
                    }
                    if !ok || assembled.len() != len {
                        skipped_corrupt += 1;
                        continue;
                    }
                    owned_slice = assembled;
                    &owned_slice
                }
            } else {
                skipped_corrupt += 1;
                continue;
            };
            decoded_dirs += 1;
            let mut pos = 0usize;
            let mut is_base = false;
            let mut bases: Vec<Vec<u8>> = Vec::new();
            while pos + 4 <= slice.len() {
                let cmd = u32::from_le_bytes(slice[pos..pos + 4].try_into().unwrap()) as usize;
                pos += 4;
                if cmd == 0 {
                    is_base = !is_base;
                    if is_base {
                        bases.clear();
                    }
                    continue;
                }
                let nul_rel = match slice[pos..].iter().position(|&b| b == 0) {
                    Some(i) => i,
                    None => break,
                };
                let seg = &slice[pos..pos + nul_rel];
                pos += nul_rel + 1;

                let full_bytes: Vec<u8> = if cmd <= bases.len() {
                    let mut v = Vec::with_capacity(bases[cmd - 1].len() + seg.len());
                    v.extend_from_slice(&bases[cmd - 1]);
                    v.extend_from_slice(seg);
                    v
                } else {
                    seg.to_vec()
                };
                if is_base {
                    bases.push(full_bytes);
                } else {
                    let s = String::from_utf8_lossy(&full_bytes);
                    if predicate(&s) {
                        results.push(s.into_owned());
                    }
                }
            }
        }
        if skipped_corrupt > 0 && decoded_dirs == 0 && !self.dirs.is_empty() {
            return Err(format!(
                "Unable to decode any path directory slices ({} skipped)",
                skipped_corrupt
            ));
        }
        results.sort();
        results.dedup();
        Ok(results)
    }

    /// Remove a single custom bundle slot (matching `pred`) from `self`, restoring all FileRecs
    /// pointing into that bundle back to their original pointers in `orig_index_bytes` (or dropping
    /// whitelisted new virtual paths that did not exist in `orig_index_bytes`).
    /// Adjusts all `bundle_index > removed_bidx` down by 1 so every other orthogonal slot stays 100% intact!
    fn strip_bundle_slot_to_orig<F: Fn(&str) -> bool>(
        &mut self,
        orig_index_bytes: Vec<u8>,
        pred: F,
    ) -> Result<usize, String> {
        let Some(slot_bidx) = self.bundles.iter().position(|b| pred(&b.name)) else {
            return Ok(0);
        };
        let slot_u32 = slot_bidx as u32;
        let mut affected_indices: Vec<usize> = Vec::new();
        let mut affected_hashes: HashSet<u64> = HashSet::new();
        for (i, f) in self.files.iter().enumerate() {
            if f.bundle_index == slot_u32 {
                affected_indices.push(i);
                affected_hashes.insert(f.path_hash);
            }
        }

        let mut restored_count = 0usize;
        if !affected_hashes.is_empty() {
            let orig_scan = scan_index_for_hashes_owned(orig_index_bytes, &affected_hashes)?;
            let live_bundle_idx_by_name: HashMap<String, u32> = self
                .bundles
                .iter()
                .enumerate()
                .map(|(i, b)| (b.name.to_ascii_lowercase(), i as u32))
                .collect();

            for i in affected_indices {
                let h = self.files[i].path_hash;
                if let Some(orig_fr) = orig_scan.matched.get(&h) {
                    let orig_b = orig_scan
                        .bundles
                        .get(orig_fr.bundle_index as usize)
                        .ok_or_else(|| {
                            format!(
                                "Original bundle index {} out of bounds while restoring slot",
                                orig_fr.bundle_index
                            )
                        })?;
                    let mapped_bidx = *live_bundle_idx_by_name
                        .get(&orig_b.name.to_ascii_lowercase())
                        .ok_or_else(|| {
                            format!(
                                "Original bundle '{}' missing in live index while restoring slot",
                                orig_b.name
                            )
                        })?;
                    if mapped_bidx == slot_u32 {
                        return Err(format!(
                            "Original bundle '{}' unexpectedly aliases removed custom slot",
                            orig_b.name
                        ));
                    }
                    self.files[i].bundle_index = mapped_bidx;
                    self.files[i].offset = orig_fr.offset;
                    self.files[i].size = orig_fr.size;
                    restored_count += 1;
                }
            }
        }

        // Drop any FileRecs still pointing to slot_u32 (whitelisted new virtual paths absent from orig_index.bin)
        self.files.retain(|f| f.bundle_index != slot_u32);
        // Remove the custom bundle entry and shift higher bundle indices down by 1
        self.bundles.remove(slot_bidx);
        for f in &mut self.files {
            if f.bundle_index > slot_u32 {
                f.bundle_index -= 1;
            }
        }
        Ok(restored_count)
    }

    /// Safely append whitelisted new virtual paths (e.g., per-tablet private `.it`/`.csd` or
    /// `art/2dart/fonts/poe2lab_*.ttf`) into `dir_bundle_raw` and `dirs` WITHOUT decompressing
    /// opaque/unreadable third-party path chunks! Supports BOTH brand-new directories AND
    /// existing official PoE2 prefix-compressed directories (such as `art/2dart/fonts`).
    fn append_whitelisted_new_paths(&mut self, new_paths: &[String]) -> Result<(), String> {
        if new_paths.is_empty() {
            return Ok(());
        }
        for p in new_paths {
            if !is_allowed_new_vpath(p) {
                return Err(format!("Refusing to inject non-whitelisted new virtual path: {}", p));
            }
        }

        // Group new paths by parent directory
        let mut by_dir: BTreeMap<String, Vec<String>> = BTreeMap::new();
        for p in new_paths {
            let norm = normalize_vpath(p);
            let dir = match norm.rfind('/') {
                Some(i) => norm[..i].to_string(),
                None => String::new(),
            };
            by_dir.entry(dir).or_default().push(norm);
        }

        let hdr = parse_bundle_header(&self.dir_bundle_raw)
            .map_err(|e| format!("Invalid dir_bundle_raw header: {}", e))?;
        let orig_uncomp_u64 = if hdr.uncompressed_size_long > 0 {
            hdr.uncompressed_size_long
        } else {
            hdr.uncompressed_size as u64
        };
        let orig_uncomp = usize::try_from(orig_uncomp_u64)
            .map_err(|_| "dir_bundle_raw uncompressed size overflow".to_string())?;
        let orig_comp_u64 = if hdr.compressed_size_long > 0 {
            hdr.compressed_size_long
        } else {
            hdr.compressed_size as u64
        };
        let orig_comp = usize::try_from(orig_comp_u64)
            .map_err(|_| "dir_bundle_raw compressed size overflow".to_string())?;
        let chunk_size = if hdr.chunk_size > 0 {
            hdr.chunk_size as usize
        } else {
            CHUNK_SIZE
        };
        let data_start = 12usize
            .checked_add(hdr.head_size as usize)
            .ok_or_else(|| "dir_bundle_raw head_size overflow".to_string())?;
        let data_end = data_start
            .checked_add(orig_comp)
            .ok_or_else(|| "dir_bundle_raw data_end overflow".to_string())?;
        if data_end > self.dir_bundle_raw.len() {
            return Err("dir_bundle_raw truncated before data_end".into());
        }
        let chunk_count = hdr.chunk_sizes.len();
        let aligned_len = chunk_count
            .checked_mul(chunk_size)
            .ok_or_else(|| "dir_bundle_raw aligned_len overflow".to_string())?;

        // Build uncompressed path-entry payload for target directories
        let mut addition: Vec<u8> = Vec::new();
        let mut new_dirs: Vec<DirRec> = Vec::new();
        let mut replaced_dirs: Vec<(usize, u32, u32)> = Vec::new();
        let mut extractor = new_boxed_extractor();

        for (dir_key, paths_in_dir) in &by_dir {
            let dir_hash = self.hash_path(dir_key);
            let mut existing_idx: Option<usize> = None;
            let mut prev_bytes: Vec<u8> = Vec::new();
            let mut slice_state = DirSliceState::default();

            for (di, drec) in self.dirs.iter().enumerate() {
                if drec.path_hash == dir_hash {
                    if existing_idx.is_some() {
                        return Err(format!("Ambiguous existing directory entry for {}", dir_key));
                    }
                    existing_idx = Some(di);
                    if drec.size > 0 {
                        prev_bytes = decompress_bundle_range_with(
                            &mut extractor,
                            &self.dir_bundle_raw,
                            drec.offset as usize,
                            drec.size as usize,
                            "whitelisted_dir_slice",
                        )?;
                        slice_state = parse_dir_slice_state(&prev_bytes)?;
                    }
                }
            }

            let mut to_append: Vec<&String> = Vec::new();
            let mut seen_append: HashSet<&str> = HashSet::new();
            for vp in paths_in_dir {
                if !slice_state.existing_paths.contains(vp) && seen_append.insert(vp.as_str()) {
                    to_append.push(vp);
                }
            }
            if to_append.is_empty() && existing_idx.is_some() {
                continue;
            }

            let begin = aligned_len
                .checked_add(addition.len())
                .ok_or_else(|| "Appended dir offset overflow".to_string())?;
            if !prev_bytes.is_empty() {
                addition.extend_from_slice(&prev_bytes);
            }

            // If existing dir already has an active base prefix matching `dir_key/` (with is_base=false),
            // emit compact native prefix-compressed entries; otherwise reset base state to empty and emit full paths.
            let dir_prefix = if dir_key.is_empty() {
                String::new()
            } else {
                format!("{}/", dir_key)
            };
            let matching_base_cmd: Option<u32> = if !slice_state.end_is_base && !dir_prefix.is_empty() {
                slice_state
                    .end_bases
                    .iter()
                    .position(|b| normalize_vpath(b) == dir_prefix)
                    .map(|idx| (idx + 1) as u32)
            } else {
                None
            };

            if let Some(base_cmd) = matching_base_cmd {
                for vp in to_append {
                    let leaf = vp.strip_prefix(&dir_prefix).unwrap_or(vp.as_str());
                    addition.extend_from_slice(&base_cmd.to_le_bytes());
                    addition.extend_from_slice(leaf.as_bytes());
                    addition.push(0u8);
                }
            } else {
                if slice_state.end_is_base {
                    // Close base mode; if bases non-empty, toggle enter+leave to clear bases cleanly
                    addition.extend_from_slice(&0u32.to_le_bytes());
                    if !slice_state.end_bases.is_empty() {
                        addition.extend_from_slice(&0u32.to_le_bytes());
                        addition.extend_from_slice(&0u32.to_le_bytes());
                    }
                } else if !slice_state.end_bases.is_empty() {
                    // Enter base mode (clears bases) then immediately leave base mode (is_base=false, bases=[])
                    addition.extend_from_slice(&0u32.to_le_bytes());
                    addition.extend_from_slice(&0u32.to_le_bytes());
                }
                for vp in to_append {
                    addition.extend_from_slice(&1u32.to_le_bytes());
                    addition.extend_from_slice(vp.as_bytes());
                    addition.push(0u8);
                }
            }

            let combined_size = aligned_len
                .checked_add(addition.len())
                .and_then(|end| end.checked_sub(begin))
                .ok_or_else(|| "Appended dir size overflow".to_string())?;
            if let Some(ei) = existing_idx {
                replaced_dirs.push((ei, begin as u32, combined_size as u32));
            } else {
                new_dirs.push(DirRec {
                    path_hash: dir_hash,
                    offset: begin as u32,
                    size: combined_size as u32,
                    recursive_size: combined_size as u32,
                });
            }
        }

        if addition.is_empty() {
            return Ok(());
        }

        // Preserve compressor from original dir_bundle_raw (Hydra/Mermaid/Kraken/None); default Kraken if empty
        let target_compressor = if chunk_count == 0 && hdr.compressor == 0 {
            COMPRESSOR_KRAKEN
        } else {
            hdr.compressor
        };

        // Handle partial final chunk in original dir_bundle_raw without touching earlier chunks!
        let mut padded_tail: Option<Vec<u8>> = None;
        if chunk_count > 0 && orig_uncomp % chunk_size != 0 {
            let tail_off = (chunk_count - 1) * chunk_size;
            let tail_len = orig_uncomp % chunk_size;
            if let Ok(mut tail_raw) = decompress_bundle_range_with(
                &mut extractor,
                &self.dir_bundle_raw,
                tail_off,
                tail_len,
                "dir_bundle_tail",
            ) {
                tail_raw.resize(chunk_size, 0u8);
                let enc_tail = encode_uncompressed_chunk_for_compressor(&tail_raw, target_compressor)?;
                padded_tail = Some(enc_tail);
            }
            // If tail chunk was already unreadable (third-party corrupt chunk), keep its original bytes untouched!
        }

        // Encode our appended path addition into chunks matching target_compressor
        let mut appended_chunks: Vec<Vec<u8>> = Vec::new();
        let mut pos = 0usize;
        while pos < addition.len() {
            let end = (pos + chunk_size).min(addition.len());
            let enc = encode_uncompressed_chunk_for_compressor(&addition[pos..end], target_compressor)?;
            appended_chunks.push(enc);
            pos = end;
        }

        let kept_comp_len = if padded_tail.is_some() {
            let last_sz = *hdr.chunk_sizes.last().unwrap_or(&0) as usize;
            orig_comp
                .checked_sub(last_sz)
                .ok_or_else(|| "dir_bundle_raw kept_comp_len underflow".to_string())?
        } else {
            orig_comp
        };
        let padded_len = padded_tail.as_ref().map(|v| v.len()).unwrap_or(0);
        let appended_comp_len: usize = appended_chunks.iter().map(|c| c.len()).sum();
        let new_comp_len = kept_comp_len
            .checked_add(padded_len)
            .and_then(|v| v.checked_add(appended_comp_len))
            .ok_or_else(|| "dir_bundle_raw new_comp_len overflow".to_string())?;
        let new_chunk_count = chunk_count + appended_chunks.len();
        let new_uncomp_len = aligned_len
            .checked_add(addition.len())
            .ok_or_else(|| "dir_bundle_raw new_uncomp_len overflow".to_string())?;
        let new_head_size = (48 + new_chunk_count * 4) as u32;
        let trailing_data = &self.dir_bundle_raw[data_end..];

        let mut rebuilt = Vec::with_capacity(12 + (new_head_size as usize) + new_comp_len + trailing_data.len());
        rebuilt.extend_from_slice(&(new_uncomp_len as u32).to_le_bytes());
        rebuilt.extend_from_slice(&(new_comp_len as u32).to_le_bytes());
        rebuilt.extend_from_slice(&new_head_size.to_le_bytes());
        rebuilt.extend_from_slice(&target_compressor.to_le_bytes());
        rebuilt.extend_from_slice(&hdr.unknown.to_le_bytes());
        rebuilt.extend_from_slice(&(new_uncomp_len as u64).to_le_bytes());
        rebuilt.extend_from_slice(&(new_comp_len as u64).to_le_bytes());
        rebuilt.extend_from_slice(&(new_chunk_count as u32).to_le_bytes());
        rebuilt.extend_from_slice(&(chunk_size as u32).to_le_bytes());
        rebuilt.extend_from_slice(&self.dir_bundle_raw[44..60]);

        for (i, &csz) in hdr.chunk_sizes.iter().enumerate() {
            if i + 1 == chunk_count {
                if let Some(ref pt) = padded_tail {
                    rebuilt.extend_from_slice(&(pt.len() as u32).to_le_bytes());
                    continue;
                }
            }
            rebuilt.extend_from_slice(&csz.to_le_bytes());
        }
        for c in &appended_chunks {
            rebuilt.extend_from_slice(&(c.len() as u32).to_le_bytes());
        }
        rebuilt.extend_from_slice(&self.dir_bundle_raw[data_start..data_start + kept_comp_len]);
        if let Some(ref pt) = padded_tail {
            rebuilt.extend_from_slice(pt);
        }
        for c in &appended_chunks {
            rebuilt.extend_from_slice(c);
        }
        rebuilt.extend_from_slice(trailing_data);

        // Mandatory round-trip readback verification of our newly appended path payload!
        let verify_back = decompress_bundle_range_with(
            &mut extractor,
            &rebuilt,
            aligned_len,
            addition.len(),
            "verify_appended_paths",
        )?;
        if verify_back != addition {
            return Err("Appended path directory failed round-trip readback verification".into());
        }

        // Commit updated dir_bundle_raw and dirs table
        self.dir_bundle_raw = rebuilt;
        for (ei, off, sz) in replaced_dirs {
            self.dirs[ei].offset = off;
            self.dirs[ei].size = sz;
            self.dirs[ei].recursive_size = sz;
        }
        self.dirs.extend(new_dirs);
        Ok(())
    }
}

const TABLET_KINDS: [&str; 8] = [
    "breach",
    "expedition",
    "delirium",
    "ritual",
    "irradiated",
    "overseer",
    "abyss",
    "temple",
];

fn is_allowed_tablet_vpath(low: &str) -> bool {
    for kind in TABLET_KINDS {
        if low == format!("metadata/items/toweraugments/poe2lab/{}.it", kind)
            || low == format!("data/statdescriptions/poe2lab/{}_tablet_stat_descriptions.csd", kind)
        {
            return true;
        }
    }
    false
}

fn is_allowed_font_vpath(low: &str) -> bool {
    if let Some(rest) = low.strip_prefix("art/2dart/fonts/poe2lab_") {
        if let Some(stem) = rest.strip_suffix(".ttf") {
            return !stem.is_empty()
                && !stem.contains('/')
                && !stem.contains('\\')
                && !stem.contains("..");
        }
    }
    false
}

fn is_allowed_new_vpath(vpath: &str) -> bool {
    let low = normalize_vpath(vpath);
    is_allowed_tablet_vpath(&low) || is_allowed_font_vpath(&low)
}

fn encode_uncompressed_chunk_for_compressor(raw_chunk: &[u8], compressor: i32) -> Result<Vec<u8>, String> {
    if raw_chunk.is_empty() {
        return Ok(Vec::new());
    }
    match compressor {
        3 => Ok(raw_chunk.to_vec()), // Uncompressed raw
        8 | 12 => {
            // Kraken (8) / Hydra (12 — multi-codec container accepting Kraken blocks)
            let mut out = Vec::with_capacity(2 + raw_chunk.len());
            out.push(0xCC);
            out.push(0x06);
            out.extend_from_slice(raw_chunk);
            Ok(out)
        }
        9 | 11 => {
            // Mermaid (9) / Selkie (11)
            let mut out = Vec::with_capacity(2 + raw_chunk.len());
            out.push(0xCC);
            out.push(0x0A);
            out.extend_from_slice(raw_chunk);
            Ok(out)
        }
        13 => {
            // Leviathan (13)
            let mut out = Vec::with_capacity(2 + raw_chunk.len());
            out.push(0xCC);
            out.push(0x0C);
            out.extend_from_slice(raw_chunk);
            Ok(out)
        }
        10 => {
            // BitKnit (10)
            let mut out = Vec::with_capacity(2 + raw_chunk.len());
            out.push(0xCC);
            out.push(0x0B);
            out.extend_from_slice(raw_chunk);
            Ok(out)
        }
        7 => {
            // LZNA (7)
            let mut out = Vec::with_capacity(2 + raw_chunk.len());
            out.push(0xCC);
            out.push(0x05);
            out.extend_from_slice(raw_chunk);
            Ok(out)
        }
        4 => {
            // LZB16 (4)
            let mut out = Vec::with_capacity(2 + raw_chunk.len());
            out.push(0xCC);
            out.push(0x02);
            out.extend_from_slice(raw_chunk);
            Ok(out)
        }
        other => Err(format!(
            "Unsupported path bundle compressor {} when appending new tablet paths",
            other
        )),
    }
}

#[derive(Default)]
struct DirSliceState {
    existing_paths: HashSet<String>,
    end_is_base: bool,
    end_bases: Vec<String>,
}

fn parse_dir_slice_state(slice: &[u8]) -> Result<DirSliceState, String> {
    let mut pos = 0usize;
    let mut is_base = false;
    let mut bases: Vec<Vec<u8>> = Vec::new();
    let mut existing_paths: HashSet<String> = HashSet::new();
    while pos + 4 <= slice.len() {
        let cmd = u32::from_le_bytes(slice[pos..pos + 4].try_into().unwrap()) as usize;
        pos += 4;
        if cmd == 0 {
            is_base = !is_base;
            if is_base {
                bases.clear();
            }
            continue;
        }
        let nul_rel = slice[pos..]
            .iter()
            .position(|&b| b == 0)
            .ok_or_else(|| "Unterminated path entry in directory slice".to_string())?;
        let seg = &slice[pos..pos + nul_rel];
        pos += nul_rel + 1;
        let full_bytes: Vec<u8> = if cmd <= bases.len() {
            let mut v = Vec::with_capacity(bases[cmd - 1].len() + seg.len());
            v.extend_from_slice(&bases[cmd - 1]);
            v.extend_from_slice(seg);
            v
        } else {
            seg.to_vec()
        };
        if is_base {
            bases.push(full_bytes);
        } else {
            let s = String::from_utf8_lossy(&full_bytes);
            existing_paths.insert(normalize_vpath(&s));
        }
    }
    if pos != slice.len() {
        return Err("Trailing truncated bytes in directory slice".into());
    }
    Ok(DirSliceState {
        existing_paths,
        end_is_base: is_base,
        end_bases: bases
            .into_iter()
            .map(|b| String::from_utf8_lossy(&b).into_owned())
            .collect(),
    })
}

// =========================================================================
// Content.ggpk Reader & Safe Append/Restore Support (Official Standalone)
// =========================================================================

fn murmur2_ggpk_name(name: &str, _version: u32) -> u32 {
    // Matches LibGGPK3 TreeNode.GetNameHash: always lowercase UTF-16LE bytes, seed = 0
    let lower = name.to_lowercase();
    let mut bytes = Vec::with_capacity(lower.len() * 2);
    for u in lower.encode_utf16() {
        bytes.extend_from_slice(&u.to_le_bytes());
    }
    let m: u32 = 0x5BD1_E995;
    let r: u32 = 24;
    let mut h: u32 = bytes.len() as u32;
    let mut i = 0usize;
    while i + 4 <= bytes.len() {
        let mut k = u32::from_le_bytes(bytes[i..i + 4].try_into().unwrap());
        k = k.wrapping_mul(m);
        k ^= k >> r;
        k = k.wrapping_mul(m);
        h = h.wrapping_mul(m);
        h ^= k;
        i += 4;
    }
    let rem = bytes.len() - i;
    if rem == 3 {
        h ^= (bytes[i + 2] as u32) << 16;
    }
    if rem >= 2 {
        h ^= (bytes[i + 1] as u32) << 8;
    }
    if rem >= 1 {
        h ^= bytes[i] as u32;
        h = h.wrapping_mul(m);
    }
    h ^= h >> 13;
    h = h.wrapping_mul(m);
    h ^= h >> 15;
    h
}

#[derive(Debug, Clone)]
struct GgpkDirEntry {
    name_hash: u32,
    offset: u64,
}

#[allow(dead_code)]
#[derive(Debug, Clone)]
struct GgpkDir {
    offset: u64,
    length: u32,
    name: String,
    hash: [u8; 32],
    entries: Vec<GgpkDirEntry>,
}

#[allow(dead_code)]
#[derive(Debug, Clone)]
struct GgpkFile {
    offset: u64,
    length: u32,
    name: String,
    hash: [u8; 32],
    data_offset: u64,
    data_len: u64,
}

#[derive(Debug, Clone, Copy)]
struct GgpkOrigHashes {
    root_hash: [u8; 32],
    b2_hash: [u8; 32],
    content_hash: Option<[u8; 32]>,
    idx_hash: [u8; 32],
}

impl GgpkOrigHashes {
    fn from_manifest(m: &BackupManifest) -> Option<Self> {
        let root_hash = parse_hex32(&m.ggpk_orig_root_hash)?;
        let b2_hash = parse_hex32(&m.ggpk_orig_b2_hash)?;
        let idx_hash = parse_hex32(&m.ggpk_orig_idx_hash)?;
        let content_hash = parse_hex32(&m.ggpk_orig_content_hash);
        Some(Self {
            root_hash,
            b2_hash,
            content_hash,
            idx_hash,
        })
    }

    fn save_to_manifest(&self, m: &mut BackupManifest) {
        m.ggpk_orig_root_hash = bytes32_to_hex(&self.root_hash);
        m.ggpk_orig_b2_hash = bytes32_to_hex(&self.b2_hash);
        m.ggpk_orig_idx_hash = bytes32_to_hex(&self.idx_hash);
        m.ggpk_orig_content_hash = self
            .content_hash
            .as_ref()
            .map(bytes32_to_hex)
            .unwrap_or_default();
    }
}

struct GgpkArchive {
    file: File,
    version: u32,
    root_dir_offset: u64,
    root_entry_ptr_offset: u64,
}

impl GgpkArchive {
    fn open(path: &Path, writable: bool) -> Result<Self, String> {
        let mut file = OpenOptions::new()
            .read(true)
            .write(writable)
            .open(path)
            .map_err(|e| format!("Failed to open Content.ggpk: {}", e))?;
        let mut hdr = [0u8; 28];
        file.seek(SeekFrom::Start(0)).map_err(|e| e.to_string())?;
        file.read_exact(&mut hdr).map_err(|e| e.to_string())?;
        if &hdr[4..8] != b"GGPK" {
            return Err("Invalid Content.ggpk header tag".into());
        }
        let rec_len = u32::from_le_bytes(hdr[0..4].try_into().unwrap()) as usize;
        if !(20..=4096).contains(&rec_len) {
            return Err(format!("Invalid Content.ggpk root header length: {}", rec_len));
        }
        let version = u32::from_le_bytes(hdr[8..12].try_into().unwrap());
        let child_count = (rec_len.saturating_sub(12)) / 8;
        let mut full_hdr = vec![0u8; rec_len];
        file.seek(SeekFrom::Start(0)).map_err(|e| e.to_string())?;
        file.read_exact(&mut full_hdr).map_err(|e| e.to_string())?;
        let mut root_dir_offset = 0u64;
        let mut root_entry_ptr_offset = 0u64;
        for ci in 0..child_count {
            let ptr_off = 12 + ci * 8;
            let child_off = u64::from_le_bytes(full_hdr[ptr_off..ptr_off + 8].try_into().unwrap());
            let mut tag_buf = [0u8; 8];
            file.seek(SeekFrom::Start(child_off)).map_err(|e| e.to_string())?;
            if file.read_exact(&mut tag_buf).is_ok() && &tag_buf[4..8] == b"PDIR" {
                root_dir_offset = child_off;
                root_entry_ptr_offset = ptr_off as u64;
                break;
            }
        }
        if root_dir_offset == 0 {
            return Err("Could not locate root PDIR inside Content.ggpk".into());
        }
        Ok(GgpkArchive {
            file,
            version,
            root_dir_offset,
            root_entry_ptr_offset,
        })
    }

    fn read_name_bytes(&self, buf: &[u8], char_count: usize) -> String {
        if self.version == 4 {
            let max_c = char_count.min(buf.len() / 4);
            let mut s = String::new();
            for i in 0..max_c {
                let cp = u32::from_le_bytes(buf[i * 4..i * 4 + 4].try_into().unwrap());
                if cp == 0 {
                    break;
                }
                if let Some(c) = char::from_u32(cp) {
                    s.push(c);
                }
            }
            s
        } else {
            let max_c = char_count.min(buf.len() / 2);
            let mut u16s = Vec::with_capacity(max_c);
            for i in 0..max_c {
                let u = u16::from_le_bytes(buf[i * 2..i * 2 + 2].try_into().unwrap());
                if u == 0 {
                    break;
                }
                u16s.push(u);
            }
            String::from_utf16_lossy(&u16s)
        }
    }

    fn read_dir(&mut self, offset: u64) -> Result<GgpkDir, String> {
        self.file.seek(SeekFrom::Start(offset)).map_err(|e| e.to_string())?;
        let mut fixed = [0u8; 48];
        self.file.read_exact(&mut fixed).map_err(|e| e.to_string())?;
        let length = u32::from_le_bytes(fixed[0..4].try_into().unwrap());
        if &fixed[4..8] != b"PDIR" {
            return Err(format!("Expected PDIR at offset {}", offset));
        }
        let name_len = u32::from_le_bytes(fixed[8..12].try_into().unwrap()) as usize;
        let entry_count = u32::from_le_bytes(fixed[12..16].try_into().unwrap()) as usize;
        if name_len > 4096 || entry_count > 2_000_000 {
            return Err(format!(
                "Corrupt PDIR header at {}: name_len={}, entry_count={}",
                offset, name_len, entry_count
            ));
        }
        let mut hash = [0u8; 32];
        hash.copy_from_slice(&fixed[16..48]);
        let name_byte_len = name_len * if self.version == 4 { 4 } else { 2 };
        let rest_len = name_byte_len
            .checked_add(entry_count.saturating_mul(12))
            .ok_or_else(|| format!("PDIR size overflow at {}", offset))?;
        if (48usize + rest_len) as u64 > (length as u64) {
            return Err(format!("PDIR record truncated at {} (len={})", offset, length));
        }
        let mut rest = vec![0u8; rest_len];
        self.file.read_exact(&mut rest).map_err(|e| e.to_string())?;
        let name = self.read_name_bytes(&rest[..name_byte_len], name_len);
        let mut entries = Vec::with_capacity(entry_count);
        for i in 0..entry_count {
            let eo = name_byte_len + i * 12;
            let nh = u32::from_le_bytes(rest[eo..eo + 4].try_into().unwrap());
            let off = u64::from_le_bytes(rest[eo + 4..eo + 12].try_into().unwrap());
            entries.push(GgpkDirEntry {
                name_hash: nh,
                offset: off,
            });
        }
        Ok(GgpkDir {
            offset,
            length,
            name,
            hash,
            entries,
        })
    }

    fn read_file_meta(&mut self, offset: u64) -> Result<GgpkFile, String> {
        self.file.seek(SeekFrom::Start(offset)).map_err(|e| e.to_string())?;
        let mut fixed = [0u8; 44];
        self.file.read_exact(&mut fixed).map_err(|e| e.to_string())?;
        let length = u32::from_le_bytes(fixed[0..4].try_into().unwrap());
        if &fixed[4..8] != b"FILE" {
            return Err(format!("Expected FILE at offset {}", offset));
        }
        let name_len = u32::from_le_bytes(fixed[8..12].try_into().unwrap()) as usize;
        if name_len > 4096 {
            return Err(format!("Corrupt FILE name_len {} at {}", name_len, offset));
        }
        let mut hash = [0u8; 32];
        hash.copy_from_slice(&fixed[12..44]);
        let name_byte_len = name_len * if self.version == 4 { 4 } else { 2 };
        if (44 + name_byte_len) as u64 > (length as u64) {
            return Err(format!("Corrupt FILE record at {} (len={})", offset, length));
        }
        let mut nbuf = vec![0u8; name_byte_len];
        self.file.read_exact(&mut nbuf).map_err(|e| e.to_string())?;
        let name = self.read_name_bytes(&nbuf, name_len);
        let data_offset = offset + 44 + (name_byte_len as u64);
        let data_len = (length as u64) - (44 + (name_byte_len as u64));
        Ok(GgpkFile {
            offset,
            length,
            name,
            hash,
            data_offset,
            data_len,
        })
    }

    fn read_record_name_and_tag(&mut self, offset: u64) -> Result<([u8; 4], String, [u8; 32]), String> {
        self.file.seek(SeekFrom::Start(offset)).map_err(|e| e.to_string())?;
        let mut hdr = [0u8; 16];
        self.file.read_exact(&mut hdr).map_err(|e| e.to_string())?;
        let mut tag = [0u8; 4];
        tag.copy_from_slice(&hdr[4..8]);
        if &tag != b"PDIR" && &tag != b"FILE" {
            return Err(format!("Unexpected GGPK record tag {:?} at {}", &tag, offset));
        }
        let name_len = u32::from_le_bytes(hdr[8..12].try_into().unwrap()) as usize;
        if name_len > 4096 {
            return Err(format!("Corrupt GGPK record name_len {} at {}", name_len, offset));
        }
        let mut hash = [0u8; 32];
        if &tag == b"PDIR" {
            self.file.seek(SeekFrom::Start(offset + 16)).map_err(|e| e.to_string())?;
            self.file.read_exact(&mut hash).map_err(|e| e.to_string())?;
        } else {
            self.file.seek(SeekFrom::Start(offset + 12)).map_err(|e| e.to_string())?;
            self.file.read_exact(&mut hash).map_err(|e| e.to_string())?;
        }
        let name_byte_len = name_len * if self.version == 4 { 4 } else { 2 };
        let mut nbuf = vec![0u8; name_byte_len];
        self.file.read_exact(&mut nbuf).map_err(|e| e.to_string())?;
        let name = self.read_name_bytes(&nbuf, name_len);
        Ok((tag, name, hash))
    }

    fn find_child_in_dir(&mut self, dir: &GgpkDir, target_name: &str) -> Result<Option<(usize, [u8; 4], u64)>, String> {
        let want_hash = murmur2_ggpk_name(target_name, self.version);
        let want_low = target_name.to_lowercase();
        // Fast check by hash first
        for (idx, e) in dir.entries.iter().enumerate() {
            if e.name_hash == want_hash {
                if let Ok((tag, nm, _)) = self.read_record_name_and_tag(e.offset) {
                    if nm.to_lowercase() == want_low {
                        return Ok(Some((idx, tag, e.offset)));
                    }
                }
            }
        }
        // Resilient linear fallback for third-party patched GGPKs
        for (idx, e) in dir.entries.iter().enumerate() {
            if let Ok((tag, nm, _)) = self.read_record_name_and_tag(e.offset) {
                if nm.to_lowercase() == want_low {
                    return Ok(Some((idx, tag, e.offset)));
                }
            }
        }
        Ok(None)
    }

    fn find_file_path(&mut self, rel_path: &str) -> Result<Option<GgpkFile>, String> {
        let segs: Vec<&str> = rel_path
            .split(|c| c == '/' || c == '\\')
            .filter(|s| !s.is_empty())
            .collect();
        if segs.is_empty() {
            return Ok(None);
        }
        let mut cur_dir = self.read_dir(self.root_dir_offset)?;
        for (i, seg) in segs.iter().enumerate() {
            let found = self.find_child_in_dir(&cur_dir, seg)?;
            let Some((_, tag, off)) = found else {
                return Ok(None);
            };
            if i + 1 == segs.len() {
                if &tag == b"FILE" {
                    return Ok(Some(self.read_file_meta(off)?));
                }
                return Ok(None);
            } else if &tag == b"PDIR" {
                cur_dir = self.read_dir(off)?;
            } else {
                return Ok(None);
            }
        }
        Ok(None)
    }

    fn find_bundle_file_resilient(&mut self, rel_with_ext: &str) -> Result<Option<GgpkFile>, String> {
        let norm = rel_with_ext.replace('\\', "/");
        let norm = norm.trim_start_matches('/');
        if let Some(f) = self.find_file_path(&format!("Bundles2/{}", norm))? {
            return Ok(Some(f));
        }
        if let Some(f) = self.find_file_path(norm)? {
            return Ok(Some(f));
        }
        if let Some(f) = self.find_file_path(&format!("Bundles2/Content/{}", norm))? {
            return Ok(Some(f));
        }
        // Fallback: third-party patcher stored the full relative path as a flat FILE entry inside Bundles2
        let want_low = norm.to_ascii_lowercase();
        let root_dir = self.read_dir(self.root_dir_offset)?;
        if let Some((_, b2_tag, b2_off)) = self.find_child_in_dir(&root_dir, "Bundles2")? {
            if &b2_tag == b"PDIR" {
                let b2_dir = self.read_dir(b2_off)?;
                for e in &b2_dir.entries {
                    if let Ok((tag, nm, _)) = self.read_record_name_and_tag(e.offset) {
                        if &tag == b"FILE" {
                            let nm_norm = nm
                                .replace('\\', "/")
                                .trim_start_matches('/')
                                .to_ascii_lowercase();
                            if nm_norm == want_low {
                                return Ok(Some(self.read_file_meta(e.offset)?));
                            }
                        }
                    }
                }
            }
        }
        Ok(None)
    }

    fn read_file_bytes(&mut self, f: &GgpkFile) -> Result<Vec<u8>, String> {
        let mut buf = vec![0u8; f.data_len as usize];
        self.file.seek(SeekFrom::Start(f.data_offset)).map_err(|e| e.to_string())?;
        self.file.read_exact(&mut buf).map_err(|e| e.to_string())?;
        Ok(buf)
    }

    fn encode_name_with_null(&self, name: &str) -> (u32, Vec<u8>) {
        if self.version == 4 {
            let mut v = Vec::new();
            let mut cnt = 0u32;
            for ch in name.chars() {
                v.extend_from_slice(&(ch as u32).to_le_bytes());
                cnt += 1;
            }
            v.extend_from_slice(&0u32.to_le_bytes());
            (cnt + 1, v)
        } else {
            let mut v = Vec::new();
            let mut cnt = 0u32;
            for u in name.encode_utf16() {
                v.extend_from_slice(&u.to_le_bytes());
                cnt += 1;
            }
            v.extend_from_slice(&0u16.to_le_bytes());
            (cnt + 1, v)
        }
    }

    #[allow(dead_code)]
    fn append_file_record(&mut self, name: &str, data: &[u8]) -> Result<(u64, [u8; 32]), String> {
        self.append_file_record_with_hash(name, data, None)
    }

    fn append_file_record_with_hash(
        &mut self,
        name: &str,
        data: &[u8],
        hash_override: Option<[u8; 32]>,
    ) -> Result<(u64, [u8; 32]), String> {
        let off = self.file.seek(SeekFrom::End(0)).map_err(|e| e.to_string())?;
        let (nlen, nbytes) = self.encode_name_with_null(name);
        let hash = hash_override.unwrap_or_else(|| sha256_bytes(data));
        let rec_len = (44 + nbytes.len() + data.len()) as u32;
        self.file.write_all(&rec_len.to_le_bytes()).map_err(|e| e.to_string())?;
        self.file.write_all(b"FILE").map_err(|e| e.to_string())?;
        self.file.write_all(&nlen.to_le_bytes()).map_err(|e| e.to_string())?;
        self.file.write_all(&hash).map_err(|e| e.to_string())?;
        self.file.write_all(&nbytes).map_err(|e| e.to_string())?;
        self.file.write_all(data).map_err(|e| e.to_string())?;
        Ok((off, hash))
    }

    #[allow(dead_code)]
    fn append_dir_record(&mut self, name: &str, entries: &[GgpkDirEntry]) -> Result<(u64, [u8; 32]), String> {
        self.append_dir_record_with_hash(name, entries, None)
    }

    fn append_dir_record_with_hash(
        &mut self,
        name: &str,
        entries: &[GgpkDirEntry],
        hash_override: Option<[u8; 32]>,
    ) -> Result<(u64, [u8; 32]), String> {
        let mut sorted = entries.to_vec();
        sorted.sort_by_key(|e| e.name_hash);
        let dir_hash = if let Some(h) = hash_override {
            h
        } else {
            let mut combined_hashes = Vec::with_capacity(sorted.len() * 32);
            for e in &sorted {
                let (_, _, chash) = self.read_record_name_and_tag(e.offset)?;
                combined_hashes.extend_from_slice(&chash);
            }
            sha256_bytes(&combined_hashes)
        };
        let off = self.file.seek(SeekFrom::End(0)).map_err(|e| e.to_string())?;
        let (nlen, nbytes) = self.encode_name_with_null(name);
        let rec_len = (48 + nbytes.len() + sorted.len() * 12) as u32;
        self.file.write_all(&rec_len.to_le_bytes()).map_err(|e| e.to_string())?;
        self.file.write_all(b"PDIR").map_err(|e| e.to_string())?;
        self.file.write_all(&nlen.to_le_bytes()).map_err(|e| e.to_string())?;
        self.file.write_all(&(sorted.len() as u32).to_le_bytes()).map_err(|e| e.to_string())?;
        self.file.write_all(&dir_hash).map_err(|e| e.to_string())?;
        self.file.write_all(&nbytes).map_err(|e| e.to_string())?;
        for e in &sorted {
            self.file.write_all(&e.name_hash.to_le_bytes()).map_err(|e| e.to_string())?;
            self.file.write_all(&e.offset.to_le_bytes()).map_err(|e| e.to_string())?;
        }
        Ok((off, dir_hash))
    }

    /// Read official 32-byte GGPK header hashes for ROOT, Bundles2, Bundles2/Content (if present), and Bundles2/_.index.bin.
    fn read_tree_hashes_at(&mut self, root_offset: u64) -> Result<GgpkOrigHashes, String> {
        let root_dir = self.read_dir(root_offset)?;
        let Some((_, b2_tag, b2_off)) = self.find_child_in_dir(&root_dir, "Bundles2")? else {
            return Err("Bundles2 directory not found in Content.ggpk".into());
        };
        if &b2_tag != b"PDIR" {
            return Err("Bundles2 is not a PDIR in Content.ggpk".into());
        }
        let b2_dir = self.read_dir(b2_off)?;
        let Some((_, idx_tag, idx_off)) = self.find_child_in_dir(&b2_dir, "_.index.bin")? else {
            return Err("_.index.bin entry missing in Content.ggpk/Bundles2".into());
        };
        if &idx_tag != b"FILE" {
            return Err("_.index.bin is not a FILE in Content.ggpk/Bundles2".into());
        }
        let (_, _, idx_hash) = self.read_record_name_and_tag(idx_off)?;
        let content_hash = if let Some((_, c_tag, c_off)) = self.find_child_in_dir(&b2_dir, "Content")? {
            if &c_tag == b"PDIR" {
                Some(self.read_dir(c_off)?.hash)
            } else {
                None
            }
        } else {
            None
        };
        Ok(GgpkOrigHashes {
            root_hash: root_dir.hash,
            b2_hash: b2_dir.hash,
            content_hash,
            idx_hash,
        })
    }

    /// Append a custom bundle and patched _.index.bin into Content.ggpk while preserving ALL official
    /// GGPK header hashes (ROOT, Bundles2, Bundles2/Content, and Bundles2/_.index.bin).
    ///
    /// Why this is required for PoE2 1.0 Standalone (`PathOfExile.exe` patching protocol v7):
    /// - `PathOfExile.exe` ALWAYS queries folder `Bundles2` on launch even on an unmodified client,
    ///   and checks `FILE("Bundles2/_.index.bin").hash` plus prunes unknown direct children of `Bundles2`.
    /// - `PathOfExile.exe` NEVER recurses into `Bundles2/Content` while `PDIR("Bundles2/Content").hash`
    ///   matches the official server hash.
    /// - Placing `poe2lab_*.bundle.bin` inside `Bundles2/Content/` keeps `Bundles2`'s direct child list
    ///   100% identical to official GGG, and preserving the 4 official hashes prevents launcher reverts
    ///   on current version while still allowing clean automatic updates on future GGG game patches!
    fn patch_bundle_and_index(
        &mut self,
        bundle_rel_no_ext: &str,
        legacy_top_fname: &str,
        encoded_bundle: &[u8],
        new_idx_bytes: &[u8],
        preserve: &GgpkOrigHashes,
    ) -> Result<u64, String> {
        let root_dir = self.read_dir(self.root_dir_offset)?;
        let Some((b2_entry_idx, b2_tag, b2_off)) = self.find_child_in_dir(&root_dir, "Bundles2")? else {
            return Err("Bundles2 directory not found in Content.ggpk".into());
        };
        if &b2_tag != b"PDIR" {
            return Err("Bundles2 is not a PDIR in Content.ggpk".into());
        }
        let mut b2_dir = self.read_dir(b2_off)?;

        let (sub_dir_opt, leaf_fname) = if let Some((sd, leaf)) = bundle_rel_no_ext.split_once('/') {
            (Some(sd), format!("{}.bundle.bin", leaf))
        } else {
            (None, format!("{}.bundle.bin", bundle_rel_no_ext))
        };

        let (cb_off, _) = self.append_file_record_with_hash(&leaf_fname, encoded_bundle, None)?;
        let (idx_off, _) =
            self.append_file_record_with_hash("_.index.bin", new_idx_bytes, Some(preserve.idx_hash))?;

        if let Some(sub_dir_name) = sub_dir_opt {
            let Some((sd_entry_idx, sd_tag, sd_off)) = self.find_child_in_dir(&b2_dir, sub_dir_name)? else {
                return Err(format!("Bundles2/{} directory not found in Content.ggpk", sub_dir_name));
            };
            if &sd_tag != b"PDIR" {
                return Err(format!("Bundles2/{} is not a PDIR in Content.ggpk", sub_dir_name));
            }
            let mut sub_dir = self.read_dir(sd_off)?;
            if let Some((ci, _, _)) = self.find_child_in_dir(&sub_dir, &leaf_fname)? {
                sub_dir.entries[ci].offset = cb_off;
            } else {
                sub_dir.entries.push(GgpkDirEntry {
                    name_hash: murmur2_ggpk_name(&leaf_fname, self.version),
                    offset: cb_off,
                });
            }
            let sub_hash = preserve.content_hash.unwrap_or(sub_dir.hash);
            let (new_sub_off, _) =
                self.append_dir_record_with_hash(&sub_dir.name, &sub_dir.entries, Some(sub_hash))?;
            b2_dir.entries[sd_entry_idx].offset = new_sub_off;

            // Remove any legacy top-level custom bundle entry directly inside Bundles2 if present
            if !legacy_top_fname.is_empty() {
                if let Some((li, _, _)) = self.find_child_in_dir(&b2_dir, legacy_top_fname)? {
                    b2_dir.entries.remove(li);
                }
            }
        } else if let Some((ci, _, _)) = self.find_child_in_dir(&b2_dir, &leaf_fname)? {
            b2_dir.entries[ci].offset = cb_off;
        } else {
            b2_dir.entries.push(GgpkDirEntry {
                name_hash: murmur2_ggpk_name(&leaf_fname, self.version),
                offset: cb_off,
            });
        }

        if let Some((ii, _, _)) = self.find_child_in_dir(&b2_dir, "_.index.bin")? {
            b2_dir.entries[ii].offset = idx_off;
        } else {
            return Err("_.index.bin entry missing in Content.ggpk/Bundles2".into());
        }

        let (new_b2_off, _) =
            self.append_dir_record_with_hash(&b2_dir.name, &b2_dir.entries, Some(preserve.b2_hash))?;
        let mut new_root_entries = root_dir.entries.clone();
        new_root_entries[b2_entry_idx].offset = new_b2_off;
        let (new_root_off, _) =
            self.append_dir_record_with_hash(&root_dir.name, &new_root_entries, Some(preserve.root_hash))?;
        self.update_root_pointer(new_root_off)?;
        Ok(new_root_off)
    }

    /// Remove a single custom bundle (e.g. `Content/poe2lab_vfx`) and update `Bundles2/_.index.bin`
    /// while leaving all other sibling custom bundles inside `Bundles2/Content` untouched and
    /// preserving all 4 official GGPK v3 header hashes!
    fn remove_bundle_and_update_index(
        &mut self,
        bundle_rel_no_ext: &str,
        legacy_top_fname: &str,
        new_idx_bytes: &[u8],
        preserve: &GgpkOrigHashes,
    ) -> Result<u64, String> {
        let root_dir = self.read_dir(self.root_dir_offset)?;
        let Some((b2_entry_idx, b2_tag, b2_off)) = self.find_child_in_dir(&root_dir, "Bundles2")? else {
            return Err("Bundles2 directory not found in Content.ggpk".into());
        };
        if &b2_tag != b"PDIR" {
            return Err("Bundles2 is not a PDIR in Content.ggpk".into());
        }
        let mut b2_dir = self.read_dir(b2_off)?;

        let (sub_dir_opt, leaf_fname) = if let Some((sd, leaf)) = bundle_rel_no_ext.split_once('/') {
            (Some(sd), format!("{}.bundle.bin", leaf))
        } else {
            (None, format!("{}.bundle.bin", bundle_rel_no_ext))
        };

        let (idx_off, _) =
            self.append_file_record_with_hash("_.index.bin", new_idx_bytes, Some(preserve.idx_hash))?;

        if let Some(sub_dir_name) = sub_dir_opt {
            if let Some((sd_entry_idx, sd_tag, sd_off)) = self.find_child_in_dir(&b2_dir, sub_dir_name)? {
                if &sd_tag == b"PDIR" {
                    let mut sub_dir = self.read_dir(sd_off)?;
                    if let Some((ci, _, _)) = self.find_child_in_dir(&sub_dir, &leaf_fname)? {
                        sub_dir.entries.remove(ci);
                        let sub_hash = preserve.content_hash.unwrap_or(sub_dir.hash);
                        let (new_sub_off, _) = self.append_dir_record_with_hash(
                            &sub_dir.name,
                            &sub_dir.entries,
                            Some(sub_hash),
                        )?;
                        b2_dir.entries[sd_entry_idx].offset = new_sub_off;
                    }
                }
            }
            if !legacy_top_fname.is_empty() {
                if let Some((li, _, _)) = self.find_child_in_dir(&b2_dir, legacy_top_fname)? {
                    b2_dir.entries.remove(li);
                }
            }
        } else if let Some((ci, _, _)) = self.find_child_in_dir(&b2_dir, &leaf_fname)? {
            b2_dir.entries.remove(ci);
        }

        if let Some((ii, _, _)) = self.find_child_in_dir(&b2_dir, "_.index.bin")? {
            b2_dir.entries[ii].offset = idx_off;
        } else {
            return Err("_.index.bin entry missing in Content.ggpk/Bundles2".into());
        }

        let (new_b2_off, _) =
            self.append_dir_record_with_hash(&b2_dir.name, &b2_dir.entries, Some(preserve.b2_hash))?;
        let mut new_root_entries = root_dir.entries.clone();
        new_root_entries[b2_entry_idx].offset = new_b2_off;
        let (new_root_off, _) =
            self.append_dir_record_with_hash(&root_dir.name, &new_root_entries, Some(preserve.root_hash))?;
        self.update_root_pointer(new_root_off)?;
        Ok(new_root_off)
    }

    fn update_root_pointer(&mut self, new_root_offset: u64) -> Result<(), String> {
        self.file
            .seek(SeekFrom::Start(self.root_entry_ptr_offset))
            .map_err(|e| e.to_string())?;
        self.file
            .write_all(&new_root_offset.to_le_bytes())
            .map_err(|e| e.to_string())?;
        self.file.sync_all().map_err(|e| e.to_string())?;
        self.root_dir_offset = new_root_offset;
        Ok(())
    }
}

// =========================================================================
// Unified Client Abstraction (Bundles2 OR Content.ggpk) + Backup Manifest
// =========================================================================

#[derive(Debug, Serialize, Deserialize, Default, Clone)]
struct BackupManifest {
    client_kind: String,
    orig_index_sha256: String,
    patched_index_sha256: String,
    patched_files: Vec<String>,
    // For Content.ggpk instant atomic rollback
    ggpk_orig_root_offset: u64,
    ggpk_orig_file_size: u64,
    // Dual-bundle Global ZH localization slot (100% backwards-compatible)
    #[serde(default)]
    zh_patched_files: Vec<String>,
    #[serde(default, skip_serializing_if = "BTreeMap::is_empty")]
    zh_entries: BTreeMap<String, [u32; 2]>,
    #[serde(default)]
    zh_mode: String,
    #[serde(default)]
    zh_slot: String,
    #[serde(default)]
    zh_font: String,
    #[serde(default)]
    zh_keep_en_item_names: bool,
    // Third orthogonal VFX / Performance Optimization slot (100% backwards-compatible)
    #[serde(default)]
    vfx_patched_files: Vec<String>,
    #[serde(default, skip_serializing_if = "String::is_empty")]
    vfx_bundle_sha256: String,
    // Standalone Content.ggpk post-ZH base snapshot (prevents tail bloat on repeated --merge / --preserve-zh)
    #[serde(default)]
    ggpk_zh_base_root_offset: u64,
    #[serde(default)]
    ggpk_zh_base_file_size: u64,
    #[serde(default, skip_serializing_if = "String::is_empty")]
    ggpk_zh_base_index_sha256: String,
    // Official GGPK header hashes preserved across patches so Standalone PathOfExile.exe never reverts (v2.7.7+)
    #[serde(default)]
    ggpk_orig_root_hash: String,
    #[serde(default)]
    ggpk_orig_b2_hash: String,
    #[serde(default)]
    ggpk_orig_content_hash: String,
    #[serde(default)]
    ggpk_orig_idx_hash: String,
    // Patch engine / app / glossary version tracking + third-party baseline flag (v2.7.3+)
    #[serde(default)]
    patch_engine_version: String,
    #[serde(default)]
    app_version: String,
    #[serde(default)]
    glossary_sha256: String,
    #[serde(default)]
    third_party_base: bool,
    // Files explicitly imported through the local patch importer remain
    // user-owned even if their physical owner is our normal price slot.
    #[serde(default)]
    imported_files: Vec<String>,
}

#[derive(Debug, Default, Clone)]
struct PatchMetaArgs {
    conflict_mode: String, // "" | "update" | "overwrite" | "snapshot" | "external" | "import"
    join_last: bool,
    patch_engine_version: String,
    app_version: String,
    glossary_sha256: String,
    expected_index_sha: String,
}

enum ClientKind {
    Bundles2(PathBuf),
    Ggpk(PathBuf),
}

fn detect_client(game_dir: &Path) -> Result<ClientKind, String> {
    let b2 = game_dir.join("Bundles2").join("_.index.bin");
    if b2.is_file() {
        return Ok(ClientKind::Bundles2(game_dir.join("Bundles2")));
    }
    let ggpk = game_dir.join("Content.ggpk");
    if ggpk.is_file() {
        return Ok(ClientKind::Ggpk(ggpk));
    }
    Err(format!(
        "No Bundles2/_.index.bin or Content.ggpk found under {}",
        game_dir.display()
    ))
}

fn read_current_index_bytes(client: &ClientKind) -> Result<Vec<u8>, String> {
    match client {
        ClientKind::Bundles2(b2_dir) => {
            fs::read(b2_dir.join("_.index.bin")).map_err(|e| format!("Failed reading _.index.bin: {}", e))
        }
        ClientKind::Ggpk(ggpk_path) => {
            let mut g = GgpkArchive::open(ggpk_path, false)?;
            let idx_f = g
                .find_file_path("Bundles2/_.index.bin")?
                .ok_or_else(|| "Bundles2/_.index.bin not found inside Content.ggpk".to_string())?;
            g.read_file_bytes(&idx_f)
        }
    }
}

fn normalize_bundle_rel_with_ext(bundle_name_no_ext: &str) -> String {
    let mut s = bundle_name_no_ext.replace('\\', "/");
    while s.starts_with('/') {
        s.remove(0);
    }
    if s.len() >= 9 && s[..9].eq_ignore_ascii_case("bundles2/") {
        s = s[9..].to_string();
    }
    if !s.to_ascii_lowercase().ends_with(".bundle.bin") {
        s.push_str(".bundle.bin");
    }
    s
}

fn read_ggpk_bundle_with_disk_fallback(
    ggpk_path: &Path,
    g: &mut GgpkArchive,
    bundle_name_no_ext: &str,
) -> Result<Vec<u8>, String> {
    let rel_with_ext = normalize_bundle_rel_with_ext(bundle_name_no_ext);
    if let Some(f) = g.find_bundle_file_resilient(&rel_with_ext)? {
        return g.read_file_bytes(&f);
    }
    // Disk loose-file fallback: PoE2 Standalone loads loose bundles from <game_dir>/Bundles2/<rel>
    // (commonly used by third-party localization/mod bundles such as EniBundle/Localization/<guid>/0.bundle.bin).
    if let Some(game_dir) = ggpk_path.parent() {
        let rel_os = rel_with_ext.replace('/', std::path::MAIN_SEPARATOR_STR);
        let disk_candidates = [
            game_dir.join("Bundles2").join(&rel_os),
            game_dir.join(&rel_os),
            game_dir.join("Bundles2").join("Content").join(&rel_os),
        ];
        for cand in &disk_candidates {
            if cand.is_file() {
                return fs::read(cand).map_err(|e| {
                    format!("Failed reading disk loose bundle {}: {}", cand.display(), e)
                });
            }
        }
    }
    let tp_hint = if !is_any_custom_bundle(bundle_name_no_ext)
        && !is_known_official_bundle_name(bundle_name_no_ext)
    {
        " [third_party_bundle_missing]"
    } else {
        ""
    };
    Err(format!(
        "Bundle Bundles2/{} not found in Content.ggpk or disk Bundles2/{}",
        rel_with_ext, tp_hint
    ))
}

fn read_bundle_bytes(client: &ClientKind, bundle_name_no_ext: &str) -> Result<Vec<u8>, String> {
    let rel_with_ext = normalize_bundle_rel_with_ext(bundle_name_no_ext);
    match client {
        ClientKind::Bundles2(b2_dir) => {
            let p = b2_dir.join(rel_with_ext.replace('/', std::path::MAIN_SEPARATOR_STR));
            if p.is_file() {
                return fs::read(&p)
                    .map_err(|e| format!("Failed reading bundle {}: {}", p.display(), e));
            }
            if let Some(game_dir) = b2_dir.parent() {
                let alt = game_dir.join(rel_with_ext.replace('/', std::path::MAIN_SEPARATOR_STR));
                if alt.is_file() {
                    return fs::read(&alt)
                        .map_err(|e| format!("Failed reading bundle {}: {}", alt.display(), e));
                }
            }
            let tp_hint = if !is_any_custom_bundle(bundle_name_no_ext)
                && !is_known_official_bundle_name(bundle_name_no_ext)
            {
                " [third_party_bundle_missing]"
            } else {
                ""
            };
            Err(format!("Failed reading bundle {}: file not found{}", p.display(), tp_hint))
        }
        ClientKind::Ggpk(ggpk_path) => {
            let mut g = GgpkArchive::open(ggpk_path, false)?;
            read_ggpk_bundle_with_disk_fallback(ggpk_path, &mut g, bundle_name_no_ext)
        }
    }
}

fn read_bundle_bytes_cached_ggpk(
    client: &ClientKind,
    ggpk_cache: &mut Option<GgpkArchive>,
    bundle_name_no_ext: &str,
) -> Result<Vec<u8>, String> {
    match client {
        ClientKind::Bundles2(_) => read_bundle_bytes(client, bundle_name_no_ext),
        ClientKind::Ggpk(ggpk_path) => {
            if ggpk_cache.is_none() {
                *ggpk_cache = Some(GgpkArchive::open(ggpk_path, false)?);
            }
            let g = ggpk_cache.as_mut().unwrap();
            read_ggpk_bundle_with_disk_fallback(ggpk_path, g, bundle_name_no_ext)
        }
    }
}

fn reset_ggpk_to_original(
    ggpk_path: &Path,
    orig_root_offset: u64,
    orig_file_size: u64,
) -> Result<(), String> {
    if orig_root_offset == 0 || orig_file_size == 0 {
        return Ok(());
    }
    let mut g = GgpkArchive::open(ggpk_path, true)?;
    if g.root_dir_offset != orig_root_offset {
        g.update_root_pointer(orig_root_offset)?;
    }
    let cur_len = fs::metadata(ggpk_path).map_err(|e| e.to_string())?.len();
    if cur_len != orig_file_size {
        g.file
            .set_len(orig_file_size)
            .map_err(|e| format!("Failed truncating Content.ggpk: {}", e))?;
        g.file.sync_all().map_err(|e| e.to_string())?;
    }
    Ok(())
}

fn remove_bundles2_custom_file(b2_dir: &Path, rel_no_ext: &str) {
    let cp = b2_dir.join(format!("{}.bundle.bin", rel_no_ext).replace('/', std::path::MAIN_SEPARATOR_STR));
    let _ = fs::remove_file(&cp);
    if let Some(parent) = cp.parent() {
        let _ = fs::remove_dir(parent);
    }
}

fn load_manifest(backup_dir: &Path) -> Option<BackupManifest> {
    let p = backup_dir.join("patch_state.json");
    let raw = fs::read_to_string(p).ok()?;
    serde_json::from_str(&raw).ok()
}

fn save_manifest(backup_dir: &Path, m: &BackupManifest) -> Result<(), String> {
    fs::create_dir_all(backup_dir).map_err(|e| e.to_string())?;
    let p = backup_dir.join("patch_state.json");
    let data = serde_json::to_string_pretty(m).map_err(|e| e.to_string())?;
    atomic_write_file(&p, data.as_bytes())
}

fn atomic_write_file(target: &Path, data: &[u8]) -> Result<(), String> {
    if let Some(parent) = target.parent() {
        fs::create_dir_all(parent).map_err(|e| e.to_string())?;
    }
    let fname = target
        .file_name()
        .map(|s| s.to_string_lossy().into_owned())
        .unwrap_or_else(|| "file".to_string());
    let tmp = target.with_file_name(format!("{}.poe2lab.tmp.{}", fname, std::process::id()));
    {
        let mut f = File::create(&tmp).map_err(|e| format!("Create temp {} failed: {}", tmp.display(), e))?;
        f.write_all(data).map_err(|e| format!("Write temp {} failed: {}", tmp.display(), e))?;
        f.sync_all().map_err(|e| format!("Sync temp {} failed: {}", tmp.display(), e))?;
    }
    // On NTFS, Rust's fs::rename calls SetFileInformationByHandle(ReplaceIfExists=true) atomically.
    // Retry transiently if AV/Defender momentarily inspects the new file; NEVER delete target before rename succeeds!
    let mut last_err = String::new();
    for attempt in 0..8 {
        match fs::rename(&tmp, target) {
            Ok(()) => return Ok(()),
            Err(e) => {
                last_err = format!("{}", e);
                if attempt < 7 {
                    thread::sleep(Duration::from_millis(50));
                }
            }
        }
    }
    let _ = fs::remove_file(&tmp);
    Err(format!("Atomic replace {} failed: {}", target.display(), last_err))
}

#[allow(dead_code)]
fn is_target_price_path(p: &str) -> bool {
    let low = p.to_ascii_lowercase();
    if low.ends_with("/baseitemtypes.datc64")
        || low == "data/balance/baseitemtypes.datc64"
        || low.ends_with("/words.datc64")
        || low == "data/balance/words.datc64"
        || low.ends_with("/clientstrings.datc64")
        || low == "data/balance/clientstrings.datc64"
        || low.ends_with("/minimapicons.datc64")
        || low == "data/balance/minimapicons.datc64"
        || low.ends_with("/waystonestashtabsubgroups.datc64")
        || low == "data/balance/waystonestashtabsubgroups.datc64"
        || (low.starts_with("data/balance/") && low.ends_with("/endgamemaps.datc64"))
        || low == "data/balance/endgamemaps.datc64"
        || low == "data/balance/worldareas.datc64"
    {
        return true;
    }
    if low.starts_with("data/statdescriptions/") && low.ends_with(".csd") {
        return low == "data/statdescriptions/stat_descriptions.csd"
            || low == "data/statdescriptions/tablet_stat_descriptions.csd"
            || low == "data/statdescriptions/map_stat_descriptions.csd"
            || low == "data/statdescriptions/endgame_map_stat_descriptions.csd"
            || low == "data/statdescriptions/expedition_relic_stat_descriptions.csd"
            || low == "data/statdescriptions/chest_stat_descriptions.csd"
            || low == "data/statdescriptions/sanctum_stat_descriptions.csd"
            || low == "data/statdescriptions/ultimatum_stat_descriptions.csd"
            || low.contains("tablet")
            || low.contains("tower")
            || low.contains("endgame")
            || low.contains("map_stat")
            || low.contains("atlas");
    }
    if (low.starts_with("art/2ditems/maps/endgamemaps/endgamemap")
        || low.starts_with("art/2ditems/currency/precursortablets/precursortablet")
        || low.starts_with("art/2ditems/gems/uncut"))
        && (low.ends_with(".dds") || low.ends_with(".dds.header"))
    {
        return true;
    }
    if let Some(rest) = low.strip_prefix("art/textures/interface/2d/2dart/uiimages/ingame/gemcuttingnew/") {
        let fname = rest.strip_prefix("4k/").unwrap_or(rest);
        if let Some(after_prefix) = fname.strip_prefix("bookmarktier") {
            let num_str = after_prefix
                .strip_suffix(".dds.header")
                .or_else(|| after_prefix.strip_suffix(".dds"));
            if let Some(ns) = num_str {
                if let Ok(tier) = ns.parse::<u32>() {
                    // Explicitly skip bookmarktier0 (spirit/beast icon); include 1..=20 only
                    if (1..=20).contains(&tier) {
                        return true;
                    }
                }
            }
        }
    }
    false
}

fn known_price_probe_paths() -> Vec<String> {
    let mut paths: Vec<String> = Vec::with_capacity(260);
    paths.push("art/2dart/fonts/poe2lab_custom.ttf".into());
    for lang in ["", "simplified chinese/", "traditional chinese/"] {
        for tbl in [
            "baseitemtypes.datc64",
            "words.datc64",
            "clientstrings.datc64",
            "minimapicons.datc64",
            "endgamemaps.datc64",
            "waystonestashtabsubgroups.datc64",
        ] {
            paths.push(format!("data/balance/{}{}", lang, tbl));
        }
    }
    for extra in [
        "data/balance/worldareas.datc64",
        "data/balance/mods.datc64",
        "data/balance/stats.datc64",
        "data/balance/tags.datc64",
        "metadata/items/toweraugments/toweraugment.it",
        "data/statdescriptions/stat_descriptions.csd",
        "data/statdescriptions/tablet_stat_descriptions.csd",
        "data/statdescriptions/map_stat_descriptions.csd",
        "data/statdescriptions/endgame_map_stat_descriptions.csd",
        "data/statdescriptions/expedition_relic_stat_descriptions.csd",
        "data/statdescriptions/chest_stat_descriptions.csd",
        "data/statdescriptions/sanctum_stat_descriptions.csd",
        "data/statdescriptions/ultimatum_stat_descriptions.csd",
    ] {
        paths.push(extra.to_string());
    }
    for kind in TABLET_KINDS {
        paths.push(format!("metadata/items/toweraugments/poe2lab/{}.it", kind));
        paths.push(format!(
            "data/statdescriptions/poe2lab/{}_tablet_stat_descriptions.csd",
            kind
        ));
    }
    for t in 1..=16u32 {
        let base = format!("art/2ditems/maps/endgamemaps/endgamemap{}.dds", t);
        paths.push(format!("{}.header", base));
        paths.push(base);
    }
    for tab in [
        "precursortabletbreach",
        "precursortabletdelirium",
        "precursortabletexpedition",
        "precursortabletritual",
        "precursortabletgeneric",
        "precursortabletmapboss",
        "precursortabletabyss",
        "precursortabletincursion",
    ] {
        let base = format!("art/2ditems/currency/precursortablets/{}.dds", tab);
        paths.push(format!("{}.header", base));
        paths.push(base);
    }
    for gem in ["uncutskillgem", "uncutsupportgem", "uncutspiritgem"] {
        let base = format!("art/2ditems/gems/{}.dds", gem);
        paths.push(format!("{}.header", base));
        paths.push(base);
    }
    for prefix in [
        "art/textures/interface/2d/2dart/uiimages/ingame/gemcuttingnew/",
        "art/textures/interface/2d/2dart/uiimages/ingame/gemcuttingnew/4k/",
    ] {
        for t in 1..=20u32 {
            let base = format!("{}bookmarktier{}.dds", prefix, t);
            paths.push(format!("{}.header", base));
            paths.push(base);
        }
    }
    paths.sort();
    paths.dedup();
    paths
}

fn cmd_inspect(
    game_dir: &Path,
    backup_dir: &Path,
    fast_mode: bool,
    extra_probe_paths: &[String],
) -> Result<serde_json::Value, String> {
    let client = detect_client(game_dir)?;
    let kind_str = match client {
        ClientKind::Bundles2(_) => "bundles2",
        ClientKind::Ggpk(_) => "ggpk",
    };
    let cur_idx_bytes = read_current_index_bytes(&client)?;
    let cur_sha = sha256_hex(&cur_idx_bytes);

    let lang_probes: [(&str, &str); 3] = [
        ("simplified chinese", "data/balance/simplified chinese/baseitemtypes.datc64"),
        ("traditional chinese", "data/balance/traditional chinese/baseitemtypes.datc64"),
        ("english", "data/balance/baseitemtypes.datc64"),
    ];

    // Pure 64-bit path-hash lookup: NEVER decompresses `dir_bundle_raw`!
    // 100% immune to third-party indexes with unreadable path chunks (e.g., CN V8.4/V9.x chunk 51),
    // cuts peak RAM in half, and speeds up inspect by ~5x!
    let mut probe_paths: Vec<String> = if fast_mode {
        let mut p: Vec<String> = lang_probes.iter().map(|(_, lp)| (*lp).to_string()).collect();
        for kind in TABLET_KINDS {
            p.push(format!("metadata/items/toweraugments/poe2lab/{}.it", kind));
        }
        p
    } else {
        known_price_probe_paths()
    };
    for ep in extra_probe_paths {
        let norm = normalize_vpath(ep);
        if !norm.is_empty() {
            probe_paths.push(norm);
        }
    }
    probe_paths.sort();
    probe_paths.dedup();

    let scan = scan_index_for_paths(cur_idx_bytes, &probe_paths)?;
    let use_murmur = scan.use_murmur;
    let bundle_count = scan.bundles.len();
    let file_count = scan.file_count;
    let has_price_bundle = scan.bundles.iter().any(|b| is_price_bundle(&b.name));
    let has_zh_bundle = scan.bundles.iter().any(|b| is_zh_bundle(&b.name));
    let has_vfx_bundle = scan.bundles.iter().any(|b| is_vfx_bundle(&b.name));
    let (tp_bundles, tp_backups) = detect_third_party_artifacts(game_dir, &scan.bundles);

    let mut langs = Vec::new();
    for (lang, p) in &lang_probes {
        let h = hash_vpath_with_algo(p, use_murmur);
        if scan.matched.contains_key(&h) {
            langs.push((*lang).to_string());
        }
    }

    let mut targets: Vec<String> = Vec::new();
    let mut target_bundles: HashMap<String, String> = HashMap::new();
    let mut has_tablet_isolation = false;
    for p in &probe_paths {
        let h = hash_vpath_with_algo(p, use_murmur);
        if let Some(fr) = scan.matched.get(&h) {
            if is_allowed_tablet_vpath(p) {
                has_tablet_isolation = true;
            }
            if !fast_mode {
                targets.push(p.clone());
                if let Some(br) = scan.bundles.get(fr.bundle_index as usize) {
                    target_bundles.insert(p.clone(), br.name.clone());
                }
            }
        }
    }
    let has_layer = scan.bundles.iter().any(|b| b.name == install::LAYER);
    let has_custom_bundle = has_price_bundle || has_zh_bundle || has_vfx_bundle || has_layer;
    let clean = if has_custom_bundle && !fast_mode && !has_layer {
        install::baseline(&client, backup_dir, &scan.bundles, &probe_paths).ok()
    } else { None };
    let changed = clean.as_ref().map(|base| install::changes(&scan, base, &probe_paths)).unwrap_or_default();

    let manifest = load_manifest(backup_dir);
    let backup_exists = backup_dir.join("orig_index.bin").is_file();
    let orig_index_sha = manifest
        .as_ref()
        .map(|m| m.orig_index_sha256.clone())
        .unwrap_or_default();
    let external_modified_after_patch = has_custom_bundle
        && manifest
            .as_ref()
            .map(|m| !m.patched_index_sha256.is_empty() && cur_sha != m.patched_index_sha256)
            .unwrap_or(true);
    let game_updated_since_patch = !has_custom_bundle
        && manifest
            .as_ref()
            .map(|m| !m.patched_index_sha256.is_empty() && cur_sha != m.patched_index_sha256 && cur_sha != m.orig_index_sha256)
            .unwrap_or(false);
    let zh_mode = if has_zh_bundle {
        manifest.as_ref().map(|m| m.zh_mode.clone()).unwrap_or_default()
    } else {
        String::new()
    };
    let zh_slot = if has_zh_bundle {
        let s = manifest.as_ref().map(|m| m.zh_slot.clone()).unwrap_or_default();
        if s.is_empty() { "ja_jp".to_string() } else { s }
    } else {
        String::new()
    };
    let zh_font = if has_zh_bundle {
        manifest.as_ref().map(|m| m.zh_font.clone()).unwrap_or_default()
    } else {
        String::new()
    };
    let zh_patched_count = if has_zh_bundle {
        manifest.as_ref().map(|m| m.zh_patched_files.len()).unwrap_or(0)
    } else {
        0
    };
    let has_zh_entries = has_zh_bundle
        && manifest
            .as_ref()
            .map(|m| !m.zh_entries.is_empty())
            .unwrap_or(false);
    let zh_keep_en_item_names = if has_zh_bundle {
        manifest.as_ref().map(|m| m.zh_keep_en_item_names).unwrap_or(false)
    } else {
        false
    };
    let vfx_patched_files_out = if has_vfx_bundle {
        manifest.as_ref().map(|m| m.vfx_patched_files.clone()).unwrap_or_default()
    } else {
        Vec::new()
    };
    let vfx_patched_count = vfx_patched_files_out.len();
    let has_legacy_zhtw_backup = tp_backups.iter().any(|x| x == ".poe2-zhtw-backups");
    let third_party_detected = !tp_bundles.is_empty() || !tp_backups.is_empty() || external_modified_after_patch;
    let patch_engine_version = if has_custom_bundle {
        manifest.as_ref().map(|m| m.patch_engine_version.clone()).unwrap_or_default()
    } else {
        String::new()
    };
    let app_version = if has_custom_bundle {
        manifest.as_ref().map(|m| m.app_version.clone()).unwrap_or_default()
    } else {
        String::new()
    };
    let glossary_sha256 = if has_custom_bundle {
        manifest.as_ref().map(|m| m.glossary_sha256.clone()).unwrap_or_default()
    } else {
        String::new()
    };
    let third_party_base = manifest.as_ref().map(|m| m.third_party_base).unwrap_or(false);
    let patched_files_out = if has_price_bundle {
        manifest.map(|m| m.patched_files).unwrap_or_default()
    } else {
        Vec::new()
    };

    Ok(serde_json::json!({
        "ok": true,
        "client_kind": kind_str,
        "hash_algo": if use_murmur { "murmur64a" } else { "fnv1a64" },
        "bundle_count": bundle_count,
        "file_count": file_count,
        "index_sha256": cur_sha,
        "orig_index_sha256": orig_index_sha,
        "is_patched": has_custom_bundle,
        "patch_protocol": 32,
        "has_layer": has_layer,
        "can_undo": install::can_undo(&client, backup_dir, &cur_sha),
        "interrupted": backup_dir.join("applying32.json").is_file(),
        "verified_base": clean.is_some(),
        "changed_paths": changed,
        "is_price_patched": has_price_bundle,
        "is_zh_patched": has_zh_bundle,
        "is_vfx_patched": has_vfx_bundle,
        "vfx_patched_count": vfx_patched_count,
        "vfx_patched_files": vfx_patched_files_out,
        "zh_mode": zh_mode,
        "zh_slot": zh_slot,
        "zh_font": zh_font,
        "zh_keep_en_item_names": zh_keep_en_item_names,
        "zh_patched_count": zh_patched_count,
        "has_zh_entries": has_zh_entries,
        "patch_engine_version": patch_engine_version,
        "app_version": app_version,
        "glossary_sha256": glossary_sha256,
        "third_party_base": third_party_base,
        "third_party_detected": third_party_detected,
        "third_party_bundles": tp_bundles,
        "third_party_backups": tp_backups,
        "external_modified_after_patch": external_modified_after_patch,
        "has_legacy_zhtw_backup": has_legacy_zhtw_backup,
        "has_backup": backup_exists,
        "has_tablet_isolation": has_tablet_isolation,
        "game_updated_since_patch": game_updated_since_patch,
        "languages_found": langs,
        "available_targets": targets,
        "target_bundles": target_bundles,
        "patched_files": patched_files_out,
    }))
}

/// Choose the pristine index bytes without redundant 178 MB Oodle decompression!
/// Checks manifest SHA-256 first, then probes only the bundle-list header (~2 MB) if needed.
/// Safety invariant: NEVER silently return an already-patched index when backup is missing/corrupted!
fn get_pristine_index_bytes(client: &ClientKind, backup_dir: &Path) -> Result<(Vec<u8>, bool), String> {
    let cur_bytes = read_current_index_bytes(client)?;
    let cur_sha = sha256_hex(&cur_bytes);
    let bak_path = backup_dir.join("orig_index.bin");

    // Fast path: live index matches our recorded patched SHA -> release cur_bytes BEFORE reading orig_index.bin!
    if let Some(m) = load_manifest(backup_dir) {
        if !m.patched_index_sha256.is_empty() && cur_sha == m.patched_index_sha256 {
            if !bak_path.is_file() {
                return Err("检测到客户端已安装补丁但缺失 orig_index.bin 原版备份，为防数据损坏已中止提取，请先在 Steam/启动器验证游戏文件完整性。".into());
            }
            drop(cur_bytes);
            let orig = fs::read(&bak_path).map_err(|e| format!("Failed reading orig_index.bin: {}", e))?;
            if sha256_hex(&orig) != m.orig_index_sha256 {
                return Err("orig_index.bin 原版备份 SHA-256 校验不一致，已中止提取以保护游戏文件。".into());
            }
            return Ok((orig, true));
        }
    }

    // Header-only probe (~2 MB, skips 178 MB decompression & 118 MB Vec<FileRec>)
    let currently_patched = index_has_any_custom_bundle(&cur_bytes)?;
    if currently_patched {
        if let Some(m) = load_manifest(backup_dir) {
            if bak_path.is_file() {
                drop(cur_bytes);
                let orig = fs::read(&bak_path).map_err(|e| format!("Failed reading orig_index.bin: {}", e))?;
                if m.orig_index_sha256.is_empty() || sha256_hex(&orig) == m.orig_index_sha256 {
                    if !index_has_any_custom_bundle(&orig)? {
                        return Ok((orig, true));
                    }
                }
            }
        }
        return Err("检测到客户端含已有补丁且缺少有效原版备份，为防叠加损坏原表已中止提取；请先一键还原或在 Steam/启动器验证游戏文件完整性。".into());
    }
    Ok((cur_bytes, false))
}

fn cmd_extract(
    game_dir: &Path,
    backup_dir: &Path,
    out_dir: &Path,
    paths: &[String],
    skip_missing_bundles: bool,
    from_live: bool,
) -> Result<serde_json::Value, String> {
    cmd_extract_ext(game_dir, backup_dir, out_dir, paths, skip_missing_bundles, from_live, false)
}

fn cmd_extract_ext(
    game_dir: &Path,
    backup_dir: &Path,
    out_dir: &Path,
    paths: &[String],
    skip_missing_bundles: bool,
    from_live: bool,
    from_zh_base: bool,
) -> Result<serde_json::Value, String> {
    let client = detect_client(game_dir)?;
    let norm_paths: Vec<String> = paths
        .iter()
        .map(|p| p.replace('\\', "/").trim_start_matches('/').to_ascii_lowercase())
        .filter(|p| !p.is_empty())
        .collect();
    fs::create_dir_all(out_dir).map_err(|e| e.to_string())?;

    let mut extracted = Vec::new();
    let mut missing = Vec::new();
    let mut missing_bundles = Vec::new();
    let mut missing_bundle_paths = Vec::new();
    let mut orig_wanted = norm_paths.clone();
    let mut used_zh_base = false;

    if from_zh_base && !from_live {
        let cur_idx_bytes = read_current_index_bytes(&client)?;
        let header_scan = scan_index_for_paths(cur_idx_bytes, &[])?;
        if let Some(zh_brec) = header_scan.bundles.iter().find(|b| is_zh_bundle(&b.name)) {
            let m = load_manifest(backup_dir).ok_or_else(|| {
                "[legacy_zh_no_entries] 检测到客户端已安装汉化但缺少 patch_state.json，请先重新安装汉化。".to_string()
            })?;
            if m.zh_entries.is_empty() {
                return Err(
                    "[legacy_zh_no_entries] 当前客户端汉化为旧版索引格式，需刷新一次汉化索引以支持无损重载功能补丁。".to_string(),
                );
            }
            let mut zh_wanted: Vec<(String, u32, u32)> = Vec::new();
            let mut rem: Vec<String> = Vec::new();
            for p in &norm_paths {
                if let Some(&[off, sz]) = m.zh_entries.get(p) {
                    zh_wanted.push((p.clone(), off, sz));
                } else {
                    rem.push(p.clone());
                }
            }
            if !zh_wanted.is_empty() {
                let zh_bbytes = read_bundle_bytes(&client, &zh_brec.name)?;
                let zh_raw = decompress_bundle_all_owned(zh_bbytes)?;
                for (vpath, off, sz) in zh_wanted {
                    let s = off as usize;
                    let e = s.checked_add(sz as usize).ok_or("ZH entry offset overflow")?;
                    if e > zh_raw.len() {
                        return Err(format!("ZH bundle entry out of range for {}", vpath));
                    }
                    let content = &zh_raw[s..e];
                    let out_file = out_dir.join(vpath.replace('/', std::path::MAIN_SEPARATOR_STR));
                    atomic_write_file(&out_file, content)?;
                    extracted.push(serde_json::json!({
                        "virtual_path": vpath,
                        "local_path": out_file.to_string_lossy(),
                        "size": content.len(),
                        "sha256": sha256_hex(content),
                        "source": "zh_base",
                    }));
                }
                used_zh_base = true;
            }
            orig_wanted = rem;
        }
    }

    if orig_wanted.is_empty() {
        return Ok(serde_json::json!({
            "ok": true,
            "from_pristine_backup": true,
            "from_zh_base": used_zh_base,
            "extracted": extracted,
            "missing": missing,
            "missing_bundles": missing_bundles,
            "missing_bundle_paths": missing_bundle_paths,
        }));
    }

    let (pristine_bytes, from_backup) = if from_live {
        (read_current_index_bytes(&client)?, false)
    } else {
        get_pristine_index_bytes(&client, backup_dir)?
    };

    // Streaming scan: drops compressed index bytes immediately & skips allocating 118 MB Vec<FileRec>!
    let scan = scan_index_for_paths(pristine_bytes, &orig_wanted)?;

    let mut by_bundle: BTreeMap<u32, Vec<(String, u32, u32)>> = BTreeMap::new();
    for norm in orig_wanted {
        let h = hash_vpath_with_algo(&norm, scan.use_murmur);
        if let Some(fr) = scan.matched.get(&h) {
            by_bundle
                .entry(fr.bundle_index)
                .or_default()
                .push((norm, fr.offset, fr.size));
        } else {
            missing.push(norm);
        }
    }

    let mut ggpk_cache: Option<GgpkArchive> = None;
    let mut extractor = new_boxed_extractor();

    for (bidx, group) in by_bundle {
        let brec = scan
            .bundles
            .get(bidx as usize)
            .ok_or_else(|| format!("Bundle index {} out of bounds", bidx))?;
        let bbytes = match read_bundle_bytes_cached_ggpk(&client, &mut ggpk_cache, &brec.name) {
            Ok(b) => b,
            Err(e) => {
                if skip_missing_bundles {
                    missing_bundles.push(brec.name.clone());
                    for (vpath, _, _) in group {
                        missing_bundle_paths.push(vpath);
                    }
                    continue;
                }
                return Err(e);
            }
        };
        for (vpath, off, sz) in group {
            let ctx = format!("{} -> {}", brec.name, vpath);
            let content = decompress_bundle_range_with(
                &mut extractor,
                &bbytes,
                off as usize,
                sz as usize,
                &ctx,
            )?;
            let out_file = out_dir.join(vpath.replace('/', std::path::MAIN_SEPARATOR_STR));
            atomic_write_file(&out_file, &content)?;
            extracted.push(serde_json::json!({
                "virtual_path": vpath,
                "local_path": out_file.to_string_lossy(),
                "size": content.len(),
                "sha256": sha256_hex(&content),
            }));
        }
    }

    Ok(serde_json::json!({
        "ok": true,
        "from_pristine_backup": from_backup,
        "from_zh_base": used_zh_base,
        "extracted": extracted,
        "missing": missing,
        "missing_bundles": missing_bundles,
        "missing_bundle_paths": missing_bundle_paths,
    }))
}

fn collect_staged_files(root: &Path, cur: &Path, out: &mut Vec<(String, Vec<u8>)>) -> Result<(), String> {
    for entry in fs::read_dir(cur).map_err(|e| e.to_string())? {
        let entry = entry.map_err(|e| e.to_string())?;
        let p = entry.path();
        if p.is_dir() {
            collect_staged_files(root, &p, out)?;
        } else if p.is_file() {
            let rel = p
                .strip_prefix(root)
                .map_err(|e| e.to_string())?
                .to_string_lossy()
                .replace('\\', "/")
                .to_ascii_lowercase();
            let bytes = fs::read(&p).map_err(|e| e.to_string())?;
            out.push((rel, bytes));
        }
    }
    Ok(())
}

fn normalize_vpath(p: &str) -> String {
    p.replace('\\', "/")
        .trim_start_matches('/')
        .to_ascii_lowercase()
}

fn cmd_apply(
    game_dir: &Path,
    stage_dir: &Path,
    backup_dir: &Path,
    merge_mode: bool,
    preserve_zh: bool,
    meta_args: &PatchMetaArgs,
) -> Result<serde_json::Value, String> {
    let client = detect_client(game_dir)?;
    let mut staged = Vec::new();
    collect_staged_files(stage_dir, stage_dir, &mut staged)?;
    if staged.is_empty() {
        return Err("No staged patch files found to apply".into());
    }
    staged.sort_by(|a, b| a.0.cmp(&b.0));

    let cur_idx_bytes = read_current_index_bytes(&client)?;
    let cur_idx_sha = sha256_hex(&cur_idx_bytes);
    if !meta_args.expected_index_sha.is_empty()
        && !cur_idx_sha.eq_ignore_ascii_case(&meta_args.expected_index_sha)
    {
        return Err(format!(
            "[index_changed_after_extract] 检测到解包后游戏索引 _.index.bin 已发生变化（{} -> {}，可能游戏或启动器刚刚更新），已安全中止写入，请重新点击写入。",
            &meta_args.expected_index_sha[..meta_args.expected_index_sha.len().min(12)],
            &cur_idx_sha[..cur_idx_sha.len().min(12)]
        ));
    }
    let mut cur_idx = BundleIndex::parse(&cur_idx_bytes)?;
    let layer = meta_args.conflict_mode == "snapshot";
    if cur_idx.bundles.iter().any(|b| b.name == install::LAYER) {
        return Err("请先撤销独立叠加层，保留已有补丁后再安装。".into());
    }
    if layer {
        if merge_mode || meta_args.expected_index_sha.is_empty() {
            return Err("独立叠加需要有效的预检结果。".into());
        }
        install::validate_layer(&client, &cur_idx, &staged)?;
    } else if meta_args.conflict_mode == "overwrite" {
        install::baseline(&client, backup_dir, &cur_idx.bundles, &[])?;
    }
    let cur_has_price = cur_idx.bundles.iter().any(|b| is_price_bundle(&b.name));
    let cur_has_zh = cur_idx.bundles.iter().any(|b| is_zh_bundle(&b.name));
    let cur_has_vfx = cur_idx.bundles.iter().any(|b| is_vfx_bundle(&b.name));
    let cur_is_patched = cur_has_price || cur_has_zh || cur_has_vfx;
    let (tp_bundles_found, _) = detect_third_party_artifacts(game_dir, &cur_idx.bundles);

    let custom_name = match client {
        ClientKind::Bundles2(_) if layer => install::LAYER,
        ClientKind::Bundles2(_) => CUSTOM_BUNDLE_REL_BUNDLES2,
        ClientKind::Ggpk(_) => CUSTOM_BUNDLE_REL_GGPK,
    };

    fs::create_dir_all(backup_dir).map_err(|e| e.to_string())?;
    let bak_idx_path = backup_dir.join("orig_index.bin");
    let pending_bak_path = backup_dir.join("orig_index.bin.pending");
    let _ = fs::remove_file(&pending_bak_path);

    let is_import = meta_args.conflict_mode == "import";
    let external_base = meta_args.conflict_mode == "external";
    let cmode = if is_import || external_base { "update" } else { meta_args.conflict_mode.as_str() };

    // Resolve target BundleIndex without redundant 178MB Oodle decompressions or double RAM!
    // Safety invariant: NEVER overwrite orig_index.bin with an already-patched index; commit new orig_index.bin atomically right before live write!
    // Always preserve existing `vfx_patch` bundle entries across `apply` (except explicit `--conflict-mode overwrite`).
    let (mut idx, orig_sha, used_backup, should_reset_ggpk, keep_zh_manifest, keep_vfx_manifest, has_pending_backup): (
        BundleIndex,
        String,
        bool,
        bool,
        bool,
        bool,
        bool,
    ) = if layer {
        drop(cur_idx_bytes);
        (cur_idx, String::new(), true, false, true, true, false)
    } else if cur_is_patched {
        drop(cur_idx_bytes);
        let existing_m = load_manifest(backup_dir).ok_or_else(|| {
            "检测到客户端含已有补丁但缺少 patch_state.json 备份元数据，请在 Steam/启动器验证游戏文件完整性后重试。".to_string()
        })?;
        let sha_changed_ext = !existing_m.patched_index_sha256.is_empty() && cur_idx_sha != existing_m.patched_index_sha256;
        if sha_changed_ext && matches!(client, ClientKind::Ggpk(_)) {
            return Err("GGPK 文件在安装后发生变化，已停止写入以保护现有资源。".into());
        }
        if !bak_idx_path.is_file() {
            return Err("检测到客户端已打补丁但缺少 orig_index.bin 原版备份，请先验证游戏文件完整性。".into());
        }
        if sha_changed_ext && cmode != "overwrite" && cmode != "update" {
            return Err("检测到安装补丁后游戏索引被其他程序修改，请在冲突提醒弹窗中选择「兼容更新」或「彻底覆盖」。".into());
        }
        if cmode == "overwrite" {
            // Overwrite mode: cleanly rebuild from our verified pristine orig_index.bin, stripping third-party edits!
            drop(cur_idx);
            let orig_bytes = fs::read(&bak_idx_path).map_err(|e| e.to_string())?;
            let orig_h = sha256_hex(&orig_bytes);
            if orig_h != existing_m.orig_index_sha256 {
                return Err("原版备份 orig_index.bin SHA-256 校验不一致，已中止覆盖保护游戏文件。".into());
            }
            let orig_parsed = BundleIndex::parse(&orig_bytes)?;
            drop(orig_bytes);
            if orig_parsed.bundles.iter().any(|b| is_any_custom_bundle(&b.name)) {
                return Err("orig_index.bin 备份本身含自定义补丁包，请验证游戏文件完整性。".into());
            }
            (orig_parsed, orig_h, true, true, false, false, false)
        } else if sha_changed_ext && cmode == "update" {
            // Compatible update mode: preserve third-party non-conflicting entries on top of cur_idx without touching orig_index.bin!
            (cur_idx, existing_m.orig_index_sha256.clone(), true, false, preserve_zh && cur_has_zh, cur_has_vfx, false)
        } else if merge_mode {
            if !cur_has_price {
                return Err("Incremental --merge requires an active price bundle in the current client index.".into());
            }
            let bak_len = fs::metadata(&bak_idx_path).map(|m| m.len()).unwrap_or(0);
            if bak_len < BUNDLE_HEADER_SIZE as u64 {
                return Err("Refusing to proceed: orig_index.bin backup is missing or empty.".into());
            }
            (cur_idx, existing_m.orig_index_sha256.clone(), true, false, cur_has_zh, cur_has_vfx, false)
        } else if (preserve_zh && cur_has_zh) || cur_has_vfx {
            let bak_len = fs::metadata(&bak_idx_path).map(|m| m.len()).unwrap_or(0);
            if bak_len < BUNDLE_HEADER_SIZE as u64 {
                return Err("Refusing to proceed: orig_index.bin backup is missing or empty.".into());
            }
            let keeping_zh = preserve_zh && cur_has_zh;
            // If ZH exists but caller did NOT pass --preserve-zh, strip ZH cleanly while preserving VFX!
            if cur_has_zh && !keeping_zh {
                let orig_bytes = fs::read(&bak_idx_path).map_err(|e| e.to_string())?;
                if sha256_hex(&orig_bytes) != existing_m.orig_index_sha256 {
                    return Err("Refusing to proceed: orig_index.bin backup SHA-256 mismatch.".into());
                }
                cur_idx.strip_bundle_slot_to_orig(orig_bytes, is_zh_bundle)?;
            }
            if cur_has_price {
                // Check if any previously price-patched file is being dropped
                let staged_set: HashSet<&str> = staged.iter().map(|(p, _)| p.as_str()).collect();
                let zh_set: HashSet<String> = if keeping_zh {
                    existing_m
                        .zh_patched_files
                        .iter()
                        .map(|p| normalize_vpath(p))
                        .collect()
                } else {
                    HashSet::new()
                };
                let mut dropped_vanilla: Vec<String> = Vec::new();
                let mut dropped_zh: Vec<(String, u32, u32)> = Vec::new();
                let mut dropped_new_hashes: HashSet<u64> = HashSet::new();
                for prev in &existing_m.patched_files {
                    let norm = normalize_vpath(prev);
                    if !staged_set.contains(norm.as_str()) {
                        if zh_set.contains(&norm) {
                            if let Some(&[off, sz]) = existing_m.zh_entries.get(&norm) {
                                dropped_zh.push((norm, off, sz));
                                continue;
                            }
                            return Err("Client already has both ZH and Price bundles active and a previously overridden ZH file would be dropped; run apply-global-zh first before apply --preserve-zh, or use apply --merge.".into());
                        }
                        if is_allowed_new_vpath(&norm) {
                            dropped_new_hashes.insert(cur_idx.hash_path(&norm));
                        } else {
                            dropped_vanilla.push(norm);
                        }
                    }
                }
                if !dropped_zh.is_empty() {
                    let zh_bidx = cur_idx
                        .bundles
                        .iter()
                        .position(|b| is_zh_bundle(&b.name))
                        .ok_or_else(|| "Active ZH bundle missing while restoring dropped price-overridden ZH files.".to_string())?
                        as u32;
                    let drop_zh_hashes: Vec<u64> = dropped_zh.iter().map(|(p, _, _)| cur_idx.hash_path(p)).collect();
                    let cur_pos = cur_idx.find_file_indices_batch(&drop_zh_hashes);
                    for ((_, off, sz), h) in dropped_zh.into_iter().zip(drop_zh_hashes.into_iter()) {
                        if let Some(&ci) = cur_pos.get(&h) {
                            cur_idx.files[ci].bundle_index = zh_bidx;
                            cur_idx.files[ci].offset = off;
                            cur_idx.files[ci].size = sz;
                        }
                    }
                }
                if !dropped_new_hashes.is_empty() {
                    if let Some(pb) = cur_idx.bundles.iter().position(|b| is_price_bundle(&b.name)) {
                        let pb_u32 = pb as u32;
                        cur_idx
                            .files
                            .retain(|f| !(f.bundle_index == pb_u32 && dropped_new_hashes.contains(&f.path_hash)));
                    }
                }
                if !dropped_vanilla.is_empty() {
                    let orig_bytes = fs::read(&bak_idx_path).map_err(|e| e.to_string())?;
                    if sha256_hex(&orig_bytes) != existing_m.orig_index_sha256 {
                        return Err("Refusing to proceed: orig_index.bin backup SHA-256 mismatch.".into());
                    }
                    let orig_scan = scan_index_for_paths(orig_bytes, &dropped_vanilla)?;
                    let live_bmap: HashMap<String, u32> = cur_idx
                        .bundles
                        .iter()
                        .enumerate()
                        .map(|(i, b)| (b.name.to_ascii_lowercase(), i as u32))
                        .collect();
                    let drop_hashes: Vec<u64> = dropped_vanilla.iter().map(|p| cur_idx.hash_path(p)).collect();
                    let cur_pos = cur_idx.find_file_indices_batch(&drop_hashes);
                    for h in drop_hashes {
                        if let (Some(&ci), Some(orig_fr)) = (cur_pos.get(&h), orig_scan.matched.get(&h)) {
                            if let Some(ob) = orig_scan.bundles.get(orig_fr.bundle_index as usize) {
                                if let Some(&mapped_bi) = live_bmap.get(&ob.name.to_ascii_lowercase()) {
                                    cur_idx.files[ci].bundle_index = mapped_bi;
                                    cur_idx.files[ci].offset = orig_fr.offset;
                                    cur_idx.files[ci].size = orig_fr.size;
                                }
                            }
                        }
                    }
                }
            }
            (cur_idx, existing_m.orig_index_sha256.clone(), true, false, keeping_zh, cur_has_vfx, false)
        } else {
            drop(cur_idx);
            let orig_bytes = fs::read(&bak_idx_path).map_err(|e| e.to_string())?;
            let orig_h = sha256_hex(&orig_bytes);
            if orig_h != existing_m.orig_index_sha256 {
                return Err("Refusing to proceed: orig_index.bin backup SHA-256 mismatch.".into());
            }
            let orig_parsed = BundleIndex::parse(&orig_bytes)?;
            drop(orig_bytes);
            if orig_parsed.bundles.iter().any(|b| is_any_custom_bundle(&b.name)) {
                return Err("Refusing to proceed: orig_index.bin backup itself contains custom bundle.".into());
            }
            (orig_parsed, orig_h, true, true, false, false, false)
        }
    } else {
        if merge_mode {
            return Err("Incremental --merge requires client to already be patched with a valid backup.".into());
        }
        // Stage orig_index.bin.pending now so we free 142 MB RAM immediately, and commit atomically right before live write!
        atomic_write_file(&pending_bak_path, &cur_idx_bytes)?;
        drop(cur_idx_bytes);
        (cur_idx, cur_idx_sha.clone(), false, false, false, false, true)
    };

    // Build final file map: in --merge mode, carry over all untouched files ONLY from price bundle!
    let mut final_files: BTreeMap<String, Vec<u8>> = BTreeMap::new();
    let mut preserved_count = 0usize;
    if merge_mode {
        let existing_manifest = load_manifest(backup_dir)
            .ok_or_else(|| "Missing patch_state.json for incremental --merge".to_string())?;
        let cur_custom_bidx = idx
            .bundles
            .iter()
            .position(|b| is_price_bundle(&b.name))
            .ok_or_else(|| format!("Active custom bundle '{}' not found in current index", custom_name))?
            as u32;
        let cur_custom_bname = idx.bundles[cur_custom_bidx as usize].name.clone();
        let cur_custom_bundle_bytes = read_bundle_bytes(&client, &cur_custom_bname)?;
        let cur_custom_raw = decompress_bundle_all(&cur_custom_bundle_bytes)?;

        let prev_norms: Vec<String> = existing_manifest
            .patched_files
            .iter()
            .map(|p| normalize_vpath(p))
            .collect();
        let prev_hashes: Vec<u64> = prev_norms.iter().map(|p| idx.hash_path(p)).collect();
        let prev_pos = idx.find_file_indices_batch(&prev_hashes);
        for (norm, h) in prev_norms.into_iter().zip(prev_hashes.into_iter()) {
            if let Some(&fidx) = prev_pos.get(&h) {
                let fr = &idx.files[fidx];
                if fr.bundle_index == cur_custom_bidx {
                    let s = fr.offset as usize;
                    let e = s + (fr.size as usize);
                    if e <= cur_custom_raw.len() {
                        final_files.insert(norm, cur_custom_raw[s..e].to_vec());
                        preserved_count += 1;
                    }
                }
            }
        }
    }

    let updated_count = staged.len();
    let mut imported: HashSet<String> = if merge_mode {
        load_manifest(backup_dir).ok_or("合并时缺少清单。")?.imported_files.into_iter()
            .filter(|p| final_files.contains_key(p)).collect()
    } else { HashSet::new() };
    for (vpath, data) in staged {
        if is_import { imported.insert(vpath.clone()); }
        if final_files.contains_key(&vpath) {
            preserved_count = preserved_count.saturating_sub(1);
        }
        final_files.insert(vpath, data);
    }

    // Resolve all final file hashes in ONE single linear scan
    let final_hashes: Vec<u64> = final_files.keys().map(|vp| idx.hash_path(vp)).collect();
    let final_pos_map = idx.find_file_indices_batch(&final_hashes);
    if !layer {
        if let Some(owner) = idx.bundles.iter().position(|b| is_price_bundle(&b.name)) {
            if idx.files.iter().any(|f| f.bundle_index == owner as u32 && !final_pos_map.contains_key(&f.path_hash)) {
                return Err("已有补丁清单未涵盖当前槽中的全部资源，已停止替换。".into());
            }
        }
    }

    // Pack all final files sequentially into ONE uncompressed Kraken bundle
    // Supports whitelisted new virtual paths (per-tablet private .it / .csd) via safe path-chunk append!
    let mut raw_bundle_payload: Vec<u8> = Vec::new();
    let mut placements: Vec<(String, u64, u32, u32, String, bool)> = Vec::new();
    let mut new_vpaths: Vec<String> = Vec::new();
    for ((vpath, data), h) in final_files.iter().zip(final_hashes.iter()) {
        let exists = final_pos_map.contains_key(h);
        if !exists {
            if is_allowed_new_vpath(vpath) {
                new_vpaths.push(vpath.clone());
            } else {
                return Err(format!(
                    "Staged virtual path '{}' does not exist in game _.index.bin",
                    vpath
                ));
            }
        }
        let off = raw_bundle_payload.len() as u32;
        let sz = data.len() as u32;
        raw_bundle_payload.extend_from_slice(data);
        placements.push((vpath.clone(), *h, off, sz, sha256_hex(data), exists));
    }
    let encoded_custom_bundle = encode_bundle_uncompressed_kraken(&raw_bundle_payload)?;

    // Self-check custom bundle decompresses bit-for-bit before touching game dir
    let verify_raw = decompress_bundle_all(&encoded_custom_bundle)?;
    if verify_raw != raw_bundle_payload {
        return Err("Internal error: custom bundle round-trip verification failed".into());
    }

    // Safely append any whitelisted new tablet paths into dir_bundle_raw + dirs (preserving opaque third-party chunks!)
    if !new_vpaths.is_empty() {
        idx.append_whitelisted_new_paths(&new_vpaths)?;
    }

    // Add or reuse custom bundle entry in BundleIndex (also seamlessly migrates legacy GGPK bundle name)
    let custom_bidx = if let Some(pos) = idx.bundles.iter().position(|b| !layer && is_price_bundle(&b.name)) {
        idx.bundles[pos].name = custom_name.to_string();
        idx.bundles[pos].uncompressed_size = raw_bundle_payload.len() as u32;
        pos as u32
    } else {
        let pos = idx.bundles.len() as u32;
        idx.bundles.push(BundleRec {
            name: custom_name.to_string(),
            uncompressed_size: raw_bundle_payload.len() as u32,
        });
        pos
    };

    // Redirect existing FileRec entries or append newly created whitelisted FileRec entries
    for (vpath, h, off, sz, _, exists) in &placements {
        if *exists {
            let fidx = *final_pos_map
                .get(h)
                .ok_or_else(|| format!("File hash disappeared for {}", vpath))?;
            idx.files[fidx].bundle_index = custom_bidx;
            idx.files[fidx].offset = *off;
            idx.files[fidx].size = *sz;
        } else {
            idx.files.push(FileRec {
                path_hash: *h,
                bundle_index: custom_bidx,
                offset: *off,
                size: *sz,
            });
        }
    }

    let new_idx_bytes = idx.serialize()?;
    drop(idx);
    let patched_sha = sha256_hex(&new_idx_bytes);

    // Final pre-commit race guard: confirm live _.index.bin has not changed since we started cmd_apply!
    {
        let live_now_bytes = read_current_index_bytes(&client)?;
        let live_now_sha = sha256_hex(&live_now_bytes);
        if live_now_sha != cur_idx_sha {
            return Err(format!(
                "[index_changed_after_extract] 写入前二次校验发现游戏索引已变化（{} -> {}），已安全中止未写入任何文件。",
                &cur_idx_sha[..12],
                &live_now_sha[..12]
            ));
        }
    }

    let mut manifest = load_manifest(backup_dir).unwrap_or_default();
    if !used_backup || manifest.orig_index_sha256.is_empty() {
        manifest.orig_index_sha256 = orig_sha.clone();
        manifest.third_party_base = external_base || !tp_bundles_found.is_empty();
    }
    manifest.patched_index_sha256 = patched_sha.clone();
    manifest.patched_files = placements.iter().map(|p| p.0.clone()).collect();
    manifest.imported_files = imported.into_iter().collect();
    manifest.imported_files.sort();
    if !meta_args.patch_engine_version.is_empty() {
        manifest.patch_engine_version = meta_args.patch_engine_version.clone();
    }
    if !meta_args.app_version.is_empty() {
        manifest.app_version = meta_args.app_version.clone();
    }
    if !meta_args.glossary_sha256.is_empty() {
        manifest.glossary_sha256 = meta_args.glossary_sha256.clone();
    }
    if !keep_zh_manifest {
        manifest.zh_patched_files.clear();
        manifest.zh_entries.clear();
        manifest.zh_mode.clear();
        manifest.zh_slot.clear();
        manifest.zh_font.clear();
        manifest.zh_keep_en_item_names = false;
        manifest.ggpk_zh_base_root_offset = 0;
        manifest.ggpk_zh_base_file_size = 0;
        manifest.ggpk_zh_base_index_sha256.clear();
    }
    if !keep_vfx_manifest {
        manifest.vfx_patched_files.clear();
        manifest.vfx_bundle_sha256.clear();
    }

    // The pending journal must authorize the temporary GGPK root before switching to it.
    // Retain the entire archive if a live VFX slot depends on the current tail.
    let rewind = if !used_backup || keep_vfx_manifest {
        None
    } else if should_reset_ggpk || (merge_mode && !keep_zh_manifest) {
        Some(install::Rewind::Original)
    } else if keep_zh_manifest && manifest.ggpk_zh_base_root_offset > 0 && manifest.ggpk_zh_base_file_size > 0 {
        Some(install::Rewind::Localized)
    } else {
        None
    };
    let journal = install::Journal::begin(&client, backup_dir, &cur_idx_sha, &patched_sha, meta_args.join_last, rewind)?;
    // Commit staged orig_index.bin.pending -> orig_index.bin atomically right before mutating live game files!
    if has_pending_backup && pending_bak_path.is_file() {
        let mut moved = false;
        for attempt in 0..8 {
            if fs::rename(&pending_bak_path, &bak_idx_path).is_ok() {
                moved = true;
                break;
            }
            if attempt < 7 {
                thread::sleep(Duration::from_millis(50));
            }
        }
        if !moved {
            fs::copy(&pending_bak_path, &bak_idx_path)
                .map_err(|e| format!("Failed committing orig_index.bin backup: {}", e))?;
            let _ = fs::remove_file(&pending_bak_path);
        }
    }

    match &client {
        ClientKind::Bundles2(b2_dir) => {
            manifest.client_kind = "bundles2".into();
            let custom_disk_path = b2_dir.join(format!("{}.bundle.bin", custom_name).replace('/', std::path::MAIN_SEPARATOR_STR));
            atomic_write_file(&custom_disk_path, &encoded_custom_bundle)?;
            let live_idx_path = b2_dir.join("_.index.bin");
            atomic_write_file(&live_idx_path, &new_idx_bytes)?;
            if !keep_zh_manifest {
                let zh_disk_path = b2_dir.join(format!("{}.bundle.bin", ZH_BUNDLE_REL_BUNDLES2).replace('/', std::path::MAIN_SEPARATOR_STR));
                let _ = fs::remove_file(&zh_disk_path);
            }
            if !keep_vfx_manifest {
                let vfx_disk_path = b2_dir.join(format!("{}.bundle.bin", VFX_BUNDLE_REL_BUNDLES2).replace('/', std::path::MAIN_SEPARATOR_STR));
                let _ = fs::remove_file(&vfx_disk_path);
            }
        }
        ClientKind::Ggpk(ggpk_path) => {
            manifest.client_kind = "ggpk".into();
            let mut g = GgpkArchive::open(ggpk_path, true)?;
            let preserve_hashes = if !used_backup || manifest.ggpk_orig_root_offset == 0 {
                manifest.ggpk_orig_root_offset = g.root_dir_offset;
                manifest.ggpk_orig_file_size = fs::metadata(ggpk_path).map_err(|e| e.to_string())?.len();
                let h = g.read_tree_hashes_at(g.root_dir_offset)?;
                h.save_to_manifest(&mut manifest);
                h
            } else if let Some(h) = GgpkOrigHashes::from_manifest(&manifest) {
                h
            } else {
                // Seamless upgrade from pre-v2.7.7 manifests: read pristine official hashes directly from ggpk_orig_root_offset
                let anchor_off = if manifest.ggpk_orig_root_offset > 0 {
                    manifest.ggpk_orig_root_offset
                } else {
                    g.root_dir_offset
                };
                let h = g.read_tree_hashes_at(anchor_off)?;
                h.save_to_manifest(&mut manifest);
                h
            };
            let legacy_fname = format!("{}.bundle.bin", LEGACY_CUSTOM_BUNDLE_REL_GGPK);
            g.patch_bundle_and_index(
                custom_name,
                &legacy_fname,
                &encoded_custom_bundle,
                &new_idx_bytes,
                &preserve_hashes,
            )?;
        }
    }
    let custom_bundle_bytes_len = encoded_custom_bundle.len();
    drop(encoded_custom_bundle);
    drop(new_idx_bytes);

    // Post-write full readback verification (ANY failure inside verification guarantees auto-rollback!)
    let verify_res: Result<(), String> = (|| {
        let verify_idx_bytes = read_current_index_bytes(&client)?;
        let verify_paths: Vec<String> = placements.iter().map(|p| p.0.clone()).collect();
        let verify_scan = scan_index_for_paths(verify_idx_bytes, &verify_paths)?;
        let verify_bidx = verify_scan
            .bundles
            .iter()
            .position(|b| b.name == custom_name)
            .ok_or_else(|| "Post-write verify missing custom bundle in index".to_string())? as u32;
        let verify_bundle_bytes = read_bundle_bytes(&client, custom_name)?;
        let verify_bundle_raw = decompress_bundle_all_owned(verify_bundle_bytes)?;
        for (vpath, h, _, _, expected_sha, _) in &placements {
            let fr = verify_scan
                .matched
                .get(h)
                .ok_or_else(|| format!("Post-write verify missing {}", vpath))?;
            let s = fr.offset as usize;
            let e = s + (fr.size as usize);
            if fr.bundle_index != verify_bidx
                || e > verify_bundle_raw.len()
                || sha256_hex(&verify_bundle_raw[s..e]) != *expected_sha
            {
                return Err(format!("Post-write SHA-256 verification failed for {}", vpath));
            }
        }
        Ok(())
    })();
    verify_res?;
    if !layer { save_manifest(backup_dir, &manifest)?; }
    journal.commit()?;
    Ok(serde_json::json!({
        "ok": true,
        "client_kind": manifest.client_kind,
        "merged": merge_mode,
        "preserved_zh": keep_zh_manifest,
        "preserved_vfx": keep_vfx_manifest,
        "updated_count": updated_count,
        "preserved_count": preserved_count,
        "patched_count": placements.len(),
        "new_paths_added": new_vpaths.len(),
        "patched_files": manifest.patched_files,
        "custom_bundle_bytes": custom_bundle_bytes_len,
        "orig_index_sha256": manifest.orig_index_sha256,
        "patched_index_sha256": patched_sha,
        "patch_engine_version": manifest.patch_engine_version,
        "verified_readback": true,
    }))
}

fn cmd_restore(game_dir: &Path, backup_dir: &Path, force: bool) -> Result<serde_json::Value, String> {
    let client = detect_client(game_dir)?;
    let bak_idx_path = backup_dir.join("orig_index.bin");
    let manifest = load_manifest(backup_dir);
    let cur_bytes = read_current_index_bytes(&client)?;
    let cur_sha = sha256_hex(&cur_bytes);
    if backup_dir.join("applying32.json").is_file() {
        return Err("检测到中断的安装，请先撤销上次安装。".into());
    }
    if let ClientKind::Bundles2(b2) = &client {
        if b2.join("poe2lab/compatible_layer.bundle.bin").exists()
            && scan_index_for_paths(cur_bytes.clone(), &[])?.bundles.iter().any(|b| b.name == install::LAYER)
        {
            return install::undo(&client, backup_dir, Some(&cur_sha));
        }
    }
    let is_patched = index_has_any_custom_bundle(&cur_bytes)?;
    drop(cur_bytes);

    if !is_patched {
        // Clean up any leftover custom bundle files AND stale manifest/orig_index.bin so zombie game_updated_since_patch clears 100%!
        if let ClientKind::Bundles2(ref b2_dir) = client {
            remove_bundles2_custom_file(b2_dir, CUSTOM_BUNDLE_REL_BUNDLES2);
            remove_bundles2_custom_file(b2_dir, ZH_BUNDLE_REL_BUNDLES2);
            remove_bundles2_custom_file(b2_dir, VFX_BUNDLE_REL_BUNDLES2);
        }
        let _ = fs::remove_file(&bak_idx_path);
        let _ = fs::remove_file(backup_dir.join("orig_index.bin.pending"));
        if let Some(mut m) = manifest {
            m.orig_index_sha256.clear();
            m.patched_index_sha256.clear();
            m.patched_files.clear();
            m.zh_patched_files.clear();
            m.zh_entries.clear();
            m.zh_mode.clear();
            m.zh_slot.clear();
            m.zh_font.clear();
            m.zh_keep_en_item_names = false;
            m.vfx_patched_files.clear();
            m.vfx_bundle_sha256.clear();
            m.patch_engine_version.clear();
            m.app_version.clear();
            m.glossary_sha256.clear();
            m.third_party_base = false;
            m.ggpk_orig_root_offset = 0;
            m.ggpk_orig_file_size = 0;
            m.ggpk_zh_base_root_offset = 0;
            m.ggpk_zh_base_file_size = 0;
            m.ggpk_zh_base_index_sha256.clear();
            m.ggpk_orig_root_hash.clear();
            m.ggpk_orig_b2_hash.clear();
            m.ggpk_orig_content_hash.clear();
            m.ggpk_orig_idx_hash.clear();
            let _ = save_manifest(backup_dir, &m);
        }
        return Ok(serde_json::json!({
            "ok": true,
            "already_original": true,
            "message": "客户端当前已是原版状态（已清理旧补丁残留与过期备份记录），无需还原。",
        }));
    }

    if !bak_idx_path.is_file() {
        return Err("未找到原始 _.index.bin 备份，无法自动还原（请在 Steam/WeGame 中点击「验证游戏文件完整性」即可无损恢复）。".into());
    }
    let orig_bytes = fs::read(&bak_idx_path).map_err(|e| e.to_string())?;
    let orig_sha = sha256_hex(&orig_bytes);

    if !manifest.as_ref().is_some_and(|m| m.orig_index_sha256 == orig_sha
        && m.patched_index_sha256.len() == 64 && m.client_kind == match client {
            ClientKind::Bundles2(_) => "bundles2",
            ClientKind::Ggpk(_) => "ggpk",
        })
    {
        return Err("备份清单缺失或不匹配，已停止还原。".into());
    }
    if let Some(ref m) = manifest {
        if !m.orig_index_sha256.is_empty() && orig_sha != m.orig_index_sha256 {
            return Err("原始备份文件 SHA-256 校验不一致，已中止还原保护游戏文件。".into());
        }
        if !force && !m.patched_index_sha256.is_empty() && cur_sha != m.patched_index_sha256 {
            return Err("检测到安装补丁后游戏索引曾被外部程序或官方更新修改，为保护游戏文件已暂停还原（若确认要恢复至补丁前备份，可在冲突弹窗选择覆盖或在 Steam 验证完整性）。".into());
        }
    }

    match &client {
        ClientKind::Bundles2(b2_dir) => {
            atomic_write_file(&b2_dir.join("_.index.bin"), &orig_bytes)?;
            remove_bundles2_custom_file(b2_dir, CUSTOM_BUNDLE_REL_BUNDLES2);
            remove_bundles2_custom_file(b2_dir, ZH_BUNDLE_REL_BUNDLES2);
            remove_bundles2_custom_file(b2_dir, VFX_BUNDLE_REL_BUNDLES2);
        }
        ClientKind::Ggpk(ggpk_path) => {
            let m = manifest.as_ref().ok_or_else(|| "Missing GGPK backup manifest".to_string())?;
            if m.ggpk_orig_root_offset == 0 {
                return Err("GGPK restore offset missing in manifest".into());
            }
            let mut g = GgpkArchive::open(ggpk_path, true)?;
            g.update_root_pointer(m.ggpk_orig_root_offset)?;
            if m.ggpk_orig_file_size > 0 {
                g.file
                    .set_len(m.ggpk_orig_file_size)
                    .map_err(|e| format!("Failed truncating Content.ggpk to original size: {}", e))?;
                g.file
                    .sync_all()
                    .map_err(|e| format!("Failed syncing restored Content.ggpk: {}", e))?;
            }
        }
    }

    let check_bytes = read_current_index_bytes(&client)?;
    if sha256_hex(&check_bytes) != orig_sha {
        return Err("还原后索引 SHA-256 校验不一致".into());
    }
    if let Some(mut m) = manifest {
        m.patched_index_sha256.clear();
        m.patched_files.clear();
        m.zh_patched_files.clear();
        m.zh_entries.clear();
        m.zh_mode.clear();
        m.zh_slot.clear();
        m.zh_font.clear();
        m.zh_keep_en_item_names = false;
        m.vfx_patched_files.clear();
        m.vfx_bundle_sha256.clear();
        m.patch_engine_version.clear();
        m.app_version.clear();
        m.glossary_sha256.clear();
        m.third_party_base = false;
        m.ggpk_zh_base_root_offset = 0;
        m.ggpk_zh_base_file_size = 0;
        m.ggpk_zh_base_index_sha256.clear();
        m.ggpk_orig_root_hash.clear();
        m.ggpk_orig_b2_hash.clear();
        m.ggpk_orig_content_hash.clear();
        m.ggpk_orig_idx_hash.clear();
        let _ = save_manifest(backup_dir, &m);
    }

    Ok(serde_json::json!({
        "ok": true,
        "restored": true,
        "orig_index_sha256": orig_sha,
        "message": "已 100% 无损还原原始游戏索引并清理补丁文件！",
    }))
}

/// Remove ONLY the `poe2lab/price_patch` functional slot while keeping `zh_patch` and `vfx_patch` 100% intact.
fn cmd_restore_price(
    game_dir: &Path,
    backup_dir: &Path,
    expected_sha: Option<&str>,
) -> Result<serde_json::Value, String> {
    let client = detect_client(game_dir)?;
    let cur_idx_bytes = read_current_index_bytes(&client)?;
    let cur_idx_sha = sha256_hex(&cur_idx_bytes);
    if let Some(exp) = expected_sha.filter(|s| !s.is_empty()) {
        if !cur_idx_sha.eq_ignore_ascii_case(exp) {
            return Err(format!(
                "[index_changed_after_extract] 检测到卸载期间游戏索引已变化（{} -> {}），已安全中止。",
                &exp[..exp.len().min(12)],
                &cur_idx_sha[..cur_idx_sha.len().min(12)]
            ));
        }
    }
    let mut cur_idx = BundleIndex::parse(&cur_idx_bytes)?;
    drop(cur_idx_bytes);
    if cur_idx.bundles.iter().any(|b| b.name == install::LAYER) {
        return Err("检测到独立叠加层，请先使用「撤销上次安装」。".into());
    }
    let cur_has_price = cur_idx.bundles.iter().any(|b| is_price_bundle(&b.name));
    let cur_has_zh = cur_idx.bundles.iter().any(|b| is_zh_bundle(&b.name));
    let cur_has_vfx = cur_idx.bundles.iter().any(|b| is_vfx_bundle(&b.name));
    if !cur_has_price {
        return Ok(serde_json::json!({
            "ok": true,
            "already_removed": true,
            "preserved_zh": cur_has_zh,
            "preserved_vfx": cur_has_vfx,
            "message": "客户端当前未安装功能补丁，无需卸载。",
        }));
    }
    if !cur_has_zh && !cur_has_vfx {
        drop(cur_idx);
        let mut res = cmd_restore(game_dir, backup_dir, false)?;
        if let Some(obj) = res.as_object_mut() {
            obj.insert("slot_removed".into(), serde_json::json!("price"));
            obj.insert("preserved_zh".into(), serde_json::json!(false));
            obj.insert("preserved_vfx".into(), serde_json::json!(false));
            obj.insert("message".into(), serde_json::json!("已无损卸载功能补丁并还原至原版客户端！"));
        }
        return Ok(res);
    }

    let existing_m = load_manifest(backup_dir)
        .ok_or_else(|| "缺少 patch_state.json 备份清单，无法安全单独卸载功能补丁。".to_string())?;
    let bak_idx_path = backup_dir.join("orig_index.bin");
    if !bak_idx_path.is_file() {
        return Err("缺少 orig_index.bin 原版备份，无法单独卸载功能补丁。".into());
    }
    let orig_bytes = fs::read(&bak_idx_path).map_err(|e| e.to_string())?;
    if !existing_m.orig_index_sha256.is_empty() && sha256_hex(&orig_bytes) != existing_m.orig_index_sha256 {
        return Err("orig_index.bin 原版备份 SHA-256 校验不一致，已中止卸载。".into());
    }

    // Restore any price-overridden ZH files directly back to zh_patch before stripping remaining price files back to orig!
    let mut restored_to_zh = 0usize;
    if cur_has_zh {
        let zh_bidx = cur_idx
            .bundles
            .iter()
            .position(|b| is_zh_bundle(&b.name))
            .ok_or_else(|| "找不到已安装的汉化槽位。".to_string())? as u32;
        let price_bidx = cur_idx
            .bundles
            .iter()
            .position(|b| is_price_bundle(&b.name))
            .ok_or_else(|| "找不到功能补丁槽位。".to_string())? as u32;
        let mut zh_hash_map: HashMap<u64, [u32; 2]> = HashMap::with_capacity(existing_m.zh_entries.len());
        for (vp, &span) in &existing_m.zh_entries {
            zh_hash_map.insert(cur_idx.hash_path(vp), span);
        }
        let zh_set: HashSet<String> = existing_m.zh_patched_files.iter().map(|p| normalize_vpath(p)).collect();
        for prev in &existing_m.patched_files {
            let norm = normalize_vpath(prev);
            if zh_set.contains(&norm) && !existing_m.zh_entries.contains_key(&norm) {
                return Err("[legacy_zh_no_entries] 当前汉化为旧版索引，请先刷新一次汉化，或使用「一键还原原版」后单独重装汉化。".into());
            }
        }
        for f in &mut cur_idx.files {
            if f.bundle_index == price_bidx {
                if let Some(&[off, sz]) = zh_hash_map.get(&f.path_hash) {
                    f.bundle_index = zh_bidx;
                    f.offset = off;
                    f.size = sz;
                    restored_to_zh += 1;
                }
            }
        }
    }

    let restored_to_orig = cur_idx.strip_bundle_slot_to_orig(orig_bytes, is_price_bundle)?;
    let new_idx_bytes = cur_idx.serialize()?;
    drop(cur_idx);
    let new_sha = sha256_hex(&new_idx_bytes);

    let mut manifest = existing_m;
    manifest.patched_files.clear();
    manifest.imported_files.clear();
    manifest.patched_index_sha256 = new_sha.clone();

    let rewind = if !cur_has_vfx && cur_has_zh && manifest.ggpk_zh_base_root_offset > 0 && manifest.ggpk_zh_base_file_size > 0 {
        Some(install::Rewind::Localized)
    } else {
        None
    };
    let journal = install::Journal::begin(&client, backup_dir, &cur_idx_sha, &new_sha, false, rewind)?;
    match &client {
        ClientKind::Bundles2(b2_dir) => {
            atomic_write_file(&b2_dir.join("_.index.bin"), &new_idx_bytes)?;
            remove_bundles2_custom_file(b2_dir, CUSTOM_BUNDLE_REL_BUNDLES2);
        }
        ClientKind::Ggpk(ggpk_path) => {
            let mut g = GgpkArchive::open(ggpk_path, true)?;
            let preserve_hashes = GgpkOrigHashes::from_manifest(&manifest)
                .unwrap_or(g.read_tree_hashes_at(if manifest.ggpk_orig_root_offset > 0 {
                    manifest.ggpk_orig_root_offset
                } else {
                    g.root_dir_offset
                })?);
            let legacy_fname = format!("{}.bundle.bin", LEGACY_CUSTOM_BUNDLE_REL_GGPK);
            g.remove_bundle_and_update_index(
                CUSTOM_BUNDLE_REL_GGPK,
                &legacy_fname,
                &new_idx_bytes,
                &preserve_hashes,
            )?;
        }
    }
    let check_bytes = read_current_index_bytes(&client)?;
    if sha256_hex(&check_bytes) != new_sha {
        return Err("卸载功能补丁后索引回读校验不一致。".into());
    }
    save_manifest(backup_dir, &manifest)?;
    journal.commit()?;

    Ok(serde_json::json!({
        "ok": true,
        "slot_removed": "price",
        "preserved_zh": cur_has_zh,
        "preserved_vfx": cur_has_vfx,
        "restored_to_zh": restored_to_zh,
        "restored_to_orig": restored_to_orig,
        "patched_index_sha256": new_sha,
        "message": format!(
            "已单独卸载功能补丁（恢复汉化引用 {} 项 · 还原原版 {} 项），{}完整保留！",
            restored_to_zh,
            restored_to_orig,
            if cur_has_zh { "国际服简体汉化层已" } else { "其余独立补丁层已" }
        ),
    }))
}

/// Remove ONLY the `poe2lab/zh_patch` localization slot (optionally with `price_patch`), preserving `vfx_patch`.
fn cmd_restore_zh(
    game_dir: &Path,
    backup_dir: &Path,
    with_price: bool,
    expected_sha: Option<&str>,
) -> Result<serde_json::Value, String> {
    let client = detect_client(game_dir)?;
    let cur_idx_bytes = read_current_index_bytes(&client)?;
    let cur_idx_sha = sha256_hex(&cur_idx_bytes);
    if let Some(exp) = expected_sha.filter(|s| !s.is_empty()) {
        if !cur_idx_sha.eq_ignore_ascii_case(exp) {
            return Err(format!(
                "[index_changed_after_extract] 检测到卸载期间游戏索引已变化（{} -> {}），已安全中止。",
                &exp[..exp.len().min(12)],
                &cur_idx_sha[..cur_idx_sha.len().min(12)]
            ));
        }
    }
    let mut cur_idx = BundleIndex::parse(&cur_idx_bytes)?;
    drop(cur_idx_bytes);
    if cur_idx.bundles.iter().any(|b| b.name == install::LAYER) {
        return Err("检测到独立叠加层，请先使用「撤销上次安装」。".into());
    }
    let cur_has_price = cur_idx.bundles.iter().any(|b| is_price_bundle(&b.name));
    let cur_has_zh = cur_idx.bundles.iter().any(|b| is_zh_bundle(&b.name));
    let cur_has_vfx = cur_idx.bundles.iter().any(|b| is_vfx_bundle(&b.name));
    if !cur_has_zh {
        return Ok(serde_json::json!({
            "ok": true,
            "already_removed": true,
            "preserved_price": cur_has_price,
            "preserved_vfx": cur_has_vfx,
            "message": "客户端当前未安装国际服汉化补丁，无需卸载。",
        }));
    }
    if cur_has_price && !with_price {
        return Err("当前已同时安装功能补丁（基于汉化语言槽构建）。请先单独卸载功能补丁，或使用 --with-price 一并卸载。".into());
    }
    if !cur_has_vfx {
        drop(cur_idx);
        let mut res = cmd_restore(game_dir, backup_dir, false)?;
        if let Some(obj) = res.as_object_mut() {
            obj.insert("slot_removed".into(), serde_json::json!(if cur_has_price { "zh+price" } else { "zh" }));
            obj.insert("preserved_vfx".into(), serde_json::json!(false));
            obj.insert("message".into(), serde_json::json!("已无损卸载国际服汉化补丁并恢复英文原版！"));
        }
        return Ok(res);
    }

    let existing_m = load_manifest(backup_dir)
        .ok_or_else(|| "缺少 patch_state.json 备份清单，无法单独卸载汉化补丁。".to_string())?;
    let bak_idx_path = backup_dir.join("orig_index.bin");
    let orig_bytes = fs::read(&bak_idx_path).map_err(|e| e.to_string())?;
    if !existing_m.orig_index_sha256.is_empty() && sha256_hex(&orig_bytes) != existing_m.orig_index_sha256 {
        return Err("orig_index.bin 原版备份 SHA-256 校验不一致，已中止卸载。".into());
    }
    if cur_has_price && with_price {
        cur_idx.strip_bundle_slot_to_orig(orig_bytes.clone(), is_price_bundle)?;
    }
    let restored_zh = cur_idx.strip_bundle_slot_to_orig(orig_bytes, is_zh_bundle)?;
    let new_idx_bytes = cur_idx.serialize()?;
    drop(cur_idx);
    let new_sha = sha256_hex(&new_idx_bytes);

    let mut manifest = existing_m;
    manifest.zh_patched_files.clear();
    manifest.zh_entries.clear();
    manifest.zh_mode.clear();
    manifest.zh_slot.clear();
    manifest.zh_font.clear();
    manifest.zh_keep_en_item_names = false;
    manifest.ggpk_zh_base_root_offset = 0;
    manifest.ggpk_zh_base_file_size = 0;
    manifest.ggpk_zh_base_index_sha256.clear();
    if cur_has_price && with_price {
        manifest.patched_files.clear();
        manifest.imported_files.clear();
    }
    manifest.patched_index_sha256 = new_sha.clone();

    let journal = install::Journal::begin(&client, backup_dir, &cur_idx_sha, &new_sha, false, None)?;
    match &client {
        ClientKind::Bundles2(b2_dir) => {
            atomic_write_file(&b2_dir.join("_.index.bin"), &new_idx_bytes)?;
            remove_bundles2_custom_file(b2_dir, ZH_BUNDLE_REL_BUNDLES2);
            if cur_has_price && with_price {
                remove_bundles2_custom_file(b2_dir, CUSTOM_BUNDLE_REL_BUNDLES2);
            }
        }
        ClientKind::Ggpk(ggpk_path) => {
            let mut g = GgpkArchive::open(ggpk_path, true)?;
            let preserve_hashes = GgpkOrigHashes::from_manifest(&manifest)
                .unwrap_or(g.read_tree_hashes_at(if manifest.ggpk_orig_root_offset > 0 {
                    manifest.ggpk_orig_root_offset
                } else {
                    g.root_dir_offset
                })?);
            let legacy_zh = format!("{}.bundle.bin", LEGACY_ZH_BUNDLE_REL_GGPK);
            g.remove_bundle_and_update_index(ZH_BUNDLE_REL_GGPK, &legacy_zh, &new_idx_bytes, &preserve_hashes)?;
        }
    }
    let check_bytes = read_current_index_bytes(&client)?;
    if sha256_hex(&check_bytes) != new_sha {
        return Err("卸载汉化后索引回读校验不一致。".into());
    }
    save_manifest(backup_dir, &manifest)?;
    journal.commit()?;

    Ok(serde_json::json!({
        "ok": true,
        "slot_removed": if cur_has_price && with_price { "zh+price" } else { "zh" },
        "preserved_vfx": true,
        "restored_zh_files": restored_zh,
        "patched_index_sha256": new_sha,
        "message": format!("已卸载国际服汉化层（还原 {} 项），技能特效层保持完好！", restored_zh),
    }))
}

/// Logical per-file restore: removes ONLY PoE2 Lab's price/tablet modifications while preserving
/// third-party patches installed after our patch!
fn cmd_logical_restore(
    game_dir: &Path,
    backup_dir: &Path,
    stage_dir: Option<&Path>,
) -> Result<serde_json::Value, String> {
    let client = detect_client(game_dir)?;
    let cur_idx_bytes = read_current_index_bytes(&client)?;
    let mut cur_idx = BundleIndex::parse(&cur_idx_bytes)?;
    if cur_idx.bundles.iter().any(|b| b.name == install::LAYER) {
        return Err("请先撤销独立叠加层。".into());
    }
    drop(cur_idx_bytes);

    let custom_name = match client {
        ClientKind::Bundles2(_) => CUSTOM_BUNDLE_REL_BUNDLES2,
        ClientKind::Ggpk(_) => CUSTOM_BUNDLE_REL_GGPK,
    };

    let mut staged_clean: BTreeMap<String, Vec<u8>> = BTreeMap::new();
    if let Some(sdir) = stage_dir {
        if sdir.is_dir() {
            let mut items = Vec::new();
            collect_staged_files(sdir, sdir, &mut items)?;
            for (vp, data) in items {
                staged_clean.insert(vp, data);
            }
        }
    }

    let manifest = load_manifest(backup_dir);
    let orig_bak_path = backup_dir.join("orig_index.bin");
    let live_bundle_idx_by_name: HashMap<String, u32> = cur_idx
        .bundles
        .iter()
        .enumerate()
        .map(|(i, b)| (b.name.to_ascii_lowercase(), i as u32))
        .collect();

    let price_bidx_opt: Option<u32> = cur_idx
        .bundles
        .iter()
        .position(|b| is_price_bundle(&b.name))
        .map(|p| p as u32);

    let mut restored_via_orig_ptr = 0usize;
    let mut restored_via_cleaned_bytes = 0usize;
    let mut preserved_third_party = 0usize;

    // 1) Redirect untouched files still pointing at our price bundle back to their original bundle records
    if let (Some(price_bidx), Some(ref m)) = (price_bidx_opt, &manifest) {
        if orig_bak_path.is_file() && !m.patched_files.is_empty() {
            let orig_bytes = fs::read(&orig_bak_path).map_err(|e| e.to_string())?;
            if m.orig_index_sha256.is_empty() || sha256_hex(&orig_bytes) == m.orig_index_sha256 {
                let candidates: Vec<String> = m
                    .patched_files
                    .iter()
                    .map(|p| normalize_vpath(p))
                    .filter(|p| !staged_clean.contains_key(p) && !is_allowed_new_vpath(p))
                    .collect();
                if !candidates.is_empty() {
                    let orig_scan = scan_index_for_paths(orig_bytes, &candidates)?;
                    let cand_hashes: Vec<u64> = candidates.iter().map(|p| cur_idx.hash_path(p)).collect();
                    let cur_pos = cur_idx.find_file_indices_batch(&cand_hashes);
                    for h in cand_hashes {
                        if let Some(&ci) = cur_pos.get(&h) {
                            if cur_idx.files[ci].bundle_index == price_bidx {
                                if let Some(orig_fr) = orig_scan.matched.get(&h) {
                                    if let Some(orig_b) = orig_scan.bundles.get(orig_fr.bundle_index as usize) {
                                        if let Some(&mapped_bidx) =
                                            live_bundle_idx_by_name.get(&orig_b.name.to_ascii_lowercase())
                                        {
                                            cur_idx.files[ci].bundle_index = mapped_bidx;
                                            cur_idx.files[ci].offset = orig_fr.offset;
                                            cur_idx.files[ci].size = orig_fr.size;
                                            restored_via_orig_ptr += 1;
                                        }
                                    }
                                }
                            } else {
                                preserved_third_party += 1;
                            }
                        }
                    }
                }
            }
        }
    }

    // 2) Pack any cleaned tables from stage_dir (e.g. third-party-modified DATs with price labels stripped)
    let mut encoded_clean_bundle: Option<Vec<u8>> = None;
    let mut cleaned_placements: Vec<(String, u64, String)> = Vec::new();
    if !staged_clean.is_empty() {
        let clean_hashes: Vec<u64> = staged_clean.keys().map(|vp| cur_idx.hash_path(vp)).collect();
        let clean_pos = cur_idx.find_file_indices_batch(&clean_hashes);
        let mut payload = Vec::new();
        let mut updates: Vec<(usize, u32, u32)> = Vec::new();
        for ((vp, data), h) in staged_clean.iter().zip(clean_hashes.iter()) {
            if let Some(&ci) = clean_pos.get(h) {
                let off = payload.len() as u32;
                let sz = data.len() as u32;
                payload.extend_from_slice(data);
                updates.push((ci, off, sz));
                cleaned_placements.push((vp.clone(), *h, sha256_hex(data)));
                restored_via_cleaned_bytes += 1;
            }
        }
        if !updates.is_empty() {
            let encoded = encode_bundle_uncompressed_kraken(&payload)?;
            let target_bidx = if let Some(pb) = price_bidx_opt {
                cur_idx.bundles[pb as usize].name = custom_name.to_string();
                cur_idx.bundles[pb as usize].uncompressed_size = payload.len() as u32;
                pb
            } else {
                let pb = cur_idx.bundles.len() as u32;
                cur_idx.bundles.push(BundleRec {
                    name: custom_name.to_string(),
                    uncompressed_size: payload.len() as u32,
                });
                pb
            };
            for (ci, off, sz) in updates {
                cur_idx.files[ci].bundle_index = target_bidx;
                cur_idx.files[ci].offset = off;
                cur_idx.files[ci].size = sz;
            }
            encoded_clean_bundle = Some(encoded);
        }
    }

    // Drop orphan private tablet & custom font FileRec entries pointing to our price bundle
    if let Some(pb) = price_bidx_opt {
        let mut private_hashes: HashSet<u64> = HashSet::new();
        for kind in TABLET_KINDS {
            private_hashes.insert(cur_idx.hash_path(&format!("metadata/items/toweraugments/poe2lab/{}.it", kind)));
            private_hashes.insert(cur_idx.hash_path(&format!(
                "data/statdescriptions/poe2lab/{}_tablet_stat_descriptions.csd",
                kind
            )));
        }
        if let Some(ref m) = manifest {
            for p in &m.patched_files {
                let norm = normalize_vpath(p);
                if is_allowed_new_vpath(&norm) {
                    private_hashes.insert(cur_idx.hash_path(&norm));
                }
            }
        }
        let cleaned_hash_set: HashSet<u64> = cleaned_placements.iter().map(|x| x.1).collect();
        cur_idx.files.retain(|f| {
            !(f.bundle_index == pb
                && private_hashes.contains(&f.path_hash)
                && !cleaned_hash_set.contains(&f.path_hash))
        });
    }

    let still_uses_price_bundle = price_bidx_opt
        .map(|pb| cur_idx.files.iter().any(|f| f.bundle_index == pb))
        .unwrap_or(false)
        || encoded_clean_bundle.is_some();

    // If no FileRec references price_patch anymore, remove the empty bundle slot & shift higher indices down by 1
    if !still_uses_price_bundle {
        if let Some(pb) = price_bidx_opt {
            cur_idx.bundles.remove(pb as usize);
            for f in &mut cur_idx.files {
                if f.bundle_index > pb {
                    f.bundle_index -= 1;
                }
            }
        }
    }

    let remaining_custom_slots = cur_idx.bundles.iter().any(|b| is_any_custom_bundle(&b.name));
    let new_idx_bytes = cur_idx.serialize()?;
    drop(cur_idx);
    let new_sha = sha256_hex(&new_idx_bytes);

    match &client {
        ClientKind::Bundles2(b2_dir) => {
            if let Some(ref enc) = encoded_clean_bundle {
                let cp = b2_dir.join(format!("{}.bundle.bin", custom_name).replace('/', std::path::MAIN_SEPARATOR_STR));
                atomic_write_file(&cp, enc)?;
            }
            atomic_write_file(&b2_dir.join("_.index.bin"), &new_idx_bytes)?;
            if !still_uses_price_bundle {
                remove_bundles2_custom_file(b2_dir, CUSTOM_BUNDLE_REL_BUNDLES2);
            }
        }
        ClientKind::Ggpk(ggpk_path) => {
            let mut g = GgpkArchive::open(ggpk_path, true)?;
            let preserve_hashes = manifest
                .as_ref()
                .and_then(GgpkOrigHashes::from_manifest)
                .unwrap_or(g.read_tree_hashes_at(g.root_dir_offset)?);
            let legacy_fname = format!("{}.bundle.bin", LEGACY_CUSTOM_BUNDLE_REL_GGPK);
            if still_uses_price_bundle {
                let dummy = encode_bundle_uncompressed_kraken(&[])?;
                let bundle_bytes = encoded_clean_bundle.as_deref().unwrap_or(&dummy);
                g.patch_bundle_and_index(
                    custom_name,
                    &legacy_fname,
                    bundle_bytes,
                    &new_idx_bytes,
                    &preserve_hashes,
                )?;
            } else {
                g.remove_bundle_and_update_index(
                    custom_name,
                    &legacy_fname,
                    &new_idx_bytes,
                    &preserve_hashes,
                )?;
            }
        }
    }

    // Verify cleaned files readback
    if !cleaned_placements.is_empty() {
        let v_idx_bytes = read_current_index_bytes(&client)?;
        let v_paths: Vec<String> = cleaned_placements.iter().map(|x| x.0.clone()).collect();
        let v_scan = scan_index_for_paths(v_idx_bytes, &v_paths)?;
        let v_bundle = read_bundle_bytes(&client, custom_name)?;
        let v_raw = decompress_bundle_all_owned(v_bundle)?;
        for (vp, h, exp_sha) in &cleaned_placements {
            let fr = v_scan
                .matched
                .get(h)
                .ok_or_else(|| format!("Logical restore verify missing {}", vp))?;
            let s = fr.offset as usize;
            let e = s + (fr.size as usize);
            if e > v_raw.len() || sha256_hex(&v_raw[s..e]) != *exp_sha {
                return Err(format!("Logical restore SHA-256 mismatch for {}", vp));
            }
        }
    }

    if let Some(mut m) = manifest {
        m.patched_files.clear();
        m.patched_index_sha256 = if remaining_custom_slots { new_sha.clone() } else { String::new() };
        let _ = save_manifest(backup_dir, &m);
    }

    Ok(serde_json::json!({
        "ok": true,
        "logical_restored": true,
        "restored_via_orig_ptr": restored_via_orig_ptr,
        "restored_via_cleaned_bytes": restored_via_cleaned_bytes,
        "preserved_third_party": preserved_third_party,
        "index_sha256": new_sha,
        "message": format!(
            "逻辑还原完成！已无损卸载流放实验室物价层（还原原包引用 {} 项 · 清理数据表 {} 项），并完整保留了 {} 项第三方补丁修改。",
            restored_via_orig_ptr, restored_via_cleaned_bytes, preserved_third_party
        ),
    }))
}

// =========================================================================
// Third Orthogonal Bundle Slot: VFX / Performance Patch (`poe2lab/vfx_patch`)
// + Read-Only Path Discovery (`list-paths`)
// =========================================================================

fn load_vfx_manifest_paths(manifest_path: Option<&Path>) -> Vec<String> {
    let Some(p) = manifest_path else {
        return Vec::new();
    };
    let Ok(raw) = fs::read_to_string(p) else {
        return Vec::new();
    };
    let Ok(val) = serde_json::from_str::<serde_json::Value>(&raw) else {
        return Vec::new();
    };
    let mut out = Vec::new();
    for key in ["vfx_patched_files", "patched_files", "files"] {
        if let Some(arr) = val.get(key).and_then(|v| v.as_array()) {
            for item in arr {
                if let Some(s) = item.as_str() {
                    let norm = normalize_vpath(s);
                    if !norm.is_empty() {
                        out.push(norm);
                    }
                }
            }
        }
    }
    out.sort();
    out.dedup();
    out
}

fn cmd_apply_vfx(
    game_dir: &Path,
    stage_dir: &Path,
    backup_dir: &Path,
    vfx_manifest_path: Option<&Path>,
    merge_mode: bool,
    meta_args: &PatchMetaArgs,
) -> Result<serde_json::Value, String> {
    let client = detect_client(game_dir)?;
    let mut staged = Vec::new();
    collect_staged_files(stage_dir, stage_dir, &mut staged)?;
    if staged.is_empty() {
        return Err("No staged VFX files found to apply".into());
    }
    staged.sort_by(|a, b| a.0.cmp(&b.0));

    let cur_idx_bytes = read_current_index_bytes(&client)?;
    let cur_idx_sha = sha256_hex(&cur_idx_bytes);
    if !meta_args.expected_index_sha.is_empty()
        && !cur_idx_sha.eq_ignore_ascii_case(&meta_args.expected_index_sha)
    {
        return Err(format!(
            "[index_changed_after_extract] 检测到准备写入期间游戏索引 _.index.bin 已发生变化（{} -> {}），已安全中止 VFX 写入，请重试。",
            &meta_args.expected_index_sha[..meta_args.expected_index_sha.len().min(12)],
            &cur_idx_sha[..cur_idx_sha.len().min(12)]
        ));
    }

    let mut cur_idx = BundleIndex::parse(&cur_idx_bytes)?;
    if cur_idx.bundles.iter().any(|b| b.name == install::LAYER) {
        return Err("请先撤销独立叠加层。".into());
    }
    let cur_has_price = cur_idx.bundles.iter().any(|b| is_price_bundle(&b.name));
    let cur_has_zh = cur_idx.bundles.iter().any(|b| is_zh_bundle(&b.name));
    let cur_has_vfx = cur_idx.bundles.iter().any(|b| is_vfx_bundle(&b.name));
    let cur_is_patched = cur_has_price || cur_has_zh || cur_has_vfx;
    let (tp_bundles_found, _) = detect_third_party_artifacts(game_dir, &cur_idx.bundles);

    let vfx_name = match client {
        ClientKind::Bundles2(_) => VFX_BUNDLE_REL_BUNDLES2,
        ClientKind::Ggpk(_) => VFX_BUNDLE_REL_GGPK,
    };

    let guarded = !meta_args.expected_index_sha.is_empty();
    if !tp_bundles_found.is_empty() {
        return Err("当前索引包含外部资源包，缺少可独立还原的特效基线。".into());
    }
    let bak_idx_path = backup_dir.join("orig_index.bin");
    let cmode = meta_args.conflict_mode.as_str();

    let (mut idx, orig_sha, used_backup, should_reset_ggpk, keep_price, keep_zh, fresh_backup): (
        BundleIndex,
        String,
        bool,
        bool,
        bool,
        bool,
        Option<Vec<u8>>,
    ) = if cur_is_patched {
        drop(cur_idx_bytes);
        let existing_m = load_manifest(backup_dir).ok_or_else(|| {
            "检测到客户端含已有补丁但缺少 patch_state.json 备份元数据，请在 Steam/启动器验证游戏文件完整性后重试。".to_string()
        })?;
        let sha_changed_ext = !existing_m.patched_index_sha256.is_empty()
            && cur_idx_sha != existing_m.patched_index_sha256;
        if existing_m.third_party_base || (guarded && existing_m.patched_index_sha256 != cur_idx_sha) {
            return Err("已安装补丁的索引或原始基线不可信，已停止特效写入。".into());
        }
        if !bak_idx_path.is_file() {
            return Err("检测到客户端已打补丁但缺少 orig_index.bin 原版备份，请先验证游戏文件完整性。".into());
        }
        if sha_changed_ext && cmode != "overwrite" && cmode != "update" {
            return Err("检测到安装补丁后游戏索引被其他程序修改，请在冲突提醒弹窗中选择「兼容更新」或「彻底覆盖」。".into());
        }
        if sha_changed_ext && cmode == "overwrite" {
            drop(cur_idx);
            let orig_bytes = fs::read(&bak_idx_path).map_err(|e| e.to_string())?;
            let orig_h = sha256_hex(&orig_bytes);
            if orig_h != existing_m.orig_index_sha256 {
                return Err("原版备份 orig_index.bin SHA-256 校验不一致，已中止覆盖保护游戏文件。".into());
            }
            let orig_parsed = BundleIndex::parse(&orig_bytes)?;
            drop(orig_bytes);
            if orig_parsed.bundles.iter().any(|b| is_any_custom_bundle(&b.name)) {
                return Err("orig_index.bin 备份本身含自定义补丁包，请验证游戏文件完整性。".into());
            }
            (orig_parsed, orig_h, true, true, false, false, None)
        } else {
            // Preserve price_patch and zh_patch 100% untouched!
            if !guarded && !merge_mode && cur_has_vfx {
                // Non-merge VFX replace: revert any previously VFX-patched files cleanly back to orig_index.bin first!
                let orig_bytes = fs::read(&bak_idx_path).map_err(|e| e.to_string())?;
                if sha256_hex(&orig_bytes) != existing_m.orig_index_sha256 {
                    return Err("Refusing to proceed: orig_index.bin backup SHA-256 mismatch.".into());
                }
                cur_idx.strip_bundle_slot_to_orig(orig_bytes, is_vfx_bundle)?;
            }
            let can_reset_ggpk = !cur_has_price && !cur_has_zh && !sha_changed_ext;
            (
                cur_idx,
                existing_m.orig_index_sha256.clone(),
                true,
                can_reset_ggpk,
                cur_has_price,
                cur_has_zh,
                None,
            )
        }
    } else {
        (cur_idx, cur_idx_sha.clone(), false, false, false, false, Some(cur_idx_bytes))
    };

    // Build final VFX file map: in --merge mode, carry over untouched files ONLY from active vfx_patch!
    let mut final_files: BTreeMap<String, Vec<u8>> = BTreeMap::new();
    let mut preserved_count = 0usize;
    if merge_mode {
        if let Some(cur_vfx_bidx_usize) = idx.bundles.iter().position(|b| is_vfx_bundle(&b.name)) {
            let cur_vfx_bidx = cur_vfx_bidx_usize as u32;
            let cur_vfx_bname = idx.bundles[cur_vfx_bidx_usize].name.clone();
            let cur_vfx_bundle_bytes = read_bundle_bytes(&client, &cur_vfx_bname)?;
            let cur_vfx_raw = decompress_bundle_all_owned(cur_vfx_bundle_bytes)?;

            let mut prev_norms: Vec<String> = load_manifest(backup_dir)
                .map(|m| m.vfx_patched_files.into_iter().map(|p| normalize_vpath(&p)).collect())
                .unwrap_or_default();
            prev_norms.extend(load_vfx_manifest_paths(vfx_manifest_path));
            prev_norms.sort();
            prev_norms.dedup();

            let prev_hashes: Vec<u64> = prev_norms.iter().map(|p| idx.hash_path(p)).collect();
            let prev_pos = idx.find_file_indices_batch(&prev_hashes);
            for (norm, h) in prev_norms.into_iter().zip(prev_hashes.into_iter()) {
                if let Some(&fidx) = prev_pos.get(&h) {
                    let fr = &idx.files[fidx];
                    if fr.bundle_index == cur_vfx_bidx {
                        let s = fr.offset as usize;
                        let e = s + (fr.size as usize);
                        if e <= cur_vfx_raw.len() {
                            final_files.insert(norm, cur_vfx_raw[s..e].to_vec());
                            preserved_count += 1;
                        }
                    }
                }
            }
        }
    }

    let updated_count = staged.len();
    for (vpath, data) in staged {
        if final_files.contains_key(&vpath) {
            preserved_count = preserved_count.saturating_sub(1);
        }
        final_files.insert(vpath, data);
    }

    // Reuse the uninstall proof before replacing a slot. For --merge, carry
    // over the live files first and only then detach the old slot in memory.
    let active = if guarded || !cur_has_vfx {
        let incoming = final_files.keys().cloned().collect::<Vec<_>>();
        install::vfx_restore::prepare_install(&client, backup_dir, &mut idx, &cur_idx_sha, &incoming)?
    } else {
        None
    };
    let final_hashes: Vec<u64> = final_files.keys().map(|vp| idx.hash_path(vp)).collect();
    let final_pos_map = idx.find_file_indices_batch(&final_hashes);

    let mut raw_bundle_payload: Vec<u8> = Vec::new();
    let mut placements: Vec<(String, u64, u32, u32, String)> = Vec::with_capacity(final_files.len());
    for ((vpath, data), h) in final_files.iter().zip(final_hashes.iter()) {
        if !final_pos_map.contains_key(h) {
            return Err(format!(
                "Staged VFX virtual path '{}' does not exist in game _.index.bin",
                vpath
            ));
        }
        let off = raw_bundle_payload.len() as u32;
        let sz = data.len() as u32;
        raw_bundle_payload.extend_from_slice(data);
        placements.push((vpath.clone(), *h, off, sz, sha256_hex(data)));
    }
    let encoded_vfx_bundle = encode_bundle_uncompressed_kraken(&raw_bundle_payload)?;

    // Self-check VFX bundle decompresses bit-for-bit BEFORE touching game dir
    let verify_raw = decompress_bundle_all(&encoded_vfx_bundle)?;
    if verify_raw != raw_bundle_payload {
        return Err("Internal error: VFX bundle round-trip verification failed".into());
    }
    drop(verify_raw);
    let vfx_uncomp_len = raw_bundle_payload.len() as u32;
    drop(raw_bundle_payload);

    // Add or reuse vfx_patch bundle entry in BundleIndex
    let vfx_bidx = if let Some(pos) = idx.bundles.iter().position(|b| is_vfx_bundle(&b.name)) {
        idx.bundles[pos].name = vfx_name.to_string();
        idx.bundles[pos].uncompressed_size = vfx_uncomp_len;
        pos as u32
    } else {
        let pos = idx.bundles.len() as u32;
        idx.bundles.push(BundleRec {
            name: vfx_name.to_string(),
            uncompressed_size: vfx_uncomp_len,
        });
        pos
    };

    for (vpath, h, off, sz, _) in &placements {
        let fidx = *final_pos_map
            .get(h)
            .ok_or_else(|| format!("File hash disappeared for {}", vpath))?;
        idx.files[fidx].bundle_index = vfx_bidx;
        idx.files[fidx].offset = *off;
        idx.files[fidx].size = *sz;
    }

    let new_idx_bytes = idx.serialize()?;
    drop(idx);
    let patched_sha = sha256_hex(&new_idx_bytes);

    // Pre-commit race guard: confirm live _.index.bin did not change since cmd_apply_vfx started!
    {
        let live_now_bytes = read_current_index_bytes(&client)?;
        let live_now_sha = sha256_hex(&live_now_bytes);
        if live_now_sha != cur_idx_sha {
            return Err(format!(
                "[index_changed_after_extract] 写入前二次校验发现游戏索引已变化（{} -> {}），已安全中止未写入任何文件。",
                &cur_idx_sha[..12],
                &live_now_sha[..12]
            ));
        }
    }

    let mut manifest = if !used_backup {
        BackupManifest::default()
    } else if let Some(proof) = &active {
        proof.manifest.clone()
    } else {
        load_manifest(backup_dir).unwrap_or_default()
    };
    if !used_backup || manifest.orig_index_sha256.is_empty() {
        manifest.orig_index_sha256 = orig_sha.clone();
        manifest.third_party_base = !tp_bundles_found.is_empty();
    }
    manifest.patched_index_sha256 = patched_sha.clone();
    manifest.vfx_patched_files = placements.iter().map(|p| p.0.clone()).collect();
    manifest.vfx_bundle_sha256 = sha256_hex(&encoded_vfx_bundle);
    if !meta_args.patch_engine_version.is_empty() {
        manifest.patch_engine_version = meta_args.patch_engine_version.clone();
    }
    if !meta_args.app_version.is_empty() {
        manifest.app_version = meta_args.app_version.clone();
    }
    if !keep_price {
        manifest.patched_files.clear();
    }
    if !keep_zh {
        manifest.zh_patched_files.clear();
        manifest.zh_entries.clear();
        manifest.zh_mode.clear();
        manifest.zh_slot.clear();
        manifest.zh_font.clear();
        manifest.zh_keep_en_item_names = false;
        manifest.ggpk_zh_base_root_offset = 0;
        manifest.ggpk_zh_base_file_size = 0;
        manifest.ggpk_zh_base_index_sha256.clear();
    }

    let rewind = should_reset_ggpk.then_some(install::Rewind::Original);
    if guarded || !cur_has_vfx {
        install::vfx_restore::recheck_install(&client, backup_dir, active.as_ref())?;
    }
    let journal = install::Journal::begin(&client, backup_dir, &cur_idx_sha, &patched_sha, meta_args.join_last, rewind)?;
    if let Some(bytes) = fresh_backup {
        atomic_write_file(&bak_idx_path, &bytes)?;
        if sha256_hex(&fs::read(&bak_idx_path).map_err(|e| e.to_string())?) != orig_sha {
            return Err("特效安装原始备份回读失败。".into());
        }
    }

    match &client {
        ClientKind::Bundles2(b2_dir) => {
            manifest.client_kind = "bundles2".into();
            let vfx_disk_path = b2_dir
                .join(format!("{}.bundle.bin", vfx_name).replace('/', std::path::MAIN_SEPARATOR_STR));
            atomic_write_file(&vfx_disk_path, &encoded_vfx_bundle)?;
            let live_idx_path = b2_dir.join("_.index.bin");
            atomic_write_file(&live_idx_path, &new_idx_bytes)?;
            if cur_has_price && !keep_price {
                remove_bundles2_custom_file(b2_dir, CUSTOM_BUNDLE_REL_BUNDLES2);
            }
            if cur_has_zh && !keep_zh {
                remove_bundles2_custom_file(b2_dir, ZH_BUNDLE_REL_BUNDLES2);
            }
        }
        ClientKind::Ggpk(ggpk_path) => {
            manifest.client_kind = "ggpk".into();
            let mut g = GgpkArchive::open(ggpk_path, true)?;
            let preserve_hashes = if !used_backup || manifest.ggpk_orig_root_offset == 0 {
                manifest.ggpk_orig_root_offset = g.root_dir_offset;
                manifest.ggpk_orig_file_size = fs::metadata(ggpk_path).map_err(|e| e.to_string())?.len();
                let h = g.read_tree_hashes_at(g.root_dir_offset)?;
                h.save_to_manifest(&mut manifest);
                h
            } else if let Some(h) = GgpkOrigHashes::from_manifest(&manifest) {
                h
            } else {
                let anchor_off = if manifest.ggpk_orig_root_offset > 0 {
                    manifest.ggpk_orig_root_offset
                } else {
                    g.root_dir_offset
                };
                let h = g.read_tree_hashes_at(anchor_off)?;
                h.save_to_manifest(&mut manifest);
                h
            };
            let legacy_fname = format!("{}.bundle.bin", LEGACY_VFX_BUNDLE_REL_GGPK);
            g.patch_bundle_and_index(
                vfx_name,
                &legacy_fname,
                &encoded_vfx_bundle,
                &new_idx_bytes,
                &preserve_hashes,
            )?;
        }
    }
    let vfx_bundle_bytes_len = encoded_vfx_bundle.len();
    drop(encoded_vfx_bundle);
    drop(new_idx_bytes);

    // Post-write full SHA-256 readback self-verification with auto-rollback!
    let verify_res: Result<(), String> = (|| {
        let verify_idx_bytes = read_current_index_bytes(&client)?;
        if sha256_hex(&verify_idx_bytes) != patched_sha {
            return Err("Post-write verify _.index.bin SHA-256 mismatch".into());
        }
        let verify_paths: Vec<String> = placements.iter().map(|p| p.0.clone()).collect();
        let verify_scan = scan_index_for_paths(verify_idx_bytes, &verify_paths)?;
        let verify_bidx = verify_scan
            .bundles
            .iter()
            .position(|b| b.name == vfx_name)
            .ok_or_else(|| "Post-write verify missing VFX bundle in index".to_string())? as u32;
        if keep_price && !verify_scan.bundles.iter().any(|b| is_price_bundle(&b.name)) {
            return Err("Post-write verify detected price bundle unexpectedly dropped".into());
        }
        if keep_zh && !verify_scan.bundles.iter().any(|b| is_zh_bundle(&b.name)) {
            return Err("Post-write verify detected ZH bundle unexpectedly dropped".into());
        }
        let verify_bundle_bytes = read_bundle_bytes(&client, vfx_name)?;
        let verify_bundle_raw = decompress_bundle_all_owned(verify_bundle_bytes)?;
        for (vpath, h, _, _, expected_sha) in &placements {
            let fr = verify_scan
                .matched
                .get(h)
                .ok_or_else(|| format!("Post-write verify missing {}", vpath))?;
            let s = fr.offset as usize;
            let e = s + (fr.size as usize);
            if fr.bundle_index != verify_bidx
                || e > verify_bundle_raw.len()
                || sha256_hex(&verify_bundle_raw[s..e]) != *expected_sha
            {
                return Err(format!("Post-write SHA-256 verification failed for {}", vpath));
            }
        }
        Ok(())
    })();
    verify_res?;
    save_manifest(backup_dir, &manifest)?;
    journal.commit()?;

    // Also write optional external --manifest JSON if requested (and distinct from patch_state.json)
    if let Some(mp) = vfx_manifest_path {
        let state_p = backup_dir.join("patch_state.json");
        if mp != state_p {
            let vfx_doc = serde_json::json!({
                "client_kind": manifest.client_kind,
                "vfx_bundle": vfx_name,
                "vfx_patched_count": manifest.vfx_patched_files.len(),
                "vfx_patched_files": manifest.vfx_patched_files,
                "orig_index_sha256": manifest.orig_index_sha256,
                "patched_index_sha256": patched_sha,
            });
            let txt = serde_json::to_string_pretty(&vfx_doc).map_err(|e| e.to_string())?;
            atomic_write_file(mp, txt.as_bytes())?;
        }
    }

    Ok(serde_json::json!({
        "ok": true,
        "client_kind": manifest.client_kind,
        "merged": merge_mode,
        "preserved_price": keep_price,
        "preserved_zh": keep_zh,
        "updated_count": updated_count,
        "preserved_count": preserved_count,
        "vfx_patched_count": placements.len(),
        "vfx_patched_files": manifest.vfx_patched_files,
        "vfx_bundle_bytes": vfx_bundle_bytes_len,
        "orig_index_sha256": manifest.orig_index_sha256,
        "patched_index_sha256": patched_sha,
        "verified_readback": true,
    }))
}

fn cmd_list_paths(
    game_dir: &Path,
    backup_dir: &Path,
    prefixes_csv: &str,
    exts_csv: &str,
    limit: Option<usize>,
    from_live: bool,
) -> Result<serde_json::Value, String> {
    let client = detect_client(game_dir)?;
    let bak_path = backup_dir.join("orig_index.bin");

    let (idx_bytes, from_backup) = if !from_live && bak_path.is_file() {
        match fs::read(&bak_path) {
            Ok(b) if b.len() >= BUNDLE_HEADER_SIZE => (b, true),
            _ => (read_current_index_bytes(&client)?, false),
        }
    } else {
        (read_current_index_bytes(&client)?, false)
    };

    let idx = match BundleIndex::parse_dirs_only(idx_bytes) {
        Ok(parsed) => parsed,
        Err(e) if from_backup => {
            // If backup was unreadable, fall back cleanly to live _.index.bin (read-only!)
            let live_bytes = read_current_index_bytes(&client)?;
            BundleIndex::parse_dirs_only(live_bytes)
                .map_err(|e2| format!("Failed parsing orig_index.bin ({}) and live index ({})", e, e2))?
        }
        Err(e) => return Err(e),
    };

    let prefixes: Vec<String> = prefixes_csv
        .split(',')
        .map(|s| normalize_vpath(s.trim()))
        .filter(|s| !s.is_empty())
        .collect();
    let exts: Vec<String> = exts_csv
        .split(',')
        .map(|s| {
            let t = s.trim().to_ascii_lowercase();
            if t.is_empty() || t.starts_with('.') {
                t
            } else {
                format!(".{}", t)
            }
        })
        .filter(|s| !s.is_empty())
        .collect();

    let mut paths = idx.list_matching_paths(|p| {
        let norm = normalize_vpath(p);
        if !prefixes.is_empty() && !prefixes.iter().any(|pre| norm.starts_with(pre.as_str())) {
            return false;
        }
        if !exts.is_empty() && !exts.iter().any(|ext| norm.ends_with(ext.as_str())) {
            return false;
        }
        true
    })?;

    let total_matched = paths.len();
    let mut truncated = false;
    if let Some(lim) = limit {
        if lim > 0 && paths.len() > lim {
            paths.truncate(lim);
            truncated = true;
        }
    }

    Ok(serde_json::json!({
        "ok": true,
        "count": paths.len(),
        "total_matched": total_matched,
        "truncated": truncated,
        "from_pristine_backup": from_backup,
        "paths": paths,
    }))
}

// =========================================================================
// Global Client Localization Engine (PoE2 1.0.0.4.3+ Pure-Rust Zero-DLL)
//   - data/balance/languages.dat dynamic binary swap
//   - art/uiimages1.txt flag icon swap (UTF-16LE no-BOM preserved)
//   - metadata/ui/uisettings.traditional chinese.xml font preset patch
//   - All .csd stat descriptions (SC->TC copy + T2S fallback)
//   - All .datc64 tables (EN+TC paired zero-false-positive string/string[] T2S)
// =========================================================================

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
enum TextEncoding {
    Utf16LeBom,
    Utf16LeNoBom,
    Utf8Bom,
    Utf8,
}

fn detect_and_decode_text(data: &[u8]) -> Result<(String, TextEncoding), String> {
    if data.len() >= 2 && data[0] == 0xFF && data[1] == 0xFE {
        let s = decode_utf16le_bytes(&data[2..])?;
        Ok((s, TextEncoding::Utf16LeBom))
    } else if data.len() >= 3 && data[0] == 0xEF && data[1] == 0xBB && data[2] == 0xBF {
        let s = String::from_utf8(data[3..].to_vec())
            .map_err(|e| format!("Invalid UTF-8 BOM text: {}", e))?;
        Ok((s, TextEncoding::Utf8Bom))
    } else if data.len() >= 4 && data.len() % 2 == 0 && data[1] == 0 && data[3] == 0 {
        let s = decode_utf16le_bytes(data)?;
        Ok((s, TextEncoding::Utf16LeNoBom))
    } else {
        let s = String::from_utf8(data.to_vec())
            .map_err(|e| format!("Invalid UTF-8 text: {}", e))?;
        Ok((s, TextEncoding::Utf8))
    }
}

fn decode_utf16le_bytes(data: &[u8]) -> Result<String, String> {
    if data.len() % 2 != 0 {
        return Err(format!("Odd byte length {} for UTF-16LE text", data.len()));
    }
    let mut units = Vec::with_capacity(data.len() / 2);
    for pair in data.chunks_exact(2) {
        units.push(u16::from_le_bytes([pair[0], pair[1]]));
    }
    String::from_utf16(&units).map_err(|e| format!("UTF-16LE decode error: {}", e))
}

fn encode_text_with_encoding(text: &str, enc: TextEncoding) -> Vec<u8> {
    match enc {
        TextEncoding::Utf16LeBom => {
            let mut out = Vec::with_capacity(2 + text.len() * 2);
            out.push(0xFF);
            out.push(0xFE);
            for u in text.encode_utf16() {
                out.extend_from_slice(&u.to_le_bytes());
            }
            out
        }
        TextEncoding::Utf16LeNoBom => {
            let mut out = Vec::with_capacity(text.len() * 2);
            for u in text.encode_utf16() {
                out.extend_from_slice(&u.to_le_bytes());
            }
            out
        }
        TextEncoding::Utf8Bom => {
            let mut out = Vec::with_capacity(3 + text.len());
            out.extend_from_slice(&[0xEF, 0xBB, 0xBF]);
            out.extend_from_slice(text.as_bytes());
            out
        }
        TextEncoding::Utf8 => text.as_bytes().to_vec(),
    }
}

#[inline]
fn is_cjk_char(ch: char) -> bool {
    ('\u{4E00}'..='\u{9FFF}').contains(&ch)
}

#[inline]
fn has_cjk(s: &str) -> bool {
    s.chars().any(is_cjk_char)
}

#[derive(Debug, Deserialize, Default)]
struct RawGlossaryJson {
    #[serde(default)]
    char_map: HashMap<String, String>,
    #[serde(default)]
    equal_len_phrases: HashMap<String, String>,
    #[serde(default)]
    var_len_phrases: HashMap<String, String>,
    #[serde(default)]
    exact_en_basetypes: HashMap<String, String>,
    #[serde(default)]
    exact_en_classes: HashMap<String, String>,
    #[serde(default)]
    exact_en_words: HashMap<String, String>,
    #[serde(default)]
    exact_en_passives: HashMap<String, String>,
    #[serde(default)]
    exact_en_mods: HashMap<String, String>,
    #[serde(default)]
    exact_en_keywords: HashMap<String, String>,
    #[serde(default)]
    exact_en_clientstrings: HashMap<String, String>,
    #[serde(default)]
    csd_sc_overrides: HashMap<String, Vec<String>>,
}

struct Glossary {
    bmp_char_map: Vec<u16>,
    extra_char_map: HashMap<char, char>,
    phrase_starts: Vec<bool>,
    phrases_by_first: HashMap<char, Vec<(String, String)>>,
    exact_en_basetypes: HashMap<String, String>,
    exact_en_classes: HashMap<String, String>,
    exact_en_words: HashMap<String, String>,
    exact_en_passives: HashMap<String, String>,
    exact_en_mods: HashMap<String, String>,
    exact_en_keywords: HashMap<String, String>,
    exact_en_clientstrings: HashMap<String, String>,
    csd_sc_overrides: HashMap<String, Vec<String>>,
}

impl Glossary {
    fn load(path: &Path) -> Result<Self, String> {
        let raw_txt = fs::read_to_string(path)
            .map_err(|e| format!("Failed reading glossary {}: {}", path.display(), e))?;
        let raw: RawGlossaryJson = serde_json::from_str(&raw_txt)
            .map_err(|e| format!("Failed parsing glossary JSON: {}", e))?;

        let mut bmp_char_map: Vec<u16> = (0u32..65536).map(|i| i as u16).collect();
        let mut extra_char_map: HashMap<char, char> = HashMap::new();
        for (k, v) in &raw.char_map {
            let mut kc_it = k.chars();
            let mut vc_it = v.chars();
            if let (Some(kc), None, Some(vc), None) =
                (kc_it.next(), kc_it.next(), vc_it.next(), vc_it.next())
            {
                let ku = kc as u32;
                let vu = vc as u32;
                if ku < 65536 && vu < 65536 {
                    bmp_char_map[ku as usize] = vu as u16;
                } else {
                    extra_char_map.insert(kc, vc);
                }
            }
        }

        let map_str_chars = |s: &str| -> String {
            let mut out = String::with_capacity(s.len());
            for ch in s.chars() {
                let cp = ch as u32;
                if cp < 65536 {
                    let m = bmp_char_map[cp as usize] as u32;
                    out.push(char::from_u32(m).unwrap_or(ch));
                } else {
                    out.push(*extra_char_map.get(&ch).unwrap_or(&ch));
                }
            }
            out
        };

        // Group phrases by first char: tier 0 = var_len_phrases (longest first),
        // tier 1 = equal_len_phrases (longest first). Pre-apply char_map to dst
        // so single-pass matches var_len -> equal_len -> char_map cleanly.
        let mut raw_grouped: HashMap<char, Vec<(u8, String, String)>> = HashMap::new();
        let mut phrase_starts = vec![false; 65536];

        for (tier, map) in [(0u8, &raw.var_len_phrases), (1u8, &raw.equal_len_phrases)] {
            for (src, dst) in map {
                if src.is_empty() || src == dst {
                    continue;
                }
                if let Some(first) = src.chars().next() {
                    if (first as u32) < 65536 {
                        phrase_starts[first as usize] = true;
                    }
                    let final_dst = map_str_chars(dst);
                    raw_grouped
                        .entry(first)
                        .or_default()
                        .push((tier, src.clone(), final_dst));
                }
            }
        }

        let mut phrases_by_first: HashMap<char, Vec<(String, String)>> =
            HashMap::with_capacity(raw_grouped.len());
        for (first, mut list) in raw_grouped {
            // Sort strictly by descending source phrase length first (so shorter var_len never shadows longer equal_len!), tie-break by tier
            list.sort_by(|a, b| b.1.chars().count().cmp(&a.1.chars().count()).then_with(|| a.0.cmp(&b.0)));
            phrases_by_first.insert(
                first,
                list.into_iter().map(|(_, s, d)| (s, d)).collect(),
            );
        }

        let norm_exact = |m: HashMap<String, String>| -> HashMap<String, String> {
            let mut out = HashMap::with_capacity(m.len());
            for (k, v) in m {
                let nk = k.trim().to_ascii_lowercase();
                if !nk.is_empty() && !v.is_empty() {
                    out.insert(nk, v);
                }
            }
            out
        };

        let mut csd_sc_overrides = HashMap::with_capacity(raw.csd_sc_overrides.len());
        for (k, lines) in raw.csd_sc_overrides {
            let nk = k.trim().to_ascii_lowercase();
            if !nk.is_empty() && lines.len() >= 2 {
                csd_sc_overrides.insert(nk, lines);
            }
        }

        Ok(Glossary {
            bmp_char_map,
            extra_char_map,
            phrase_starts,
            phrases_by_first,
            exact_en_basetypes: norm_exact(raw.exact_en_basetypes),
            exact_en_classes: norm_exact(raw.exact_en_classes),
            exact_en_words: norm_exact(raw.exact_en_words),
            exact_en_passives: norm_exact(raw.exact_en_passives),
            exact_en_mods: norm_exact(raw.exact_en_mods),
            exact_en_keywords: norm_exact(raw.exact_en_keywords),
            exact_en_clientstrings: norm_exact(raw.exact_en_clientstrings),
            csd_sc_overrides,
        })
    }

    fn lookup_csd_sc_override(&self, vpath_lower: &str, stat_key: &str) -> Option<&[String]> {
        if self.csd_sc_overrides.is_empty() || stat_key.is_empty() {
            return None;
        }
        let sk_low = stat_key.to_ascii_lowercase();
        if !vpath_lower.is_empty() {
            let composite = format!("{}|{}", vpath_lower, sk_low);
            if let Some(lines) = self.csd_sc_overrides.get(&composite) {
                return Some(lines.as_slice());
            }
        }
        self.csd_sc_overrides.get(&sk_low).map(|v| v.as_slice())
    }

    #[inline]
    fn map_char(&self, ch: char) -> char {
        let cp = ch as u32;
        if cp < 65536 {
            let m = self.bmp_char_map[cp as usize] as u32;
            char::from_u32(m).unwrap_or(ch)
        } else {
            *self.extra_char_map.get(&ch).unwrap_or(&ch)
        }
    }

    /// O(N) single-pass T2S + terminology conversion preserving `<MarkupTag>` and `[KeywordId|Display]`.
    fn convert_markup_safe(&self, s: &str) -> String {
        if !s.bytes().any(|b| b >= 0x80) {
            return s.to_string();
        }
        let bytes = s.as_bytes();
        let len = bytes.len();
        let mut out = String::with_capacity(len);
        let mut i = 0usize;
        while i < len {
            let b = bytes[i];
            // Preserve `<TagName>` markup tokens verbatim
            if b == b'<' {
                if let Some(rel_end) = bytes[i + 1..].iter().position(|&c| c == b'>' || c == b'<' || c == b'\n') {
                    if bytes[i + 1 + rel_end] == b'>' {
                        let tag_slice = &s[i..=i + 1 + rel_end];
                        if tag_slice.is_ascii() {
                            out.push_str(tag_slice);
                            i += rel_end + 2;
                            continue;
                        }
                    }
                }
            }
            // Preserve `[KeywordId|` prefix verbatim (only convert display text right of `|`)
            if b == b'[' {
                if let Some(rel_bar) = bytes[i + 1..].iter().position(|&c| c == b'|' || c == b']' || c == b'[' || c == b'\n') {
                    if bytes[i + 1 + rel_bar] == b'|' {
                        let kw_slice = &s[i..=i + 1 + rel_bar];
                        if kw_slice.is_ascii() {
                            out.push_str(kw_slice);
                            i += rel_bar + 2;
                            continue;
                        }
                    }
                }
            }

            let ch = s[i..].chars().next().unwrap();
            let cp = ch as u32;
            let may_phrase = if cp < 65536 {
                self.phrase_starts[cp as usize]
            } else {
                self.phrases_by_first.contains_key(&ch)
            };
            if may_phrase {
                if let Some(cands) = self.phrases_by_first.get(&ch) {
                    let rest = &s[i..];
                    let mut matched = false;
                    for (src, dst) in cands {
                        if rest.starts_with(src.as_str()) {
                            out.push_str(dst);
                            i += src.len();
                            matched = true;
                            break;
                        }
                    }
                    if matched {
                        continue;
                    }
                }
            }
            out.push(self.map_char(ch));
            i += ch.len_utf8();
        }
        out
    }

    /// Convert only `"..."` quoted string literals on a `.csd` line (handles `\"` escapes cleanly).
    fn convert_csd_line(&self, line: &str) -> String {
        if !line.bytes().any(|b| b >= 0x80) || !line.contains('"') {
            return line.to_string();
        }
        let bytes = line.as_bytes();
        let len = bytes.len();
        let mut out = String::with_capacity(len);
        let mut i = 0usize;
        while i < len {
            if bytes[i] == b'"' {
                out.push('"');
                i += 1;
                let lit_start = i;
                while i < len {
                    if bytes[i] == b'\\' && i + 1 < len {
                        i += 2;
                        continue;
                    }
                    if bytes[i] == b'"' {
                        break;
                    }
                    i += 1;
                }
                let lit = &line[lit_start..i];
                out.push_str(&self.convert_markup_safe(lit));
                if i < len && bytes[i] == b'"' {
                    out.push('"');
                    i += 1;
                }
            } else {
                let start = i;
                while i < len && bytes[i] != b'"' {
                    i += 1;
                }
                out.push_str(&line[start..i]);
            }
        }
        out
    }
}

/// 1) Dynamic binary parser & serializer for `data/balance/languages.dat`
/// Supports `slot = "native_zhtw"` (default: keeps zh-TW native slot so built-in `/` Trade Market stays English!)
/// and `slot = "ja_jp"` (legacy fallback swapping zh-TW <-> ja-JP).
fn patch_languages_dat(raw: &[u8], mode: &str, slot: &str) -> Result<Vec<u8>, String> {
    if raw.len() < 4 {
        return Err("languages.dat too small".into());
    }
    let row_count = read_u32_le(raw, 0)? as usize;
    let mut pos = 4usize;

    struct LangRow {
        row_id: u32,
        s1: String,
        s2: String,
        s3: String,
        s4: String,
        trailer: [u8; 12],
    }

    let read_u16z = |buf: &[u8], p: &mut usize| -> Result<String, String> {
        let start = *p;
        let mut units = Vec::new();
        while *p + 2 <= buf.len() {
            let u = u16::from_le_bytes([buf[*p], buf[*p + 1]]);
            *p += 2;
            if u == 0 {
                return String::from_utf16(&units)
                    .map_err(|e| format!("Invalid UTF-16LE in languages.dat at {}: {}", start, e));
            }
            units.push(u);
        }
        Err(format!("Unterminated UTF-16LE string in languages.dat at {}", start))
    };

    let mut rows = Vec::with_capacity(row_count);
    for r in 0..row_count {
        let row_id = read_u32_le(raw, pos)
            .map_err(|e| format!("languages.dat row {} id: {}", r, e))?;
        pos += 4;
        let s1 = read_u16z(raw, &mut pos)?;
        let s2 = read_u16z(raw, &mut pos)?;
        let s3 = read_u16z(raw, &mut pos)?;
        let s4 = read_u16z(raw, &mut pos)?;
        if pos + 12 > raw.len() {
            return Err(format!("languages.dat truncated trailer on row {}", r));
        }
        let mut trailer = [0u8; 12];
        trailer.copy_from_slice(&raw[pos..pos + 12]);
        pos += 12;
        rows.push(LangRow {
            row_id,
            s1,
            s2,
            s3,
            s4,
            trailer,
        });
    }
    let remainder = &raw[pos..];

    let use_native_zhtw = slot != "ja_jp";
    let mut found_zhtw = false;
    let mut found_jajp = false;
    for row in &mut rows {
        if row.s3 == "zh-TW" {
            if use_native_zhtw {
                row.s1 = "Traditional Chinese".to_string();
                row.s2 = if mode == "zh_cn_full" {
                    "简体中文".to_string()
                } else {
                    "繁體中文".to_string()
                };
            } else {
                row.s1 = "Japanese".to_string();
                row.s2 = "日本語".to_string();
            }
            found_zhtw = true;
        } else if row.s3 == "zh-CN" && mode == "zh_cn_full" {
            // CRITICAL (v2.7.5): Row 7 (zh-CN) originally owns native_name "简体中文" and is disabled on Global
            // (tail=(1,0,0)). Renaming its dropdown label prevents selecting "简体中文" from saving `language=zh-CN`
            // and crashing Global Steam/Standalone with `Failed to set language to "zh-CN"`!
            row.s2 = "Simplified Chinese".to_string();
        } else if row.s3 == "ja-JP" {
            if use_native_zhtw {
                row.s1 = "Japanese".to_string();
                row.s2 = "日本語".to_string();
            } else {
                row.s1 = "Traditional Chinese".to_string();
                row.s2 = if mode == "zh_cn_full" {
                    "简体中文".to_string()
                } else {
                    "繁體中文".to_string()
                };
            }
            found_jajp = true;
        }
    }
    if !found_zhtw || !found_jajp {
        return Err(format!(
            "languages.dat missing expected rows (zh-TW={}, ja-JP={})",
            found_zhtw, found_jajp
        ));
    }
    // Hard invariant: every row's s1 (folder key), s2 (UI dropdown label), and s3 (bcp47) MUST be unique!
    let mut seen_s1 = HashSet::new();
    let mut seen_s2 = HashSet::new();
    let mut seen_s3 = HashSet::new();
    for row in &rows {
        if !seen_s1.insert(row.s1.as_str()) {
            return Err(format!("languages.dat duplicate s1 after patch: {}", row.s1));
        }
        if !seen_s2.insert(row.s2.as_str()) {
            return Err(format!("languages.dat duplicate s2 after patch: {}", row.s2));
        }
        if !seen_s3.insert(row.s3.as_str()) {
            return Err(format!("languages.dat duplicate s3 after patch: {}", row.s3));
        }
    }

    let write_u16z = |out: &mut Vec<u8>, s: &str| {
        for u in s.encode_utf16() {
            out.extend_from_slice(&u.to_le_bytes());
        }
        out.extend_from_slice(&0u16.to_le_bytes());
    };

    let mut out = Vec::with_capacity(raw.len() + 32);
    out.extend_from_slice(&(rows.len() as u32).to_le_bytes());
    for row in &rows {
        out.extend_from_slice(&row.row_id.to_le_bytes());
        write_u16z(&mut out, &row.s1);
        write_u16z(&mut out, &row.s2);
        write_u16z(&mut out, &row.s3);
        write_u16z(&mut out, &row.s4);
        out.extend_from_slice(&row.trailer);
    }
    out.extend_from_slice(remainder);
    Ok(out)
}

/// 2) Swap flag icons in `art/uiimages1.txt` (UTF-16LE no-BOM preserved)
/// - `native_zhtw` + `zh_cn_full`: swap `zhTW` <-> `zhCN` (leaves `jaJP` untouched!)
/// - `native_zhtw` + `zh_tw_official`: no swap needed
/// - `ja_jp`: swap `jaJP` <-> `zhCN`/`zhTW`
fn patch_uiimages1_txt(raw: &[u8], mode: &str, slot: &str) -> Result<(Vec<u8>, usize), String> {
    let use_native_zhtw = slot != "ja_jp";
    if use_native_zhtw && mode != "zh_cn_full" {
        return Ok((raw.to_vec(), 0));
    }
    let (text, enc) = detect_and_decode_text(raw)?;
    let src_flag = if use_native_zhtw { "zhTW" } else { "jaJP" };
    let target_flag = if mode == "zh_cn_full" { "zhCN" } else { "zhTW" };

    let p4k_src = format!("\"Art/2DArt/UIImages/Common/FlagIcons/4K/{}\" ", src_flag);
    let p4k_dst = format!("\"Art/2DArt/UIImages/Common/FlagIcons/4K/{}\" ", target_flag);
    let p1k_src = format!("\"Art/2DArt/UIImages/Common/FlagIcons/{}\" ", src_flag);
    let p1k_dst = format!("\"Art/2DArt/UIImages/Common/FlagIcons/{}\" ", target_flag);

    let dds4k_src = format!("/4K/{}.dds\"", src_flag);
    let dds4k_dst = format!("/4K/{}.dds\"", target_flag);
    let dds1k_src = format!("/FlagIcons/{}.dds\"", src_flag);
    let dds1k_dst = format!("/FlagIcons/{}.dds\"", target_flag);

    let mut swaps = 0usize;
    let mut out = String::with_capacity(text.len() + 64);
    let mut first = true;
    for seg in text.split('\n') {
        if !first {
            out.push('\n');
        }
        first = false;
        if seg.starts_with(&p4k_src) && seg.contains(&dds4k_src) {
            out.push_str(&seg.replacen(&dds4k_src, &dds4k_dst, 1));
            swaps += 1;
        } else if seg.starts_with(&p4k_dst) && seg.contains(&dds4k_dst) {
            out.push_str(&seg.replacen(&dds4k_dst, &dds4k_src, 1));
            swaps += 1;
        } else if seg.starts_with(&p1k_src) && seg.contains(&dds1k_src) {
            out.push_str(&seg.replacen(&dds1k_src, &dds1k_dst, 1));
            swaps += 1;
        } else if seg.starts_with(&p1k_dst) && seg.contains(&dds1k_dst) {
            out.push_str(&seg.replacen(&dds1k_dst, &dds1k_src, 1));
            swaps += 1;
        } else {
            out.push_str(seg);
        }
    }
    if swaps == 0 {
        if text.contains(&dds4k_dst) || text.contains(&dds1k_dst) {
            return Ok((raw.to_vec(), 0));
        }
        return Err("art/uiimages1.txt: no FlagIcons lines matched for swap".into());
    }
    Ok((encode_text_with_encoding(&out, enc), swaps))
}

/// 3) Font preset patcher for `metadata/ui/uisettings.traditional chinese.xml` (idempotent against third-party XML edits!)
fn patch_uisettings_tc_xml(raw: &[u8], font: &str) -> Result<Vec<u8>, String> {
    let (text, enc) = detect_and_decode_text(raw)?;
    let eol = if text.contains("\r\n") { "\r\n" } else { "\n" };

    let insert_lines: Vec<(&str, &str)> = match font {
        "cn_serif" => vec![
            ("id=\"FZFWD\"", "\t<InstalledFont id=\"FZFWD\" typeface=\"FZFWZhuZiAOldMinchoD_POE2 D\" quality=\"ClearTypeNatural\" value=\"Art/2DArt/Fonts/FZFWZhuZiAOldMincho-D.ttf\"/>"),
            ("id=\"FZFWE\"", "\t<InstalledFont id=\"FZFWE\" typeface=\"FZFWZhuZiAOldMinchoE_POE2 E\" quality=\"ClearTypeNatural\" value=\"Art/2DArt/Fonts/FZFWZhuZiAOldMincho-E.ttf\"/>"),
            ("id=\"SYHT\"", "\t<InstalledFont id=\"SYHT\" typeface=\"Noto Sans SC\" value=\"Art/2DArt/Fonts/NotoSansSC-Regular.ttf\"/>"),
            ("id=\"SYHTB\"", "\t<InstalledFont id=\"SYHTB\" typeface=\"Noto Sans SC SemiBold\" value=\"Art/2DArt/Fonts/NotoSansSC-SemiBold.ttf\"/>"),
            ("id=\"CJK\"", "\t<FallbackFont id=\"CJK\" ranges=\"CJK\" fonts=\"FZFWZhuZiAOldMinchoD_POE2 D,FZFWZhuZiAOldMinchoE_POE2 E,Noto Sans SC,Noto Sans CJK TC,Fontin Smallcaps,Microsoft YaHei,Simsun,PMinglu,Gulim,MS UI Gothic\"/>"),
        ],
        "noto_sc" => vec![
            ("id=\"SYHT\"", "\t<InstalledFont id=\"SYHT\" typeface=\"Noto Sans SC\" value=\"Art/2DArt/Fonts/NotoSansSC-Regular.ttf\"/>"),
            ("id=\"SYHTB\"", "\t<InstalledFont id=\"SYHTB\" typeface=\"Noto Sans SC SemiBold\" value=\"Art/2DArt/Fonts/NotoSansSC-SemiBold.ttf\"/>"),
            ("id=\"CJK\"", "\t<FallbackFont id=\"CJK\" ranges=\"CJK\" fonts=\"Noto Sans SC,Noto Sans SC SemiBold,Noto Sans CJK TC,Fontin Smallcaps,Microsoft YaHei,Simsun,PMinglu,Gulim,MS UI Gothic\"/>"),
        ],
        _ => return Ok(raw.to_vec()),
    };

    let mut out_lines: Vec<String> = Vec::new();
    let mut inserted = false;
    for raw_line in text.split('\n') {
        let line = raw_line.strip_suffix('\r').unwrap_or(raw_line);
        // Strip any pre-existing injected node with the same id so re-patching / third-party XML never duplicates nodes!
        if insert_lines.iter().any(|(id_tok, _)| line.contains(id_tok)) {
            continue;
        }
        let mut modified = line.to_string();
        if modified.contains("typeface=\"Noto Sans CJK TC\"") {
            let replacement = match font {
                "cn_serif" => {
                    if modified.contains("weight=\"700\"")
                        || modified.contains("id=\"Large\"")
                        || modified.contains("id=\"LargeNormal\"")
                        || modified.contains("id=\"LargeSC\"")
                        || modified.contains("id=\"LargeNormalSC\"")
                        || modified.contains("id=\"Title\"")
                    {
                        "typeface=\"FZFWZhuZiAOldMinchoE_POE2 E\""
                    } else {
                        "typeface=\"FZFWZhuZiAOldMinchoD_POE2 D\""
                    }
                }
                "noto_sc" => {
                    if modified.contains("weight=\"700\"") || modified.contains("id=\"Title\"") {
                        "typeface=\"Noto Sans SC SemiBold\""
                    } else {
                        "typeface=\"Noto Sans SC\""
                    }
                }
                _ => "typeface=\"Noto Sans CJK TC\"",
            };
            modified = modified.replace("typeface=\"Noto Sans CJK TC\"", replacement);
        }
        out_lines.push(modified);
        if !inserted && line.contains("<Props id=\"PathOfExile\"") {
            for (_, ins) in &insert_lines {
                out_lines.push((*ins).to_string());
            }
            inserted = true;
        }
    }
    if !inserted {
        return Err("uisettings.traditional chinese.xml missing <Props id=\"PathOfExile\">".into());
    }
    let joined = out_lines.join(eol);
    Ok(encode_text_with_encoding(&joined, enc))
}

/// 3b) Console / Gamepad / Steam Deck font preset patcher for `metadata/ui/uisettings.console.xml`
/// Replaces `Fontin` / `Fontin Smallcaps` / `Noto Sans CJK TC` overrides and injects CJK InstalledFont +
/// FallbackFont definitions so controller & Steam Deck UI never renders missing-glyph boxes.
fn patch_uisettings_console_xml(raw: &[u8], font: &str) -> Result<Vec<u8>, String> {
    let (text, enc) = detect_and_decode_text(raw)?;
    let eol = if text.contains("\r\n") { "\r\n" } else { "\n" };

    let insert_lines: Vec<(&str, &str)> = match font {
        "cn_serif" => vec![
            ("id=\"FZFWD\"", "\t<InstalledFont id=\"FZFWD\" typeface=\"FZFWZhuZiAOldMinchoD_POE2 D\" quality=\"ClearTypeNatural\" value=\"Art/2DArt/Fonts/FZFWZhuZiAOldMincho-D.ttf\"/>"),
            ("id=\"FZFWE\"", "\t<InstalledFont id=\"FZFWE\" typeface=\"FZFWZhuZiAOldMinchoE_POE2 E\" quality=\"ClearTypeNatural\" value=\"Art/2DArt/Fonts/FZFWZhuZiAOldMincho-E.ttf\"/>"),
            ("id=\"SYHT\"", "\t<InstalledFont id=\"SYHT\" typeface=\"Noto Sans SC\" value=\"Art/2DArt/Fonts/NotoSansSC-Regular.ttf\"/>"),
            ("id=\"SYHTB\"", "\t<InstalledFont id=\"SYHTB\" typeface=\"Noto Sans SC SemiBold\" value=\"Art/2DArt/Fonts/NotoSansSC-SemiBold.ttf\"/>"),
            ("id=\"CJK\"", "\t<FallbackFont id=\"CJK\" ranges=\"CJK\" fonts=\"FZFWZhuZiAOldMinchoD_POE2 D,FZFWZhuZiAOldMinchoE_POE2 E,Noto Sans SC,Noto Sans CJK TC,Fontin Smallcaps,Microsoft YaHei,Simsun,PMinglu,Gulim,MS UI Gothic\"/>"),
        ],
        "noto_sc" => vec![
            ("id=\"SYHT\"", "\t<InstalledFont id=\"SYHT\" typeface=\"Noto Sans SC\" value=\"Art/2DArt/Fonts/NotoSansSC-Regular.ttf\"/>"),
            ("id=\"SYHTB\"", "\t<InstalledFont id=\"SYHTB\" typeface=\"Noto Sans SC SemiBold\" value=\"Art/2DArt/Fonts/NotoSansSC-SemiBold.ttf\"/>"),
            ("id=\"CJK\"", "\t<FallbackFont id=\"CJK\" ranges=\"CJK\" fonts=\"Noto Sans SC,Noto Sans SC SemiBold,Noto Sans CJK TC,Fontin Smallcaps,Microsoft YaHei,Simsun,PMinglu,Gulim,MS UI Gothic\"/>"),
        ],
        "vanilla_tc" => vec![
            ("id=\"CJK\"", "\t<FallbackFont id=\"CJK\" ranges=\"CJK\" fonts=\"Noto Sans CJK TC,Fontin Smallcaps,Microsoft YaHei,Simsun,PMinglu,Gulim,MS UI Gothic\"/>"),
        ],
        _ => return Ok(raw.to_vec()),
    };

    let mut out_lines: Vec<String> = Vec::new();
    let mut inserted = false;
    for raw_line in text.split('\n') {
        let line = raw_line.strip_suffix('\r').unwrap_or(raw_line);
        if insert_lines.iter().any(|(id_tok, _)| line.contains(id_tok)) {
            continue;
        }
        let mut modified = line.to_string();
        let is_font_tag = modified.contains("<Font ");
        if is_font_tag
            && (modified.contains("typeface=\"Noto Sans CJK TC\"")
                || modified.contains("typeface=\"Fontin Smallcaps\"")
                || modified.contains("typeface=\"Fontin\""))
        {
            let replacement = match font {
                "cn_serif" => {
                    if modified.contains("weight=\"700\"")
                        || modified.contains("id=\"Large\"")
                        || modified.contains("id=\"LargeNormal\"")
                        || modified.contains("id=\"LargeSC\"")
                        || modified.contains("id=\"LargeNormalSC\"")
                        || modified.contains("id=\"Title\"")
                    {
                        "typeface=\"FZFWZhuZiAOldMinchoE_POE2 E\""
                    } else {
                        "typeface=\"FZFWZhuZiAOldMinchoD_POE2 D\""
                    }
                }
                "noto_sc" => {
                    if modified.contains("weight=\"700\"") || modified.contains("id=\"Title\"") {
                        "typeface=\"Noto Sans SC SemiBold\""
                    } else {
                        "typeface=\"Noto Sans SC\""
                    }
                }
                "vanilla_tc" => "typeface=\"Noto Sans CJK TC\"",
                _ => "typeface=\"Noto Sans CJK TC\"",
            };
            modified = modified
                .replace("typeface=\"Noto Sans CJK TC\"", replacement)
                .replace("typeface=\"Fontin Smallcaps\"", replacement)
                .replace("typeface=\"Fontin\"", replacement);
        }
        out_lines.push(modified);
        if !inserted && line.contains("<Props id=\"PathOfExile\"") {
            for (_, ins) in &insert_lines {
                out_lines.push((*ins).to_string());
            }
            inserted = true;
        }
    }
    if !inserted {
        return Err("uisettings.console.xml missing <Props id=\"PathOfExile\">".into());
    }
    let joined = out_lines.join(eol);
    Ok(encode_text_with_encoding(&joined, enc))
}

/// 4) `.csd` stat description transformer:
///    - Both SC & TC -> copy SC body into TC section
///    - TC without SC -> convert TC quoted strings via Glossary
///    - SC without TC -> append TC section copied from SC right after SC
#[derive(Debug, Default)]
struct CsdPatchStats {
    copied_sc: usize,
    converted_tc: usize,
    appended_tc: usize,
}

fn parse_lang_header_name(trimmed: &str) -> Option<&str> {
    let rest = trimmed.strip_prefix("lang \"")?;
    let end = rest.find('"')?;
    Some(&rest[..end])
}

fn trim_trailing_blank_lines<'a>(lines: &'a [String]) -> &'a [String] {
    let mut end = lines.len();
    while end > 0 && lines[end - 1].trim().is_empty() {
        end -= 1;
    }
    &lines[..end]
}

fn section_has_cjk(body: &[String]) -> bool {
    body.iter().any(|l| has_cjk(l))
}

fn extract_csd_stat_key(prefix_lines: &[String]) -> Option<String> {
    let line = prefix_lines
        .iter()
        .skip(1)
        .map(|l| l.trim())
        .find(|l| !l.is_empty())?;
    let mut it = line.split_whitespace();
    let cnt = it.next()?.parse::<usize>().ok()?;
    let ids: Vec<&str> = it.collect();
    if cnt > 0 && ids.len() == cnt {
        Some(ids.join(" "))
    } else {
        None
    }
}

fn patch_csd_for_zh_cn(
    raw: &[u8],
    glossary: &Glossary,
) -> Result<(Option<Vec<u8>>, CsdPatchStats), String> {
    patch_csd_for_zh_cn_for_path("", raw, glossary)
}

fn patch_csd_for_zh_cn_for_path(
    vpath_lower: &str,
    raw: &[u8],
    glossary: &Glossary,
) -> Result<(Option<Vec<u8>>, CsdPatchStats), String> {
    let (text, enc) = detect_and_decode_text(raw)?;
    let eol = if text.contains("\r\n") { "\r\n" } else { "\n" };
    let lines: Vec<&str> = text
        .split('\n')
        .map(|l| l.strip_suffix('\r').unwrap_or(l))
        .collect();

    let is_block_boundary = |trimmed: &str| -> bool {
        trimmed == "description"
            || trimmed.starts_with("description ")
            || trimmed.starts_with("no_description")
            || trimmed.starts_with("include ")
            || trimmed == "no_identifiers"
    };

    let mut out_lines: Vec<String> = Vec::with_capacity(lines.len() + 64);
    let mut stats = CsdPatchStats::default();
    let mut any_changed = false;
    let mut i = 0usize;
    let n = lines.len();

    while i < n {
        let trimmed = lines[i].trim();
        if trimmed == "description" || trimmed.starts_with("description ") {
            let block_start = i;
            i += 1;
            while i < n && !is_block_boundary(lines[i].trim()) {
                i += 1;
            }
            let block_end = i;

            // Separate trailing blank lines of the block so copying SC never duplicates inter-block blanks
            let mut content_end = block_end;
            while content_end > block_start && lines[content_end - 1].trim().is_empty() {
                content_end -= 1;
            }

            struct LangSec {
                lang: String,
                header_line: String,
                body: Vec<String>,
            }

            let mut prefix_lines: Vec<String> = Vec::new();
            let mut sections: Vec<LangSec> = Vec::new();
            let mut cur_sec: Option<LangSec> = None;

            for &ln in &lines[block_start..content_end] {
                let t = ln.trim();
                if let Some(lang_name) = parse_lang_header_name(t) {
                    if let Some(sec) = cur_sec.take() {
                        sections.push(sec);
                    }
                    cur_sec = Some(LangSec {
                        lang: lang_name.to_string(),
                        header_line: ln.to_string(),
                        body: Vec::new(),
                    });
                } else if let Some(ref mut sec) = cur_sec {
                    sec.body.push(ln.to_string());
                } else {
                    prefix_lines.push(ln.to_string());
                }
            }
            if let Some(sec) = cur_sec.take() {
                sections.push(sec);
            }

            let stat_key = extract_csd_stat_key(&prefix_lines);
            let sc_override = stat_key
                .as_deref()
                .and_then(|sk| glossary.lookup_csd_sc_override(vpath_lower, sk));
            let tc_pos = sections.iter().position(|s| s.lang == "Traditional Chinese");
            let sc_pos = sections.iter().position(|s| s.lang == "Simplified Chinese");

            match (tc_pos, sc_pos) {
                (Some(ti), Some(si)) => {
                    let sc_trimmed = trim_trailing_blank_lines(&sections[si].body);
                    let tc_trailing_blanks = sections[ti].body.len()
                        - trim_trailing_blank_lines(&sections[ti].body).len();
                    let best_body: Option<Vec<String>> = if let Some(ov) = sc_override {
                        if ov.len() > sc_trimmed.len() || !section_has_cjk(sc_trimmed) {
                            Some(ov.to_vec())
                        } else {
                            Some(sc_trimmed.to_vec())
                        }
                    } else if section_has_cjk(sc_trimmed) || !section_has_cjk(&sections[ti].body) {
                        Some(sc_trimmed.to_vec())
                    } else {
                        // Guard: never overwrite valid CJK TC with an empty/English SC section!
                        None
                    };
                    if let Some(mut new_tc_body) = best_body {
                        for _ in 0..tc_trailing_blanks {
                            new_tc_body.push(String::new());
                        }
                        if sections[ti].body != new_tc_body {
                            sections[ti].body = new_tc_body;
                            any_changed = true;
                        }
                        stats.copied_sc += 1;
                    } else {
                        let mut block_changed = false;
                        for ln in &mut sections[ti].body {
                            let conv = glossary.convert_csd_line(ln);
                            if conv != *ln {
                                *ln = conv;
                                block_changed = true;
                            }
                        }
                        if block_changed {
                            any_changed = true;
                            stats.converted_tc += 1;
                        }
                    }
                }
                (Some(ti), None) => {
                    if let Some(ov) = sc_override {
                        let tc_trailing_blanks = sections[ti].body.len()
                            - trim_trailing_blank_lines(&sections[ti].body).len();
                        let mut new_tc_body = ov.to_vec();
                        for _ in 0..tc_trailing_blanks {
                            new_tc_body.push(String::new());
                        }
                        if sections[ti].body != new_tc_body {
                            sections[ti].body = new_tc_body;
                            any_changed = true;
                        }
                        stats.copied_sc += 1;
                    } else {
                        let mut block_changed = false;
                        for ln in &mut sections[ti].body {
                            let conv = glossary.convert_csd_line(ln);
                            if conv != *ln {
                                *ln = conv;
                                block_changed = true;
                            }
                        }
                        if block_changed {
                            any_changed = true;
                            stats.converted_tc += 1;
                        }
                    }
                }
                (None, Some(si)) => {
                    let indent_len = sections[si]
                        .header_line
                        .len()
                        - sections[si].header_line.trim_start().len();
                    let indent = &sections[si].header_line[..indent_len];
                    let tc_header = format!("{}lang \"Traditional Chinese\"", indent);
                    let sc_trimmed = trim_trailing_blank_lines(&sections[si].body);
                    let tc_body = match sc_override {
                        Some(ov) if ov.len() > sc_trimmed.len() || !section_has_cjk(sc_trimmed) => ov.to_vec(),
                        _ => sc_trimmed.to_vec(),
                    };
                    sections.insert(
                        si + 1,
                        LangSec {
                            lang: "Traditional Chinese".to_string(),
                            header_line: tc_header,
                            body: tc_body,
                        },
                    );
                    any_changed = true;
                    stats.appended_tc += 1;
                }
                (None, None) => {
                    if let Some(ov) = sc_override {
                        let indent = sections
                            .first()
                            .map(|s| {
                                let il = s.header_line.len() - s.header_line.trim_start().len();
                                &s.header_line[..il]
                            })
                            .unwrap_or("\t");
                        let tc_header = format!("{}lang \"Traditional Chinese\"", indent);
                        sections.push(LangSec {
                            lang: "Traditional Chinese".to_string(),
                            header_line: tc_header,
                            body: ov.to_vec(),
                        });
                        any_changed = true;
                        stats.appended_tc += 1;
                    }
                }
            }

            out_lines.extend(prefix_lines);
            for sec in sections {
                out_lines.push(sec.header_line);
                out_lines.extend(sec.body);
            }
            for &bl in &lines[content_end..block_end] {
                out_lines.push(bl.to_string());
            }
        } else {
            out_lines.push(lines[i].to_string());
            i += 1;
        }
    }

    if !any_changed {
        return Ok((None, stats));
    }
    let joined = out_lines.join(eol);
    Ok((Some(encode_text_with_encoding(&joined, enc)), stats))
}

/// 5) `.datc64` parser, zero-false-positive string/string[] column discovery, and pointer-append T2S
struct Datc64Table<'a> {
    row_count: usize,
    row_len: usize,
    fixed_rows: &'a [u8],
    var_data: &'a [u8],
}

impl<'a> Datc64Table<'a> {
    fn parse(raw: &'a [u8]) -> Result<Self, String> {
        if raw.len() < 12 {
            return Err(format!("datc64 too small: {} bytes", raw.len()));
        }
        let row_count = read_u32_le(raw, 0)? as usize;
        let magic = [0xBBu8; 8];
        let mut magic_pos: Option<usize> = None;
        let mut pos = 4usize;
        while pos + 8 <= raw.len() {
            if raw[pos..pos + 8] == magic {
                if row_count == 0 {
                    magic_pos = Some(pos);
                    break;
                } else if (pos - 4) % row_count == 0 {
                    let cand_rl = (pos - 4) / row_count;
                    if (1..=4096).contains(&cand_rl) {
                        magic_pos = Some(pos);
                        break;
                    }
                }
            }
            pos += 1;
        }
        let mpos = magic_pos.ok_or_else(|| "datc64 missing valid 0xBB*8 boundary".to_string())?;
        let row_len = if row_count == 0 {
            0
        } else {
            (mpos - 4) / row_count
        };
        Ok(Datc64Table {
            row_count,
            row_len,
            fixed_rows: &raw[4..mpos],
            var_data: &raw[mpos..],
        })
    }

    #[inline]
    fn read_u64_cell(&self, row: usize, col_off: usize) -> u64 {
        let base = row * self.row_len + col_off;
        u64::from_le_bytes(self.fixed_rows[base..base + 8].try_into().unwrap())
    }
}

#[inline]
fn is_dat_str_boundary(var: &[u8], off: u64) -> bool {
    if off == 8 {
        return var.len() >= 12;
    }
    if let Ok(o) = usize::try_from(off) {
        o >= 12
            && o.checked_add(4).map_or(false, |e| e <= var.len())
            && var[o - 4] == 0
            && var[o - 3] == 0
            && var[o - 2] == 0
            && var[o - 1] == 0
    } else {
        false
    }
}

/// Allowed UTF-16 code points inside genuine English `.datc64` localized text columns.
/// Rejects binary `foreignrow` / `u64` / `i32` array elements that accidentally fall inside
/// random Unicode blocks (Tibetan, Thai, Oriya, Coptic, IPA, Tifinagh, combining marks, etc.).
#[inline]
fn is_valid_en_dat_codepoint(u: u16) -> bool {
    matches!(
        u,
        0x0009
            | 0x000A
            | 0x000D
            | 0x0020..=0x007E
            | 0x00A0..=0x01FF
            | 0x2000..=0x206F
            | 0x2122
            | 0x2190..=0x2199
            | 0x2212
            | 0x25CF
            | 0xFF00..=0xFF5E
    )
}

/// Zero-allocation validator for PoE2 UTF-16LE double-null (`0x00 0x00 0x00 0x00`) strings in `.datc64` var_data.
/// Returns `Some((has_cjk, char_len))` iff valid.
#[inline]
fn validate_dat_utf16_str(var: &[u8], off: u64, check_en_chars: bool) -> Option<(bool, usize)> {
    let o = usize::try_from(off).ok()?;
    if o < 8 || o.checked_add(4).map_or(true, |e| e > var.len()) {
        return None;
    }
    let limit = var.len().min(o.saturating_add(16384));
    let mut cur = o;
    let mut cjk = false;
    let mut char_len = 0usize;
    while cur + 4 <= limit {
        if var[cur] == 0 && var[cur + 1] == 0 && var[cur + 2] == 0 && var[cur + 3] == 0 {
            return Some((cjk, char_len));
        }
        let u = u16::from_le_bytes([var[cur], var[cur + 1]]);
        if u == 0 {
            // Single 0x0000 without full 4-byte PoE2 double-null terminator -> not a valid .datc64 string
            return None;
        }
        if (0xD800..=0xDFFF).contains(&u) {
            return None;
        }
        if u < 0x20 && u != 0x09 && u != 0x0A && u != 0x0D {
            return None;
        }
        if check_en_chars && !is_valid_en_dat_codepoint(u) {
            return None;
        }
        if (0x4E00..=0x9FFF).contains(&u) {
            cjk = true;
        }
        char_len += 1;
        cur += 2;
    }
    None
}

fn read_dat_utf16_str(var: &[u8], off: u64) -> Option<String> {
    let o = usize::try_from(off).ok()?;
    if o < 8 || o.checked_add(4).map_or(true, |e| e > var.len()) {
        return None;
    }
    let limit = var.len().min(o.saturating_add(16384));
    let mut cur = o;
    let mut out = String::new();
    while cur + 4 <= limit {
        if var[cur] == 0 && var[cur + 1] == 0 && var[cur + 2] == 0 && var[cur + 3] == 0 {
            return Some(out);
        }
        let u = u16::from_le_bytes([var[cur], var[cur + 1]]);
        if u == 0 {
            return None;
        }
        if (0xD800..=0xDFFF).contains(&u) {
            return None;
        }
        if u < 0x20 && u != 0x09 && u != 0x0A && u != 0x0D {
            return None;
        }
        out.push(char::from_u32(u as u32)?);
        cur += 2;
    }
    None
}

fn discover_localized_dat_cols(
    tc: &Datc64Table<'_>,
    en_opt: Option<&Datc64Table<'_>>,
) -> (Vec<usize>, Vec<usize>) {
    if tc.row_count == 0 || tc.row_len < 8 {
        return (Vec::new(), Vec::new());
    }
    let en = en_opt.filter(|e| e.row_count == tc.row_count && e.row_len == tc.row_len);
    let rc = tc.row_count;
    let rl = tc.row_len;

    struct CandScalar {
        off: usize,
        tc_cjk_rows: usize,
        tc_en_diff_cjk: usize,
        ptrs_tc: Vec<u64>,
        cjk_flags: Vec<bool>,
        en_lens: Vec<usize>,
    }

    // 1) Pass 1: Collect candidate scalar `string` columns using strict 4-byte null termination + EN charset validation
    let mut cands: Vec<CandScalar> = Vec::new();
    let mut off = 0usize;
    while off + 8 <= rl {
        let mut ok = true;
        let mut tc_cjk_rows = 0usize;
        let mut tc_en_diff_cjk = 0usize;
        let mut tc_boundary_hits = 0usize;
        let mut en_boundary_hits = 0usize;
        let mut ptrs_tc = Vec::with_capacity(rc);
        let mut cjk_flags = Vec::with_capacity(rc);
        let mut en_lens = Vec::with_capacity(rc);

        for r in 0..rc {
            let ut = tc.read_u64_cell(r, off);
            let Some((tc_cjk, tc_len)) = validate_dat_utf16_str(tc.var_data, ut, false) else {
                ok = false;
                break;
            };
            let tb = is_dat_str_boundary(tc.var_data, ut);
            let mut elen = tc_len;
            if let Some(et) = en {
                let ue = et.read_u64_cell(r, off);
                let Some((en_cjk, e_len)) = validate_dat_utf16_str(et.var_data, ue, true) else {
                    ok = false;
                    break;
                };
                elen = e_len;
                if is_dat_str_boundary(et.var_data, ue) {
                    en_boundary_hits += 1;
                }
                if tc_cjk && !en_cjk {
                    tc_en_diff_cjk += 1;
                }
            } else if !tb {
                ok = false;
                break;
            }
            if tb {
                tc_boundary_hits += 1;
            }
            if tc_cjk {
                tc_cjk_rows += 1;
            }
            ptrs_tc.push(ut);
            cjk_flags.push(tc_cjk);
            en_lens.push(elen);
        }

        if ok {
            let boundary_ok = if en.is_some() {
                tc_boundary_hits * 100 >= rc * 95 && en_boundary_hits * 100 >= rc * 95
            } else {
                tc_boundary_hits == rc
            };
            if boundary_ok {
                cands.push(CandScalar {
                    off,
                    tc_cjk_rows,
                    tc_en_diff_cjk,
                    ptrs_tc,
                    cjk_flags,
                    en_lens,
                });
                off += 8;
                continue;
            }
        }
        off += 1;
    }

    // 1b) Pass 2: Filter out empty/mixed `(u64 count, u64 ptr)` array pointer halves!
    // In PoE2 .datc64, an empty array `(count=0, ptr=var_cursor)` stores the current var_data cursor
    // (either 8 or the exact offset of the next real string column in row r or row r+1).
    let mut col_ptr_sets: Vec<(usize, HashSet<u64>)> = Vec::with_capacity(cands.len());
    for c in &cands {
        let s: HashSet<u64> = c.ptrs_tc.iter().copied().collect();
        col_ptr_sets.push((c.off, s));
    }

    let mut all_scalar_cols: Vec<usize> = Vec::new();
    let mut loc_scalar_cols: Vec<usize> = Vec::new();

    for c in &cands {
        let mut is_array_ptr_half = false;
        if c.off >= 8 {
            let mut all_prev_zero = true;
            let mut all_small_eq = true;
            for r in 0..rc {
                let ct_t = tc.read_u64_cell(r, c.off - 8);
                if ct_t != 0 {
                    all_prev_zero = false;
                }
                if ct_t > 512 {
                    all_small_eq = false;
                }
                if let Some(et) = en {
                    let ct_e = et.read_u64_cell(r, c.off - 8);
                    if ct_e != ct_t {
                        all_prev_zero = false;
                        all_small_eq = false;
                    }
                }
            }
            if all_prev_zero {
                let mut other_ptrs: HashSet<u64> = HashSet::new();
                for (o2, pset) in &col_ptr_sets {
                    if *o2 != c.off {
                        other_ptrs.extend(pset.iter().copied());
                    }
                }
                let shared_hits = c
                    .ptrs_tc
                    .iter()
                    .filter(|&&p| p == 8 || other_ptrs.contains(&p))
                    .count();
                if shared_hits * 100 >= rc * 80 || (rc > 1 && c.ptrs_tc.iter().all(|&p| p == 8)) {
                    is_array_ptr_half = true;
                }
            } else if all_small_eq {
                let mut other_ptrs: HashSet<u64> = HashSet::new();
                for (o2, pset) in &col_ptr_sets {
                    if *o2 != c.off {
                        other_ptrs.extend(pset.iter().copied());
                    }
                }
                let mut z_total = 0usize;
                let mut z_shared = 0usize;
                let mut nz_total = 0usize;
                let mut nz_cjk = 0usize;
                let mut nz_short_id = 0usize;
                for r in 0..rc {
                    let ct_t = tc.read_u64_cell(r, c.off - 8);
                    if ct_t == 0 {
                        z_total += 1;
                        let p = c.ptrs_tc[r];
                        if p == 8 || other_ptrs.contains(&p) {
                            z_shared += 1;
                        }
                    } else {
                        nz_total += 1;
                        if c.cjk_flags[r] {
                            nz_cjk += 1;
                        }
                        if c.en_lens[r] <= 1 {
                            nz_short_id += 1;
                        }
                    }
                }
                if z_total > 0 && z_shared == z_total && nz_total > 0 && (nz_cjk == 0 || nz_short_id == nz_total) {
                    is_array_ptr_half = true;
                }
            }
        }
        if is_array_ptr_half {
            continue;
        }
        all_scalar_cols.push(c.off);
        let en_ok = en.is_none() || c.tc_en_diff_cjk >= 1;
        if c.tc_cjk_rows >= 1 && en_ok {
            loc_scalar_cols.push(c.off);
        }
    }

    // Build byte occupancy mask of discovered scalar columns
    let mut scalar_mask = vec![false; rl];
    for &so in &all_scalar_cols {
        for k in 0..8 {
            scalar_mask[so + k] = true;
        }
    }

    // 2) Discover localized array `string[]` columns (`u64 count, u64 offset`)
    let mut loc_array_cols: Vec<usize> = Vec::new();
    if rl >= 16 {
        let mut off = 0usize;
        while off + 16 <= rl {
            if scalar_mask[off..off + 16].iter().any(|&used| used) {
                off += 1;
                continue;
            }
            let mut ok = true;
            let mut nonzero_rows = 0usize;
            let mut elem_total = 0usize;
            let mut elem_eq_ptr = 0usize;
            let mut tc_cjk_elems = 0usize;
            let mut tc_cjk_en_noncjk = 0usize;

            for r in 0..rc {
                let ct = tc.read_u64_cell(r, off);
                let pt = tc.read_u64_cell(r, off + 8);
                if ct > 512 {
                    ok = false;
                    break;
                }
                let en_pair = if let Some(et) = en {
                    let ce = et.read_u64_cell(r, off);
                    let pe = et.read_u64_cell(r, off + 8);
                    if ce != ct {
                        ok = false;
                        break;
                    }
                    Some((ce, pe))
                } else {
                    None
                };

                if ct > 0 {
                    nonzero_rows += 1;
                    let cnt = ct as usize;
                    let Ok(pt_u) = usize::try_from(pt) else {
                        ok = false;
                        break;
                    };
                    if pt_u < 8
                        || pt_u
                            .checked_add(cnt * 8)
                            .map_or(true, |e| e > tc.var_data.len())
                    {
                        ok = false;
                        break;
                    }
                    let pe_u = if let Some((_, pe)) = en_pair {
                        let Ok(p) = usize::try_from(pe) else {
                            ok = false;
                            break;
                        };
                        if p < 8
                            || p.checked_add(cnt * 8)
                                .map_or(true, |e| e > en.unwrap().var_data.len())
                        {
                            ok = false;
                            break;
                        }
                        Some(p)
                    } else {
                        None
                    };

                    for i in 0..cnt {
                        let ut = u64::from_le_bytes(
                            tc.var_data[pt_u + i * 8..pt_u + i * 8 + 8].try_into().unwrap(),
                        );
                        if ut % 2 != 0 || !is_dat_str_boundary(tc.var_data, ut) {
                            ok = false;
                            break;
                        }
                        let Some((tc_cjk, _)) = validate_dat_utf16_str(tc.var_data, ut, false) else {
                            ok = false;
                            break;
                        };
                        if let (Some(et), Some(pu)) = (en, pe_u) {
                            let ue = u64::from_le_bytes(
                                et.var_data[pu + i * 8..pu + i * 8 + 8].try_into().unwrap(),
                            );
                            if ue % 2 != 0 || !is_dat_str_boundary(et.var_data, ue) {
                                ok = false;
                                break;
                            }
                            let Some((en_cjk, _)) = validate_dat_utf16_str(et.var_data, ue, true) else {
                                ok = false;
                                break;
                            };
                            if ue == ut {
                                elem_eq_ptr += 1;
                            }
                            if tc_cjk && !en_cjk {
                                tc_cjk_en_noncjk += 1;
                            }
                        }
                        elem_total += 1;
                        if tc_cjk {
                            tc_cjk_elems += 1;
                        }
                    }
                    if !ok {
                        break;
                    }
                }
            }

            let is_valid_loc_array = ok
                && nonzero_rows > 0
                && tc_cjk_elems >= 1
                && match en {
                    Some(et) => {
                        tc_cjk_en_noncjk >= 1
                            && !(et.var_data != tc.var_data && elem_eq_ptr == elem_total)
                    }
                    None => true,
                };

            if is_valid_loc_array {
                loc_array_cols.push(off);
                off += 16;
            } else {
                off += 1;
            }
        }
    }

    (loc_scalar_cols, loc_array_cols)
}

#[derive(Debug, Default)]
struct DatPatchStats {
    cells_converted: usize,
    cells_exact_en: usize,
    scalar_cols: usize,
    array_cols: usize,
}

fn append_dat_utf16_str(
    var_data: &mut Vec<u8>,
    cache: &mut HashMap<String, u64>,
    s: &str,
) -> u64 {
    if let Some(&off) = cache.get(s) {
        return off;
    }
    if var_data.len() % 2 != 0 {
        var_data.push(0);
    }
    // Guarantee native PoE2 4-byte double-null (`0x00 0x00 0x00 0x00`) boundary before every appended string
    let n = var_data.len();
    if n >= 4 && var_data[n - 4..n] != [0u8, 0u8, 0u8, 0u8] {
        var_data.extend_from_slice(&[0u8, 0u8, 0u8, 0u8]);
    }
    let off = var_data.len() as u64;
    for u in s.encode_utf16() {
        var_data.extend_from_slice(&u.to_le_bytes());
    }
    // Native PoE2 .datc64 STRING_TERMINATOR = 4 zero bytes (`0x00 0x00 0x00 0x00`)!
    var_data.extend_from_slice(&[0u8, 0u8, 0u8, 0u8]);
    cache.insert(s.to_string(), off);
    off
}

fn convert_dat_cell(
    en_str: Option<&str>,
    tc_str: &str,
    exact_map: Option<&HashMap<String, String>>,
    require_tc_cjk_for_exact: bool,
    allow_rich_exact: bool,
    glossary: &Glossary,
) -> (String, bool) {
    if let (Some(emap), Some(es)) = (exact_map, en_str) {
        let trimmed = es.trim();
        let untranslated_en = !has_cjk(tc_str)
            && tc_str.trim().eq_ignore_ascii_case(trimmed)
            && !trimmed.contains('_')
            && trimmed.len() >= 4;
        let tc_qualifies = if require_tc_cjk_for_exact {
            has_cjk(tc_str) || untranslated_en
        } else {
            has_cjk(tc_str) || tc_str != es || untranslated_en
        };
        if !trimmed.is_empty()
            && (allow_rich_exact || (!trimmed.contains('\n') && !trimmed.contains("{0}")))
            && tc_qualifies
        {
            let key = trimmed.to_ascii_lowercase();
            if let Some(cn) = emap.get(&key) {
                return (cn.clone(), true);
            }
        }
    }
    (glossary.convert_markup_safe(tc_str), false)
}

fn patch_datc64_for_zh_cn(
    fname_lower: &str,
    tc_raw: &[u8],
    en_raw_opt: Option<&[u8]>,
    glossary: &Glossary,
) -> Result<(Option<Vec<u8>>, DatPatchStats), String> {
    let tc = Datc64Table::parse(tc_raw)?;
    if tc.row_count == 0 || tc.row_len < 8 {
        return Ok((None, DatPatchStats::default()));
    }
    let en_parsed = en_raw_opt.and_then(|b| Datc64Table::parse(b).ok());
    let en_ref = en_parsed
        .as_ref()
        .filter(|e| e.row_count == tc.row_count && e.row_len == tc.row_len);

    let (loc_scalars, loc_arrays) = discover_localized_dat_cols(&tc, en_ref);
    if loc_scalars.is_empty() && loc_arrays.is_empty() {
        return Ok((None, DatPatchStats::default()));
    }

    let (exact_map, require_tc_cjk_for_exact, allow_rich_exact): (Option<&HashMap<String, String>>, bool, bool) =
        match fname_lower {
            "baseitemtypes.datc64" => (Some(&glossary.exact_en_basetypes), false, false),
            "itemclasses.datc64" => (Some(&glossary.exact_en_classes), false, false),
            "words.datc64" => (Some(&glossary.exact_en_words), true, false),
            "passiveskills.datc64" => (Some(&glossary.exact_en_passives), false, false),
            "mods.datc64" => (Some(&glossary.exact_en_mods), true, false),
            "keywordpopups.datc64" => (Some(&glossary.exact_en_keywords), false, true),
            "clientstrings.datc64" => (Some(&glossary.exact_en_clientstrings), false, true),
            _ => (None, false, false),
        };

    let mut new_fixed = tc.fixed_rows.to_vec();
    let mut new_var = tc.var_data.to_vec();
    let mut str_cache: HashMap<String, u64> = HashMap::new();
    let mut stats = DatPatchStats {
        cells_converted: 0,
        cells_exact_en: 0,
        scalar_cols: loc_scalars.len(),
        array_cols: loc_arrays.len(),
    };

    // Convert scalar localized string columns
    for &col_off in &loc_scalars {
        for r in 0..tc.row_count {
            let ut = tc.read_u64_cell(r, col_off);
            let Some(tc_str) = read_dat_utf16_str(tc.var_data, ut) else {
                continue;
            };
            if tc_str.is_empty() {
                continue;
            }
            let en_str = en_ref.and_then(|et| read_dat_utf16_str(et.var_data, et.read_u64_cell(r, col_off)));
            let (converted, used_exact) = convert_dat_cell(
                en_str.as_deref(),
                &tc_str,
                exact_map,
                require_tc_cjk_for_exact,
                allow_rich_exact,
                glossary,
            );
            if converted != tc_str {
                let new_ptr = append_dat_utf16_str(&mut new_var, &mut str_cache, &converted);
                let dst = r * tc.row_len + col_off;
                new_fixed[dst..dst + 8].copy_from_slice(&new_ptr.to_le_bytes());
                stats.cells_converted += 1;
                if used_exact {
                    stats.cells_exact_en += 1;
                }
            }
        }
    }

    // Convert array localized string[] columns (fresh pointer arrays prevent aliasing!)
    for &col_off in &loc_arrays {
        for r in 0..tc.row_count {
            let ct = tc.read_u64_cell(r, col_off) as usize;
            if ct == 0 {
                continue;
            }
            let pt = tc.read_u64_cell(r, col_off + 8) as usize;
            let pe_opt = en_ref.map(|et| et.read_u64_cell(r, col_off + 8) as usize);

            let mut new_ptrs: Vec<u64> = Vec::with_capacity(ct);
            let mut row_changed = false;
            let mut row_exact = 0usize;
            let mut row_conv = 0usize;

            for i in 0..ct {
                let ut = u64::from_le_bytes(tc.var_data[pt + i * 8..pt + i * 8 + 8].try_into().unwrap());
                let Some(tc_str) = read_dat_utf16_str(tc.var_data, ut) else {
                    new_ptrs.push(ut);
                    continue;
                };
                if tc_str.is_empty() {
                    new_ptrs.push(ut);
                    continue;
                }
                let en_str = match (en_ref, pe_opt) {
                    (Some(et), Some(pe)) => {
                        let ue = u64::from_le_bytes(
                            et.var_data[pe + i * 8..pe + i * 8 + 8].try_into().unwrap(),
                        );
                        read_dat_utf16_str(et.var_data, ue)
                    }
                    _ => None,
                };
                let (converted, used_exact) = convert_dat_cell(
                    en_str.as_deref(),
                    &tc_str,
                    exact_map,
                    require_tc_cjk_for_exact,
                    allow_rich_exact,
                    glossary,
                );
                if converted != tc_str {
                    let np = append_dat_utf16_str(&mut new_var, &mut str_cache, &converted);
                    new_ptrs.push(np);
                    row_changed = true;
                    row_conv += 1;
                    if used_exact {
                        row_exact += 1;
                    }
                } else {
                    new_ptrs.push(ut);
                }
            }

            if row_changed {
                while new_var.len() % 8 != 0 {
                    new_var.push(0);
                }
                let new_arr_ptr = new_var.len() as u64;
                for p in new_ptrs {
                    new_var.extend_from_slice(&p.to_le_bytes());
                }
                let dst = r * tc.row_len + col_off + 8;
                new_fixed[dst..dst + 8].copy_from_slice(&new_arr_ptr.to_le_bytes());
                stats.cells_converted += row_conv;
                stats.cells_exact_en += row_exact;
            }
        }
    }

    if stats.cells_converted == 0 {
        return Ok((None, stats));
    }

    let mut out = Vec::with_capacity(4 + new_fixed.len() + new_var.len());
    out.extend_from_slice(&(tc.row_count as u32).to_le_bytes());
    out.extend_from_slice(&new_fixed);
    out.extend_from_slice(&new_var);
    Ok((Some(out), stats))
}

#[allow(clippy::too_many_arguments)]
fn cmd_apply_global_zh(
    game_dir: &Path,
    backup_dir: &Path,
    mode: &str,
    slot: &str,
    font: &str,
    glossary_path: Option<&Path>,
    dump_base_dir: Option<&Path>,
    clear_price: bool,
    skip_missing_bundles: bool,
    keep_en_item_names: bool,
    meta_args: &PatchMetaArgs,
) -> Result<serde_json::Value, String> {
    if mode != "zh_cn_full" && mode != "zh_tw_official" {
        return Err(format!("Unsupported --mode '{}'; expected zh_cn_full or zh_tw_official", mode));
    }
    if slot != "native_zhtw" && slot != "ja_jp" {
        return Err(format!("Unsupported --slot '{}'; expected native_zhtw or ja_jp", slot));
    }
    if font != "cn_serif" && font != "noto_sc" && font != "vanilla_tc" {
        return Err(format!("Unsupported --font '{}'; expected cn_serif, noto_sc, or vanilla_tc", font));
    }
    let glossary = if mode == "zh_cn_full" {
        let gp = glossary_path
            .ok_or_else(|| "Missing --glossary <path/to/poe2_t2s_glossary.json> for zh_cn_full mode".to_string())?;
        Some(Glossary::load(gp)?)
    } else {
        None
    };

    let client = detect_client(game_dir)?;
    let zh_bundle_name = match client {
        ClientKind::Bundles2(_) => ZH_BUNDLE_REL_BUNDLES2,
        ClientKind::Ggpk(_) => ZH_BUNDLE_REL_GGPK,
    };

    let cur_idx_bytes = read_current_index_bytes(&client)?;
    let cur_idx_sha = sha256_hex(&cur_idx_bytes);
    if !meta_args.expected_index_sha.is_empty()
        && !cur_idx_sha.eq_ignore_ascii_case(&meta_args.expected_index_sha)
    {
        return Err(format!(
            "[index_changed_after_extract] 检测到准备写入期间游戏索引已变化（{} -> {}），已安全中止，请重试。",
            &meta_args.expected_index_sha[..meta_args.expected_index_sha.len().min(12)],
            &cur_idx_sha[..cur_idx_sha.len().min(12)]
        ));
    }
    let existing_manifest_opt = load_manifest(backup_dir);
    if meta_args.conflict_mode == "overwrite" {
        let scan = scan_index_for_paths(cur_idx_bytes.clone(), &[])?;
        install::baseline(&client, backup_dir, &scan.bundles, &[])?;
    }
    let cur_is_patched = if let Some(ref m) = existing_manifest_opt {
        if !m.patched_index_sha256.is_empty() && m.patched_index_sha256 == cur_idx_sha {
            true
        } else {
            index_has_any_custom_bundle(&cur_idx_bytes)?
        }
    } else {
        index_has_any_custom_bundle(&cur_idx_bytes)?
    };

    fs::create_dir_all(backup_dir).map_err(|e| e.to_string())?;
    let bak_idx_path = backup_dir.join("orig_index.bin");
    let pending_bak_path = backup_dir.join("orig_index.bin.pending");
    let _ = fs::remove_file(&pending_bak_path);
    let cmode = meta_args.conflict_mode.as_str();

    // Safety invariant: NEVER overwrite orig_index.bin if cur_idx already has any custom bundle;
    // stage orig_index.bin.pending when unpatched and commit atomically right before mutating live files!
    let (mut orig_idx, orig_sha, used_backup, should_reset_ggpk, keep_vfx_manifest, existing_manifest, has_pending_backup): (
        BundleIndex,
        String,
        bool,
        bool,
        bool,
        Option<BackupManifest>,
        bool,
    ) = if cur_is_patched {
        let existing_m = existing_manifest_opt.ok_or_else(|| {
            "检测到客户端已打补丁但缺少 patch_state.json 备份元数据，请先还原或在 Steam/启动器验证游戏文件完整性。".to_string()
        })?;
        let sha_changed_ext = !existing_m.patched_index_sha256.is_empty() && cur_idx_sha != existing_m.patched_index_sha256;
        if !bak_idx_path.is_file() {
            return Err("检测到客户端已打补丁但缺少 orig_index.bin 原版备份，请先验证游戏文件完整性。".into());
        }
        if sha_changed_ext && cmode != "overwrite" && cmode != "update" {
            return Err("检测到安装补丁后游戏索引被其他程序修改，请在冲突提醒弹窗中选择「兼容更新」或「彻底覆盖」。".into());
        }
        if sha_changed_ext && cmode == "update" {
            // Compatible update: build on current index preserving non-conflicting third-party entries, without overwriting orig_index.bin!
            let cur_parsed = BundleIndex::parse(&cur_idx_bytes)?;
            drop(cur_idx_bytes);
            let has_vfx = cur_parsed.bundles.iter().any(|b| is_vfx_bundle(&b.name));
            (cur_parsed, existing_m.orig_index_sha256.clone(), true, false, has_vfx, Some(existing_m), false)
        } else if cmode != "overwrite" {
            let mut cur_parsed = BundleIndex::parse(&cur_idx_bytes)?;
            drop(cur_idx_bytes);
            let has_vfx = cur_parsed.bundles.iter().any(|b| is_vfx_bundle(&b.name));
            let orig_bytes = fs::read(&bak_idx_path).map_err(|e| e.to_string())?;
            let orig_h = sha256_hex(&orig_bytes);
            if orig_h != existing_m.orig_index_sha256 {
                return Err("orig_index.bin 原版备份 SHA-256 校验不一致。".into());
            }
            if has_vfx {
                // Preserve existing vfx_patch while cleanly stripping old price_patch & zh_patch back to vanilla!
                if cur_parsed.bundles.iter().any(|b| is_price_bundle(&b.name)) {
                    cur_parsed.strip_bundle_slot_to_orig(orig_bytes.clone(), is_price_bundle)?;
                }
                if cur_parsed.bundles.iter().any(|b| is_zh_bundle(&b.name)) {
                    cur_parsed.strip_bundle_slot_to_orig(orig_bytes, is_zh_bundle)?;
                } else {
                    drop(orig_bytes);
                }
                (cur_parsed, orig_h, true, false, true, Some(existing_m), false)
            } else {
                drop(cur_parsed);
                let orig_parsed = BundleIndex::parse(&orig_bytes)?;
                drop(orig_bytes);
                if orig_parsed.bundles.iter().any(|b| is_any_custom_bundle(&b.name)) {
                    return Err("orig_index.bin 备份本身含自定义补丁包，请验证游戏文件完整性。".into());
                }
                (orig_parsed, orig_h, true, true, false, Some(existing_m), false)
            }
        } else {
            drop(cur_idx_bytes);
            let orig_bytes = fs::read(&bak_idx_path).map_err(|e| e.to_string())?;
            let orig_h = sha256_hex(&orig_bytes);
            if orig_h != existing_m.orig_index_sha256 {
                return Err("orig_index.bin 原版备份 SHA-256 校验不一致。".into());
            }
            let orig_parsed = BundleIndex::parse(&orig_bytes)?;
            drop(orig_bytes);
            if orig_parsed.bundles.iter().any(|b| is_any_custom_bundle(&b.name)) {
                return Err("orig_index.bin 备份本身含自定义补丁包，请验证游戏文件完整性。".into());
            }
            (orig_parsed, orig_h, true, true, false, Some(existing_m), false)
        }
    } else {
        atomic_write_file(&pending_bak_path, &cur_idx_bytes)?;
        let orig_parsed = BundleIndex::parse(&cur_idx_bytes)?;
        drop(cur_idx_bytes);
        (orig_parsed, cur_idx_sha.clone(), false, false, false, existing_manifest_opt, true)
    };
    let (tp_bundles_found, _) = detect_third_party_artifacts(game_dir, &orig_idx.bundles);

    const LANG_DAT_PATH: &str = "data/balance/languages.dat";
    const UIIMAGES_PATH: &str = "art/uiimages1.txt";
    const UISETTINGS_TC_PATH: &str = "metadata/ui/uisettings.traditional chinese.xml";
    const UISETTINGS_CONSOLE_PATH: &str = "metadata/ui/uisettings.console.xml";
    const TC_DAT_PREFIX: &str = "data/balance/traditional chinese/";
    const KEEP_EN_ITEM_TABLES: [&str; 3] = [
        "baseitemtypes.datc64",
        "words.datc64",
        "mods.datc64",
    ];

    let dump_set: HashSet<&str> = if dump_base_dir.is_some() {
        DUMP_BASE_PATHS.iter().copied().collect()
    } else {
        HashSet::new()
    };

    // Collect all virtual paths we need to extract from pristine bundles
    let mut wanted_set: HashSet<String> = HashSet::new();
    wanted_set.insert(LANG_DAT_PATH.to_string());
    wanted_set.insert(UIIMAGES_PATH.to_string());
    if mode == "zh_cn_full" {
        if font != "vanilla_tc" {
            wanted_set.insert(UISETTINGS_TC_PATH.to_string());
        }
        // Also patch gamepad / Steam Deck console UI settings if present in game index!
        wanted_set.insert(UISETTINGS_CONSOLE_PATH.to_string());
    }

    // Geek English-Item-Name mode: map vanilla EN tables -> active Chinese slot (`data/balance/traditional chinese/`)
    // (Note: both `native_zhtw` and `ja_jp` point their active Chinese languages.dat folder key to `Traditional Chinese`!)
    let mut en_item_copy_map: HashMap<String, String> = HashMap::new();
    let mut en_item_tc_targets: HashSet<String> = HashSet::new();
    if keep_en_item_names {
        let candidate_tcs: Vec<String> = KEEP_EN_ITEM_TABLES
            .iter()
            .map(|f| format!("{}{}", TC_DAT_PREFIX, f))
            .collect();
        let cand_hashes: Vec<u64> = candidate_tcs.iter().map(|p| orig_idx.hash_path(p)).collect();
        let cand_pos = orig_idx.find_file_indices_batch(&cand_hashes);
        for (&fname, (tc_p, h)) in KEEP_EN_ITEM_TABLES
            .iter()
            .zip(candidate_tcs.into_iter().zip(cand_hashes.into_iter()))
        {
            if cand_pos.contains_key(&h) {
                let en_p = format!("data/balance/{}", fname);
                wanted_set.insert(en_p.clone());
                en_item_tc_targets.insert(tc_p.clone());
                en_item_copy_map.insert(en_p, tc_p);
            }
        }
    }

    let mut tc_to_en: HashMap<String, String> = HashMap::new();
    let mut en_to_tc: HashMap<String, String> = HashMap::new();
    if mode == "zh_cn_full" {
        let all_loc_paths = orig_idx.list_matching_paths(|p| {
            let low = p.to_ascii_lowercase();
            (low.starts_with("data/statdescriptions/") && low.ends_with(".csd"))
                || (low.starts_with(TC_DAT_PREFIX) && low.ends_with(".datc64"))
        })?;
        for raw_p in all_loc_paths {
            let norm = normalize_vpath(&raw_p);
            if norm.starts_with(TC_DAT_PREFIX) && norm.ends_with(".datc64") {
                // Skip translating tables that are being replaced verbatim with vanilla English!
                if en_item_tc_targets.contains(&norm) {
                    continue;
                }
                let fname = &norm[TC_DAT_PREFIX.len()..];
                if !fname.contains('/') {
                    let en_p = format!("data/balance/{}", fname);
                    wanted_set.insert(norm.clone());
                    wanted_set.insert(en_p.clone());
                    tc_to_en.insert(norm.clone(), en_p.clone());
                    en_to_tc.insert(en_p, norm);
                }
            } else {
                wanted_set.insert(norm);
            }
        }
    }
    if dump_base_dir.is_some() {
        for &dp in &DUMP_BASE_PATHS {
            if !en_item_tc_targets.contains(dp) {
                wanted_set.insert(dp.to_string());
            }
        }
    }

    let mut wanted_paths: Vec<String> = wanted_set.into_iter().collect();
    wanted_paths.sort();
    let wanted_hashes: Vec<u64> = wanted_paths.iter().map(|p| orig_idx.hash_path(p)).collect();
    let pos_map = orig_idx.find_file_indices_batch(&wanted_hashes);

    // Group by bundle_index so EVERY source bundle is read at most ONCE!
    let mut by_bundle: BTreeMap<u32, Vec<(String, u32, u32)>> = BTreeMap::new();
    let mut en_present_set: HashSet<String> = HashSet::new();
    for (vpath, h) in wanted_paths.into_iter().zip(wanted_hashes.into_iter()) {
        if let Some(&fidx) = pos_map.get(&h) {
            let fr = &orig_idx.files[fidx];
            if en_to_tc.contains_key(&vpath) {
                en_present_set.insert(vpath.clone());
            }
            by_bundle
                .entry(fr.bundle_index)
                .or_default()
                .push((vpath, fr.offset, fr.size));
        }
    }

    let mut patched_files: BTreeMap<String, Vec<u8>> = BTreeMap::new();
    let mut dumped_base_files: Vec<String> = Vec::new();
    let mut missing_bundles: Vec<String> = Vec::new();
    let mut missing_bundle_paths: Vec<String> = Vec::new();

    // Deferred pairing storage ONLY for .datc64 files whose EN & TC reside in different bundles
    let mut pending_tc_dat: HashMap<String, Vec<u8>> = HashMap::new();
    let mut pending_en_dat: HashMap<String, Vec<u8>> = HashMap::new();

    let mut languages_patched = false;
    let mut uiimages_patched = false;
    let mut uiimages_swaps = 0usize;
    let mut uisettings_patched = false;
    let mut uisettings_console_patched = false;
    let mut en_item_tables_copied: Vec<String> = Vec::new();
    let mut csd_files_scanned = 0usize;
    let mut csd_files_patched = 0usize;
    let mut csd_blocks_copied_sc = 0usize;
    let mut csd_blocks_converted_tc = 0usize;
    let mut csd_blocks_appended_tc = 0usize;
    let mut dat_files_scanned = 0usize;
    let mut dat_files_patched = 0usize;
    let mut dat_cells_converted = 0usize;
    let mut dat_cells_exact_en = 0usize;
    let mut dat_scalar_cols_patched = 0usize;
    let mut dat_array_cols_patched = 0usize;

    let mut ggpk_read_cache: Option<GgpkArchive> = None;
    let mut extractor = new_boxed_extractor();

    let mut maybe_dump = |vpath: &str, bytes: &[u8]| -> Result<(), String> {
        if let Some(droot) = dump_base_dir {
            if dump_set.contains(vpath) {
                let dst = droot.join(vpath.replace('/', std::path::MAIN_SEPARATOR_STR));
                atomic_write_file(&dst, bytes)?;
                dumped_base_files.push(vpath.to_string());
            }
        }
        Ok(())
    };

    for (bidx, group) in by_bundle {
        let brec = orig_idx
            .bundles
            .get(bidx as usize)
            .ok_or_else(|| format!("Bundle index {} out of bounds", bidx))?;
        let bbytes = match read_bundle_bytes_cached_ggpk(&client, &mut ggpk_read_cache, &brec.name) {
            Ok(b) => b,
            Err(e) => {
                if skip_missing_bundles {
                    missing_bundles.push(brec.name.clone());
                    for (vp, _, _) in group {
                        missing_bundle_paths.push(vp);
                    }
                    continue;
                }
                return Err(e);
            }
        };

        for (vpath, off, sz) in group {
            let ctx = format!("{} -> {}", brec.name, vpath);
            let content = decompress_bundle_range_with(
                &mut extractor,
                &bbytes,
                off as usize,
                sz as usize,
                &ctx,
            )?;

            if vpath == LANG_DAT_PATH {
                let mod_ld = patch_languages_dat(&content, mode, slot)?;
                patched_files.insert(vpath, mod_ld);
                languages_patched = true;
                continue;
            }
            if vpath == UIIMAGES_PATH {
                let (mod_ui, swaps) = patch_uiimages1_txt(&content, mode, slot)?;
                if swaps > 0 {
                    patched_files.insert(vpath, mod_ui);
                    uiimages_patched = true;
                    uiimages_swaps = swaps;
                }
                continue;
            }
            if vpath == UISETTINGS_TC_PATH && mode == "zh_cn_full" && font != "vanilla_tc" {
                let mod_xml = patch_uisettings_tc_xml(&content, font)?;
                patched_files.insert(vpath, mod_xml);
                uisettings_patched = true;
                continue;
            }
            if vpath == UISETTINGS_CONSOLE_PATH && mode == "zh_cn_full" {
                let mod_xml = patch_uisettings_console_xml(&content, font)?;
                patched_files.insert(vpath, mod_xml);
                uisettings_console_patched = true;
                continue;
            }
            if let Some(tc_target) = en_item_copy_map.get(&vpath) {
                maybe_dump(tc_target, &content)?;
                patched_files.insert(tc_target.clone(), content);
                en_item_tables_copied.push(tc_target.clone());
                continue;
            }

            if mode == "zh_tw_official" {
                maybe_dump(&vpath, &content)?;
                continue;
            }

            // mode == "zh_cn_full"
            let gl = glossary.as_ref().unwrap();
            if vpath.starts_with("data/statdescriptions/") && vpath.ends_with(".csd") {
                csd_files_scanned += 1;
                let (opt_new, st) = patch_csd_for_zh_cn_for_path(&vpath, &content, gl)?;
                csd_blocks_copied_sc += st.copied_sc;
                csd_blocks_converted_tc += st.converted_tc;
                csd_blocks_appended_tc += st.appended_tc;
                if let Some(new_bytes) = opt_new {
                    maybe_dump(&vpath, &new_bytes)?;
                    patched_files.insert(vpath, new_bytes);
                    csd_files_patched += 1;
                } else {
                    maybe_dump(&vpath, &content)?;
                }
            } else if vpath.starts_with(TC_DAT_PREFIX) && vpath.ends_with(".datc64") {
                let fname = vpath[TC_DAT_PREFIX.len()..].to_string();
                let en_p = tc_to_en.get(&vpath).cloned();
                let en_exists_in_idx = en_p.as_ref().map(|ep| en_present_set.contains(ep)).unwrap_or(false);
                if let Some(en_bytes) = en_p.as_ref().and_then(|ep| pending_en_dat.remove(ep)) {
                    dat_files_scanned += 1;
                    let (opt_new, st) = patch_datc64_for_zh_cn(&fname, &content, Some(&en_bytes), gl)?;
                    dat_cells_converted += st.cells_converted;
                    dat_cells_exact_en += st.cells_exact_en;
                    if let Some(new_bytes) = opt_new {
                        dat_scalar_cols_patched += st.scalar_cols;
                        dat_array_cols_patched += st.array_cols;
                        maybe_dump(&vpath, &new_bytes)?;
                        patched_files.insert(vpath, new_bytes);
                        dat_files_patched += 1;
                    } else {
                        maybe_dump(&vpath, &content)?;
                    }
                } else if !en_exists_in_idx {
                    dat_files_scanned += 1;
                    let (opt_new, st) = patch_datc64_for_zh_cn(&fname, &content, None, gl)?;
                    dat_cells_converted += st.cells_converted;
                    dat_cells_exact_en += st.cells_exact_en;
                    if let Some(new_bytes) = opt_new {
                        dat_scalar_cols_patched += st.scalar_cols;
                        dat_array_cols_patched += st.array_cols;
                        maybe_dump(&vpath, &new_bytes)?;
                        patched_files.insert(vpath, new_bytes);
                        dat_files_patched += 1;
                    } else {
                        maybe_dump(&vpath, &content)?;
                    }
                } else {
                    pending_tc_dat.insert(vpath, content);
                }
            } else if let Some(tc_p) = en_to_tc.get(&vpath).cloned() {
                if let Some(tc_bytes) = pending_tc_dat.remove(&tc_p) {
                    let fname = tc_p[TC_DAT_PREFIX.len()..].to_string();
                    dat_files_scanned += 1;
                    let (opt_new, st) = patch_datc64_for_zh_cn(&fname, &tc_bytes, Some(&content), gl)?;
                    dat_cells_converted += st.cells_converted;
                    dat_cells_exact_en += st.cells_exact_en;
                    if let Some(new_bytes) = opt_new {
                        dat_scalar_cols_patched += st.scalar_cols;
                        dat_array_cols_patched += st.array_cols;
                        maybe_dump(&tc_p, &new_bytes)?;
                        patched_files.insert(tc_p, new_bytes);
                        dat_files_patched += 1;
                    } else {
                        maybe_dump(&tc_p, &tc_bytes)?;
                    }
                } else {
                    pending_en_dat.insert(vpath, content);
                }
            }
        }
    }
    // Release read-only GGPK handle before any writes
    drop(ggpk_read_cache);

    // Process any remaining TC .datc64 files whose EN counterpart bundle was skipped/missing
    if let Some(gl) = glossary.as_ref() {
        let mut rem_tc: Vec<(String, Vec<u8>)> = pending_tc_dat.into_iter().collect();
        rem_tc.sort_by(|a, b| a.0.cmp(&b.0));
        for (tc_p, tc_bytes) in rem_tc {
            let fname = tc_p[TC_DAT_PREFIX.len()..].to_string();
            let en_bytes = tc_to_en.get(&tc_p).and_then(|ep| pending_en_dat.remove(ep));
            dat_files_scanned += 1;
            let (opt_new, st) =
                patch_datc64_for_zh_cn(&fname, &tc_bytes, en_bytes.as_deref(), gl)?;
            dat_cells_converted += st.cells_converted;
            dat_cells_exact_en += st.cells_exact_en;
            if let Some(new_bytes) = opt_new {
                dat_scalar_cols_patched += st.scalar_cols;
                dat_array_cols_patched += st.array_cols;
                maybe_dump(&tc_p, &new_bytes)?;
                patched_files.insert(tc_p, new_bytes);
                dat_files_patched += 1;
            } else {
                maybe_dump(&tc_p, &tc_bytes)?;
            }
        }
    }
    pending_en_dat.clear();

    if patched_files.is_empty() {
        return Err("No localization files were produced to patch (check game directory and bundles)".into());
    }

    // Resolve all patched virtual path hashes in ONE linear scan
    let final_hashes: Vec<u64> = patched_files.keys().map(|vp| orig_idx.hash_path(vp)).collect();
    let final_pos_map = orig_idx.find_file_indices_batch(&final_hashes);

    // Pack all localized files sequentially into ONE uncompressed Kraken bundle
    let total_payload_est: usize = patched_files.values().map(|v| v.len()).sum();
    if total_payload_est > (u32::MAX as usize) {
        return Err(format!("ZH bundle payload too large: {} bytes", total_payload_est));
    }
    let mut raw_bundle_payload: Vec<u8> = Vec::with_capacity(total_payload_est);
    let mut placements: Vec<(String, u64, u32, u32, String)> = Vec::with_capacity(patched_files.len());
    for ((vpath, data), h) in patched_files.iter().zip(final_hashes.iter()) {
        if !final_pos_map.contains_key(h) {
            return Err(format!("Localized virtual path '{}' missing in _.index.bin", vpath));
        }
        let off = raw_bundle_payload.len() as u32;
        let sz = data.len() as u32;
        raw_bundle_payload.extend_from_slice(data);
        placements.push((vpath.clone(), *h, off, sz, sha256_hex(data)));
    }
    drop(patched_files);

    let encoded_zh_bundle = encode_bundle_uncompressed_kraken(&raw_bundle_payload)?;

    // Self-check round-trip in memory BEFORE touching game directory
    let verify_raw = decompress_bundle_all(&encoded_zh_bundle)?;
    if verify_raw != raw_bundle_payload {
        return Err("Internal error: ZH bundle round-trip verification failed".into());
    }
    drop(verify_raw);
    let zh_uncomp_len = raw_bundle_payload.len() as u32;
    drop(raw_bundle_payload);

    // Add or reuse zh_bundle entry in orig_idx & redirect FileRecs
    let zh_bidx = if let Some(pos) = orig_idx.bundles.iter().position(|b| is_zh_bundle(&b.name)) {
        orig_idx.bundles[pos].name = zh_bundle_name.to_string();
        orig_idx.bundles[pos].uncompressed_size = zh_uncomp_len;
        pos as u32
    } else {
        let idx_new = orig_idx.bundles.len() as u32;
        orig_idx.bundles.push(BundleRec {
            name: zh_bundle_name.to_string(),
            uncompressed_size: zh_uncomp_len,
        });
        idx_new
    };
    for (vpath, h, off, sz, _) in &placements {
        let fidx = *final_pos_map
            .get(h)
            .ok_or_else(|| format!("File hash disappeared for {}", vpath))?;
        orig_idx.files[fidx].bundle_index = zh_bidx;
        orig_idx.files[fidx].offset = *off;
        orig_idx.files[fidx].size = *sz;
    }

    let new_idx_bytes = orig_idx.serialize()?;
    drop(orig_idx);
    let patched_sha = sha256_hex(&new_idx_bytes);

    // Pre-commit race guard: confirm live _.index.bin has not changed since cmd_apply_global_zh started!
    {
        let live_now_bytes = read_current_index_bytes(&client)?;
        let live_now_sha = sha256_hex(&live_now_bytes);
        if live_now_sha != cur_idx_sha {
            return Err(format!(
                "[index_changed_after_extract] 写入前二次校验发现游戏索引已变化（{} -> {}），已安全中止未写入任何文件。",
                &cur_idx_sha[..12],
                &live_now_sha[..12]
            ));
        }
    }

    let mut manifest = existing_manifest.unwrap_or_default();
    if !used_backup || manifest.orig_index_sha256.is_empty() {
        manifest.orig_index_sha256 = orig_sha.clone();
        manifest.third_party_base = !tp_bundles_found.is_empty();
    }
    manifest.patched_index_sha256 = patched_sha.clone();
    manifest.patched_files.clear(); // price slot is not in this index yet
    manifest.zh_patched_files = placements.iter().map(|p| p.0.clone()).collect();
    manifest.zh_entries = placements.iter().map(|p| (p.0.clone(), [p.2, p.3])).collect();
    manifest.zh_mode = mode.to_string();
    manifest.zh_slot = slot.to_string();
    manifest.zh_font = font.to_string();
    manifest.zh_keep_en_item_names = keep_en_item_names;
    if !keep_vfx_manifest {
        manifest.vfx_patched_files.clear();
        manifest.vfx_bundle_sha256.clear();
    }
    if !meta_args.patch_engine_version.is_empty() {
        manifest.patch_engine_version = meta_args.patch_engine_version.clone();
    }
    if !meta_args.app_version.is_empty() {
        manifest.app_version = meta_args.app_version.clone();
    }
    if !meta_args.glossary_sha256.is_empty() {
        manifest.glossary_sha256 = meta_args.glossary_sha256.clone();
    }
    manifest.ggpk_zh_base_root_offset = 0;
    manifest.ggpk_zh_base_file_size = 0;
    manifest.ggpk_zh_base_index_sha256.clear();

    let rewind = (should_reset_ggpk && !keep_vfx_manifest).then_some(install::Rewind::Original);
    let journal = install::Journal::begin(&client, backup_dir, &cur_idx_sha, &patched_sha, meta_args.join_last, rewind)?;
    // Commit staged orig_index.bin.pending -> orig_index.bin atomically right before mutating live game files!
    if has_pending_backup && pending_bak_path.is_file() {
        let mut moved = false;
        for attempt in 0..8 {
            if fs::rename(&pending_bak_path, &bak_idx_path).is_ok() {
                moved = true;
                break;
            }
            if attempt < 7 {
                thread::sleep(Duration::from_millis(50));
            }
        }
        if !moved {
            fs::copy(&pending_bak_path, &bak_idx_path)
                .map_err(|e| format!("Failed committing orig_index.bin backup: {}", e))?;
            let _ = fs::remove_file(&pending_bak_path);
        }
    }

    match &client {
        ClientKind::Bundles2(b2_dir) => {
            manifest.client_kind = "bundles2".into();
            let zh_disk_path = b2_dir.join(
                format!("{}.bundle.bin", zh_bundle_name).replace('/', std::path::MAIN_SEPARATOR_STR),
            );
            atomic_write_file(&zh_disk_path, &encoded_zh_bundle)?;
            let live_idx_path = b2_dir.join("_.index.bin");
            atomic_write_file(&live_idx_path, &new_idx_bytes)?;
            if clear_price {
                let price_disk_path = b2_dir.join(
                    format!("{}.bundle.bin", CUSTOM_BUNDLE_REL_BUNDLES2)
                        .replace('/', std::path::MAIN_SEPARATOR_STR),
                );
                let _ = fs::remove_file(&price_disk_path);
            }
            if !keep_vfx_manifest {
                remove_bundles2_custom_file(b2_dir, VFX_BUNDLE_REL_BUNDLES2);
            }
        }
        ClientKind::Ggpk(ggpk_path) => {
            manifest.client_kind = "ggpk".into();
            let mut g = GgpkArchive::open(ggpk_path, true)?;
            let preserve_hashes = if !used_backup || manifest.ggpk_orig_root_offset == 0 {
                manifest.ggpk_orig_root_offset = g.root_dir_offset;
                manifest.ggpk_orig_file_size = fs::metadata(ggpk_path).map_err(|e| e.to_string())?.len();
                let h = g.read_tree_hashes_at(g.root_dir_offset)?;
                h.save_to_manifest(&mut manifest);
                h
            } else if let Some(h) = GgpkOrigHashes::from_manifest(&manifest) {
                h
            } else {
                let anchor_off = if manifest.ggpk_orig_root_offset > 0 {
                    manifest.ggpk_orig_root_offset
                } else {
                    g.root_dir_offset
                };
                let h = g.read_tree_hashes_at(anchor_off)?;
                h.save_to_manifest(&mut manifest);
                h
            };
            let legacy_fname = format!("{}.bundle.bin", LEGACY_ZH_BUNDLE_REL_GGPK);
            let new_root_off = g.patch_bundle_and_index(
                zh_bundle_name,
                &legacy_fname,
                &encoded_zh_bundle,
                &new_idx_bytes,
                &preserve_hashes,
            )?;
            drop(g);
            // Save ZH base watermark so subsequent price --preserve-zh / --merge rewinds cleanly without tail bloat!
            manifest.ggpk_zh_base_root_offset = new_root_off;
            manifest.ggpk_zh_base_file_size = fs::metadata(ggpk_path).map_err(|e| e.to_string())?.len();
            manifest.ggpk_zh_base_index_sha256 = patched_sha.clone();
        }
    }
    let zh_bundle_bytes_len = encoded_zh_bundle.len();
    drop(encoded_zh_bundle);
    drop(new_idx_bytes);

    // Post-write full SHA-256 readback verification (ANY failure inside verification guarantees auto-rollback!)
    let verify_res: Result<(), String> = (|| {
        let verify_idx_bytes = read_current_index_bytes(&client)?;
        let verify_paths: Vec<String> = placements.iter().map(|p| p.0.clone()).collect();
        let verify_scan = scan_index_for_paths(verify_idx_bytes, &verify_paths)?;
        let verify_bidx = verify_scan
            .bundles
            .iter()
            .position(|b| b.name == zh_bundle_name)
            .ok_or_else(|| "Post-write verify missing ZH bundle in index".to_string())? as u32;
        let verify_bundle_bytes = read_bundle_bytes(&client, zh_bundle_name)?;
        let verify_bundle_raw = decompress_bundle_all_owned(verify_bundle_bytes)?;
        for (vpath, h, _, _, expected_sha) in &placements {
            let fr = verify_scan
                .matched
                .get(h)
                .ok_or_else(|| format!("Post-write verify missing {}", vpath))?;
            let s = fr.offset as usize;
            let e = s + (fr.size as usize);
            if fr.bundle_index != verify_bidx
                || e > verify_bundle_raw.len()
                || sha256_hex(&verify_bundle_raw[s..e]) != *expected_sha
            {
                return Err(format!("Post-write SHA-256 verification failed for {}", vpath));
            }
        }
        Ok(())
    })();
    verify_res?;
    save_manifest(backup_dir, &manifest)?;
    journal.commit()?;
    dumped_base_files.sort();
    dumped_base_files.dedup();
    missing_bundles.sort();
    missing_bundles.dedup();
    en_item_tables_copied.sort();
    en_item_tables_copied.dedup();

    Ok(serde_json::json!({
        "ok": true,
        "client_kind": manifest.client_kind,
        "mode": mode,
        "slot": slot,
        "zh_slot": slot,
        "font": font,
        "keep_en_item_names": keep_en_item_names,
        "en_item_tables_copied": en_item_tables_copied,
        "preserved_vfx": keep_vfx_manifest,
        "zh_patched_count": placements.len(),
        "languages_patched": languages_patched,
        "uiimages_patched": uiimages_patched,
        "uiimages_swaps": uiimages_swaps,
        "uisettings_patched": uisettings_patched,
        "uisettings_console_patched": uisettings_console_patched,
        "csd_files_scanned": csd_files_scanned,
        "csd_files_patched": csd_files_patched,
        "csd_blocks_copied_sc": csd_blocks_copied_sc,
        "csd_blocks_converted_tc": csd_blocks_converted_tc,
        "csd_blocks_appended_tc": csd_blocks_appended_tc,
        "dat_files_scanned": dat_files_scanned,
        "dat_files_patched": dat_files_patched,
        "dat_cells_converted": dat_cells_converted,
        "dat_cells_exact_en": dat_cells_exact_en,
        "dat_scalar_cols_patched": dat_scalar_cols_patched,
        "dat_array_cols_patched": dat_array_cols_patched,
        "dumped_base_files": dumped_base_files,
        "missing_bundles": missing_bundles,
        "missing_bundle_paths_count": missing_bundle_paths.len(),
        "zh_bundle_bytes": zh_bundle_bytes_len,
        "orig_index_sha256": manifest.orig_index_sha256,
        "patched_index_sha256": patched_sha,
        "patch_engine_version": manifest.patch_engine_version,
        "verified_readback": true,
    }))
}

// =========================================================================
// Pure-Rust Zero-Dependency BC7 (DXGI_FORMAT_BC7_UNORM = 98) Codec
//   - Full 8-Mode (0..7) Spec-Exact Decoder
//   - High-PSNR Mode 6 PCA + Iterative Least-Squares + P-Bit Encoder
//   - DX10 DDS & PoE2 Companion .dds.header Batch Processor
// =========================================================================

const BC7_WEIGHTS_2: [u32; 4] = [0, 21, 43, 64];
const BC7_WEIGHTS_3: [u32; 8] = [0, 9, 18, 27, 37, 46, 55, 64];
const BC7_WEIGHTS_4: [u32; 16] = [0, 4, 9, 13, 17, 21, 26, 30, 34, 38, 43, 47, 51, 55, 60, 64];

const BC7_PARTITION_2: [[u8; 16]; 64] = [
    [0,0,1,1,0,0,1,1,0,0,1,1,0,0,1,1], [0,0,0,1,0,0,0,1,0,0,0,1,0,0,0,1],
    [0,1,1,1,0,1,1,1,0,1,1,1,0,1,1,1], [0,0,0,1,0,0,1,1,0,0,1,1,0,1,1,1],
    [0,0,0,0,0,0,0,1,0,0,0,1,0,0,1,1], [0,0,1,1,0,1,1,1,0,1,1,1,1,1,1,1],
    [0,0,0,1,0,0,1,1,0,1,1,1,1,1,1,1], [0,0,0,0,0,0,0,1,0,0,1,1,0,1,1,1],
    [0,0,0,0,0,0,0,0,0,0,0,1,0,0,1,1], [0,0,1,1,0,1,1,1,1,1,1,1,1,1,1,1],
    [0,0,0,0,0,0,0,1,0,1,1,1,1,1,1,1], [0,0,0,0,0,0,0,0,0,0,0,1,0,1,1,1],
    [0,0,0,1,0,1,1,1,1,1,1,1,1,1,1,1], [0,0,0,0,0,0,0,0,1,1,1,1,1,1,1,1],
    [0,0,0,0,1,1,1,1,1,1,1,1,1,1,1,1], [0,0,0,0,0,0,0,0,0,0,0,0,1,1,1,1],
    [0,0,0,0,1,0,0,0,1,1,1,0,1,1,1,1], [0,1,1,1,0,0,0,1,0,0,0,0,0,0,0,0],
    [0,0,0,0,0,0,0,0,1,0,0,0,1,1,1,0], [0,1,1,1,0,0,1,1,0,0,0,1,0,0,0,0],
    [0,0,1,1,0,0,0,1,0,0,0,0,0,0,0,0], [0,0,0,0,1,0,0,0,1,1,0,0,1,1,1,0],
    [0,0,0,0,0,0,0,0,1,0,0,0,1,1,0,0], [0,1,1,1,0,0,1,1,0,0,1,1,0,0,0,1],
    [0,0,1,1,0,0,0,1,0,0,0,1,0,0,0,0], [0,0,0,0,1,0,0,0,1,0,0,0,1,1,0,0],
    [0,1,1,0,0,1,1,0,0,1,1,0,0,1,1,0], [0,0,1,1,0,1,1,0,0,1,1,0,1,1,0,0],
    [0,0,0,1,0,1,1,1,1,1,1,0,1,0,0,0], [0,0,0,0,1,1,1,1,1,1,1,1,0,0,0,0],
    [0,1,1,1,0,0,0,1,1,0,0,0,1,1,1,0], [0,0,1,1,1,0,0,1,1,0,0,1,1,1,0,0],
    [0,1,0,1,0,1,0,1,0,1,0,1,0,1,0,1], [0,0,0,0,1,1,1,1,0,0,0,0,1,1,1,1],
    [0,1,0,1,1,0,1,0,0,1,0,1,1,0,1,0], [0,0,1,1,0,0,1,1,1,1,0,0,1,1,0,0],
    [0,0,1,1,1,1,0,0,0,0,1,1,1,1,0,0], [0,1,0,1,0,1,0,1,1,0,1,0,1,0,1,0],
    [0,1,1,0,1,0,0,1,0,1,1,0,1,0,0,1], [0,1,0,1,1,0,1,0,1,0,1,0,0,1,0,1],
    [0,1,1,1,0,0,1,1,1,1,0,0,1,1,1,0], [0,0,0,1,0,0,1,1,1,1,0,0,1,0,0,0],
    [0,0,1,1,0,0,1,0,0,1,0,0,1,1,0,0], [0,0,1,1,1,0,1,1,1,1,0,1,1,1,0,0],
    [0,1,1,0,1,0,0,1,1,0,0,1,0,1,1,0], [0,0,1,1,1,1,0,0,1,1,0,0,0,0,1,1],
    [0,1,1,0,0,1,1,0,1,0,0,1,1,0,0,1], [0,0,0,0,0,1,1,0,0,1,1,0,0,0,0,0],
    [0,1,0,0,1,1,1,0,0,1,0,0,0,0,0,0], [0,0,1,0,0,1,1,1,0,0,1,0,0,0,0,0],
    [0,0,0,0,0,0,1,0,0,1,1,1,0,0,1,0], [0,0,0,0,0,1,0,0,1,1,1,0,0,1,0,0],
    [0,1,1,0,1,1,0,0,1,0,0,1,0,0,1,1], [0,0,1,1,0,1,1,0,1,1,0,0,1,0,0,1],
    [0,1,1,0,0,0,1,1,1,0,0,1,1,1,0,0], [0,0,1,1,1,0,0,1,1,1,0,0,0,1,1,0],
    [0,1,1,0,1,1,0,0,1,1,0,0,1,0,0,1], [0,1,1,0,0,0,1,1,0,0,1,1,1,0,0,1],
    [0,1,1,1,1,1,1,0,1,0,0,0,0,0,0,1], [0,0,0,1,1,0,0,0,1,1,1,0,0,1,1,1],
    [0,0,0,0,1,1,1,1,0,0,1,1,0,0,1,1], [0,0,1,1,0,0,1,1,1,1,1,1,0,0,0,0],
    [0,0,1,0,0,0,1,0,1,1,1,0,1,1,1,0], [0,1,0,0,0,1,0,0,0,1,1,1,0,1,1,1],
];

const BC7_PARTITION_3: [[u8; 16]; 64] = [
    [0,0,1,1,0,0,1,1,0,2,2,1,2,2,2,2], [0,0,0,1,0,0,1,1,2,2,1,1,2,2,2,1],
    [0,0,0,0,2,0,0,1,2,2,1,1,2,2,1,1], [0,2,2,2,0,0,2,2,0,0,1,1,0,1,1,1],
    [0,0,0,0,0,0,0,0,1,1,2,2,1,1,2,2], [0,0,1,1,0,0,1,1,0,0,2,2,0,0,2,2],
    [0,0,2,2,0,0,2,2,1,1,1,1,1,1,1,1], [0,0,1,1,0,0,1,1,2,2,1,1,2,2,1,1],
    [0,0,0,0,0,0,0,0,1,1,1,1,2,2,2,2], [0,0,0,0,1,1,1,1,1,1,1,1,2,2,2,2],
    [0,0,0,0,1,1,1,1,2,2,2,2,2,2,2,2], [0,0,1,2,0,0,1,2,0,0,1,2,0,0,1,2],
    [0,1,1,2,0,1,1,2,0,1,1,2,0,1,1,2], [0,1,2,2,0,1,2,2,0,1,2,2,0,1,2,2],
    [0,0,1,1,0,1,1,2,1,1,2,2,1,2,2,2], [0,0,1,1,2,0,0,1,2,2,0,0,2,2,2,0],
    [0,0,0,1,0,0,1,1,0,1,1,2,1,1,2,2], [0,1,1,1,0,0,1,1,2,0,0,1,2,2,0,0],
    [0,0,0,0,1,1,2,2,1,1,2,2,1,1,2,2], [0,0,2,2,0,0,2,2,0,0,2,2,1,1,1,1],
    [0,1,1,1,0,1,1,1,0,2,2,2,0,2,2,2], [0,0,0,1,0,0,0,1,2,2,2,1,2,2,2,1],
    [0,0,0,0,0,0,1,1,0,1,2,2,0,1,2,2], [0,0,0,0,1,1,0,0,2,2,1,0,2,2,1,0],
    [0,1,2,2,0,1,2,2,0,0,1,1,0,0,0,0], [0,0,1,2,0,0,1,2,1,1,2,2,2,2,2,2],
    [0,1,1,0,1,2,2,1,1,2,2,1,0,1,1,0], [0,0,0,0,0,1,1,0,1,2,2,1,1,2,2,1],
    [0,0,2,2,1,1,0,2,1,1,0,2,0,0,2,2], [0,1,1,0,0,1,1,0,2,0,0,2,2,2,2,2],
    [0,0,1,1,0,1,2,2,0,1,2,2,0,0,1,1], [0,0,0,0,2,0,0,0,2,2,1,1,2,2,2,1],
    [0,0,0,0,0,0,0,2,1,1,2,2,1,2,2,2], [0,2,2,2,0,0,2,2,0,0,1,2,0,0,1,1],
    [0,0,1,1,0,0,1,2,0,0,2,2,0,2,2,2], [0,1,2,0,0,1,2,0,0,1,2,0,0,1,2,0],
    [0,0,0,0,1,1,1,1,2,2,2,2,0,0,0,0], [0,1,2,0,1,2,0,1,2,0,1,2,0,1,2,0],
    [0,1,2,0,2,0,1,2,1,2,0,1,0,1,2,0], [0,0,1,1,2,2,0,0,1,1,2,2,0,0,1,1],
    [0,0,1,1,1,1,2,2,2,2,0,0,0,0,1,1], [0,1,0,1,0,1,0,1,2,2,2,2,2,2,2,2],
    [0,0,0,0,0,0,0,0,2,1,2,1,2,1,2,1], [0,0,2,2,1,1,2,2,0,0,2,2,1,1,2,2],
    [0,0,2,2,0,0,1,1,0,0,2,2,0,0,1,1], [0,2,2,0,1,2,2,1,0,2,2,0,1,2,2,1],
    [0,1,0,1,2,2,2,2,2,2,2,2,0,1,0,1], [0,0,0,0,2,1,2,1,2,1,2,1,2,1,2,1],
    [0,1,0,1,0,1,0,1,0,1,0,1,2,2,2,2], [0,2,2,2,0,1,1,1,0,2,2,2,0,1,1,1],
    [0,0,0,2,1,1,1,2,0,0,0,2,1,1,1,2], [0,0,0,0,2,1,1,2,2,1,1,2,2,1,1,2],
    [0,2,2,2,0,1,1,1,0,1,1,1,0,2,2,2], [0,0,0,2,1,1,1,2,1,1,1,2,0,0,0,2],
    [0,1,1,0,0,1,1,0,0,1,1,0,2,2,2,2], [0,0,0,0,0,0,0,0,2,1,1,2,2,1,1,2],
    [0,1,1,0,0,1,1,0,2,2,2,2,2,2,2,2], [0,0,2,2,0,0,1,1,0,0,1,1,0,0,2,2],
    [0,0,2,2,1,1,2,2,1,1,2,2,0,0,2,2], [0,0,0,0,0,0,0,0,0,0,0,0,2,1,1,2],
    [0,0,0,2,0,0,0,1,0,0,0,2,0,0,0,1], [0,2,2,2,1,2,2,2,0,2,2,2,1,2,2,2],
    [0,1,0,1,2,2,2,2,2,2,2,2,2,2,2,2], [0,1,1,1,2,0,1,1,2,2,0,1,2,2,2,0],
];

const BC7_ANCHOR_2: [u8; 64] = [
    15,15,15,15, 15,15,15,15, 15,15,15,15, 15,15,15,15,
    15, 2, 8, 2,  2, 8, 8,15,  2, 8, 2, 2,  8, 8, 2, 2,
    15,15, 6, 8,  2, 8,15,15,  2, 8, 2, 2,  2,15,15, 6,
     6, 2, 6, 8, 15,15, 2, 2, 15,15,15,15, 15, 2, 2,15,
];

const BC7_ANCHOR_3: [[u8; 2]; 64] = [
    [ 3,15], [ 3, 8], [15, 8], [15, 3], [ 8,15], [ 3,15], [15, 3], [15, 8],
    [ 8,15], [ 8,15], [ 6,15], [ 6,15], [ 6,15], [ 5,15], [ 3,15], [ 3, 8],
    [ 3,15], [ 3, 8], [ 8,15], [15, 3], [ 3,15], [ 3, 8], [ 6,15], [10, 8],
    [ 5, 3], [ 8,15], [ 8, 6], [ 6,10], [ 8,15], [ 5,15], [15,10], [15, 8],
    [ 8,15], [15, 3], [ 3,15], [ 5,10], [ 6,10], [10, 8], [ 8, 9], [15,10],
    [15, 6], [ 3,15], [15, 8], [ 5,15], [15, 3], [15, 6], [15, 6], [15, 8],
    [ 3,15], [15, 3], [ 5,15], [ 5,15], [ 5,15], [ 8,15], [ 5,15], [10,15],
    [ 5,15], [10,15], [ 8,15], [13,15], [15, 3], [12,15], [ 3,15], [ 3, 8],
];

struct BitReader128 {
    val: u128,
    pos: u32,
}

impl BitReader128 {
    #[inline]
    fn new(block: &[u8; 16]) -> Self {
        Self {
            val: u128::from_le_bytes(*block),
            pos: 0,
        }
    }

    #[inline]
    fn read(&mut self, bits: u32) -> u32 {
        if bits == 0 {
            return 0;
        }
        let mask = (1u128 << bits) - 1;
        let out = ((self.val >> self.pos) & mask) as u32;
        self.pos += bits;
        out
    }
}

struct BitWriter128 {
    val: u128,
    pos: u32,
}

impl BitWriter128 {
    #[inline]
    fn new() -> Self {
        Self { val: 0, pos: 0 }
    }

    #[inline]
    fn write(&mut self, v: u32, bits: u32) {
        if bits == 0 {
            return;
        }
        let mask = (1u128 << bits) - 1;
        self.val |= ((v as u128) & mask) << self.pos;
        self.pos += bits;
    }

    #[inline]
    fn finish(self) -> [u8; 16] {
        self.val.to_le_bytes()
    }
}

#[inline]
fn bc7_unquantize(v: u32, bits: u32) -> u8 {
    if bits >= 8 {
        v as u8
    } else {
        ((v << (8 - bits)) | (v >> (2 * bits - 8))) as u8
    }
}

#[inline]
fn bc7_interp(e0: u8, e1: u8, weight: u32) -> u8 {
    (((64 - weight) * (e0 as u32) + weight * (e1 as u32) + 32) >> 6) as u8
}

#[inline]
fn bc7_weight(index_bits: u32, idx: u32) -> u32 {
    match index_bits {
        2 => BC7_WEIGHTS_2[(idx & 3) as usize],
        3 => BC7_WEIGHTS_3[(idx & 7) as usize],
        4 => BC7_WEIGHTS_4[(idx & 15) as usize],
        _ => 0,
    }
}

fn decode_bc7_block(block: &[u8; 16]) -> [[u8; 4]; 16] {
    let b0 = block[0];
    if b0 == 0 {
        return [[0u8; 4]; 16];
    }
    let mode = b0.trailing_zeros();
    if mode > 7 {
        return [[0u8; 4]; 16];
    }

    // (ns, part_bits, rot_bits, idx_sel_bits, cb, ab, ep_pbits, sh_pbits, ib1, ib2)
    let (ns, part_bits, rot_bits, idx_sel_bits, cb, ab, ep_pbits, sh_pbits, ib1, ib2): (
        usize,
        u32,
        u32,
        u32,
        u32,
        u32,
        bool,
        bool,
        u32,
        u32,
    ) = match mode {
        0 => (3, 4, 0, 0, 4, 0, true, false, 3, 0),
        1 => (2, 6, 0, 0, 6, 0, false, true, 3, 0),
        2 => (3, 6, 0, 0, 5, 0, false, false, 2, 0),
        3 => (2, 6, 0, 0, 7, 0, true, false, 2, 0),
        4 => (1, 0, 2, 1, 5, 6, false, false, 2, 3),
        5 => (1, 0, 2, 0, 7, 8, false, false, 2, 2),
        6 => (1, 0, 0, 0, 7, 7, true, false, 4, 0),
        7 => (2, 6, 0, 0, 5, 5, true, false, 2, 0),
        _ => return [[0u8; 4]; 16],
    };

    let mut br = BitReader128::new(block);
    let _ = br.read(mode + 1);
    let partition = br.read(part_bits) as usize;
    let rotation = br.read(rot_bits);
    let index_sel = br.read(idx_sel_bits);

    let ep_cnt = ns * 2;
    let mut ep_raw = [[0u32; 4]; 6];
    for e in 0..ep_cnt {
        ep_raw[e][0] = br.read(cb);
    }
    for e in 0..ep_cnt {
        ep_raw[e][1] = br.read(cb);
    }
    for e in 0..ep_cnt {
        ep_raw[e][2] = br.read(cb);
    }
    if ab > 0 {
        for e in 0..ep_cnt {
            ep_raw[e][3] = br.read(ab);
        }
    }

    let has_pbit = ep_pbits || sh_pbits;
    if ep_pbits {
        for e in 0..ep_cnt {
            let pb = br.read(1);
            ep_raw[e][0] = (ep_raw[e][0] << 1) | pb;
            ep_raw[e][1] = (ep_raw[e][1] << 1) | pb;
            ep_raw[e][2] = (ep_raw[e][2] << 1) | pb;
            if ab > 0 {
                ep_raw[e][3] = (ep_raw[e][3] << 1) | pb;
            }
        }
    } else if sh_pbits {
        for s in 0..ns {
            let pb = br.read(1);
            for k in 0..2 {
                let e = s * 2 + k;
                ep_raw[e][0] = (ep_raw[e][0] << 1) | pb;
                ep_raw[e][1] = (ep_raw[e][1] << 1) | pb;
                ep_raw[e][2] = (ep_raw[e][2] << 1) | pb;
            }
        }
    }

    let cb_eff = cb + if has_pbit { 1 } else { 0 };
    let ab_eff = if ab > 0 { ab + if ep_pbits { 1 } else { 0 } } else { 0 };
    let mut ep = [[0u8; 4]; 6];
    for e in 0..ep_cnt {
        ep[e][0] = bc7_unquantize(ep_raw[e][0], cb_eff);
        ep[e][1] = bc7_unquantize(ep_raw[e][1], cb_eff);
        ep[e][2] = bc7_unquantize(ep_raw[e][2], cb_eff);
        ep[e][3] = if ab > 0 {
            bc7_unquantize(ep_raw[e][3], ab_eff)
        } else {
            255
        };
    }

    let mut subsets = [0u8; 16];
    let (a1, a2) = match ns {
        2 => {
            subsets = BC7_PARTITION_2[partition & 63];
            (BC7_ANCHOR_2[partition & 63] as usize, 255usize)
        }
        3 => {
            subsets = BC7_PARTITION_3[partition & 63];
            let anc = BC7_ANCHOR_3[partition & 63];
            (anc[0] as usize, anc[1] as usize)
        }
        _ => (255usize, 255usize),
    };

    let mut idx1 = [0u32; 16];
    for i in 0..16 {
        let is_anchor = i == 0 || i == a1 || i == a2;
        idx1[i] = br.read(if is_anchor { ib1 - 1 } else { ib1 });
    }
    let mut idx2 = [0u32; 16];
    if ib2 > 0 {
        for i in 0..16 {
            idx2[i] = br.read(if i == 0 { ib2 - 1 } else { ib2 });
        }
    }

    let mut out = [[0u8; 4]; 16];
    for i in 0..16 {
        let s = subsets[i] as usize;
        let e0 = ep[s * 2];
        let e1 = ep[s * 2 + 1];
        let (wc, wa) = if ib2 == 0 {
            let w = bc7_weight(ib1, idx1[i]);
            (w, w)
        } else if index_sel == 0 {
            (bc7_weight(ib1, idx1[i]), bc7_weight(ib2, idx2[i]))
        } else {
            (bc7_weight(ib2, idx2[i]), bc7_weight(ib1, idx1[i]))
        };
        let mut r = bc7_interp(e0[0], e1[0], wc);
        let mut g = bc7_interp(e0[1], e1[1], wc);
        let mut b = bc7_interp(e0[2], e1[2], wc);
        let mut a = if ab == 0 { 255 } else { bc7_interp(e0[3], e1[3], wa) };
        match rotation {
            1 => std::mem::swap(&mut r, &mut a),
            2 => std::mem::swap(&mut g, &mut a),
            3 => std::mem::swap(&mut b, &mut a),
            _ => {}
        }
        out[i] = [r, g, b, a];
    }
    out
}

fn decode_bc7_mip(mip_bytes: &[u8], width: usize, height: usize) -> Result<Vec<u8>, String> {
    let bx = (width + 3) / 4;
    let by = (height + 3) / 4;
    let need = bx * by * 16;
    if mip_bytes.len() < need {
        return Err(format!("BC7 mip truncated: {} < {}", mip_bytes.len(), need));
    }
    let mut out = vec![0u8; width * height * 4];
    for ty in 0..by {
        for tx in 0..bx {
            let boff = (ty * bx + tx) * 16;
            let blk: [u8; 16] = mip_bytes[boff..boff + 16].try_into().unwrap();
            let pixels = decode_bc7_block(&blk);
            for py in 0..4 {
                let y = ty * 4 + py;
                if y >= height {
                    continue;
                }
                for px in 0..4 {
                    let x = tx * 4 + px;
                    if x >= width {
                        continue;
                    }
                    let dst = (y * width + x) * 4;
                    out[dst..dst + 4].copy_from_slice(&pixels[py * 4 + px]);
                }
            }
        }
    }
    Ok(out)
}

#[inline]
fn eval_mode6_candidate(
    pixels: &[[u8; 4]; 16],
    q0: [u8; 4],
    q1: [u8; 4],
    p0: u8,
    p1: u8,
) -> (u64, [u8; 16]) {
    let e0 = [
        (q0[0] << 1) | p0,
        (q0[1] << 1) | p0,
        (q0[2] << 1) | p0,
        (q0[3] << 1) | p0,
    ];
    let e1 = [
        (q1[0] << 1) | p1,
        (q1[1] << 1) | p1,
        (q1[2] << 1) | p1,
        (q1[3] << 1) | p1,
    ];
    let mut pal = [[0i32; 4]; 16];
    for k in 0..16 {
        let w = BC7_WEIGHTS_4[k];
        for c in 0..4 {
            pal[k][c] = bc7_interp(e0[c], e1[c], w) as i32;
        }
    }
    let mut total_err = 0u64;
    let mut idxs = [0u8; 16];
    for i in 0..16 {
        let pr = pixels[i][0] as i32;
        let pg = pixels[i][1] as i32;
        let pb = pixels[i][2] as i32;
        let pa = pixels[i][3] as i32;
        let mut best_k = 0u8;
        let mut best_e = i32::MAX;
        for k in 0..16 {
            let dr = pr - pal[k][0];
            let dg = pg - pal[k][1];
            let db = pb - pal[k][2];
            let da = pa - pal[k][3];
            // Weight alpha slightly higher (1.5x) so crisp UI edges stay razor-clean
            let err = dr * dr + dg * dg + db * db + ((da * da * 3) >> 1);
            if err < best_e {
                best_e = err;
                best_k = k as u8;
                if err == 0 {
                    break;
                }
            }
        }
        idxs[i] = best_k;
        total_err += best_e as u64;
    }
    (total_err, idxs)
}

fn refine_endpoints_ls(pixels: &[[f32; 4]; 16], mut e0: [f32; 4], mut e1: [f32; 4]) -> ([f32; 4], [f32; 4]) {
    for _ in 0..4 {
        let d = [
            e1[0] - e0[0],
            e1[1] - e0[1],
            e1[2] - e0[2],
            e1[3] - e0[3],
        ];
        let denom = d[0] * d[0] + d[1] * d[1] + d[2] * d[2] + 1.5 * d[3] * d[3];
        if denom < 1e-6 {
            break;
        }
        let inv_denom = 1.0 / denom;
        let mut a00 = 0.0f32;
        let mut a01 = 0.0f32;
        let mut a11 = 0.0f32;
        let mut b0 = [0.0f32; 4];
        let mut b1 = [0.0f32; 4];
        for p in pixels {
            let t = (((p[0] - e0[0]) * d[0]
                + (p[1] - e0[1]) * d[1]
                + (p[2] - e0[2]) * d[2]
                + 1.5 * (p[3] - e0[3]) * d[3])
                * inv_denom)
                .clamp(0.0, 1.0);
            let k = (t * 15.0 + 0.5) as usize;
            let w = (BC7_WEIGHTS_4[k.min(15)] as f32) * (1.0 / 64.0);
            let omw = 1.0 - w;
            a00 += omw * omw;
            a01 += omw * w;
            a11 += w * w;
            for c in 0..4 {
                b0[c] += omw * p[c];
                b1[c] += w * p[c];
            }
        }
        let det = a00 * a11 - a01 * a01;
        if det.abs() < 1e-5 {
            break;
        }
        let inv_det = 1.0 / det;
        for c in 0..4 {
            e0[c] = ((a11 * b0[c] - a01 * b1[c]) * inv_det).clamp(0.0, 255.0);
            e1[c] = ((a00 * b1[c] - a01 * b0[c]) * inv_det).clamp(0.0, 255.0);
        }
    }
    (e0, e1)
}

fn encode_bc7_mode6_block_with_err(pixels: &[[u8; 4]; 16]) -> ([u8; 16], u64) {
    // Convert to float & compute mean + bounding box
    let mut pf = [[0.0f32; 4]; 16];
    let mut mean = [0.0f32; 4];
    let mut bmin = [255.0f32; 4];
    let mut bmax = [0.0f32; 4];
    for i in 0..16 {
        for c in 0..4 {
            let v = pixels[i][c] as f32;
            pf[i][c] = v;
            mean[c] += v;
            if v < bmin[c] {
                bmin[c] = v;
            }
            if v > bmax[c] {
                bmax[c] = v;
            }
        }
    }
    for c in 0..4 {
        mean[c] *= 1.0 / 16.0;
    }

    // Fast path for flat constant block
    let is_const = (0..4).all(|c| bmin[c] == bmax[c]);
    let mut init_pairs: Vec<([f32; 4], [f32; 4])> = Vec::with_capacity(2);
    if is_const {
        init_pairs.push((bmin, bmax));
    } else {
        // Candidate 1: 4D PCA principal axis projection + iterative LS
        let mut cov = [[0.0f32; 4]; 4];
        for i in 0..16 {
            let d = [
                pf[i][0] - mean[0],
                pf[i][1] - mean[1],
                pf[i][2] - mean[2],
                pf[i][3] - mean[3],
            ];
            for r in 0..4 {
                for c in 0..4 {
                    cov[r][c] += d[r] * d[c];
                }
            }
        }
        let mut axis = [
            bmax[0] - bmin[0] + 0.01,
            bmax[1] - bmin[1] + 0.01,
            bmax[2] - bmin[2] + 0.01,
            bmax[3] - bmin[3] + 0.01,
        ];
        for _ in 0..8 {
            let mut nxt = [0.0f32; 4];
            for r in 0..4 {
                nxt[r] = cov[r][0] * axis[0]
                    + cov[r][1] * axis[1]
                    + cov[r][2] * axis[2]
                    + cov[r][3] * axis[3];
            }
            let norm = (nxt[0] * nxt[0] + nxt[1] * nxt[1] + nxt[2] * nxt[2] + nxt[3] * nxt[3]).sqrt();
            if norm < 1e-6 {
                break;
            }
            for c in 0..4 {
                axis[c] = nxt[c] / norm;
            }
        }
        let mut tmin = f32::MAX;
        let mut tmax = f32::MIN;
        for i in 0..16 {
            let t = (pf[i][0] - mean[0]) * axis[0]
                + (pf[i][1] - mean[1]) * axis[1]
                + (pf[i][2] - mean[2]) * axis[2]
                + (pf[i][3] - mean[3]) * axis[3];
            if t < tmin {
                tmin = t;
            }
            if t > tmax {
                tmax = t;
            }
        }
        let pca0 = [
            (mean[0] + tmin * axis[0]).clamp(0.0, 255.0),
            (mean[1] + tmin * axis[1]).clamp(0.0, 255.0),
            (mean[2] + tmin * axis[2]).clamp(0.0, 255.0),
            (mean[3] + tmin * axis[3]).clamp(0.0, 255.0),
        ];
        let pca1 = [
            (mean[0] + tmax * axis[0]).clamp(0.0, 255.0),
            (mean[1] + tmax * axis[1]).clamp(0.0, 255.0),
            (mean[2] + tmax * axis[2]).clamp(0.0, 255.0),
            (mean[3] + tmax * axis[3]).clamp(0.0, 255.0),
        ];
        init_pairs.push(refine_endpoints_ls(&pf, pca0, pca1));

        // Candidate 2: Min/Max bounding box corners + iterative LS
        init_pairs.push(refine_endpoints_ls(&pf, bmin, bmax));
    }

    let mut best_err = u64::MAX;
    let mut best_q0 = [0u8; 4];
    let mut best_q1 = [0u8; 4];
    let mut best_p0 = 0u8;
    let mut best_p1 = 0u8;
    let mut best_idxs = [0u8; 16];

    for (fe0, fe1) in init_pairs {
        for p0 in 0u8..2 {
            let mut q0 = [0u8; 4];
            for c in 0..4 {
                q0[c] = (((fe0[c] - p0 as f32) * 0.5).round().clamp(0.0, 127.0)) as u8;
            }
            for p1 in 0u8..2 {
                let mut q1 = [0u8; 4];
                for c in 0..4 {
                    q1[c] = (((fe1[c] - p1 as f32) * 0.5).round().clamp(0.0, 127.0)) as u8;
                }
                let (err, idxs) = eval_mode6_candidate(pixels, q0, q1, p0, p1);
                if err < best_err {
                    best_err = err;
                    best_q0 = q0;
                    best_q1 = q1;
                    best_p0 = p0;
                    best_p1 = p1;
                    best_idxs = idxs;
                }
            }
        }
    }

    // 1-pass greedy +/-1 endpoint coordinate polish for razor-sharp text & edges
    if best_err > 0 {
        for c in 0..4 {
            for delta in [-1i16, 1i16] {
                let n0 = (best_q0[c] as i16 + delta).clamp(0, 127) as u8;
                if n0 != best_q0[c] {
                    let mut cand = best_q0;
                    cand[c] = n0;
                    let (err, idxs) = eval_mode6_candidate(pixels, cand, best_q1, best_p0, best_p1);
                    if err < best_err {
                        best_err = err;
                        best_q0 = cand;
                        best_idxs = idxs;
                    }
                }
                let n1 = (best_q1[c] as i16 + delta).clamp(0, 127) as u8;
                if n1 != best_q1[c] {
                    let mut cand = best_q1;
                    cand[c] = n1;
                    let (err, idxs) = eval_mode6_candidate(pixels, best_q0, cand, best_p0, best_p1);
                    if err < best_err {
                        best_err = err;
                        best_q1 = cand;
                        best_idxs = idxs;
                    }
                }
            }
        }
    }

    // Enforce Mode 6 anchor constraint: pixel 0 index MSB must be 0 (idx[0] in 0..=7)
    if best_idxs[0] >= 8 {
        std::mem::swap(&mut best_q0, &mut best_q1);
        std::mem::swap(&mut best_p0, &mut best_p1);
        for idx in &mut best_idxs {
            *idx = 15 - *idx;
        }
    }

    let mut bw = BitWriter128::new();
    bw.write(1u32 << 6, 7); // Mode 6: 0000001
    bw.write(best_q0[0] as u32, 7);
    bw.write(best_q1[0] as u32, 7);
    bw.write(best_q0[1] as u32, 7);
    bw.write(best_q1[1] as u32, 7);
    bw.write(best_q0[2] as u32, 7);
    bw.write(best_q1[2] as u32, 7);
    bw.write(best_q0[3] as u32, 7);
    bw.write(best_q1[3] as u32, 7);
    bw.write(best_p0 as u32, 1);
    bw.write(best_p1 as u32, 1);
    bw.write(best_idxs[0] as u32, 3); // Anchor index (3 bits)
    for i in 1..16 {
        bw.write(best_idxs[i] as u32, 4);
    }
    (bw.finish(), best_err)
}

/// Mode 5 encoder (7-bit RGB + 2-bit color indices, INDEPENDENT 8-bit Alpha + 2-bit alpha indices).
/// Eliminates drop-shadow / transparent-edge artifacts where RGB and Alpha are not collinear!
fn encode_bc7_mode5_block_with_err(pixels: &[[u8; 4]; 16]) -> ([u8; 16], u64) {
    // 1) Independent 1D Alpha endpoints (8-bit exact!) + 2-bit indices
    let mut a_min = 255u8;
    let mut a_max = 0u8;
    for p in pixels {
        if p[3] < a_min {
            a_min = p[3];
        }
        if p[3] > a_max {
            a_max = p[3];
        }
    }
    let mut ae0 = a_min as f32;
    let mut ae1 = a_max as f32;
    for _ in 0..3 {
        let da = ae1 - ae0;
        if da.abs() < 1e-4 {
            break;
        }
        let mut a00 = 0.0f32;
        let mut a01 = 0.0f32;
        let mut a11 = 0.0f32;
        let mut b0 = 0.0f32;
        let mut b1 = 0.0f32;
        for p in pixels {
            let t = ((p[3] as f32 - ae0) / da).clamp(0.0, 1.0);
            let k = (t * 3.0 + 0.5) as usize;
            let w = (BC7_WEIGHTS_2[k.min(3)] as f32) * (1.0 / 64.0);
            let omw = 1.0 - w;
            a00 += omw * omw;
            a01 += omw * w;
            a11 += w * w;
            b0 += omw * p[3] as f32;
            b1 += w * p[3] as f32;
        }
        let det = a00 * a11 - a01 * a01;
        if det.abs() < 1e-5 {
            break;
        }
        ae0 = ((a11 * b0 - a01 * b1) / det).clamp(0.0, 255.0);
        ae1 = ((a00 * b1 - a01 * b0) / det).clamp(0.0, 255.0);
    }
    let mut qa0 = ae0.round().clamp(0.0, 255.0) as u8;
    let mut qa1 = ae1.round().clamp(0.0, 255.0) as u8;
    let eval_alpha = |a0: u8, a1: u8| -> (u64, [u8; 16]) {
        let pal = [
            bc7_interp(a0, a1, BC7_WEIGHTS_2[0]) as i32,
            bc7_interp(a0, a1, BC7_WEIGHTS_2[1]) as i32,
            bc7_interp(a0, a1, BC7_WEIGHTS_2[2]) as i32,
            bc7_interp(a0, a1, BC7_WEIGHTS_2[3]) as i32,
        ];
        let mut tot = 0u64;
        let mut idxs = [0u8; 16];
        for i in 0..16 {
            let pa = pixels[i][3] as i32;
            let mut bk = 0u8;
            let mut be = i32::MAX;
            for k in 0..4 {
                let d = pa - pal[k];
                let e = (d * d * 3) >> 1;
                if e < be {
                    be = e;
                    bk = k as u8;
                }
            }
            idxs[i] = bk;
            tot += be as u64;
        }
        (tot, idxs)
    };
    let (mut a_err, mut a_idxs) = eval_alpha(qa0, qa1);
    let (a_err_mm, a_idxs_mm) = eval_alpha(a_min, a_max);
    if a_err_mm < a_err {
        qa0 = a_min;
        qa1 = a_max;
        a_err = a_err_mm;
        a_idxs = a_idxs_mm;
    }

    // 2) Independent 3D RGB endpoints (7-bit) + 2-bit indices via 3D PCA + LS
    let mut mean = [0.0f32; 3];
    let mut bmin = [255.0f32; 3];
    let mut bmax = [0.0f32; 3];
    for p in pixels {
        for c in 0..3 {
            let v = p[c] as f32;
            mean[c] += v * (1.0 / 16.0);
            if v < bmin[c] {
                bmin[c] = v;
            }
            if v > bmax[c] {
                bmax[c] = v;
            }
        }
    }
    let mut cov = [[0.0f32; 3]; 3];
    for p in pixels {
        let d = [p[0] as f32 - mean[0], p[1] as f32 - mean[1], p[2] as f32 - mean[2]];
        for r in 0..3 {
            for c in 0..3 {
                cov[r][c] += d[r] * d[c];
            }
        }
    }
    let mut axis = [bmax[0] - bmin[0] + 0.01, bmax[1] - bmin[1] + 0.01, bmax[2] - bmin[2] + 0.01];
    for _ in 0..8 {
        let nxt = [
            cov[0][0] * axis[0] + cov[0][1] * axis[1] + cov[0][2] * axis[2],
            cov[1][0] * axis[0] + cov[1][1] * axis[1] + cov[1][2] * axis[2],
            cov[2][0] * axis[0] + cov[2][1] * axis[1] + cov[2][2] * axis[2],
        ];
        let norm = (nxt[0] * nxt[0] + nxt[1] * nxt[1] + nxt[2] * nxt[2]).sqrt();
        if norm < 1e-6 {
            break;
        }
        axis = [nxt[0] / norm, nxt[1] / norm, nxt[2] / norm];
    }
    let mut tmin = f32::MAX;
    let mut tmax = f32::MIN;
    for p in pixels {
        let t = (p[0] as f32 - mean[0]) * axis[0]
            + (p[1] as f32 - mean[1]) * axis[1]
            + (p[2] as f32 - mean[2]) * axis[2];
        if t < tmin {
            tmin = t;
        }
        if t > tmax {
            tmax = t;
        }
    }
    let mut c0 = [
        (mean[0] + tmin * axis[0]).clamp(0.0, 255.0),
        (mean[1] + tmin * axis[1]).clamp(0.0, 255.0),
        (mean[2] + tmin * axis[2]).clamp(0.0, 255.0),
    ];
    let mut c1 = [
        (mean[0] + tmax * axis[0]).clamp(0.0, 255.0),
        (mean[1] + tmax * axis[1]).clamp(0.0, 255.0),
        (mean[2] + tmax * axis[2]).clamp(0.0, 255.0),
    ];
    for _ in 0..4 {
        let d = [c1[0] - c0[0], c1[1] - c0[1], c1[2] - c0[2]];
        let denom = d[0] * d[0] + d[1] * d[1] + d[2] * d[2];
        if denom < 1e-6 {
            break;
        }
        let inv = 1.0 / denom;
        let mut a00 = 0.0f32;
        let mut a01 = 0.0f32;
        let mut a11 = 0.0f32;
        let mut b0 = [0.0f32; 3];
        let mut b1 = [0.0f32; 3];
        for p in pixels {
            let t = (((p[0] as f32 - c0[0]) * d[0]
                + (p[1] as f32 - c0[1]) * d[1]
                + (p[2] as f32 - c0[2]) * d[2])
                * inv)
                .clamp(0.0, 1.0);
            let k = (t * 3.0 + 0.5) as usize;
            let w = (BC7_WEIGHTS_2[k.min(3)] as f32) * (1.0 / 64.0);
            let omw = 1.0 - w;
            a00 += omw * omw;
            a01 += omw * w;
            a11 += w * w;
            for c in 0..3 {
                b0[c] += omw * p[c] as f32;
                b1[c] += w * p[c] as f32;
            }
        }
        let det = a00 * a11 - a01 * a01;
        if det.abs() < 1e-5 {
            break;
        }
        let inv_det = 1.0 / det;
        for c in 0..3 {
            c0[c] = ((a11 * b0[c] - a01 * b1[c]) * inv_det).clamp(0.0, 255.0);
            c1[c] = ((a00 * b1[c] - a01 * b0[c]) * inv_det).clamp(0.0, 255.0);
        }
    }

    let eval_rgb = |q0: [u8; 3], q1: [u8; 3]| -> (u64, [u8; 16]) {
        let e0 = [
            bc7_unquantize(q0[0] as u32, 7),
            bc7_unquantize(q0[1] as u32, 7),
            bc7_unquantize(q0[2] as u32, 7),
        ];
        let e1 = [
            bc7_unquantize(q1[0] as u32, 7),
            bc7_unquantize(q1[1] as u32, 7),
            bc7_unquantize(q1[2] as u32, 7),
        ];
        let mut pal = [[0i32; 3]; 4];
        for k in 0..4 {
            let w = BC7_WEIGHTS_2[k];
            for c in 0..3 {
                pal[k][c] = bc7_interp(e0[c], e1[c], w) as i32;
            }
        }
        let mut tot = 0u64;
        let mut idxs = [0u8; 16];
        for i in 0..16 {
            let pr = pixels[i][0] as i32;
            let pg = pixels[i][1] as i32;
            let pb = pixels[i][2] as i32;
            let mut bk = 0u8;
            let mut be = i32::MAX;
            for k in 0..4 {
                let dr = pr - pal[k][0];
                let dg = pg - pal[k][1];
                let db = pb - pal[k][2];
                let e = dr * dr + dg * dg + db * db;
                if e < be {
                    be = e;
                    bk = k as u8;
                }
            }
            idxs[i] = bk;
            tot += be as u64;
        }
        (tot, idxs)
    };

    let quant7 = |f: f32| -> u8 { ((f * (127.0 / 255.0)).round().clamp(0.0, 127.0)) as u8 };
    let mut qc0 = [quant7(c0[0]), quant7(c0[1]), quant7(c0[2])];
    let mut qc1 = [quant7(c1[0]), quant7(c1[1]), quant7(c1[2])];
    let (mut c_err, mut c_idxs) = eval_rgb(qc0, qc1);

    let bq0 = [quant7(bmin[0]), quant7(bmin[1]), quant7(bmin[2])];
    let bq1 = [quant7(bmax[0]), quant7(bmax[1]), quant7(bmax[2])];
    let (be, bi) = eval_rgb(bq0, bq1);
    if be < c_err {
        c_err = be;
        qc0 = bq0;
        qc1 = bq1;
        c_idxs = bi;
    }

    // Enforce Mode 5 anchor constraints independently for color & alpha (pixel 0 index in 0..=1)
    if c_idxs[0] >= 2 {
        std::mem::swap(&mut qc0, &mut qc1);
        for idx in &mut c_idxs {
            *idx = 3 - *idx;
        }
    }
    if a_idxs[0] >= 2 {
        std::mem::swap(&mut qa0, &mut qa1);
        for idx in &mut a_idxs {
            *idx = 3 - *idx;
        }
    }

    let mut bw = BitWriter128::new();
    bw.write(1u32 << 5, 6); // Mode 5: 000001
    bw.write(0, 2);         // Rotation = 0
    bw.write(qc0[0] as u32, 7);
    bw.write(qc1[0] as u32, 7);
    bw.write(qc0[1] as u32, 7);
    bw.write(qc1[1] as u32, 7);
    bw.write(qc0[2] as u32, 7);
    bw.write(qc1[2] as u32, 7);
    bw.write(qa0 as u32, 8);
    bw.write(qa1 as u32, 8);
    bw.write(c_idxs[0] as u32, 1); // Color anchor (1 bit)
    for i in 1..16 {
        bw.write(c_idxs[i] as u32, 2);
    }
    bw.write(a_idxs[0] as u32, 1); // Alpha anchor (1 bit)
    for i in 1..16 {
        bw.write(a_idxs[i] as u32, 2);
    }
    (bw.finish(), c_err + a_err)
}

fn encode_bc7_block_best(pixels: &[[u8; 4]; 16]) -> [u8; 16] {
    let (blk6, err6) = encode_bc7_mode6_block_with_err(pixels);
    if err6 <= 128 {
        return blk6;
    }
    // Check if alpha varies within this block; if so, Mode 5 (separate RGB & Alpha) often wins dramatically!
    let a0 = pixels[0][3];
    let has_alpha_var = pixels.iter().any(|p| p[3] != a0);
    if has_alpha_var {
        let (blk5, err5) = encode_bc7_mode5_block_with_err(pixels);
        if err5 < err6 {
            return blk5;
        }
    }
    blk6
}

fn encode_bc7_mip(rgba_premult: &[u8], width: usize, height: usize) -> Vec<u8> {
    let bx = ((width + 3) / 4).max(1);
    let by = ((height + 3) / 4).max(1);
    let mut out = Vec::with_capacity(bx * by * 16);
    for ty in 0..by {
        for tx in 0..bx {
            let mut blk = [[0u8; 4]; 16];
            for py in 0..4 {
                let y = (ty * 4 + py).min(height - 1);
                for px in 0..4 {
                    let x = (tx * 4 + px).min(width - 1);
                    let src = (y * width + x) * 4;
                    blk[py * 4 + px] = [
                        rgba_premult[src],
                        rgba_premult[src + 1],
                        rgba_premult[src + 2],
                        rgba_premult[src + 3],
                    ];
                }
            }
            out.extend_from_slice(&encode_bc7_block_best(&blk));
        }
    }
    out
}

fn premultiply_rgba8(straight: &[u8]) -> Vec<u8> {
    let mut out = vec![0u8; straight.len()];
    for i in (0..straight.len()).step_by(4) {
        let a = straight[i + 3] as u32;
        if a == 0 {
            continue;
        } else if a == 255 {
            out[i..i + 4].copy_from_slice(&straight[i..i + 4]);
        } else {
            out[i] = ((straight[i] as u32 * a + 127) / 255) as u8;
            out[i + 1] = ((straight[i + 1] as u32 * a + 127) / 255) as u8;
            out[i + 2] = ((straight[i + 2] as u32 * a + 127) / 255) as u8;
            out[i + 3] = a as u8;
        }
    }
    out
}

fn unpremultiply_rgba8(premult: &[u8]) -> Vec<u8> {
    let mut out = vec![0u8; premult.len()];
    for i in (0..premult.len()).step_by(4) {
        let a = premult[i + 3] as u32;
        if a == 0 {
            continue;
        } else if a == 255 {
            out[i..i + 4].copy_from_slice(&premult[i..i + 4]);
        } else {
            out[i] = ((premult[i] as u32 * 255 + a / 2) / a).min(255) as u8;
            out[i + 1] = ((premult[i + 1] as u32 * 255 + a / 2) / a).min(255) as u8;
            out[i + 2] = ((premult[i + 2] as u32 * 255 + a / 2) / a).min(255) as u8;
            out[i + 3] = a as u8;
        }
    }
    out
}

/// High-precision fractional area box filter on premultiplied RGBA8 (handles odd dims cleanly).
fn downsample_rgba8_area(src: &[u8], sw: usize, sh: usize, dw: usize, dh: usize) -> Vec<u8> {
    if sw == dw && sh == dh {
        return src.to_vec();
    }
    let mut out = vec![0u8; dw * dh * 4];
    let sx_scale = sw as f32 / dw as f32;
    let sy_scale = sh as f32 / dh as f32;
    for dy in 0..dh {
        let y0 = dy as f32 * sy_scale;
        let y1 = (dy + 1) as f32 * sy_scale;
        let iy0 = y0.floor() as usize;
        let iy1 = (y1.ceil() as usize).min(sh);
        for dx in 0..dw {
            let x0 = dx as f32 * sx_scale;
            let x1 = (dx + 1) as f32 * sx_scale;
            let ix0 = x0.floor() as usize;
            let ix1 = (x1.ceil() as usize).min(sw);
            let mut acc = [0.0f32; 4];
            let mut wsum = 0.0f32;
            for sy in iy0..iy1 {
                let wy = ((sy + 1) as f32).min(y1) - (sy as f32).max(y0);
                if wy <= 0.0 {
                    continue;
                }
                for sx in ix0..ix1 {
                    let wx = ((sx + 1) as f32).min(x1) - (sx as f32).max(x0);
                    if wx <= 0.0 {
                        continue;
                    }
                    let w = wx * wy;
                    let off = (sy * sw + sx) * 4;
                    acc[0] += src[off] as f32 * w;
                    acc[1] += src[off + 1] as f32 * w;
                    acc[2] += src[off + 2] as f32 * w;
                    acc[3] += src[off + 3] as f32 * w;
                    wsum += w;
                }
            }
            let dst = (dy * dw + dx) * 4;
            if wsum > 0.0 {
                let inv = 1.0 / wsum;
                let a = (acc[3] * inv).round().clamp(0.0, 255.0) as u8;
                // Keep premultiplied invariant RGB <= A
                out[dst] = ((acc[0] * inv).round().clamp(0.0, a as f32)) as u8;
                out[dst + 1] = ((acc[1] * inv).round().clamp(0.0, a as f32)) as u8;
                out[dst + 2] = ((acc[2] * inv).round().clamp(0.0, a as f32)) as u8;
                out[dst + 3] = a;
            }
        }
    }
    out
}

fn parse_dx10_bc7_header(dds: &[u8]) -> Result<(usize, usize, usize, u32), String> {
    if dds.len() < 148 || &dds[0..4] != b"DDS " {
        return Err("Not a valid DX10 DDS file".into());
    }
    let height = read_u32_le(dds, 12)? as usize;
    let width = read_u32_le(dds, 16)? as usize;
    let mip_count = (read_u32_le(dds, 28)? as usize).max(1);
    if &dds[84..88] != b"DX10" {
        return Err(format!("DDS is not DX10 (fourcc={:?})", &dds[84..88]));
    }
    let dxgi = read_u32_le(dds, 128)?;
    if dxgi != 98 && dxgi != 99 {
        return Err(format!("Unsupported DXGI format {} (expected BC7_UNORM 98/99)", dxgi));
    }
    Ok((width, height, mip_count, dxgi))
}

fn decode_single_bc7_dds(
    in_dds: &Path,
    out_rgba: &Path,
    straight: bool,
    target_mip: usize,
) -> Result<serde_json::Value, String> {
    let raw = fs::read(in_dds).map_err(|e| format!("Failed reading {}: {}", in_dds.display(), e))?;
    let (w, h, mips, dxgi) = parse_dx10_bc7_header(&raw)?;
    if target_mip >= mips {
        return Err(format!("Requested mip {} out of range (mip_count={})", target_mip, mips));
    }
    let mut off = 148usize;
    let mut mw = w;
    let mut mh = h;
    for lv in 0..target_mip {
        let bx = ((mw + 3) / 4).max(1);
        let by = ((mh + 3) / 4).max(1);
        off += bx * by * 16;
        mw = (mw / 2).max(1);
        mh = (mh / 2).max(1);
        let _ = lv;
    }
    let bx = ((mw + 3) / 4).max(1);
    let by = ((mh + 3) / 4).max(1);
    let sz = bx * by * 16;
    if off + sz > raw.len() {
        return Err(format!("DDS truncated at mip {}", target_mip));
    }
    let decoded = decode_bc7_mip(&raw[off..off + sz], mw, mh)?;
    let final_rgba = if straight { unpremultiply_rgba8(&decoded) } else { decoded };
    atomic_write_file(out_rgba, &final_rgba)?;
    Ok(serde_json::json!({
        "ok": true,
        "width": mw,
        "height": mh,
        "mip_count": mips,
        "dxgi_format": dxgi,
        "bytes": final_rgba.len(),
    }))
}

#[derive(Debug, Deserialize)]
struct DecodeBc7Entry {
    in_dds: String,
    out_rgba: String,
    #[serde(default = "default_true")]
    straight: bool,
    #[serde(default)]
    mip: usize,
}

#[derive(Debug, Deserialize)]
struct EncodeBc7Entry {
    orig_dds: String,
    #[serde(default)]
    orig_hdr: Option<String>,
    rgba_path: String,
    width: usize,
    height: usize,
    out_dds: String,
    #[serde(default)]
    out_hdr: Option<String>,
    #[serde(default = "default_true")]
    premultiply: bool,
}

fn default_true() -> bool {
    true
}

fn cmd_decode_bc7_batch(manifest_path: &Path) -> Result<serde_json::Value, String> {
    let raw = fs::read_to_string(manifest_path)
        .map_err(|e| format!("Failed reading decode manifest: {}", e))?;
    let entries: Vec<DecodeBc7Entry> =
        serde_json::from_str(&raw).map_err(|e| format!("Invalid decode manifest JSON: {}", e))?;
    let mut results = Vec::with_capacity(entries.len());
    for entry in &entries {
        let info = decode_single_bc7_dds(
            Path::new(&entry.in_dds),
            Path::new(&entry.out_rgba),
            entry.straight,
            entry.mip,
        )?;
        results.push(serde_json::json!({
            "in_dds": entry.in_dds,
            "out_rgba": entry.out_rgba,
            "width": info["width"],
            "height": info["height"],
            "mip_count": info["mip_count"],
        }));
    }
    Ok(serde_json::json!({
        "ok": true,
        "decoded_count": results.len(),
        "items": results,
    }))
}

fn cmd_encode_bc7_batch(manifest_path: &Path) -> Result<serde_json::Value, String> {
    let raw = fs::read_to_string(manifest_path)
        .map_err(|e| format!("Failed reading encode manifest: {}", e))?;
    let entries: Vec<EncodeBc7Entry> =
        serde_json::from_str(&raw).map_err(|e| format!("Invalid encode manifest JSON: {}", e))?;
    let mut encoded_count = 0usize;
    let mut headers_encoded = 0usize;

    for entry in &entries {
        let orig_dds = fs::read(&entry.orig_dds)
            .map_err(|e| format!("Failed reading orig_dds {}: {}", entry.orig_dds, e))?;
        let (w, h, mip_count, _dxgi) = parse_dx10_bc7_header(&orig_dds)?;
        if w != entry.width || h != entry.height {
            return Err(format!(
                "Dimension mismatch for {}: header={}x{}, manifest={}x{}",
                entry.orig_dds, w, h, entry.width, entry.height
            ));
        }
        let rgba_in = fs::read(&entry.rgba_path)
            .map_err(|e| format!("Failed reading rgba {}: {}", entry.rgba_path, e))?;
        if rgba_in.len() != w * h * 4 {
            return Err(format!(
                "RGBA byte size mismatch for {}: got {}, expected {}",
                entry.rgba_path,
                rgba_in.len(),
                w * h * 4
            ));
        }

        let mip0_premult = if entry.premultiply {
            premultiply_rgba8(&rgba_in)
        } else {
            rgba_in
        };

        // Build full premultiplied RGBA mip chain AND BC7 Mode 6 encoded mip chain
        let mut rgba_mips: Vec<Vec<u8>> = Vec::with_capacity(mip_count);
        let mut bc7_mips: Vec<Vec<u8>> = Vec::with_capacity(mip_count);
        let mut mw = w;
        let mut mh = h;
        for lv in 0..mip_count {
            let cur_rgba = if lv == 0 {
                mip0_premult.clone()
            } else {
                downsample_rgba8_area(&mip0_premult, w, h, mw, mh)
            };
            let cur_bc7 = encode_bc7_mip(&cur_rgba, mw, mh);
            rgba_mips.push(cur_rgba);
            bc7_mips.push(cur_bc7);
            mw = (mw / 2).max(1);
            mh = (mh / 2).max(1);
        }

        let total_bc7_bytes: usize = bc7_mips.iter().map(|m| m.len()).sum();
        if 148 + total_bc7_bytes != orig_dds.len() {
            return Err(format!(
                "Encoded BC7 DDS size mismatch for {}: {} != orig {}",
                entry.orig_dds,
                148 + total_bc7_bytes,
                orig_dds.len()
            ));
        }

        let mut out_dds_buf = Vec::with_capacity(orig_dds.len());
        out_dds_buf.extend_from_slice(&orig_dds[..148]);
        for m in &bc7_mips {
            out_dds_buf.extend_from_slice(m);
        }
        atomic_write_file(Path::new(&entry.out_dds), &out_dds_buf)?;
        encoded_count += 1;

        // Rebuild companion .dds.header if present (PoE2 embeds uncompressed premultiplied RGBA8 tail mips!)
        if let (Some(ref orig_hdr_s), Some(ref out_hdr_s)) = (&entry.orig_hdr, &entry.out_hdr) {
            if !orig_hdr_s.is_empty() && !out_hdr_s.is_empty() {
                let orig_hdr = fs::read(orig_hdr_s)
                    .map_err(|e| format!("Failed reading orig_hdr {}: {}", orig_hdr_s, e))?;
                if orig_hdr.len() > 156 && &orig_hdr[28..32] == b"DDS " {
                    let hdr_mip_count = (read_u32_le(&orig_hdr, 28 + 28)? as usize).max(1);
                    if hdr_mip_count <= mip_count {
                        let start_lv = mip_count - hdr_mip_count;
                        let tail_rgba_len: usize =
                            rgba_mips[start_lv..].iter().map(|m| m.len()).sum();
                        let tail_bc7_len: usize =
                            bc7_mips[start_lv..].iter().map(|m| m.len()).sum();
                        let is_dx10_hdr = orig_hdr.len() > 176 && &orig_hdr[28 + 84..28 + 88] == b"DX10";

                        let rebuilt: Option<Vec<u8>> = if !is_dx10_hdr && 156 + tail_rgba_len == orig_hdr.len() {
                            // Standard PoE2 1.0 .dds.header: 28B prefix + 128B legacy RGBA8 DDS header + premult RGBA8 tail mips
                            let mut hb = Vec::with_capacity(orig_hdr.len());
                            hb.extend_from_slice(&orig_hdr[..156]);
                            for m in &rgba_mips[start_lv..] {
                                hb.extend_from_slice(m);
                            }
                            Some(hb)
                        } else if is_dx10_hdr && 176 + tail_bc7_len == orig_hdr.len() {
                            let mut hb = Vec::with_capacity(orig_hdr.len());
                            hb.extend_from_slice(&orig_hdr[..176]);
                            for m in &bc7_mips[start_lv..] {
                                hb.extend_from_slice(m);
                            }
                            Some(hb)
                        } else if 156 + tail_bc7_len == orig_hdr.len() {
                            let mut hb = Vec::with_capacity(orig_hdr.len());
                            hb.extend_from_slice(&orig_hdr[..156]);
                            for m in &bc7_mips[start_lv..] {
                                hb.extend_from_slice(m);
                            }
                            Some(hb)
                        } else {
                            None
                        };

                        if let Some(hb) = rebuilt {
                            if hb.len() != orig_hdr.len() {
                                return Err(format!(
                                    "Header size mismatch for {}: {} != {}",
                                    orig_hdr_s,
                                    hb.len(),
                                    orig_hdr.len()
                                ));
                            }
                            atomic_write_file(Path::new(out_hdr_s), &hb)?;
                            headers_encoded += 1;
                        }
                    }
                }
            }
        }
    }

    Ok(serde_json::json!({
        "ok": true,
        "encoded_count": encoded_count,
        "headers_encoded": headers_encoded,
    }))
}

fn parse_arg(args: &[String], flag: &str) -> Option<String> {
    args.windows(2).find(|w| w[0] == flag).map(|w| w[1].clone())
}

fn has_flag(args: &[String], flag: &str) -> bool {
    args.iter().any(|a| a == flag)
}

fn run() -> Result<serde_json::Value, String> {
    let args: Vec<String> = env::args().collect();
    if args.len() < 2 {
        return Err("Usage: poe2lab_bundle_tool <inspect|extract|list-paths|apply|apply-vfx|restore-vfx|apply-global-zh|restore|undo|decode-bc7-dds|decode-bc7-batch|encode-bc7-batch> ...".into());
    }
    let cmd = args[1].as_str();

    // Standalone BC7 subcommands (do not require --game)
    match cmd {
        "decode-bc7-dds" => {
            let in_dds = PathBuf::from(parse_arg(&args, "--in").ok_or("Missing --in <orig.dds>")?);
            let out_rgba = PathBuf::from(parse_arg(&args, "--out").ok_or("Missing --out <out.rgba>")?);
            let straight = !has_flag(&args, "--raw");
            let mip: usize = parse_arg(&args, "--mip")
                .and_then(|s| s.parse().ok())
                .unwrap_or(0);
            return decode_single_bc7_dds(&in_dds, &out_rgba, straight, mip);
        }
        "decode-bc7-batch" => {
            let manifest = PathBuf::from(parse_arg(&args, "--manifest").ok_or("Missing --manifest <json>")?);
            return cmd_decode_bc7_batch(&manifest);
        }
        "encode-bc7-batch" => {
            let manifest = PathBuf::from(parse_arg(&args, "--manifest").ok_or("Missing --manifest <json>")?);
            return cmd_encode_bc7_batch(&manifest);
        }
        _ => {}
    }

    let game_dir = PathBuf::from(parse_arg(&args, "--game").ok_or("Missing --game <dir>")?);
    let backup_dir = PathBuf::from(
        parse_arg(&args, "--backup-dir")
            .unwrap_or_else(|| game_dir.join(".poe2lab_price_backup").to_string_lossy().into_owned()),
    );

    match cmd {
        "undo" => install::undo(&detect_client(&game_dir)?, &backup_dir, parse_arg(&args, "--expected-index-sha").as_deref()),
        "inspect" => {
            let mut extra_probes: Vec<String> = Vec::new();
            if let Some(pf) = parse_arg(&args, "--probe-paths-file") {
                if let Ok(raw) = fs::read_to_string(&pf) {
                    let trimmed = raw.trim_start_matches('\u{feff}').trim();
                    if trimmed.starts_with('[') {
                        if let Ok(parsed) = serde_json::from_str::<Vec<String>>(trimmed) {
                            extra_probes.extend(parsed);
                        }
                    } else {
                        for line in trimmed.lines() {
                            let s = line.trim();
                            if !s.is_empty() {
                                extra_probes.push(s.to_string());
                            }
                        }
                    }
                }
            }
            cmd_inspect(&game_dir, &backup_dir, has_flag(&args, "--fast"), &extra_probes)
        }
        "extract" => {
            let out_dir = PathBuf::from(parse_arg(&args, "--out").ok_or("Missing --out <dir>")?);
            let mut paths: Vec<String> = Vec::new();
            if let Some(pf) = parse_arg(&args, "--paths-file") {
                let raw = fs::read_to_string(&pf)
                    .map_err(|e| format!("Failed reading --paths-file {}: {}", pf, e))?;
                let trimmed = raw.trim_start_matches('\u{feff}').trim();
                if trimmed.starts_with('[') {
                    let parsed: Vec<String> = serde_json::from_str(trimmed)
                        .map_err(|e| format!("Invalid JSON array in --paths-file {}: {}", pf, e))?;
                    for p in parsed {
                        let s = p.trim().to_string();
                        if !s.is_empty() {
                            paths.push(s);
                        }
                    }
                } else {
                    for line in trimmed.lines() {
                        let s = line.trim().to_string();
                        if !s.is_empty() {
                            paths.push(s);
                        }
                    }
                }
            }
            if let Some(paths_csv) = parse_arg(&args, "--paths") {
                for s in paths_csv.split(',') {
                    let t = s.trim().to_string();
                    if !t.is_empty() {
                        paths.push(t);
                    }
                }
            }
            if paths.is_empty() {
                return Err("Missing --paths-file <file> or --paths <csv> (no virtual paths provided)".into());
            }
            let skip_missing = has_flag(&args, "--skip-missing-bundles");
            let from_live = has_flag(&args, "--from-live");
            let from_zh_base = has_flag(&args, "--from-zh-base");
            cmd_extract_ext(&game_dir, &backup_dir, &out_dir, &paths, skip_missing, from_live, from_zh_base)
        }
        "apply" => {
            let stage_dir = PathBuf::from(parse_arg(&args, "--stage-dir").ok_or("Missing --stage-dir <dir>")?);
            let merge_mode = has_flag(&args, "--merge");
            let preserve_zh = has_flag(&args, "--preserve-zh");
            let meta_args = PatchMetaArgs {
                conflict_mode: parse_arg(&args, "--conflict-mode").unwrap_or_default(),
                join_last: has_flag(&args, "--join-last"),
                patch_engine_version: parse_arg(&args, "--patch-engine-version").unwrap_or_default(),
                app_version: parse_arg(&args, "--app-version").unwrap_or_default(),
                glossary_sha256: parse_arg(&args, "--glossary-sha").unwrap_or_default(),
                expected_index_sha: parse_arg(&args, "--expected-index-sha").unwrap_or_default(),
            };
            cmd_apply(&game_dir, &stage_dir, &backup_dir, merge_mode, preserve_zh, &meta_args)
        }
        "apply-global-zh" => {
            let mode = parse_arg(&args, "--mode").unwrap_or_else(|| "zh_cn_full".to_string());
            let slot = parse_arg(&args, "--slot").unwrap_or_else(|| "native_zhtw".to_string());
            let font = parse_arg(&args, "--font").unwrap_or_else(|| "cn_serif".to_string());
            let glossary = parse_arg(&args, "--glossary").map(PathBuf::from);
            let dump_base_dir = parse_arg(&args, "--dump-base-dir").map(PathBuf::from);
            let clear_price = has_flag(&args, "--clear-price");
            let skip_missing = has_flag(&args, "--skip-missing-bundles");
            let keep_en_item_names = has_flag(&args, "--keep-en-item-names");
            let meta_args = PatchMetaArgs {
                conflict_mode: parse_arg(&args, "--conflict-mode").unwrap_or_default(),
                join_last: false,
                patch_engine_version: parse_arg(&args, "--patch-engine-version").unwrap_or_default(),
                app_version: parse_arg(&args, "--app-version").unwrap_or_default(),
                glossary_sha256: parse_arg(&args, "--glossary-sha").unwrap_or_default(),
                expected_index_sha: parse_arg(&args, "--expected-index-sha").unwrap_or_default(),
            };
            cmd_apply_global_zh(
                &game_dir,
                &backup_dir,
                &mode,
                &slot,
                &font,
                glossary.as_deref(),
                dump_base_dir.as_deref(),
                clear_price,
                skip_missing,
                keep_en_item_names,
                &meta_args,
            )
        }
        "apply-vfx" => {
            let stage_dir = PathBuf::from(
                parse_arg(&args, "--staging")
                    .or_else(|| parse_arg(&args, "--stage-dir"))
                    .ok_or("Missing --staging <dir>")?,
            );
            let manifest_arg = parse_arg(&args, "--manifest").map(PathBuf::from);
            let eff_backup_dir = if parse_arg(&args, "--backup-dir").is_none() {
                if let Some(ref mp) = manifest_arg {
                    if mp
                        .file_name()
                        .and_then(|s| s.to_str())
                        .map(|n| n.eq_ignore_ascii_case("patch_state.json"))
                        .unwrap_or(false)
                    {
                        mp.parent().map(|p| p.to_path_buf()).unwrap_or(backup_dir.clone())
                    } else {
                        backup_dir.clone()
                    }
                } else {
                    backup_dir.clone()
                }
            } else {
                backup_dir.clone()
            };
            let merge_mode = has_flag(&args, "--merge");
            let meta_args = PatchMetaArgs {
                conflict_mode: parse_arg(&args, "--conflict-mode").unwrap_or_default(),
                join_last: false,
                patch_engine_version: parse_arg(&args, "--patch-engine-version").unwrap_or_default(),
                app_version: parse_arg(&args, "--app-version").unwrap_or_default(),
                glossary_sha256: String::new(),
                expected_index_sha: parse_arg(&args, "--expected-index-sha").unwrap_or_default(),
            };
            cmd_apply_vfx(
                &game_dir,
                &stage_dir,
                &eff_backup_dir,
                manifest_arg.as_deref(),
                merge_mode,
                &meta_args,
            )
        }
        "restore-vfx" => {
            let manifest_arg = parse_arg(&args, "--manifest").map(PathBuf::from);
            let eff_backup_dir = if parse_arg(&args, "--backup-dir").is_none() {
                if let Some(ref mp) = manifest_arg {
                    if mp
                        .file_name()
                        .and_then(|s| s.to_str())
                        .map(|n| n.eq_ignore_ascii_case("patch_state.json"))
                        .unwrap_or(false)
                    {
                        mp.parent().map(|p| p.to_path_buf()).unwrap_or(backup_dir.clone())
                    } else {
                        backup_dir.clone()
                    }
                } else {
                    backup_dir.clone()
                }
            } else {
                backup_dir.clone()
            };
            let expected_sha = parse_arg(&args, "--expected-index-sha");
            cmd_restore_vfx(&game_dir, &eff_backup_dir, manifest_arg.as_deref(), expected_sha.as_deref())
        }
        "list-paths" => {
            let prefix = parse_arg(&args, "--prefix").unwrap_or_default();
            let ext = parse_arg(&args, "--ext").unwrap_or_default();
            let limit: Option<usize> = match parse_arg(&args, "--limit") {
                Some(s) => Some(
                    s.parse::<usize>()
                        .map_err(|_| format!("Invalid --limit value '{}'", s))?,
                ),
                None => None,
            };
            let from_live = has_flag(&args, "--from-live");
            cmd_list_paths(&game_dir, &backup_dir, &prefix, &ext, limit, from_live)
        }
        "restore" => {
            if has_flag(&args, "--logical") {
                let sdir = parse_arg(&args, "--stage-dir").map(PathBuf::from);
                cmd_logical_restore(&game_dir, &backup_dir, sdir.as_deref())
            } else {
                cmd_restore(&game_dir, &backup_dir, has_flag(&args, "--force"))
            }
        }
        "restore-price" => {
            let expected_sha = parse_arg(&args, "--expected-index-sha");
            cmd_restore_price(&game_dir, &backup_dir, expected_sha.as_deref())
        }
        "restore-zh" => {
            let with_price = has_flag(&args, "--with-price");
            let expected_sha = parse_arg(&args, "--expected-index-sha");
            cmd_restore_zh(&game_dir, &backup_dir, with_price, expected_sha.as_deref())
        }
        _ => Err(format!("Unknown subcommand: {}", cmd)),
    }
}

static LAST_PANIC: Mutex<Option<String>> = Mutex::new(None);

fn main() {
    panic::set_hook(Box::new(|info| {
        let loc = info
            .location()
            .map(|l| format!("{}:{}:{}", l.file(), l.line(), l.column()))
            .unwrap_or_else(|| "unknown".into());
        let msg = format_panic_payload(info.payload());
        let full = format!("{} at {}", msg, loc);
        if let Ok(mut g) = LAST_PANIC.lock() {
            *g = Some(full.clone());
        }
        eprintln!("[poe2lab_bundle_tool panic] {}", full);
    }));

    let res = match panic::catch_unwind(run) {
        Ok(r) => r,
        Err(payload) => {
            let detail = LAST_PANIC
                .lock()
                .ok()
                .and_then(|g| g.clone())
                .unwrap_or_else(|| format_panic_payload(&*payload));
            Err(format!("Internal panic: {}", detail))
        }
    };

    match res {
        Ok(val) => {
            println!("{}", serde_json::to_string(&val).unwrap_or_else(|_| "{\"ok\":true}".into()));
        }
        Err(err) => {
            let out = serde_json::json!({"ok": false, "error": err});
            println!("{}", serde_json::to_string(&out).unwrap_or_else(|_| "{\"ok\":false}".into()));
            std::process::exit(1);
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_csd_all_three_rules() {
        let mut raw_gl = RawGlossaryJson::default();
        raw_gl.char_map.insert("榮".into(), "荣".into());
        raw_gl.char_map.insert("耀".into(), "耀".into());
        raw_gl.char_map.insert("傷".into(), "伤".into());
        raw_gl.var_len_phrases.insert("十字弓".into(), "战弩".into());
        let tmp = env::temp_dir().join("poe2lab_test_gl.json");
        let gl_json = serde_json::json!({
            "char_map": {"榮": "荣", "傷": "伤", "擊": "击"},
            "var_len_phrases": {"十字弓": "战弩"},
            "equal_len_phrases": {"換界石": "引路石"}
        });
        fs::write(&tmp, gl_json.to_string()).unwrap();
        let gl = Glossary::load(&tmp).unwrap();
        let _ = fs::remove_file(&tmp);

        let sample_csd = concat!(
            "description\r\n",
            "\t1 stat_both\r\n",
            "\t1\r\n",
            "\t\t# \"English {0}\"\r\n",
            "\tlang \"Traditional Chinese\"\r\n",
            "\t1\r\n",
            "\t\t# \"舊繁體 {0}\"\r\n",
            "\tlang \"Simplified Chinese\"\r\n",
            "\t1\r\n",
            "\t\t# \"官方简体 {0}\"\r\n",
            "\r\n",
            "description\r\n",
            "\t1 stat_tc_only\r\n",
            "\t1\r\n",
            "\t\t# \"English Crossbow {0}\"\r\n",
            "\tlang \"Traditional Chinese\"\r\n",
            "\t1\r\n",
            "\t\t# \"[Crossbow|十字弓]造成[Glory|榮耀]傷擊 {0}\" canonical_line\r\n",
            "\r\n",
            "description\r\n",
            "\t1 stat_sc_only\r\n",
            "\t1\r\n",
            "\t\t# \"English SC Only {0}\"\r\n",
            "\tlang \"Simplified Chinese\"\r\n",
            "\t1\r\n",
            "\t\t# \"仅简体描述 {0}\"\r\n",
        );
        let raw = encode_text_with_encoding(sample_csd, TextEncoding::Utf16LeBom);
        let (opt_out, st) = patch_csd_for_zh_cn(&raw, &gl).unwrap();
        assert_eq!(st.copied_sc, 1);
        assert_eq!(st.converted_tc, 1);
        assert_eq!(st.appended_tc, 1);
        let out_bytes = opt_out.unwrap();
        let (out_txt, enc) = detect_and_decode_text(&out_bytes).unwrap();
        assert_eq!(enc, TextEncoding::Utf16LeBom);
        assert!(out_txt.contains("\tlang \"Traditional Chinese\"\r\n\t1\r\n\t\t# \"官方简体 {0}\""));
        assert!(out_txt.contains("[Crossbow|战弩]造成[Glory|荣耀]伤击 {0}"));
        assert!(out_txt.contains("canonical_line"));
        assert!(out_txt.contains("\tlang \"Simplified Chinese\"\r\n\t1\r\n\t\t# \"仅简体描述 {0}\"\r\n\tlang \"Traditional Chinese\"\r\n\t1\r\n\t\t# \"仅简体描述 {0}\""));
    }

    #[test]
    fn test_real_passiveskills_and_core_files_if_present() {
        let gl_path = Path::new(r"C:\Users\公司\.gemini\antigravity\scratch\poe2-foundry-web\overlay_desktop\assets\poe2_t2s_glossary.json");
        let cdn_dir = Path::new(r"C:\Users\公司\.gemini\antigravity\brain\704dc0d2-a9cf-4e71-a833-5b30075422dc\scratch\loc_audit\cdn");
        if !gl_path.is_file() || !cdn_dir.is_dir() {
            return;
        }
        let gl = Glossary::load(gl_path).unwrap();

        // 1) passiveskills.datc64 (10,948 rows x 500 bytes, including tricky rid[] at off=327!)
        let en_ps = fs::read(cdn_dir.join(r"data\balance\passiveskills.datc64")).unwrap();
        let tc_ps = fs::read(cdn_dir.join(r"data\balance\tc_passiveskills.datc64")).unwrap();
        let (out_opt, st) = patch_datc64_for_zh_cn("passiveskills.datc64", &tc_ps, Some(&en_ps), &gl).unwrap();
        let out_ps = out_opt.expect("passiveskills must produce modified bytes");
        assert_eq!(st.scalar_cols, 2, "PassiveSkills must detect ONLY cols 50 & 76");
        assert_eq!(st.array_cols, 0, "PassiveSkills must have ZERO false-positive string[] arrays (off=327 is rid[]!)");
        assert!(st.cells_converted > 3000, "Expected >3000 converted cells, got {}", st.cells_converted);
        assert!(st.cells_exact_en > 100, "Expected >100 exact EN->CN passives, got {}", st.cells_exact_en);
        // Verify exact EN->CN substitutions AND untouched rid[] at off=327
        let orig_tbl = Datc64Table::parse(&tc_ps).unwrap();
        let new_tbl = Datc64Table::parse(&out_ps).unwrap();
        let en_tbl = Datc64Table::parse(&en_ps).unwrap();
        assert_eq!(orig_tbl.row_count, new_tbl.row_count);
        assert_eq!(orig_tbl.row_len, new_tbl.row_len);
        let mut saw_ci = false;
        let mut saw_deadeye = false;
        for r in 0..new_tbl.row_count {
            // Confirm rid[] at offset 327 was NOT touched at all!
            assert_eq!(orig_tbl.read_u64_cell(r, 327), new_tbl.read_u64_cell(r, 327));
            assert_eq!(orig_tbl.read_u64_cell(r, 335), new_tbl.read_u64_cell(r, 335));
            let en_nm = read_dat_utf16_str(en_tbl.var_data, en_tbl.read_u64_cell(r, 50)).unwrap_or_default();
            let new_nm = read_dat_utf16_str(new_tbl.var_data, new_tbl.read_u64_cell(r, 50)).unwrap_or_default();
            if en_nm == "Chaos Inoculation" {
                assert_eq!(new_nm, "异灵之体");
                saw_ci = true;
            }
            if en_nm == "Deadeye" {
                assert_eq!(new_nm, "锐眼");
                saw_deadeye = true;
            }
        }
        assert!(saw_ci && saw_deadeye);

        // 2) uisettings.traditional_chinese.xml (both cn_serif & noto_sc)
        let ui_xml = fs::read(cdn_dir.join(r"metadata\ui\uisettings.traditional_chinese.xml")).unwrap();
        for font in ["cn_serif", "noto_sc"] {
            let patched_xml = patch_uisettings_tc_xml(&ui_xml, font).unwrap();
            assert_eq!(&patched_xml[..2], &[0xFF, 0xFE], "Must preserve UTF-16LE BOM");
            let (txt, enc) = detect_and_decode_text(&patched_xml).unwrap();
            assert_eq!(enc, TextEncoding::Utf16LeBom);
            assert!(txt.contains("inherits=\"Metadata/UI/UISettings.xml\""));
            assert!(!txt.contains("msyh.ttf"), "Must NEVER reference missing msyh.ttf");
            assert!(!txt.contains("typeface=\"Noto Sans CJK TC\""));
            if font == "cn_serif" {
                assert!(txt.contains("FZFWZhuZiAOldMinchoD_POE2 D"));
                assert!(txt.contains("FZFWZhuZiAOldMinchoE_POE2 E"));
            } else {
                assert!(txt.contains("typeface=\"Noto Sans SC\""));
                assert!(txt.contains("typeface=\"Noto Sans SC SemiBold\""));
            }
        }
    }

    #[test]
    fn test_corrupt_bundle_never_panics_and_hashes_match() {
        // 1) Corrupt/truncated 1-byte Kraken chunk must return Err cleanly (never panic or fastfail!)
        let mut fake = Vec::new();
        fake.extend_from_slice(&64u32.to_le_bytes()); // uncompressed_size
        fake.extend_from_slice(&1u32.to_le_bytes());  // payload_size
        fake.extend_from_slice(&52u32.to_le_bytes()); // head_size = 48 + 4
        fake.extend_from_slice(&8u32.to_le_bytes());  // compressor = Kraken
        fake.extend_from_slice(&0u32.to_le_bytes());  // pad
        fake.extend_from_slice(&64u64.to_le_bytes()); // uncompressed_size_long
        fake.extend_from_slice(&1u64.to_le_bytes());  // payload_size_long
        fake.extend_from_slice(&1u32.to_le_bytes());  // chunk_count
        fake.extend_from_slice(&262144u32.to_le_bytes()); // chunk_size
        fake.extend_from_slice(&[0u8; 16]);           // reserved
        fake.extend_from_slice(&1u32.to_le_bytes());  // chunk_sizes[0] = 1 (< 2 bytes!)
        fake.push(0x8C);                              // 1-byte truncated payload
        let mut ex = new_boxed_extractor();
        let err1 = decompress_bundle_range_with(&mut ex, &fake, 0, 64, "corrupt_1b").unwrap_err();
        assert!(err1.contains("too small"), "unexpected err: {}", err1);

        // 2) Random garbage Kraken chunk must return Err (or catch_unwind Err), never crash
        let mut fake2 = fake.clone();
        let garbage = [0x8Cu8, 0x06, 0xFF, 0xFF, 0x00, 0xFF, 0xDE, 0xAD, 0xBE, 0xEF];
        fake2[4..8].copy_from_slice(&(garbage.len() as u32).to_le_bytes());
        fake2[28..36].copy_from_slice(&(garbage.len() as u64).to_le_bytes());
        fake2[60..64].copy_from_slice(&(garbage.len() as u32).to_le_bytes());
        fake2.truncate(64);
        fake2.extend_from_slice(&garbage);
        let err2 = decompress_bundle_range_with(&mut ex, &fake2, 0, 64, "corrupt_garbage");
        assert!(err2.is_err());

        // 3) All Oodle uncompressed block headers recognized (Kraken=0x06, Mermaid=0x0A, Leviathan=0x0C)
        assert!(is_oodle_uncompressed_block_header(&[0xCC, 0x06]));
        assert!(is_oodle_uncompressed_block_header(&[0xCC, 0x0A]));
        assert!(is_oodle_uncompressed_block_header(&[0xCC, 0x0C]));
        assert!(!is_oodle_uncompressed_block_header(&[0x8C, 0x06]));

        // 4) fnv1a_64 case-insensitivity and trailing-slash stripping
        assert_eq!(fnv1a_64("Data/Balance/"), fnv1a_64("data/balance"));
        // 5) murmur2_ggpk_name uses UTF-16LE for both GGPK v3 and v4
        assert_eq!(murmur2_ggpk_name("Bundles2", 3), murmur2_ggpk_name("bundles2", 4));
    }

    #[test]
    fn test_official_bundles_zero_false_positives() {
        let idx_path = Path::new(r"C:\Users\公司\.gemini\antigravity\brain\0b7ec872-0ff9-43b5-ab41-c44f8913154f\scratch\repro_1005\Bundles2\_.index.bin");
        if !idx_path.is_file() {
            return;
        }
        let raw_idx = fs::read(idx_path).unwrap();
        let scan = scan_index_for_paths(raw_idx, &[]).unwrap();
        let unknown: Vec<&str> = scan
            .bundles
            .iter()
            .filter(|b| !is_any_custom_bundle(&b.name) && !is_known_official_bundle_name(&b.name))
            .map(|b| b.name.as_str())
            .collect();
        let mut uniq_top: Vec<String> = unknown
            .iter()
            .map(|s| s.split('/').next().unwrap_or(s).to_string())
            .collect();
        uniq_top.sort();
        uniq_top.dedup();
        assert!(
            unknown.is_empty(),
            "Unexpected official bundle names flagged as third-party ({}), unique prefixes={:?}, samples={:?}",
            unknown.len(),
            uniq_top,
            &unknown[..unknown.len().min(10)]
        );
        // Synthetic third-party bundles MUST be detected!
        assert!(!is_known_official_bundle_name("zhtw_patch"));
        assert!(!is_known_official_bundle_name("caimogu/zh_mod"));
        assert!(!is_known_official_bundle_name("custom_no_effects"));
    }

    #[test]
    fn test_patch_languages_dat_unique_labels_no_zh_cn_collision() {
        let game_dir = Path::new(r"C:\Users\公司\.gemini\antigravity\brain\0b7ec872-0ff9-43b5-ab41-c44f8913154f\scratch\repro_1005");
        if !game_dir.join("Bundles2").join("_.index.bin").is_file() {
            return;
        }
        let client = detect_client(game_dir).unwrap();
        let idx_bytes = read_current_index_bytes(&client).unwrap();
        let scan = scan_index_for_paths(idx_bytes, &["data/balance/languages.dat".to_string()]).unwrap();
        let h = hash_vpath_with_algo("data/balance/languages.dat", scan.use_murmur);
        let fr = scan.matched.get(&h).expect("languages.dat missing in index");
        let bname = &scan.bundles[fr.bundle_index as usize].name;
        let bbytes = read_bundle_bytes(&client, bname).unwrap();
        let mut ex = new_boxed_extractor();
        let raw_lang = decompress_bundle_range_with(&mut ex, &bbytes, fr.offset as usize, fr.size as usize, "lang").unwrap();

        // Both zh_cn_full and zh_tw_official MUST pass uniqueness invariants for BOTH native_zhtw and ja_jp slots!
        for slot in ["native_zhtw", "ja_jp"] {
            for mode in ["zh_cn_full", "zh_tw_official"] {
                let patched = patch_languages_dat(&raw_lang, mode, slot).expect("patch_languages_dat failed");
                let patched_twice = patch_languages_dat(&patched, mode, slot).expect("idempotent re-patch failed");
                assert_eq!(patched, patched_twice, "patch_languages_dat must be idempotent for {}/{}", slot, mode);
                let rc = u32::from_le_bytes(patched[0..4].try_into().unwrap()) as usize;
                assert!(rc >= 11);
                let mut pos = 4usize;
                let read_u16z = |buf: &[u8], p: &mut usize| -> String {
                    let mut u16s = Vec::new();
                    while *p + 1 < buf.len() {
                        let v = u16::from_le_bytes([buf[*p], buf[*p + 1]]);
                        *p += 2;
                        if v == 0 { break; }
                        u16s.push(v);
                    }
                    String::from_utf16(&u16s).unwrap()
                };
                let mut cn_s2_holders = Vec::new();
                let mut jp_row = None;
                for _ in 0..rc {
                    let _id = u32::from_le_bytes(patched[pos..pos + 4].try_into().unwrap());
                    pos += 4;
                    let s1 = read_u16z(&patched, &mut pos);
                    let s2 = read_u16z(&patched, &mut pos);
                    let s3 = read_u16z(&patched, &mut pos);
                    let _s4 = read_u16z(&patched, &mut pos);
                    pos += 12;
                    if s2 == "简体中文" {
                        cn_s2_holders.push((s1.clone(), s3.clone()));
                    }
                    if s3 == "ja-JP" {
                        jp_row = Some((s1.clone(), s2.clone()));
                    }
                    if s3 == "zh-CN" && mode == "zh_cn_full" {
                        assert_ne!(s2, "简体中文", "zh-CN row must not keep '简体中文' label!");
                    }
                }
                if mode == "zh_cn_full" {
                    let expected_bcp = if slot == "native_zhtw" { "zh-TW" } else { "ja-JP" };
                    assert_eq!(
                        cn_s2_holders,
                        vec![("Traditional Chinese".to_string(), expected_bcp.to_string())],
                        "Wrong holder for '简体中文' in slot={}", slot
                    );
                }
                if slot == "native_zhtw" {
                    assert_eq!(jp_row, Some(("Japanese".to_string(), "日本語".to_string())));
                }
            }
        }
    }

    #[test]
    fn test_synthetic_native_zhtw_slot_and_flag_swap() {
        let write_u16z = |out: &mut Vec<u8>, s: &str| {
            for u in s.encode_utf16() {
                out.extend_from_slice(&u.to_le_bytes());
            }
            out.extend_from_slice(&0u16.to_le_bytes());
        };
        let mut raw = Vec::new();
        raw.extend_from_slice(&4u32.to_le_bytes());
        for (id, s1, s2, s3) in [
            (0u32, "English", "English", "en"),
            (6u32, "Traditional Chinese", "繁體中文", "zh-TW"),
            (7u32, "Simplified Chinese", "简体中文", "zh-CN"),
            (10u32, "Japanese", "日本語", "ja-JP"),
        ] {
            raw.extend_from_slice(&id.to_le_bytes());
            write_u16z(&mut raw, s1);
            write_u16z(&mut raw, s2);
            write_u16z(&mut raw, s3);
            write_u16z(&mut raw, "");
            raw.extend_from_slice(&[0u8; 12]);
        }
        // Switch native_zhtw -> ja_jp -> native_zhtw seamlessly
        let p_nat = patch_languages_dat(&raw, "zh_cn_full", "native_zhtw").unwrap();
        let p_ja = patch_languages_dat(&p_nat, "zh_cn_full", "ja_jp").unwrap();
        let p_nat2 = patch_languages_dat(&p_ja, "zh_cn_full", "native_zhtw").unwrap();
        assert_eq!(p_nat, p_nat2);

        // FlagIcons swap in native_zhtw touches zhTW <-> zhCN and leaves jaJP untouched
        let ui_txt = concat!(
            "\"Art/2DArt/UIImages/Common/FlagIcons/4K/jaJP\" \"Art/Textures/FlagIcons/4K/jaJP.dds\" 0 0 64 42\r\n",
            "\"Art/2DArt/UIImages/Common/FlagIcons/4K/zhCN\" \"Art/Textures/FlagIcons/4K/zhCN.dds\" 0 0 64 42\r\n",
            "\"Art/2DArt/UIImages/Common/FlagIcons/4K/zhTW\" \"Art/Textures/FlagIcons/4K/zhTW.dds\" 0 0 64 42\r\n",
            "\"Art/2DArt/UIImages/Common/FlagIcons/jaJP\" \"Art/Textures/FlagIcons/jaJP.dds\" 0 0 47 31\r\n",
            "\"Art/2DArt/UIImages/Common/FlagIcons/zhCN\" \"Art/Textures/FlagIcons/zhCN.dds\" 0 0 47 31\r\n",
            "\"Art/2DArt/UIImages/Common/FlagIcons/zhTW\" \"Art/Textures/FlagIcons/zhTW.dds\" 0 0 47 31\r\n",
        );
        let ui_raw = encode_text_with_encoding(ui_txt, TextEncoding::Utf16LeNoBom);
        let (mod_ui, swaps) = patch_uiimages1_txt(&ui_raw, "zh_cn_full", "native_zhtw").unwrap();
        assert_eq!(swaps, 4);
        let (decoded, _) = detect_and_decode_text(&mod_ui).unwrap();
        assert!(decoded.contains("\"Art/2DArt/UIImages/Common/FlagIcons/4K/jaJP\" \"Art/Textures/FlagIcons/4K/jaJP.dds\""));
        assert!(decoded.contains("\"Art/2DArt/UIImages/Common/FlagIcons/4K/zhTW\" \"Art/Textures/FlagIcons/4K/zhCN.dds\""));
    }

    #[test]
    fn test_ggpk_v3_preserves_official_hashes_and_hides_bundles_in_content() {
        let base_tmp = env::temp_dir().join(format!("poe2lab_ggpk_v3_test_{}", std::process::id()));
        let _ = fs::remove_dir_all(&base_tmp);
        let game_dir = base_tmp.join("game");
        let stage1 = base_tmp.join("stage1");
        let stage2 = base_tmp.join("stage2");
        let bak_dir = base_tmp.join("bak");
        fs::create_dir_all(&game_dir).unwrap();
        fs::create_dir_all(stage1.join("data/balance")).unwrap();
        fs::create_dir_all(stage2.join("data/balance")).unwrap();
        fs::create_dir_all(&bak_dir).unwrap();

        // Build a valid minimal BundleIndex with 2 virtual files inside official bundle "Content/base"
        let orig_f1 = b"ORIGINAL_FILE_ONE_DATA".to_vec();
        let orig_f2 = b"ORIGINAL_FILE_TWO_DATA".to_vec();
        let mut base_raw = Vec::new();
        base_raw.extend_from_slice(&orig_f1);
        base_raw.extend_from_slice(&orig_f2);
        let encoded_base_bundle = encode_bundle_uncompressed_kraken(&base_raw).unwrap();

        let dir_bundle_raw = encode_bundle_uncompressed_kraken(&[]).unwrap();
        let p1 = "data/balance/baseitemtypes.datc64";
        let p2 = "data/balance/words.datc64";
        let idx = BundleIndex {
            bundles: vec![BundleRec {
                name: "Content/base".to_string(),
                uncompressed_size: base_raw.len() as u32,
            }],
            files: vec![
                FileRec {
                    path_hash: hash_vpath_with_algo(p1, true),
                    bundle_index: 0,
                    offset: 0,
                    size: orig_f1.len() as u32,
                },
                FileRec {
                    path_hash: hash_vpath_with_algo(p2, true),
                    bundle_index: 0,
                    offset: orig_f1.len() as u32,
                    size: orig_f2.len() as u32,
                },
            ],
            dirs: vec![],
            dir_bundle_raw,
            use_murmur: true,
        };
        let orig_idx_bytes = idx.serialize().unwrap();

        // Build a synthetic GGPK v3 matching PoE2 1.0 layout:
        // ROOT -> Bundles2 -> { Content -> { base.bundle.bin, ggdh }, _.index.bin, ggdh }
        let ggpk_path = game_dir.join("Content.ggpk");
        {
            let mut f = File::create(&ggpk_path).unwrap();
            // 28-byte GGPK header (rec_len=28, "GGPK", version=3, root_ptr=0, free_ptr=0)
            f.write_all(&28u32.to_le_bytes()).unwrap();
            f.write_all(b"GGPK").unwrap();
            f.write_all(&3u32.to_le_bytes()).unwrap();
            f.write_all(&0u64.to_le_bytes()).unwrap();
            f.write_all(&0u64.to_le_bytes()).unwrap();
            f.sync_all().unwrap();
        }
        // Populate records using GgpkArchive helpers
        let orig_hashes = {
            let f = OpenOptions::new().read(true).write(true).open(&ggpk_path).unwrap();
            // Write dummy empty root first at offset 28 so GgpkArchive::open works cleanly, then replace
            let mut g = GgpkArchive {
                file: f,
                version: 3,
                root_dir_offset: 0,
                root_entry_ptr_offset: 12,
            };
            let (base_off, _) = g.append_file_record("base.bundle.bin", &encoded_base_bundle).unwrap();
            let (c_ggdh_off, _) = g.append_file_record("ggdh", b"444912475748c0604ed4a45d58710511").unwrap();
            let content_entries = vec![
                GgpkDirEntry {
                    name_hash: murmur2_ggpk_name("base.bundle.bin", 3),
                    offset: base_off,
                },
                GgpkDirEntry {
                    name_hash: murmur2_ggpk_name("ggdh", 3),
                    offset: c_ggdh_off,
                },
            ];
            let (content_off, content_hash) = g.append_dir_record("Content", &content_entries).unwrap();
            let (idx_off, idx_hash) = g.append_file_record("_.index.bin", &orig_idx_bytes).unwrap();
            let (b2_ggdh_off, _) = g.append_file_record("ggdh", b"2b45b3a17bd0df0f2fd7fc8ae94ee70b").unwrap();
            let b2_entries = vec![
                GgpkDirEntry {
                    name_hash: murmur2_ggpk_name("Content", 3),
                    offset: content_off,
                },
                GgpkDirEntry {
                    name_hash: murmur2_ggpk_name("_.index.bin", 3),
                    offset: idx_off,
                },
                GgpkDirEntry {
                    name_hash: murmur2_ggpk_name("ggdh", 3),
                    offset: b2_ggdh_off,
                },
            ];
            let (b2_off, b2_hash) = g.append_dir_record("Bundles2", &b2_entries).unwrap();
            let root_entries = vec![GgpkDirEntry {
                name_hash: murmur2_ggpk_name("Bundles2", 3),
                offset: b2_off,
            }];
            let (root_off, root_hash) = g.append_dir_record("", &root_entries).unwrap();
            g.update_root_pointer(root_off).unwrap();
            GgpkOrigHashes {
                root_hash,
                b2_hash,
                content_hash: Some(content_hash),
                idx_hash,
            }
        };
        let orig_ggpk_bytes = fs::read(&ggpk_path).unwrap();
        let orig_ggpk_sha = sha256_hex(&orig_ggpk_bytes);

        // 1) Apply initial functional patch
        fs::write(stage1.join(p1), b"PATCHED_FILE_ONE_V1").unwrap();
        let meta = PatchMetaArgs {
            conflict_mode: String::new(),
            join_last: false,
            patch_engine_version: "2.7.7".into(),
            app_version: "2.7.7".into(),
            glossary_sha256: String::new(),
            expected_index_sha: String::new(),
        };
        let res1 = cmd_apply(&game_dir, &stage1, &bak_dir, false, false, &meta).unwrap();
        assert_eq!(res1["ok"], true);

        // Verify ALL 4 official GGPK header hashes are 100% preserved AND Bundles2 still has EXACTLY 3 entries!
        {
            let mut g = GgpkArchive::open(&ggpk_path, false).unwrap();
            let cur_hashes = g.read_tree_hashes_at(g.root_dir_offset).unwrap();
            assert_eq!(cur_hashes.root_hash, orig_hashes.root_hash, "ROOT PDIR hash must stay official!");
            assert_eq!(cur_hashes.b2_hash, orig_hashes.b2_hash, "Bundles2 PDIR hash must stay official!");
            assert_eq!(cur_hashes.content_hash, orig_hashes.content_hash, "Bundles2/Content PDIR hash must stay official!");
            assert_eq!(cur_hashes.idx_hash, orig_hashes.idx_hash, "Bundles2/_.index.bin FILE hash must stay official!");

            let root_d = g.read_dir(g.root_dir_offset).unwrap();
            let (_, _, b2_off) = g.find_child_in_dir(&root_d, "Bundles2").unwrap().unwrap();
            let b2_d = g.read_dir(b2_off).unwrap();
            assert_eq!(b2_d.entries.len(), 3, "Bundles2 must have ZERO extra direct children!");
            assert!(g.find_child_in_dir(&b2_d, "poe2lab_price.bundle.bin").unwrap().is_none());

            // Custom bundle lives cleanly inside Bundles2/Content/poe2lab_price.bundle.bin
            let pf = g.find_file_path("Bundles2/Content/poe2lab_price.bundle.bin").unwrap();
            assert!(pf.is_some(), "Custom bundle must exist inside Bundles2/Content/");
            // And actual _.index.bin bytes are patched (different real SHA-256 from original)
            let idx_f = g.find_file_path("Bundles2/_.index.bin").unwrap().unwrap();
            let live_idx = g.read_file_bytes(&idx_f).unwrap();
            assert_ne!(sha256_bytes(&live_idx), orig_hashes.idx_hash);
        }

        // 2) Apply incremental --merge patch (simulates 2-second price refresh)
        fs::write(stage2.join(p2), b"PATCHED_FILE_TWO_V2").unwrap();
        let after_first = fs::read(&ggpk_path).unwrap();
        let res2 = cmd_apply(&game_dir, &stage2, &bak_dir, true, false, &meta).unwrap();
        assert_eq!(res2["ok"], true);
        assert_eq!(res2["patched_count"], 2);
        {
            let mut g = GgpkArchive::open(&ggpk_path, false).unwrap();
            let cur_hashes = g.read_tree_hashes_at(g.root_dir_offset).unwrap();
            assert_eq!(cur_hashes.root_hash, orig_hashes.root_hash);
            assert_eq!(cur_hashes.b2_hash, orig_hashes.b2_hash);
            assert_eq!(cur_hashes.content_hash, orig_hashes.content_hash);
            assert_eq!(cur_hashes.idx_hash, orig_hashes.idx_hash);
            let root_d = g.read_dir(g.root_dir_offset).unwrap();
            let (_, _, b2_off) = g.find_child_in_dir(&root_d, "Bundles2").unwrap().unwrap();
            assert_eq!(g.read_dir(b2_off).unwrap().entries.len(), 3);
        }

        let client = detect_client(&game_dir).unwrap();
        install::undo(&client, &bak_dir, res2["patched_index_sha256"].as_str()).unwrap();
        assert_eq!(fs::read(&ggpk_path).unwrap(), after_first);
        assert_eq!(fs::read(bak_dir.join("orig_index.bin")).unwrap(), orig_idx_bytes);
        // 3) Restore must return Content.ggpk 100% bit-for-bit identical!
        let res3 = cmd_restore(&game_dir, &bak_dir, false).unwrap();
        assert_eq!(res3["ok"], true);
        let restored_bytes = fs::read(&ggpk_path).unwrap();
        assert_eq!(restored_bytes.len(), orig_ggpk_bytes.len());
        assert_eq!(sha256_hex(&restored_bytes), orig_ggpk_sha);
        let m_after = load_manifest(&bak_dir).unwrap();
        assert!(m_after.ggpk_orig_idx_hash.is_empty());

        let _ = fs::remove_dir_all(&base_tmp);
    }

    #[test]
    fn test_datc64_never_corrupts_empty_array_or_foreignrow_ptrs_and_writes_4null() {
        // Synthetic PoE2 .datc64 with:
        //   col 0..8   : real localized string (Name)
        //   col 8..24  : empty foreignrow[] (count=0, ptr=same as col 0 — GGG cursor sharing!)
        //   col 24..40 : mixed foreignrow[] (row 0 empty ptr=8, row 1 count=1 ptr -> binary row_idx 0x5A23 + 0x00000000!)
        let gl_tmp = env::temp_dir().join(format!("poe2_gl_dat_test_{}.json", std::process::id()));
        fs::write(
            &gl_tmp,
            r#"{"char_map":{"傷":"伤","害":"害","體":"体"},"var_len_phrases":{},"equal_len_phrases":{}}"#,
        )
        .unwrap();
        let gl = Glossary::load(&gl_tmp).unwrap();
        let _ = fs::remove_file(&gl_tmp);

        let build_tbl = |s0: &str, s1: &str| -> Vec<u8> {
            let mut var: Vec<u8> = vec![0xBB; 8];
            let off_s0 = var.len() as u64; // 8
            for u in s0.encode_utf16() {
                var.extend_from_slice(&u.to_le_bytes());
            }
            var.extend_from_slice(&[0, 0, 0, 0]);
            let off_s1 = var.len() as u64;
            for u in s1.encode_utf16() {
                var.extend_from_slice(&u.to_le_bytes());
            }
            var.extend_from_slice(&[0, 0, 0, 0]);
            let off_arr = var.len() as u64;
            // foreignrow element with row_idx = 0x5A23 (looks like CJK U+5A23 + 0x00000000!)
            var.extend_from_slice(&0x5A23u64.to_le_bytes());
            var.extend_from_slice(&0u64.to_le_bytes());

            let mut fixed = Vec::new();
            // Row 0: Name=off_s0, EmptyArr=(0, off_s0), MixedArr=(0, 8)
            fixed.extend_from_slice(&off_s0.to_le_bytes());
            fixed.extend_from_slice(&0u64.to_le_bytes());
            fixed.extend_from_slice(&off_s0.to_le_bytes());
            fixed.extend_from_slice(&0u64.to_le_bytes());
            fixed.extend_from_slice(&8u64.to_le_bytes());
            // Row 1: Name=off_s1, EmptyArr=(0, off_s1), MixedArr=(1, off_arr)
            fixed.extend_from_slice(&off_s1.to_le_bytes());
            fixed.extend_from_slice(&0u64.to_le_bytes());
            fixed.extend_from_slice(&off_s1.to_le_bytes());
            fixed.extend_from_slice(&1u64.to_le_bytes());
            fixed.extend_from_slice(&off_arr.to_le_bytes());

            let mut out = Vec::new();
            out.extend_from_slice(&2u32.to_le_bytes());
            out.extend_from_slice(&fixed);
            out.extend_from_slice(&var);
            out
        };

        let tc_raw = build_tbl("額外傷害", "身體防禦");
        let en_raw = build_tbl("Extra Damage", "Body Defence");
        let tc_orig = Datc64Table::parse(&tc_raw).unwrap();
        let en_orig = Datc64Table::parse(&en_raw).unwrap();

        let (sc, ar) = discover_localized_dat_cols(&tc_orig, Some(&en_orig));
        assert_eq!(sc, vec![0], "MUST detect ONLY col 0 (real string), NEVER array ptrs at 16 or 32!");
        assert!(ar.is_empty());

        let (patched_opt, st) = patch_datc64_for_zh_cn("test.datc64", &tc_raw, Some(&en_raw), &gl).unwrap();
        let patched = patched_opt.expect("must patch col 0");
        assert_eq!(st.scalar_cols, 1);
        assert_eq!(st.cells_converted, 2);

        let pt = Datc64Table::parse(&patched).unwrap();
        // Verify col 0 converted & terminated with 4 zero bytes (0x00 0x00 0x00 0x00)!
        assert_eq!(read_dat_utf16_str(pt.var_data, pt.read_u64_cell(0, 0)).unwrap(), "額外伤害");
        assert_eq!(read_dat_utf16_str(pt.var_data, pt.read_u64_cell(1, 0)).unwrap(), "身体防禦");
        assert!(pt.var_data.ends_with(&[0, 0, 0, 0]), "var_data must end with 4-byte PoE2 double-null!");
        // Verify array columns at 8..24 and 24..40 were 100% UNTOUCHED!
        for r in 0..2 {
            assert_eq!(pt.read_u64_cell(r, 8), tc_orig.read_u64_cell(r, 8));
            assert_eq!(pt.read_u64_cell(r, 16), tc_orig.read_u64_cell(r, 16));
            assert_eq!(pt.read_u64_cell(r, 24), tc_orig.read_u64_cell(r, 24));
            assert_eq!(pt.read_u64_cell(r, 32), tc_orig.read_u64_cell(r, 32));
        }
    }

    #[test]
    fn test_ggpk_reads_third_party_enibundle_from_disk_loose_file() {
        // Reproduce Standalone Content.ggpk whose Bundles2/_.index.bin references a third-party
        // EniBundle/Localization/<uuid>/0.bundle.bin stored as a loose file on disk under <game_dir>/Bundles2/
        let base_tmp = env::temp_dir().join(format!(
            "poe2_enibundle_disk_test_{}_{}",
            std::process::id(),
            std::time::SystemTime::now()
                .duration_since(std::time::UNIX_EPOCH)
                .unwrap()
                .as_nanos()
        ));
        let game_dir = base_tmp.join("game");
        let bak_dir = base_tmp.join("bak");
        let out_dir = base_tmp.join("out");
        fs::create_dir_all(&game_dir).unwrap();
        fs::create_dir_all(&bak_dir).unwrap();

        let eni_rel = "EniBundle/Localization/bfd27321-243f-4c45-a3c7-68ceccc9aeb1/0";
        let vpath = "data/balance/traditional chinese/baseitemtypes.datc64";
        let payload = b"FAKE_ENIBUNDLE_DATC64_PAYLOAD_1234567890";
        let eni_bundle_bytes = encode_bundle_uncompressed_kraken(payload).unwrap();

        // Place EniBundle ONLY on disk under <game_dir>/Bundles2/EniBundle/Localization/.../0.bundle.bin
        let loose_path = game_dir
            .join("Bundles2")
            .join(format!("{}.bundle.bin", eni_rel).replace('/', std::path::MAIN_SEPARATOR_STR));
        fs::create_dir_all(loose_path.parent().unwrap()).unwrap();
        fs::write(&loose_path, &eni_bundle_bytes).unwrap();

        // Build minimal _.index.bin referencing eni_rel (NOT inside Content.ggpk!)
        let idx = BundleIndex {
            bundles: vec![BundleRec {
                name: eni_rel.to_string(),
                uncompressed_size: payload.len() as u32,
            }],
            files: vec![FileRec {
                path_hash: murmur_hash_64a(vpath),
                bundle_index: 0,
                offset: 0,
                size: payload.len() as u32,
            }],
            dirs: vec![],
            dir_bundle_raw: encode_bundle_uncompressed_kraken(&[]).unwrap(),
            use_murmur: true,
        };
        let idx_bytes = idx.serialize().unwrap();

        // Write synthetic Content.ggpk v3 containing ONLY Bundles2/_.index.bin + Bundles2/Content
        let ggpk_path = game_dir.join("Content.ggpk");
        let mut buf: Vec<u8> = Vec::new();
        buf.extend_from_slice(&28u32.to_le_bytes());
        buf.extend_from_slice(b"GGPK");
        buf.extend_from_slice(&3u32.to_le_bytes());
        buf.extend_from_slice(&0u64.to_le_bytes());
        buf.extend_from_slice(&0u64.to_le_bytes());

        let write_u16z = |name: &str| -> (u32, Vec<u8>) {
            let mut v = Vec::new();
            let mut cnt = 0u32;
            for u in name.encode_utf16() {
                v.extend_from_slice(&u.to_le_bytes());
                cnt += 1;
            }
            v.extend_from_slice(&0u16.to_le_bytes());
            (cnt + 1, v)
        };
        let append_file = |buf: &mut Vec<u8>, name: &str, data: &[u8]| -> u64 {
            let off = buf.len() as u64;
            let (nlen, nb) = write_u16z(name);
            let h = sha256_bytes(data);
            let rlen = (44 + nb.len() + data.len()) as u32;
            buf.extend_from_slice(&rlen.to_le_bytes());
            buf.extend_from_slice(b"FILE");
            buf.extend_from_slice(&nlen.to_le_bytes());
            buf.extend_from_slice(&h);
            buf.extend_from_slice(&nb);
            buf.extend_from_slice(data);
            off
        };
        let append_dir = |buf: &mut Vec<u8>, name: &str, mut ents: Vec<(u32, u64)>| -> u64 {
            ents.sort_by_key(|x| x.0);
            let off = buf.len() as u64;
            let (nlen, nb) = write_u16z(name);
            let h = sha256_bytes(name.as_bytes());
            let rlen = (48 + nb.len() + ents.len() * 12) as u32;
            buf.extend_from_slice(&rlen.to_le_bytes());
            buf.extend_from_slice(b"PDIR");
            buf.extend_from_slice(&nlen.to_le_bytes());
            buf.extend_from_slice(&(ents.len() as u32).to_le_bytes());
            buf.extend_from_slice(&h);
            buf.extend_from_slice(&nb);
            for (nh, co) in ents {
                buf.extend_from_slice(&nh.to_le_bytes());
                buf.extend_from_slice(&co.to_le_bytes());
            }
            off
        };
        let idx_off = append_file(&mut buf, "_.index.bin", &idx_bytes);
        let content_off = append_dir(&mut buf, "Content", vec![]);
        let b2_off = append_dir(
            &mut buf,
            "Bundles2",
            vec![
                (murmur2_ggpk_name("_.index.bin", 3), idx_off),
                (murmur2_ggpk_name("Content", 3), content_off),
            ],
        );
        let root_off = append_dir(&mut buf, "", vec![(murmur2_ggpk_name("Bundles2", 3), b2_off)]);
        buf[12..20].copy_from_slice(&root_off.to_le_bytes());
        fs::write(&ggpk_path, &buf).unwrap();

        // 1) Extract must succeed via disk loose-file fallback!
        let ext = cmd_extract(&game_dir, &bak_dir, &out_dir, &[vpath.to_string()], false, false).unwrap();
        assert_eq!(ext["ok"], true);
        let ext_path = out_dir.join(vpath.replace('/', std::path::MAIN_SEPARATOR_STR));
        assert_eq!(fs::read(&ext_path).unwrap(), payload);

        // 2) If loose file is genuinely deleted on disk too, error must tag [third_party_bundle_missing]
        fs::remove_file(&loose_path).unwrap();
        let err = cmd_extract(&game_dir, &bak_dir, &out_dir, &[vpath.to_string()], false, false).unwrap_err();
        assert!(
            err.contains("[third_party_bundle_missing]"),
            "missing third-party bundle error should include marker, got: {}",
            err
        );

        let _ = fs::remove_dir_all(&base_tmp);
    }

    #[test]
    fn test_corrupt_path_chunk_v84_inspect_new_tablet_paths_race_and_logical_restore() {
        // Reproduces CN V8.4 third-party index whose dir_bundle_raw has an unreadable/corrupt
        // chunk 0 AND Hydra compressor (12) + trailing third-party bytes!
        let base_tmp = env::temp_dir().join(format!(
            "poe2lab_v2106_rust_test_{}_{}",
            std::process::id(),
            std::time::SystemTime::now()
                .duration_since(std::time::UNIX_EPOCH)
                .unwrap()
                .as_nanos()
        ));
        let game_dir = base_tmp.join("game");
        let b2_dir = game_dir.join("Bundles2");
        let bak_dir = base_tmp.join("bak");
        let stage1 = base_tmp.join("stage1");
        let stage_clean = base_tmp.join("stage_clean");
        fs::create_dir_all(b2_dir.join("Content")).unwrap();
        fs::create_dir_all(&bak_dir).unwrap();

        let p_bit = "data/balance/simplified chinese/baseitemtypes.datc64";
        let p_words = "data/balance/simplified chinese/words.datc64";
        let orig_bit = b"ORIG_SC_BASEITEMTYPES".to_vec();
        let orig_words = b"ORIG_SC_WORDS".to_vec();
        let mut base_raw = Vec::new();
        base_raw.extend_from_slice(&orig_bit);
        base_raw.extend_from_slice(&orig_words);
        fs::write(
            b2_dir.join("Content").join("base.bundle.bin"),
            encode_bundle_uncompressed_kraken(&base_raw).unwrap(),
        )
        .unwrap();

        // Build corrupt Hydra (compressor=12) dir_bundle_raw with 1 unreadable chunk + 16 trailing bytes!
        let garbage_chunk = vec![0x8Cu8, 0x06, 0xDE, 0xAD, 0xBE, 0xEF, 0x11, 0x22, 0x33, 0x44];
        let trailing_tp = b"TP_TRAILING_DATA".to_vec();
        let mut corrupt_dir_bundle = Vec::new();
        corrupt_dir_bundle.extend_from_slice(&128u32.to_le_bytes()); // uncomp len (not chunk-aligned!)
        corrupt_dir_bundle.extend_from_slice(&(garbage_chunk.len() as u32).to_le_bytes());
        corrupt_dir_bundle.extend_from_slice(&52u32.to_le_bytes()); // head_size = 48 + 4
        corrupt_dir_bundle.extend_from_slice(&12i32.to_le_bytes()); // Hydra compressor = 12
        corrupt_dir_bundle.extend_from_slice(&1u32.to_le_bytes());
        corrupt_dir_bundle.extend_from_slice(&128u64.to_le_bytes());
        corrupt_dir_bundle.extend_from_slice(&(garbage_chunk.len() as u64).to_le_bytes());
        corrupt_dir_bundle.extend_from_slice(&1u32.to_le_bytes()); // 1 chunk
        corrupt_dir_bundle.extend_from_slice(&(CHUNK_SIZE as u32).to_le_bytes());
        corrupt_dir_bundle.extend_from_slice(&[0u8; 16]);
        corrupt_dir_bundle.extend_from_slice(&(garbage_chunk.len() as u32).to_le_bytes());
        corrupt_dir_bundle.extend_from_slice(&garbage_chunk);
        corrupt_dir_bundle.extend_from_slice(&trailing_tp);

        let idx = BundleIndex {
            bundles: vec![BundleRec {
                name: "Content/base".into(),
                uncompressed_size: base_raw.len() as u32,
            }],
            files: vec![
                FileRec {
                    path_hash: murmur_hash_64a(p_bit),
                    bundle_index: 0,
                    offset: 0,
                    size: orig_bit.len() as u32,
                },
                FileRec {
                    path_hash: murmur_hash_64a(p_words),
                    bundle_index: 0,
                    offset: orig_bit.len() as u32,
                    size: orig_words.len() as u32,
                },
            ],
            dirs: vec![DirRec {
                path_hash: MURMUR_EMPTY_HASH,
                offset: 0,
                size: 16,
                recursive_size: 16,
            }],
            dir_bundle_raw: corrupt_dir_bundle.clone(),
            use_murmur: true,
        };
        let orig_idx_bytes = idx.serialize().unwrap();
        let orig_idx_sha = sha256_hex(&orig_idx_bytes);
        fs::write(b2_dir.join("_.index.bin"), &orig_idx_bytes).unwrap();

        // 1) Normal (non-fast) inspect MUST succeed despite corrupt dir_bundle_raw chunk!
        let insp = cmd_inspect(&game_dir, &bak_dir, false, &[]).unwrap();
        assert_eq!(insp["ok"], true);
        assert_eq!(insp["languages_found"], serde_json::json!(["simplified chinese"]));
        let targets = insp["available_targets"].as_array().unwrap();
        assert!(targets.iter().any(|v| v == p_bit));
        assert!(targets.iter().any(|v| v == p_words));

        // 2) Race guard: wrong --expected-index-sha MUST reject with [index_changed_after_extract]
        let new_it = "metadata/items/toweraugments/poe2lab/ritual.it";
        let new_csd = "data/statdescriptions/poe2lab/ritual_tablet_stat_descriptions.csd";
        fs::create_dir_all(stage1.join("data/balance/simplified chinese")).unwrap();
        fs::create_dir_all(stage1.join("metadata/items/toweraugments/poe2lab")).unwrap();
        fs::create_dir_all(stage1.join("data/statdescriptions/poe2lab")).unwrap();
        fs::write(stage1.join(p_bit), b"PATCHED_BIT_WITH_PRICE").unwrap();
        fs::write(stage1.join(p_words), b"PATCHED_WORDS_WITH_PRICE").unwrap();
        fs::write(stage1.join(new_it), b"RITUAL_PRIVATE_IT").unwrap();
        fs::write(stage1.join(new_csd), b"RITUAL_PRIVATE_CSD").unwrap();

        let bad_meta = PatchMetaArgs {
            expected_index_sha: "0000000000000000000000000000000000000000000000000000000000000000".into(),
            ..Default::default()
        };
        let race_err = cmd_apply(&game_dir, &stage1, &bak_dir, false, false, &bad_meta).unwrap_err();
        assert!(race_err.contains("[index_changed_after_extract]"), "unexpected err: {}", race_err);

        // 3) Apply WITH whitelisted new tablet .it + .csd paths on corrupt Hydra dir_bundle_raw!
        let ok_meta = PatchMetaArgs {
            expected_index_sha: orig_idx_sha.clone(),
            patch_engine_version: "2.10.6.0".into(),
            ..Default::default()
        };
        let app_res = cmd_apply(&game_dir, &stage1, &bak_dir, false, false, &ok_meta).unwrap();
        assert_eq!(app_res["ok"], true);
        assert_eq!(app_res["new_paths_added"], 2);
        assert_eq!(app_res["patched_count"], 4);

        // Confirm trailing third-party bytes preserved AND new paths readable AND original chunk untouched!
        let live_after = fs::read(b2_dir.join("_.index.bin")).unwrap();
        let parsed_after = BundleIndex::parse(&live_after).unwrap();
        assert!(parsed_after.dir_bundle_raw.ends_with(&trailing_tp), "trailing TP bytes must be preserved!");
        let hdr_after = parse_bundle_header(&parsed_after.dir_bundle_raw).unwrap();
        assert_eq!(hdr_after.compressor, 12, "Hydra compressor must be preserved!");
        assert_eq!(hdr_after.chunk_count, 2);

        // 4) Simulate a third-party patch modifying `p_words` AFTER our patch, then run Logical Restore!
        let mut tp_idx = parsed_after;
        let tp_words = b"THIRD_PARTY_FONT_WORDS".to_vec();
        fs::write(
            b2_dir.join("tp_font.bundle.bin"),
            encode_bundle_uncompressed_kraken(&tp_words).unwrap(),
        )
        .unwrap();
        let tp_bidx = tp_idx.bundles.len() as u32;
        tp_idx.bundles.push(BundleRec {
            name: "tp_font".into(),
            uncompressed_size: tp_words.len() as u32,
        });
        let w_hash = murmur_hash_64a(p_words);
        for f in &mut tp_idx.files {
            if f.path_hash == w_hash {
                f.bundle_index = tp_bidx;
                f.offset = 0;
                f.size = tp_words.len() as u32;
            }
        }
        fs::write(b2_dir.join("_.index.bin"), tp_idx.serialize().unwrap()).unwrap();

        // Logical restore: strips our p_bit cleanly while keeping tp_font's p_words untouched!
        fs::create_dir_all(stage_clean.join("data/balance/simplified chinese")).unwrap();
        fs::write(stage_clean.join(p_bit), b"CLEANED_BIT_NO_PRICE").unwrap();
        let lr = cmd_logical_restore(&game_dir, &bak_dir, Some(&stage_clean)).unwrap();
        assert_eq!(lr["ok"], true);
        assert_eq!(lr["logical_restored"], true);
        assert_eq!(lr["restored_via_cleaned_bytes"], 1);
        assert_eq!(lr["preserved_third_party"], 1);

        // Verify p_words STILL points to tp_font (third-party preserved!) and p_bit has CLEANED_BIT_NO_PRICE!
        let out_check = base_tmp.join("check_out");
        let ext_live = cmd_extract(
            &game_dir,
            &bak_dir,
            &out_check,
            &[p_bit.to_string(), p_words.to_string()],
            false,
            true,
        )
        .unwrap();
        assert_eq!(ext_live["ok"], true);
        assert_eq!(fs::read(out_check.join(p_bit)).unwrap(), b"CLEANED_BIT_NO_PRICE");
        assert_eq!(fs::read(out_check.join(p_words)).unwrap(), tp_words);

        let _ = fs::remove_dir_all(&base_tmp);
    }

    /// Helper to construct a minimal PoE2 `.datc64` table with 1 localized scalar string column (col 0).
    fn make_test_datc64(rows: &[&str]) -> Vec<u8> {
        let mut var: Vec<u8> = vec![0xBB; 8];
        let mut fixed: Vec<u8> = Vec::new();
        for s in rows {
            let off = var.len() as u64;
            for u in s.encode_utf16() {
                var.extend_from_slice(&u.to_le_bytes());
            }
            var.extend_from_slice(&[0u8, 0u8, 0u8, 0u8]);
            fixed.extend_from_slice(&off.to_le_bytes());
        }
        let mut out = Vec::new();
        out.extend_from_slice(&(rows.len() as u32).to_le_bytes());
        out.extend_from_slice(&fixed);
        out.extend_from_slice(&var);
        out
    }

    /// Helper to encode a directory slice using native PoE2 base-prefix compression (`cmd=0` base toggle).
    fn encode_prefixed_dir_slice(prefix_with_slash: &str, leaves: &[&str]) -> Vec<u8> {
        let mut out = Vec::new();
        out.extend_from_slice(&0u32.to_le_bytes()); // enter base mode
        out.extend_from_slice(&1u32.to_le_bytes());
        out.extend_from_slice(prefix_with_slash.as_bytes());
        out.push(0u8);
        out.extend_from_slice(&0u32.to_le_bytes()); // leave base mode; bases = [prefix_with_slash]
        for leaf in leaves {
            out.extend_from_slice(&1u32.to_le_bytes()); // cmd=1 -> bases[0] + leaf
            out.extend_from_slice(leaf.as_bytes());
            out.push(0u8);
        }
        out
    }

    /// Helper to build a synthetic GGPK v3 matching PoE2 1.0 layout (`ROOT/Bundles2/{Content/{base.bundle.bin,ggdh}, _.index.bin, ggdh}`).
    pub(super) fn write_synthetic_ggpk_v3(
        ggpk_path: &Path,
        base_bundle_bytes: &[u8],
        orig_idx_bytes: &[u8],
    ) -> GgpkOrigHashes {
        {
            let mut f = File::create(ggpk_path).unwrap();
            f.write_all(&28u32.to_le_bytes()).unwrap();
            f.write_all(b"GGPK").unwrap();
            f.write_all(&3u32.to_le_bytes()).unwrap();
            f.write_all(&0u64.to_le_bytes()).unwrap();
            f.write_all(&0u64.to_le_bytes()).unwrap();
            f.sync_all().unwrap();
        }
        let f = OpenOptions::new().read(true).write(true).open(ggpk_path).unwrap();
        let mut g = GgpkArchive {
            file: f,
            version: 3,
            root_dir_offset: 0,
            root_entry_ptr_offset: 12,
        };
        let (base_off, _) = g.append_file_record("base.bundle.bin", base_bundle_bytes).unwrap();
        let (c_ggdh_off, _) = g.append_file_record("ggdh", b"444912475748c0604ed4a45d58710511").unwrap();
        let content_entries = vec![
            GgpkDirEntry {
                name_hash: murmur2_ggpk_name("base.bundle.bin", 3),
                offset: base_off,
            },
            GgpkDirEntry {
                name_hash: murmur2_ggpk_name("ggdh", 3),
                offset: c_ggdh_off,
            },
        ];
        let (content_off, content_hash) = g.append_dir_record("Content", &content_entries).unwrap();
        let (idx_off, idx_hash) = g.append_file_record("_.index.bin", orig_idx_bytes).unwrap();
        let (b2_ggdh_off, _) = g.append_file_record("ggdh", b"2b45b3a17bd0df0f2fd7fc8ae94ee70b").unwrap();
        let b2_entries = vec![
            GgpkDirEntry {
                name_hash: murmur2_ggpk_name("Content", 3),
                offset: content_off,
            },
            GgpkDirEntry {
                name_hash: murmur2_ggpk_name("_.index.bin", 3),
                offset: idx_off,
            },
            GgpkDirEntry {
                name_hash: murmur2_ggpk_name("ggdh", 3),
                offset: b2_ggdh_off,
            },
        ];
        let (b2_off, b2_hash) = g.append_dir_record("Bundles2", &b2_entries).unwrap();
        let root_entries = vec![GgpkDirEntry {
            name_hash: murmur2_ggpk_name("Bundles2", 3),
            offset: b2_off,
        }];
        let (root_off, root_hash) = g.append_dir_record("", &root_entries).unwrap();
        g.update_root_pointer(root_off).unwrap();
        GgpkOrigHashes {
            root_hash,
            b2_hash,
            content_hash: Some(content_hash),
            idx_hash,
        }
    }

    #[test]
    fn test_custom_font_vpath_whitelist_and_existing_dir_apply_restore_both_clients() {
        // 1) Whitelist unit assertions
        assert!(is_allowed_new_vpath("art/2dart/fonts/poe2lab_custom.ttf"));
        assert!(is_allowed_new_vpath("art/2dart/fonts/poe2lab_custom_bold.ttf"));
        assert!(is_allowed_new_vpath("Art/2DArt/Fonts/PoE2Lab_PseudoSC.TTF"));
        assert!(is_allowed_new_vpath("/art\\2dart\\fonts\\poe2lab_mono.ttf"));
        assert!(!is_allowed_new_vpath("art/2dart/fonts/arial.ttf"));
        assert!(!is_allowed_new_vpath("art/2dart/fonts/fontin-regular.ttf"));
        assert!(!is_allowed_new_vpath("art/2dart/fonts/poe2lab_.ttf"));
        assert!(!is_allowed_new_vpath("art/2dart/fonts/poe2lab_custom.otf"));
        assert!(!is_allowed_new_vpath("art/2dart/fonts/poe2lab_sub/font.ttf"));
        assert!(!is_allowed_new_vpath("art/2dart/fonts/poe2lab_../evil.ttf"));
        assert!(!is_allowed_new_vpath("other/poe2lab_custom.ttf"));

        // 2) Full end-to-end apply + existing prefix-compressed dir append + logical restore on BOTH Bundles2 & GGPK!
        for use_ggpk in [false, true] {
            let base_tmp = env::temp_dir().join(format!(
                "poe2lab_font_test_{}_{}_{}",
                if use_ggpk { "ggpk" } else { "b2" },
                std::process::id(),
                std::time::SystemTime::now()
                    .duration_since(std::time::UNIX_EPOCH)
                    .unwrap()
                    .as_nanos()
            ));
            let game_dir = base_tmp.join("game");
            let bak_dir = base_tmp.join("bak");
            let stage_dir = base_tmp.join("stage");
            let out_dir = base_tmp.join("out");
            fs::create_dir_all(&game_dir).unwrap();
            fs::create_dir_all(&bak_dir).unwrap();

            let official_font = "art/2dart/fonts/fontin-regular.ttf";
            let orig_bit = "data/balance/baseitemtypes.datc64";
            let b1 = b"OFFICIAL_FONTIN_TTF_BYTES";
            let b2 = b"ORIG_BIT_BYTES";
            let mut base_raw = Vec::new();
            base_raw.extend_from_slice(b1);
            base_raw.extend_from_slice(b2);
            let encoded_base = encode_bundle_uncompressed_kraken(&base_raw).unwrap();

            // Official `art/2dart/fonts` directory ALREADY exists with native base-prefix compression!
            let fonts_dir_slice = encode_prefixed_dir_slice("art/2dart/fonts/", &["fontin-regular.ttf"]);
            let dir_bundle_raw = encode_bundle_uncompressed_kraken(&fonts_dir_slice).unwrap();

            let idx = BundleIndex {
                bundles: vec![BundleRec {
                    name: "Content/base".into(),
                    uncompressed_size: base_raw.len() as u32,
                }],
                files: vec![
                    FileRec {
                        path_hash: murmur_hash_64a(official_font),
                        bundle_index: 0,
                        offset: 0,
                        size: b1.len() as u32,
                    },
                    FileRec {
                        path_hash: murmur_hash_64a(orig_bit),
                        bundle_index: 0,
                        offset: b1.len() as u32,
                        size: b2.len() as u32,
                    },
                ],
                dirs: vec![
                    DirRec {
                        path_hash: MURMUR_EMPTY_HASH,
                        offset: 0,
                        size: 0,
                        recursive_size: 0,
                    },
                    DirRec {
                        path_hash: murmur_hash_64a("art/2dart/fonts"),
                        offset: 0,
                        size: fonts_dir_slice.len() as u32,
                        recursive_size: fonts_dir_slice.len() as u32,
                    },
                ],
                dir_bundle_raw,
                use_murmur: true,
            };
            let orig_idx_bytes = idx.serialize().unwrap();

            let orig_hashes_opt = if use_ggpk {
                Some(write_synthetic_ggpk_v3(
                    &game_dir.join("Content.ggpk"),
                    &encoded_base,
                    &orig_idx_bytes,
                ))
            } else {
                let b2_dir = game_dir.join("Bundles2");
                fs::create_dir_all(b2_dir.join("Content")).unwrap();
                fs::write(b2_dir.join("Content").join("base.bundle.bin"), &encoded_base).unwrap();
                fs::write(b2_dir.join("_.index.bin"), &orig_idx_bytes).unwrap();
                None
            };

            let custom_ttf = "art/2dart/fonts/poe2lab_custom.ttf";
            let custom_bold_ttf = "art/2dart/fonts/poe2lab_custom_bold.ttf";
            fs::create_dir_all(stage_dir.join("art/2dart/fonts")).unwrap();
            fs::create_dir_all(stage_dir.join("data/balance")).unwrap();
            fs::write(stage_dir.join(custom_ttf), b"CUSTOM_TTF_PAYLOAD_V1").unwrap();
            fs::write(stage_dir.join(custom_bold_ttf), b"CUSTOM_BOLD_TTF_PAYLOAD_V1").unwrap();
            fs::write(stage_dir.join(orig_bit), b"PATCHED_BIT_V1").unwrap();

            let res = cmd_apply(&game_dir, &stage_dir, &bak_dir, false, false, &PatchMetaArgs::default()).unwrap();
            assert_eq!(res["ok"], true);
            assert_eq!(res["new_paths_added"], 2);

            // Inspect: custom fonts must NOT falsely trigger has_tablet_isolation
            let insp = cmd_inspect(&game_dir, &bak_dir, false, &[custom_ttf.to_string()]).unwrap();
            assert_eq!(insp["is_price_patched"], true);
            assert_eq!(insp["has_tablet_isolation"], false);

            // list-paths --from-live must cleanly decode BOTH official font AND new custom fonts (no prefix doubling!)
            let lp = cmd_list_paths(&game_dir, &bak_dir, "art/2dart/fonts/", ".ttf", None, true).unwrap();
            assert_eq!(lp["count"], 3);
            assert_eq!(
                lp["paths"],
                serde_json::json!([
                    "art/2dart/fonts/fontin-regular.ttf",
                    "art/2dart/fonts/poe2lab_custom.ttf",
                    "art/2dart/fonts/poe2lab_custom_bold.ttf"
                ])
            );

            // Extract live custom font bytes and verify exact content
            let ext = cmd_extract(
                &game_dir,
                &bak_dir,
                &out_dir,
                &[custom_ttf.to_string(), custom_bold_ttf.to_string()],
                false,
                true,
            )
            .unwrap();
            assert_eq!(ext["ok"], true);
            assert_eq!(fs::read(out_dir.join(custom_ttf)).unwrap(), b"CUSTOM_TTF_PAYLOAD_V1");
            assert_eq!(fs::read(out_dir.join(custom_bold_ttf)).unwrap(), b"CUSTOM_BOLD_TTF_PAYLOAD_V1");

            // GGPK v3 4-hash preservation check
            if let Some(orig_h) = orig_hashes_opt {
                let mut g = GgpkArchive::open(&game_dir.join("Content.ggpk"), false).unwrap();
                let cur_h = g.read_tree_hashes_at(g.root_dir_offset).unwrap();
                assert_eq!(cur_h.root_hash, orig_h.root_hash);
                assert_eq!(cur_h.b2_hash, orig_h.b2_hash);
                assert_eq!(cur_h.content_hash, orig_h.content_hash);
                assert_eq!(cur_h.idx_hash, orig_h.idx_hash);
            }

            // Logical restore must drop custom font FileRecs & remove empty price_patch cleanly!
            let lr = cmd_logical_restore(&game_dir, &bak_dir, None).unwrap();
            assert_eq!(lr["ok"], true);
            assert_eq!(lr["restored_via_orig_ptr"], 1);
            let insp_after = cmd_inspect(&game_dir, &bak_dir, false, &[custom_ttf.to_string()]).unwrap();
            assert_eq!(insp_after["is_price_patched"], false);
            assert_eq!(insp_after["is_patched"], false);

            let _ = fs::remove_dir_all(&base_tmp);
        }
    }

    #[test]
    fn test_three_slot_orthogonality_zh_price_vfx_and_restore_vfx() {
        let write_u16z = |out: &mut Vec<u8>, s: &str| {
            for u in s.encode_utf16() {
                out.extend_from_slice(&u.to_le_bytes());
            }
            out.extend_from_slice(&0u16.to_le_bytes());
        };
        let mut lang_dat = Vec::new();
        lang_dat.extend_from_slice(&4u32.to_le_bytes());
        for (id, s1, s2, s3) in [
            (0u32, "English", "English", "en"),
            (6u32, "Traditional Chinese", "繁體中文", "zh-TW"),
            (7u32, "Simplified Chinese", "简体中文", "zh-CN"),
            (10u32, "Japanese", "日本語", "ja-JP"),
        ] {
            lang_dat.extend_from_slice(&id.to_le_bytes());
            write_u16z(&mut lang_dat, s1);
            write_u16z(&mut lang_dat, s2);
            write_u16z(&mut lang_dat, s3);
            write_u16z(&mut lang_dat, "");
            lang_dat.extend_from_slice(&[0u8; 12]);
        }
        let ui_txt = encode_text_with_encoding(
            concat!(
                "\"Art/2DArt/UIImages/Common/FlagIcons/4K/zhCN\" \"Art/Textures/FlagIcons/4K/zhCN.dds\" 0 0 64 42\r\n",
                "\"Art/2DArt/UIImages/Common/FlagIcons/4K/zhTW\" \"Art/Textures/FlagIcons/4K/zhTW.dds\" 0 0 64 42\r\n",
            ),
            TextEncoding::Utf16LeNoBom,
        );
        let tc_cs = make_test_datc64(&["額外傷害"]);
        let en_cs = make_test_datc64(&["Extra Damage"]);
        let tc_bit = make_test_datc64(&["混沌石"]);
        let en_bit = make_test_datc64(&["Chaos Orb"]);
        let vfx_epk_orig = b"ORIG_FIREBALL_EPK_DATA".to_vec();
        let vfx_pet_orig = b"ORIG_RAIN_PET_DATA".to_vec();
        let vfx_mat_orig = b"ORIG_BLOOD_MAT_DATA".to_vec();

        let files_spec: Vec<(&str, Vec<u8>)> = vec![
            ("data/balance/languages.dat", lang_dat),
            ("art/uiimages1.txt", ui_txt),
            ("data/balance/clientstrings.datc64", en_cs),
            ("data/balance/traditional chinese/clientstrings.datc64", tc_cs),
            ("data/balance/baseitemtypes.datc64", en_bit),
            ("data/balance/traditional chinese/baseitemtypes.datc64", tc_bit),
            ("metadata/effects/spells/fireball.epk", vfx_epk_orig.clone()),
            ("metadata/effects/environment/rain.pet", vfx_pet_orig.clone()),
            ("art/particles/blood_splat.mat", vfx_mat_orig.clone()),
        ];

        for use_ggpk in [false, true] {
            let base_tmp = env::temp_dir().join(format!(
                "poe2lab_3slot_test_{}_{}_{}",
                if use_ggpk { "ggpk" } else { "b2" },
                std::process::id(),
                std::time::SystemTime::now()
                    .duration_since(std::time::UNIX_EPOCH)
                    .unwrap()
                    .as_nanos()
            ));
            let game_dir = base_tmp.join("game");
            let bak_dir = base_tmp.join("bak");
            let price_stage = base_tmp.join("price_stage");
            let vfx_stage1 = base_tmp.join("vfx_stage1");
            let vfx_stage2 = base_tmp.join("vfx_stage2");
            let out_dir = base_tmp.join("out");
            let vfx_manifest = bak_dir.join("vfx_manifest.json");
            let gl_path = base_tmp.join("gl.json");
            fs::create_dir_all(&game_dir).unwrap();
            fs::create_dir_all(&bak_dir).unwrap();
            fs::write(&gl_path, r#"{"char_map":{"傷":"伤","額":"额"},"var_len_phrases":{},"equal_len_phrases":{}}"#).unwrap();

            let mut base_raw = Vec::new();
            let mut file_recs = Vec::new();
            let mut dir_slice = Vec::new();
            for (vp, data) in &files_spec {
                let off = base_raw.len() as u32;
                let sz = data.len() as u32;
                base_raw.extend_from_slice(data);
                file_recs.push(FileRec {
                    path_hash: murmur_hash_64a(vp),
                    bundle_index: 0,
                    offset: off,
                    size: sz,
                });
                dir_slice.extend_from_slice(&1u32.to_le_bytes());
                dir_slice.extend_from_slice(vp.as_bytes());
                dir_slice.push(0u8);
            }
            let encoded_base = encode_bundle_uncompressed_kraken(&base_raw).unwrap();
            let dir_bundle_raw = encode_bundle_uncompressed_kraken(&dir_slice).unwrap();
            let idx = BundleIndex {
                bundles: vec![BundleRec {
                    name: "Content/base".into(),
                    uncompressed_size: base_raw.len() as u32,
                }],
                files: file_recs,
                dirs: vec![DirRec {
                    path_hash: MURMUR_EMPTY_HASH,
                    offset: 0,
                    size: dir_slice.len() as u32,
                    recursive_size: dir_slice.len() as u32,
                }],
                dir_bundle_raw,
                use_murmur: true,
            };
            let orig_idx_bytes = idx.serialize().unwrap();
            let orig_idx_sha = sha256_hex(&orig_idx_bytes);

            let (orig_hashes_opt, orig_ggpk_sha) = if use_ggpk {
                let gp = game_dir.join("Content.ggpk");
                let h = write_synthetic_ggpk_v3(&gp, &encoded_base, &orig_idx_bytes);
                let sha = sha256_hex(&fs::read(&gp).unwrap());
                (Some(h), Some(sha))
            } else {
                let b2_dir = game_dir.join("Bundles2");
                fs::create_dir_all(b2_dir.join("Content")).unwrap();
                fs::write(b2_dir.join("Content").join("base.bundle.bin"), &encoded_base).unwrap();
                fs::write(b2_dir.join("_.index.bin"), &orig_idx_bytes).unwrap();
                (None, None)
            };

            // 1) Apply Global ZH (`zh_patch`)
            let r_zh = cmd_apply_global_zh(
                &game_dir,
                &bak_dir,
                "zh_cn_full",
                "native_zhtw",
                "vanilla_tc",
                Some(&gl_path),
                None,
                false,
                false,
                false,
                &PatchMetaArgs::default(),
            )
            .unwrap();
            assert_eq!(r_zh["ok"], true);

            // 2) Apply Price (`price_patch`) with `--preserve-zh`
            let p_tc_bit = "data/balance/traditional chinese/baseitemtypes.datc64";
            fs::create_dir_all(price_stage.join("data/balance/traditional chinese")).unwrap();
            fs::write(price_stage.join(p_tc_bit), b"PRICE_PATCHED_BIT_V1").unwrap();
            let r_price = cmd_apply(&game_dir, &price_stage, &bak_dir, false, true, &PatchMetaArgs::default()).unwrap();
            assert_eq!(r_price["ok"], true);
            assert_eq!(r_price["preserved_zh"], true);

            if use_ggpk {
                install::tests::recover_after_localized_rewind(&game_dir, &bak_dir);
            }

            // 3) Apply VFX (`vfx_patch`) — MUST preserve BOTH `zh_patch` AND `price_patch`!
            fs::create_dir_all(vfx_stage1.join("metadata/effects/spells")).unwrap();
            fs::create_dir_all(vfx_stage1.join("metadata/effects/environment")).unwrap();
            fs::write(vfx_stage1.join("metadata/effects/spells/fireball.epk"), b"NO_FX_EPK").unwrap();
            fs::write(vfx_stage1.join("metadata/effects/environment/rain.pet"), b"NO_FX_PET").unwrap();
            let r_vfx1 = cmd_apply_vfx(
                &game_dir,
                &vfx_stage1,
                &bak_dir,
                Some(&vfx_manifest),
                false,
                &PatchMetaArgs {
                    expected_index_sha: r_price["patched_index_sha256"].as_str().unwrap().into(),
                    ..Default::default()
                },
            )
            .unwrap();
            assert_eq!(r_vfx1["ok"], true);
            assert_eq!(r_vfx1["preserved_price"], true);
            assert_eq!(r_vfx1["preserved_zh"], true);
            assert_eq!(r_vfx1["vfx_patched_count"], 2);
            assert!(vfx_manifest.is_file());

            // 4) Incremental `apply-vfx --merge` adds 3rd VFX file while keeping previous 2 + price + ZH!
            fs::create_dir_all(vfx_stage2.join("art/particles")).unwrap();
            fs::write(vfx_stage2.join("art/particles/blood_splat.mat"), b"NO_BLOOD_MAT").unwrap();
            let r_vfx2 = cmd_apply_vfx(
                &game_dir,
                &vfx_stage2,
                &bak_dir,
                Some(&vfx_manifest),
                true,
                &PatchMetaArgs {
                    expected_index_sha: r_vfx1["patched_index_sha256"].as_str().unwrap().into(),
                    ..Default::default()
                },
            )
            .unwrap();
            assert_eq!(r_vfx2["ok"], true);
            assert_eq!(r_vfx2["merged"], true);
            assert_eq!(r_vfx2["preserved_count"], 2);
            assert_eq!(r_vfx2["vfx_patched_count"], 3);

            // 5) Inspect reports ALL 3 slots active simultaneously!
            let insp = cmd_inspect(&game_dir, &bak_dir, true, &[]).unwrap();
            assert_eq!(insp["is_patched"], true);
            assert_eq!(insp["is_zh_patched"], true);
            assert_eq!(insp["is_price_patched"], true);
            assert_eq!(insp["is_vfx_patched"], true);
            assert_eq!(insp["vfx_patched_count"], 3);

            // 6) Re-applying `cmd_apply --preserve-zh` MUST preserve `vfx_patch` too!
            fs::write(price_stage.join(p_tc_bit), b"PRICE_PATCHED_BIT_V2").unwrap();
            let r_price2 = cmd_apply(&game_dir, &price_stage, &bak_dir, false, true, &PatchMetaArgs::default()).unwrap();
            assert_eq!(r_price2["ok"], true);
            assert_eq!(r_price2["preserved_zh"], true);
            assert_eq!(r_price2["preserved_vfx"], true);

            // 7) `restore-vfx` removes ONLY `vfx_patch`, leaving `price_patch` & `zh_patch` 100% intact!
            let r_rvfx = cmd_restore_vfx(
                &game_dir, &bak_dir, Some(&vfx_manifest), r_price2["patched_index_sha256"].as_str(),
            ).unwrap();
            assert_eq!(r_rvfx["ok"], true);
            assert_eq!(r_rvfx["restored"], true);
            assert_eq!(r_rvfx["restored_vfx_count"], 3);
            assert_eq!(r_rvfx["preserved_price"], true);
            assert_eq!(r_rvfx["preserved_zh"], true);

            let insp_after_rvfx = cmd_inspect(&game_dir, &bak_dir, true, &[]).unwrap();
            assert_eq!(insp_after_rvfx["is_vfx_patched"], false);
            assert_eq!(insp_after_rvfx["vfx_patched_count"], 0);
            assert_eq!(insp_after_rvfx["is_price_patched"], true);
            assert_eq!(insp_after_rvfx["is_zh_patched"], true);

            // Verify live readback: VFX files are back to vanilla, price & ZH files are STILL patched!
            let ext = cmd_extract(
                &game_dir,
                &bak_dir,
                &out_dir,
                &[
                    "metadata/effects/spells/fireball.epk".into(),
                    "metadata/effects/environment/rain.pet".into(),
                    "art/particles/blood_splat.mat".into(),
                    p_tc_bit.into(),
                    "data/balance/traditional chinese/clientstrings.datc64".into(),
                ],
                false,
                true,
            )
            .unwrap();
            assert_eq!(ext["ok"], true);
            assert_eq!(fs::read(out_dir.join("metadata/effects/spells/fireball.epk")).unwrap(), vfx_epk_orig);
            assert_eq!(fs::read(out_dir.join("metadata/effects/environment/rain.pet")).unwrap(), vfx_pet_orig);
            assert_eq!(fs::read(out_dir.join("art/particles/blood_splat.mat")).unwrap(), vfx_mat_orig);
            assert_eq!(fs::read(out_dir.join(p_tc_bit)).unwrap(), b"PRICE_PATCHED_BIT_V2");
            let cs_live = fs::read(out_dir.join("data/balance/traditional chinese/clientstrings.datc64")).unwrap();
            let cs_tbl = Datc64Table::parse(&cs_live).unwrap();
            assert_eq!(read_dat_utf16_str(cs_tbl.var_data, cs_tbl.read_u64_cell(0, 0)).unwrap(), "额外伤害");

            // Check GGPK v3 4 official hashes still preserved!
            if let Some(orig_h) = orig_hashes_opt {
                let mut g = GgpkArchive::open(&game_dir.join("Content.ggpk"), false).unwrap();
                let cur_h = g.read_tree_hashes_at(g.root_dir_offset).unwrap();
                assert_eq!(cur_h.root_hash, orig_h.root_hash);
                assert_eq!(cur_h.b2_hash, orig_h.b2_hash);
                assert_eq!(cur_h.content_hash, orig_h.content_hash);
                assert_eq!(cur_h.idx_hash, orig_h.idx_hash);
            }

            // 8) Re-apply VFX, then full `cmd_restore` clears ALL 3 slots bit-for-bit!
            cmd_apply_vfx(&game_dir, &vfx_stage1, &bak_dir, None, false, &PatchMetaArgs::default()).unwrap();
            let r_full = cmd_restore(&game_dir, &bak_dir, false).unwrap();
            assert_eq!(r_full["ok"], true);
            assert_eq!(r_full["orig_index_sha256"], orig_idx_sha);
            if let Some(expected_ggpk_sha) = orig_ggpk_sha {
                assert_eq!(sha256_hex(&fs::read(game_dir.join("Content.ggpk")).unwrap()), expected_ggpk_sha);
            } else {
                assert!(!game_dir.join("Bundles2/poe2lab/vfx_patch.bundle.bin").exists());
                assert!(!game_dir.join("Bundles2/poe2lab/price_patch.bundle.bin").exists());
                assert!(!game_dir.join("Bundles2/poe2lab/zh_patch.bundle.bin").exists());
            }

            let _ = fs::remove_dir_all(&base_tmp);
        }
    }

    #[test]
    fn test_list_paths_prefix_ext_limit_and_corrupt_chunk_resilience() {
        let base_tmp = env::temp_dir().join(format!(
            "poe2lab_list_paths_test_{}_{}",
            std::process::id(),
            std::time::SystemTime::now()
                .duration_since(std::time::UNIX_EPOCH)
                .unwrap()
                .as_nanos()
        ));
        let game_dir = base_tmp.join("game");
        let b2_dir = game_dir.join("Bundles2");
        let bak_dir = base_tmp.join("bak");
        fs::create_dir_all(&b2_dir).unwrap();
        fs::create_dir_all(&bak_dir).unwrap();

        // Chunk 0 (healthy, 256 KB padded): contains valid VFX & font paths
        let sample_paths = [
            "metadata/effects/spells/fireball.epk",
            "metadata/effects/spells/ice_nova.epk",
            "metadata/effects/environment/rain.pet",
            "art/particles/blood_splat.mat",
            "art/2dart/fonts/fontin-regular.ttf",
            "data/balance/baseitemtypes.datc64",
        ];
        let mut dir0 = Vec::new();
        for p in sample_paths {
            dir0.extend_from_slice(&1u32.to_le_bytes());
            dir0.extend_from_slice(p.as_bytes());
            dir0.push(0u8);
        }
        let dir0_len = dir0.len() as u32;
        let mut chunk0_raw = dir0;
        chunk0_raw.resize(CHUNK_SIZE, 0u8);
        let chunk0_enc = encode_uncompressed_chunk_for_compressor(&chunk0_raw, COMPRESSOR_KRAKEN).unwrap();

        // Chunk 1 (corrupt third-party chunk, simulating CN V8.4 chunk 51!)
        let chunk1_bad = vec![0x8Cu8, 0x06, 0xDE, 0xAD, 0xBE, 0xEF, 0x11, 0x22];
        let total_uncomp = CHUNK_SIZE + 64;
        let total_comp = chunk0_enc.len() + chunk1_bad.len();
        let mut dir_bundle_raw = Vec::new();
        dir_bundle_raw.extend_from_slice(&(total_uncomp as u32).to_le_bytes());
        dir_bundle_raw.extend_from_slice(&(total_comp as u32).to_le_bytes());
        dir_bundle_raw.extend_from_slice(&(48u32 + 8u32).to_le_bytes());
        dir_bundle_raw.extend_from_slice(&COMPRESSOR_KRAKEN.to_le_bytes());
        dir_bundle_raw.extend_from_slice(&1u32.to_le_bytes());
        dir_bundle_raw.extend_from_slice(&(total_uncomp as u64).to_le_bytes());
        dir_bundle_raw.extend_from_slice(&(total_comp as u64).to_le_bytes());
        dir_bundle_raw.extend_from_slice(&2u32.to_le_bytes());
        dir_bundle_raw.extend_from_slice(&(CHUNK_SIZE as u32).to_le_bytes());
        dir_bundle_raw.extend_from_slice(&[0u8; 16]);
        dir_bundle_raw.extend_from_slice(&(chunk0_enc.len() as u32).to_le_bytes());
        dir_bundle_raw.extend_from_slice(&(chunk1_bad.len() as u32).to_le_bytes());
        dir_bundle_raw.extend_from_slice(&chunk0_enc);
        dir_bundle_raw.extend_from_slice(&chunk1_bad);

        let idx = BundleIndex {
            bundles: vec![BundleRec {
                name: "Content/base".into(),
                uncompressed_size: 16,
            }],
            files: vec![],
            dirs: vec![
                DirRec {
                    path_hash: MURMUR_EMPTY_HASH,
                    offset: 0,
                    size: dir0_len,
                    recursive_size: dir0_len,
                },
                DirRec {
                    path_hash: murmur_hash_64a("corrupt_tp_dir"),
                    offset: CHUNK_SIZE as u32,
                    size: 32,
                    recursive_size: 32,
                },
            ],
            dir_bundle_raw,
            use_murmur: true,
        };
        let idx_bytes = idx.serialize().unwrap();
        fs::write(b2_dir.join("_.index.bin"), &idx_bytes).unwrap();

        // 1) Multi-prefix + multi-ext (with and without leading dot) must skip corrupt chunk cleanly!
        let r1 = cmd_list_paths(
            &game_dir,
            &bak_dir,
            "metadata/effects/,art/particles/",
            "epk,.mat",
            None,
            false,
        )
        .unwrap();
        assert_eq!(r1["ok"], true);
        assert_eq!(r1["count"], 3);
        assert_eq!(r1["from_pristine_backup"], false);
        assert_eq!(
            r1["paths"],
            serde_json::json!([
                "art/particles/blood_splat.mat",
                "metadata/effects/spells/fireball.epk",
                "metadata/effects/spells/ice_nova.epk"
            ])
        );

        // 2) --limit truncation
        let r2 = cmd_list_paths(&game_dir, &bak_dir, "metadata/effects/", "", Some(2), false).unwrap();
        assert_eq!(r2["count"], 2);
        assert_eq!(r2["total_matched"], 3);
        assert_eq!(r2["truncated"], true);

        // 3) Unmatched prefix returns empty Ok (not Err!) even with corrupt chunk present
        let r3 = cmd_list_paths(&game_dir, &bak_dir, "nonexistent/prefix/", ".epk", None, false).unwrap();
        assert_eq!(r3["ok"], true);
        assert_eq!(r3["count"], 0);

        // 4) Prefers orig_index.bin when present!
        fs::write(bak_dir.join("orig_index.bin"), &idx_bytes).unwrap();
        let r4 = cmd_list_paths(&game_dir, &bak_dir, "art/2dart/fonts/", ".ttf", None, false).unwrap();
        assert_eq!(r4["from_pristine_backup"], true);
        assert_eq!(r4["paths"], serde_json::json!(["art/2dart/fonts/fontin-regular.ttf"]));

        let _ = fs::remove_dir_all(&base_tmp);
    }

    #[test]
    fn test_console_xml_patch_and_keep_en_item_names() {
        // 1) Console XML patching across all 3 font presets (UTF-16LE BOM + idempotency!)
        let sample_console_xml = concat!(
            "<?xml version=\"1.0\"?>\r\n",
            "<Props id=\"PathOfExile\" inherits=\"Metadata/UI/UISettings.xml\">\r\n",
            "\t<Font id=\"VerySmall\"     typeface=\"Fontin\"           size=\"24\"/>\r\n",
            "\t<Font id=\"VerySmallSC\"   typeface=\"Fontin Smallcaps\" size=\"24\"/>\r\n",
            "\t<Font id=\"NormalSC\"      typeface=\"Fontin Smallcaps\" size=\"33\"/>\r\n",
            "</Props>\r\n",
        );
        let raw_console = encode_text_with_encoding(sample_console_xml, TextEncoding::Utf16LeBom);
        for font in ["cn_serif", "noto_sc", "vanilla_tc"] {
            let patched = patch_uisettings_console_xml(&raw_console, font).unwrap();
            let patched_twice = patch_uisettings_console_xml(&patched, font).unwrap();
            assert_eq!(patched, patched_twice, "console XML patch must be idempotent for {}", font);
            let (txt, enc) = detect_and_decode_text(&patched).unwrap();
            assert_eq!(enc, TextEncoding::Utf16LeBom);
            assert!(!txt.contains("typeface=\"Fontin\""));
            assert!(!txt.contains("typeface=\"Fontin Smallcaps\""));
            assert!(txt.contains("<FallbackFont id=\"CJK\""));
            if font == "cn_serif" {
                assert!(txt.contains("FZFWZhuZiAOldMinchoD_POE2 D"));
            } else if font == "noto_sc" {
                assert!(txt.contains("typeface=\"Noto Sans SC\""));
            } else {
                assert!(txt.contains("typeface=\"Noto Sans CJK TC\""));
            }
        }

        // 2) Full `apply-global-zh --keep-en-item-names` copies vanilla EN baseitemtypes/words/mods
        //    directly into `data/balance/traditional chinese/` while still translating clientstrings & patching console XML!
        let base_tmp = env::temp_dir().join(format!(
            "poe2lab_keep_en_test_{}_{}",
            std::process::id(),
            std::time::SystemTime::now()
                .duration_since(std::time::UNIX_EPOCH)
                .unwrap()
                .as_nanos()
        ));
        let game_dir = base_tmp.join("game");
        let b2_dir = game_dir.join("Bundles2");
        let bak_dir = base_tmp.join("bak");
        let dump_dir = base_tmp.join("dump");
        let out_dir = base_tmp.join("out");
        let gl_path = base_tmp.join("gl.json");
        fs::create_dir_all(b2_dir.join("Content")).unwrap();
        fs::create_dir_all(&bak_dir).unwrap();
        fs::write(&gl_path, r#"{"char_map":{"傷":"伤","額":"额","體":"体"},"var_len_phrases":{},"equal_len_phrases":{}}"#).unwrap();

        let write_u16z = |out: &mut Vec<u8>, s: &str| {
            for u in s.encode_utf16() {
                out.extend_from_slice(&u.to_le_bytes());
            }
            out.extend_from_slice(&0u16.to_le_bytes());
        };
        let mut lang_dat = Vec::new();
        lang_dat.extend_from_slice(&4u32.to_le_bytes());
        for (id, s1, s2, s3) in [
            (0u32, "English", "English", "en"),
            (6u32, "Traditional Chinese", "繁體中文", "zh-TW"),
            (7u32, "Simplified Chinese", "简体中文", "zh-CN"),
            (10u32, "Japanese", "日本語", "ja-JP"),
        ] {
            lang_dat.extend_from_slice(&id.to_le_bytes());
            write_u16z(&mut lang_dat, s1);
            write_u16z(&mut lang_dat, s2);
            write_u16z(&mut lang_dat, s3);
            write_u16z(&mut lang_dat, "");
            lang_dat.extend_from_slice(&[0u8; 12]);
        }
        let ui_txt = encode_text_with_encoding(
            concat!(
                "\"Art/2DArt/UIImages/Common/FlagIcons/4K/zhCN\" \"Art/Textures/FlagIcons/4K/zhCN.dds\" 0 0 64 42\r\n",
                "\"Art/2DArt/UIImages/Common/FlagIcons/4K/zhTW\" \"Art/Textures/FlagIcons/4K/zhTW.dds\" 0 0 64 42\r\n",
            ),
            TextEncoding::Utf16LeNoBom,
        );
        let tc_xml = encode_text_with_encoding(
            "<?xml version=\"1.0\"?>\r\n<Props id=\"PathOfExile\" inherits=\"Metadata/UI/UISettings.xml\">\r\n\t<Font id=\"Normal\" typeface=\"Noto Sans CJK TC\" size=\"38\"/>\r\n</Props>\r\n",
            TextEncoding::Utf16LeBom,
        );
        let en_bit = make_test_datc64(&["Mirror of Kalandra"]);
        let tc_bit = make_test_datc64(&["卡蘭德的魔鏡"]);
        let en_words = make_test_datc64(&["Headhunter"]);
        let tc_words = make_test_datc64(&["獵首"]);
        let en_mods = make_test_datc64(&["Tyrannical"]);
        let tc_mods = make_test_datc64(&["暴虐的"]);
        let en_cs = make_test_datc64(&["Extra Damage"]);
        let tc_cs = make_test_datc64(&["額外傷害"]);

        let files_spec: Vec<(&str, Vec<u8>)> = vec![
            ("data/balance/languages.dat", lang_dat),
            ("art/uiimages1.txt", ui_txt),
            ("metadata/ui/uisettings.traditional chinese.xml", tc_xml),
            ("metadata/ui/uisettings.console.xml", raw_console),
            ("data/balance/baseitemtypes.datc64", en_bit.clone()),
            ("data/balance/traditional chinese/baseitemtypes.datc64", tc_bit),
            ("data/balance/words.datc64", en_words.clone()),
            ("data/balance/traditional chinese/words.datc64", tc_words),
            ("data/balance/mods.datc64", en_mods.clone()),
            ("data/balance/traditional chinese/mods.datc64", tc_mods),
            ("data/balance/clientstrings.datc64", en_cs),
            ("data/balance/traditional chinese/clientstrings.datc64", tc_cs),
        ];

        let mut base_raw = Vec::new();
        let mut file_recs = Vec::new();
        let mut dir_slice = Vec::new();
        for (vp, data) in &files_spec {
            let off = base_raw.len() as u32;
            let sz = data.len() as u32;
            base_raw.extend_from_slice(data);
            file_recs.push(FileRec {
                path_hash: murmur_hash_64a(vp),
                bundle_index: 0,
                offset: off,
                size: sz,
            });
            dir_slice.extend_from_slice(&1u32.to_le_bytes());
            dir_slice.extend_from_slice(vp.as_bytes());
            dir_slice.push(0u8);
        }
        fs::write(
            b2_dir.join("Content").join("base.bundle.bin"),
            encode_bundle_uncompressed_kraken(&base_raw).unwrap(),
        )
        .unwrap();
        let idx = BundleIndex {
            bundles: vec![BundleRec {
                name: "Content/base".into(),
                uncompressed_size: base_raw.len() as u32,
            }],
            files: file_recs,
            dirs: vec![DirRec {
                path_hash: MURMUR_EMPTY_HASH,
                offset: 0,
                size: dir_slice.len() as u32,
                recursive_size: dir_slice.len() as u32,
            }],
            dir_bundle_raw: encode_bundle_uncompressed_kraken(&dir_slice).unwrap(),
            use_murmur: true,
        };
        fs::write(b2_dir.join("_.index.bin"), idx.serialize().unwrap()).unwrap();

        let res = cmd_apply_global_zh(
            &game_dir,
            &bak_dir,
            "zh_cn_full",
            "native_zhtw",
            "cn_serif",
            Some(&gl_path),
            Some(&dump_dir),
            false,
            false,
            true, // --keep-en-item-names!
            &PatchMetaArgs::default(),
        )
        .unwrap();
        assert_eq!(res["ok"], true);
        assert_eq!(res["keep_en_item_names"], true);
        assert_eq!(res["uisettings_patched"], true);
        assert_eq!(res["uisettings_console_patched"], true);
        assert_eq!(res["en_item_tables_copied"].as_array().unwrap().len(), 3);

        // Verify live extracted files: item/word/mod tables are exact EN bytes; clientstrings is SC; console XML is cn_serif!
        cmd_extract(
            &game_dir,
            &bak_dir,
            &out_dir,
            &[
                "data/balance/traditional chinese/baseitemtypes.datc64".into(),
                "data/balance/traditional chinese/words.datc64".into(),
                "data/balance/traditional chinese/mods.datc64".into(),
                "data/balance/traditional chinese/clientstrings.datc64".into(),
                "metadata/ui/uisettings.console.xml".into(),
            ],
            false,
            true,
        )
        .unwrap();
        assert_eq!(fs::read(out_dir.join("data/balance/traditional chinese/baseitemtypes.datc64")).unwrap(), en_bit);
        assert_eq!(fs::read(out_dir.join("data/balance/traditional chinese/words.datc64")).unwrap(), en_words);
        assert_eq!(fs::read(out_dir.join("data/balance/traditional chinese/mods.datc64")).unwrap(), en_mods);
        // Dump dir must ALSO hold the exact EN baseitemtypes & words!
        assert_eq!(fs::read(dump_dir.join("data/balance/traditional chinese/baseitemtypes.datc64")).unwrap(), en_bit);
        assert_eq!(fs::read(dump_dir.join("data/balance/traditional chinese/words.datc64")).unwrap(), en_words);
        // Clientstrings translated to SC!
        let cs_bytes = fs::read(out_dir.join("data/balance/traditional chinese/clientstrings.datc64")).unwrap();
        let cs_tbl = Datc64Table::parse(&cs_bytes).unwrap();
        assert_eq!(read_dat_utf16_str(cs_tbl.var_data, cs_tbl.read_u64_cell(0, 0)).unwrap(), "额外伤害");
        // Console XML patched with cn_serif!
        let (cxml, _) = detect_and_decode_text(&fs::read(out_dir.join("metadata/ui/uisettings.console.xml")).unwrap()).unwrap();
        assert!(cxml.contains("FZFWZhuZiAOldMinchoD_POE2 D"));
        assert!(!cxml.contains("typeface=\"Fontin\""));

        let _ = fs::remove_dir_all(&base_tmp);
    }

    #[test]
    fn test_zh_csd_overrides_and_untranslated_en_dats() {
        let base_tmp = env::temp_dir().join(format!(
            "poe2lab_zh_ov_test_{}_{}",
            std::process::id(),
            std::time::SystemTime::now()
                .duration_since(std::time::UNIX_EPOCH)
                .unwrap()
                .as_nanos()
        ));
        fs::create_dir_all(&base_tmp).unwrap();
        let gl_path = base_tmp.join("gl.json");
        let gl_json = serde_json::json!({
            "char_map": {"傷": "伤", "害": "害", "體": "体"},
            "equal_len_phrases": {},
            "var_len_phrases": {},
            "exact_en_words": {"taua, of the blood pact": "陶亚，血契之嗣"},
            "exact_en_mods": {"essence of the sanguar": "血兽精华"},
            "exact_en_keywords": {"hulking form": "雄伟英姿"},
            "csd_sc_overrides": {
                "data/statdescriptions/stat_descriptions.csd|map_beyond_rules": [
                    "\t1",
                    "\t\t# \"在地图内击败敌人后，敌人的鲜血会汇聚起来，召唤出血兽\""
                ],
                "data/statdescriptions/chest_stat_descriptions.csd|chest_display_ezomyte": [
                    "\t1",
                    "\t\t# \"被冬日鬼婆诅咒\""
                ],
                "data/statdescriptions/specific_skill_stat_descriptions/whispers_of_the_damned.csd|dark_whispers_cry_share_%_damage": [
                    "\t2",
                    "\t\t1|# \"羁绊目标受到[Chaos|混沌]伤害时的生命损失@{0}%\"",
                    "\t\t# \"羁绊目标受到[Chaos|混沌]伤害时，使其他羁绊目标失去等同于受到伤害 {0}% 的生命\""
                ]
            }
        });
        fs::write(&gl_path, serde_json::to_string(&gl_json).unwrap()).unwrap();
        let gl = Glossary::load(&gl_path).unwrap();

        // 1) (None, None) English-only block gets official SC appended under lang "Traditional Chinese"!
        let csd_en_only = concat!(
            "description\r\n",
            "\t1 map_beyond_rules\r\n",
            "\t1\r\n",
            "\t\t# \"Blood from slain Enemies in Map merge to summon the Sanguar\"\r\n",
        );
        let (out1, st1) = patch_csd_for_zh_cn_for_path(
            "data/statdescriptions/stat_descriptions.csd",
            &encode_text_with_encoding(csd_en_only, TextEncoding::Utf16LeBom),
            &gl,
        )
        .unwrap();
        let (t1, _) = detect_and_decode_text(&out1.expect("en-only block must be patched")).unwrap();
        assert_eq!(st1.appended_tc, 1);
        assert!(t1.contains("lang \"Traditional Chinese\""));
        assert!(t1.contains("召唤出血兽"));

        // 2) (Some(ti), None) broken TC DNT placeholder replaced by official SC!
        let csd_tc_dnt = concat!(
            "description\r\n",
            "\t1 chest_display_ezomyte\r\n",
            "\t1\r\n",
            "\t\t# \"Cursed by the Winter Hag\"\r\n",
            "\tlang \"Traditional Chinese\"\r\n",
            "\t1\r\n",
            "\t\t# \"[DNT-UNUSED|]\"\r\n",
        );
        let (out2, st2) = patch_csd_for_zh_cn_for_path(
            "data/statdescriptions/chest_stat_descriptions.csd",
            &encode_text_with_encoding(csd_tc_dnt, TextEncoding::Utf16LeBom),
            &gl,
        )
        .unwrap();
        let (t2, _) = detect_and_decode_text(&out2.expect("broken TC must be overridden")).unwrap();
        assert_eq!(st2.copied_sc, 1);
        assert!(t2.contains("被冬日鬼婆诅咒"));
        assert!(!t2.contains("[DNT-UNUSED|]"));

        // 3) (Some(ti), Some(si)) guard: empty/English SC must NOT overwrite valid Chinese TC!
        let csd_bad_sc = concat!(
            "description\r\n",
            "\t1 some_custom_stat\r\n",
            "\t1\r\n",
            "\t\t# \"English Stat\"\r\n",
            "\tlang \"Traditional Chinese\"\r\n",
            "\t1\r\n",
            "\t\t# \"造成傷害\"\r\n",
            "\tlang \"Simplified Chinese\"\r\n",
            "\t1\r\n",
            "\t\t# \"English Stat\"\r\n",
        );
        let (out3, _) = patch_csd_for_zh_cn_for_path(
            "data/statdescriptions/stat_descriptions.csd",
            &encode_text_with_encoding(csd_bad_sc, TextEncoding::Utf16LeBom),
            &gl,
        )
        .unwrap();
        let (t3, _) = detect_and_decode_text(&out3.expect("TC should be T2S converted, not overwritten by EN SC")).unwrap();
        assert!(t3.contains("造成伤害"));

        // 4) Untranslated English DAT cells (where tc_str == en_str) get translated via exact_en_*!
        let en_words = make_test_datc64(&["Headhunter", "Taua, of the Blood Pact"]);
        let tc_words = make_test_datc64(&["獵首", "Taua, of the Blood Pact"]);
        let (w_out, w_st) = patch_datc64_for_zh_cn("words.datc64", &tc_words, Some(&en_words), &gl).unwrap();
        assert!(w_st.cells_exact_en >= 1);
        let w_bytes = w_out.unwrap();
        let w_tbl = Datc64Table::parse(&w_bytes).unwrap();
        assert_eq!(read_dat_utf16_str(w_tbl.var_data, w_tbl.read_u64_cell(1, 0)).unwrap(), "陶亚，血契之嗣");

        let en_kw = make_test_datc64(&["Block", "Hulking Form"]);
        let tc_kw = make_test_datc64(&["格擋", "Hulking Form"]);
        let (k_out, k_st) = patch_datc64_for_zh_cn("keywordpopups.datc64", &tc_kw, Some(&en_kw), &gl).unwrap();
        assert!(k_st.cells_exact_en >= 1);
        let k_bytes = k_out.unwrap();
        let k_tbl = Datc64Table::parse(&k_bytes).unwrap();
        assert_eq!(read_dat_utf16_str(k_tbl.var_data, k_tbl.read_u64_cell(1, 0)).unwrap(), "雄伟英姿");

        let _ = fs::remove_dir_all(&base_tmp);
    }

    #[test]
    fn test_zh_base_extract_clean_rebuild_and_independent_slot_restore() {
        let base_tmp = env::temp_dir().join(format!(
            "poe2lab_zh_base_slot_test_{}_{}",
            std::process::id(),
            std::time::SystemTime::now()
                .duration_since(std::time::UNIX_EPOCH)
                .unwrap()
                .as_nanos()
        ));
        let game_dir = base_tmp.join("game");
        let b2_dir = game_dir.join("Bundles2");
        let bak_dir = base_tmp.join("bak");
        let gl_path = base_tmp.join("gl.json");
        fs::create_dir_all(b2_dir.join("Content")).unwrap();
        fs::create_dir_all(&bak_dir).unwrap();
        fs::write(&gl_path, r#"{"char_map":{"傷":"伤","額":"额","體":"体","鏡":"镜"},"var_len_phrases":{},"equal_len_phrases":{}}"#).unwrap();

        let write_u16z = |out: &mut Vec<u8>, s: &str| {
            for u in s.encode_utf16() {
                out.extend_from_slice(&u.to_le_bytes());
            }
            out.extend_from_slice(&0u16.to_le_bytes());
        };
        let mut lang_dat = Vec::new();
        lang_dat.extend_from_slice(&4u32.to_le_bytes());
        for (id, s1, s2, s3) in [
            (0u32, "English", "English", "en"),
            (6u32, "Traditional Chinese", "繁體中文", "zh-TW"),
            (7u32, "Simplified Chinese", "简体中文", "zh-CN"),
            (10u32, "Japanese", "日本語", "ja-JP"),
        ] {
            lang_dat.extend_from_slice(&id.to_le_bytes());
            write_u16z(&mut lang_dat, s1);
            write_u16z(&mut lang_dat, s2);
            write_u16z(&mut lang_dat, s3);
            write_u16z(&mut lang_dat, "");
            lang_dat.extend_from_slice(&[0u8; 12]);
        }
        let ui_txt = encode_text_with_encoding(
            concat!(
                "\"Art/2DArt/UIImages/Common/FlagIcons/4K/zhCN\" \"Art/Textures/FlagIcons/4K/zhCN.dds\" 0 0 64 42\r\n",
                "\"Art/2DArt/UIImages/Common/FlagIcons/4K/zhTW\" \"Art/Textures/FlagIcons/4K/zhTW.dds\" 0 0 64 42\r\n",
            ),
            TextEncoding::Utf16LeNoBom,
        );
        let tc_xml = encode_text_with_encoding(
            "<?xml version=\"1.0\"?>\r\n<Props id=\"PathOfExile\">\r\n\t<Font id=\"Normal\" typeface=\"Noto Sans CJK TC\" size=\"38\"/>\r\n</Props>\r\n",
            TextEncoding::Utf16LeBom,
        );
        let en_bit = make_test_datc64(&["Mirror"]);
        let tc_bit = make_test_datc64(&["魔鏡"]);
        let csd_orig = encode_text_with_encoding(
            "description\r\n\t1 base_maximum_life\r\n\t1\r\n\t\t# \"{0:+d} Life\"\r\n\tlang \"Simplified Chinese\"\r\n\t1\r\n\t\t# \"{0:+d} 生命上限\"\r\n\tlang \"Traditional Chinese\"\r\n\t1\r\n\t\t# \"{0:+d}最大生命\"\r\n",
            TextEncoding::Utf16LeBom,
        );
        let extra_vanilla = b"VANILLA_EXTRA_FILE".to_vec();

        let files_spec: Vec<(&str, Vec<u8>)> = vec![
            ("data/balance/languages.dat", lang_dat),
            ("art/uiimages1.txt", ui_txt),
            ("metadata/ui/uisettings.traditional chinese.xml", tc_xml),
            ("data/balance/baseitemtypes.datc64", en_bit),
            ("data/balance/traditional chinese/baseitemtypes.datc64", tc_bit),
            ("data/statdescriptions/stat_descriptions.csd", csd_orig),
            ("data/balance/minimapicons.datc64", extra_vanilla.clone()),
        ];

        let mut base_raw = Vec::new();
        let mut file_recs = Vec::new();
        let mut dir_slice = Vec::new();
        for (vp, data) in &files_spec {
            let off = base_raw.len() as u32;
            let sz = data.len() as u32;
            base_raw.extend_from_slice(data);
            file_recs.push(FileRec {
                path_hash: murmur_hash_64a(vp),
                bundle_index: 0,
                offset: off,
                size: sz,
            });
            dir_slice.extend_from_slice(&1u32.to_le_bytes());
            dir_slice.extend_from_slice(vp.as_bytes());
            dir_slice.push(0u8);
        }
        fs::write(
            b2_dir.join("Content").join("base.bundle.bin"),
            encode_bundle_uncompressed_kraken(&base_raw).unwrap(),
        )
        .unwrap();
        let idx = BundleIndex {
            bundles: vec![BundleRec {
                name: "Content/base".into(),
                uncompressed_size: base_raw.len() as u32,
            }],
            files: file_recs,
            dirs: vec![DirRec {
                path_hash: MURMUR_EMPTY_HASH,
                offset: 0,
                size: dir_slice.len() as u32,
                recursive_size: dir_slice.len() as u32,
            }],
            dir_bundle_raw: encode_bundle_uncompressed_kraken(&dir_slice).unwrap(),
            use_murmur: true,
        };
        fs::write(b2_dir.join("_.index.bin"), idx.serialize().unwrap()).unwrap();

        // 1) Apply Global ZH -> inspect reports has_zh_entries == true
        let r_zh = cmd_apply_global_zh(
            &game_dir, &bak_dir, "zh_cn_full", "native_zhtw", "cn_serif",
            Some(&gl_path), None, false, false, false, &PatchMetaArgs::default(),
        ).unwrap();
        assert_eq!(r_zh["ok"], true);
        let ins1 = cmd_inspect(&game_dir, &bak_dir, false, &[]).unwrap();
        assert_eq!(ins1["is_zh_patched"], true);
        assert_eq!(ins1["has_zh_entries"], true);

        // 2) Apply Functional Patch (colored CSD + priced baseitemtypes + minimapicons) on top of ZH!
        let stage1 = base_tmp.join("stage1");
        fs::create_dir_all(stage1.join("data/statdescriptions")).unwrap();
        fs::create_dir_all(stage1.join("data/balance/traditional chinese")).unwrap();
        let csd_colored_v1 = b"COLORED_V1_CSD";
        let bit_priced_v1 = b"PRICED_V1_BIT";
        fs::write(stage1.join("data/statdescriptions/stat_descriptions.csd"), csd_colored_v1).unwrap();
        fs::write(stage1.join("data/balance/traditional chinese/baseitemtypes.datc64"), bit_priced_v1).unwrap();
        fs::write(stage1.join("data/balance/minimapicons.datc64"), b"BOOSTED_MINIMAP").unwrap();
        let r_p1 = cmd_apply(&game_dir, &stage1, &bak_dir, false, true, &PatchMetaArgs::default()).unwrap();
        assert_eq!(r_p1["ok"], true);
        assert_eq!(r_p1["preserved_zh"], true);

        // 3) Extract with --from-zh-base MUST return pristine un-colored ZH CSD & pristine ZH baseitemtypes (NEVER COLORED_V1_CSD)!
        let ext_zh = base_tmp.join("ext_zh");
        let r_ext = cmd_extract_ext(
            &game_dir, &bak_dir, &ext_zh,
            &[
                "data/statdescriptions/stat_descriptions.csd".into(),
                "data/balance/traditional chinese/baseitemtypes.datc64".into(),
                "data/balance/minimapicons.datc64".into(),
            ],
            false, false, true,
        ).unwrap();
        assert_eq!(r_ext["from_zh_base"], true);
        let (zh_csd_txt, _) = detect_and_decode_text(&fs::read(ext_zh.join("data/statdescriptions/stat_descriptions.csd")).unwrap()).unwrap();
        assert!(zh_csd_txt.contains("生命上限") && !zh_csd_txt.contains("COLORED_V1"));
        assert_eq!(fs::read(ext_zh.join("data/balance/minimapicons.datc64")).unwrap(), extra_vanilla);

        // 4) Clean non-merge rebuild that DROPS baseitemtypes & minimapicons (simulating user turning OFF prices & minimap!)
        //    MUST succeed without error AND revert dropped ZH file back to pristine ZH!
        let stage2 = base_tmp.join("stage2");
        fs::create_dir_all(stage2.join("data/statdescriptions")).unwrap();
        fs::write(stage2.join("data/statdescriptions/stat_descriptions.csd"), b"COLORED_V2_CSD").unwrap();
        let r_p2 = cmd_apply(&game_dir, &stage2, &bak_dir, false, true, &PatchMetaArgs::default()).unwrap();
        assert_eq!(r_p2["ok"], true);
        assert_eq!(r_p2["preserved_zh"], true);

        let ext_live2 = base_tmp.join("ext_live2");
        cmd_extract(&game_dir, &bak_dir, &ext_live2, &[
            "data/statdescriptions/stat_descriptions.csd".into(),
            "data/balance/traditional chinese/baseitemtypes.datc64".into(),
            "data/balance/minimapicons.datc64".into(),
        ], false, true).unwrap();
        assert_eq!(fs::read(ext_live2.join("data/statdescriptions/stat_descriptions.csd")).unwrap(), b"COLORED_V2_CSD");
        let bit_bytes2 = fs::read(ext_live2.join("data/balance/traditional chinese/baseitemtypes.datc64")).unwrap();
        let bit_tbl2 = Datc64Table::parse(&bit_bytes2).unwrap();
        assert_eq!(read_dat_utf16_str(bit_tbl2.var_data, bit_tbl2.read_u64_cell(0, 0)).unwrap(), "魔镜");
        assert_eq!(fs::read(ext_live2.join("data/balance/minimapicons.datc64")).unwrap(), extra_vanilla);

        // 5) Independent restore-price strips ONLY functional patch, keeping ZH 100% intact!
        let r_rp = cmd_restore_price(&game_dir, &bak_dir, None).unwrap();
        assert_eq!(r_rp["ok"], true);
        assert_eq!(r_rp["preserved_zh"], true);
        let ins3 = cmd_inspect(&game_dir, &bak_dir, false, &[]).unwrap();
        assert_eq!(ins3["is_price_patched"], false);
        assert_eq!(ins3["is_zh_patched"], true);
        let ext_live3 = base_tmp.join("ext_live3");
        cmd_extract(&game_dir, &bak_dir, &ext_live3, &["data/statdescriptions/stat_descriptions.csd".into()], false, true).unwrap();
        let (csd3, _) = detect_and_decode_text(&fs::read(ext_live3.join("data/statdescriptions/stat_descriptions.csd")).unwrap()).unwrap();
        assert!(csd3.contains("生命上限") && !csd3.contains("COLORED_V2"));

        // 6) Independent restore-zh restores cleanly to vanilla!
        let r_rz = cmd_restore_zh(&game_dir, &bak_dir, false, None).unwrap();
        assert_eq!(r_rz["ok"], true);
        let ins4 = cmd_inspect(&game_dir, &bak_dir, false, &[]).unwrap();
        assert_eq!(ins4["is_zh_patched"], false);
        assert_eq!(ins4["is_patched"], false);

        let _ = fs::remove_dir_all(&base_tmp);
    }
}
