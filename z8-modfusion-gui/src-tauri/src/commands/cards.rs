use std::path::PathBuf;

use z8_modfusion_core::cards::{inspect_directory, scan_removable_cards, CardInfo};

#[tauri::command]
pub async fn scan_cards(required_bytes: u64) -> Result<Vec<CardInfo>, String> {
    tauri::async_runtime::spawn_blocking(move || scan_removable_cards(required_bytes))
        .await
        .map_err(|e| format!("扫描存储卡失败: {e}"))
}

#[tauri::command]
pub async fn inspect_card_dir(path: String, required_bytes: u64) -> Result<CardInfo, String> {
    tauri::async_runtime::spawn_blocking(move || {
        inspect_directory(&PathBuf::from(path), required_bytes, None, None, None, false, None)
    })
    .await
    .map_err(|e| format!("检测目标目录失败: {e}"))?
}

#[cfg(windows)]
pub fn start_device_change_watcher(app: tauri::AppHandle) {
    use std::sync::OnceLock;
    use tauri::Emitter;
    use windows_sys::Win32::Foundation::{HWND, LPARAM, LRESULT, WPARAM};
    use windows_sys::Win32::System::LibraryLoader::GetModuleHandleW;
    use windows_sys::Win32::UI::WindowsAndMessaging::{
        CreateWindowExW, DefWindowProcW, DispatchMessageW, GetMessageW, RegisterClassW,
        TranslateMessage, DBT_DEVICEARRIVAL, DBT_DEVICEREMOVECOMPLETE, DBT_DEVTYP_VOLUME,
        DEV_BROADCAST_HDR, MSG, WM_DEVICECHANGE, WNDCLASSW, WS_EX_TOOLWINDOW, WS_OVERLAPPED,
    };

    static WATCHER_APP: OnceLock<tauri::AppHandle> = OnceLock::new();
    let _ = WATCHER_APP.set(app);

    unsafe extern "system" fn wndproc(
        hwnd: HWND,
        msg: u32,
        wparam: WPARAM,
        lparam: LPARAM,
    ) -> LRESULT {
        if msg == WM_DEVICECHANGE {
            let event = wparam as u32;
            if (event == DBT_DEVICEARRIVAL || event == DBT_DEVICEREMOVECOMPLETE) && lparam != 0 {
                let hdr = &*(lparam as *const DEV_BROADCAST_HDR);
                if hdr.dbch_devicetype == DBT_DEVTYP_VOLUME {
                    if let Some(handle) = WATCHER_APP.get() {
                        let _ = handle.emit("cards-changed", ());
                    }
                }
            }
        }
        DefWindowProcW(hwnd, msg, wparam, lparam)
    }

    let _ = std::thread::Builder::new()
        .name("z8-device-watcher".into())
        .spawn(move || unsafe {
            let class_name: Vec<u16> = "Z8ModFusionDeviceWatcher\0".encode_utf16().collect();
            let hinstance = GetModuleHandleW(std::ptr::null());
            let wc = WNDCLASSW {
                style: 0,
                lpfnWndProc: Some(wndproc),
                cbClsExtra: 0,
                cbWndExtra: 0,
                hInstance: hinstance,
                hIcon: std::ptr::null_mut(),
                hCursor: std::ptr::null_mut(),
                hbrBackground: std::ptr::null_mut(),
                lpszMenuName: std::ptr::null(),
                lpszClassName: class_name.as_ptr(),
            };
            let _ = RegisterClassW(&wc);
            let hwnd = CreateWindowExW(
                WS_EX_TOOLWINDOW,
                class_name.as_ptr(),
                class_name.as_ptr(),
                WS_OVERLAPPED,
                0,
                0,
                0,
                0,
                std::ptr::null_mut(),
                std::ptr::null_mut(),
                hinstance,
                std::ptr::null(),
            );
            if hwnd.is_null() {
                return;
            }
            let mut msg = std::mem::zeroed::<MSG>();
            while GetMessageW(&mut msg, std::ptr::null_mut(), 0, 0) > 0 {
                TranslateMessage(&msg);
                DispatchMessageW(&msg);
            }
        });
}

#[cfg(target_os = "macos")]
pub fn start_device_change_watcher(app: tauri::AppHandle) {
    use tauri::Emitter;
    z8_modfusion_core::cards_macos::watch_volume_changes(move || {
        let _ = app.emit("cards-changed", ());
    });
}

#[cfg(not(any(windows, target_os = "macos")))]
pub fn start_device_change_watcher(_app: tauri::AppHandle) {}
