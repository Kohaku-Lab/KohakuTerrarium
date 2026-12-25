//! Pictures of the app page: saved where the user says, or shown in a window of their own.

use std::collections::HashMap;
use std::sync::atomic::{AtomicUsize, Ordering};
use std::sync::Mutex;

use base64::{engine::general_purpose::STANDARD, Engine};
use serde_json::{json, Value};
use tauri::http::{header, Response, StatusCode};
use tauri::window::Color;
use tauri::{AppHandle, Manager, Theme, WebviewUrl, WebviewWindow, WebviewWindowBuilder};
use url::Url;

use crate::commands::Args;
use crate::dialogs;
use crate::overlay::is_label;
use crate::smoke;

/// Scheme the picture windows are served from; none of their pages may call the shell.
pub const SCHEME: &str = "kt-picture";
const LABEL_PREFIX: &str = "picture-";
const PAGE: &str = include_str!("pictures.html");
const PAGE_POLICY: &str =
    "default-src 'none'; img-src 'self' kt-picture:; style-src 'unsafe-inline'; script-src 'unsafe-inline'";
const LIGHT: (u8, u8, u8) = (0xe3, 0xdd, 0xd5);
const DARK: (u8, u8, u8) = (0x2a, 0x27, 0x24);
const MAX_TITLE: usize = 200;

/// A picture as its window shows it.
#[derive(Debug, Clone, PartialEq, Eq)]
struct Picture {
    title: String,
    media_type: String,
    bytes: Vec<u8>,
    dark: bool,
}

/// The pictures of the open picture windows, by window label.
#[derive(Default)]
pub struct Pictures {
    open: Mutex<HashMap<String, Picture>>,
    count: AtomicUsize,
}

pub fn is_picture_label(label: &str) -> bool {
    is_label(LABEL_PREFIX, label)
}

fn spec_of(args: &Args) -> Option<&Value> {
    args.as_ref()?.first()
}

fn bytes_of(spec: &Value) -> Option<Vec<u8>> {
    let bytes = STANDARD.decode(spec.get("data")?.as_str()?).ok()?;
    (!bytes.is_empty()).then_some(bytes)
}

fn is_image_type(media_type: &str) -> bool {
    media_type.strip_prefix("image/").is_some_and(|kind| {
        !kind.is_empty()
            && kind
                .chars()
                .all(|c| c.is_ascii_alphanumeric() || matches!(c, '.' | '+' | '-'))
    })
}

/// The picture a page describes as `{ title, type, data, dark }`, `data` in base64.
fn picture_of(spec: &Value) -> Option<Picture> {
    let text = |key: &str| spec.get(key).and_then(Value::as_str).unwrap_or("");
    let media_type = text("type");
    if !is_image_type(media_type) {
        return None;
    }
    Some(Picture {
        title: text("title").chars().take(MAX_TITLE).collect(),
        media_type: media_type.to_string(),
        bytes: bytes_of(spec)?,
        dark: spec.get("dark").and_then(Value::as_bool).unwrap_or(false),
    })
}

fn escaped(text: &str) -> String {
    text.replace('&', "&amp;")
        .replace('<', "&lt;")
        .replace('>', "&gt;")
        .replace('"', "&quot;")
}

fn page_of(label: &str, picture: &Picture) -> String {
    let (r, g, b) = if picture.dark { DARK } else { LIGHT };
    PAGE.replace("{background}", &format!("#{r:02x}{g:02x}{b:02x}"))
        .replace("{address}", &format!("/{label}/file"))
        .replace("{title}", &escaped(&picture.title))
}

/// What a picture window gets for `path`: its page at `/<label>`, the picture at `/<label>/file`.
pub fn answer(pictures: &Pictures, path: &str) -> Response<Vec<u8>> {
    let (label, file) = match path.trim_start_matches('/').split_once('/') {
        Some((label, "file")) => (label, true),
        Some((label, "")) => (label, false),
        Some(_) => ("", false),
        None => (path.trim_start_matches('/'), false),
    };
    let open = pictures.open.lock().unwrap();
    let response = Response::builder().header(header::X_CONTENT_TYPE_OPTIONS, "nosniff");
    let answered = match open.get(label) {
        None => response.status(StatusCode::NOT_FOUND).body(Vec::new()),
        Some(picture) if file => response
            .header(header::CONTENT_TYPE, &picture.media_type)
            .body(picture.bytes.clone()),
        Some(picture) => response
            .header(header::CONTENT_TYPE, "text/html; charset=utf-8")
            .header(header::CONTENT_SECURITY_POLICY, PAGE_POLICY)
            .body(page_of(label, picture).into_bytes()),
    };
    answered.unwrap_or_default()
}

/// Drop the picture of the closed window `label`.
pub fn forget(app: &AppHandle, label: &str) {
    app.state::<Pictures>().open.lock().unwrap().remove(label);
}

fn side_of(spec: &Value, key: &str, usual: f64) -> f64 {
    spec.get(key)
        .and_then(Value::as_f64)
        .filter(|side| side.is_finite())
        .map_or(usual, |side| side.clamp(200.0, 8000.0))
}

/// Ask where to save a picture (`{ title, fileName, filters, data }`) and write it there:
/// `{ ok, cancelled?, error? }`.
#[tauri::command]
pub async fn save_picture(window: WebviewWindow, args: Args) -> Value {
    let Some(bytes) = spec_of(&args).and_then(bytes_of) else {
        return json!({ "ok": false, "error": "no picture" });
    };
    let Some(path) = dialogs::ask_where_to_save(&window, &args) else {
        return json!({ "ok": false, "cancelled": true });
    };
    match std::fs::write(path, bytes) {
        Ok(()) => json!({ "ok": true }),
        Err(error) => json!({ "ok": false, "error": error.to_string() }),
    }
}

/// Show a picture (`{ title, type, data, dark, width, height }`) in a window of its own.
#[tauri::command]
pub async fn open_picture_window(app: AppHandle, args: Args) -> bool {
    let Some(spec) = spec_of(&args) else {
        return false;
    };
    let Some(picture) = picture_of(spec) else {
        return false;
    };
    let pictures = app.state::<Pictures>();
    let number = pictures.count.fetch_add(1, Ordering::Relaxed);
    let label = format!("{LABEL_PREFIX}{number}");
    let Ok(url) = Url::parse(&format!("{SCHEME}://localhost/{label}")) else {
        return false;
    };
    let (theme, (r, g, b)) = if picture.dark {
        (Theme::Dark, DARK)
    } else {
        (Theme::Light, LIGHT)
    };
    let title = picture.title.clone();
    pictures.open.lock().unwrap().insert(label.clone(), picture);
    let built = WebviewWindowBuilder::new(&app, &label, WebviewUrl::CustomProtocol(url))
        .title(title)
        .theme(Some(theme))
        .background_color(Color(r, g, b, 0xff))
        .inner_size(
            side_of(spec, "width", 900.0),
            side_of(spec, "height", 700.0),
        )
        .min_inner_size(200.0, 160.0)
        .visible(smoke::output_path().is_none())
        .build();
    if built.is_err() {
        forget(&app, &label);
    }
    built.is_ok()
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_window_gets_its_own_picture_and_a_title_that_is_only_text() {
        let spec = json!({
            "title": "<b>\"x\"</b>", "type": "image/webp", "data": "AQID", "dark": true,
        });
        let pictures = Pictures::default();
        let picture = picture_of(&spec).unwrap();
        pictures
            .open
            .lock()
            .unwrap()
            .insert("picture-0".into(), picture);

        let page = answer(&pictures, "/picture-0");
        let html = String::from_utf8(page.into_body()).unwrap();
        assert!(html.contains(r#"src="/picture-0/file""#));
        assert!(html.contains("&lt;b&gt;&quot;x&quot;&lt;/b&gt;") && !html.contains("<b>"));

        let file = answer(&pictures, "/picture-0/file");
        assert_eq!(file.headers()[header::CONTENT_TYPE], "image/webp");
        assert_eq!(file.body(), &[1, 2, 3]);
        assert_eq!(
            answer(&pictures, "/picture-1/file").status(),
            StatusCode::NOT_FOUND
        );
    }

    #[test]
    fn only_a_picture_with_bytes_is_shown() {
        for (media_type, data) in [
            ("text/html", "AQID"),
            ("image/", "AQID"),
            ("image/png\r\nx: y", "AQID"),
            ("image/png", ""),
            ("image/png", "not base64!"),
        ] {
            assert_eq!(
                picture_of(&json!({ "type": media_type, "data": data })),
                None
            );
        }
    }
}
