//! Which addresses may call the shell: the one of the app's own server.
//!
//! The files in `capabilities/` say what each kind of window may ask, and give that to the
//! pages of the shell itself. The server gets the same as soon as its port is known.

use std::collections::HashSet;
use std::sync::Mutex;

use serde_json::{json, Value};
use tauri::{Manager, Runtime};

const WINDOWS: [&str; 3] = [
    include_str!("../capabilities/main.json"),
    include_str!("../capabilities/overlay.json"),
    include_str!("../capabilities/popout.json"),
];

/// The addresses that were let in.
#[derive(Default)]
pub struct Rights(Mutex<HashSet<String>>);

/// Let the pages of the server on `port` call the shell, each window as its file says.
pub fn give<R: Runtime>(app: &impl Manager<R>, rights: &Rights, port: u16) -> Result<(), String> {
    let mut given = rights.0.lock().unwrap();
    let own = format!("http://127.0.0.1:{port}");
    let page = crate::development::origin(port);
    for address in [own.as_str(), page.trim_end_matches('/')] {
        if given.contains(address) {
            continue;
        }
        for window in WINDOWS {
            let capability = at(window, address)?;
            app.add_capability(capability)
                .map_err(|error| format!("the page cannot be let in: {error}"))?;
        }
        given.insert(address.to_string());
    }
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
