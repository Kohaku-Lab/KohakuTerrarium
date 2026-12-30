//! Tray icon, close-to-tray and the tray menu.

use std::sync::Mutex;

use serde_json::Value;
use tauri::image::Image;
use tauri::menu::{Menu, MenuItem, PredefinedMenuItem};
use tauri::tray::{MouseButton, MouseButtonState, TrayIconBuilder, TrayIconEvent};
use tauri::{App, AppHandle, Manager, State};

use crate::backend::{self, Phase};
use crate::commands::Args;
use crate::settings::ShellSettings;
use crate::window;

const TRAY_ID: &str = "main";

/// Page event that asks the app to open whatever needs the user first.
const FOCUS_ATTENTION_SCRIPT: &str =
    "window.dispatchEvent(new CustomEvent('kt:desktop-focus-attention'))";

/// The amber of what waits for the user, and the ink of the question mark on it.
const ASKS: [u8; 3] = [0xd4, 0x92, 0x0a];
const ASKS_INK: [u8; 3] = [0x1f, 0x1a, 0x14];
/// A question mark of 5 by 7 pixels, the leftmost one in the highest bit.
const QUESTION: [u8; 7] = [
    0b01110, 0b10001, 0b00001, 0b00110, 0b00100, 0b00000, 0b00100,
];

/// What lies on the icon: a dot, or the question mark of what waits for the user.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Badge {
    Dot([u8; 3]),
    Question,
}

/// Paint `badge` in the top-right corner of an RGBA image.
pub fn draw_badge(rgba: &mut [u8], width: u32, height: u32, badge: Badge) {
    let side = width.min(height) as f64;
    match badge {
        Badge::Dot(color) => draw_disc(rgba, width, height, side / 4.0, color),
        Badge::Question => draw_question(rgba, width, height, side / 3.2),
    }
}

/// Paint `badge` as an image of its own: the question mark fills it.
#[cfg(any(windows, test))]
pub fn draw_overlay(rgba: &mut [u8], width: u32, height: u32, badge: Badge) {
    match badge {
        Badge::Dot(_) => draw_badge(rgba, width, height, badge),
        Badge::Question => {
            draw_question(rgba, width, height, width.min(height) as f64 / 2.0);
        }
    }
}

fn draw_question(rgba: &mut [u8], width: u32, height: u32, radius: f64) {
    if rgba.len() < (width * height * 4) as usize {
        return;
    }
    draw_disc(rgba, width, height, radius, ASKS);
    let scale = ((radius * 1.6 / 7.0).round() as u32).max(1);
    let left = (width as f64 - radius - f64::from(5 * scale) / 2.0).round() as u32;
    let top = (radius - f64::from(7 * scale) / 2.0).round() as u32;
    for y in 0..7 * scale {
        for x in 0..5 * scale {
            let (column, row) = (left + x, top + y);
            if (QUESTION[(y / scale) as usize] >> (4 - x / scale)) & 1 == 1
                && column < width
                && row < height
            {
                let at = ((row * width + column) * 4) as usize;
                rgba[at..at + 3].copy_from_slice(&ASKS_INK);
            }
        }
    }
}

/// Paint a filled circle that touches the top-right corner.
fn draw_disc(rgba: &mut [u8], width: u32, height: u32, radius: f64, color: [u8; 3]) {
    if rgba.len() < (width * height * 4) as usize {
        return;
    }
    let (cx, cy) = (width as f64 - radius, radius);
    for y in 0..height {
        for x in 0..width {
            let (dx, dy) = (x as f64 + 0.5 - cx, y as f64 + 0.5 - cy);
            if dx * dx + dy * dy <= radius * radius {
                let at = ((y * width + x) * 4) as usize;
                rgba[at..at + 4].copy_from_slice(&[color[0], color[1], color[2], 0xff]);
            }
        }
    }
}

/// A square RGBA image made smaller: each pixel is the mean of the area it covers.
pub fn shrink(rgba: &[u8], side: u32, to: u32) -> Vec<u8> {
    let edge = |at: u32| at as usize * side as usize / to as usize;
    let mut small = Vec::with_capacity((to * to * 4) as usize);
    for row in 0..to {
        for column in 0..to {
            let mut sums = [0u64; 4];
            let mut pixels = 0;
            for y in edge(row)..edge(row + 1) {
                for x in edge(column)..edge(column + 1) {
                    let at = (y * side as usize + x) * 4;
                    let alpha = u64::from(rgba[at + 3]);
                    for (sum, value) in sums.iter_mut().zip(&rgba[at..at + 3]) {
                        *sum += u64::from(*value) * alpha;
                    }
                    sums[3] += alpha;
                    pixels += 1;
                }
            }
            let opaque = sums[3].max(1);
            small.extend(sums[..3].iter().map(|sum| (sum / opaque) as u8));
            small.push((sums[3] / pixels.max(1)) as u8);
        }
    }
    small
}

/// The side of a tray icon in pixels, where the system does not scale a larger one smoothly.
fn tray_side() -> Option<u32> {
    #[cfg(windows)]
    {
        use windows_sys::Win32::UI::WindowsAndMessaging::{GetSystemMetrics, SM_CXSMICON};
        // SAFETY: `GetSystemMetrics` only reads system state.
        u32::try_from(unsafe { GetSystemMetrics(SM_CXSMICON) })
            .ok()
            .filter(|side| *side > 0)
    }
    // Panels draw 16 to 24 pixels, and twice as many on a dense screen.
    #[cfg(target_os = "linux")]
    return Some(32);
    #[cfg(not(any(windows, target_os = "linux")))]
    None
}

fn base_icon() -> Image<'static> {
    let drawn = [
        tauri::include_image!("../../icons/tray/16.png"),
        tauri::include_image!("../../icons/tray/20.png"),
        tauri::include_image!("../../icons/tray/24.png"),
        tauri::include_image!("../../icons/tray/32.png"),
        tauri::include_image!("../../icons/tray/40.png"),
        tauri::include_image!("../../icons/tray/48.png"),
    ];
    let largest = tauri::include_image!("../../icons/tray/64.png");
    let Some(side) = tray_side() else {
        return largest;
    };
    let nearest = drawn
        .into_iter()
        .find(|icon| icon.width() >= side)
        .unwrap_or(largest);
    if nearest.width() <= side {
        return nearest;
    }
    Image::new_owned(shrink(nearest.rgba(), nearest.width(), side), side, side)
}

fn badged_icon(badge: Badge) -> Image<'static> {
    let base = base_icon();
    let mut rgba = base.rgba().to_vec();
    draw_badge(&mut rgba, base.width(), base.height(), badge);
    Image::new_owned(rgba, base.width(), base.height())
}

/// Put `badge` (or none) on the tray icon and `tooltip` under the pointer.
pub fn set_indicator(app: &AppHandle, badge: Option<Badge>, tooltip: &str) -> bool {
    let Some(tray) = app.tray_by_id(TRAY_ID) else {
        return false;
    };
    let icon = badge.map_or_else(base_icon, badged_icon);
    tray.set_icon(Some(icon)).is_ok() && tray.set_tooltip(Some(tooltip)).is_ok()
}

/// Page event carrying the chosen extension item in `detail.id`.
pub const TRAY_ITEM_EVENT: &str = "kt:desktop-tray-item";
/// Page event for the built-in entries: `detail.kind` is `session`, `new` or `folder`.
pub const TRAY_ACTION_EVENT: &str = "kt:desktop-tray-action";
const ITEM_PREFIX: &str = "ext:";
const WAITING_PREFIX: &str = "waiting:";
const SESSION_PREFIX: &str = "session:";
const MAX_ITEMS: usize = 12;
const MAX_SESSIONS: usize = 5;
const MAX_LABEL: usize = 60;
const MAX_UI_LABEL: usize = 80;
const MAX_ID: usize = 200;

const LABELS_SETTING: &str = "trayLabels";

/// `label` in at most `MAX_LABEL` characters, with an ellipsis where it was cut.
fn shortened(label: &str) -> String {
    if label.chars().count() <= MAX_LABEL {
        return label.to_string();
    }
    let kept: String = label.chars().take(MAX_LABEL - 1).collect();
    format!("{}…", kept.trim_end())
}

/// The `(id, label)` pairs of a page-supplied list; invalid, repeated and surplus entries are dropped.
pub fn sanitize_items(value: &Value, max: usize) -> Vec<(String, String)> {
    let mut items: Vec<(String, String)> = Vec::new();
    for entry in value.as_array().into_iter().flatten() {
        let id = entry.get("id").and_then(Value::as_str).unwrap_or("");
        let label = entry
            .get("label")
            .and_then(Value::as_str)
            .unwrap_or("")
            .trim();
        if id.is_empty() || id.chars().count() > MAX_ID || label.is_empty() {
            continue;
        }
        if items.iter().any(|(known, _)| known == id) {
            continue;
        }
        items.push((id.to_string(), shortened(label)));
        if items.len() == max {
            break;
        }
    }
    items
}

/// The extension item id a tray menu id names, if it is one of ours.
pub fn item_of(menu_id: &str) -> Option<&str> {
    menu_id.strip_prefix(ITEM_PREFIX)
}

/// What a built-in menu id asks the page to do: `(kind, id)`.
pub fn action_of(menu_id: &str) -> Option<(&'static str, &str)> {
    if let Some(id) = menu_id.strip_prefix(WAITING_PREFIX) {
        return Some(("session", id));
    }
    if let Some(id) = menu_id.strip_prefix(SESSION_PREFIX) {
        return Some(("session", id));
    }
    match menu_id {
        "new" => Some(("new", "")),
        "folder" => Some(("folder", "")),
        "hud" => Some(("hud", "")),
        _ => None,
    }
}

fn dispatch_script(event: &str, detail: &str) -> String {
    format!("window.dispatchEvent(new CustomEvent('{event}', {{ detail: {detail} }}))")
}

/// Script that delivers the chosen extension item to the page.
pub fn item_script(id: &str) -> String {
    let id = serde_json::to_string(id).unwrap_or_else(|_| "\"\"".to_string());
    dispatch_script(TRAY_ITEM_EVENT, &format!("{{ id: {id} }}"))
}

/// Script that delivers a built-in menu choice to the page.
pub fn action_script(kind: &str, id: &str) -> String {
    let encode = |text: &str| serde_json::to_string(text).unwrap_or_else(|_| "\"\"".to_string());
    dispatch_script(
        TRAY_ACTION_EVENT,
        &format!("{{ kind: {}, id: {} }}", encode(kind), encode(id)),
    )
}

/// One line of the tray menu, before it becomes a native item.
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum Entry {
    Header(String),
    Item { id: String, label: String },
    Separator,
}

fn item(id: impl Into<String>, label: impl Into<String>) -> Entry {
    Entry::Item {
        id: id.into(),
        label: label.into(),
    }
}

/// Localized fixed labels and backend summary templates for the tray menu.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct TrayLabels {
    pub show: String,
    pub waiting: String,
    pub sessions: String,
    pub new_session: String,
    pub open_folder: String,
    pub toggle_hud: String,
    pub restart_backend: String,
    pub export_diagnostics: String,
    pub quit: String,
    pub backend_running: String,
    pub backend_phase: String,
    pub phase_starting: String,
    pub phase_running: String,
    pub phase_restarting: String,
    pub phase_failed: String,
}

impl Default for TrayLabels {
    fn default() -> Self {
        Self {
            show: "Show KohakuTerrarium".to_string(),
            waiting: "Waiting for you".to_string(),
            sessions: "Sessions".to_string(),
            new_session: "New session".to_string(),
            open_folder: "Open folder as session...".to_string(),
            toggle_hud: "Show or hide agents HUD".to_string(),
            restart_backend: "Restart backend".to_string(),
            export_diagnostics: "Export diagnostics...".to_string(),
            quit: "Quit".to_string(),
            backend_running: "Backend: running - {mb} MB".to_string(),
            backend_phase: "Backend: {phase}".to_string(),
            phase_starting: Phase::Starting.name().to_string(),
            phase_running: Phase::Running.name().to_string(),
            phase_restarting: Phase::Restarting.name().to_string(),
            phase_failed: Phase::Failed.name().to_string(),
        }
    }
}

fn sanitize_ui_label(value: Option<&Value>, default: &str) -> String {
    let Some(raw) = value.and_then(Value::as_str) else {
        return default.to_string();
    };
    let cleaned: String = raw.chars().filter(|&ch| ch != '\r' && ch != '\n').collect();
    let trimmed = cleaned.trim();
    if trimmed.is_empty() || trimmed.chars().count() > MAX_UI_LABEL {
        return default.to_string();
    }
    trimmed.to_string()
}

impl TrayLabels {
    /// Parse a page-supplied `labels` object, falling back to English per invalid or missing key.
    pub fn from_value(value: &Value) -> Self {
        let defaults = Self::default();
        let field = |key: &str, default: &str| sanitize_ui_label(value.get(key), default);
        Self {
            show: field("show", &defaults.show),
            waiting: field("waiting", &defaults.waiting),
            sessions: field("sessions", &defaults.sessions),
            new_session: field("newSession", &defaults.new_session),
            open_folder: field("openFolder", &defaults.open_folder),
            toggle_hud: field("toggleHud", &defaults.toggle_hud),
            restart_backend: field("restartBackend", &defaults.restart_backend),
            export_diagnostics: field("exportDiagnostics", &defaults.export_diagnostics),
            quit: field("quit", &defaults.quit),
            backend_running: field("backendRunning", &defaults.backend_running),
            backend_phase: field("backendPhase", &defaults.backend_phase),
            phase_starting: field("phaseStarting", &defaults.phase_starting),
            phase_running: field("phaseRunning", &defaults.phase_running),
            phase_restarting: field("phaseRestarting", &defaults.phase_restarting),
            phase_failed: field("phaseFailed", &defaults.phase_failed),
        }
    }

    pub fn phase_name(&self, phase: Phase) -> &str {
        match phase {
            Phase::Starting => &self.phase_starting,
            Phase::Running => &self.phase_running,
            Phase::Restarting => &self.phase_restarting,
            Phase::Failed => &self.phase_failed,
        }
    }
}

/// The tray menu rendered with the supplied fixed labels, top to bottom.
pub fn layout_with(
    waiting: &[(String, String)],
    sessions: &[(String, String)],
    extensions: &[(String, String)],
    backend: &str,
    labels: &TrayLabels,
) -> Vec<Entry> {
    let mut entries = vec![item("show", &labels.show), Entry::Separator];
    let others: Vec<&(String, String)> = sessions
        .iter()
        .filter(|(id, _)| !waiting.iter().any(|(known, _)| known == id))
        .collect();
    if !waiting.is_empty() {
        entries.push(Entry::Header(labels.waiting.clone()));
        for (id, label) in waiting {
            entries.push(item(format!("{WAITING_PREFIX}{id}"), label));
        }
    }
    if !others.is_empty() {
        entries.push(Entry::Header(labels.sessions.clone()));
        for (id, label) in others {
            entries.push(item(format!("{SESSION_PREFIX}{id}"), label));
        }
    }
    if !waiting.is_empty() || !sessions.is_empty() {
        entries.push(Entry::Separator);
    }
    entries.push(item("new", &labels.new_session));
    entries.push(item("folder", &labels.open_folder));
    entries.push(item("hud", &labels.toggle_hud));
    entries.push(Entry::Separator);
    if !extensions.is_empty() {
        for (id, label) in extensions {
            entries.push(item(format!("{ITEM_PREFIX}{id}"), label));
        }
        entries.push(Entry::Separator);
    }
    if !backend.is_empty() {
        entries.push(Entry::Header(backend.to_string()));
    }
    entries.push(item("restart-backend", &labels.restart_backend));
    entries.push(item("diagnostics", &labels.export_diagnostics));
    entries.push(Entry::Separator);
    entries.push(item("quit", &labels.quit));
    entries
}

/// What the page last told the tray; the menu is rebuilt only when its layout changes.
#[derive(Default)]
pub struct TrayState {
    waiting: Mutex<Vec<(String, String)>>,
    sessions: Mutex<Vec<(String, String)>>,
    extensions: Mutex<Vec<(String, String)>>,
    backend: Mutex<Option<(Phase, Option<u64>)>>,
    labels: Mutex<TrayLabels>,
    shown: Mutex<Option<Vec<Entry>>>,
}

impl TrayState {
    fn entries(&self) -> Vec<Entry> {
        let waiting = self.waiting.lock().unwrap().clone();
        let sessions = self.sessions.lock().unwrap().clone();
        let extensions = self.extensions.lock().unwrap().clone();
        let backend = *self.backend.lock().unwrap();
        let labels = self.labels.lock().unwrap().clone();
        let backend_line = match backend {
            Some((phase, memory)) => crate::runtime::status_line(phase, memory, &labels),
            None => String::new(),
        };
        layout_with(&waiting, &sessions, &extensions, &backend_line, &labels)
    }

    fn apply_sessions(
        &self,
        waiting: Vec<(String, String)>,
        sessions: Vec<(String, String)>,
        labels: Option<TrayLabels>,
    ) {
        *self.waiting.lock().unwrap() = waiting;
        *self.sessions.lock().unwrap() = sessions;
        if let Some(labels) = labels {
            *self.labels.lock().unwrap() = labels;
        }
    }

    fn apply_backend_status(&self, phase: Phase, memory: Option<u64>) {
        *self.backend.lock().unwrap() = Some((phase, memory));
    }
}

/// Record the backend phase and memory usage shown in the tray menu.
pub fn set_backend_status(
    app: &AppHandle,
    state: &TrayState,
    phase: Phase,
    memory: Option<u64>,
) -> bool {
    state.apply_backend_status(phase, memory);
    rebuild(app, state)
}

/// `label` with each `&` shown as one, where a menu takes a single one for a shortcut key.
fn literal(label: &str) -> String {
    label.replace('&', "&&")
}

fn build_menu<M: Manager<tauri::Wry>>(
    app: &M,
    entries: &[Entry],
) -> tauri::Result<Menu<tauri::Wry>> {
    let menu = Menu::new(app)?;
    for entry in entries {
        match entry {
            Entry::Header(label) => menu.append(&MenuItem::with_id(
                app,
                "header",
                literal(label),
                false,
                None::<&str>,
            )?)?,
            Entry::Item { id, label } => menu.append(&MenuItem::with_id(
                app,
                id,
                literal(label),
                true,
                None::<&str>,
            )?)?,
            Entry::Separator => menu.append(&PredefinedMenuItem::separator(app)?)?,
        }
    }
    Ok(menu)
}

fn rebuild(app: &AppHandle, state: &TrayState) -> bool {
    // Again until it shows what holds now: threads that rebuild together may end in any order.
    loop {
        let entries = state.entries();
        if state.shown.lock().unwrap().as_ref() == Some(&entries) {
            return true;
        }
        let Some(tray) = app.tray_by_id(TRAY_ID) else {
            return false;
        };
        if !build_menu(app, &entries).is_ok_and(|menu| tray.set_menu(Some(menu)).is_ok()) {
            return false;
        }
        *state.shown.lock().unwrap() = Some(entries);
    }
}

pub fn install(app: &App) -> tauri::Result<()> {
    let state = app.state::<TrayState>();
    let remembered = app.state::<ShellSettings>().get(LABELS_SETTING);
    *state.labels.lock().unwrap() = TrayLabels::from_value(&remembered);
    let entries = state.entries();
    let menu = build_menu(app, &entries)?;
    *state.shown.lock().unwrap() = Some(entries);
    TrayIconBuilder::with_id(TRAY_ID)
        .icon(base_icon())
        .tooltip("KohakuTerrarium")
        .menu(&menu)
        .show_menu_on_left_click(false)
        .on_menu_event(|app, event| {
            let id = event.id.as_ref();
            match id {
                "show" => window::focus(app),
                "restart-backend" => {
                    let app = app.clone();
                    std::thread::spawn(move || {
                        let _ = backend::restart(&app);
                    });
                }
                "diagnostics" => {
                    let app = app.clone();
                    std::thread::spawn(move || {
                        let main = app.get_webview_window("main");
                        crate::runtime::diagnostics::export_interactive(&app, main.as_ref(), None);
                    });
                }
                "quit" => {
                    app.state::<ShellSettings>().begin_quit();
                    crate::leave::exit(app, 0);
                }
                other => {
                    let script = match (item_of(other), action_of(other)) {
                        (Some(item), _) => Some(item_script(item)),
                        (None, Some((kind, id))) => Some(action_script(kind, id)),
                        _ => None,
                    };
                    if let (Some(script), Some(main)) = (script, app.get_webview_window("main")) {
                        window::focus(app);
                        let _ = main.eval(script);
                    }
                }
            }
        })
        .on_tray_icon_event(|tray, event| {
            if let TrayIconEvent::Enter { .. } = event {
                let app = tray.app_handle().clone();
                std::thread::spawn(move || crate::runtime::refresh_tray_line(&app));
            }
            if let TrayIconEvent::Click {
                button: MouseButton::Left,
                button_state: MouseButtonState::Up,
                ..
            } = event
            {
                let app = tray.app_handle();
                window::focus(app);
                if let Some(main) = app.get_webview_window("main") {
                    let _ = main.eval(FOCUS_ATTENTION_SCRIPT);
                }
            }
        })
        .build(app)?;
    Ok(())
}

#[tauri::command]
pub fn get_close_to_tray(settings: State<ShellSettings>) -> bool {
    settings.close_to_tray()
}

#[tauri::command]
pub fn set_close_to_tray(settings: State<ShellSettings>, args: Args) -> bool {
    args.as_ref()
        .and_then(|values| values.first())
        .and_then(Value::as_bool)
        .is_some_and(|enabled| settings.set_close_to_tray(enabled))
}

/// Replaces the extension items in the tray menu with the `[{id, label}, …]` list given.
#[tauri::command]
pub fn set_tray_items(app: AppHandle, state: State<TrayState>, args: Args) -> bool {
    *state.extensions.lock().unwrap() = args
        .as_ref()
        .and_then(|values| values.first())
        .map(|value| sanitize_items(value, MAX_ITEMS))
        .unwrap_or_default();
    rebuild(&app, &state)
}

struct SessionsPayload {
    waiting: Vec<(String, String)>,
    sessions: Vec<(String, String)>,
    labels: Option<TrayLabels>,
}

fn parse_sessions_payload(model: Option<&Value>) -> SessionsPayload {
    let list = |key: &str| {
        model
            .and_then(|model| model.get(key))
            .map(|value| sanitize_items(value, MAX_SESSIONS))
            .unwrap_or_default()
    };
    let labels = model
        .and_then(|model| model.get("labels"))
        .map(TrayLabels::from_value);
    SessionsPayload {
        waiting: list("waiting"),
        sessions: list("sessions"),
        labels,
    }
}

/// Replaces the session entries with `{ waiting: [{id, label}], sessions: [{id, label}], labels?: {...} }`.
#[tauri::command]
pub fn set_tray_sessions(
    app: AppHandle,
    state: State<TrayState>,
    settings: State<ShellSettings>,
    args: Args,
) -> bool {
    let model = args.as_ref().and_then(|values| values.first());
    if let Some(labels) = model.and_then(|model| model.get("labels")) {
        if settings.get(LABELS_SETTING) != *labels {
            settings.set(LABELS_SETTING, labels.clone());
        }
    }
    let payload = parse_sessions_payload(model);
    state.apply_sessions(payload.waiting, payload.sessions, payload.labels);
    rebuild(&app, &state)
}

/// Show these waiting and other sessions in the tray menu.
pub fn set_sessions(
    app: &AppHandle,
    state: &TrayState,
    waiting: Vec<(String, String)>,
    sessions: Vec<(String, String)>,
) -> bool {
    state.apply_sessions(waiting, sessions, None);
    rebuild(app, state)
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;

    fn pairs(entries: &[(&str, &str)]) -> Vec<(String, String)> {
        entries
            .iter()
            .map(|(id, label)| (id.to_string(), label.to_string()))
            .collect()
    }

    fn ids(entries: &[Entry]) -> Vec<String> {
        entries
            .iter()
            .map(|entry| match entry {
                Entry::Item { id, .. } => id.clone(),
                Entry::Header(label) => format!("# {label}"),
                Entry::Separator => "-".into(),
            })
            .collect()
    }

    #[test]
    fn a_smaller_icon_is_the_mean_of_what_it_covers() {
        // Left half opaque red, right half transparent green.
        let row = [
            [200, 0, 0, 255],
            [100, 0, 0, 255],
            [0, 255, 0, 0],
            [0, 255, 0, 0],
        ];
        let full: Vec<u8> = (0..4).flat_map(|_| row.concat()).collect();
        assert_eq!(
            shrink(&full, 4, 2),
            [
                [150, 0, 0, 255],
                [0, 0, 0, 0],
                [150, 0, 0, 255],
                [0, 0, 0, 0]
            ]
            .concat()
        );
        assert_eq!(shrink(&full, 4, 1), [150, 0, 0, 127]);
    }

    #[test]
    fn the_dot_covers_the_top_right_corner_and_leaves_the_rest_alone() {
        let (w, h) = (32u32, 32u32);
        let mut rgba = vec![0x11u8; (w * h * 4) as usize];
        draw_badge(&mut rgba, w, h, Badge::Dot([0xdc, 0x26, 0x26]));
        let pixel = |x: u32, y: u32| &rgba[((y * w + x) * 4) as usize..][..4];
        assert_eq!(pixel(w - 5, 4), &[0xdc, 0x26, 0x26, 0xff]);
        assert_eq!(pixel(2, h - 2), &[0x11; 4]);
        assert_eq!(pixel(2, 2), &[0x11; 4]);
    }

    #[test]
    fn a_question_is_dark_on_amber_and_fills_an_overlay() {
        let mut rgba = vec![0u8; 16 * 16 * 4];
        draw_overlay(&mut rgba, 16, 16, Badge::Question);
        let count = |color: [u8; 3]| {
            let same = |pixel: &&[u8]| pixel[..3] == color;
            rgba.chunks(4).filter(same).count()
        };
        assert_eq!(count(ASKS_INK), 40);
        assert!(count(ASKS) > 140);
    }

    #[test]
    fn a_buffer_smaller_than_the_stated_size_is_left_untouched() {
        let mut rgba = vec![0x11u8; 16 * 16 * 4];
        draw_badge(&mut rgba, 32, 32, Badge::Dot([0xdc, 0x26, 0x26]));
        assert!(rgba.iter().all(|&byte| byte == 0x11));
        draw_badge(&mut rgba, 16, 16, Badge::Dot([0xdc, 0x26, 0x26]));
        assert!(rgba.contains(&0xdc));
    }

    #[test]
    fn page_items_are_trimmed_capped_and_deduplicated() {
        let value = json!([
            { "id": "a", "label": "  Pause bot  " },
            { "id": "a", "label": "again" },
            { "id": "", "label": "no id" },
            { "id": "b", "label": "   " },
            { "id": "c" },
            { "label": "no id key" },
            { "id": "d", "label": "x".repeat(200) },
            "not an object",
        ]);
        let items = sanitize_items(&value, MAX_ITEMS);
        assert_eq!(items.len(), 2);
        assert_eq!(items[0], ("a".to_string(), "Pause bot".to_string()));
        assert_eq!(items[1].1, format!("{}…", "x".repeat(MAX_LABEL - 1)));

        let many: Vec<Value> = (0..40)
            .map(|n| json!({ "id": format!("i{n}"), "label": "x" }))
            .collect();
        assert_eq!(
            sanitize_items(&Value::Array(many.clone()), MAX_ITEMS).len(),
            MAX_ITEMS
        );
        assert_eq!(
            sanitize_items(&Value::Array(many), MAX_SESSIONS).len(),
            MAX_SESSIONS
        );
        assert!(sanitize_items(&Value::Null, MAX_ITEMS).is_empty());
        assert!(sanitize_items(&json!({ "id": "a", "label": "b" }), MAX_ITEMS).is_empty());
        let long_id = json!([{ "id": "i".repeat(MAX_ID + 1), "label": "x" }]);
        assert!(sanitize_items(&long_id, MAX_ITEMS).is_empty());
    }

    #[test]
    fn only_prefixed_menu_ids_belong_to_extensions() {
        assert_eq!(item_of("ext:ext:pkg/bot"), Some("ext:pkg/bot"));
        assert_eq!(item_of("show"), None);
        assert_eq!(item_of("waiting:abc"), None);
    }

    #[test]
    fn built_in_menu_ids_name_what_the_page_should_do() {
        assert_eq!(action_of("waiting:s1"), Some(("session", "s1")));
        assert_eq!(action_of("session:s2"), Some(("session", "s2")));
        assert_eq!(action_of("new"), Some(("new", "")));
        assert_eq!(action_of("folder"), Some(("folder", "")));
        assert_eq!(action_of("hud"), Some(("hud", "")));
        assert_eq!(action_of("quit"), None);
        assert_eq!(action_of("ext:x"), None);
        assert_eq!(action_of("header"), None);
    }

    #[test]
    fn page_scripts_carry_ids_as_json_strings() {
        let script = item_script("pkg\"/x'\\");
        assert!(script.contains(TRAY_ITEM_EVENT));
        assert!(script.contains(r#"id: "pkg\"/x'\\""#));
        assert!(!script.contains("pkg\"/x"));

        let action = action_script("session", "a\"b");
        assert!(action.contains(TRAY_ACTION_EVENT));
        assert!(action.contains(r#"kind: "session""#));
        assert!(action.contains(r#"id: "a\"b""#));
    }

    #[test]
    fn an_empty_tray_still_offers_show_new_open_restart_and_quit() {
        let entries = layout_with(&[], &[], &[], "", &TrayLabels::default());
        assert_eq!(
            ids(&entries),
            [
                "show",
                "-",
                "new",
                "folder",
                "hud",
                "-",
                "restart-backend",
                "diagnostics",
                "-",
                "quit"
            ]
        );
    }

    #[test]
    fn the_backend_summary_sits_above_its_restart_entry() {
        let entries = layout_with(
            &[],
            &[],
            &[],
            "Backend: running - 612 MB",
            &TrayLabels::default(),
        );
        let ids = ids(&entries);
        let at = ids
            .iter()
            .position(|id| id == "# Backend: running - 612 MB")
            .unwrap();
        assert_eq!(ids[at + 1], "restart-backend");
    }

    #[test]
    fn sessions_waiting_for_the_user_come_first_and_are_not_listed_twice() {
        let waiting = pairs(&[("a", "Alpha")]);
        let sessions = pairs(&[("a", "Alpha"), ("b", "Beta")]);
        let entries = layout_with(
            &waiting,
            &sessions,
            &pairs(&[("pkg/x", "Pause")]),
            "",
            &TrayLabels::default(),
        );
        assert_eq!(
            ids(&entries),
            [
                "show",
                "-",
                "# Waiting for you",
                "waiting:a",
                "# Sessions",
                "session:b",
                "-",
                "new",
                "folder",
                "hud",
                "-",
                "ext:pkg/x",
                "-",
                "restart-backend",
                "diagnostics",
                "-",
                "quit"
            ]
        );
    }

    #[test]
    fn a_sessions_section_with_only_waiting_ones_has_no_empty_header() {
        let waiting = pairs(&[("a", "Alpha")]);
        let entries = layout_with(&waiting, &waiting, &[], "", &TrayLabels::default());
        assert!(!ids(&entries).contains(&"# Sessions".to_string()));
    }

    #[test]
    fn zh_cn_labels_translate_every_fixed_entry_and_backend_template() {
        let payload = json!({
            "waiting": [{ "id": "a", "label": "Alpha" }],
            "sessions": [{ "id": "a", "label": "Alpha" }, { "id": "b", "label": "Beta" }],
            "labels": {
                "show": "显示 KohakuTerrarium",
                "waiting": "等待你处理",
                "sessions": "会话",
                "newSession": "新会话",
                "openFolder": "将文件夹作为会话打开…",
                "toggleHud": "显示或隐藏智能体 HUD",
                "restartBackend": "重启后端",
                "exportDiagnostics": "导出诊断信息…",
                "quit": "退出",
                "backendRunning": "后端：运行中 - {mb} MB",
                "backendPhase": "后端：{phase}",
                "phaseRestarting": "重启中"
            }
        });
        let payload = parse_sessions_payload(Some(&payload));
        let state = TrayState::default();
        let initial_entries = state.entries();

        state.apply_sessions(payload.waiting, payload.sessions, payload.labels);
        state.apply_backend_status(Phase::Running, Some(612 * 1024 * 1024));
        let translated = state.entries();
        assert_ne!(translated, initial_entries);
        assert_eq!(
            translated,
            vec![
                item("show", "显示 KohakuTerrarium"),
                Entry::Separator,
                Entry::Header("等待你处理".into()),
                item("waiting:a", "Alpha"),
                Entry::Header("会话".into()),
                item("session:b", "Beta"),
                Entry::Separator,
                item("new", "新会话"),
                item("folder", "将文件夹作为会话打开…"),
                item("hud", "显示或隐藏智能体 HUD"),
                Entry::Separator,
                Entry::Header("后端：运行中 - 612 MB".into()),
                item("restart-backend", "重启后端"),
                item("diagnostics", "导出诊断信息…"),
                Entry::Separator,
                item("quit", "退出"),
            ]
        );

        state.apply_backend_status(Phase::Restarting, None);
        assert!(state
            .entries()
            .contains(&Entry::Header("后端：重启中".into())));

        // Session-only updates without `labels` keep the active localization.
        let next = parse_sessions_payload(Some(&json!({
            "waiting": [],
            "sessions": []
        })));
        assert!(next.labels.is_none());
        state.apply_sessions(next.waiting, next.sessions, next.labels);
        assert!(state.entries().contains(&item("quit", "退出")));
    }

    #[test]
    fn invalid_or_oversized_labels_fall_back_and_valid_ones_are_sanitized() {
        let exact_max = "x".repeat(MAX_UI_LABEL);
        let payload = json!({
            "waiting": [],
            "sessions": [],
            "labels": {
                "show": "  显示\n KohakuTerrarium \r\n ",
                "waiting": 123,
                "sessions": null,
                "newSession": "  \r\n  ",
                "openFolder": "x".repeat(MAX_UI_LABEL + 1),
                "toggleHud": exact_max,
                "restartBackend": true,
                "exportDiagnostics": {},
                "unknownKey": "ignored"
            }
        });
        let payload = parse_sessions_payload(Some(&payload));
        let labels = payload.labels.expect("labels object present");
        let defaults = TrayLabels::default();

        assert_eq!(labels.show, "显示 KohakuTerrarium");
        assert_eq!(labels.waiting, defaults.waiting);
        assert_eq!(labels.sessions, defaults.sessions);
        assert_eq!(labels.new_session, defaults.new_session);
        assert_eq!(labels.open_folder, defaults.open_folder);
        assert_eq!(labels.toggle_hud, "x".repeat(MAX_UI_LABEL));
        assert_eq!(labels.restart_backend, defaults.restart_backend);
        assert_eq!(labels.export_diagnostics, defaults.export_diagnostics);
        assert_eq!(labels.quit, defaults.quit);
        assert_eq!(labels.backend_running, defaults.backend_running);
        assert_eq!(labels.backend_phase, defaults.backend_phase);

        assert_eq!(TrayLabels::from_value(&Value::Null), defaults);
    }
}
