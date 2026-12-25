//! Expedition remnant and recipe book artwork. The BC7 writer expects
//! straight RGBA, and handles mip generation and premultiplication itself.
use crate::expedition_advisor::{expedition_33_runes_catalog, ExpeditionRuneDef};
use ab_glyph::{point, Font, FontVec, ScaleFont};
use image::{
    codecs::png::PngDecoder, imageops, DynamicImage, ImageDecoder, Pixel, Rgba, RgbaImage,
};
use std::io::Cursor;

// Physical tile order, not the advisor's recommendation order. The last three
// slots of the fourth row are not runes.
const ATLAS_KEYS: [&str; 33] = [
    "death",
    "power",
    "bond",
    "time",
    "soul",
    "life",
    "oath",
    "ward",
    "sky",
    "earth",
    "opulent",
    "wisdom",
    "rebirth",
    "protective",
    "stone",
    "arcane",
    "adaptive",
    "bloodletting",
    "cyclonic",
    "toxic",
    "enrage",
    "fire",
    "cold",
    "lightning",
    "tempest",
    "electrocuting",
    "gasp",
    "prismatic",
    "celestial",
    "momentum",
    "vision",
    "tidal",
    "moon",
];

pub struct RuneRenderer {
    atlas: RgbaImage,
    font: FontVec,
    catalog: Vec<ExpeditionRuneDef>,
}

impl RuneRenderer {
    pub fn new(atlas_png: &[u8], font_bytes: &[u8]) -> Result<Self, String> {
        let decoder =
            PngDecoder::new(Cursor::new(atlas_png)).map_err(|_| "航海符文图集读取失败")?;
        if !matches!(decoder.dimensions(), (864, 384) | (1152, 512)) {
            return Err("航海符文图集尺寸与 9×4 布局不符".into());
        }
        let atlas = DynamicImage::from_decoder(decoder)
            .map_err(|_| "航海符文图集解码失败")?
            .into_rgba8();
        let font =
            FontVec::try_from_vec(font_bytes.to_vec()).map_err(|_| "航海符文字体读取失败")?;
        Ok(Self {
            atlas,
            font,
            catalog: expedition_33_runes_catalog(),
        })
    }

    /// `original` is the already-decoded straight RGBA mip 0 for the classic
    /// style. Never substitute a different style if those bytes are invalid.
    pub fn render(
        &self,
        key: &str,
        width: u32,
        height: u32,
        original: Option<&[u8]>,
        traditional: bool,
    ) -> Result<Vec<u8>, String> {
        let size = width.min(height);
        if size < 24 || width.max(height) > 1024 || width.max(height) > size * 2 {
            return Err(format!("航海符文尺寸异常：{width}×{height}"));
        }
        let rune = self
            .catalog
            .iter()
            .find(|r| r.key == key)
            .ok_or("未知航海符文")?;
        let art = match original {
            Some(bytes) if bytes.len() == (width * height * 4) as usize => {
                RgbaImage::from_raw(width, height, bytes.to_vec()).ok_or("符文原图无效")?
            }
            Some(_) => return Err("符文原图长度与尺寸不符".into()),
            None => {
                let i = ATLAS_KEYS
                    .iter()
                    .position(|&k| k == key)
                    .ok_or("缺少符文图块")? as u32;
                let tile = self.atlas.width() / 9;
                imageops::crop_imm(&self.atlas, i % 9 * tile, i / 9 * tile, tile, tile).to_image()
            }
        };
        if !art.pixels().any(|p| p[3] != 0) {
            return Err("符文图块为空".into());
        }
        let mut canvas = RgbaImage::new(width, height);
        let art_size = size * 82 / 100;
        let scaled = resize_art(art, art_size);
        imageops::replace(&mut canvas, &scaled, ((width - art_size) / 2).into(), 0);

        let color = match rune.tier.as_str() {
            "TRAP" => [255, 119, 112],
            "S" => [255, 224, 92],
            "A" => [114, 255, 184],
            _ if rune.is_rare => [232, 172, 255],
            _ => [161, 226, 255],
        };
        let text = if traditional { &rune.tw } else { &rune.zh };
        self.caption(&mut canvas, text, color)?;
        Ok(canvas.into_raw())
    }

    fn caption(&self, canvas: &mut RgbaImage, text: &str, color: [u8; 3]) -> Result<(), String> {
        let (w, h) = canvas.dimensions();
        // Fit the two CJK characters by advance, then center the actual ink
        // bounds. Font ascent includes whitespace and would clip the baseline.
        let em = (w.min(h) as f32 * 0.42).floor();
        let font = self.font.as_scaled(1.0);
        let advance: f32 = text.chars().map(|c| font.h_advance(font.glyph_id(c))).sum();
        if text.chars().count() != 2 || !advance.is_finite() || advance <= 0.0 {
            return Err("航海符文标签异常".into());
        }
        let font = self.font.as_scaled(em * 2.0 / advance);
        let mut pen = 0.0;
        let mut outlines = Vec::with_capacity(2);
        let (mut left, mut top, mut right, mut bottom) = (i32::MAX, i32::MAX, i32::MIN, i32::MIN);
        for ch in text.chars() {
            let id = font.glyph_id(ch);
            if id.0 == 0 {
                return Err(format!("航海符文字体缺字：{ch}"));
            }
            let glyph = id.with_scale_and_position(font.scale(), point(pen, 0.0));
            let outline = self.font.outline_glyph(glyph).ok_or("符文标签缺少字形")?;
            let bounds = outline.px_bounds();
            left = left.min(bounds.min.x as i32);
            top = top.min(bounds.min.y as i32);
            right = right.max(bounds.max.x as i32);
            bottom = bottom.max(bounds.max.y as i32);
            outlines.push(outline);
            pen += font.h_advance(id);
        }
        let (tw, th) = (right - left, bottom - top);
        let pad = (w.min(h) as i32 / 24).max(1);
        if tw <= 0 || th <= 0 || tw + 2 * pad > w as i32 || th + 2 * pad > h as i32 / 2 {
            return Err("航海符文标签超出可用区域".into());
        }
        let x = (w as i32 - tw) / 2;
        let y = h as i32 - th - pad;
        // A rounded dark backing keeps the high-contrast label readable over
        // light original artwork and leaves the texture corners transparent.
        let radius = (th / 3).max(2);
        for py in y - pad..h as i32 {
            for px in x - pad..x + tw + pad {
                let dx = (x - pad + radius - px)
                    .max(px - (x + tw + pad - 1 - radius))
                    .max(0);
                let dy = (y - pad + radius - py)
                    .max(py - (h as i32 - 1 - radius))
                    .max(0);
                if dx * dx + dy * dy <= radius * radius {
                    canvas
                        .get_pixel_mut(px as u32, py as u32)
                        .blend(&Rgba([8, 7, 17, 235]));
                }
            }
        }
        for outline in outlines {
            let bb = outline.px_bounds();
            let ox = (x + bb.min.x as i32 - left) as u32;
            let oy = (y + bb.min.y as i32 - top) as u32;
            outline.draw(|gx, gy, cov| {
                let alpha = (cov.clamp(0.0, 1.0).sqrt() * 255.0).round() as u8;
                canvas
                    .get_pixel_mut(ox + gx, oy + gy)
                    .blend(&Rgba([color[0], color[1], color[2], alpha]));
            });
        }
        Ok(())
    }
}

// Filter in premultiplied space to avoid dark fringes around the emblem.
fn resize_art(mut art: RgbaImage, size: u32) -> RgbaImage {
    for p in art.pixels_mut() {
        let alpha = u16::from(p[3]);
        for ch in &mut p.0[..3] {
            *ch = ((u16::from(*ch) * alpha + 127) / 255) as u8;
        }
    }
    let mut out = imageops::resize(&art, size, size, imageops::FilterType::Lanczos3);
    for p in out.pixels_mut() {
        let alpha = u16::from(p[3]);
        for ch in &mut p.0[..3] {
            *ch = if alpha == 0 {
                0
            } else {
                ((u16::from(*ch) * 255 + alpha / 2) / alpha).min(255) as u8
            };
        }
    }
    out
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::{collections::HashSet, fs, path::Path};

    fn renderer() -> RuneRenderer {
        let root = Path::new(env!("CARGO_MANIFEST_DIR")).join("../../src-tauri/resources");
        RuneRenderer::new(
            &fs::read(root.join("icons/expedition_runes_banana.png")).unwrap(),
            &fs::read(root.join("fonts/ChillRoundM.ttf")).unwrap(),
        )
        .unwrap()
    }

    #[test]
    fn all_runes_have_art_and_localized_labels_on_both_surfaces() {
        let r = renderer();
        assert_eq!(r.catalog.len(), 33);
        let keys: HashSet<_> = r.catalog.iter().map(|r| r.key.as_str()).collect();
        assert_eq!(keys, HashSet::from(ATLAS_KEYS));
        assert_eq!(
            (ATLAS_KEYS[0], ATLAS_KEYS[1], ATLAS_KEYS[11]),
            ("death", "power", "wisdom")
        );
        for size in [60, 68, 76, 92] {
            let mut art = HashSet::new();
            for key in ATLAS_KEYS {
                let pixels = r.render(key, size, size, None, false).unwrap();
                let half = (size * size * 2) as usize;
                assert_eq!(pixels.len(), 2 * half);
                assert!(art.insert(pixels[..half].to_vec()));
                assert!(pixels[half..]
                    .chunks_exact(4)
                    .any(|p| p[0] >= 110 && p[1] >= 115 && p[3] == 255));
                assert_eq!(pixels[pixels.len() - 1], 0);
                if size == 60 {
                    let tw = r.render(key, size, size, None, true).unwrap();
                    assert_eq!(tw[..half], pixels[..half]);
                    let rune = r.catalog.iter().find(|r| r.key == key).unwrap();
                    assert_eq!(tw == pixels, rune.tw == rune.zh);
                }
            }
        }
    }

    #[test]
    fn classic_keeps_straight_alpha_and_rejects_incomplete_inputs() {
        let r = renderer();
        let original = [200, 130, 60, 128].repeat(68 * 68);
        let pixels = r.render("power", 68, 68, Some(&original), false).unwrap();
        let center = (68 * 22 + 34) * 4;
        for i in 0..4 {
            assert!(pixels[center + i].abs_diff(original[i]) <= 1);
        }
        assert!(r
            .render("power", 68, 68, Some(&original[..100]), false)
            .is_err());
        assert!(r
            .render("power", 68, 68, Some(&vec![0; original.len()]), false)
            .is_err());
        assert!(r.render("absent", 68, 68, None, false).is_err());
        assert!(r.render("power", u32::MAX, 0, None, false).is_err());
        assert!(r.render("power", 68, u32::MAX, None, false).is_err());
        assert!(RuneRenderer::new(b"not an atlas", b"not a font").is_err());
    }
}
