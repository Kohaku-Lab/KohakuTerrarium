//! Windows: follows a session window dragged by its title bar over the main window.

use std::collections::HashSet;
use std::sync::{Mutex, OnceLock};
use std::time::Duration;

use serde_json::json;
use tauri::{AppHandle, Manager, WebviewWindow};
use windows_sys::Win32::UI::Input::KeyboardAndMouse::{GetAsyncKeyState, VK_LBUTTON, VK_RBUTTON};
use windows_sys::Win32::UI::WindowsAndMessaging::{
    GetSystemMetrics, GetWindowLongPtrW, SetLayeredWindowAttributes, SetWindowLongPtrW, ShowWindow,
    GWL_EXSTYLE, LWA_ALPHA, SM_SWAPBUTTON, SW_HIDE, SW_SHOWNOACTIVATE, WS_EX_LAYERED,
};

use crate::popout::{self, Frame, Hover, PopoutRegistry};

/// Page event that follows a dragged session window's pointer over the main window.
const HOVER_EVENT: &str = "kt:desktop-popout-hover";
/// Page event that hands a dragged session window's release point to the main window.
const RELEASE_EVENT: &str = "kt:desktop-popout-release";
const POLL: Duration = Duration::from_millis(30);
/// Window alpha while a dragged session window is offered to the main window (about 45%).
const GHOST_ALPHA: u8 = 115;
const FULL_ALPHA: u8 = 255;

/// What the threads and the ghost state remember per session window.
#[derive(Default)]
struct Tracked {
    /// Labels with a drag-tracking thread running.
    following: HashSet<String>,
    /// Labels of the windows whose WS_EX_LAYERED style was added by `set_ghost`.
    layered: HashSet<String>,
}

fn tracked() -> &'static Mutex<Tracked> {
    static TRACKED: OnceLock<Mutex<Tracked>> = OnceLock::new();
    TRACKED.get_or_init(Default::default)
}

pub(crate) fn button_down() -> bool {
    // SAFETY: `GetSystemMetrics` and `GetAsyncKeyState` only read system state.
    unsafe {
        let key = if GetSystemMetrics(SM_SWAPBUTTON) != 0 {
            VK_RBUTTON
        } else {
            VK_LBUTTON
        };
        GetAsyncKeyState(i32::from(key)) < 0
    }
}

/// The window's outer position and logical inner size, when they can be read.
fn frame_of(window: &WebviewWindow) -> Option<Frame> {
    let position = window.outer_position().ok()?;
    let size = window.inner_size().ok()?;
    let scale = window.scale_factor().ok()?;
    Some(Frame {
        position: (position.x, position.y),
        size: popout::logical_size((size.width, size.height), scale),
    })
}

/// Starts following the session window `label` while the left button is held, as when the
/// user drags its title bar; a window moved by the program is not followed.
pub fn moved(app: &AppHandle, label: &str) {
    if !button_down() {
        return;
    }
    let Some(scope) = app.state::<PopoutRegistry>().scope_of(label) else {
        return;
    };
    if !tracked()
        .lock()
        .unwrap()
        .following
        .insert(label.to_string())
    {
        return;
    }
    let app = app.clone();
    let label = label.to_string();
    std::thread::spawn(move || follow(app, label, scope));
}

fn follow(app: AppHandle, label: String, scope: String) {
    let before = app
        .get_webview_window(&label)
        .and_then(|window| frame_of(&window));
    let mut hover = Hover::default();
    let mut resizing = false;
    loop {
        std::thread::sleep(POLL);
        let Some(window) = app.get_webview_window(&label) else {
            notify_hover(&app, &scope, None);
            break;
        };
        let current = frame_of(&window);
        if !resizing && popout::resized(before, current) {
            resizing = true;
            hover = Hover::default();
            notify_hover(&app, &scope, None);
        }
        let point = main_point(&app);
        if button_down() {
            if !resizing {
                if let Some(point) = hover.notice(point) {
                    notify_hover(&app, &scope, point);
                }
            }
            continue;
        }
        match popout::release_point(before, current, point) {
            Some((x, y)) => popout::notify_main(
                &app,
                RELEASE_EVENT,
                json!({ "scope": scope, "x": x, "y": y }),
            ),
            None => notify_hover(&app, &scope, None),
        }
        set_ghost(&window, false);
        break;
    }
    tracked().lock().unwrap().following.remove(&label);
    tracked().lock().unwrap().layered.remove(&label);
}

/// Tells the main window where the pointer is over it (`None`: it is no longer over it).
fn notify_hover(app: &AppHandle, scope: &str, point: Option<(f64, f64)>) {
    let (x, y) = match point {
        Some((x, y)) => (Some(x), Some(y)),
        None => (None, None),
    };
    popout::notify_main(app, HOVER_EVENT, json!({ "scope": scope, "x": x, "y": y }));
}

/// The pointer over the main window's client area in CSS pixels, when the main window is
/// visible and the pointer is inside it.
fn main_point(app: &AppHandle) -> Option<(f64, f64)> {
    let main = app.get_webview_window("main")?;
    if !main.is_visible().unwrap_or(false) || main.is_minimized().unwrap_or(true) {
        return None;
    }
    let cursor = app.cursor_position().ok()?;
    let origin = main.inner_position().ok()?;
    let size = main.inner_size().ok()?;
    let scale = main.scale_factor().ok()?;
    popout::client_point(
        (cursor.x, cursor.y),
        (origin.x, origin.y),
        (size.width, size.height),
        scale,
    )
}

/// Makes `window` translucent (about 45%) or solid again through its layered-window alpha.
/// The lock is only taken for the set operation, never across the Win32 calls.
pub fn set_ghost(window: &WebviewWindow, ghosted: bool) -> bool {
    let Ok(hwnd) = window.hwnd() else {
        return false;
    };
    let label = window.label().to_string();
    // SAFETY: `hwnd` is this window's handle; the style and alpha calls only take it and
    // scalars, and `SetLayeredWindowAttributes` takes effect on the window's layered style.
    unsafe {
        let style = GetWindowLongPtrW(hwnd.0 as _, GWL_EXSTYLE);
        if ghosted {
            if (style & WS_EX_LAYERED as isize) == 0 {
                SetWindowLongPtrW(hwnd.0 as _, GWL_EXSTYLE, style | WS_EX_LAYERED as isize);
                tracked().lock().unwrap().layered.insert(label);
            }
            return SetLayeredWindowAttributes(hwnd.0 as _, 0, GHOST_ALPHA, LWA_ALPHA) != 0;
        }
        if tracked().lock().unwrap().layered.remove(&label) {
            SetWindowLongPtrW(hwnd.0 as _, GWL_EXSTYLE, style & !(WS_EX_LAYERED as isize));
            return true;
        }
        (style & WS_EX_LAYERED as isize) != 0
            && SetLayeredWindowAttributes(hwnd.0 as _, 0, FULL_ALPHA, LWA_ALPHA) != 0
    }
}

/// Shows the window without activating it, so the main window keeps its pointer capture.
pub(crate) fn show_without_focus(window: &WebviewWindow) {
    let Ok(hwnd) = window.hwnd() else {
        return;
    };
    // SAFETY: `hwnd` is this window's handle; `ShowWindow` only changes its visibility.
    unsafe {
        ShowWindow(hwnd.0 as _, SW_SHOWNOACTIVATE);
    }
}

/// Hides a window shown by `show_without_focus`. Tauri's own `hide` does nothing there, since
/// Tauri still records the window as hidden.
pub(crate) fn hide_window(window: &WebviewWindow) {
    let Ok(hwnd) = window.hwnd() else {
        return;
    };
    // SAFETY: `hwnd` is this window's handle; `ShowWindow` only changes its visibility.
    unsafe {
        ShowWindow(hwnd.0 as _, SW_HIDE);
    }
}
