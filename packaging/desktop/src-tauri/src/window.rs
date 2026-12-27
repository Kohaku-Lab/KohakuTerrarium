//! The single main window and its navigation policy.

use tauri::webview::{Color, PageLoadEvent};
use tauri::{App, AppHandle, Manager, WebviewUrl, WebviewWindow, WebviewWindowBuilder};

use crate::backend::Backend;
use crate::chrome;
use crate::material::{self, Material};
use crate::navigation::{is_backend_resource, is_internal, is_openable, RETURN_TO_APP};
use crate::os::image;
use crate::popout;
use crate::settings::ShellSettings;
use crate::smoke;

/// Keeps the native caption in step with the light or dark mode chosen in the page.
///
/// The theme of the window is also what the page reads as that of the system. So while the
/// page follows the system, the window has to do the same.
pub const THEME_SYNC: &str = r#"(() => {
  if (window.top !== window || location.hostname !== "127.0.0.1") return;
  const invoke = window.__TAURI_INTERNALS__ && window.__TAURI_INTERNALS__.invoke;
  if (!invoke) return;
  let last;
  const sync = () => {
    const theme = document.documentElement.dataset.chosenTheme;
    if (!theme || theme === last) return;
    last = theme;
    invoke("set_desktop_theme", { args: [theme] }).catch(() => {});
  };
  const start = () => {
    new MutationObserver(sync).observe(document.documentElement, {
      attributes: true,
      attributeFilter: ["data-chosen-theme"],
    });
    sync();
  };
  if (document.documentElement) start();
  else document.addEventListener("DOMContentLoaded", start, { once: true });
})();"#;

/// Argument the login entry carries, so a start at login can stay in the tray.
pub const BACKGROUND_FLAG: &str = "--background";

/// Whether this launch should leave the window hidden: the user asked for it and it is a login start.
pub fn starts_hidden(arguments: &[String], wanted: bool) -> bool {
    wanted && arguments.iter().any(|argument| argument == BACKGROUND_FLAG)
}

fn bootstrap_script(url: &tauri::Url, port: u16, token: &str) -> Option<String> {
    if url.as_str() != crate::backend::bootstrap_url(port) {
        return None;
    }
    let destination = serde_json::to_string(&crate::backend::launch_url(port, token)).ok()?;
    Some(format!("location.replace({destination})"))
}

pub fn create(app: &App) -> tauri::Result<()> {
    let arguments: Vec<String> = std::env::args().skip(1).collect();
    let hidden = starts_hidden(
        &arguments,
        app.state::<ShellSettings>().get_bool("startHidden"),
    );
    let material = material::resolve(
        &app.state::<ShellSettings>()
            .get_text("windowMaterial")
            .unwrap_or_default(),
        material::windows_build(),
    );
    app.manage(material);
    let navigation = app.handle().clone();
    let page_load = app.handle().clone();
    let page = if crate::development::active() {
        "__kt_desktop_boot"
    } else {
        "index.html"
    };
    let builder = WebviewWindowBuilder::new(app, "main", WebviewUrl::App(page.into()))
        .title(if crate::development::active() {
            "KohakuTerrarium Development"
        } else {
            "KohakuTerrarium"
        })
        .inner_size(1280.0, 800.0)
        .min_inner_size(800.0, 500.0)
        .prevent_overflow()
        .center()
        .transparent(material != Material::None)
        .background_color(if material == Material::None {
            chrome::ground(chrome::opens_dark(app.handle()))
        } else {
            Color(0, 0, 0, 0)
        })
        .initialization_script(THEME_SYNC)
        .initialization_script(material::page_script(material).unwrap_or_default())
        .initialization_script(if crate::development::active() {
            crate::development::READY_SCRIPT
        } else {
            ""
        })
        .on_navigation(move |url| {
            let port = navigation.state::<Backend>().port();
            if is_internal(url, port) {
                return true;
            }
            if is_openable(url.as_str()) {
                image::open(&navigation, url.as_str());
            }
            false
        })
        .visible(smoke::output_path().is_none() && !hidden)
        .on_page_load(move |window, payload| {
            if !matches!(payload.event(), PageLoadEvent::Finished) {
                return;
            }
            let backend = page_load.state::<Backend>();
            if crate::development::active() {
                if payload.url().path() == "/__kt_desktop_boot" {
                    backend.mark_shell_loaded();
                }
                return;
            }
            if is_backend_resource(payload.url(), backend.port()) {
                let _ = window.eval(RETURN_TO_APP);
                return;
            }
            if let (Some(port), Some(token)) = (backend.port(), backend.token()) {
                if let Some(script) = bootstrap_script(payload.url(), port, &token) {
                    let _ = window.eval(script);
                    return;
                }
            }
            if payload.url().host_str() == Some("127.0.0.1") {
                backend.mark_page_loaded();
                if smoke::output_path().is_none() && backend.claim_popout_restore() {
                    let app = page_load.clone();
                    std::thread::spawn(move || popout::restore(&app));
                }
            } else {
                backend.mark_shell_loaded();
            }
        });
    #[cfg(windows)]
    let builder = crate::page_drop::prepare(builder);
    let window = builder.build()?;
    #[cfg(windows)]
    crate::page_drop::listen(&window)?;
    material::apply(&window, material);
    if hidden {
        page_is_seen(&window, false);
    }
    Ok(())
}

/// Tell the page whether its window is on the screen: a page nobody sees draws nothing and
/// asks less. WebView2 follows a minimized window by itself, not a hidden one.
#[cfg_attr(not(windows), allow(unused_variables))]
fn page_is_seen(window: &WebviewWindow, seen: bool) {
    #[cfg(windows)]
    let _ = window.with_webview(move |webview| {
        // SAFETY: the controller belongs to this live view, on the thread that made it.
        let _ = unsafe { webview.controller().SetIsVisible(seen) };
    });
}

/// Take `window` off the screen; the app goes on in the tray.
pub fn hide(window: &WebviewWindow) {
    let _ = window.hide();
    page_is_seen(window, false);
}

/// Bring `window` to the front, from wherever it is.
pub fn show(window: &WebviewWindow) {
    page_is_seen(window, true);
    let _ = window.unminimize();
    let _ = window.show();
    let _ = window.set_focus();
}

/// Every size of the app icon for the title bar and the taskbar, which would otherwise
/// scale a single one.
#[cfg(target_os = "linux")]
pub fn use_icons_of_every_size() {
    use gtk::gdk_pixbuf::Pixbuf;
    const SIZES: [&[u8]; 7] = [
        include_bytes!("../../../icons/hicolor/16x16.png"),
        include_bytes!("../../../icons/hicolor/22x22.png"),
        include_bytes!("../../../icons/hicolor/24x24.png"),
        include_bytes!("../../../icons/hicolor/32x32.png"),
        include_bytes!("../../../icons/hicolor/48x48.png"),
        include_bytes!("../../../icons/hicolor/64x64.png"),
        include_bytes!("../../../icons/hicolor/128x128.png"),
    ];
    let icons: Vec<Pixbuf> = SIZES
        .iter()
        .filter_map(|png| Pixbuf::from_read(std::io::Cursor::new(*png)).ok())
        .collect();
    gtk::Window::set_default_icon_list(&icons);
}

pub fn focus(app: &AppHandle) {
    if let Some(window) = app.get_webview_window("main") {
        show(&window);
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn arguments(list: &[&str]) -> Vec<String> {
        list.iter().map(|text| text.to_string()).collect()
    }

    #[test]
    fn launch_token_is_only_passed_to_the_exact_backend_bootstrap_document() {
        let url = tauri::Url::parse(&crate::backend::bootstrap_url(8002)).unwrap();
        assert_eq!(
            bootstrap_script(&url, 8002, "secret"),
            Some("location.replace(\"http://127.0.0.1:8002/?kt_launch=secret\")".into())
        );
        for wrong in [
            "http://127.0.0.1:8001/healthz",
            "http://localhost:8002/healthz",
            "http://foreign.test:8002/healthz",
            "https://127.0.0.1:8002/healthz",
            "http://127.0.0.1:8002/healthz?next=evil",
            "http://127.0.0.1:8002/healthz#fragment",
            "http://user@127.0.0.1:8002/healthz",
            "http://127.0.0.1:8002/",
        ] {
            assert!(bootstrap_script(&tauri::Url::parse(wrong).unwrap(), 8002, "secret").is_none());
        }
    }

    #[test]
    fn a_login_start_stays_hidden_only_when_the_user_asked_for_it() {
        let login = arguments(&["--background"]);
        assert!(starts_hidden(&login, true));
        assert!(!starts_hidden(&login, false));
    }

    #[test]
    fn a_start_the_user_made_always_shows_the_window() {
        assert!(!starts_hidden(&[], true));
        assert!(!starts_hidden(
            &arguments(&["C:\\work\\chat.kohakutr"]),
            true
        ));
        assert!(!starts_hidden(&arguments(&["--background-ish"]), true));
    }
}
