//! Lets the installer of Windows ask the app to end; it has no window that a message reaches in every state.

use std::io;
use std::ptr;
use std::thread;

use windows_sys::Win32::System::Threading::{CreateEventW, WaitForSingleObject, INFINITE};

/// `installer.ps1` puts the id of the process behind it; a Python test compares the two.
pub const NAME: &str = "Local\\KohakuTerrarium-app-stop-";

fn wide(text: &str) -> Vec<u16> {
    text.encode_utf16().chain([0]).collect()
}

/// Call `asked` in a thread of its own once somebody sets the event of this process.
pub fn tell(asked: impl FnOnce() + Send + 'static) -> io::Result<()> {
    let name = wide(&format!("{NAME}{}", std::process::id()));
    // The handle stays open until the process ends.
    let event = unsafe { CreateEventW(ptr::null(), 1, 0, name.as_ptr()) } as usize;
    if event == 0 {
        return Err(io::Error::last_os_error());
    }
    thread::spawn(move || {
        if unsafe { WaitForSingleObject(event as _, INFINITE) } == 0 {
            asked();
        }
    });
    Ok(())
}

#[cfg(test)]
mod tests {
    use std::sync::mpsc;
    use std::time::Duration;

    use windows_sys::Win32::System::Threading::{OpenEventW, SetEvent, EVENT_MODIFY_STATE};

    use super::*;

    #[test]
    fn whoever_knows_the_process_can_ask_it_to_end() {
        let (say, heard) = mpsc::channel();
        tell(move || say.send(()).unwrap()).unwrap();
        assert!(heard.try_recv().is_err());
        let name = wide(&format!("{NAME}{}", std::process::id()));
        unsafe {
            let event = OpenEventW(EVENT_MODIFY_STATE, 0, name.as_ptr());
            assert!(!event.is_null());
            SetEvent(event);
        }
        heard.recv_timeout(Duration::from_secs(10)).unwrap();
    }
}
