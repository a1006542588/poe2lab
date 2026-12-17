fn main() {
    // Increase default Windows main thread stack reserve from 1 MB to 8 MB
    // so deep Oodle/BC7/security-hook frames can never trigger stack exhaustion.
    if std::env::var("CARGO_CFG_TARGET_ENV").as_deref() == Ok("msvc") {
        println!("cargo:rustc-link-arg=/STACK:8388608");
    }
}
