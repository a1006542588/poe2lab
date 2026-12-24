use sha2::{Digest, Sha256};

fn main() {
    // The helper and the desktop exchange version-specific inspect/write reports.
    // Bind this build to its packaged writer instead of a legacy user hotfix.
    const TOOL: &str = "resources/poe2lab_bundle_tool.exe";
    println!("cargo:rerun-if-changed={TOOL}");
    let bytes = std::fs::read(TOOL).expect("missing desktop bundle tool");
    println!(
        "cargo:rustc-env=POE2LAB_WRITER_SHA256={:x}",
        Sha256::digest(bytes)
    );
    tauri_build::build()
}
