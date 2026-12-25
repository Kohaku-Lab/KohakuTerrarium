//! The end of the app, also when its event loop does not come to one.
//!
//! On Windows the loop leaves only after a paint message, and without a visible
//! desktop none may come. Every exit goes through here and has a time limit.

use std::sync::atomic::{AtomicBool, Ordering};
use std::thread;
use std::time::{Duration, Instant};

use tauri::{AppHandle, Manager};

use crate::backend::{Backend, END_TIMEOUT};
use crate::popout;

/// How long the event loop may take to end once it was asked to.
const LOOP_TIMEOUT: Duration = Duration::from_secs(5);
/// How long the process may live on after its loop: the backend's own time and some more.
const CLEANUP_TIMEOUT: Duration = Duration::from_secs(END_TIMEOUT.as_secs() + 10);
const POLL: Duration = Duration::from_millis(50);

static LOOP_ENDED: AtomicBool = AtomicBool::new(false);

enum Then {
    Exit(i32),
    Restart,
}

/// Quit the app with `code`.
pub fn exit(app: &AppHandle, code: i32) {
    end_in_time(app, Then::Exit(code));
    app.exit(code);
}

/// Quit the app and start it again; not for the main thread.
pub fn restart(app: &AppHandle) -> ! {
    end_in_time(app, Then::Restart);
    app.restart()
}

/// The event loop is over: store what is open and stop the backend.
pub fn loop_ended(app: &AppHandle) {
    LOOP_ENDED.store(true, Ordering::SeqCst);
    put_away(app);
}

fn put_away(app: &AppHandle) {
    popout::remember(app);
    app.state::<Backend>().stop();
}

/// End the process from a thread of its own if the main thread has not done so in time.
fn end_in_time(app: &AppHandle, then: Then) {
    let app = app.clone();
    thread::spawn(move || {
        let deadline = Instant::now() + LOOP_TIMEOUT;
        while !LOOP_ENDED.load(Ordering::SeqCst) && Instant::now() < deadline {
            thread::sleep(POLL);
        }
        if LOOP_ENDED.load(Ordering::SeqCst) {
            thread::sleep(CLEANUP_TIMEOUT);
        } else {
            put_away(&app);
        }
        match then {
            Then::Exit(code) => std::process::exit(code),
            Then::Restart => tauri::process::restart(&app.env()),
        }
    });
}
