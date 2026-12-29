use serde::Deserialize;
use std::env;
use std::ffi::CString;
use std::fs;
use std::path::PathBuf;
use std::ptr;
use windows::core::w;
use windows::Win32::Foundation::{GetLastError, ERROR_ALREADY_EXISTS, HWND, LPARAM, LRESULT, WPARAM};
use windows::Win32::System::DataExchange::{
    SendMessageTimeoutW, COPYDATASTRUCT, SMTO_ABORTIFHUNG, WM_COPYDATA,
};
use windows::Win32::System::Threading::CreateMutexW;
use windows::Win32::UI::WindowsAndMessaging::{
    CreateWindowExW, DefWindowProcW, DispatchMessageW, FindWindowW, GetMessageW, PostQuitMessage,
    RegisterClassW, TranslateMessage, CW_USEDEFAULT, MSG, WINDOW_EX_STYLE, WM_CLOSE,
    WM_DESTROY, WNDCLASSW, WS_OVERLAPPEDWINDOW,
};

const NORBANNER_MAGIC: usize = 0x4D55454C;
const MUTEX_NAME: &str = "Local\\NorbannerLinerBridgeSingleton";

#[derive(Debug, Deserialize)]
struct ShellConfig {
    general: Option<GeneralConfig>,
}

#[derive(Debug, Deserialize)]
struct GeneralConfig {
    language: Option<String>,
}

#[derive(Debug, Deserialize)]
struct LookConfig {
    dark: Option<bool>,
    font: Option<String>,
    rounding: Option<f32>,
}

fn read_language() -> String {
    let Some(appdata) = env::var_os("APPDATA") else {
        return "system".to_string();
    };
    let path = PathBuf::from(appdata).join("Norbanner").join("shell.json");
    fs::read_to_string(path)
        .ok()
        .and_then(|raw| serde_json::from_str::<ShellConfig>(&raw).ok())
        .and_then(|cfg| cfg.general)
        .and_then(|g| g.language)
        .unwrap_or_else(|| "system".to_string())
}

fn read_look() -> Option<LookConfig> {
    let local_appdata = env::var_os("LOCALAPPDATA")?;
    let path = PathBuf::from(local_appdata).join("Norbanner").join("look.json");
    let raw = fs::read_to_string(path).ok()?;
    serde_json::from_str(&raw).ok()
}

fn send_norbanner_command(cmd: &str) -> Result<isize, String> {
    let bytes = cmd.as_bytes();
    if bytes.len() > 4096 {
        return Err("Comando mayor a 4096 bytes UTF-8".into());
    }
    let c_cmd = CString::new(bytes).map_err(|_| "Comando contiene bytes nulos".to_string())?;

    unsafe {
        let hwnd = FindWindowW(w!("NorbannerShellControl"), None)
            .map_err(|e| format!("FindWindowW error: {e}"))?;
        if hwnd.0.is_null() {
            return Err("NorbannerShellControl no encontrado".into());
        }

        let mut cds = COPYDATASTRUCT {
            dwData: NORBANNER_MAGIC,
            cbData: c_cmd.as_bytes().len() as u32,
            lpData: c_cmd.as_ptr() as *mut _,
        };

        let mut result: usize = 0;
        let ok = SendMessageTimeoutW(
            hwnd,
            WM_COPYDATA,
            WPARAM(0),
            LPARAM(&mut cds as *mut _ as isize),
            SMTO_ABORTIFHUNG,
            1500,
            Some(&mut result),
        );
        if ok.0 == 0 {
            return Err("Timeout en WM_COPYDATA".into());
        }
        Ok(result as isize)
    }
}

extern "system" fn wnd_proc(hwnd: HWND, msg: u32, wparam: WPARAM, lparam: LPARAM) -> LRESULT {
    unsafe {
        match msg {
            WM_CLOSE => {
                // Aquí se guardaría estado/caché antes de salir (límite de 5s de Norbanner).
                let _ = windows::Win32::UI::WindowsAndMessaging::DestroyWindow(hwnd);
                LRESULT(0)
            }
            WM_DESTROY => {
                PostQuitMessage(0);
                LRESULT(0)
            }
            _ => DefWindowProcW(hwnd, msg, wparam, lparam),
        }
    }
}

fn ensure_single_instance() -> bool {
    let wide: Vec<u16> = MUTEX_NAME.encode_utf16().chain(std::iter::once(0)).collect();
    unsafe {
        let handle = CreateMutexW(None, true, windows::core::PCWSTR(wide.as_ptr()));
        if handle.is_err() {
            return false;
        }
        GetLastError() != ERROR_ALREADY_EXISTS
    }
}

fn main() {
    if !ensure_single_instance() {
        return;
    }

    let lang = read_language();
    let look = read_look();
    let _ = (lang, look, send_norbanner_command);

    unsafe {
        let class_name = w!("NorbannerLinerBridgeWindow");
        let wc = WNDCLASSW {
            lpfnWndProc: Some(wnd_proc),
            lpszClassName: class_name,
            ..Default::default()
        };
        RegisterClassW(&wc);

        let hwnd = CreateWindowExW(
            WINDOW_EX_STYLE::default(),
            class_name,
            w!("Liner Bridge"),
            WS_OVERLAPPEDWINDOW,
            CW_USEDEFAULT,
            CW_USEDEFAULT,
            320,
            180,
            None,
            None,
            None,
            Some(ptr::null()),
        );

        if hwnd.is_err() {
            return;
        }

        let mut msg = MSG::default();
        while GetMessageW(&mut msg, None, 0, 0).into() {
            let _ = TranslateMessage(&msg);
            DispatchMessageW(&msg);
        }
    }
}