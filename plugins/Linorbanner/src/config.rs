use serde::Deserialize;
use std::env;
use std::fs;
use std::path::PathBuf;

#[derive(Debug, Default, Deserialize)]
pub struct ShellGeneralConfig {
    pub language: Option<String>,
}

#[derive(Debug, Default, Deserialize)]
pub struct ShellConfig {
    pub general: Option<ShellGeneralConfig>,
}

#[derive(Debug, Default, Deserialize)]
pub struct LookConfig {
    pub dark: Option<bool>,
    pub font: Option<String>,
    pub rounding: Option<f32>,
}

#[derive(Debug, Clone)]
pub struct BridgeConfig {
    pub language: String,
    pub dark: Option<bool>,
    pub font: Option<String>,
    pub rounding: Option<f32>,
    pub cache_dir: PathBuf,
}

impl BridgeConfig {
    pub fn load() -> Self {
        let mut language = "en".to_string();
        let mut dark = None;
        let mut font = None;
        let mut rounding = None;

        if let Ok(appdata) = env::var("APPDATA") {
            let shell_path = PathBuf::from(appdata).join("Norbanner").join("shell.json");
            if let Ok(content) = fs::read_to_string(&shell_path) {
                if let Ok(cfg) = serde_json::from_str::<ShellConfig>(&content) {
                    if let Some(lang) = cfg.general.and_then(|g| g.language) {
                        language = lang;
                    }
                }
            }
        }

        let base_local = env::var("LOCALAPPDATA")
            .map(PathBuf::from)
            .unwrap_or_else(|_| PathBuf::from("."));

        let look_path = base_local.join("Norbanner").join("look.json");
        if let Ok(content) = fs::read_to_string(&look_path) {
            if let Ok(cfg) = serde_json::from_str::<LookConfig>(&content) {
                dark = cfg.dark;
                font = cfg.font;
                rounding = cfg.rounding;
            }
        }

        let cache_dir = base_local.join("Linorbanner").join("cache");
        let _ = fs::create_dir_all(&cache_dir);

        Self {
            language,
            dark,
            font,
            rounding,
            cache_dir,
        }
    }
}