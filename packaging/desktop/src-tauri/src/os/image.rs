//! Running from an AppImage: a mounted file whose contents are gone when the app ends.
//!
//! Its start script points library, Python, GTK and program paths into the image. Those
//! are for the shell alone: what the shell starts gets the paths of the computer, and
//! Python from a copy in the data folder, which terminal commands, starts at login and
//! servers can use without the image.

use std::io;
use std::path::{Path, PathBuf};
use std::process::{Command, Stdio};

use tauri::AppHandle;
use tauri_plugin_opener::OpenerExt;

use crate::backend::Layout;

/// Set by the image or its start script for the program inside, whatever their values.
const OF_THE_IMAGE: [&str; 5] = ["APPDIR", "APPIMAGE", "ARGV0", "OWD", "GTK_THEME"];
/// Beside the copied Python: which image it is from.
const STAMP: &str = "image.txt";

/// The folder the image is mounted at, as given and without links, when this program runs
/// from one.
fn mounted() -> Option<[PathBuf; 2]> {
    let given = PathBuf::from(std::env::var_os("APPDIR").filter(|name| !name.is_empty())?);
    let real = given.canonicalize().ok()?;
    let program = std::env::current_exe().ok()?.canonicalize().ok()?;
    program.starts_with(&real).then_some([given, real])
}

/// The file to start this app with: the image, or the program itself.
pub fn program() -> io::Result<PathBuf> {
    match std::env::var_os("APPIMAGE") {
        Some(file) if mounted().is_some() => Ok(file.into()),
        _ => std::env::current_exe(),
    }
}

/// The folder the user started the app in; the start script of an image leaves it.
pub fn started_in() -> PathBuf {
    match std::env::var_os("OWD") {
        Some(folder) if mounted().is_some() => folder.into(),
        _ => std::env::current_dir().unwrap_or_else(|_| PathBuf::from(".")),
    }
}

/// What to change in `variables` for a program outside the image: a new value, or none
/// for a variable to leave out.
fn changes(
    variables: impl Iterator<Item = (String, String)>,
    folders: &[PathBuf],
) -> Vec<(String, Option<String>)> {
    variables
        .filter_map(|(name, value)| {
            if OF_THE_IMAGE.contains(&name.as_str()) {
                return Some((name, None));
            }
            let inside = |entry: &str| {
                folders
                    .iter()
                    .any(|folder| Path::new(entry).starts_with(folder))
            };
            if !value.split(':').any(inside) {
                return None;
            }
            let kept: Vec<&str> = value
                .split(':')
                .filter(|entry| !entry.is_empty() && !inside(entry))
                .collect();
            Some((name, (!kept.is_empty()).then(|| kept.join(":"))))
        })
        .collect()
}

/// Give `command` the environment of the computer instead of the one of the image.
pub fn leave(command: &mut Command) {
    let Some(folders) = mounted() else {
        return;
    };
    let variables = std::env::vars_os()
        .filter_map(|(name, value)| Some((name.into_string().ok()?, value.into_string().ok()?)));
    for (name, value) in changes(variables, &folders) {
        match value {
            Some(value) => command.env(name, value),
            None => command.env_remove(name),
        };
    }
}

/// Open a file, folder or address with the program the user has for it.
pub fn open(app: &AppHandle, target: &str) -> bool {
    if mounted().is_none() {
        return app.opener().open_url(target, None::<&str>).is_ok();
    }
    open::commands(target).into_iter().any(|mut command| {
        leave(&mut command);
        let started = command
            .stdin(Stdio::null())
            .stdout(Stdio::null())
            .stderr(Stdio::null())
            .spawn();
        started
            .map(|mut child| std::thread::spawn(move || child.wait()))
            .is_ok()
    })
}

/// `layout` with Python and the launcher where they stay when the app ends.
pub fn keep_python(layout: Layout, data: &Path, version: &str) -> io::Result<Layout> {
    if mounted().is_none() {
        return Ok(layout);
    }
    let image = std::fs::metadata(program()?)?;
    let changed = image
        .modified()?
        .duration_since(std::time::UNIX_EPOCH)
        .unwrap_or_default();
    let stamp = format!("{version} {} {}", image.len(), changed.as_secs());
    copied(layout, &data.join("runtime").join("image"), &stamp)
}

/// Python and the launcher of `layout` in `folder`, copied unless `stamp` lies there.
fn copied(layout: Layout, folder: &Path, stamp: &str) -> io::Result<Layout> {
    let kept = Layout {
        bundled_release: layout.bundled_release.clone(),
        ..Layout::from_root(folder)
    };
    let current = std::fs::read_to_string(folder.join(STAMP)).is_ok_and(|text| text == stamp);
    if current && kept.python.is_file() {
        return Ok(kept);
    }
    let fresh = folder.with_extension("new");
    let before = folder.with_extension("old");
    for left in [&fresh, &before] {
        if left.exists() {
            std::fs::remove_dir_all(left)?;
        }
    }
    let shipped = layout.bootstrap.parent().unwrap_or(Path::new("."));
    for name in ["python", "bootstrap"] {
        copy_tree(&shipped.join(name), &fresh.join(name))?;
    }
    std::fs::write(fresh.join(STAMP), stamp)?;
    if folder.exists() {
        std::fs::rename(folder, &before)?;
    }
    std::fs::rename(&fresh, folder)?;
    let _ = std::fs::remove_dir_all(&before);
    Ok(kept)
}

fn copy_tree(from: &Path, to: &Path) -> io::Result<()> {
    std::fs::create_dir_all(to)?;
    for entry in std::fs::read_dir(from)? {
        let entry = entry?;
        let target = to.join(entry.file_name());
        // follows a link, as the installers do
        if std::fs::metadata(entry.path())?.is_dir() {
            copy_tree(&entry.path(), &target)?;
        } else {
            std::fs::copy(entry.path(), target)?;
        }
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    const IMAGE: &str = "/tmp/.mount_KohakuAbC";

    fn changed(name: &str, value: &str) -> Option<Option<String>> {
        let given = [(name.to_string(), value.to_string())];
        let mut found = changes(given.into_iter(), &[IMAGE.into()]);
        assert!(found.len() < 2);
        found.pop().map(|(_, value)| value)
    }

    #[test]
    fn a_program_outside_gets_no_path_of_the_image() {
        let home = format!("{IMAGE}/usr/");
        assert_eq!(changed("PYTHONHOME", &home), Some(None));
        let path = format!("{IMAGE}/usr/bin/:{IMAGE}/bin/:/usr/local/bin:/usr/bin");
        assert_eq!(
            changed("PATH", &path),
            Some(Some("/usr/local/bin:/usr/bin".into()))
        );
        let libraries = format!("{IMAGE}/usr/lib/:{IMAGE}/usr/lib/x86_64-linux-gnu/:");
        assert_eq!(changed("LD_LIBRARY_PATH", &libraries), Some(None));
        assert_eq!(changed("GTK_THEME", "Adwaita:light"), Some(None));
    }

    #[test]
    fn what_the_user_set_stays() {
        assert_eq!(changed("PYTHONPATH", "/home/mia/lib::/opt/lib"), None);
        assert_eq!(changed("NOTE", "/tmp/.mount_KohakuAbCd/usr"), None);
        assert_eq!(changed("LANG", "C.UTF-8"), None);
    }

    #[test]
    fn python_is_copied_once_for_each_image() {
        let root = std::env::temp_dir().join(format!("kt-image-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&root);
        let shipped = Layout::from_root(&root.join("mount"));
        std::fs::create_dir_all(shipped.python.parent().unwrap()).unwrap();
        std::fs::create_dir_all(&shipped.bootstrap).unwrap();
        std::fs::write(&shipped.python, "one").unwrap();
        let folder = root.join("data").join("image");
        let copy = |stamp: &str| {
            let layout = Layout::from_root(&root.join("mount"));
            copied(layout, &folder, stamp).unwrap()
        };

        let kept = copy("3.0.0");
        assert!(kept.python.starts_with(&folder) && kept.bootstrap.is_dir());
        assert_eq!(kept.bundled_release, shipped.bundled_release);
        std::fs::write(&shipped.python, "two").unwrap();
        let content = |layout: &Layout| std::fs::read_to_string(&layout.python).unwrap();
        assert_eq!(content(&copy("3.0.0")), "one");
        assert_eq!(content(&copy("3.0.1")), "two");
        std::fs::remove_dir_all(&root).unwrap();
    }
}
