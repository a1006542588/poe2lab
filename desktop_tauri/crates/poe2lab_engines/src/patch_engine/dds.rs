//! The streaming thumbnail has its own DDS layout, not necessarily the same
//! channel order or compression as the large texture.
use std::fmt;

pub(super) const GAME_PREFIX: usize = 28;

#[derive(Debug, Clone, PartialEq, Eq)]
pub enum IconDdsError {
    /// An unsupported encoding can be left intact as a pair.
    Unsupported(String),
    /// Truncation, unexpected sizes or mismatched resources must stop the write.
    Invalid(String),
}
use IconDdsError::{Invalid, Unsupported};

impl fmt::Display for IconDdsError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Unsupported(s) | Invalid(s) => f.write_str(s),
        }
    }
}

impl std::error::Error for IconDdsError {}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum DdsPixelFormat {
    Rgba8UnormDx10,
    Rgba8Legacy,
    Bgra8,
    Dxt5Bc3,
}

impl DdsPixelFormat {
    pub(super) fn swap_red_blue_if_bgra(self, bytes: &mut [u8]) {
        if self == Self::Bgra8 {
            for pixel in bytes.chunks_exact_mut(4) {
                pixel.swap(0, 2);
            }
        }
    }

    pub(super) fn append_pixels(self, output: &mut Vec<u8>, rgba: &[u8]) {
        let start = output.len();
        output.extend_from_slice(rgba);
        self.swap_red_blue_if_bgra(&mut output[start..]);
    }
}

#[derive(Debug, Clone, Copy)]
pub struct DdsHeaderInfo {
    pub width: u32,
    pub height: u32,
    pub mip_count: u32,
    pub header_len: usize,
    pub format: DdsPixelFormat,
}

impl DdsHeaderInfo {
    fn dimensions(&self, level: u32) -> (u32, u32) {
        ((self.width >> level).max(1), (self.height >> level).max(1))
    }

    // Called only after bounding the icon dimensions and mip count.
    pub(super) fn mip_len(&self, level: u32) -> usize {
        let (w, h) = self.dimensions(level);
        match self.format {
            DdsPixelFormat::Dxt5Bc3 => (w.div_ceil(4) * h.div_ceil(4) * 16) as usize,
            _ => (w * h * 4) as usize,
        }
    }
}

pub fn parse_dds_header(raw: &[u8]) -> Result<DdsHeaderInfo, String> {
    parse(raw, false, false).map_err(|e| e.to_string())
}

fn parse(raw: &[u8], companion: bool, full: bool) -> Result<DdsHeaderInfo, IconDdsError> {
    let name = if companion { ".dds.header" } else { ".dds" };
    if raw.len() < 128 || &raw[..4] != b"DDS " {
        return Err(Invalid(format!("{name} 文件头缺失或被截断")));
    }
    let word = |i: usize| u32::from_le_bytes(raw[i..i + 4].try_into().unwrap());
    if word(4) != 124 || word(76) != 32 || word(8) & 0x1007 != 0x1007 {
        return Err(Invalid(format!("{name} 文件头结构异常")));
    }
    let (width, height) = (word(16), word(12));
    let mip_count = word(28).max(1);
    if width == 0
        || height == 0
        || mip_count > width.max(height).ilog2() + 1
        || (companion && word(28) == 0)
        || (full && (width > 2048 || height > 2048 || (!companion && width.min(height) < 32)))
        || word(24) > 1
        || word(112) != 0
    {
        return Err(Invalid(format!(
            "{name} 图标尺寸或层数异常：{width}×{height}，{mip_count} 层"
        )));
    }
    let fourcc = &raw[84..88];
    let header_len = if fourcc == b"DX10" { 148 } else { 128 };
    if raw.len() < header_len || (full && raw.len() == header_len) {
        return Err(Invalid(format!("{name} 文件被截断")));
    }
    let flags = word(80);
    let unsupported = || {
        let fourcc = word(84);
        let bits = word(88);
        let [r, g, b, a] = [word(92), word(96), word(100), word(104)];
        Unsupported(format!(
            "{name} 不支持的 DDS 像素格式：FourCC=0x{fourcc:08X}，flags=0x{flags:X}，\
             {bits} 位，RGBA 掩码={r:08X}/{g:08X}/{b:08X}/{a:08X}"
        ))
    };
    let format = match fourcc {
        b"DX10" => {
            if flags & 4 == 0 || word(132) != 3 || word(136) != 0 || word(140) != 1 || word(144) > 4
            {
                return Err(Invalid(format!("{name} DX10 二维图标结构异常")));
            }
            match word(128) {
                28 | 29 => DdsPixelFormat::Rgba8UnormDx10,
                87 | 91 => DdsPixelFormat::Bgra8,
                77 | 78 => DdsPixelFormat::Dxt5Bc3,
                dxgi => {
                    return Err(Unsupported(format!(
                        "{name} 不支持的 DDS 格式：DXGI={dxgi}"
                    )))
                }
            }
        }
        b"DXT5" if flags & 4 != 0 => DdsPixelFormat::Dxt5Bc3,
        // DDPF_RGB | DDPF_ALPHAPIXELS. No FourCC is normal here. Never infer
        // the channel order from file length or assume X8 is an alpha channel.
        [0, 0, 0, 0] if flags == 0x41 && word(88) == 32 => {
            match [word(92), word(96), word(100), word(104)] {
                [0xff, 0xff00, 0xff0000, 0xff000000] => DdsPixelFormat::Rgba8Legacy,
                [0xff0000, 0xff00, 0xff, 0xff000000] => DdsPixelFormat::Bgra8,
                _ => return Err(unsupported()),
            }
        }
        _ => return Err(unsupported()),
    };
    let info = DdsHeaderInfo {
        width,
        height,
        mip_count,
        header_len,
        format,
    };
    if full {
        let expected = header_len + (0..mip_count).map(|i| info.mip_len(i)).sum::<usize>();
        if raw.len() != expected {
            return Err(Invalid(format!(
                "{name} 纹理长度异常：预期 {expected}，实际 {}",
                raw.len()
            )));
        }
        if format != DdsPixelFormat::Dxt5Bc3 && word(8) & 8 != 0 && word(20) != width * 4 {
            return Err(Invalid(format!("{name} 像素行跨度与尺寸不符")));
        }
        if !companion && format == DdsPixelFormat::Dxt5Bc3 && (width % 4 != 0 || height % 4 != 0) {
            return Err(Unsupported(format!(
                "{name} 暂不支持非整块 BC3 纹理：{width}×{height}"
            )));
        }
    }
    Ok(info)
}

pub(super) fn checked_layout(
    main: &[u8],
    companion: Option<&[u8]>,
) -> Result<(DdsHeaderInfo, Option<DdsHeaderInfo>), IconDdsError> {
    let primary = parse(main, false, true);
    let tail = companion
        .map(|raw| {
            let embedded = raw
                .get(GAME_PREFIX..)
                .ok_or_else(|| Invalid(".dds.header 前缀被截断".into()))?;
            parse(embedded, true, true)
        })
        .transpose();
    // A corrupt file remains an error even if the other encoding is unsupported.
    if let Err(e @ Invalid(_)) = tail {
        return Err(e);
    }
    let (primary, tail) = (primary?, tail?);
    if let Some(tail) = tail {
        if tail.mip_count > primary.mip_count
            || primary.dimensions(primary.mip_count - tail.mip_count) != (tail.width, tail.height)
        {
            return Err(Invalid(".dds.header 缩略图与主图的尺寸或层数不匹配".into()));
        }
        if tail.format == DdsPixelFormat::Dxt5Bc3 && primary.format != tail.format {
            return Err(Unsupported("不支持原始像素主图与 BC3 缩略图组合".into()));
        }
    }
    Ok((primary, tail))
}

/// Non-rendering preflight, shared with the actual stamper so unsupported
/// textures never get partially overwritten or silently reinterpreted.
pub fn check_icon_dds_pair(main: &[u8], companion: &[u8]) -> Result<(), IconDdsError> {
    checked_layout(main, Some(companion)).map(|_| ())
}

/// Expedition UI textures use the paired writer's BC7 codec, *not* the
/// inventory stamper. Accept only the streaming layout we can round-trip:
/// square BC7 mip chain + game prefix + a legacy RGBA8 mip tail.
pub fn check_rune_dds_pair(main: &[u8], companion: &[u8]) -> Result<u32, IconDdsError> {
    let thumbnail = companion
        .get(GAME_PREFIX..)
        .ok_or_else(|| Invalid("符文缩略图缺少前缀".into()))?;
    let tail = parse(thumbnail, true, true)?;
    if main.len() < 148 || &main[..4] != b"DDS " {
        return Err(Invalid("符文主图文件头缺失".into()));
    }
    let word = |offset: usize| u32::from_le_bytes(main[offset..offset + 4].try_into().unwrap());
    let size = word(16);
    let levels = word(28);
    if word(4) != 124
        || word(8) & 0x21007 != 0x21007
        || word(76) != 32
        || word(24) > 1
        || word(112) != 0
        || !(32..=256).contains(&size)
        || word(12) != size
        || !(tail.mip_count..=size.ilog2() + 1).contains(&levels)
    {
        return Err(Invalid("符文主图尺寸或层数异常".into()));
    }
    if word(80) != 4
        || &main[84..88] != b"DX10"
        || !matches!(word(128), 98 | 99)
        || word(132) != 3
        || word(136) != 0
        || word(140) != 1
        || word(144) > 2
        || tail.format != DdsPixelFormat::Rgba8Legacy
    {
        return Err(Unsupported("符文需为 BC7 主图和 RGBA8 缩略图".into()));
    }
    let payload = (0..levels)
        .map(|i| (size >> i).div_ceil(4).pow(2) * 16)
        .sum::<u32>();
    let small = size >> (levels - tail.mip_count);
    let prefix =
        |offset: usize| u32::from_le_bytes(companion[offset..offset + 4].try_into().unwrap());
    if main.len() != 148 + payload as usize
        || (tail.width, tail.height) != (small, small)
        || prefix(0) != 3
        || prefix(4) != size
        || prefix(8) != size
        || prefix(12) != levels
        || prefix(20) as usize != thumbnail.len()
        || prefix(24) as usize != main.len()
    {
        return Err(Invalid("符文主图与缩略图的层级或长度不匹配".into()));
    }
    Ok(size)
}

#[cfg(test)]
mod tests {
    use super::super::{
        encode_rgba8_dds, stamp_icon_dds_and_header, ProceduralStampKind, ProceduralStampSpec,
    };
    use super::*;
    use image::{Rgba, RgbaImage};

    fn set(bytes: &mut [u8], offset: usize, value: u32) {
        bytes[offset..offset + 4].copy_from_slice(&value.to_le_bytes());
    }

    // Synthetic fixture matching the 108×108 7-mip main and 27×27 5-mip
    // thumbnail on both clients. Unequal R/B and partial alpha expose accidental
    // channel swaps or a second premultiplication.
    fn fixture() -> (Vec<u8>, Vec<u8>) {
        let img = |size| RgbaImage::from_pixel(size, size, Rgba([230, 95, 54, 170]));
        let main = encode_rgba8_dds(&img(108), 7).0;
        let mut tail = vec![0xab; GAME_PREFIX];
        tail.extend(encode_rgba8_dds(&img(27), 5).0);
        (main, tail)
    }

    fn spec() -> ProceduralStampSpec {
        ProceduralStampSpec {
            kind: ProceduralStampKind::RegularTablet,
            top_label: "12E".into(),
            bottom_left_badge: "B".into(),
            accent_rgb: [245, 196, 72],
            bg_rgb: [63, 26, 15],
            waystone_tier: None,
        }
    }

    // Transform a known DX10 RGBA image to a different disk layout without
    // calling any of the new DDS parsing or channel conversion code.
    fn convert(input: &[u8], prefix: usize, legacy: bool, bgra: bool, srgb: bool) -> Vec<u8> {
        let mut result = input[..prefix + 128].to_vec();
        if legacy {
            let (red, blue) = if bgra {
                (0xff0000, 0xff)
            } else {
                (0xff, 0xff0000)
            };
            for (i, value) in [0x41, 0, 32, red, 0xff00, blue, 0xff000000]
                .into_iter()
                .enumerate()
            {
                set(&mut result, prefix + 80 + i * 4, value);
            }
        } else {
            result.extend_from_slice(&input[prefix + 128..prefix + 148]);
            let fmt = match (bgra, srgb) {
                (true, false) => 87,
                (true, true) => 91,
                (false, false) => 28,
                (false, true) => 29,
            };
            set(&mut result, prefix + 128, fmt);
        }
        let payload = &input[prefix + 148..];
        if bgra {
            for px in payload.chunks_exact(4) {
                result.extend_from_slice(&[px[2], px[1], px[0], px[3]]);
            }
        } else {
            result.extend_from_slice(payload);
        }
        result
    }

    #[test]
    fn legacy_rgba_bgra_and_dx10_srgb_preserve_each_independent_pixel_order() {
        let (main, tail) = fixture();
        let font = std::fs::read(
            std::path::Path::new(env!("CARGO_MANIFEST_DIR"))
                .join("../../src-tauri/resources/fonts/ChillRoundM.ttf"),
        )
        .unwrap();
        let stamp = |main: &[u8], tail: &[u8]| {
            check_icon_dds_pair(main, tail).unwrap();
            let (out, companion) =
                stamp_icon_dds_and_header(main, Some(tail), &spec(), Some(&font)).unwrap();
            (out, companion.unwrap())
        };
        let (ref_main, ref_tail) = stamp(&main, &tail);
        assert!(ref_main != main && ref_tail != tail);
        for (legacy, bgra, srgb) in [
            (true, false, false),
            (true, true, false),
            (false, true, false),
            (false, true, true),
            (false, false, true),
        ] {
            let to_main = |raw: &[u8]| convert(raw, 0, legacy, bgra, srgb);
            let to_tail = |raw: &[u8]| convert(raw, GAME_PREFIX, !legacy, !bgra, srgb);
            let (large, small) = (to_main(&main), to_tail(&tail));
            let (out, thumb) = stamp(&large, &small);
            assert!(
                out == to_main(&ref_main),
                "main: legacy={legacy}, bgra={bgra}"
            );
            assert!(
                thumb == to_tail(&ref_tail),
                "tail: legacy={legacy}, bgra={bgra}"
            );
        }
    }

    #[test]
    fn unsupported_encodings_report_the_format_and_never_guess() {
        let (main, tail) = fixture();
        let mut legacy = convert(&main, 0, true, true, false);
        set(&mut legacy, 104, 0);
        let err = check_icon_dds_pair(&legacy, &tail).unwrap_err();
        assert!(matches!(err, Unsupported(_)));
        let message = err.to_string();
        assert!(
            message.contains("FourCC=0x00000000")
                && message.contains("32 位")
                && message.contains("00FF0000/0000FF00/000000FF/00000000")
        );
        let mut unsupported = main.clone();
        set(&mut unsupported, 128, 98);
        assert!(matches!(check_icon_dds_pair(&unsupported, &tail),
            Err(Unsupported(s)) if s.contains("DXGI=98")));
        let mut old_tail = convert(&tail, GAME_PREFIX, true, false, false);
        set(&mut old_tail, GAME_PREFIX + 80, 4);
        old_tail[GAME_PREFIX + 84..GAME_PREFIX + 88].copy_from_slice(b"DXT1");
        assert!(matches!(check_icon_dds_pair(&main, &old_tail),
            Err(Unsupported(s)) if s.contains(".dds.header") && s.contains("0x31545844")));
        assert!(matches!(
            check_icon_dds_pair(&unsupported, &tail[..80]),
            Err(Invalid(_))
        ));
    }

    #[test]
    fn preflight_and_stamper_reject_broken_or_mismatched_pairs_before_painting() {
        let (main, tail) = fixture();
        let reject = |main: &[u8], tail: &[u8]| {
            let err = check_icon_dds_pair(main, tail).unwrap_err();
            assert!(matches!(err, Invalid(_)));
            let stamped = stamp_icon_dds_and_header(main, Some(tail), &spec(), None);
            assert_eq!(stamped.unwrap_err(), err.to_string());
        };
        for n in [0, 127, 147, main.len() - 1] {
            reject(&main[..n], &tail);
        }
        for n in [0, 27, 155, 175, tail.len() - 1] {
            reject(&main, &tail[..n]);
        }
        let mut extra = tail.clone();
        extra.push(0);
        reject(&main, &extra);
        for (offset, value) in [
            (4, 0),
            (16, 0),
            (12, u32::MAX),
            (20, 2),
            (28, 10),
            (76, 16),
            (140, 2),
        ] {
            let mut broken = main.clone();
            set(&mut broken, offset, value);
            reject(&broken, &tail);
        }
        let mut mismatch = vec![0; GAME_PREFIX];
        mismatch.extend(encode_rgba8_dds(&RgbaImage::new(26, 27), 5).0);
        reject(&main, &mismatch);
    }
}
