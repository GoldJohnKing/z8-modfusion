#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

fn main() {
    let args: Vec<String> = std::env::args().collect();
    if args.iter().any(|a| a == "--verify-bundle") {
        match z8_modfusion_gui_lib::verify_embedded_bundle() {
            Ok(summary) => {
                println!("{summary}");
                std::process::exit(0);
            }
            Err(err) => {
                eprintln!("BUNDLE VERIFY FAILED: {err}");
                std::process::exit(1);
            }
        }
    }
    z8_modfusion_gui_lib::run()
}
