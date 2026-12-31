mod config;
mod equalizer_bridge;
mod norbanner_ipc;
mod protocol;
mod lyrics_client;
mod smtc_bridge;

use config::BridgeConfig;
use protocol::BridgeMessage;
use std::ffi::OsStr;
use std::os::windows::ffi::OsStrExt;
use windows::core::{w, PCWSTR};
use windows::Win32::Foundation::{
    CloseHandle, ERROR_ALREADY_EXISTS, GetLastError, HWND, LPARAM, LRESULT, WPARAM,
};
use windows::Win32::System::LibraryLoader::GetModuleHandleW;
use windows::Win32::System::Threading::CreateMutexW;
use windows::Win32::UI::WindowsAndMessaging::{
    CreateWindowExW, DefWindowProcW, DispatchMessageW, GetMessageW, PostQuitMessage,
    RegisterClassW, TranslateMessage, CW_USEDEFAULT, MSG, WINDOW_EX_STYLE, WM_CLOSE,
    WM_COPYDATA, WM_DESTROY, WNDCLASSW, WS_OVERLAPPEDWINDOW,
};

const MUTEX_NAME: PCWSTR = w!("Local\\LinorbannerSingleton");
const BRIDGE_CLASS: PCWSTR = w!("LinorbannerWindow");

fn to_wide_null(value: &str) -> Vec<u16> {
    OsStr::new(value)
        .encode_wide()
        .chain(std::iter::once(0))
        .collect()
}

unsafe extern "system" fn wnd_proc(hwnd: HWND, msg: u32, wparam: WPARAM, lparam: LPARAM) -> LRESULT {
    match msg {
        WM_COPYDATA => {
            if let Some(incoming) = norbanner_ipc::parse_copydata(lparam) {
                println!("[linorbanner][ipc] Recibido: {incoming:?}");
                if let BridgeMessage::ControlCommand { action } = incoming {
                    let ok = smtc_bridge::execute_control_command(&action);
                    println!("[linorbanner][smtc] Comando '{action}' -> ok={ok}");
                }
            }
            LRESULT(1)
        }
        WM_CLOSE | WM_DESTROY => {
            PostQuitMessage(0);
            LRESULT(0)
        }
        _ => DefWindowProcW(hwnd, msg, wparam, lparam),
    }
}

fn main() {
    let cfg = BridgeConfig::load();
    println!(
        "[linorbanner] Config cargada: lang={}, dark={:?}, font={:?}, rounding={:?}, cache={}",
        cfg.language,
        cfg.dark,
        cfg.font,
        cfg.rounding,
        cfg.cache_dir.display()
    );

    unsafe {
        let Ok(handle) = CreateMutexW(None, false, MUTEX_NAME) else {
            return;
        };

        if GetLastError() == ERROR_ALREADY_EXISTS {
            let _ = CloseHandle(handle);
            return;
        }

        let hinstance = GetModuleHandleW(PCWSTR::null()).unwrap_or_default();
        let class_name = to_wide_null("LinorbannerWindow");

        let wc = WNDCLASSW {
            lpfnWndProc: Some(wnd_proc),
            hInstance: hinstance.into(),
            lpszClassName: PCWSTR(class_name.as_ptr()),
            ..Default::default()
        };

        let atom = RegisterClassW(&wc);
        if atom == 0 {
            let _ = CloseHandle(handle);
            return;
        }

        let hwnd = CreateWindowExW(
            WINDOW_EX_STYLE(0),
            BRIDGE_CLASS,
            w!("Linorbanner"),
            WS_OVERLAPPEDWINDOW,
            CW_USEDEFAULT,
            CW_USEDEFAULT,
            1,
            1,
            None,
            None,
            Some(hinstance.into()),
            None,
        );

        if hwnd.is_err() {
            let _ = CloseHandle(handle);
            return;
        }

        let ready = BridgeMessage::BridgeReady {
            plugin: "linorbanner".to_string(),
            version: env!("CARGO_PKG_VERSION").to_string(),
        };
        let _ = norbanner_ipc::send_with_retry(&ready, 3, 300);

        let snapshot = BridgeMessage::ConfigSnapshot {
            language: cfg.language,
            dark: cfg.dark,
            font: cfg.font,
            rounding: cfg.rounding,
        };
        let _ = norbanner_ipc::send_message(&snapshot);

        let mut smtc = smtc_bridge::SmtcWatcher::start(1000);

        let mut msg = MSG::default();
        while GetMessageW(&mut msg, None, 0, 0).into() {
            let _ = TranslateMessage(&msg);
            DispatchMessageW(&msg);
        }

        smtc.stop();
        let _ = CloseHandle(handle);
    }
}