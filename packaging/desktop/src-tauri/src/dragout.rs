//! Dragging files out of the app window onto the desktop or into another application.

use std::path::PathBuf;
#[cfg(target_os = "linux")]
use std::{cell::RefCell, rc::Rc};

#[cfg(target_os = "linux")]
use gtk::{gdk, gdk_pixbuf::Pixbuf, prelude::*};
use serde_json::Value;
use tauri::WebviewWindow;

use crate::commands::Args;

const MAX_FILES: usize = 50;
/// Shown under the pointer at its natural size (pixels on Windows/GTK, points on macOS), so it
/// must be icon-sized.
const PREVIEW_ICON: &[u8] = include_bytes!("../../../icons/hicolor/64x64.png");

/// The existing files named by a page-supplied list of absolute paths, at most 50; anything else
/// (relative paths, folders, missing files, non-text) is dropped.
pub fn files_of(spec: &Value) -> Vec<PathBuf> {
    spec.as_array()
        .into_iter()
        .flatten()
        .filter_map(Value::as_str)
        .map(PathBuf::from)
        .filter(|path| path.is_absolute() && path.is_file())
        .filter_map(|path| path.canonicalize().ok())
        .take(MAX_FILES)
        .collect()
}

/// Start a native drag of `[[path, ...]]` from the calling window; `false` when no file qualifies.
/// The drag runs on the main thread and finishes when the pointer is released.
#[tauri::command]
pub fn start_file_drag(window: WebviewWindow, args: Args) -> bool {
    let files = args
        .as_ref()
        .and_then(|values| values.first())
        .map(files_of)
        .unwrap_or_default();
    if files.is_empty() {
        return false;
    }
    let dragged = window.clone();
    window
        .run_on_main_thread(move || begin(&dragged, files))
        .is_ok()
}

/// `files` as the addresses a file manager takes.
#[cfg(target_os = "linux")]
fn addresses(files: &[PathBuf]) -> Vec<String> {
    files
        .iter()
        .filter_map(|file| url::Url::from_file_path(file).ok())
        .map(String::from)
        .collect()
}

/// The target asks for the files only after they were dropped on it, so the window
/// answers until GTK says that the drag has ended.
#[cfg(target_os = "linux")]
fn begin(window: &WebviewWindow, files: Vec<PathBuf>) {
    let Ok(source) = window.gtk_window() else {
        return;
    };
    let targets = gtk::TargetList::new(&[]);
    targets.add_uri_targets(0);
    let Some(drag) =
        source.drag_begin_with_coordinates(&targets, gdk::DragAction::COPY, 1, None, -1, -1)
    else {
        return;
    };
    if let Ok(icon) = Pixbuf::from_read(std::io::Cursor::new(PREVIEW_ICON)) {
        drag.drag_set_icon_pixbuf(&icon, 0, 0);
    }
    let addresses = addresses(&files);
    let answers = source.connect_drag_data_get(move |_, _, data, _, _| {
        let addresses: Vec<&str> = addresses.iter().map(String::as_str).collect();
        data.set_uris(&addresses);
    });
    let handlers = Rc::new(RefCell::new(vec![answers]));
    let ended = handlers.clone();
    let end = source.connect_drag_end(move |source, _| {
        for handler in ended.take() {
            source.disconnect(handler);
        }
    });
    handlers.borrow_mut().push(end);
}

#[cfg(not(target_os = "linux"))]
fn begin(window: &WebviewWindow, files: Vec<PathBuf>) {
    let _ = drag::start_drag(
        window,
        drag::DragItem::Files(files),
        drag::Image::Raw(PREVIEW_ICON.to_vec()),
        |_result, _position| {},
        drag::Options::default(),
    );
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;

    fn scratch(name: &str) -> PathBuf {
        let dir = std::env::temp_dir().join(format!("kt-dragout-{name}-{}", std::process::id()));
        std::fs::create_dir_all(&dir).unwrap();
        dir
    }

    #[test]
    fn only_existing_absolute_files_can_be_dragged() {
        let dir = scratch("files");
        let file = dir.join("note.txt");
        std::fs::write(&file, "x").unwrap();
        let spec = json!([
            file.to_string_lossy(),
            dir.to_string_lossy(),
            dir.join("missing.txt").to_string_lossy(),
            "relative/note.txt",
            "",
            7,
        ]);

        let files = files_of(&spec);

        assert_eq!(files.len(), 1);
        assert!(files[0].ends_with("note.txt"));
        assert!(files_of(&json!({})).is_empty());
        assert!(files_of(&Value::Null).is_empty());
        std::fs::remove_dir_all(dir).unwrap();
    }

    #[cfg(target_os = "linux")]
    #[test]
    fn a_dragged_file_has_an_escaped_address() {
        let files = [PathBuf::from("/tmp/a b#1 琥.txt")];
        assert_eq!(addresses(&files), ["file:///tmp/a%20b%231%20%E7%90%A5.txt"]);
    }

    #[test]
    fn a_drag_carries_no_more_than_fifty_files() {
        let dir = scratch("many");
        let paths: Vec<Value> = (0..MAX_FILES + 5)
            .map(|n| {
                let file = dir.join(format!("f{n}.txt"));
                std::fs::write(&file, "x").unwrap();
                json!(file.to_string_lossy())
            })
            .collect();

        assert_eq!(files_of(&Value::Array(paths)).len(), MAX_FILES);
        std::fs::remove_dir_all(dir).unwrap();
    }

    #[test]
    fn the_drag_preview_is_icon_sized() {
        // A PNG's IHDR chunk stores width and height as big-endian u32 at bytes 16..24.
        let side = |at: usize| u32::from_be_bytes(PREVIEW_ICON[at..at + 4].try_into().unwrap());
        assert_eq!(&PREVIEW_ICON[1..4], b"PNG");
        assert!(side(16) <= 128 && side(20) <= 128);
    }
}
