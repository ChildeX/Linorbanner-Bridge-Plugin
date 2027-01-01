#![allow(dead_code)]

use serde::{Deserialize, Serialize};
use std::collections::hash_map::DefaultHasher;
use std::fs;
use std::hash::{Hash, Hasher};
use std::path::{Path, PathBuf};

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct LyricLine {
    pub time_ms: u64,
    pub text: String,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct CachedLyrics {
    pub artist: String,
    pub title: String,
    pub source: String,
    pub plain: Option<String>,
    pub synced: Vec<LyricLine>,
}

fn cache_key(artist: &str, title: &str) -> String {
    let mut hasher = DefaultHasher::new();
    artist.trim().to_lowercase().hash(&mut hasher);
    "|".hash(&mut hasher);
    title.trim().to_lowercase().hash(&mut hasher);
    format!("lyrics_{:016x}.json", hasher.finish())
}

pub fn cache_path(cache_dir: &Path, artist: &str, title: &str) -> PathBuf {
    cache_dir.join(cache_key(artist, title))
}

pub fn load_cached(cache_dir: &Path, artist: &str, title: &str) -> Option<CachedLyrics> {
    let path = cache_path(cache_dir, artist, title);
    let raw = fs::read_to_string(path).ok()?;
    serde_json::from_str(&raw).ok()
}

pub fn save_cached(cache_dir: &Path, entry: &CachedLyrics) -> std::io::Result<()> {
    fs::create_dir_all(cache_dir)?;
    let path = cache_path(cache_dir, &entry.artist, &entry.title);
    let json = serde_json::to_string_pretty(entry)?;
    fs::write(path, json)
}

pub fn parse_lrc(lrc_text: &str) -> Vec<LyricLine> {
    let mut lines = Vec::new();

    for raw_line in lrc_text.lines() {
        let trimmed = raw_line.trim();
        if !trimmed.starts_with('[') {
            continue;
        }
        let Some(close_idx) = trimmed.find(']') else {
            continue;
        };
        let tag = &trimmed[1..close_idx];
        let text = trimmed[close_idx + 1..].trim();
        if text.is_empty() {
            continue;
        }

        if let Some(time_ms) = parse_lrc_timestamp(tag) {
            lines.push(LyricLine {
                time_ms,
                text: text.to_string(),
            });
        }
    }

    lines.sort_by_key(|l| l.time_ms);
    lines
}

fn parse_lrc_timestamp(tag: &str) -> Option<u64> {
    let (mm_str, rest) = tag.split_once(':')?;
    let minutes: u64 = mm_str.trim().parse().ok()?;

    let (sec_str, frac_opt) = match rest.split_once('.') {
        Some((s, f)) => (s, Some(f)),
        None => match rest.split_once(':') {
            Some((s, f)) => (s, Some(f)),
            None => (rest, None),
        },
    };

    let seconds: u64 = sec_str.trim().parse().ok()?;
    let millis: u64 = match frac_opt {
        Some(f) => {
            let digits: String = f.chars().filter(|c| c.is_ascii_digit()).take(3).collect();
            if digits.is_empty() {
                0
            } else {
                let mut val: u64 = digits.parse().ok()?;
                for _ in digits.len()..3 {
                    val *= 10;
                }
                val
            }
        }
        None => 0,
    };

    Some(minutes * 60_000 + seconds * 1_000 + millis)
}

pub fn active_line<'a>(lyrics: &'a CachedLyrics, position_ms: u64) -> Option<&'a LyricLine> {
    let mut current = None;
    for line in &lyrics.synced {
        if line.time_ms <= position_ms {
            current = Some(line);
        } else {
            break;
        }
    }
    current
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn lyrics_cache_and_lrc_flow() {
        let dir = std::env::temp_dir().join("linorbanner_test_cache");
        let path = cache_path(&dir, "Artist", "Song");
        assert!(!cache_key("Artist", "Song").is_empty());
        assert_eq!(path.parent(), Some(dir.as_path()));

        let synced = parse_lrc("[00:01.00]Primera\n[00:03.00]Segunda\n");
        let entry = CachedLyrics {
            artist: "Artist".to_string(),
            title: "Song".to_string(),
            source: "test".to_string(),
            plain: Some("Primera\nSegunda".to_string()),
            synced,
        };
        save_cached(&dir, &entry).expect("save_cached");
        let loaded = load_cached(&dir, "Artist", "Song").expect("load_cached");
        let active = active_line(&loaded, 1_500).expect("active_line");
        assert_eq!(active.text, "Primera");
        let _ = std::fs::remove_dir_all(&dir);
    }
}