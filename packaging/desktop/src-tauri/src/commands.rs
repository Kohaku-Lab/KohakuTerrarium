//! Native operations the app page may call.
//!
//! Names and argument shapes mirror the pywebview shell so the frontend's host
//! bridge treats both alike: every command takes its arguments as one `args` array.

use std::ffi::OsStr;
use std::path::{Component, Path, PathBuf};
use std::sync::Mutex;

use serde_json::{json, Value};
use tauri::{AppHandle, Manager, State, Theme, UserAttentionType, WebviewWindow};
use tauri_plugin_autostart::ManagerExt as AutostartExt;
use tauri_plugin_notification::NotificationExt;

use crate::backend::Backend;
use crate::navigation::is_openable;
use crate::os::image;

pub const PROTOCOL: u32 = 1;

/// Folder the agent's `sandbox:/mnt/data/...` links name; drive-relative on Windows.
const SANDBOX_ROOT: &str = "/mnt/data";

/// Extensions (lowercase) of sandbox files the system's default app may open.
const VIEWABLE_EXTENSIONS: &[&str] = &[
    "html", "htm", "pdf", "png", "jpg", "jpeg", "gif", "webp", "svg", "txt", "md", "csv", "json",
];

/// The last deep link received before the page asked for it.
#[derive(Default)]
pub struct DeepLinks(pub Mutex<Option<String>>);

pub type Args = Option<Vec<Value>>;

pub fn string_arg(args: &Args, index: usize) -> Option<&str> {
    args.as_ref()?.get(index)?.as_str()
}

pub fn number_arg(args: &Args, index: usize) -> Option<f64> {
    args.as_ref()?.get(index)?.as_f64()
}

fn bool_arg(args: &Args, index: usize) -> Option<bool> {
    args.as_ref()?.get(index)?.as_bool()
}

pub fn capabilities() -> Value {
    json!({
        "surface": "desktop",
        "protocol": PROTOCOL,
        "shell": "tauri",
        "platform": std::env::consts::OS,
        "nativeAttention": true,
        "openExternal": true,
        "notifications": true,
        "notificationActions": cfg!(windows),
        "autostart": !crate::development::active(),
        "sourceDevelopment": crate::development::active(),
        "deepLink": true,
        "overlayWindows": true,
        "overlayPointer": crate::overlay::pointer_supported(),
        "overlayPresentation": 1,
        "overlayResize": true,
        "overlayPlacementV1": true,
        "overlayPlacementNative": true,
        "desktopContextFocus": true,
        "mainNavigation": true,
        "closeToTray": true,
        "trayBadge": true,
        "fileDrop": true,
        "summonShortcut": crate::summon::supported(),
        "openFiles": true,
        "popoutWindows": true,
        "nativeDialogs": true,
        "fileDragOut": true,
        "taskbarProgress": true,
        "trayMenu": true,
        "backendControl": true,
        "runtimeRepair": !crate::development::active(),
        "shellUpdateInstall": crate::updater::installs_in_place() && !crate::development::active(),
        "shellUpdateAhead": crate::updater::ahead::supported(),
        "diagnostics": true,
        "keepAwake": true,
        "contextMenus": crate::context_menu::supported(),
        "windowChrome": cfg!(windows),
        "recentSessions": cfg!(windows),
        "explorerVerbs": cfg!(windows) && !crate::development::active(),
    })
}

#[tauri::command]
pub fn get_desktop_capabilities() -> Value {
    capabilities()
}

#[tauri::command]
pub fn request_desktop_attention(window: WebviewWindow) -> bool {
    window
        .request_user_attention(Some(UserAttentionType::Informational))
        .is_ok()
}

#[tauri::command]
pub fn open_external(app: AppHandle, args: Args) -> bool {
    match string_arg(&args, 0) {
        Some(url) if is_openable(url) => image::open(&app, url),
        _ => false,
    }
}

/// The file `relative` names under `root`, if it is an existing regular file with a
/// viewable extension that stays inside `root` once links are resolved.
fn sandbox_file(root: &Path, relative: &str) -> Option<PathBuf> {
    let relative = Path::new(relative);
    if relative.as_os_str().is_empty()
        || !relative
            .components()
            .all(|part| matches!(part, Component::Normal(_)))
    {
        return None;
    }
    let base = root.canonicalize().ok()?;
    let target = root.join(relative).canonicalize().ok()?;
    let inside = target.strip_prefix(&base).ok()?;
    let viewable = target
        .extension()
        .and_then(OsStr::to_str)
        .is_some_and(|extension| {
            VIEWABLE_EXTENSIONS.contains(&extension.to_ascii_lowercase().as_str())
        });
    if !viewable || !target.is_file() {
        return None;
    }
    Some(std::path::absolute(root).ok()?.join(inside))
}

/// Open a file the agent wrote under `/mnt/data` with the system's default app.
#[tauri::command]
pub fn open_sandbox_file(app: AppHandle, args: Args) -> bool {
    string_arg(&args, 0)
        .and_then(|relative| sandbox_file(Path::new(SANDBOX_ROOT), relative))
        .is_some_and(|path| path.to_str().is_some_and(|path| image::open(&app, path)))
}

#[tauri::command]
pub fn show_notification(app: AppHandle, args: Args) -> bool {
    let (Some(title), Some(body)) = (string_arg(&args, 0), string_arg(&args, 1)) else {
        return false;
    };
    app.notification()
        .builder()
        .title(title)
        .body(body)
        .show()
        .is_ok()
}

#[tauri::command]
pub fn get_autostart(app: AppHandle) -> Option<bool> {
    if crate::development::active() {
        return None;
    }
    Some(app.autolaunch().is_enabled().unwrap_or(false))
}

#[tauri::command]
pub fn set_autostart(app: AppHandle, args: Args) -> bool {
    if crate::development::active() {
        return false;
    }
    let Some(enabled) = bool_arg(&args, 0) else {
        return false;
    };
    let manager = app.autolaunch();
    let changed = if enabled {
        manager.enable()
    } else {
        manager.disable()
    };
    changed.is_ok() && manager.is_enabled().unwrap_or(false) == enabled
}

#[tauri::command]
pub fn set_desktop_theme(window: WebviewWindow, args: Args) -> bool {
    let chosen = args.as_ref().and_then(|args| args.first()?.as_str());
    let theme = match chosen {
        Some("dark") => Some(Theme::Dark),
        Some("light") => Some(Theme::Light),
        Some("system") => None,
        _ => return false,
    };
    window.set_theme(theme).is_ok()
}

/// Whether a newer shell build is published for this platform; `failed` says why it could not be
/// installed a moment ago.
#[tauri::command]
pub async fn check_shell_update(app: AppHandle) -> Value {
    if crate::development::active() {
        return json!({"available": false, "error": "source development mode"});
    }
    let updater = match crate::updater::for_app(&app) {
        Ok(updater) => updater,
        Err(error) => return json!({ "available": false, "error": error.to_string() }),
    };
    match updater.check().await {
        Ok(Some(update)) => {
            let tried = NOT_INSTALLED.lock().unwrap().clone();
            let why = tried.filter(|(version, _)| *version == update.version);
            json!({
                "available": true,
                "version": update.version,
                "current": update.current_version,
                "failed": why.map(|(_, why)| why),
            })
        }
        Ok(None) => json!({ "available": false }),
        Err(error) if crate::updater::not_for_this_system_yet(&error) => {
            json!({ "available": false })
        }
        Err(error) => json!({ "available": false, "error": error.to_string() }),
    }
}

/// The version whose installer failed while this process runs, and why.
static NOT_INSTALLED: Mutex<Option<(String, String)>> = Mutex::new(None);

/// Download `update`, stop the backend, then install it and restart.
///
/// The backend runs from the install directory, so it must have exited before the
/// installer replaces files it holds open. On Windows the installer takes over the
/// restart and this process exits during `install`. The backend comes back when that fails.
pub async fn apply_update(
    app: &AppHandle,
    update: &tauri_plugin_updater::Update,
) -> Result<std::convert::Infallible, String> {
    if crate::development::active() {
        return Err("shell updates are unavailable in source mode".into());
    }
    if !crate::updater::installs_in_place() {
        return Err("this install is updated by its package manager or a new download".into());
    }
    let bytes = update
        .download(|_, _| {}, || {})
        .await
        .map_err(|error| error.to_string())?;
    app.state::<Backend>().stop();
    if let Err(error) = update.install(bytes) {
        // The page is loaded anew with the backend, so the reason is kept for it.
        let why = error.to_string();
        *NOT_INSTALLED.lock().unwrap() = Some((update.version.clone(), why.clone()));
        crate::backend::start_again(app);
        return Err(why);
    }
    crate::leave::restart(app)
}

/// Download and install the newer shell build, then restart into it. It only answers when that did
/// not work: `{ error }`, the reason.
#[tauri::command]
pub async fn install_shell_update(app: AppHandle) -> Value {
    let found = match crate::updater::for_app(&app) {
        Ok(updater) => updater.check().await,
        Err(error) => Err(error),
    };
    let why = match found {
        Ok(Some(update)) => match apply_update(&app, &update).await {
            Ok(never) => match never {},
            Err(why) => why,
        },
        Ok(None) => "no newer version is published for this system".into(),
        Err(error) => error.to_string(),
    };
    json!({ "error": why })
}

/// Lets the headless self-check confirm the app page can call native commands.
#[tauri::command]
pub fn smoke_ack(backend: State<Backend>) -> bool {
    backend.confirm_ipc();
    true
}

#[tauri::command]
pub fn take_deep_link(links: State<DeepLinks>) -> Option<String> {
    links.0.lock().unwrap().take()
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn capabilities_declare_the_protocol_the_frontend_expects() {
        let value = capabilities();
        assert_eq!(value["surface"], "desktop");
        assert_eq!(value["protocol"], 1);
        assert_eq!(value["shell"], "tauri");
        assert_eq!(value["nativeAttention"], true);
    }

    #[test]
    fn arguments_are_read_by_position_and_type() {
        let args: Args = Some(vec![json!("title"), json!(true), json!(3)]);
        assert_eq!(string_arg(&args, 0), Some("title"));
        assert_eq!(string_arg(&args, 1), None);
        assert_eq!(bool_arg(&args, 1), Some(true));
        assert_eq!(bool_arg(&args, 2), None);
        assert_eq!(string_arg(&args, 9), None);
        assert_eq!(string_arg(&None, 0), None);
    }

    #[test]
    fn sandbox_links_resolve_only_to_viewable_files_inside_the_root() {
        let dir = std::env::temp_dir().join(format!("kt-sandbox-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&dir);
        let root = dir.join("data");
        std::fs::create_dir_all(root.join("sub").join("folder.html")).unwrap();
        for name in ["review.html", "sub/Chart.PNG", "run.exe", "script.sh"] {
            std::fs::write(root.join(name), "x").unwrap();
        }
        let outside = dir.join("secret.html");
        std::fs::write(&outside, "x").unwrap();
        let base = std::path::absolute(&root).unwrap();

        assert_eq!(
            sandbox_file(&root, "review.html"),
            Some(base.join("review.html"))
        );
        assert_eq!(
            sandbox_file(&root, "sub/Chart.PNG"),
            Some(base.join("sub").join("Chart.PNG"))
        );
        for rejected in [
            "",
            "../secret.html",
            "sub/../review.html",
            "./review.html",
            outside.to_str().unwrap(),
            "run.exe",
            "script.sh",
            "missing.html",
            "sub/folder.html",
        ] {
            assert_eq!(sandbox_file(&root, rejected), None, "{rejected}");
        }
        #[cfg(unix)]
        {
            std::os::unix::fs::symlink(&outside, root.join("escape.html")).unwrap();
            std::os::unix::fs::symlink(root.join("run.exe"), root.join("disguised.html")).unwrap();
            assert_eq!(sandbox_file(&root, "escape.html"), None);
            assert_eq!(sandbox_file(&root, "disguised.html"), None);
        }
        let _ = std::fs::remove_dir_all(&dir);
    }
}
