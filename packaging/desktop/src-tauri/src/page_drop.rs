//! Files dropped on the main window on Windows, received through the page.
//!
//! Tauri's own drop handler replaces the WebView2 drop target, and with it every HTML5 drag
//! inside the page. Here the page keeps its drop target: a script reports file drags as
//! [`crate::files::DROP_EVENT`] and posts the dropped files, whose paths WebView2 tells the shell.

use serde::Deserialize;
use tauri::{AppHandle, DragDropEvent, Manager, PhysicalPosition, Wry};
use tauri::{Url, WebviewWindow, WebviewWindowBuilder};
use webview2_com::Microsoft::Web::WebView2::Win32::{
    ICoreWebView2, ICoreWebView2File, ICoreWebView2WebMessageReceivedEventArgs,
    ICoreWebView2WebMessageReceivedEventArgs2,
};
use webview2_com::{take_pwstr, WebMessageReceivedEventHandler};
use windows_core::{Interface, PWSTR};

use crate::backend::Backend;
use crate::files;
use crate::navigation::is_internal;

const PAGE_SCRIPT: &str = include_str!("page_drop.js");

#[derive(Debug, Deserialize, PartialEq)]
struct Point {
    x: f64,
    y: f64,
}

#[derive(Deserialize)]
struct Message {
    #[serde(rename = "ktFileDrop")]
    point: Point,
}

/// The drop position in a posted web message, or `None` for every other message.
fn drop_point(message: &str) -> Option<Point> {
    serde_json::from_str::<Message>(message)
        .ok()
        .map(|message| message.point)
}

/// Leaves drags to the page and adds the script that reports file drags.
pub fn prepare<'a, M: Manager<Wry>>(
    builder: WebviewWindowBuilder<'a, Wry, M>,
) -> WebviewWindowBuilder<'a, Wry, M> {
    builder
        .disable_drag_drop_handler()
        .initialization_script_for_all_frames(PAGE_SCRIPT)
}

/// Delivers the paths of the files the page of `window` posts after a drop.
pub fn listen(window: &WebviewWindow) -> tauri::Result<()> {
    let app = window.app_handle().clone();
    let label = window.label().to_string();
    window.with_webview(move |webview| {
        let added = unsafe { webview.controller().CoreWebView2() }
            .and_then(|core| unsafe { add_listener(&core, app, label) });
        if let Err(error) = added {
            eprintln!("file drops are unavailable: {error}");
        }
    })
}

unsafe fn add_listener(
    core: &ICoreWebView2,
    app: AppHandle,
    label: String,
) -> windows_core::Result<()> {
    let handler = WebMessageReceivedEventHandler::create(Box::new(move |_, args| {
        let Some(args) = args else {
            return Ok(());
        };
        match unsafe { dropped(&args, app.state::<Backend>().port()) } {
            Ok(Some(drop)) => {
                if let Some(window) = app.get_webview_window(&label) {
                    let _ = window.eval(files::script(&files::detail(&drop)));
                }
            }
            Ok(None) => {}
            Err(error) => eprintln!("a file drop could not be read: {error}"),
        }
        Ok(())
    }));
    let mut token = 0;
    unsafe { core.add_WebMessageReceived(&handler, &mut token) }
}

/// The file drop `args` carries, if the app page on the backend `port` posted one.
unsafe fn dropped(
    args: &ICoreWebView2WebMessageReceivedEventArgs,
    port: Option<u16>,
) -> windows_core::Result<Option<DragDropEvent>> {
    let mut message = PWSTR::null();
    if unsafe { args.TryGetWebMessageAsString(&mut message) }.is_err() {
        return Ok(None);
    }
    let Some(point) = drop_point(&take_pwstr(message)) else {
        return Ok(None);
    };
    let mut source = PWSTR::null();
    unsafe { args.Source(&mut source) }?;
    if !Url::parse(&take_pwstr(source)).is_ok_and(|url| is_internal(&url, port)) {
        return Ok(None);
    }
    let objects = unsafe {
        args.cast::<ICoreWebView2WebMessageReceivedEventArgs2>()?
            .AdditionalObjects()
    }?;
    let mut count = 0;
    unsafe { objects.Count(&mut count) }?;
    let mut paths = Vec::new();
    for index in 0..count {
        let file: ICoreWebView2File = unsafe { objects.GetValueAtIndex(index) }?.cast()?;
        let mut path = PWSTR::null();
        unsafe { file.Path(&mut path) }?;
        let path = take_pwstr(path);
        if !path.is_empty() {
            paths.push(path.into());
        }
    }
    Ok(Some(DragDropEvent::Drop {
        paths,
        position: PhysicalPosition::new(point.x, point.y),
    }))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn only_a_file_drop_message_has_a_drop_point() {
        assert_eq!(
            drop_point(r#"{"ktFileDrop":{"x":120.5,"y":40}}"#),
            Some(Point { x: 120.5, y: 40.0 })
        );
        for other in [
            r#"{"cmd":"plugin:event|listen","callback":1}"#,
            r#"{"ktFileDrop":{"x":1}}"#,
            r#"{"ktFileDrop":null}"#,
            "null",
            "",
        ] {
            assert_eq!(drop_point(other), None, "{other}");
        }
    }

    #[test]
    fn the_page_script_speaks_the_event_and_message_the_shell_uses() {
        assert!(PAGE_SCRIPT.contains(files::DROP_EVENT));
        assert!(PAGE_SCRIPT.contains("JSON.stringify({ ktFileDrop:"));
    }
}
