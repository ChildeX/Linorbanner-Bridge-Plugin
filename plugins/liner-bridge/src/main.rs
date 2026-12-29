use serde::Deserialize;
use std::env;
use std::ffi::OsStr;
use std::fs;
use std::os::windows::ffi::OsStrExt;
use std::path::PathBuf;
use windows::core::{w, PCWSTR};
use windows::Win32::Foundation::{
    CloseHandle, ERROR_ALREADY_EXISTS, GetLastError, HWND, LPARAM, LRESULT, WPARAM,
};
use windows::Win32::System::DataExchange::COPYDATASTRUCT;
use windows::Win32::System::LibraryLoader::GetModuleHandleW;
use windows::Win32::System::Threading::CreateMutexW;
use windows::Win32::UI::WindowsAndMessaging::{
    CreateWindowExW, DefWindowProcW, DispatchMessageW, FindWindowW, GetMessageW, PostQuitMessage,
    RegisterClassW, SendMessageTimeoutW, TranslateMessage, CW_USEDEFAULT, MSG, SMTO_ABORTIFHUNG,
    WINDOW_EX_STYLE, WM_CLOSE, WM_COPYDATA, WM_DESTROY, WNDCLASSW, WS_OVERLAPPEDWINDOW,
};

const MUTEX_NAME: PCWSTR = w!("Local\\NorbannerLinerBridgeSingleton");
const SHELL_CLASS: PCWSTR = w!("NorbannerShellControl");
const BRIDGE_CLASS: PCWSTR = w!("LinorbannerBridgeWindow");
const COPYDATA_MAGIC: usize = 0x4D55454C;
const MAX_PAYLOAD_BYTES: usize = 4096;

#[derive(Debug, Default, Deserialize)]
struct ShellGeneralConfig {
    language: Option<String>,
}

#[derive(Debug, Default, Deserialize)]
struct ShellConfig {
    general: Option<ShellGeneralConfig>,
}

#[derive(Debug, Default, Deserialize)]
struct LookConfig {
    dark: Option<bool>,
    font: Option<String>,
    rounding: Option<f32>,
}

fn to_wide_null(value: &str) -> Vec<u16> {
    OsStr::new(value)
        .encode_wide()
        .chain(std::iter::once(0))
        .collect()
}

fn load_norbanner_configs() {
    if let Ok(appdata) = env::var("APPDATA") {
        let shell_path = PathBuf::from(appdata).join("Norbanner").join("shell.json");
        if let Ok(content) = fs::read_to_string(&shell_path) {
            if let Ok(cfg) = serde_json::from_str::<ShellConfig>(&content) {
                let lang = cfg
                    .general
                    .and_then(|g| g.language)
                    .unwrap_or_else(|| "en".to_string());
                println!("[linorbanner] Norbanner language: {lang}");
            }
        }
    }

    if let Ok(local_appdata) = env::var("LOCALAPPDATA") {
        let look_path = PathBuf::from(local_appdata).join("Norbanner").join("look.json");
        if let Ok(content) = fs::read_to_string(&look_path) {
            if let Ok(cfg) = serde_json::from_str::<LookConfig>(&content) {
                println!(
                    "[linorbanner] Norbanner look: dark={:?}, font={:?}, rounding={:?}",
                    cfg.dark, cfg.font, cfg.rounding
                );
            }
        }
    }
}

fn send_copydata_command(command: &str) {
    let bytes = command.as_bytes();
    if bytes.is_empty() || bytes.len() > MAX_PAYLOAD_BYTES {
        return;
    }

    unsafe {
        let Ok(target) = FindWindowW(SHELL_CLASS, PCWSTR::null()) else {
            return;
        };
        if target.is_invalid() {
            return;
        }

        let mut buffer = bytes.to_vec();
        let cds = COPYDATASTRUCT {
            dwData: COPYDATA_MAGIC,
            cbData: buffer.len() as u32,
            lpData: buffer.as_mut_ptr() as *mut _,
        };

        let mut result: usize = 0;
        let _ = SendMessageTimeoutW(
            target,
            WM_COPYDATA,
            WPARAM(0),
            LPARAM((&cds as *const COPYDATASTRUCT) as isize),
            SMTO_ABORTIFHUNG,
            250,
            Some(&mut result as *mut usize),
        );
    }
}

unsafe extern "system" fn wnd_proc(hwnd: HWND, msg: u32, wparam: WPARAM, lparam: LPARAM) -> LRESULT {
    match msg {
        WM_CLOSE | WM_DESTROY => {
            PostQuitMessage(0);
            LRESULT(0)
        }
        _ => DefWindowProcW(hwnd, msg, wparam, lparam),
    }
}

fn main() {
    load_norbanner_configs();

    unsafe {
        let Ok(handle) = CreateMutexW(None, false, MUTEX_NAME) else {
            return;
        };

        if GetLastError() == ERROR_ALREADY_EXISTS {
            let _ = CloseHandle(handle);
            return;
        }

        let hinstance = GetModuleHandleW(PCWSTR::null()).unwrap_or_default();
        let class_name = to_wide_null("LinorbannerBridgeWindow");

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
            w!("Linorbanner Bridge"),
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

        send_copydata_command("LINER_BRIDGE_READY");

        let mut msg = MSG::default();
        while GetMessageW(&mut msg, None, 0, 0).into() {
            let _ = TranslateMessage(&msg);
            DispatchMessageW(&msg);
        }

        let _ = CloseHandle(handle);
    }
}