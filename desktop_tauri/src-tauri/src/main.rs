// Prevents an additional console window on Windows in release builds.
#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

fn main() {
    let args: Vec<String> = std::env::args().collect();
    if args.iter().any(|a| a == "--self-test") {
        let out_path = args
            .windows(2)
            .find(|w| w[0] == "--self-test-out")
            .map(|w| w[1].as_str());
        let code = poe2lab_desktop_lib::run_self_test(out_path);
        std::process::exit(code);
    }
    poe2lab_desktop_lib::run()
}
