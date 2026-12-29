use crate::norbanner_ipc;
use crate::protocol::BridgeMessage;
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::Arc;
use std::thread::{self, JoinHandle};
use std::time::Duration;
use windows::core::HSTRING;
use windows::Media::Control::{
    GlobalSystemMediaTransportControlsSessionManager,
    GlobalSystemMediaTransportControlsSessionPlaybackStatus,
};

pub struct SmtcWatcher {
    stop_flag: Arc<AtomicBool>,
    handle: Option<JoinHandle<()>>,
}

impl SmtcWatcher {
    pub fn start(poll_interval_ms: u64) -> Self {
        let stop_flag = Arc::new(AtomicBool::new(false));
        let thread_stop = Arc::clone(&stop_flag);

        let handle = thread::spawn(move || {
            let mut last_signature = String::new();

            while !thread_stop.load(Ordering::Relaxed) {
                if let Some(state) = read_current_playback() {
                    if let BridgeMessage::PlaybackState {
                        title,
                        artist,
                        is_playing,
                        duration_ms,
                        position_ms,
                        ..
                    } = &state
                    {
                        let sig = format!(
                            "{title}|{artist}|{is_playing}|{duration_ms}|{}",
                            position_ms / 1000
                        );

                        if sig != last_signature {
                            last_signature = sig;
                            let _ = norbanner_ipc::send_message(&state);
                        }
                    }
                }

                thread::sleep(Duration::from_millis(poll_interval_ms));
            }
        });

        Self {
            stop_flag,
            handle: Some(handle),
        }
    }

    pub fn stop(&mut self) {
        self.stop_flag.store(true, Ordering::Relaxed);
        if let Some(handle) = self.handle.take() {
            let _ = handle.join();
        }
    }
}

impl Drop for SmtcWatcher {
    fn drop(&mut self) {
        self.stop();
    }
}

fn hstring_to_string(value: &HSTRING) -> String {
    value.to_os_string().to_string_lossy().into_owned()
}

fn read_current_playback() -> Option<BridgeMessage> {
    let manager = GlobalSystemMediaTransportControlsSessionManager::RequestAsync()
        .ok()?
        .join()
        .ok()?;
    let session = manager.GetCurrentSession().ok()?;

    let props = session.TryGetMediaPropertiesAsync().ok()?.join().ok()?;
    let playback = session.GetPlaybackInfo().ok()?;
    let timeline = session.GetTimelineProperties().ok();

    let title = hstring_to_string(&props.Title().ok()?);
    let artist = hstring_to_string(&props.Artist().ok()?);
    let album_raw = hstring_to_string(&props.AlbumTitle().ok()?);
    let album = if album_raw.is_empty() {
        None
    } else {
        Some(album_raw)
    };

    let status = playback.PlaybackStatus().ok()?;
    let is_playing = status == GlobalSystemMediaTransportControlsSessionPlaybackStatus::Playing;

    let (position_ms, duration_ms) = match timeline {
        Some(tl) => {
            let pos = tl.Position().ok()?.duration.max(0) as u64 / 10_000;
            let end = tl.EndTime().ok()?.duration.max(0) as u64 / 10_000;
            (pos, end)
        }
        None => (0, 0),
    };

    Some(BridgeMessage::PlaybackState {
        title,
        artist,
        album,
        position_ms,
        duration_ms,
        is_playing,
    })
}

pub fn execute_control_command(action: &str) -> bool {
    let result = (|| -> windows::core::Result<()> {
        let manager =
            GlobalSystemMediaTransportControlsSessionManager::RequestAsync()?.join()?;
        let session = manager.GetCurrentSession()?;

        match action {
            "play" => {
                let _ = session.TryPlayAsync()?.join()?;
            }
            "pause" => {
                let _ = session.TryPauseAsync()?.join()?;
            }
            "next" => {
                let _ = session.TrySkipNextAsync()?.join()?;
            }
            "prev" => {
                let _ = session.TrySkipPreviousAsync()?.join()?;
            }
            _ => {}
        }
        Ok(())
    })();

    result.is_ok()
}