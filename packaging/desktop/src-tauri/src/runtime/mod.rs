//! Health and control of the backend process, for the app page and the tray.

pub mod diagnostics;
pub mod redact;
pub mod repair;
pub mod stats;

use std::thread;
use std::time::Duration;

use serde_json::{json, Value};
use tauri::{AppHandle, Manager, State};
use tauri_plugin_opener::OpenerExt;

use crate::backend::{self, Backend, Phase};
use crate::os::image;
use crate::tray::{self, TrayState};

/// File in the config folder that tells `kt open` where this app is installed.
pub const SHELL_RECORD: &str = "desktop-shell.json";
const BYTES_PER_MB: u64 = 1024 * 1024;
const LINE_REFRESH: Duration = Duration::from_secs(20);
const LINE_FIRST_DELAY: Duration = Duration::from_secs(5);

/// The tray's one-line summary formatted with caller-supplied templates.
pub fn status_line_with(
    phase: Phase,
    memory: Option<u64>,
    running_template: &str,
    phase_template: &str,
) -> String {
    match (phase, memory) {
        (Phase::Running, Some(bytes)) => {
            let mb = (bytes / BYTES_PER_MB).to_string();
            running_template.replace("{mb}", &mb)
        }
        (phase, _) => phase_template.replace("{phase}", phase.name()),
    }
}

/// The tray's one-line summary: "Backend: running - 612 MB".
#[cfg(test)]
pub fn status_line(phase: Phase, memory: Option<u64>) -> String {
    status_line_with(
        phase,
        memory,
        tray::DEFAULT_BACKEND_RUNNING,
        tray::DEFAULT_BACKEND_PHASE,
    )
}

/// Everything the settings panel shows about the backend.
pub fn describe(backend: &Backend, usage: Option<(u64, usize)>) -> Value {
    json!({
        "state": backend.phase().name(),
        "port": backend.port(),
        "pid": backend.pid(),
        "uptimeSec": backend.uptime_secs(),
        "restarts": backend.restarts(),
        "memoryBytes": usage.map(|(bytes, _)| bytes),
        "processes": usage.map(|(_, count)| count),
    })
}

/// Record where this app is installed so `kt open` can hand it folders and session files.
pub fn publish_shell_path(app: &AppHandle) {
    let Ok(exe) = image::program() else {
        return;
    };
    let directory = backend::config_dir(app);
    if std::fs::create_dir_all(&directory).is_ok() {
        let _ = std::fs::write(
            directory.join(SHELL_RECORD),
            json!({ "exe": exe }).to_string(),
        );
    }
}

/// Put the current backend summary in the tray menu.
pub fn refresh_tray_line(app: &AppHandle) {
    let backend = app.state::<Backend>();
    let usage = backend.pid().and_then(stats::collect);
    tray::set_backend_status(
        app,
        &app.state::<TrayState>(),
        backend.phase(),
        usage.map(|(bytes, _)| bytes),
    );
}

/// Bring the tray's backend summary up to date once the backend had time to start.
///
/// Later the pointer over the tray icon does it: a look at every process of the computer
/// is too much for a line nobody reads. Linux does not tell of the pointer, so there it
/// goes on.
pub fn watch_tray_line(app: AppHandle) {
    thread::spawn(move || {
        thread::sleep(LINE_FIRST_DELAY);
        while !app.state::<Backend>().is_stopping() {
            refresh_tray_line(&app);
            if !cfg!(target_os = "linux") {
                break;
            }
            thread::sleep(LINE_REFRESH);
        }
    });
}

/// Phase, address, uptime, restarts and memory of the backend.
#[tauri::command]
pub fn get_backend_status(backend: State<Backend>) -> Value {
    let usage = backend.pid().and_then(stats::collect);
    describe(&backend, usage)
}

/// Restart the backend in the background; `false` when a restart is already running.
#[tauri::command]
pub fn restart_backend(app: AppHandle) -> bool {
    if app.state::<Backend>().is_relaunching() {
        return false;
    }
    thread::spawn(move || {
        let _ = backend::restart(&app);
    });
    true
}

/// Show the backend log in the file manager.
#[tauri::command]
pub fn open_logs(app: AppHandle) -> bool {
    let directory = backend::config_dir(&app);
    let log = directory.join("app.log");
    let target = if log.is_file() { log } else { directory };
    app.opener().reveal_item_in_dir(target).is_ok()
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn the_tray_line_shows_memory_only_while_the_backend_runs() {
        assert_eq!(
            status_line(Phase::Running, Some(612 * BYTES_PER_MB + 5)),
            "Backend: running - 612 MB"
        );
        assert_eq!(status_line(Phase::Running, None), "Backend: running");
        assert_eq!(
            status_line(Phase::Restarting, Some(5 * BYTES_PER_MB)),
            "Backend: restarting"
        );
        assert_eq!(status_line(Phase::Failed, None), "Backend: failed");
    }

    #[test]
    fn the_tray_line_templates_substitute_mb_and_phase() {
        assert_eq!(
            status_line_with(
                Phase::Running,
                Some(612 * BYTES_PER_MB),
                "后端：运行中 - {mb} MB",
                "后端：{phase}",
            ),
            "后端：运行中 - 612 MB"
        );
        assert_eq!(
            status_line_with(
                Phase::Restarting,
                Some(5 * BYTES_PER_MB),
                "后端：运行中 - {mb} MB",
                "后端：{phase}",
            ),
            "后端：restarting"
        );
        assert_eq!(
            status_line_with(
                Phase::Running,
                None,
                "后端：运行中 - {mb} MB",
                "后端：{phase}",
            ),
            "后端：running"
        );
    }

    #[test]
    fn a_backend_that_never_started_describes_itself_without_numbers() {
        let backend = Backend::default();
        let value = describe(&backend, None);
        assert_eq!(value["state"], "starting");
        assert_eq!(value["restarts"], 0);
        assert!(value["port"].is_null());
        assert!(value["pid"].is_null());
        assert!(value["memoryBytes"].is_null());

        let measured = describe(&backend, Some((2048, 3)));
        assert_eq!(measured["memoryBytes"], 2048);
        assert_eq!(measured["processes"], 3);
    }
}
