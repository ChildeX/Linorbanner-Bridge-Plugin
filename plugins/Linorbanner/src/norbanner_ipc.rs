use crate::protocol::{BridgeMessage, COPYDATA_MAGIC, MAX_PAYLOAD_BYTES};
use std::slice;
use std::thread;
use std::time::Duration;
use windows::core::{w, PCWSTR};
use windows::Win32::Foundation::{LPARAM, WPARAM};
use windows::Win32::System::DataExchange::COPYDATASTRUCT;
use windows::Win32::UI::WindowsAndMessaging::{
    FindWindowW, SendMessageTimeoutW, SMTO_ABORTIFHUNG, WM_COPYDATA,
};

const SHELL_CLASS: PCWSTR = w!("NorbannerShellControl");
const SEND_TIMEOUT_MS: u32 = 250;

/// Envía un mensaje JSON a Norbanner si la ventana receptora existe.
/// Devuelve `true` si se envió, `false` si excede tamaño o Norbanner no está abierto.
pub fn send_message(msg: &BridgeMessage) -> bool {
    let Ok(bytes) = msg.to_json_bytes() else {
        eprintln!("[linorbanner][ipc] Error serializando mensaje");
        return false;
    };

    if bytes.is_empty() || bytes.len() > MAX_PAYLOAD_BYTES {
        eprintln!(
            "[linorbanner][ipc] Payload fuera de rango: {} bytes (max {})",
            bytes.len(),
            MAX_PAYLOAD_BYTES
        );
        return false;
    }

    unsafe {
        let Ok(target) = FindWindowW(SHELL_CLASS, PCWSTR::null()) else {
            return false;
        };
        if target.is_invalid() {
            return false;
        }

        let mut buffer = bytes;
        let cds = COPYDATASTRUCT {
            dwData: COPYDATA_MAGIC,
            cbData: buffer.len() as u32,
            lpData: buffer.as_mut_ptr() as *mut _,
        };

        let mut result: usize = 0;
        let sent = SendMessageTimeoutW(
            target,
            WM_COPYDATA,
            WPARAM(0),
            LPARAM((&cds as *const COPYDATASTRUCT) as isize),
            SMTO_ABORTIFHUNG,
            SEND_TIMEOUT_MS,
            Some(&mut result as *mut usize),
        );

        sent.0 != 0
    }
}

/// Envía un mensaje con reintentos cortos (ideal para el arranque).
pub fn send_with_retry(msg: &BridgeMessage, retries: u8, delay_ms: u64) -> bool {
    for attempt in 0..=retries {
        if send_message(msg) {
            return true;
        }
        if attempt < retries {
            thread::sleep(Duration::from_millis(delay_ms));
        }
    }
    false
}

/// Decodifica un `WM_COPYDATA` entrante en `wnd_proc`.
/// Devuelve `Some(BridgeMessage)` solo si el magic, puntero y tamaño son válidos.
pub fn parse_copydata(lparam: LPARAM) -> Option<BridgeMessage> {
    if lparam.0 == 0 {
        return None;
    }

    unsafe {
        let cds = &*(lparam.0 as *const COPYDATASTRUCT);
        if cds.dwData != COPYDATA_MAGIC {
            return None;
        }
        if cds.lpData.is_null() || cds.cbData == 0 {
            return None;
        }
        let len = cds.cbData as usize;
        if len > MAX_PAYLOAD_BYTES {
            return None;
        }

        let bytes = slice::from_raw_parts(cds.lpData as *const u8, len);
        match BridgeMessage::from_json_bytes(bytes) {
            Ok(msg) => Some(msg),
            Err(err) => {
                eprintln!("[linorbanner][ipc] JSON inválido recibido: {err}");
                None
            }
        }
    }
}