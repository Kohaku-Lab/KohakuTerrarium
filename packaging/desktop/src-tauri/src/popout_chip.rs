//! Windows: the small window that follows the pointer while a tab is dragged outside the main
//! window.

use std::sync::{Mutex, OnceLock};
use std::time::Duration;

use serde_json::Value;
use tauri::webview::PageLoadEvent;
use tauri::{
    AppHandle, LogicalSize, Manager, PhysicalPosition, WebviewUrl, WebviewWindow,
    WebviewWindowBuilder,
};
use url::Url;

use crate::popout::CHIP_LABEL as LABEL;
use crate::popout_drag::{button_down, hide_window, show_without_focus};

const POLL: Duration = Duration::from_millis(10);
/// Follow ticks at which the chip is painted again, since the blank page committing late drops
/// the paints made before it.
const REPAINT_TICKS: [u32; 2] = [5, 15];

/// Defines `window.__ktChip(spec)` on the blank chip page once; the first call builds the chip
/// (inline CSS and two spans) and every call sets its title and style.
const CHIP_SCRIPT: &str = r#"if (!window.__ktChip) window.__ktChip = function (spec) {
  if (!spec) return;
  var chip = document.getElementById("chip");
  if (!chip) {
    var css = document.createElement("style");
    css.textContent = "html, body { margin: 0; padding: 0; background: transparent; overflow: hidden; }"
      + " #chip { display: flex; align-items: center; gap: 6px; box-sizing: border-box; width: 100vw; height: 100vh; padding: 0 10px; overflow: hidden; white-space: nowrap; }"
      + " #icon { display: none; flex: none; width: 14px; height: 14px; background-color: currentColor; -webkit-mask-position: center; -webkit-mask-repeat: no-repeat; -webkit-mask-size: contain; }"
      + " #label { flex: 1 1 auto; min-width: 0; overflow: hidden; text-overflow: ellipsis; }";
    (document.head || document.documentElement).appendChild(css);
    chip = document.createElement("div");
    chip.id = "chip";
    chip.innerHTML = '<span id="icon"></span><span id="label"></span>';
    (document.body || document.documentElement).appendChild(chip);
  }
  var icon = document.getElementById("icon");
  var style = spec.style || {};
  document.getElementById("label").textContent = spec.title == null ? "" : String(spec.title);
  if (style.background != null) chip.style.setProperty("background", style.background);
  if (style.color != null) chip.style.setProperty("color", style.color);
  if (style.border != null) chip.style.setProperty("border", style.border);
  if (style.radius != null) chip.style.setProperty("border-radius", style.radius);
  if (style.font != null) chip.style.setProperty("font", style.font);
  if (style.iconMask) {
    icon.style.display = "block";
    icon.style.setProperty("-webkit-mask-image", style.iconMask);
    icon.style.setProperty("mask-image", style.iconMask);
    if (style.iconColor != null) icon.style.setProperty("background-color", style.iconColor);
  } else {
    icon.style.display = "none";
  }
};
"#;

/// What a chip spec asks for besides `title` and `style`.
#[derive(Debug, Clone, PartialEq)]
struct ChipSpec {
    visible: bool,
    size: (f64, f64),
    grab: (f64, f64),
}

/// The fields of a chip spec, when all of them are there and sensible.
fn parse_spec(value: &Value) -> Option<ChipSpec> {
    let number = |key: &str| {
        value
            .get(key)
            .and_then(Value::as_f64)
            .filter(|n| n.is_finite())
    };
    let visible = value.get("visible")?.as_bool()?;
    value.get("title")?.as_str()?;
    let width = number("width").filter(|w| *w > 0.0)?;
    let height = number("height").filter(|h| *h > 0.0)?;
    let grab_x = number("grabX")?;
    let grab_y = number("grabY")?;
    Some(ChipSpec {
        visible,
        size: (width, height),
        grab: (grab_x, grab_y),
    })
}

/// The chip window's outer top-left in physical pixels: the cursor minus the grab point (CSS
/// pixels from the tab's top-left corner) scaled to physical pixels.
fn chip_position(cursor: (f64, f64), grab: (f64, f64), scale: f64) -> (i32, i32) {
    (
        (cursor.0 - grab.0 * scale).round() as i32,
        (cursor.1 - grab.1 * scale).round() as i32,
    )
}

/// The chip window's page: blank; `paint` builds the chip into it.
fn chip_url() -> Option<Url> {
    Url::parse("about:blank").ok()
}

/// Script that paints `spec` onto the chip page, defining the chip first if the page lacks it.
fn paint_script(spec: &Value) -> String {
    format!("{CHIP_SCRIPT}window.__ktChip({spec});")
}

/// What the chip keeps between calls.
#[derive(Default)]
struct Chip {
    /// Whether the caller asked for the chip to be shown.
    visible: bool,
    /// Bumped on every call, so an older follow thread stops.
    token: u64,
    /// The latest spec, as handed to the page.
    spec: Option<Value>,
}

fn chip() -> &'static Mutex<Chip> {
    static CHIP: OnceLock<Mutex<Chip>> = OnceLock::new();
    CHIP.get_or_init(Default::default)
}

/// The chip window, created hidden if it does not exist yet. A build that loses the label to a
/// concurrent call takes the window that call made instead.
fn ensure(app: &AppHandle) -> Option<WebviewWindow> {
    if let Some(window) = app.get_webview_window(LABEL) {
        return Some(window);
    }
    let url = chip_url()?;
    let builder = WebviewWindowBuilder::new(app, LABEL, WebviewUrl::External(url))
        .title(LABEL)
        .inner_size(120.0, 32.0)
        .transparent(true)
        .decorations(false)
        .shadow(false)
        .resizable(false)
        .always_on_top(true)
        .skip_taskbar(true)
        .focused(false)
        .focusable(false)
        .visible(false)
        .on_page_load(|window, payload| {
            if matches!(payload.event(), PageLoadEvent::Finished) {
                page_loaded(&window);
            }
        });
    let window = match builder.build() {
        Ok(window) => window,
        Err(error) => match app.get_webview_window(LABEL) {
            Some(window) => window,
            None => {
                eprintln!("the drag chip window could not open: {error}");
                return None;
            }
        },
    };
    let _ = window.set_ignore_cursor_events(true);
    Some(window)
}

/// Paints `spec` onto the chip page.
fn paint(window: &WebviewWindow, spec: &Value) {
    let _ = window.eval(paint_script(spec));
}

/// Repaints the latest spec when the chip page (re)loads, since a load drops earlier paints.
fn page_loaded(window: &WebviewWindow) {
    let spec = chip().lock().unwrap().spec.clone();
    if let Some(spec) = spec {
        paint(window, &spec);
    }
}

/// Places the chip under the cursor, shows it without taking focus, and follows the pointer
/// until the chip is hidden or the mouse button is released.
fn show(app: &AppHandle, window: &WebviewWindow, spec: &ChipSpec, token: u64) {
    let Ok(scale) = window.scale_factor() else {
        return;
    };
    if let Ok(cursor) = app.cursor_position() {
        let (x, y) = chip_position((cursor.x, cursor.y), spec.grab, scale);
        let _ = window.set_position(PhysicalPosition::new(x, y));
    }
    show_without_focus(window);
    let (current, visible) = {
        let chip = chip().lock().unwrap();
        (chip.token, chip.visible)
    };
    if current != token && !visible {
        hide_window(window);
    }
    let app = app.clone();
    let grab = spec.grab;
    std::thread::spawn(move || follow(app, token, grab));
}

fn follow(app: AppHandle, token: u64, grab: (f64, f64)) {
    for tick in 1u32.. {
        std::thread::sleep(POLL);
        if chip().lock().unwrap().token != token {
            break;
        }
        if !button_down() {
            hide(&app);
            break;
        }
        let Some(window) = app.get_webview_window(LABEL) else {
            break;
        };
        if REPAINT_TICKS.contains(&tick) {
            let spec = chip().lock().unwrap().spec.clone();
            if let Some(spec) = spec {
                paint(&window, &spec);
            }
        }
        let Ok(scale) = window.scale_factor() else {
            continue;
        };
        let Ok(cursor) = app.cursor_position() else {
            continue;
        };
        let (x, y) = chip_position((cursor.x, cursor.y), grab, scale);
        let _ = window.set_position(PhysicalPosition::new(x, y));
    }
}

/// Hides the chip and stops its follow thread.
pub fn hide(app: &AppHandle) -> bool {
    {
        let mut chip = chip().lock().unwrap();
        chip.visible = false;
        chip.token += 1;
    }
    if let Some(window) = app.get_webview_window(LABEL) {
        hide_window(&window);
    }
    true
}

/// Destroys the chip window, if one exists, so it cannot keep the app alive after the main
/// window is gone.
pub fn close(app: &AppHandle) {
    {
        let mut chip = chip().lock().unwrap();
        chip.visible = false;
        chip.token += 1;
    }
    if let Some(window) = app.get_webview_window(LABEL) {
        let _ = window.destroy();
    }
}

/// Applies one `popout_chip` call: a spec shows, moves or preheats the chip; `None` hides it.
pub fn apply(app: &AppHandle, spec: Option<&Value>) -> bool {
    let Some(value) = spec.filter(|value| !value.is_null()) else {
        return hide(app);
    };
    let Some(spec) = parse_spec(value) else {
        return false;
    };
    let Some(window) = ensure(app) else {
        return false;
    };
    let token = {
        let mut chip = chip().lock().unwrap();
        chip.spec = Some(value.clone());
        chip.visible = spec.visible;
        chip.token += 1;
        chip.token
    };
    let _ = window.set_size(LogicalSize::new(spec.size.0, spec.size.1));
    paint(&window, value);
    if !spec.visible {
        hide_window(&window);
        return true;
    }
    show(app, &window, &spec, token);
    true
}

#[cfg(test)]
mod tests {
    use serde_json::json;

    use super::*;

    #[test]
    fn a_chip_position_is_the_cursor_minus_the_scaled_grab_point() {
        assert_eq!(chip_position((500.0, 300.0), (40.0, 12.0), 1.0), (460, 288));
        assert_eq!(chip_position((500.0, 300.0), (40.0, 12.0), 2.0), (420, 276));
        assert_eq!(chip_position((10.5, 0.0), (0.0, 0.0), 1.0), (11, 0));
    }

    #[test]
    fn a_spec_needs_its_title_and_finite_numbers() {
        let spec = json!({
            "visible": true, "title": "notes", "width": 140.0, "height": 32.0,
            "grabX": 40.0, "grabY": 12.0, "style": { "background": "#fff" }
        });
        assert_eq!(
            parse_spec(&spec),
            Some(ChipSpec {
                visible: true,
                size: (140.0, 32.0),
                grab: (40.0, 12.0),
            })
        );
        assert!(parse_spec(&json!({
            "visible": false, "title": "", "width": 1, "height": 1, "grabX": 0, "grabY": 0
        }))
        .is_some());
        assert_eq!(
            parse_spec(&json!({ "title": "x", "width": 1, "height": 1, "grabX": 0, "grabY": 0 })),
            None
        );
        assert_eq!(
            parse_spec(
                &json!({ "visible": true, "width": 1, "height": 1, "grabX": 0, "grabY": 0 })
            ),
            None
        );
        assert_eq!(
            parse_spec(&json!({
                "visible": true, "title": "x", "width": 0, "height": 1, "grabX": 0, "grabY": 0
            })),
            None
        );
        assert_eq!(
            parse_spec(&json!({
                "visible": true, "title": "x", "width": 1, "height": 1, "grabX": "0", "grabY": 0
            })),
            None
        );
        assert_eq!(parse_spec(&json!("not an object")), None);
    }

    #[test]
    fn every_paint_defines_the_chip_before_painting_into_a_blank_page() {
        assert_eq!(chip_url().map(String::from).as_deref(), Some("about:blank"));
        let spec = json!({ "title": "a \"quoted\" </script> title" });
        let script = paint_script(&spec);
        assert!(script.starts_with("if (!window.__ktChip) window.__ktChip = function (spec) {"));
        assert!(script.ends_with(&format!("window.__ktChip({spec});")));
        assert!(script.contains(r#"\"quoted\""#));
    }
}
