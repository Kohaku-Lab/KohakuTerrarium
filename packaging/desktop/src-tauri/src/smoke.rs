//! Headless self-check used by installer tests.
//!
//! With `KT_DESKTOP_SMOKE_OUT` set the window stays hidden. Once the backend is
//! ready and the window has loaded it, the shell writes a JSON report to that
//! path and exits, so CI can verify an installed app without a display session.

use std::io::{Read, Write};
use std::net::TcpStream;
use std::path::PathBuf;
use std::thread;
use std::time::{Duration, Instant};

use serde_json::{json, Value};
use tauri::{AppHandle, Manager, Url};
use tauri_plugin_updater::UpdaterExt;

use crate::attention::{self, Counts};
use crate::backend::Backend;
use crate::leave;
use crate::navigation::SHELL_PAGE;
use crate::tray::{self, TrayState};

const PAGE_TIMEOUT: Duration = Duration::from_secs(120);
const IPC_TIMEOUT: Duration = Duration::from_secs(90);
/// How long Back may take to show that it leads somewhere.
const BACK_SHOWS: Duration = Duration::from_secs(3);

/// Confirms a mounted application and authenticated request inside the WebView.
const ACK_SCRIPT: &str = include_str!("smoke-ack.js");

pub fn output_path() -> Option<PathBuf> {
    std::env::var_os("KT_DESKTOP_SMOKE_OUT").map(PathBuf::from)
}

/// First status code of `GET path` on the loopback port, without credentials.
pub fn http_status(port: u16, path: &str) -> Option<u16> {
    let mut stream = TcpStream::connect(("127.0.0.1", port)).ok()?;
    stream
        .set_read_timeout(Some(Duration::from_secs(10)))
        .ok()?;
    let request =
        format!("GET {path} HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nConnection: close\r\n\r\n");
    stream.write_all(request.as_bytes()).ok()?;
    let mut head = String::new();
    stream.take(256).read_to_string(&mut head).ok()?;
    head.split_whitespace().nth(1)?.parse().ok()
}

/// What `KT_DESKTOP_SMOKE_UPDATE` asks of the update feed.
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum UpdateProbe {
    /// Download the advertised build, which verifies its signature.
    Download,
    /// Install it and restart into it; being current already is a pass.
    Install,
}

pub fn update_probe_requested() -> Option<UpdateProbe> {
    match std::env::var("KT_DESKTOP_SMOKE_UPDATE").ok()?.as_str() {
        "install" => Some(UpdateProbe::Install),
        _ => Some(UpdateProbe::Download),
    }
}

/// Run the probe. `before_install` receives a report to persist before the app
/// is replaced and restarts.
fn update_probe(app: &AppHandle, probe: UpdateProbe, before_install: impl FnOnce(&Value)) -> Value {
    tauri::async_runtime::block_on(async {
        let updater = match app.updater() {
            Ok(updater) => updater,
            Err(error) => return json!({ "available": false, "error": error.to_string() }),
        };
        let update = match updater.check().await {
            Ok(Some(update)) => update,
            Ok(None) => {
                return json!({
                    "available": false,
                    "upToDate": probe == UpdateProbe::Install,
                })
            }
            Err(error) => return json!({ "available": false, "error": error.to_string() }),
        };
        if probe == UpdateProbe::Install {
            before_install(&json!({
                "available": true,
                "version": update.version,
                "installing": true,
            }));
            return match crate::commands::apply_update(app, &update).await {
                Ok(never) => match never {},
                Err(error) => json!({
                    "available": true,
                    "version": update.version,
                    "installed": false,
                    "error": error,
                }),
            };
        }
        match update.download(|_, _| {}, || {}).await {
            Ok(bytes) => json!({
                "available": true,
                "version": update.version,
                "downloadVerified": true,
                "bytes": bytes.len(),
            }),
            Err(error) => json!({
                "available": true,
                "version": update.version,
                "downloadVerified": false,
                "error": error.to_string(),
            }),
        }
    })
}

/// Open an overlay window and wait for its page to load and call a native command.
fn overlay_probe(app: &AppHandle) -> Value {
    let spec = json!({
        "label": "overlay-smoke",
        "key": "smoke",
        "width": 200,
        "height": 120,
    });
    let opened = crate::overlay::open(app, &spec);
    let backend = app.state::<Backend>();
    let deadline = Instant::now() + IPC_TIMEOUT;
    while opened && !backend.overlay_ipc_confirmed() && Instant::now() < deadline {
        thread::sleep(Duration::from_millis(100));
    }
    json!({
        "opened": opened,
        "pageLoaded": backend.overlay_page_loaded(),
        "ipc": backend.overlay_ipc_confirmed(),
    })
}

pub fn overlay_probe_requested() -> bool {
    std::env::var_os("KT_DESKTOP_SMOKE_OVERLAY").is_some()
}

pub fn menu_probe_requested() -> bool {
    std::env::var_os("KT_DESKTOP_SMOKE_MENU").is_some()
}

/// Build the application menu and count its top-level menus.
fn menu_probe(app: &AppHandle) -> Value {
    match crate::menu::build(app) {
        Ok(menu) => json!({
            "built": true,
            "topLevel": menu.items().map_or(0, |items| items.len()),
            "expected": crate::menu::TOP_LEVEL_MENUS,
        }),
        Err(error) => json!({ "built": false, "error": error.to_string() }),
    }
}

pub fn popout_probe_requested() -> bool {
    std::env::var_os("KT_DESKTOP_SMOKE_POPOUT").is_some()
}

/// Open a session window and wait for its page to load and call a native command.
fn popout_probe(app: &AppHandle) -> Value {
    let spec = json!({ "label": "popout-smoke", "scope": "smoke", "title": "smoke" });
    let opened = crate::popout::open(app, &spec);
    let backend = app.state::<Backend>();
    let deadline = Instant::now() + IPC_TIMEOUT;
    while opened && !backend.popout_ipc_confirmed() && Instant::now() < deadline {
        thread::sleep(Duration::from_millis(100));
    }
    json!({
        "opened": opened,
        "pageLoaded": backend.popout_page_loaded(),
        "ipc": backend.popout_ipc_confirmed(),
    })
}

pub fn chrome_probe_requested() -> bool {
    std::env::var_os("KT_DESKTOP_SMOKE_CHROME").is_some()
}

pub fn repair_probe_requested() -> bool {
    std::env::var_os("KT_DESKTOP_SMOKE_REPAIR").is_some()
}

/// Version and install time of the active release, from the pointer file the launcher keeps.
fn active_pointer(app: &AppHandle) -> Option<(String, String)> {
    let text = std::fs::read_to_string(
        crate::backend::config_dir(app)
            .join("runtime")
            .join("active"),
    )
    .ok()?;
    let pointer: Value = serde_json::from_str(&text).ok()?;
    let field = |key: &str| pointer.get(key).and_then(Value::as_str).map(str::to_string);
    Some((field("version")?, field("installed_at")?))
}

/// Reinstall the shipped release and check the backend comes back on a freshly written pointer.
fn repair_probe(app: &AppHandle) -> Value {
    let backend = app.state::<Backend>();
    let before = active_pointer(app);
    let pid = backend.pid();
    let repaired = crate::backend::repair(app);
    let after = active_pointer(app);
    json!({
        "repaired": repaired.is_ok(),
        "error": repaired.err(),
        "pointerRewritten": before.is_some() && after.is_some() && before != after,
        "sameVersion": before.as_ref().map(|p| &p.0) == after.as_ref().map(|p| &p.0),
        "pidChanged": pid.is_some() && backend.pid() != pid,
        "healthStatus": backend.port().and_then(|port| http_status(port, "/healthz")),
        "state": backend.phase().name(),
    })
}

/// Whether a repair probe shows a reinstalled release and a healthy new backend.
fn repair_probe_ok(probe: &Value) -> bool {
    ["repaired", "pointerRewritten", "sameVersion", "pidChanged"]
        .iter()
        .all(|key| probe[*key] == true)
        && probe["healthStatus"] == 200
        && probe["state"] == "running"
}

pub fn diagnostics_probe_requested() -> bool {
    std::env::var_os("KT_DESKTOP_SMOKE_DIAGNOSTICS").is_some()
}

/// Whether a diagnostics probe built a bundle that holds the planted log and none of its secrets.
fn diagnostics_probe_ok(probe: &Value) -> bool {
    ["planted", "written", "hasInfo", "hasLog"]
        .iter()
        .all(|key| probe[*key] == true)
        && probe["leaked"] == false
}

pub fn backend_probe_requested() -> bool {
    std::env::var_os("KT_DESKTOP_SMOKE_BACKEND").is_some()
}

/// Measure the backend, restart it, and check the new one answers with the same token.
fn backend_probe(app: &AppHandle) -> Value {
    let backend = app.state::<Backend>();
    let pid = backend.pid();
    let token = backend.token();
    let usage = pid.and_then(crate::runtime::stats::collect);
    let loads_before = backend.main_loads();
    let restarted = crate::backend::restart(app);
    let deadline = Instant::now() + PAGE_TIMEOUT;
    while restarted.is_ok() && backend.main_loads() == loads_before && Instant::now() < deadline {
        thread::sleep(Duration::from_millis(100));
    }
    let reloaded = restarted.is_ok() && backend.main_loads() > loads_before;
    if reloaded {
        backend.reset_ipc();
        wait_for_ipc(app);
    }
    json!({
        "memoryMeasured": usage.is_some_and(|(bytes, _)| bytes > 0),
        "restarted": restarted.is_ok(),
        "error": restarted.err(),
        "pidChanged": pid.is_some() && backend.pid() != pid,
        "sameToken": token.is_some() && backend.token() == token,
        "authenticatedPageReloaded": reloaded && backend.ipc_confirmed(),
        "healthStatus": backend.port().and_then(|port| http_status(port, "/healthz")),
        "restarts": backend.restarts(),
        "state": backend.phase().name(),
    })
}

/// Whether a backend probe result shows a measured, fully restarted backend.
fn backend_probe_ok(probe: &Value) -> bool {
    [
        "memoryMeasured",
        "restarted",
        "pidChanged",
        "sameToken",
        "authenticatedPageReloaded",
    ]
    .iter()
    .all(|key| probe[*key] == true)
        && probe["healthStatus"] == 200
        && probe["restarts"] == 1
        && probe["state"] == "running"
}

pub fn history_probe_requested() -> bool {
    std::env::var_os("KT_DESKTOP_SMOKE_HISTORY").is_some()
}

/// Go back from the first page of KT, then show the page of the shell although KT runs.
fn history_probe(app: &AppHandle) -> Value {
    let Some(window) = app.get_webview_window("main") else {
        return Value::Null;
    };
    let backend = app.state::<Backend>();
    let shell_loads = backend.shell_loads();
    let _ = window.eval("history.back()");
    thread::sleep(BACK_SHOWS);
    let stays = backend.shell_loads() == shell_loads;
    let loads_before = backend.main_loads();
    let _ = Url::parse(SHELL_PAGE).map(|shell| window.navigate(shell));
    let deadline = Instant::now() + IPC_TIMEOUT;
    while backend.main_loads() == loads_before && Instant::now() < deadline {
        thread::sleep(Duration::from_millis(100));
    }
    json!({
        "backStaysInTheApp": stays,
        "shellPageGoesOn": backend.main_loads() > loads_before,
    })
}

/// Whether Back leads to no page of the shell, and such a page leads to the app.
fn history_probe_ok(probe: &Value) -> bool {
    probe["backStaysInTheApp"] == true && probe["shellPageGoesOn"] == true
}

pub fn summon_probe_requested() -> bool {
    std::env::var_os("KT_DESKTOP_SMOKE_SUMMON").is_some()
}

pub fn tray_probe_requested() -> bool {
    std::env::var_os("KT_DESKTOP_SMOKE_TRAY").is_some()
}

/// Show and clear the attention badge on the tray icon.
fn tray_probe(app: &AppHandle) -> Value {
    let installed = app.tray_by_id("main").is_some();
    let busy = Counts {
        held: true,
        waiting: 1,
        failed: 1,
        running: 2,
        finished: 2,
    };
    let shown = installed && attention::apply(app, &busy, None);
    let cleared = installed && attention::apply(app, &Counts::default(), None);
    let state = app.state::<TrayState>();
    let pair = |id: &str| (id.to_string(), id.to_uppercase());
    let menu_shown = installed && tray::set_sessions(app, &state, vec![pair("a")], vec![pair("b")]);
    let menu_cleared = installed && tray::set_sessions(app, &state, vec![], vec![]);
    json!({
        "installed": installed,
        "badgeShown": shown,
        "badgeCleared": cleared,
        "menuShown": menu_shown,
        "menuCleared": menu_cleared,
    })
}

/// Results of the optional probes a self-check was asked to run.
#[derive(Clone, Default)]
pub struct Probes {
    pub update: Option<Value>,
    pub overlay: Option<Value>,
    pub tray: Option<Value>,
    pub summon: Option<Value>,
    pub popout: Option<Value>,
    pub menu: Option<Value>,
    pub backend: Option<Value>,
    pub diagnostics: Option<Value>,
    pub repair: Option<Value>,
    pub chrome: Option<Value>,
    pub history: Option<Value>,
}

pub fn report(version: &str, port: u16, page_loaded: bool, ipc: bool, probes: Probes) -> Value {
    let update_ok = probes
        .update
        .as_ref()
        .is_none_or(|probe| probe["downloadVerified"] == true || probe["upToDate"] == true);
    let overlay_ok = probes
        .overlay
        .as_ref()
        .is_none_or(|probe| probe["pageLoaded"] == true && probe["ipc"] == true);
    let tray_ok = probes.tray.as_ref().is_none_or(|probe| {
        ["badgeShown", "badgeCleared", "menuShown", "menuCleared"]
            .iter()
            .all(|key| probe[*key] == true)
    });
    let summon_ok = probes
        .summon
        .as_ref()
        .is_none_or(|probe| probe["registered"] == true && probe["released"] == true);
    let popout_ok = probes
        .popout
        .as_ref()
        .is_none_or(|probe| probe["pageLoaded"] == true && probe["ipc"] == true);
    let menu_ok = probes
        .menu
        .as_ref()
        .is_none_or(|probe| probe["built"] == true && probe["topLevel"] == probe["expected"]);
    let backend_ok = probes.backend.as_ref().is_none_or(backend_probe_ok);
    let diagnostics_ok = probes.diagnostics.as_ref().is_none_or(diagnostics_probe_ok);
    let repair_ok = probes.repair.as_ref().is_none_or(repair_probe_ok);
    let history_ok = probes.history.as_ref().is_none_or(history_probe_ok);
    json!({
        "ok": page_loaded && ipc && update_ok && overlay_ok && tray_ok && summon_ok && popout_ok
            && menu_ok && backend_ok && diagnostics_ok && repair_ok && history_ok,
        "windowChrome": probes.chrome,
        "windowHistory": probes.history,
        "backendRestart": probes.backend,
        "diagnostics": probes.diagnostics,
        "runtimeRepair": probes.repair,
        "menu": probes.menu,
        "popoutWindow": probes.popout,
        "shellUpdate": probes.update,
        "overlayWindow": probes.overlay,
        "tray": probes.tray,
        "summonShortcut": probes.summon,
        "port": port,
        "pageLoaded": page_loaded,
        "ipcFromAppPage": ipc,
        "unauthenticatedStatus": http_status(port, "/"),
        "healthStatus": http_status(port, "/healthz"),
        "shell": "tauri",
        "version": version,
    })
}

fn write_report(path: &PathBuf, value: &Value) {
    let _ = std::fs::write(
        path,
        serde_json::to_string_pretty(value).unwrap_or_default(),
    );
}

/// Wait for an authenticated acknowledgement from the current app document.
fn wait_for_ipc(app: &AppHandle) {
    let backend = app.state::<Backend>();
    let deadline = Instant::now() + IPC_TIMEOUT;
    while !backend.ipc_confirmed() && Instant::now() < deadline {
        if let Some(window) = app.get_webview_window("main") {
            let _ = window.eval(ACK_SCRIPT);
        }
        thread::sleep(Duration::from_millis(500));
    }
}

/// Report once the app page has loaded, then exit.
pub fn finish_when_loaded(app: AppHandle, port: u16, out: PathBuf) {
    thread::spawn(move || {
        let backend = app.state::<Backend>();
        let deadline = Instant::now() + PAGE_TIMEOUT;
        while !backend.page_loaded() && Instant::now() < deadline {
            thread::sleep(Duration::from_millis(100));
        }
        wait_for_ipc(&app);
        let version = app.package_info().version.to_string();
        let mut probes = Probes {
            overlay: overlay_probe_requested().then(|| overlay_probe(&app)),
            tray: tray_probe_requested().then(|| tray_probe(&app)),
            summon: summon_probe_requested().then(|| crate::summon::probe(&app)),
            popout: popout_probe_requested().then(|| popout_probe(&app)),
            menu: menu_probe_requested().then(|| menu_probe(&app)),
            backend: None,
            diagnostics: diagnostics_probe_requested()
                .then(|| crate::runtime::diagnostics::leak_probe(&app)),
            repair: None,
            chrome: chrome_probe_requested()
                .then(|| {
                    app.get_webview_window("main")
                        .map(|w| crate::chrome::probe(&w))
                })
                .flatten(),
            update: None,
            history: history_probe_requested().then(|| history_probe(&app)),
        };
        probes.backend = backend_probe_requested().then(|| backend_probe(&app));
        probes.repair = repair_probe_requested().then(|| repair_probe(&app));
        let port = backend.port().unwrap_or(port);
        probes.update = update_probe_requested().map(|probe| {
            update_probe(&app, probe, |interim| {
                let value = report(
                    &version,
                    port,
                    backend.page_loaded(),
                    backend.ipc_confirmed(),
                    Probes {
                        update: Some(interim.clone()),
                        ..probes.clone()
                    },
                );
                write_report(&out, &value);
            })
        });
        let value = report(
            &version,
            port,
            backend.page_loaded(),
            backend.ipc_confirmed(),
            probes,
        );
        write_report(&out, &value);
        leave::exit(&app, if value["ok"] == true { 0 } else { 1 });
    });
}

pub fn fail(app: &AppHandle, out: &PathBuf, message: &str) {
    write_report(out, &json!({ "ok": false, "error": message }));
    leave::exit(app, 1);
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::net::TcpListener;

    fn serve_once(status_line: &'static str) -> u16 {
        let listener = TcpListener::bind("127.0.0.1:0").unwrap();
        let port = listener.local_addr().unwrap().port();
        thread::spawn(move || {
            if let Ok((mut stream, _)) = listener.accept() {
                let mut buffer = [0u8; 512];
                let _ = stream.read(&mut buffer);
                let _ = stream
                    .write_all(format!("{status_line}\r\nContent-Length: 0\r\n\r\n").as_bytes());
            }
        });
        port
    }

    #[test]
    fn status_is_the_first_response_line_code() {
        assert_eq!(
            http_status(serve_once("HTTP/1.1 401 Unauthorized"), "/"),
            Some(401)
        );
        assert_eq!(
            http_status(serve_once("HTTP/1.1 200 OK"), "/healthz"),
            Some(200)
        );
    }

    #[test]
    fn an_unreachable_port_has_no_status() {
        let port = TcpListener::bind("127.0.0.1:0")
            .unwrap()
            .local_addr()
            .unwrap()
            .port();
        assert_eq!(http_status(port, "/"), None);
    }

    #[test]
    fn a_report_is_ok_only_when_the_page_loaded_and_could_call_native_commands() {
        let ok = |loaded, ipc, probes| {
            let port = serve_once("HTTP/1.1 401 Unauthorized");
            report("1.0.0", port, loaded, ipc, probes)["ok"] == true
        };
        for (loaded, ipc) in [(false, false), (true, false), (false, true)] {
            assert!(!ok(loaded, ipc, Probes::default()));
        }
        for (probe, expected) in [
            (json!({ "pageLoaded": true, "ipc": false }), false),
            (json!({ "pageLoaded": false, "ipc": true }), false),
            (json!({ "pageLoaded": true, "ipc": true }), true),
        ] {
            let probes = Probes {
                overlay: Some(probe),
                ..Probes::default()
            };
            assert_eq!(ok(true, true, probes), expected);
        }
        for (probe, expected) in [
            (json!({ "downloadVerified": false }), false),
            (json!({ "available": false }), false),
            (json!({ "downloadVerified": true }), true),
            (json!({ "available": false, "upToDate": true }), true),
        ] {
            let probes = Probes {
                update: Some(probe),
                ..Probes::default()
            };
            assert_eq!(ok(true, true, probes), expected);
        }
        for (probe, expected) in [
            (json!({ "built": false }), false),
            (
                json!({ "built": true, "topLevel": 5, "expected": 6 }),
                false,
            ),
            (json!({ "built": true, "topLevel": 6, "expected": 6 }), true),
        ] {
            let probes = Probes {
                menu: Some(probe),
                ..Probes::default()
            };
            assert_eq!(ok(true, true, probes), expected);
        }
        for (probe, expected) in [
            (json!({ "pageLoaded": true, "ipc": false }), false),
            (json!({ "pageLoaded": true, "ipc": true }), true),
        ] {
            let probes = Probes {
                popout: Some(probe),
                ..Probes::default()
            };
            assert_eq!(ok(true, true, probes), expected);
        }
        let repaired = json!({
            "repaired": true,
            "pointerRewritten": true,
            "sameVersion": true,
            "pidChanged": true,
            "healthStatus": 200,
            "state": "running",
        });
        for (key, value) in [
            ("repaired", json!(false)),
            ("pointerRewritten", json!(false)),
            ("sameVersion", json!(false)),
            ("pidChanged", json!(false)),
            ("healthStatus", Value::Null),
            ("state", json!("restarting")),
        ] {
            let mut broken = repaired.clone();
            broken[key] = value;
            let probes = Probes {
                repair: Some(broken),
                ..Probes::default()
            };
            assert!(!ok(true, true, probes), "{key}");
        }
        let probes = Probes {
            repair: Some(repaired),
            ..Probes::default()
        };
        assert!(ok(true, true, probes));
        let clean = json!({
            "planted": true,
            "written": true,
            "hasInfo": true,
            "hasLog": true,
            "leaked": false,
        });
        for (probe, expected) in [
            (clean.clone(), true),
            (
                {
                    let mut p = clean.clone();
                    p["leaked"] = json!(true);
                    p
                },
                false,
            ),
            (
                {
                    let mut p = clean.clone();
                    p["hasLog"] = json!(false);
                    p
                },
                false,
            ),
            (
                {
                    let mut p = clean.clone();
                    p["planted"] = json!(false);
                    p
                },
                false,
            ),
            (
                {
                    let mut p = clean.clone();
                    p["written"] = json!(false);
                    p
                },
                false,
            ),
        ] {
            let probes = Probes {
                diagnostics: Some(probe),
                ..Probes::default()
            };
            assert_eq!(ok(true, true, probes), expected);
        }
        let healthy = json!({
            "memoryMeasured": true,
            "restarted": true,
            "pidChanged": true,
            "sameToken": true,
            "authenticatedPageReloaded": true,
            "healthStatus": 200,
            "restarts": 1,
            "state": "running",
        });
        let broken = |key: &str, value: Value| {
            let mut probe = healthy.clone();
            probe[key] = value;
            probe
        };
        for (probe, expected) in [
            (healthy.clone(), true),
            (broken("pidChanged", json!(false)), false),
            (broken("sameToken", json!(false)), false),
            (broken("authenticatedPageReloaded", json!(false)), false),
            (broken("memoryMeasured", json!(false)), false),
            (broken("healthStatus", Value::Null), false),
            (broken("restarts", json!(2)), false),
            (broken("state", json!("failed")), false),
        ] {
            let probes = Probes {
                backend: Some(probe),
                ..Probes::default()
            };
            assert_eq!(ok(true, true, probes), expected);
        }
        for (probe, expected) in [
            (
                json!({ "backStaysInTheApp": false, "shellPageGoesOn": true }),
                false,
            ),
            (
                json!({ "backStaysInTheApp": true, "shellPageGoesOn": false }),
                false,
            ),
            (
                json!({ "backStaysInTheApp": true, "shellPageGoesOn": true }),
                true,
            ),
        ] {
            let probes = Probes {
                history: Some(probe),
                ..Probes::default()
            };
            assert_eq!(ok(true, true, probes), expected);
        }
        for (probe, expected) in [
            (json!({ "registered": false, "released": false }), false),
            (json!({ "registered": true, "released": false }), false),
            (json!({ "registered": true, "released": true }), true),
        ] {
            let probes = Probes {
                summon: Some(probe),
                ..Probes::default()
            };
            assert_eq!(ok(true, true, probes), expected);
        }
        for (probe, expected) in [
            (json!({ "installed": false }), false),
            (json!({ "badgeShown": true, "badgeCleared": false }), false),
            (
                json!({ "badgeShown": true, "badgeCleared": true, "menuShown": true }),
                false,
            ),
            (
                json!({
                    "badgeShown": true,
                    "badgeCleared": true,
                    "menuShown": true,
                    "menuCleared": true,
                }),
                true,
            ),
        ] {
            let probes = Probes {
                tray: Some(probe),
                ..Probes::default()
            };
            assert_eq!(ok(true, true, probes), expected);
        }
        let port = serve_once("HTTP/1.1 401 Unauthorized");
        let healthy = report("1.2.3", port, true, true, Probes::default());
        assert_eq!(healthy["ok"], true);
        assert_eq!(healthy["version"], "1.2.3");
        assert_eq!(healthy["ipcFromAppPage"], true);
        assert_eq!(healthy["unauthenticatedStatus"], 401);
    }
}
