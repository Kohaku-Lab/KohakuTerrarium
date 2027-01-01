//! A newer shell on its way from a server on this computer to the next start, with the real
//! updater and its check of signatures. Nothing is installed.

use std::io::{Read, Write};
use std::net::TcpListener;
use std::path::PathBuf;
use std::sync::atomic::{AtomicUsize, Ordering};
use std::sync::Arc;

use serde_json::json;
use tauri::async_runtime::block_on;
use tauri::test::{mock_builder, mock_context, noop_assets};
use tauri_plugin_updater::{Updater, UpdaterExt};

use kohakuterrarium_desktop::updater::ahead::{fetch, taken, Shelf};

// Made for these tests with `tauri signer`; the private half is gone.
const PUBKEY: &str = "dW50cnVzdGVkIGNvbW1lbnQ6IG1pbmlzaWduIHB1YmxpYyBrZXk6IDIxOEZDQTQ1NDc2ODFFMEUKUldRT0htaEhSY3FQSVVmWkdWUjRoeTAxTEdSOTNVUThMMXMrR2tjTGxLK1ZrWTM3UG1uTGpXdWEK";
const PACKAGE_BYTES: &[u8] = b"a newer KohakuTerrarium";
const SIGNED_FOR_9_9_9: &str = "dW50cnVzdGVkIGNvbW1lbnQ6IHNpZ25hdHVyZSBmcm9tIHRhdXJpIHNlY3JldCBrZXkKUlVRT0htaEhSY3FQSWE2aVVWYThpSm5CMWo2RnB4TnNOS2VHUkhCdTZpWmV2aTNJeGt2SnMvOVFLbVVjcWtJYkdhUzVEdVFRUlZxNE1UYU1Rb0tqZFZaY2kyMW56Yi8vMUFzPQp0cnVzdGVkIGNvbW1lbnQ6IHRpbWVzdGFtcDoxNzk4NzY0NDgwCWZpbGU6cGFja2FnZS05LjkuOQl2ZXJzaW9uOjkuOS45Ck95YTIwZU1OWVhhZXFvdEYxd1pvTXVuVHJzL1R0aXp6N3pKY0hQaXQwUW5pQjd4U0RDWjVVOS9nR0EyRnFZT2FLR1JSK1JqUEZFY0psREk1Wjd0NER3PT0K";
const SIGNED_FOR_9_9_8: &str = "dW50cnVzdGVkIGNvbW1lbnQ6IHNpZ25hdHVyZSBmcm9tIHRhdXJpIHNlY3JldCBrZXkKUlVRT0htaEhSY3FQSWZ3R3lGRmE5RFVmTWtTYzFUZUFtU213U2o2Y0NaUVFnTjhZMHFYUnowTU5BRzZOM3FnZnVnSHJtbVgyeHBUYWE0ZUhFSlhMdGRRNURLQ091R0RjWXdVPQp0cnVzdGVkIGNvbW1lbnQ6IHRpbWVzdGFtcDoxNzk4NzY0NDgxCWZpbGU6cGFja2FnZS05LjkuOAl2ZXJzaW9uOjkuOS44CnFjWWg4azNyZ21PcEU2MVUvVTJnQUwzdkxSRWExcEpVdExNallDZzB5MmpiY1NpYXVpaW4yK1FwQW8zNFdEaW1uTk5KcHBWQ0VmZmp3TjNmOG91L0JRPT0K";
const SIGNED_FOR_A_NIGHTLY: &str = "dW50cnVzdGVkIGNvbW1lbnQ6IHNpZ25hdHVyZSBmcm9tIHRhdXJpIHNlY3JldCBrZXkKUlVRT0htaEhSY3FQSVFPcjloT0NxSFh5RUExYnJzQVF1RnI2Nk5FZmpXVWo3L21PbWRoemJ5Tzd2c3J3UTJQbDRvV2JZLytIU1U1TFBRWm1rOGpvRmtGMG5qVkZzUFZvSFE4PQp0cnVzdGVkIGNvbW1lbnQ6IHRpbWVzdGFtcDoxNzk4NzY0NDgyCWZpbGU6cGFja2FnZS05LjkuOS1kZXYuNwl2ZXJzaW9uOjkuOS45LWRldi43CmprWjVlM2RiZGFLZUVJb0hTUDhRZVRtZ1U0N2dnMFNLSVJwSGFFdjNEUlRBQUxaaTVPZUIzajVuY3lpQUUwN29Sek8wNUFXRWdjS0VoSyszWWVMQ0N3PT0K";

/// A shell of version 0.1.0, its folder, and the server on this computer that it asks.
struct World {
    updater: Updater,
    shelf: Shelf,
    folder: PathBuf,
    downloads: Arc<AtomicUsize>,
}

fn world(name: &str, version: &str, signature: &str) -> World {
    let listener = TcpListener::bind("127.0.0.1:0").unwrap();
    let address = format!("http://{}", listener.local_addr().unwrap());
    let entry = json!({ "signature": signature, "url": format!("{address}/package") });
    let systems = ["windows-x86_64", "linux-x86_64", "linux-aarch64"];
    let mut platforms = serde_json::Map::new();
    for system in systems.iter().chain(&["darwin-aarch64", "darwin-x86_64"]) {
        platforms.insert(system.to_string(), entry.clone());
    }
    let manifest = json!({ "version": version, "platforms": platforms }).to_string();
    let downloads = Arc::new(AtomicUsize::new(0));
    let counted = downloads.clone();
    std::thread::spawn(move || {
        for stream in listener.incoming() {
            let mut stream = stream.unwrap();
            let mut asked = [0u8; 4096];
            let length = stream.read(&mut asked).unwrap_or(0);
            let body = if asked[..length].starts_with(b"GET /package ") {
                counted.fetch_add(1, Ordering::SeqCst);
                PACKAGE_BYTES
            } else {
                manifest.as_bytes()
            };
            let head = format!(
                "HTTP/1.1 200 OK\r\nContent-Length: {}\r\nConnection: close\r\n\r\n",
                body.len()
            );
            let _ = stream.write_all(head.as_bytes());
            let _ = stream.write_all(body);
        }
    });
    let mut context = mock_context(noop_assets());
    context.config_mut().plugins.0.insert(
        "updater".into(),
        json!({
            "pubkey": PUBKEY,
            "endpoints": [format!("{address}/shell.json")],
            "dangerousInsecureTransportProtocol": true,
        }),
    );
    let app = mock_builder()
        .plugin(tauri_plugin_updater::Builder::new().build())
        .build(context)
        .unwrap();
    let updater = app.updater_builder().no_proxy().build().unwrap();
    let folder = std::env::temp_dir().join(format!("kt-shell-ahead-{name}-{}", std::process::id()));
    let _ = std::fs::remove_dir_all(&folder);
    World {
        updater,
        shelf: Shelf::at(folder.clone()),
        folder,
        downloads,
    }
}

impl Drop for World {
    fn drop(&mut self) {
        let _ = std::fs::remove_dir_all(&self.folder);
    }
}

#[test]
fn a_newer_shell_is_fetched_once_and_put_in_once() {
    let it = world("once", "9.9.9", SIGNED_FOR_9_9_9);
    for _ in 0..2 {
        let kept = block_on(fetch(&it.shelf, &it.updater)).unwrap();
        assert_eq!(kept, json!({ "ready": true, "version": "9.9.9" }));
    }
    assert_eq!(it.downloads.load(Ordering::SeqCst), 1);

    let (update, package) = taken(&it.shelf, &it.updater).unwrap().unwrap();
    assert_eq!(
        (update.version.as_str(), &package[..]),
        ("9.9.9", PACKAGE_BYTES)
    );
    // this shell is still the older one: the installer did not do its work
    assert!(taken(&it.shelf, &it.updater).unwrap().is_none());
    let kept = block_on(fetch(&it.shelf, &it.updater)).unwrap();
    assert_eq!(
        kept,
        json!({ "ready": false, "tried": true, "version": "9.9.9" })
    );
    it.shelf.failed("no space left");
    let kept = block_on(fetch(&it.shelf, &it.updater)).unwrap();
    assert_eq!(kept["error"], "no space left");
    assert_eq!(it.downloads.load(Ordering::SeqCst), 1);
}

#[test]
fn a_package_that_was_changed_on_the_disk_is_never_put_in() {
    let it = world("changed", "9.9.9", SIGNED_FOR_9_9_9);
    block_on(fetch(&it.shelf, &it.updater)).unwrap();
    std::fs::write(it.folder.join("package"), b"something else entirely").unwrap();
    assert!(taken(&it.shelf, &it.updater).is_err());
    assert_eq!(it.shelf.version(), None);
}

#[test]
fn a_package_signed_for_another_version_is_refused_once_and_says_why() {
    let it = world("older", "9.9.9", SIGNED_FOR_9_9_8);
    for _ in 0..2 {
        let kept = block_on(fetch(&it.shelf, &it.updater)).unwrap();
        assert_eq!(
            (&kept["ready"], &kept["tried"]),
            (&json!(false), &json!(true))
        );
        assert!(kept["error"].as_str().unwrap().contains("9.9.8"), "{kept}");
    }
    assert_eq!(it.downloads.load(Ordering::SeqCst), 1);
    assert_eq!(it.shelf.version(), None);
    assert!(taken(&it.shelf, &it.updater).unwrap().is_none());
}

#[test]
fn a_nightly_is_taken_when_it_is_signed_for_its_whole_version() {
    let it = world("nightly", "9.9.9-dev.7", SIGNED_FOR_A_NIGHTLY);
    let kept = block_on(fetch(&it.shelf, &it.updater)).unwrap();
    assert_eq!(kept, json!({ "ready": true, "version": "9.9.9-dev.7" }));
    assert!(taken(&it.shelf, &it.updater).unwrap().is_some());

    let it = world("numeric", "9.9.9-dev.7", SIGNED_FOR_9_9_9);
    let kept = block_on(fetch(&it.shelf, &it.updater)).unwrap();
    assert_eq!(kept["tried"], true);
}

#[test]
fn what_lies_ready_goes_when_nothing_is_newer_any_more() {
    let it = world("current", "0.1.0", SIGNED_FOR_9_9_9);
    it.shelf
        .put(&json!({ "version": "0.0.9" }), b"old")
        .unwrap();
    let kept = block_on(fetch(&it.shelf, &it.updater)).unwrap();
    assert_eq!(kept, json!({ "ready": false }));
    assert_eq!(it.shelf.version(), None);
}
