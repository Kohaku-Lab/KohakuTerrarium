//! A session shown in a window of its own, next to the main window.

use std::sync::Mutex;

use serde_json::{json, Value};
use tauri::webview::PageLoadEvent;
use tauri::{AppHandle, Manager, State, WebviewUrl, WebviewWindow, WebviewWindowBuilder};
use url::Url;

use crate::backend::Backend;
use crate::chrome;
use crate::commands::{string_arg, Args};
use crate::navigation::is_internal;
use crate::overlay::is_label;
use crate::settings::ShellSettings;
use crate::smoke;
use crate::window::{self, THEME_SYNC};

pub const LABEL_PREFIX: &str = "popout-";
/// Label and title of the Windows window that follows the pointer while a tab is dragged out.
pub const CHIP_LABEL: &str = "kt-drag-chip";
/// Query parameter that makes the app page show one session instead of the whole app.
pub const POPOUT_PARAM: &str = "kt_popout";
/// Page event that asks the main window to show the session a window was holding.
pub const RETURN_EVENT: &str = "kt:desktop-popout-return";
const MAX_RESTORED: usize = 8;
const MAX_POSITION: f64 = 20_000.0;

pub fn is_popout_label(label: &str) -> bool {
    is_label(LABEL_PREFIX, label)
}

/// Whether a window of `label` reports file drops through the page (`page_drop` on Windows)
/// rather than as its `WindowEvent::DragDrop`: the main window and every session window do.
pub fn page_drops(label: &str) -> bool {
    cfg!(windows) && (label == "main" || is_popout_label(label))
}

pub fn popout_url(port: u16, scope: &str) -> Option<Url> {
    Url::parse_with_params(&crate::development::origin(port), [(POPOUT_PARAM, scope)]).ok()
}

/// A session window: its label, the session it shows and its title.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Entry {
    pub label: String,
    pub scope: String,
    pub title: String,
}

/// The session windows that are open, so they can be reopened at the next launch.
#[derive(Default)]
pub struct PopoutRegistry(Mutex<Vec<Entry>>);

impl PopoutRegistry {
    fn add(&self, entry: Entry) {
        let mut windows = self.0.lock().unwrap();
        windows.retain(|known| known.label != entry.label);
        windows.push(entry);
    }

    fn remove(&self, label: &str) -> Option<Entry> {
        let mut windows = self.0.lock().unwrap();
        let at = windows.iter().position(|known| known.label == label)?;
        Some(windows.remove(at))
    }

    pub fn forget(&self, label: &str) {
        self.remove(label);
    }

    /// The label of the window showing `scope`.
    pub fn label_of(&self, scope: &str) -> Option<String> {
        let windows = self.0.lock().unwrap();
        windows
            .iter()
            .find(|known| known.scope == scope)
            .map(|known| known.label.clone())
    }

    /// The session the window `label` shows.
    pub fn scope_of(&self, label: &str) -> Option<String> {
        let windows = self.0.lock().unwrap();
        windows
            .iter()
            .find(|known| known.label == label)
            .map(|known| known.scope.clone())
    }

    /// The open windows as the settings store keeps them.
    pub fn snapshot(&self) -> Value {
        let windows = self.0.lock().unwrap();
        Value::Array(
            windows
                .iter()
                .map(|e| json!({ "label": e.label, "scope": e.scope, "title": e.title }))
                .collect(),
        )
    }
}

/// The windows a settings value asks to reopen; malformed entries and surplus ones are dropped.
pub fn restorable(value: &Value) -> Vec<Value> {
    value
        .as_array()
        .into_iter()
        .flatten()
        .filter(|spec| {
            let text = |key: &str| spec.get(key).and_then(Value::as_str).unwrap_or("");
            is_popout_label(text("label")) && !text("scope").is_empty()
        })
        .take(MAX_RESTORED)
        .cloned()
        .collect()
}

/// Where the page asked the window to appear, if it gave a sensible spot.
pub fn position_of(spec: &Value) -> Option<(f64, f64)> {
    let coordinate = |key: &str| {
        spec.get(key)
            .and_then(Value::as_f64)
            .filter(|n| n.is_finite() && n.abs() <= MAX_POSITION)
    };
    Some((coordinate("x")?, coordinate("y")?))
}

/// Open the window described by `spec` (`label`, `scope`, optional `title`, `x`, `y`), or show
/// it if open.
pub fn open(app: &AppHandle, spec: &Value) -> bool {
    let (Some(label), Some(scope)) = (
        spec.get("label").and_then(Value::as_str),
        spec.get("scope").and_then(Value::as_str),
    ) else {
        return false;
    };
    if !is_popout_label(label) || scope.is_empty() {
        return false;
    }
    if let Some(existing) = app.get_webview_window(label) {
        let _ = existing.unminimize();
        return existing.show().is_ok() && existing.set_focus().is_ok();
    }
    let Some(url) = app
        .state::<Backend>()
        .port()
        .and_then(|port| popout_url(port, scope))
    else {
        return false;
    };
    let title = spec
        .get("title")
        .and_then(Value::as_str)
        .unwrap_or("KohakuTerrarium");
    let navigation = app.clone();
    let page_load = app.clone();
    let mut builder = WebviewWindowBuilder::new(app, label, WebviewUrl::External(url))
        .title(title)
        .inner_size(1000.0, 760.0)
        .min_inner_size(520.0, 360.0)
        .background_color(chrome::ground(chrome::opens_dark(app)))
        .initialization_script(THEME_SYNC)
        .on_navigation(move |url| is_internal(url, navigation.state::<Backend>().port()))
        .on_page_load(move |_window, payload| {
            if matches!(payload.event(), PageLoadEvent::Finished) {
                page_load.state::<Backend>().mark_popout_page_loaded();
            }
        })
        .visible(smoke::output_path().is_none());
    if let Some((x, y)) = position_of(spec) {
        builder = builder.position(x, y);
    }
    #[cfg(windows)]
    let builder = crate::page_drop::prepare(builder);
    #[cfg_attr(not(windows), allow(unused_variables))]
    let Ok(window) = builder.build() else {
        return false;
    };
    #[cfg(windows)]
    if let Err(error) = crate::page_drop::listen(&window) {
        eprintln!("file drops are unavailable: {error}");
    }
    app.state::<PopoutRegistry>().add(Entry {
        label: label.to_string(),
        scope: scope.to_string(),
        title: title.to_string(),
    });
    true
}

/// Reopen the session windows the last run ended with.
pub fn restore(app: &AppHandle) {
    let settings = app.state::<ShellSettings>();
    if !settings.get_bool("restorePopouts") {
        return;
    }
    for spec in restorable(&settings.get("popouts")) {
        open(app, &spec);
    }
}

/// Remember the open session windows for the next launch; those of a self-check are nobody's.
pub fn remember(app: &AppHandle) {
    if crate::smoke::output_path().is_some() {
        return;
    }
    let snapshot = app.state::<PopoutRegistry>().snapshot();
    let _ = app
        .state::<ShellSettings>()
        .patch(&json!({ "popouts": snapshot }));
}

/// Opens a session window; called by the main window.
#[tauri::command]
pub async fn open_popout_window(app: AppHandle, args: Args) -> bool {
    args.as_ref()
        .and_then(|values| values.first())
        .is_some_and(|spec| open(&app, spec))
}

/// Runs `detail` as the payload of the page event `event` in the main window.
pub fn notify_main(app: &AppHandle, event: &str, detail: Value) {
    if let Some(main) = app.get_webview_window("main") {
        let _ = main.eval(format!(
            "window.dispatchEvent(new CustomEvent('{event}', {{ detail: {detail} }}))"
        ));
    }
}

/// Shows the main window with the session of `entry` and tells its page about it.
pub fn hand_back(app: &AppHandle, entry: &Entry) {
    window::focus(app);
    notify_main(app, RETURN_EVENT, json!({ "scope": entry.scope }));
}

/// The user closed the session window `label`: one still registered hands its session back
/// to the main window, one already taken by `popout_return` or `popout_dock` stays gone.
pub fn close_requested(app: &AppHandle, label: &str) {
    let Some(entry) = app.state::<PopoutRegistry>().remove(label) else {
        return;
    };
    hand_back(app, &entry);
    remember(app);
}

/// Close the calling session window; with `[true]` the main window first shows that session.
#[tauri::command]
pub fn popout_return(app: AppHandle, window: WebviewWindow, args: Args) -> bool {
    if !is_popout_label(window.label()) {
        return false;
    }
    let show_in_main = args
        .as_ref()
        .and_then(|values| values.first())
        .and_then(Value::as_bool)
        .unwrap_or(false);
    let entry = app.state::<PopoutRegistry>().remove(window.label());
    if let (true, Some(entry)) = (show_in_main, entry) {
        hand_back(&app, &entry);
    }
    window.close().is_ok()
}

/// Move the session window showing `scope` (`[scope]`) back into the main window: the
/// window closes without handing the session back.
#[tauri::command]
pub fn popout_dock(app: AppHandle, args: Args) -> bool {
    let Some(scope) = string_arg(&args, 0) else {
        return false;
    };
    let registry = app.state::<PopoutRegistry>();
    let Some(label) = registry.label_of(scope) else {
        return false;
    };
    registry.forget(&label);
    remember(&app);
    app.get_webview_window(&label)
        .is_some_and(|window| window.close().is_ok())
}

/// Make the session window showing `scope` translucent (`[scope, true]`) or solid again.
#[tauri::command]
pub fn popout_ghost(app: AppHandle, args: Args) -> bool {
    let Some(scope) = string_arg(&args, 0) else {
        return false;
    };
    let ghosted = args
        .as_ref()
        .and_then(|values| values.get(1))
        .and_then(Value::as_bool)
        .unwrap_or(false);
    let Some(label) = app.state::<PopoutRegistry>().label_of(scope) else {
        return false;
    };
    let Some(window) = app.get_webview_window(&label) else {
        return false;
    };
    ghost(&window, ghosted)
}

/// The chip spec of one `popout_chip` call: the first value of `args`, unless it is missing or
/// null (which hides the chip).
fn chip_spec(args: &Args) -> Option<&Value> {
    args.as_ref()
        .and_then(|values| values.first())
        .filter(|value| !value.is_null())
}

/// Shows or hides the small window that follows the pointer while a tab is dragged outside:
/// `args` is `[spec]` (`[null]` or nothing hides the chip).
#[tauri::command]
pub async fn popout_chip(app: AppHandle, args: Args) -> bool {
    let spec = chip_spec(&args);
    #[cfg(not(windows))]
    let _ = (&app, spec);
    #[cfg(windows)]
    {
        crate::popout_chip::apply(&app, spec)
    }
    #[cfg(not(windows))]
    {
        false
    }
}

#[cfg(windows)]
fn ghost(window: &WebviewWindow, ghosted: bool) -> bool {
    crate::popout_drag::set_ghost(window, ghosted)
}

#[cfg(not(windows))]
fn ghost(_window: &WebviewWindow, _ghosted: bool) -> bool {
    false
}

/// Marks that a session window's page could call a native command (used by the self-check).
#[tauri::command]
pub fn popout_ack(window: WebviewWindow, backend: State<Backend>) -> bool {
    if !is_popout_label(window.label()) {
        return false;
    }
    backend.confirm_popout_ipc();
    true
}

/// The pointer position inside a window's client area in CSS pixels, or `None` outside it.
/// `cursor` and `origin` are screen physical pixels; `size` is the client area in physical pixels.
#[cfg(any(windows, test))]
pub fn client_point(
    cursor: (f64, f64),
    origin: (i32, i32),
    size: (u32, u32),
    scale: f64,
) -> Option<(f64, f64)> {
    let (left, top) = (f64::from(origin.0), f64::from(origin.1));
    let (width, height) = (f64::from(size.0), f64::from(size.1));
    if scale <= 0.0
        || cursor.0 < left
        || cursor.1 < top
        || cursor.0 >= left + width
        || cursor.1 >= top + height
    {
        return None;
    }
    Some(((cursor.0 - left) / scale, (cursor.1 - top) / scale))
}

/// A window's outer position (physical pixels) and inner size (logical pixels, rounded).
#[cfg(any(windows, test))]
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct Frame {
    pub position: (i32, i32),
    pub size: (u32, u32),
}

/// A physical size converted to logical pixels, rounded; a zero or negative scale counts as 1.
#[cfg(any(windows, test))]
pub fn logical_size(size: (u32, u32), scale: f64) -> (u32, u32) {
    let scale = if scale > 0.0 { scale } else { 1.0 };
    (
        (f64::from(size.0) / scale).round() as u32,
        (f64::from(size.1) / scale).round() as u32,
    )
}

/// Whether the window changed its logical size since the drag began, as a border resize does.
#[cfg(any(windows, test))]
pub fn resized(before: Option<Frame>, now: Option<Frame>) -> bool {
    match (before, now) {
        (Some(a), Some(b)) => a.size != b.size,
        _ => false,
    }
}

/// Where a released drag drops, if it does: the window changed place and kept its logical size
/// (a border resize is not a drop, a double-click that maximized it is not a drag) and the
/// pointer ended over the main window.
#[cfg(any(windows, test))]
pub fn release_point(
    before: Option<Frame>,
    after: Option<Frame>,
    last: Option<(f64, f64)>,
) -> Option<(f64, f64)> {
    match (before, after) {
        (Some(a), Some(b)) if a.position != b.position && a.size == b.size => last,
        _ => None,
    }
}

/// Remembers the last hover point told to the main window, so only changes are sent.
#[cfg(any(windows, test))]
#[derive(Default)]
pub struct Hover {
    last: Option<(f64, f64)>,
}

#[cfg(any(windows, test))]
impl Hover {
    /// The point to tell the main window now (`None` when outside it), when it changed since
    /// the last notice.
    pub fn notice(&mut self, point: Option<(f64, f64)>) -> Option<Option<(f64, f64)>> {
        if point == self.last {
            return None;
        }
        self.last = point;
        Some(point)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn entry(label: &str, scope: &str) -> Entry {
        Entry {
            label: label.into(),
            scope: scope.into(),
            title: scope.to_uppercase(),
        }
    }

    #[test]
    fn only_popout_labels_are_accepted() {
        assert!(is_popout_label("popout-session-1-abcd1234"));
        assert!(!is_popout_label("overlay-a"));
        assert!(!is_popout_label("main"));
        assert!(!is_popout_label("popout-"));
        assert!(!is_popout_label("popout-UPPER"));
    }

    #[test]
    fn the_session_travels_as_one_encoded_parameter() {
        let url = popout_url(8001, "graph a&b=1").unwrap();
        assert_eq!(url.host_str(), Some("127.0.0.1"));
        let pairs: Vec<_> = url.query_pairs().collect();
        assert_eq!(pairs.len(), 1);
        assert_eq!(pairs[0].0, POPOUT_PARAM);
        assert_eq!(pairs[0].1, "graph a&b=1");
    }

    #[test]
    fn the_registry_tracks_open_windows_by_label() {
        let registry = PopoutRegistry::default();
        registry.add(entry("popout-a", "a"));
        registry.add(entry("popout-b", "b"));
        registry.add(entry("popout-a", "a2"));
        assert_eq!(
            registry.snapshot(),
            json!([
                { "label": "popout-b", "scope": "b", "title": "B" },
                { "label": "popout-a", "scope": "a2", "title": "A2" },
            ])
        );
        assert_eq!(registry.remove("popout-b"), Some(entry("popout-b", "b")));
        assert_eq!(registry.remove("popout-b"), None);
        registry.forget("popout-a");
        assert_eq!(registry.snapshot(), json!([]));
    }

    #[test]
    fn only_well_formed_windows_are_reopened_and_not_too_many() {
        let mut windows = vec![
            json!({ "label": "popout-ok", "scope": "s", "title": "T" }),
            json!({ "label": "overlay-x", "scope": "s" }),
            json!({ "label": "popout-noscope", "scope": "" }),
            json!({ "label": "popout-missing" }),
            json!("text"),
        ];
        for n in 0..20 {
            windows.push(json!({ "label": format!("popout-n{n}"), "scope": "s" }));
        }
        let kept = restorable(&Value::Array(windows));
        assert_eq!(kept.len(), MAX_RESTORED);
        assert_eq!(kept[0]["label"], "popout-ok");
        assert!(restorable(&Value::Null).is_empty());
        assert!(restorable(&json!({ "label": "popout-a" })).is_empty());
    }

    #[test]
    fn a_requested_position_must_be_a_pair_of_sensible_numbers() {
        assert_eq!(
            position_of(&json!({ "x": 10, "y": -20.5 })),
            Some((10.0, -20.5))
        );
        assert_eq!(position_of(&json!({ "x": 10 })), None);
        assert_eq!(position_of(&json!({ "x": "10", "y": 5 })), None);
        assert_eq!(position_of(&json!({ "x": 1e9, "y": 5 })), None);
        assert_eq!(position_of(&json!({})), None);
    }

    #[test]
    fn a_window_is_found_by_its_scope() {
        let registry = PopoutRegistry::default();
        registry.add(entry("popout-a", "scope-a"));
        registry.add(entry("popout-b", "scope-b"));
        assert_eq!(registry.label_of("scope-b").as_deref(), Some("popout-b"));
        assert_eq!(registry.label_of("scope-x"), None);
    }

    #[test]
    fn windows_takes_file_drops_through_the_page_for_main_and_session_windows() {
        assert_eq!(page_drops("main"), cfg!(windows));
        assert_eq!(page_drops("popout-a"), cfg!(windows));
        assert!(!page_drops("overlay-a"));
    }

    #[test]
    fn a_session_is_handed_back_only_while_its_window_is_registered() {
        let registry = PopoutRegistry::default();
        registry.add(entry("popout-a", "a"));
        assert_eq!(registry.remove("popout-a"), Some(entry("popout-a", "a")));
        assert_eq!(registry.remove("popout-a"), None);
    }

    #[test]
    fn the_client_point_is_in_css_pixels_and_outside_the_window_is_none() {
        let origin = (100, 50);
        let size = (800, 600);
        assert_eq!(
            client_point((300.0, 250.0), origin, size, 2.0),
            Some((100.0, 100.0))
        );
        assert_eq!(
            client_point((100.0, 50.0), origin, size, 2.0),
            Some((0.0, 0.0))
        );
        assert_eq!(
            client_point((899.0, 649.0), origin, size, 1.0),
            Some((799.0, 599.0))
        );
        assert_eq!(client_point((99.0, 50.0), origin, size, 1.0), None);
        assert_eq!(client_point((100.0, 650.0), origin, size, 1.0), None);
        assert_eq!(client_point((900.0, 50.0), origin, size, 1.0), None);
        assert_eq!(client_point((300.0, 250.0), origin, size, 0.0), None);
    }

    fn frame(x: i32, y: i32, width: u32, height: u32) -> Frame {
        Frame {
            position: (x, y),
            size: (width, height),
        }
    }

    #[test]
    fn a_drop_needs_a_moved_window_of_the_same_size_and_a_pointer_over_the_main_window() {
        let start = frame(100, 100, 1000, 760);
        let moved = frame(140, 120, 1000, 760);
        assert_eq!(
            release_point(Some(start), Some(moved), Some((10.0, 20.0))),
            Some((10.0, 20.0))
        );
        assert_eq!(
            release_point(Some(start), Some(start), Some((10.0, 20.0))),
            None
        );
        assert_eq!(
            release_point(
                Some(start),
                Some(frame(140, 120, 1200, 760)),
                Some((10.0, 20.0))
            ),
            None
        );
        assert_eq!(release_point(Some(start), Some(moved), None), None);
        assert_eq!(release_point(None, Some(moved), Some((10.0, 20.0))), None);
    }

    #[test]
    fn a_scale_change_keeps_the_logical_size_and_a_real_resize_does_not() {
        assert_eq!(logical_size((1500, 1140), 1.5), (1000, 760));
        assert_eq!(logical_size((1000, 760), 1.0), (1000, 760));
        assert_eq!(logical_size((1000, 760), 0.0), (1000, 760));
        let before = Some(Frame {
            position: (100, 100),
            size: logical_size((1000, 760), 1.0),
        });
        let scaled = Some(Frame {
            position: (140, 120),
            size: logical_size((1500, 1140), 1.5),
        });
        assert!(!resized(before, scaled));
        assert_eq!(
            release_point(before, scaled, Some((10.0, 20.0))),
            Some((10.0, 20.0))
        );
        let dragged = Some(Frame {
            position: (140, 120),
            size: logical_size((1800, 1140), 1.5),
        });
        assert!(resized(before, dragged));
        assert_eq!(release_point(before, dragged, Some((10.0, 20.0))), None);
        assert!(!resized(None, before));
        assert!(!resized(before, None));
    }

    #[test]
    fn hover_notices_follow_the_pointer_and_leave_once() {
        let mut hover = Hover::default();
        assert_eq!(hover.notice(Some((1.0, 2.0))), Some(Some((1.0, 2.0))));
        assert_eq!(hover.notice(Some((1.0, 2.0))), None);
        assert_eq!(hover.notice(Some((3.0, 4.0))), Some(Some((3.0, 4.0))));
        assert_eq!(hover.notice(None), Some(None));
        assert_eq!(hover.notice(None), None);
        assert_eq!(hover.notice(Some((3.0, 4.0))), Some(Some((3.0, 4.0))));
    }

    #[test]
    fn the_chip_spec_is_the_first_arg_unless_it_is_missing_or_null() {
        let spec = json!({
            "visible": true, "title": "notes", "width": 140.0, "height": 32.0,
            "grabX": 40.0, "grabY": 12.0
        });
        assert_eq!(chip_spec(&Some(vec![spec.clone()])), Some(&spec));
        assert_eq!(chip_spec(&Some(vec![Value::Null])), None);
        assert_eq!(chip_spec(&Some(vec![])), None);
        assert_eq!(chip_spec(&None), None);
    }
}
