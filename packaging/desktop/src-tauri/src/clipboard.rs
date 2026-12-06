//! Files copied in the system file manager, read from the clipboard as absolute paths.

#[cfg(windows)]
use std::ffi::OsString;
#[cfg(windows)]
use std::os::windows::ffi::OsStringExt;
#[cfg(windows)]
use std::ptr::null_mut;

#[cfg(windows)]
use windows_sys::Win32::System::DataExchange::{CloseClipboard, GetClipboardData, OpenClipboard};
#[cfg(windows)]
use windows_sys::Win32::System::Ole::CF_HDROP;
#[cfg(windows)]
use windows_sys::Win32::UI::Shell::DragQueryFileW;

#[cfg(windows)]
fn paths() -> Vec<String> {
    let mut paths = Vec::new();
    // SAFETY: the drop handle is read only while the clipboard is open, and each buffer passed to
    // DragQueryFileW holds the length given with it.
    unsafe {
        if OpenClipboard(null_mut()) == 0 {
            return paths;
        }
        let handle = GetClipboardData(u32::from(CF_HDROP));
        if !handle.is_null() {
            for index in 0..DragQueryFileW(handle, u32::MAX, null_mut(), 0) {
                let length = DragQueryFileW(handle, index, null_mut(), 0) + 1;
                let mut buffer = vec![0u16; length as usize];
                let written = DragQueryFileW(handle, index, buffer.as_mut_ptr(), length) as usize;
                if written > 0 {
                    let path = OsString::from_wide(&buffer[..written]);
                    paths.push(path.to_string_lossy().into_owned());
                }
            }
        }
        CloseClipboard();
    }
    paths
}

#[cfg(not(windows))]
fn paths() -> Vec<String> {
    Vec::new()
}

/// The absolute paths of the files on the clipboard; empty when it holds none or off Windows.
#[tauri::command]
pub fn clipboard_file_paths() -> Vec<String> {
    paths()
}
