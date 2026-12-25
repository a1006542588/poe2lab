use super::*;
use serde_json::Value;
use std::path::PathBuf;

const PET: &str = "metadata/effects/spells/lightning_spark/fx/glints.pet";
const AO: &str = "metadata/effects/spells/lightning_spark/glints.ao";
const WEATHER: &str = "metadata/environmentsettings/test.env";
const BURST: &str = r#"{"culling_prio":"Cosmetic","culling_tag":"Misc","particles_count":80}"#;

fn gpu(emitters: &str) -> String {
    format!("version 4\r\n0\r\n{{\"gpu_emitters\":[{emitters}],\"other\":0.1234567890123456789}}\n")
}

// Never use a shared staging directory, even when the same tests run concurrently.
struct Stage(PathBuf);
impl Stage {
    fn new() -> Self {
        use std::sync::atomic::{AtomicUsize, Ordering};
        static SERIAL: AtomicUsize = AtomicUsize::new(0);
        let root = std::env::temp_dir().canonicalize().unwrap();
        let path = root.join(format!(
            "poe2lab-vfx-{}-{}",
            std::process::id(),
            SERIAL.fetch_add(1, Ordering::Relaxed)
        ));
        fs::create_dir(&path).unwrap();
        Self(path)
    }
}
impl Drop for Stage {
    fn drop(&mut self) {
        if self.0.canonicalize().as_ref().ok() == Some(&self.0) {
            let _ = fs::remove_dir_all(&self.0);
        }
    }
}

#[test]
fn catalog_and_selection_fail_closed() {
    let catalog = list_vfx_bd_presets();
    assert_eq!(catalog.len(), 16);
    let mut ids = BTreeSet::new();
    let mut names = BTreeSet::new();
    let mut prefixes = BTreeSet::new();
    for group in catalog {
        assert!(ids.insert(&group.id) && names.insert(&group.name));
        assert!((0.10..1.).contains(&group.recommended_density));
        assert!(!group.target_path_prefixes.is_empty());
        for prefix in &group.target_path_prefixes {
            assert!(
                prefix.starts_with(SPELLS) && prefix.len() > SPELLS.len() && prefix.ends_with('/')
            );
            assert!(prefixes.insert(prefix) && is_vfx_path_safe(&format!("{prefix}fx/glint.pet")));
        }
    }
    let mut cfg = VfxStagingConfig::default();
    assert!(VfxSelection::new(&cfg).is_err());
    cfg.env_config.disable_clouds = true;
    let env = VfxSelection::new(&cfg).unwrap();
    assert_eq!(env.prefixes(), [ENV]);
    assert!(env.allows(WEATHER) && !env.allows(PET));
    cfg.enabled_bd_presets = vec!["unknown".into()];
    assert!(VfxSelection::new(&cfg).is_err());
    cfg.enabled_bd_presets = vec!["spark_comet".into(); 2];
    assert!(VfxSelection::new(&cfg).is_err());
    cfg.enabled_bd_presets.pop();
    cfg.env_config = Default::default();
    let skills = VfxSelection::new(&cfg).unwrap();
    assert!(skills.allows(PET) && skills.allows(AO) && !skills.allows(WEATHER));
    assert!(!skills.allows(&PET.replace("lightning_spark/", "lightning_spark_alt/")));
    for density in [0., 0.099, 1.001, f32::NAN, f32::INFINITY] {
        cfg.pet_mode = PetProcessMode::DensityScale(density);
        assert!(VfxSelection::new(&cfg).is_err());
    }
    cfg.pet_mode = PetProcessMode::Recommended;
    for flag in 0..3 {
        let mut unsafe_cfg = cfg.clone();
        match flag {
            0 => unsafe_cfg.outline_preserving_ground_smoke = false,
            1 => unsafe_cfg.ao_config.clear_particles = true,
            _ => unsafe_cfg.ao_config.clear_effect_skin_mesh = true,
        }
        assert!(VfxSelection::new(&unsafe_cfg).is_err());
    }
}

#[test]
fn protected_and_invalid_paths_are_rejected_before_staging() {
    assert!(is_vfx_path_safe(
        &PET.to_ascii_uppercase().replace('/', "\\")
    ));
    for relative in [
        "monsters_effects/test.pet",
        "boss.ao",
        "TeleGraph.pet",
        "Warning.pet",
        "fx/impact_aoe.pet",
        "fx/whirlwind_storm_circle.pet",
        "fx/bell_comboring_active.pet",
        "fx/poison_cloud.pet",
        "fx/toxic_cloud_start.pet",
        "fx/burning_ground.pet",
        "fx/mainprojectile_lightning.pet",
        "fx/cometbody.pet",
        "shared/glints.pet",
        "fx/../file.pet",
        "fx//invalid.pet",
        "nul.pet",
        "COM1.ao",
        "bad:stream.pet",
        "fx/.hidden.ao",
        "fx/bad./file.pet",
        "fx/fog.ffx",
        "fx/a.env",
    ] {
        assert!(
            !is_vfx_path_safe(&format!("{SPELLS}lightning_spark/{relative}")),
            "{relative}"
        );
    }
    for path in [
        "metadata/monsters/a.ao",
        "shaders/x.hlsl",
        "metadata/environmentsettings/test.pet",
        "metadata/effects/fogofwar/delirium.fxgraph",
    ] {
        assert!(!is_vfx_path_safe(path));
    }
}

#[test]
fn real_headers_and_encoding_round_trip_without_reformatting() {
    for version in ["version 4", "version 5"] {
        let text = gpu(BURST)
            .replace("version 4", version)
            .replace("\"other\"", "\"标记✨\"");
        for wide in [false, true] {
            for bom in [false, true] {
                let bytes = Encoding { wide, bom }.write(&text);
                let (enc, decoded) = Encoding::read(&bytes).unwrap();
                assert_eq!((enc.wide, enc.bom), (wide, bom));
                assert_eq!(decoded, text);
                assert_eq!(enc.write(&decoded), bytes);
                let (changed, n) = scale_gpu(&decoded, PetProcessMode::Recommended, 0.25).unwrap();
                assert_eq!(n, 1);
                assert_eq!(changed, text.replace("count\":80", "count\":20"));
            }
        }
    }
    for damaged in [&[255, 254, 0][..], &[255, 254, 0, 216], &[0x80], b"a\0b"] {
        assert!(Encoding::read(damaged).is_none());
    }
    let mixed = gpu(BURST).replace("\n0\r", "\n6\r");
    for bad in [
        "0",
        "{}",
        "version 5\n0\n{",
        "version 4\n0\n{}",
        &mixed,
        &gpu(BURST).replace("version 4", "version 3"),
    ] {
        assert!(parse_gpu(bad).is_none());
    }
}

#[test]
fn scales_only_eligible_bursts_and_preserves_unrelated_literals() {
    let guarded = [
        BURST.replace("Cosmetic", "Gameplay"),
        BURST.replace("Cosmetic", "Important"),
        BURST.replace("Misc", "Other"),
        BURST.replace("80", "0"),
        BURST.replace("80", "1"),
        BURST.replace('{', "{\"use_pps\":true,"),
        BURST.replace('{', "{\"lock_to_screen\":true,"),
        BURST.replace('{', "{\"is_persistent\":true,"),
        BURST.replace('{', "{\"count_type\":\"Expression\","),
    ]
    .join(",");
    let range = r#"{"culling_prio":"Cosmetic","culling_tag":"Misc","count_type":"Random","particles_count_min":0,"particles_count_max":24}"#;
    let fixed = BURST
        .replace('{', "{\"count_type\":\"Fixed\",")
        .replace("80", "24");
    let low = BURST.replace("80", "5");
    let text = gpu(&format!("{guarded},{BURST},{range},{fixed},{low}"));
    let (smart, n) = scale_gpu(&text, PetProcessMode::SmartCulling, 0.40).unwrap();
    assert_eq!(n, 3);
    assert_eq!(
        smart,
        gpu(&format!(
            "{guarded},{},{},{},{low}",
            BURST.replace("80", "48"),
            range.replace("24", "14"),
            fixed.replace("24", "14")
        ))
    );
    let (manual, n) = scale_gpu(&text, PetProcessMode::DensityScale(0.10), 0.40).unwrap();
    assert_eq!(n, 4);
    assert!(
        manual.contains(&guarded)
            && manual.contains("\"particles_count_min\":0,\"particles_count_max\":2")
    );
    assert_eq!(
        scale_gpu(&text, PetProcessMode::DensityScale(1.), 0.40),
        Some((text.clone(), 0))
    );
}

#[test]
fn v4_implicit_ranges_and_v5_fixed_counts_keep_their_original_shape() {
    let range = r#"{"culling_prio":"Cosmetic","culling_tag":"Misc","particles_count_min":8,"particles_count_max":16}"#;
    let zero = range.replace(":8,", ":0,");
    let small = range.replace(":8,", ":2,").replace(":16}", ":3}");
    let guarded = [
        range.replace(":8,", ":20,"), // reversed range
        range.replace(",\"particles_count_max\":16", ""),
        range.replace('{', "{\"particles_count\":5,"),
        range.replace('{', "{\"count_type\":\"Fixed\","),
        range.replace('{', "{\"count_type\":\"PPS\","),
        range.replace('{', "{\"use_pps\":true,"),
        range.replace("Cosmetic", "Important"),
        BURST.replace('{', "{\"count_type\":\"Random\","),
    ]
    .join(",");
    let input = gpu(&format!("{range},{zero},{small},{guarded}"));
    let (scaled, count) = scale_gpu(&input, PetProcessMode::DensityScale(0.25), 0.4).unwrap();
    assert_eq!(count, 3);
    assert_eq!(
        scaled,
        gpu(&format!(
            "{},{},{},{guarded}",
            range.replace(":8,", ":2,").replace(":16}", ":4}"),
            zero.replace(":16}", ":4}"),
            small.replace(":2,", ":1,").replace(":3}", ":1}")
        ))
    );
    let fixed =
        gpu(&BURST.replace('{', "{\"count_type\":\"Fixed\",")).replace("version 4", "version 5");
    assert_eq!(
        scale_gpu(&fixed, PetProcessMode::Recommended, 0.40),
        Some((fixed.replace("80", "32"), 1))
    );
}

#[test]
fn environment_is_explicit_selective_and_idempotent() {
    let input = r#"{"clouds":{},"rain":{},"screenspace_fog":{},"global_illumination":{},"area":{"name":"test","player_environment_ao":"Metadata/Effects/weather_attachments/test/dust.ao"},"directional_light":{"shadows_enabled":true},"precision":1.12345678901234567890}"#;
    let mut cfg = EnvOptimizeConfig::default();
    assert_eq!(environment(input, &cfg), Some((input.into(), 0)));
    cfg.disable_rain = true;
    let (rain_only, count) = environment(input, &cfg).unwrap();
    assert_eq!(count, 1);
    assert!(rain_only.contains("\"clouds\":{}") && !rain_only.contains("\"rain\""));
    cfg.disable_clouds = true;
    cfg.disable_screenspace_fog = true;
    cfg.disable_global_illumination = true;
    cfg.disable_player_environment_ao = true;
    cfg.disable_directional_shadows = true;
    let (output, n) = environment(input, &cfg).unwrap();
    assert_eq!(n, 6);
    assert_eq!(
        output,
        r#"{"area":{"name":"test"},"directional_light":{"shadows_enabled":false},"precision":1.12345678901234567890}"#
    );
    assert_eq!(environment(&output, &cfg), Some((output.clone(), 0)));
    for other in [
        r#"{"area":{"player_environment_ao":"metadata/effects/environment/wisp.ao"}}"#,
        r#"{"area":{"player_environment_ao":"metadata/effects/weather_attachments/boss/warning.ao"}}"#,
        r#"{"area":{"player_environment_ao":2}}"#,
    ] {
        assert_eq!(environment(other, &cfg), Some((other.to_owned(), 0)));
    }
    assert!(environment("{", &cfg).is_none());
}

#[test]
fn compile_reports_skips_and_repeats_from_the_same_baseline() {
    let input = BTreeMap::from([
        (
            PET.to_uppercase().replace('/', "\\"),
            gpu(BURST).into_bytes(),
        ),
        (
            AO.to_string(),
            b"version 3\nclient { WindEvents { strength = 4 } }".to_vec(),
        ),
        (WEATHER.to_string(), br#"{"clouds":{}}"#.to_vec()),
        (PET.replace("glints", "hazard"), gpu(BURST).into_bytes()),
        (PET.replace("glints", "legacy"), b"0".to_vec()),
        (PET.replace("glints", "bad"), vec![255, 254, 1]),
        (
            PET.replace("glints", "single"),
            gpu(&BURST.replace("80", "1")).into_bytes(),
        ),
    ]);
    let mut cfg = VfxStagingConfig::default();
    cfg.enabled_bd_presets.push("spark_comet".into());
    cfg.env_config.disable_clouds = true;
    let a = Stage::new();
    let b = Stage::new();
    let report = compile_vfx_staging(&input, &a.0, &cfg).unwrap();
    assert_eq!(
        (
            report.processed_ao,
            report.processed_pet,
            report.processed_env,
            report.emitters
        ),
        (1, 1, 1, 1)
    );
    assert_eq!(
        (report.skipped_unsafe, report.unsupported, report.unchanged),
        (1, 2, 1)
    );
    assert_eq!(report.per_group.values().copied().collect::<Vec<_>>(), [2]);
    assert_eq!(report.output_files.len(), 3);
    let repeat = compile_vfx_staging(&input, &b.0, &cfg).unwrap();
    assert_eq!(report.content_sha256, repeat.content_sha256);
    for path in report.output_files {
        assert_eq!(
            fs::read(a.0.join(&path)).unwrap(),
            fs::read(b.0.join(&path)).unwrap()
        );
    }
    let mut duplicate = input;
    duplicate.insert(PET.to_string(), gpu(BURST).into_bytes());
    assert!(compile_vfx_staging(&duplicate, &Stage::new().0, &cfg).is_err());
}

fn read_samples(root: &Path, dir: &Path, samples: &mut BTreeMap<String, Vec<u8>>) {
    for entry in fs::read_dir(dir).unwrap() {
        let entry = entry.unwrap();
        let path = entry.path();
        assert!(path.canonicalize().unwrap().starts_with(root));
        let kind = entry.file_type().unwrap();
        if kind.is_dir() {
            read_samples(root, &path, samples);
        } else if kind.is_file()
            && matches!(
                path.extension().and_then(|s| s.to_str()),
                Some("pet" | "ao" | "env")
            )
        {
            let name = path
                .strip_prefix(root)
                .unwrap()
                .to_str()
                .unwrap()
                .replace('\\', "/")
                .to_ascii_lowercase();
            assert!(samples.insert(name, fs::read(path).unwrap()).is_none());
        }
    }
}

// Compare parsed trees after reverting exactly the three allowed numeric fields.
fn check_gpu(before: &str, after: &str) -> usize {
    let mut old = before.splitn(3, '\n');
    let mut new = after.splitn(3, '\n');
    assert_eq!((old.next(), old.next()), (new.next(), new.next()));
    let original: Value = serde_json::from_str(old.next().unwrap()).unwrap();
    let mut edited: Value = serde_json::from_str(new.next().unwrap()).unwrap();
    let mut changed = 0;
    for (idx, emitter) in edited["gpu_emitters"]
        .as_array_mut()
        .unwrap()
        .iter_mut()
        .enumerate()
    {
        let source = &original["gpu_emitters"][idx];
        if source == emitter {
            continue;
        }
        assert_eq!(source["culling_prio"], "Cosmetic");
        assert_eq!(source["culling_tag"], "Misc");
        for flag in ["lock_to_screen", "is_persistent", "use_pps"] {
            assert_ne!(source[flag], true);
        }
        for key in [
            "particles_count",
            "particles_count_min",
            "particles_count_max",
        ] {
            if source[key] == emitter[key] {
                continue;
            }
            assert!((1..source[key].as_u64().unwrap()).contains(&emitter[key].as_u64().unwrap()));
            emitter[key] = source[key].clone();
        }
        changed += 1;
    }
    assert_eq!(original, edited);
    assert!(changed > 0);
    changed
}

// Fixture AO uses indented blocks. Project away only permitted sections, retaining
// all animation, particle, mesh, sound, script, and event lines byte for byte.
fn retained_ao(text: &str, cfg: &AoTrimConfig) -> String {
    let mut lines = text.split_inclusive('\n');
    let mut kept = String::new();
    while let Some(line) = lines.next() {
        kept.push_str(line);
        let selected = match line.trim() {
            "ScreenShake" => cfg.clear_screen_shake,
            "WindEvents" => cfg.clear_wind_events,
            "TrailsEffects" => cfg.clear_trails,
            "Lights" => cfg.clear_lights,
            _ => false,
        };
        if selected {
            let open = lines.next().unwrap();
            assert_eq!(open.trim(), "{");
            kept.push_str(open);
            let indent = &line[..line.len() - line.trim_start().len()];
            let closing = lines
                .find(|s| s.trim_end().strip_prefix(indent) == Some("}"))
                .unwrap();
            kept.push_str(closing);
        }
    }
    kept
}

fn check_environment(before: &str, after: &str, cfg: &EnvOptimizeConfig) {
    let mut expected: Value = serde_json::from_str(before).unwrap();
    for (enabled, key) in [
        (cfg.disable_screenspace_fog, "screenspace_fog"),
        (cfg.disable_clouds, "clouds"),
        (cfg.disable_rain, "rain"),
    ] {
        if enabled && expected[key].is_object() {
            expected.as_object_mut().unwrap().remove(key);
        }
    }
    if cfg.disable_directional_shadows && expected["directional_light"]["shadows_enabled"] == true {
        expected["directional_light"]["shadows_enabled"] = Value::Bool(false);
    }
    if cfg.disable_player_environment_ao
        && expected["area"]["player_environment_ao"]
            .as_str()
            .is_some_and(is_weather_attachment)
    {
        if let Some(area) = expected.get_mut("area").and_then(Value::as_object_mut) {
            area.remove("player_environment_ao");
        }
    }
    assert_eq!(expected, serde_json::from_str::<Value>(after).unwrap());
    assert_eq!(environment(after, cfg).unwrap().1, 0);
}

#[test]
#[ignore = "requires locally extracted AO/PET/ENV offline copies; no game access"]
fn offline_vfx_profiles() {
    let root = PathBuf::from(
        std::env::var_os("POE2LAB_VFX_FIXTURE")
            .expect("set POE2LAB_VFX_FIXTURE to target/vfx-local/samples"),
    )
    .canonicalize()
    .unwrap();
    let fixtures = Path::new(env!("CARGO_MANIFEST_DIR"))
        .join("../../target/vfx-local")
        .canonicalize()
        .unwrap();
    assert_eq!(root.parent(), Some(fixtures.as_path()));
    assert!(matches!(
        root.file_name().and_then(|v| v.to_str()),
        Some("samples" | "cn-baseline" | "global-baseline")
    ));
    let mut files = BTreeMap::new();
    read_samples(&root, &root, &mut files);
    for ext in [".ao", ".pet", ".env"] {
        let n = files.keys().filter(|p| p.ends_with(ext)).count();
        assert!(n > 0);
        println!("offline input {ext}={n}");
    }
    let groups = list_vfx_bd_presets();
    for profile in ["conservative", "balanced", "lean", "environment"] {
        let mut cfg = VfxStagingConfig::default();
        let lean = profile == "lean";
        let env_only = profile == "environment";
        cfg.pet_mode = match profile {
            "conservative" => PetProcessMode::SmartCulling,
            "lean" => PetProcessMode::DensityScale(0.15),
            _ => PetProcessMode::Recommended,
        };
        if !env_only {
            cfg.enabled_bd_presets = groups.iter().map(|g| g.id.clone()).collect();
        }
        cfg.ao_config.clear_lights = lean;
        cfg.ao_config.clear_trails = lean;
        cfg.ao_config.clear_wind_events = !env_only;
        cfg.ao_config.clear_screen_shake = !env_only;
        cfg.env_config = EnvOptimizeConfig {
            disable_screenspace_fog: lean || env_only,
            disable_clouds: profile != "conservative",
            disable_rain: profile != "conservative",
            disable_player_environment_ao: lean,
            disable_directional_shadows: lean,
            disable_global_illumination: false,
        };
        let selected = VfxSelection::new(&cfg).unwrap();
        let stage = Stage::new();
        let r = compile_vfx_staging(&files, &stage.0, &cfg).unwrap();
        let written = r.output_files.len();
        assert_eq!(
            files.len(),
            written + r.skipped_unsafe + r.unsupported + r.unchanged
        );
        assert_eq!(written, r.processed_pet + r.processed_ao + r.processed_env);
        assert_eq!(
            r.skipped_unsafe,
            files.keys().filter(|p| !selected.allows(p)).count()
        );
        assert_eq!(r.per_group.len(), if env_only { 0 } else { groups.len() });
        assert_eq!(
            r.processed_pet + r.processed_ao,
            r.per_group.values().sum::<usize>()
        );
        assert_eq!(cfg.env_config.enabled(), r.processed_env > 0);
        assert_eq!(env_only, r.processed_pet == 0 && r.processed_ao == 0);
        let mut output = BTreeMap::new();
        read_samples(&stage.0, &stage.0, &mut output);
        assert_eq!(output.keys().cloned().collect::<Vec<_>>(), r.output_files);
        let mut emitters = 0;
        for (path, bytes) in &output {
            assert!(selected.allows(path) && !protected_vfx_path(path));
            let (original, before) = Encoding::read(&files[path]).unwrap();
            let (current, after) = Encoding::read(bytes).unwrap();
            assert_eq!((original.wide, original.bom), (current.wide, current.bom));
            assert_ne!(before, after);
            if path.ends_with(".pet") {
                emitters += check_gpu(&before, &after);
            } else if path.ends_with(".ao") {
                assert_eq!(
                    retained_ao(&before, &cfg.ao_config),
                    retained_ao(&after, &cfg.ao_config)
                );
                assert_eq!(trim_ao_v3(path, &after, &cfg.ao_config).unwrap().1, 0);
            } else {
                check_environment(&before, &after, &cfg.env_config);
            }
        }
        assert_eq!(emitters, r.emitters);
        println!("{profile}: written={written} ao={} pet={} env={} emitters={emitters} protected_or_out_of_scope={} unsupported={} unchanged={}", r.processed_ao, r.processed_pet, r.processed_env, r.skipped_unsafe, r.unsupported, r.unchanged);
        if !env_only {
            for g in groups {
                let belongs = |p: &str| {
                    g.target_path_prefixes
                        .iter()
                        .any(|prefix| p.starts_with(prefix))
                };
                let hits = output.keys().filter(|p| belongs(p)).count();
                let total = files.keys().filter(|p| belongs(p)).count();
                assert!(total > 0, "missing samples for {}", g.id);
                assert_eq!(r.per_group[&g.name], hits);
                println!(
                    "  {}: applied={hits} skipped={} total={total}",
                    g.id,
                    total - hits
                );
            }
        }
    }
}
