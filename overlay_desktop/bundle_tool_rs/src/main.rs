use oozextract::Extractor;
use serde::{Deserialize, Serialize};
use sha2::{Digest, Sha256};
use std::collections::HashMap;
use std::env;
use std::fs::{self, File, OpenOptions};
use std::io::{Read, Seek, SeekFrom, Write};
use std::path::{Path, PathBuf};

const BUNDLE_HEADER_SIZE: usize = 60;
const CHUNK_SIZE: usize = 262_144; // 256 KB
const COMPRESSOR_KRAKEN: i32 = 8;
const CUSTOM_BUNDLE_REL_BUNDLES2: &str = "poe2lab/price_patch";
const CUSTOM_BUNDLE_REL_GGPK: &str = "poe2lab_price";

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
    let expected_sizes_end = BUNDLE_HEADER_SIZE + (chunk_count as usize) * 4;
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

fn decompress_bundle_range(bundle_bytes: &[u8], offset: usize, length: usize) -> Result<Vec<u8>, String> {
    if length == 0 {
        return Ok(Vec::new());
    }
    let hdr = parse_bundle_header(bundle_bytes)?;
    let total_uncomp = hdr.uncompressed_size as usize;
    if offset + length > total_uncomp {
        return Err(format!(
            "Requested range {}..{} exceeds bundle uncompressed size {}",
            offset,
            offset + length,
            total_uncomp
        ));
    }
    let csize = (hdr.chunk_size as usize).max(1);
    let start_chunk = offset / csize;
    let end_chunk = (offset + length - 1) / csize;
    let data_start = 12usize + (hdr.head_size as usize);

    let mut chunk_data_offsets = Vec::with_capacity(hdr.chunk_sizes.len());
    let mut cur = data_start;
    for &sz in &hdr.chunk_sizes {
        chunk_data_offsets.push(cur);
        cur += sz as usize;
    }

    let mut out = Vec::with_capacity(length);
    let mut extractor = Extractor::new();
    for ci in start_chunk..=end_chunk {
        if ci >= hdr.chunk_sizes.len() {
            return Err(format!("Chunk index {} out of bounds", ci));
        }
        let comp_start = chunk_data_offsets[ci];
        let comp_len = hdr.chunk_sizes[ci] as usize;
        if comp_start + comp_len > bundle_bytes.len() {
            return Err(format!("Chunk {} truncated in bundle", ci));
        }
        let chunk_uncomp_len = if ci + 1 == hdr.chunk_sizes.len() {
            total_uncomp - ci * csize
        } else {
            csize
        };
        let comp_slice = &bundle_bytes[comp_start..comp_start + comp_len];
        let mut decomp = vec![0u8; chunk_uncomp_len];
        if hdr.compressor == 3 && comp_len == chunk_uncomp_len {
            decomp.copy_from_slice(comp_slice);
        } else {
            extractor
                .read_from_slice(comp_slice, &mut decomp)
                .map_err(|e| format!("Oodle decompress failed on chunk {}: {:?}", ci, e))?;
        }
        let chunk_global_start = ci * csize;
        let slice_start = offset.saturating_sub(chunk_global_start);
        let slice_end = ((offset + length) - chunk_global_start).min(chunk_uncomp_len);
        out.extend_from_slice(&decomp[slice_start..slice_end]);
    }
    Ok(out)
}

fn decompress_bundle_all(bundle_bytes: &[u8]) -> Result<Vec<u8>, String> {
    let hdr = parse_bundle_header(bundle_bytes)?;
    decompress_bundle_range(bundle_bytes, 0, hdr.uncompressed_size as usize)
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
    file_pos_by_hash: HashMap<u64, usize>,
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
    if !bytes.is_empty() && bytes[bytes.len() - 1] == b'/' {
        for &b in &bytes[..bytes.len() - 1] {
            h = (h ^ (b as u64)).wrapping_mul(prime);
        }
    } else {
        for &b in bytes {
            let lb = if (b'A'..=b'Z').contains(&b) { b + 32 } else { b };
            h = (h ^ (lb as u64)).wrapping_mul(prime);
        }
    }
    h = (h ^ (b'+' as u64)).wrapping_mul(prime);
    h = (h ^ (b'+' as u64)).wrapping_mul(prime);
    h
}

impl BundleIndex {
    fn parse(index_bundle_bytes: &[u8]) -> Result<Self, String> {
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
        let mut files = Vec::with_capacity(file_count);
        let mut file_pos_by_hash = HashMap::with_capacity(file_count);
        for i in 0..file_count {
            if pos + 20 > raw.len() {
                return Err("Truncated file record in _.index.bin".into());
            }
            let path_hash = read_u64_le(&raw, pos)?;
            let bundle_index = read_u32_le(&raw, pos + 8)?;
            let offset = read_u32_le(&raw, pos + 12)?;
            let size = read_u32_le(&raw, pos + 16)?;
            pos += 20;
            file_pos_by_hash.insert(path_hash, i);
            files.push(FileRec {
                path_hash,
                bundle_index,
                offset,
                size,
            });
        }

        let dir_count = read_u32_le(&raw, pos)? as usize;
        pos += 4;
        let mut dirs = Vec::with_capacity(dir_count);
        for _ in 0..dir_count {
            if pos + 20 > raw.len() {
                return Err("Truncated dir record in _.index.bin".into());
            }
            dirs.push(DirRec {
                path_hash: read_u64_le(&raw, pos)?,
                offset: read_u32_le(&raw, pos + 8)?,
                size: read_u32_le(&raw, pos + 12)?,
                recursive_size: read_u32_le(&raw, pos + 16)?,
            });
            pos += 20;
        }
        let dir_bundle_raw = raw[pos..].to_vec();
        let use_murmur = dirs
            .first()
            .map(|d| d.path_hash == MURMUR_EMPTY_HASH)
            .unwrap_or(true);
        if let Some(d0) = dirs.first() {
            if d0.path_hash != MURMUR_EMPTY_HASH && d0.path_hash != FNV_EMPTY_HASH {
                return Err(format!("Unsupported index hash algorithm: 0x{:016x}", d0.path_hash));
            }
        }

        Ok(BundleIndex {
            bundles,
            files,
            file_pos_by_hash,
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

    fn find_file(&self, virtual_path: &str) -> Option<&FileRec> {
        let h = self.hash_path(virtual_path);
        self.file_pos_by_hash.get(&h).map(|&idx| &self.files[idx])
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
    fn list_matching_paths<F: Fn(&str) -> bool>(&self, predicate: F) -> Result<Vec<String>, String> {
        let dir_data = decompress_bundle_all(&self.dir_bundle_raw)?;
        let mut results = Vec::new();
        for d in &self.dirs {
            let start = d.offset as usize;
            let end = start + (d.size as usize);
            if end > dir_data.len() {
                continue;
            }
            let slice = &dir_data[start..end];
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
        results.sort();
        results.dedup();
        Ok(results)
    }
}

// =========================================================================
// Content.ggpk Reader & Safe Append/Restore Support (Official Standalone)
// =========================================================================

fn murmur2_ggpk_name(name: &str, version: u32) -> u32 {
    let lower = name.to_lowercase();
    let bytes: Vec<u8> = if version == 4 {
        let mut v = Vec::with_capacity(lower.chars().count() * 4);
        for ch in lower.chars() {
            v.extend_from_slice(&(ch as u32).to_le_bytes());
        }
        v
    } else {
        let mut v = Vec::with_capacity(lower.len() * 2);
        for u in lower.encode_utf16() {
            v.extend_from_slice(&u.to_le_bytes());
        }
        v
    };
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
            let mut s = String::new();
            for i in 0..char_count.saturating_sub(1) {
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
            let mut u16s = Vec::with_capacity(char_count);
            for i in 0..char_count.saturating_sub(1) {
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
        let mut hash = [0u8; 32];
        hash.copy_from_slice(&fixed[16..48]);
        let name_byte_len = name_len * if self.version == 4 { 4 } else { 2 };
        let mut rest = vec![0u8; name_byte_len + entry_count * 12];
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
        let mut hash = [0u8; 32];
        hash.copy_from_slice(&fixed[12..44]);
        let name_byte_len = name_len * if self.version == 4 { 4 } else { 2 };
        let mut nbuf = vec![0u8; name_byte_len];
        self.file.read_exact(&mut nbuf).map_err(|e| e.to_string())?;
        let name = self.read_name_bytes(&nbuf, name_len);
        let data_offset = offset + 44 + (name_byte_len as u64);
        let data_len = (length as u64).saturating_sub(44 + (name_byte_len as u64));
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
        let name_len = u32::from_le_bytes(hdr[8..12].try_into().unwrap()) as usize;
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

    fn append_file_record(&mut self, name: &str, data: &[u8]) -> Result<(u64, [u8; 32]), String> {
        let off = self.file.seek(SeekFrom::End(0)).map_err(|e| e.to_string())?;
        let (nlen, nbytes) = self.encode_name_with_null(name);
        let hash = sha256_bytes(data);
        let rec_len = (44 + nbytes.len() + data.len()) as u32;
        self.file.write_all(&rec_len.to_le_bytes()).map_err(|e| e.to_string())?;
        self.file.write_all(b"FILE").map_err(|e| e.to_string())?;
        self.file.write_all(&nlen.to_le_bytes()).map_err(|e| e.to_string())?;
        self.file.write_all(&hash).map_err(|e| e.to_string())?;
        self.file.write_all(&nbytes).map_err(|e| e.to_string())?;
        self.file.write_all(data).map_err(|e| e.to_string())?;
        Ok((off, hash))
    }

    fn append_dir_record(&mut self, name: &str, entries: &[GgpkDirEntry]) -> Result<(u64, [u8; 32]), String> {
        let mut sorted = entries.to_vec();
        sorted.sort_by_key(|e| e.name_hash);
        let mut combined_hashes = Vec::with_capacity(sorted.len() * 32);
        for e in &sorted {
            let (_, _, chash) = self.read_record_name_and_tag(e.offset)?;
            combined_hashes.extend_from_slice(&chash);
        }
        let dir_hash = sha256_bytes(&combined_hashes);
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

#[derive(Debug, Serialize, Deserialize, Default)]
struct BackupManifest {
    client_kind: String,
    orig_index_sha256: String,
    patched_index_sha256: String,
    patched_files: Vec<String>,
    // For Content.ggpk instant atomic rollback
    ggpk_orig_root_offset: u64,
    ggpk_orig_file_size: u64,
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

fn read_bundle_bytes(client: &ClientKind, bundle_name_no_ext: &str) -> Result<Vec<u8>, String> {
    let rel_with_ext = format!("{}.bundle.bin", bundle_name_no_ext);
    match client {
        ClientKind::Bundles2(b2_dir) => {
            let p = b2_dir.join(rel_with_ext.replace('/', std::path::MAIN_SEPARATOR_STR));
            fs::read(&p).map_err(|e| format!("Failed reading bundle {}: {}", p.display(), e))
        }
        ClientKind::Ggpk(ggpk_path) => {
            let mut g = GgpkArchive::open(ggpk_path, false)?;
            let f = g
                .find_file_path(&format!("Bundles2/{}", rel_with_ext))?
                .ok_or_else(|| format!("Bundle Bundles2/{} not found in Content.ggpk", rel_with_ext))?;
            g.read_file_bytes(&f)
        }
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
    let tmp = backup_dir.join("patch_state.json.tmp");
    let data = serde_json::to_string_pretty(m).map_err(|e| e.to_string())?;
    fs::write(&tmp, data).map_err(|e| e.to_string())?;
    fs::rename(&tmp, &p).map_err(|e| e.to_string())?;
    Ok(())
}

fn atomic_write_file(target: &Path, data: &[u8]) -> Result<(), String> {
    if let Some(parent) = target.parent() {
        fs::create_dir_all(parent).map_err(|e| e.to_string())?;
    }
    let tmp = target.with_extension(format!("tmp.{}", std::process::id()));
    {
        let mut f = File::create(&tmp).map_err(|e| format!("Create temp failed: {}", e))?;
        f.write_all(data).map_err(|e| format!("Write temp failed: {}", e))?;
        f.sync_all().map_err(|e| format!("Sync temp failed: {}", e))?;
    }
    if target.exists() {
        // Windows fs::rename overwrites cleanly on NTFS via MoveFileEx or remove+rename fallback
        if fs::rename(&tmp, target).is_err() {
            let _ = fs::remove_file(target);
            fs::rename(&tmp, target).map_err(|e| format!("Replace failed: {}", e))?;
        }
    } else {
        fs::rename(&tmp, target).map_err(|e| format!("Rename failed: {}", e))?;
    }
    Ok(())
}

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
    false
}

fn cmd_inspect(game_dir: &Path, backup_dir: &Path) -> Result<serde_json::Value, String> {
    let client = detect_client(game_dir)?;
    let kind_str = match client {
        ClientKind::Bundles2(_) => "bundles2",
        ClientKind::Ggpk(_) => "ggpk",
    };
    let cur_idx_bytes = read_current_index_bytes(&client)?;
    let cur_sha = sha256_hex(&cur_idx_bytes);
    let idx = BundleIndex::parse(&cur_idx_bytes)?;
    let has_custom_bundle = idx
        .bundles
        .iter()
        .any(|b| b.name == CUSTOM_BUNDLE_REL_BUNDLES2 || b.name == CUSTOM_BUNDLE_REL_GGPK);

    let targets = idx.list_matching_paths(is_target_price_path)?;
    let mut target_bundles: HashMap<String, String> = HashMap::new();
    for tp in &targets {
        if let Some(fr) = idx.find_file(tp) {
            if let Some(br) = idx.bundles.get(fr.bundle_index as usize) {
                target_bundles.insert(tp.clone(), br.name.clone());
            }
        }
    }
    let mut langs = Vec::new();
    for lang in ["simplified chinese", "traditional chinese", "english"] {
        let probe = if lang == "english" {
            "data/balance/baseitemtypes.datc64".to_string()
        } else {
            format!("data/balance/{}/baseitemtypes.datc64", lang)
        };
        if idx.find_file(&probe).is_some() {
            langs.push(lang.to_string());
        }
    }

    let manifest = load_manifest(backup_dir);
    let backup_exists = backup_dir.join("orig_index.bin").is_file();
    let game_updated_since_patch = manifest
        .as_ref()
        .map(|m| !m.patched_index_sha256.is_empty() && cur_sha != m.patched_index_sha256 && cur_sha != m.orig_index_sha256)
        .unwrap_or(false);

    Ok(serde_json::json!({
        "ok": true,
        "client_kind": kind_str,
        "hash_algo": if idx.use_murmur { "murmur64a" } else { "fnv1a64" },
        "bundle_count": idx.bundles.len(),
        "file_count": idx.files.len(),
        "index_sha256": cur_sha,
        "is_patched": has_custom_bundle,
        "has_backup": backup_exists,
        "game_updated_since_patch": game_updated_since_patch,
        "languages_found": langs,
        "available_targets": targets,
        "target_bundles": target_bundles,
        "patched_files": manifest.map(|m| m.patched_files).unwrap_or_default(),
    }))
}

/// Choose the pristine index bytes (uses saved orig_index.bin when already patched,
/// or live game index if unpatched or if Steam/WeGame updated the game since last patch).
fn get_pristine_index_bytes(client: &ClientKind, backup_dir: &Path) -> Result<(Vec<u8>, bool), String> {
    let cur_bytes = read_current_index_bytes(client)?;
    let cur_sha = sha256_hex(&cur_bytes);
    let cur_idx = BundleIndex::parse(&cur_bytes)?;
    let currently_patched = cur_idx
        .bundles
        .iter()
        .any(|b| b.name == CUSTOM_BUNDLE_REL_BUNDLES2 || b.name == CUSTOM_BUNDLE_REL_GGPK);

    if currently_patched {
        let bak_path = backup_dir.join("orig_index.bin");
        if let Some(m) = load_manifest(backup_dir) {
            if bak_path.is_file() && cur_sha == m.patched_index_sha256 {
                let orig = fs::read(&bak_path).map_err(|e| e.to_string())?;
                if sha256_hex(&orig) == m.orig_index_sha256 {
                    return Ok((orig, true));
                }
            }
        }
    }
    Ok((cur_bytes, false))
}

fn cmd_extract(
    game_dir: &Path,
    backup_dir: &Path,
    out_dir: &Path,
    paths: &[String],
) -> Result<serde_json::Value, String> {
    let client = detect_client(game_dir)?;
    let (pristine_bytes, from_backup) = get_pristine_index_bytes(&client, backup_dir)?;
    let idx = BundleIndex::parse(&pristine_bytes)?;
    fs::create_dir_all(out_dir).map_err(|e| e.to_string())?;

    // Group files by bundle index so each source bundle is read only once
    let mut by_bundle: HashMap<u32, Vec<(String, u32, u32)>> = HashMap::new();
    let mut missing = Vec::new();
    for p in paths {
        let norm = p.replace('\\', "/").trim_start_matches('/').to_ascii_lowercase();
        if let Some(fr) = idx.find_file(&norm) {
            by_bundle
                .entry(fr.bundle_index)
                .or_default()
                .push((norm, fr.offset, fr.size));
        } else {
            missing.push(norm);
        }
    }

    let mut extracted = Vec::new();
    for (bidx, group) in by_bundle {
        let brec = idx
            .bundles
            .get(bidx as usize)
            .ok_or_else(|| format!("Bundle index {} out of bounds", bidx))?;
        let bbytes = read_bundle_bytes(&client, &brec.name)?;
        for (vpath, off, sz) in group {
            let content = decompress_bundle_range(&bbytes, off as usize, sz as usize)?;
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
        "extracted": extracted,
        "missing": missing,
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

fn cmd_apply(game_dir: &Path, stage_dir: &Path, backup_dir: &Path) -> Result<serde_json::Value, String> {
    let client = detect_client(game_dir)?;
    let mut staged = Vec::new();
    collect_staged_files(stage_dir, stage_dir, &mut staged)?;
    if staged.is_empty() {
        return Err("No staged patch files found to apply".into());
    }
    staged.sort_by(|a, b| a.0.cmp(&b.0));

    let (pristine_idx_bytes, used_backup) = get_pristine_index_bytes(&client, backup_dir)?;
    let orig_sha = sha256_hex(&pristine_idx_bytes);

    // Ensure pristine backup is persisted BEFORE modifying any game file!
    fs::create_dir_all(backup_dir).map_err(|e| e.to_string())?;
    let bak_idx_path = backup_dir.join("orig_index.bin");
    if !used_backup || !bak_idx_path.is_file() {
        atomic_write_file(&bak_idx_path, &pristine_idx_bytes)?;
    }

    let mut idx = BundleIndex::parse(&pristine_idx_bytes)?;
    // Strip any stale custom bundle record from index before appending fresh bundle
    let custom_name = match client {
        ClientKind::Bundles2(_) => CUSTOM_BUNDLE_REL_BUNDLES2,
        ClientKind::Ggpk(_) => CUSTOM_BUNDLE_REL_GGPK,
    };

    // Pack all staged files sequentially into ONE uncompressed Kraken bundle
    let mut raw_bundle_payload: Vec<u8> = Vec::new();
    let mut placements: Vec<(String, u32, u32, String)> = Vec::new();
    for (vpath, data) in &staged {
        if idx.find_file(vpath).is_none() {
            return Err(format!(
                "Staged virtual path '{}' does not exist in game _.index.bin",
                vpath
            ));
        }
        let off = raw_bundle_payload.len() as u32;
        let sz = data.len() as u32;
        raw_bundle_payload.extend_from_slice(data);
        placements.push((vpath.clone(), off, sz, sha256_hex(data)));
    }
    let encoded_custom_bundle = encode_bundle_uncompressed_kraken(&raw_bundle_payload)?;

    // Self-check custom bundle decompresses bit-for-bit before touching game dir
    let verify_raw = decompress_bundle_all(&encoded_custom_bundle)?;
    if verify_raw != raw_bundle_payload {
        return Err("Internal error: custom bundle round-trip verification failed".into());
    }

    // Add or reuse custom bundle entry in BundleIndex
    let custom_bidx = if let Some(pos) = idx.bundles.iter().position(|b| b.name == custom_name) {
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

    // Redirect target FileRec entries to our custom bundle
    for (vpath, off, sz, _) in &placements {
        let h = idx.hash_path(vpath);
        let fidx = *idx
            .file_pos_by_hash
            .get(&h)
            .ok_or_else(|| format!("File hash disappeared for {}", vpath))?;
        idx.files[fidx].bundle_index = custom_bidx;
        idx.files[fidx].offset = *off;
        idx.files[fidx].size = *sz;
    }

    let new_idx_bytes = idx.serialize()?;
    let patched_sha = sha256_hex(&new_idx_bytes);

    // Self-check serialized index parses cleanly before touching disk
    let _ = BundleIndex::parse(&new_idx_bytes)?;

    let mut manifest = load_manifest(backup_dir).unwrap_or_default();
    manifest.orig_index_sha256 = orig_sha;
    manifest.patched_index_sha256 = patched_sha.clone();
    manifest.patched_files = placements.iter().map(|p| p.0.clone()).collect();

    match &client {
        ClientKind::Bundles2(b2_dir) => {
            manifest.client_kind = "bundles2".into();
            let custom_disk_path = b2_dir.join(format!("{}.bundle.bin", custom_name).replace('/', std::path::MAIN_SEPARATOR_STR));
            atomic_write_file(&custom_disk_path, &encoded_custom_bundle)?;
            let live_idx_path = b2_dir.join("_.index.bin");
            atomic_write_file(&live_idx_path, &new_idx_bytes)?;
        }
        ClientKind::Ggpk(ggpk_path) => {
            manifest.client_kind = "ggpk".into();
            let mut g = GgpkArchive::open(ggpk_path, true)?;
            if !used_backup || manifest.ggpk_orig_root_offset == 0 {
                manifest.ggpk_orig_root_offset = g.root_dir_offset;
                manifest.ggpk_orig_file_size = fs::metadata(ggpk_path).map_err(|e| e.to_string())?.len();
            }
            let root_dir = g.read_dir(g.root_dir_offset)?;
            let Some((b2_entry_idx, b2_tag, b2_off)) = g.find_child_in_dir(&root_dir, "Bundles2")? else {
                return Err("Bundles2 directory not found in Content.ggpk".into());
            };
            if &b2_tag != b"PDIR" {
                return Err("Bundles2 is not a PDIR in Content.ggpk".into());
            }
            let mut b2_dir = g.read_dir(b2_off)?;

            // Append custom bundle FILE record & updated _.index.bin FILE record
            let custom_fname = format!("{}.bundle.bin", custom_name);
            let (cb_off, _) = g.append_file_record(&custom_fname, &encoded_custom_bundle)?;
            let (idx_off, _) = g.append_file_record("_.index.bin", &new_idx_bytes)?;

            // Update or insert entries inside Bundles2 PDIR
            if let Some((ci, _, _)) = g.find_child_in_dir(&b2_dir, &custom_fname)? {
                b2_dir.entries[ci].offset = cb_off;
            } else {
                b2_dir.entries.push(GgpkDirEntry {
                    name_hash: murmur2_ggpk_name(&custom_fname, g.version),
                    offset: cb_off,
                });
            }
            if let Some((ii, _, _)) = g.find_child_in_dir(&b2_dir, "_.index.bin")? {
                b2_dir.entries[ii].offset = idx_off;
            } else {
                return Err("_.index.bin entry missing in Content.ggpk/Bundles2".into());
            }
            let (new_b2_off, _) = g.append_dir_record(&b2_dir.name, &b2_dir.entries)?;
            let mut new_root_entries = root_dir.entries.clone();
            new_root_entries[b2_entry_idx].offset = new_b2_off;
            let (new_root_off, _) = g.append_dir_record(&root_dir.name, &new_root_entries)?;
            g.update_root_pointer(new_root_off)?;
        }
    }

    // Post-write full readback verification!
    let verify_idx_bytes = read_current_index_bytes(&client)?;
    let verify_idx = BundleIndex::parse(&verify_idx_bytes)?;
    let verify_bundle_bytes = read_bundle_bytes(&client, custom_name)?;
    for (vpath, _, _, expected_sha) in &placements {
        let fr = verify_idx
            .find_file(vpath)
            .ok_or_else(|| format!("Post-write verify missing {}", vpath))?;
        let got = decompress_bundle_range(&verify_bundle_bytes, fr.offset as usize, fr.size as usize)?;
        if sha256_hex(&got) != *expected_sha {
            // Auto-rollback immediately!
            let _ = cmd_restore(game_dir, backup_dir);
            return Err(format!("Post-write SHA-256 verification failed for {}; auto-rolled back!", vpath));
        }
    }

    save_manifest(backup_dir, &manifest)?;
    Ok(serde_json::json!({
        "ok": true,
        "client_kind": manifest.client_kind,
        "patched_count": placements.len(),
        "patched_files": manifest.patched_files,
        "custom_bundle_bytes": encoded_custom_bundle.len(),
        "patched_index_sha256": patched_sha,
        "verified_readback": true,
    }))
}

fn cmd_restore(game_dir: &Path, backup_dir: &Path) -> Result<serde_json::Value, String> {
    let client = detect_client(game_dir)?;
    let bak_idx_path = backup_dir.join("orig_index.bin");
    let manifest = load_manifest(backup_dir);
    let cur_bytes = read_current_index_bytes(&client)?;
    let cur_sha = sha256_hex(&cur_bytes);
    let cur_idx = BundleIndex::parse(&cur_bytes)?;
    let is_patched = cur_idx
        .bundles
        .iter()
        .any(|b| b.name == CUSTOM_BUNDLE_REL_BUNDLES2 || b.name == CUSTOM_BUNDLE_REL_GGPK);

    if !is_patched {
        // Clean up any leftover custom bundle file safely
        if let ClientKind::Bundles2(ref b2_dir) = client {
            let cp = b2_dir.join(format!("{}.bundle.bin", CUSTOM_BUNDLE_REL_BUNDLES2).replace('/', std::path::MAIN_SEPARATOR_STR));
            let _ = fs::remove_file(&cp);
            if let Some(parent) = cp.parent() {
                let _ = fs::remove_dir(parent);
            }
        }
        return Ok(serde_json::json!({
            "ok": true,
            "already_original": true,
            "message": "客户端当前已是原版状态（未检测到流放实验室物价补丁），无需还原。",
        }));
    }

    if !bak_idx_path.is_file() {
        return Err("未找到原始 _.index.bin 备份，无法自动还原（请在 Steam/WeGame 中点击「验证游戏文件完整性」即可无损恢复）。".into());
    }
    let orig_bytes = fs::read(&bak_idx_path).map_err(|e| e.to_string())?;
    let orig_sha = sha256_hex(&orig_bytes);

    if let Some(ref m) = manifest {
        if !m.orig_index_sha256.is_empty() && orig_sha != m.orig_index_sha256 {
            return Err("原始备份文件 SHA-256 校验不一致，已中止还原保护游戏文件。".into());
        }
        if !m.patched_index_sha256.is_empty() && cur_sha != m.patched_index_sha256 {
            return Err("检测到游戏客户端在安装物价补丁后发生过官方更新，为避免覆盖新版索引已中止还原。".into());
        }
    }

    match &client {
        ClientKind::Bundles2(b2_dir) => {
            atomic_write_file(&b2_dir.join("_.index.bin"), &orig_bytes)?;
            let cp = b2_dir.join(format!("{}.bundle.bin", CUSTOM_BUNDLE_REL_BUNDLES2).replace('/', std::path::MAIN_SEPARATOR_STR));
            let _ = fs::remove_file(&cp);
            if let Some(parent) = cp.parent() {
                let _ = fs::remove_dir(parent);
            }
        }
        ClientKind::Ggpk(ggpk_path) => {
            let m = manifest.as_ref().ok_or_else(|| "Missing GGPK backup manifest".to_string())?;
            if m.ggpk_orig_root_offset == 0 {
                return Err("GGPK restore offset missing in manifest".into());
            }
            let mut g = GgpkArchive::open(ggpk_path, true)?;
            g.update_root_pointer(m.ggpk_orig_root_offset)?;
            if m.ggpk_orig_file_size > 0 {
                let _ = g.file.set_len(m.ggpk_orig_file_size);
                let _ = g.file.sync_all();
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
        let _ = save_manifest(backup_dir, &m);
    }

    Ok(serde_json::json!({
        "ok": true,
        "restored": true,
        "orig_index_sha256": orig_sha,
        "message": "已 100% 无损还原原始游戏索引并清理物价补丁文件！",
    }))
}

fn parse_arg(args: &[String], flag: &str) -> Option<String> {
    args.windows(2).find(|w| w[0] == flag).map(|w| w[1].clone())
}

fn run() -> Result<serde_json::Value, String> {
    let args: Vec<String> = env::args().collect();
    if args.len() < 2 {
        return Err("Usage: poe2lab_bundle_tool <inspect|extract|apply|restore> --game <dir> [--backup-dir <dir>] [--out <dir>] [--paths <csv>] [--stage-dir <dir>]".into());
    }
    let cmd = args[1].as_str();
    let game_dir = PathBuf::from(parse_arg(&args, "--game").ok_or("Missing --game <dir>")?);
    let backup_dir = PathBuf::from(
        parse_arg(&args, "--backup-dir")
            .unwrap_or_else(|| game_dir.join(".poe2lab_price_backup").to_string_lossy().into_owned()),
    );

    match cmd {
        "inspect" => cmd_inspect(&game_dir, &backup_dir),
        "extract" => {
            let out_dir = PathBuf::from(parse_arg(&args, "--out").ok_or("Missing --out <dir>")?);
            let paths_csv = parse_arg(&args, "--paths").ok_or("Missing --paths <csv>")?;
            let paths: Vec<String> = paths_csv
                .split(',')
                .map(|s| s.trim().to_string())
                .filter(|s| !s.is_empty())
                .collect();
            cmd_extract(&game_dir, &backup_dir, &out_dir, &paths)
        }
        "apply" => {
            let stage_dir = PathBuf::from(parse_arg(&args, "--stage-dir").ok_or("Missing --stage-dir <dir>")?);
            cmd_apply(&game_dir, &stage_dir, &backup_dir)
        }
        "restore" => cmd_restore(&game_dir, &backup_dir),
        _ => Err(format!("Unknown subcommand: {}", cmd)),
    }
}

fn main() {
    match run() {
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
