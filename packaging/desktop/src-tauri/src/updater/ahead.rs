//! A newer shell that is fetched while the app works and takes its place at the next start.
//!
//! The page asks for it where the user chose automatic updates. The package lies in the app's own
//! folder; its signature is checked when it arrives and again before it is installed.

use std::path::{Path, PathBuf};
use std::sync::atomic::{AtomicBool, Ordering};

use serde_json::{json, Value};
use sysinfo::{ProcessRefreshKind, ProcessesToUpdate, System, UpdateKind};
use tauri::utils::config::BundleType;
use tauri::{AppHandle, Manager, Runtime};
use tauri_plugin_updater::{Error, Update, Updater};

use crate::commands::Args;

const FOLDER: &str = "shell-update";
const PACKAGE: &str = "package";
/// The manifest the package came with; written last, so without it nothing lies ready.
const MANIFEST: &str = "manifest.json";
/// The version that was put in or refused the last time, and on the next line why it is not in.
const TRIED: &str = "tried";

/// One package and its manifest in a folder.
pub struct Shelf(PathBuf);

impl Shelf {
    pub fn at(folder: PathBuf) -> Shelf {
        Shelf(folder)
    }

    fn of<R: Runtime>(app: &AppHandle<R>) -> Option<Shelf> {
        let data = app.path().app_local_data_dir().ok()?;
        Some(Shelf::at(data.join(FOLDER)))
    }

    pub fn put(&self, manifest: &Value, package: &[u8]) -> std::io::Result<()> {
        self.clear();
        std::fs::create_dir_all(&self.0)?;
        std::fs::write(self.0.join(PACKAGE), package)?;
        std::fs::write(self.0.join(MANIFEST), manifest.to_string())
    }

    fn manifest(&self) -> Option<Value> {
        let text = std::fs::read_to_string(self.0.join(MANIFEST)).ok()?;
        serde_json::from_str(&text).ok()
    }

    /// The version that lies ready.
    pub fn version(&self) -> Option<String> {
        version_in(&self.manifest()?)
    }

    /// The version that is not tried again, and why it could not be put in, if that is known.
    pub fn tried(&self) -> Option<(String, String)> {
        let text = std::fs::read_to_string(self.0.join(TRIED)).ok()?;
        let (version, why) = text.split_once('\n').unwrap_or((&text, ""));
        Some((version.to_string(), why.to_string()))
    }

    fn note(&self, version: &str, why: &str) -> std::io::Result<()> {
        std::fs::create_dir_all(&self.0)?;
        std::fs::write(self.0.join(TRIED), format!("{version}\n{why}"))
    }

    /// Keep why the version that was tried last is not in.
    pub fn failed(&self, why: &str) {
        if let Some((version, _)) = self.tried() {
            let _ = self.note(&version, why);
        }
    }

    /// Take the package out for good: one that cannot be installed is not tried at every start.
    fn take(&self) -> Option<(Value, Vec<u8>)> {
        let manifest = self.manifest()?;
        let package = std::fs::read(self.0.join(PACKAGE)).ok();
        let noted = self.note(&version_in(&manifest).unwrap_or_default(), "");
        self.clear();
        noted.ok()?;
        Some((manifest, package?))
    }

    pub fn clear(&self) {
        let _ = std::fs::remove_file(self.0.join(MANIFEST));
        let _ = std::fs::remove_file(self.0.join(PACKAGE));
    }
}

fn version_in(manifest: &Value) -> Option<String> {
    let version = manifest.get("version")?.as_str()?;
    Some(version.trim_start_matches('v').to_string())
}

/// Whether this app may replace itself without the user: not where its package manager or, for the
/// machine-wide installer of Windows, an administrator is needed.
pub fn supported() -> bool {
    super::installs_in_place()
        && !crate::development::active()
        && !matches!(tauri::utils::platform::bundle_type(), Some(BundleType::Msi))
}

static HELD: AtomicBool = AtomicBool::new(false);
static FETCHING: AtomicBool = AtomicBool::new(false);

/// Put in what lies ready, before anything of this app runs. On Windows the installer goes on
/// alone and starts the app again; elsewhere the app starts again from here.
pub fn put_in(app: &AppHandle) {
    let Some(shelf) = Shelf::of(app).filter(|_| supported()) else {
        return;
    };
    if shelf.version().is_none() {
        return;
    }
    if crate::backend::works_elsewhere(app) {
        HELD.store(true, Ordering::SeqCst);
        return;
    }
    let Ok(updater) = super::for_app(app) else {
        return;
    };
    let put = taken(&shelf, &updater).and_then(|found| match found {
        Some((update, package)) => update.install(package).map(|()| true),
        None => Ok(false),
    });
    match put {
        Ok(true) => {
            tauri_plugin_single_instance::destroy(app);
            tauri::process::restart(&app.env());
        }
        Ok(false) => {}
        Err(error) => shelf.failed(&error.to_string()),
    }
}

/// The package that lies ready, if it still is an update. An error when it is not signed for the
/// version it names.
pub fn taken(
    shelf: &Shelf,
    updater: &Updater,
) -> tauri_plugin_updater::Result<Option<(Update, Vec<u8>)>> {
    let Some((manifest, package)) = shelf.take() else {
        return Ok(None);
    };
    let Some(update) = updater.restore_update(manifest)? else {
        return Ok(None);
    };
    update.verify(&package)?;
    Ok(Some((update, package)))
}

/// Whether the package itself is wrong, so that fetching it again is of no use.
fn is_refused(error: &Error) -> bool {
    matches!(
        error,
        Error::Minisign(_)
            | Error::Base64(_)
            | Error::SignatureUtf8(_)
            | Error::SignedVersionMismatch { .. }
            | Error::MissingSignedVersion
    )
}

/// Fetch what `updater` finds, unless it lies ready or was tried already.
pub async fn fetch(shelf: &Shelf, updater: &Updater) -> Result<Value, String> {
    let update = match updater.check().await {
        Ok(Some(update)) => update,
        Ok(None) => {
            shelf.clear();
            return Ok(json!({ "ready": false }));
        }
        Err(error) => return Err(error.to_string()),
    };
    let version = update.version.clone();
    if let Some((_, why)) = shelf.tried().filter(|(tried, _)| *tried == version) {
        return Ok(not_in(&version, &why));
    }
    if shelf.version().as_ref() != Some(&version) {
        let package = match update.download(|_, _| {}, || {}).await {
            Ok(package) => package,
            Err(error) if is_refused(&error) => {
                let why = error.to_string();
                shelf
                    .note(&version, &why)
                    .map_err(|error| error.to_string())?;
                return Ok(not_in(&version, &why));
            }
            Err(error) => return Err(error.to_string()),
        };
        shelf
            .put(&update.raw_json, &package)
            .map_err(|error| error.to_string())?;
    }
    Ok(json!({ "ready": true, "version": version }))
}

fn not_in(version: &str, why: &str) -> Value {
    let mut told = json!({ "ready": false, "tried": true, "version": version });
    if !why.is_empty() {
        told["error"] = json!(why);
    }
    told
}

/// Whether some process of `running` was started from a file in `folder`.
pub fn any_from(folder: &Path, running: impl Iterator<Item = PathBuf>) -> bool {
    let folder = folder.canonicalize().unwrap_or_else(|_| folder.into());
    running
        .map(|program| program.canonicalize().unwrap_or(program))
        .any(|program| program.starts_with(&folder))
}

/// The program of every process this user can see.
pub fn running_programs() -> Vec<PathBuf> {
    let Ok(mut system) = System::new() else {
        return Vec::new();
    };
    system.refresh_processes_specifics(
        ProcessesToUpdate::All,
        true,
        ProcessRefreshKind::nothing().with_exe(UpdateKind::Always),
    );
    system
        .processes()
        .values()
        .filter_map(|process| process.exe().map(Path::to_path_buf))
        .collect()
}

/// Have the newest shell ready for the next start (`true`), or nothing (`false`):
/// `{ ready, version?, tried?, held?, error? }`. `tried`: it was put in or refused, and this app is
/// still the older one; `error` says why, if that is known. `held`: something else of KT ran at
/// this start, so it was not put in.
#[tauri::command]
pub async fn keep_shell_update(app: AppHandle, args: Args) -> Value {
    let wanted = args
        .as_ref()
        .and_then(|values| values.first())
        .and_then(Value::as_bool)
        .unwrap_or(false);
    let Some(shelf) = Shelf::of(&app) else {
        return json!({ "ready": false, "error": "no folder for the app's data" });
    };
    if !wanted {
        shelf.clear();
        return json!({ "ready": false });
    }
    if !supported() {
        return json!({ "ready": false, "error": "this app is not updated without its user" });
    }
    if FETCHING.swap(true, Ordering::SeqCst) {
        return json!({ "ready": false, "fetching": true });
    }
    let kept = match super::for_app(&app) {
        Ok(updater) => fetch(&shelf, &updater).await,
        Err(error) => Err(error.to_string()),
    };
    FETCHING.store(false, Ordering::SeqCst);
    let mut told = kept.unwrap_or_else(|error| json!({ "ready": false, "error": error }));
    told["held"] = json!(HELD.load(Ordering::SeqCst));
    told
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_program_that_runs_from_a_folder_is_found() {
        let own = std::env::current_exe().unwrap();
        let folder = own.parent().unwrap();
        assert!(any_from(folder, running_programs().into_iter()));
        let beside = folder.join("nothing-runs-here");
        assert!(!any_from(&beside, running_programs().into_iter()));
    }
}
