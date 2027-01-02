//! Which addresses may call the shell: the one of the app's own server.
//!
//! The files in `capabilities/` say what each kind of window may ask, and give that to the
//! pages of the shell itself. The server gets the same as soon as its port is known, and
//! only for as long as it is there: Tauri takes no right back, so `only_now` looks as well.

use std::collections::HashSet;
use std::sync::Mutex;

use serde_json::{json, Value};
use tauri::ipc::Invoke;
use tauri::{Manager, Runtime};

const WINDOWS: [&str; 3] = [
    include_str!("../capabilities/main.json"),
    include_str!("../capabilities/overlay.json"),
    include_str!("../capabilities/popout.json"),
];

#[derive(Default)]
struct Addresses {
    /// Every one that was let in since the app started.
    given: HashSet<String>,
    /// Those of the server that runs now.
    now: HashSet<String>,
}

#[derive(Default)]
pub struct Rights(Mutex<Addresses>);

impl Rights {
    /// Whether a page at `origin` was let in for a server that has gone elsewhere since.
    fn is_over(&self, origin: &str) -> bool {
        let addresses = self.0.lock().unwrap();
        addresses.given.contains(origin) && !addresses.now.contains(origin)
    }

    /// Whether `url` is a page of a server of this app that has gone elsewhere since.
    pub fn has_left(&self, url: &tauri::Url) -> bool {
        self.is_over(&url.origin().ascii_serialization())
    }
}

/// `commands`, closed to the pages at an address the server has left.
pub fn only_now<R: Runtime>(
    commands: impl Fn(Invoke<R>) -> bool + Send + Sync + 'static,
) -> impl Fn(Invoke<R>) -> bool + Send + Sync + 'static {
    move |invoke| {
        let origin = invoke.message.headers().get("Origin");
        let over = origin
            .and_then(|origin| origin.to_str().ok())
            .is_some_and(|origin| {
                let webview = invoke.message.webview_ref();
                webview.state::<Rights>().is_over(origin)
            });
        if over {
            invoke.resolver.reject("not allowed: the server has gone");
            return true;
        }
        commands(invoke)
    }
}

/// Let the pages of the server on `port` call the shell, each window as its file says.
pub fn give<R: Runtime>(app: &impl Manager<R>, port: u16) -> Result<(), String> {
    let rights = app.state::<Rights>();
    let mut addresses = rights.0.lock().unwrap();
    let own = format!("http://127.0.0.1:{port}");
    let page = crate::development::origin(port);
    let now = [own.as_str(), page.trim_end_matches('/')];
    for address in now {
        if addresses.given.contains(address) {
            continue;
        }
        for window in WINDOWS {
            let capability = at(window, address)?;
            app.add_capability(capability)
                .map_err(|error| format!("the page cannot be let in: {error}"))?;
        }
        addresses.given.insert(address.to_string());
    }
    addresses.now = now.map(String::from).into();
    Ok(())
}

/// The capability `file` for the pages at `address` only.
fn at(file: &str, address: &str) -> Result<String, String> {
    let mut capability: Value = serde_json::from_str(file).map_err(|error| error.to_string())?;
    let name = capability["identifier"].as_str().unwrap_or_default();
    capability["identifier"] = json!(format!("{name}-at-{address}"));
    capability["local"] = json!(false);
    capability["remote"] = json!({ "urls": [address] });
    Ok(capability.to_string())
}
