use serde::{Deserialize, Serialize};

pub const COPYDATA_MAGIC: usize = 0x4D55454C;
pub const MAX_PAYLOAD_BYTES: usize = 4096;

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(tag = "type", content = "payload")]
pub enum BridgeMessage {
    BridgeReady {
        plugin: String,
        version: String,
    },
    ConfigSnapshot {
        language: String,
        dark: Option<bool>,
        font: Option<String>,
        rounding: Option<f32>,
    },
    PlaybackState {
        title: String,
        artist: String,
        album: Option<String>,
        position_ms: u64,
        duration_ms: u64,
        is_playing: bool,
    },
    LyricsFrame {
        track_key: String,
        line: String,
        timestamp_ms: Option<u64>,
    },
    EqBands {
        bands: Vec<f32>,
        preset: Option<String>,
    },
    ProfileSync {
        windows_user: String,
        avatar_path: Option<String>,
    },
    AccountStatus {
        linked: bool,
        provider: String,
    },
    PetEvent {
        state: String,
        reason: Option<String>,
    },
    ControlCommand {
        action: String, // "play" | "pause" | "next" | "prev"
    },
}

impl BridgeMessage {
    pub fn to_json_bytes(&self) -> Result<Vec<u8>, serde_json::Error> {
        serde_json::to_vec(self)
    }

    pub fn from_json_bytes(bytes: &[u8]) -> Result<Self, serde_json::Error> {
        serde_json::from_slice(bytes)
    }
}