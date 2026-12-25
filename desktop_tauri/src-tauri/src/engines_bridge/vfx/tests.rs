use super::*;
use poe2lab_engines::font_vfx_engine::{compile_vfx_staging, PetProcessMode};

const ENV: &str = "metadata/environmentsettings/sample.env";
const PET: &str = "metadata/effects/spells/lightning_spark/fx/glints.pet";

fn response(data: Value) -> BundleToolResult {
    BundleToolResult {
        command: "fixture".into(),
        exit_code: 0,
        parsed_json: Some(data),
        stdout: String::new(),
        stderr: String::new(),
    }
}

#[test]
fn environment_scan_is_scoped_deduplicated_and_never_silently_truncated() {
    let mut cfg = VfxStagingConfig::default();
    cfg.env_config.disable_clouds = true;
    let selection = VfxSelection::new(&cfg).unwrap();
    let listing = json!({"ok":true, "paths":[PET, ENV, ENV.to_uppercase().replace('/', "\\")],
        "count":3, "total_matched":3, "truncated":false, "from_pristine_backup":false});
    assert_eq!(
        candidates(&response(listing.clone()), &selection).unwrap(),
        (vec![ENV.into()], 1)
    );
    for (key, v) in [
        ("ok", json!(false)),
        ("truncated", json!(true)),
        ("from_pristine_backup", json!(true)),
        ("total_matched", json!(3000)),
        ("count", json!(2)),
        ("paths", json!([PET, null, ENV])),
    ] {
        let mut changed = listing.clone();
        changed[key] = v;
        assert!(candidates(&response(changed), &selection).is_err());
    }
}

#[test]
fn extraction_validates_source_inventory_and_exact_bytes() {
    let dir = tempfile::tempdir().unwrap();
    let file = dir.path().join(ENV);
    fs::create_dir_all(file.parent().unwrap()).unwrap();
    fs::write(&file, b"{}").unwrap();
    let paths = [ENV.to_owned()];
    let valid = json!({"ok":true, "from_pristine_backup":true, "missing":[], "missing_bundle_paths":[],
        "missing_bundles":[], "extracted":[{"virtual_path":ENV, "size":2, "sha256":format!("{:x}",Sha256::digest(b"{}"))}]});
    let check = |v| extracted(&response(v), dir.path(), &paths, true);
    assert_eq!(check(valid.clone()).unwrap()[ENV], b"{}");
    for key in [
        "missing",
        "missing_bundle_paths",
        "missing_bundles",
        "from_pristine_backup",
    ] {
        let mut bad = valid.clone();
        bad[key] = json!([ENV]);
        assert!(check(bad).is_err());
    }
    let mut bad = valid.clone();
    bad["extracted"][0]["virtual_path"] = json!("../other.env");
    assert!(check(bad).is_err());
    fs::write(file, b"[]").unwrap();
    assert!(check(valid).is_err());
}

#[test]
fn no_skill_changes_cannot_be_hidden_by_environment_success() {
    let mut cfg = VfxStagingConfig::default();
    cfg.env_config.disable_clouds = true;
    cfg.enabled_bd_presets = vec!["spark_comet".into()];
    let mut report = VfxStagingReport {
        processed_env: 1,
        output_files: vec![ENV.into()],
        ..Default::default()
    };
    report.per_group.insert("彗星".into(), 0);
    assert!(summary(&report, &cfg, false).is_err());
    cfg.enabled_bd_presets.push("storm_arc".into());
    report.per_group.insert("电弧".into(), 1);
    report.processed_pet = 1;
    report.output_files.push(PET.into());
    let (text, partial) = summary(&report, &cfg, true).unwrap();
    assert!(partial && text.contains("彗星") && text.contains("1/2") && text.contains("替换整个"));
}

#[test]
fn only_own_verified_layer_can_be_replaced() {
    let paths = [PET.to_owned()];
    let mut data = json!({"patch_protocol":32,"is_price_patched":true,"is_zh_patched":false,
        "is_vfx_patched":true,"is_patched":true,"verified_base":true,"external_modified_after_patch":false,
        "third_party_base":false,"third_party_bundles":[],"changed_paths":[],
        "vfx_patched_files":[PET],"vfx_patched_count":1, "target_bundles":{}});
    data["target_bundles"][PET] = json!("Content/poe2lab_vfx");
    check_baseline(&data, &paths).unwrap();
    for (field, value) in [
        ("external_modified_after_patch", json!(true)),
        ("verified_base", json!(false)),
        ("third_party_base", json!(true)),
        ("third_party_bundles", json!(["external"])),
        ("changed_paths", json!([PET])),
        ("vfx_patched_files", json!([])),
    ] {
        let mut changed = data.clone();
        changed[field] = value;
        assert!(check_baseline(&changed, &paths).is_err(), "{field}");
    }
    data["target_bundles"][PET] = json!("poe2lab/price_patch");
    assert!(check_baseline(&data, &paths).is_err());
}

/// Two tiny synthesized Bundles2 records plus a dummy item table. No game assets.
#[cfg(windows)]
#[test]
fn paired_writer_applies_replaces_and_uninstalls_a_synthetic_layer() {
    use base64::{engine::general_purpose::STANDARD, Engine};
    let temp = tempfile::tempdir().unwrap();
    let root = temp.path().join("synthetic");
    let bundles = root.join("Bundles2");
    fs::create_dir_all(bundles.join("Content")).unwrap();
    let index = STANDARD.decode("UQEAAFMBAAA0AAAACAAAAAEAAABRAQAAAAAAAFMBAAAAAAAAAQAAAAAABAAAAAAAAAAAAAAAAAAAAAAAUwEAAMwGAQAAAAwAAABDb250ZW50L2Jhc2WJAAAAAwAAANi2M3G7JmSuAAAAAAAAAAAEAAAA/n1atq4jRYoAAAAABAAAAGQAAAA1SdVYdFsAdgAAAABoAAAAIQAAAAEAAAD+Qv+c5pQq9AAAAACfAAAAnwAAAJ8AAAChAAAANAAAAAgAAAABAAAAnwAAAAAAAAChAAAAAAAAAAEAAAAAAAQAAAAAAAAAAAAAAAAAAAAAAKEAAADMBgEAAABkYXRhL2JhbGFuY2Uvc2ltcGxpZmllZCBjaGluZXNlL2Jhc2VpdGVtdHlwZXMuZGF0YzY0AAEAAABtZXRhZGF0YS9lZmZlY3RzL3NwZWxscy9saWdodG5pbmdfc3BhcmsvZngvZ2xpbnRzLnBldAABAAAAbWV0YWRhdGEvZW52aXJvbm1lbnRzZXR0aW5ncy9zYW1wbGUuZW52AA==").unwrap();
    let base = STANDARD.decode("iQAAAIsAAAA0AAAACAAAAAEAAACJAAAAAAAAAIsAAAAAAAAAAQAAAAAABAAAAAAAAAAAAAAAAAAAAAAAiwAAAMwGQkFTRXZlcnNpb24gNAowCnsiZ3B1X2VtaXR0ZXJzIjpbeyJjdWxsaW5nX3ByaW8iOiJDb3NtZXRpYyIsImN1bGxpbmdfdGFnIjoiTWlzYyIsInBhcnRpY2xlc19jb3VudCI6ODB9XX17ImNsb3VkcyI6eyJ2IjoxfSwiYnJpZ2h0bmVzcyI6MX0=").unwrap();
    fs::write(bundles.join("_.index.bin"), &index).unwrap();
    fs::write(bundles.join("Content/base.bundle.bin"), &base).unwrap();
    let client = BundleToolClient::new(crate::config::get_bundle_tool_exe().unwrap(), root, None);
    let mut cfg = VfxStagingConfig::default();
    cfg.pet_mode = PetProcessMode::DensityScale(0.5);
    cfg.enabled_bd_presets.push("spark_comet".into());
    cfg.env_config.disable_clouds = true;
    // Reapplying 50% must still give 40, not 20. The environment-only
    // replacement must restore the skill even before full uninstallation.
    for i in 0..3 {
        if i == 2 {
            cfg.enabled_bd_presets.clear();
        }
        let selected = VfxSelection::new(&cfg).unwrap();
        let (paths, skipped) = scan(&client, &selected).unwrap();
        assert_eq!((paths.len(), skipped), (if i == 2 { 1 } else { 2 }, 0));
        let snap = PatchSnapshot::read_vfx(&client, &paths).unwrap();
        assert_eq!(snap.vfx, i > 0);
        let work = tempfile::tempdir().unwrap();
        let extract_dir = work.path().join("extract");
        let output = work.path().join("stage");
        let result = client
            .extract(&extract_dir, &paths, !snap.vfx, |_| {})
            .unwrap();
        let files = extracted(&result, &extract_dir, &paths, snap.vfx).unwrap();
        let mut report = compile_vfx_staging(&files, &output, &cfg).unwrap();
        let plan = preview(&client, &snap, &cfg, &report, None)
            .unwrap()
            .unwrap();
        assert_eq!(
            plan["status"],
            if i == 0 { "compatible" } else { "overwrite" }
        );
        let token = plan["plan_token"].as_str();
        let hash = std::mem::take(&mut report.content_sha256);
        assert!(preview(&client, &snap, &cfg, &report, token).is_err());
        report.content_sha256 = hash;
        assert!(preview(&client, &snap, &cfg, &report, token)
            .unwrap()
            .is_none());
        if i == 0 {
            assert_eq!(fs::read(bundles.join("_.index.bin")).unwrap(), index);
        }
        let installed =
            patch_guard::apply_stage(&client, &output, &snap.index, false, true, |_| {}).unwrap();
        assert!(
            applied(&installed, &snap, &report.output_files),
            "{installed:?}"
        );
        let live = work.path().join("readback");
        let targets = [PET.to_owned(), ENV.to_owned()];
        let result = client.extract(&live, &targets, true, |_| {}).unwrap();
        let readback = extracted(&result, &live, &targets, false).unwrap();
        let gpu = std::str::from_utf8(&readback[PET]).unwrap();
        assert!(gpu.contains(if i == 2 {
            "\"particles_count\":80"
        } else {
            "\"particles_count\":40"
        }));
        assert_eq!(readback[ENV], br#"{"brightness":1}"#);
    }
    for active in [true, false] {
        let snap = PatchSnapshot::read_vfx(&client, &[]).unwrap();
        assert_eq!(snap.vfx, active);
        let result = client.restore_vfx(&snap.index, |_| {}).unwrap();
        assert!(restored(&result, &snap), "{result:?}");
        assert_eq!(fs::read(bundles.join("_.index.bin")).unwrap(), index);
        assert_eq!(
            fs::read(bundles.join("Content/base.bundle.bin")).unwrap(),
            base
        );
    }
}
