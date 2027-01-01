//! Which pages may call the shell, checked against the permissions as they are built into it.

use tauri::http::header::ORIGIN;
use tauri::ipc::{CallbackFn, InvokeBody};
use tauri::test::{get_ipc_response, mock_builder, INVOKE_KEY};
use tauri::webview::InvokeRequest;
use tauri::{WebviewUrl, WebviewWindowBuilder};
use url::Url;

use kohakuterrarium_desktop::rights::{give, only_now, Rights};

#[test]
fn only_the_apps_own_server_may_call_its_windows() {
    let app = mock_builder()
        .manage(Rights::default())
        .invoke_handler(only_now(|invoke| {
            // What gets here was let in by the checks this is about.
            invoke.resolver.resolve(true);
            true
        }))
        .build(tauri::generate_context!())
        .unwrap();
    let windows = ["main", "popout-1", "overlay-1"].map(|label| {
        WebviewWindowBuilder::new(&app, label, WebviewUrl::default())
            .build()
            .unwrap()
    });
    let may = |window: usize, page: &str, command: &str| {
        let page = Url::parse(page).unwrap();
        let origin = page.origin().ascii_serialization();
        let request = InvokeRequest {
            cmd: command.into(),
            callback: CallbackFn(0),
            error: CallbackFn(1),
            url: page,
            body: InvokeBody::default(),
            headers: [(ORIGIN, origin.parse().unwrap())].into_iter().collect(),
            invoke_key: INVOKE_KEY.to_string(),
        };
        // A command let in may still miss its arguments.
        match get_ipc_response(&windows[window], request) {
            Ok(_) => true,
            Err(refused) => !refused.to_string().contains("not allowed"),
        }
    };
    let shell = if cfg!(windows) {
        "http://tauri.localhost/"
    } else {
        "tauri://localhost/"
    };
    let own = "http://127.0.0.1:8001/?kt_popout=x";
    assert!(
        may(0, shell, "restart_backend"),
        "the page that starts the app"
    );
    assert!(!may(0, own, "restart_backend"), "no server runs yet");

    give(&app, 8001).unwrap();
    assert!(may(0, own, "restart_backend"));
    assert!(may(1, own, "popout_return") && !may(1, own, "restart_backend"));
    assert!(may(2, own, "overlay_ack") && !may(2, own, "restart_backend"));
    for strange in [
        "http://127.0.0.1:8002/",
        "http://127.0.0.1/",
        "http://localhost:8001/",
        "https://127.0.0.1:8001/",
        "https://example.test/",
    ] {
        assert!(!may(0, strange, "open_external"), "{strange}");
        assert!(!may(1, strange, "open_external"), "{strange}");
        assert!(!may(2, strange, "open_external"), "{strange}");
    }

    // The server came back, on another port and on the first again.
    for (port, left) in [(8002, 8001), (8001, 8002)] {
        give(&app, port).unwrap();
        let other = format!("http://127.0.0.1:{left}/");
        assert!(!may(0, &other, "open_external"), "{other} is not ours now");
        assert!(!may(1, &other, "open_external"), "{other} is not ours now");
        let page = format!("http://127.0.0.1:{port}/");
        assert!(may(0, &page, "restart_backend"), "{page}");
        assert!(may(0, &page, "plugin:event|listen"), "{page}");
    }
}
