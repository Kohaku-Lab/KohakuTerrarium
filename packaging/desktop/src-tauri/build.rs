const COMMANDS: &[&str] = &[
    "source_page_ready",
    "get_desktop_capabilities",
    "desktop_window_focused",
    "navigate_main",
    "request_desktop_attention",
    "open_external",
    "open_sandbox_file",
    "show_notification",
    "show_action_notification",
    "hide_action_notification",
    "get_autostart",
    "set_autostart",
    "set_desktop_theme",
    "take_deep_link",
    "smoke_ack",
    "check_shell_update",
    "install_shell_update",
    "keep_shell_update",
    "open_overlay_window",
    "close_overlay_window",
    "overlay_start_drag",
    "overlay_set_bounds",
    "overlay_resize",
    "overlay_placement",
    "overlay_get_bounds",
    "overlay_get_viewport",
    "overlay_set_hit_regions",
    "overlay_ack",
    "overlay_present",
    "show_overlay_window",
    "overlay_open_settings",
    "reset_overlay_window",
    "focus_session",
    "get_close_to_tray",
    "set_close_to_tray",
    "set_attention_state",
    "set_tray_items",
    "set_tray_sessions",
    "get_summon_shortcut",
    "set_summon_shortcut",
    "take_pending_opens",
    "open_popout_window",
    "popout_ack",
    "popout_return",
    "popout_dock",
    "popout_ghost",
    "popout_chip",
    "set_window_chrome",
    "show_context_menu",
    "set_keep_awake",
    "add_recent_session",
    "get_explorer_verbs",
    "set_explorer_verbs",
    "get_backend_status",
    "restart_backend",
    "open_logs",
    "repair_runtime",
    "export_diagnostics",
    "start_file_drag",
    "clipboard_file_paths",
    "pick_folder",
    "pick_files",
    "save_file",
    "save_picture",
    "open_picture_window",
    "get_shell_settings",
    "patch_shell_settings",
];

fn main() {
    tauri_build::try_build(
        tauri_build::Attributes::new()
            .app_manifest(tauri_build::AppManifest::new().commands(COMMANDS)),
    )
    .expect("failed to run tauri-build");
    // A test that makes an app needs the controls of Windows that `main.rs` gets with its manifest.
    if std::env::var("CARGO_CFG_TARGET_ENV").as_deref() == Ok("msvc") {
        println!("cargo:rustc-link-arg-tests=/MANIFEST:EMBED");
        println!(
            "cargo:rustc-link-arg-tests=/MANIFESTDEPENDENCY:type='win32' \
             name='Microsoft.Windows.Common-Controls' version='6.0.0.0' \
             publicKeyToken='6595b64144ccf1df' language='*' processorArchitecture='*'"
        );
    }
}
