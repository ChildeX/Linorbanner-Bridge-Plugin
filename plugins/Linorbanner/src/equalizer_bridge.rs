#![allow(dead_code)]

use serde::{Deserialize, Serialize};

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
pub struct EqualizerFrame {
    pub band_count: usize,
    pub bands: Vec<f32>,
    pub peak: f32,
    pub active: bool,
}

pub struct EqualizerEngine {
    band_count: usize,
    smoothing: f32,
    previous_bands: Vec<f32>,
}

impl EqualizerEngine {
    pub fn new(band_count: usize, smoothing: f32) -> Self {
        let count = band_count.max(1);
        let clamped_smoothing = smoothing.clamp(0.0, 0.95);
        Self {
            band_count: count,
            smoothing: clamped_smoothing,
            previous_bands: vec![0.0; count],
        }
    }

    pub fn sample(&mut self, is_playing: bool, position_ms: u64, duration_ms: u64) -> EqualizerFrame {
        let progress_factor = if duration_ms > 0 {
            ((position_ms % duration_ms) as f32 / duration_ms as f32).clamp(0.0, 1.0)
        } else {
            0.0
        };
        let t = (position_ms as f32 / 1000.0) + progress_factor * 0.25;

        let mut bands = Vec::with_capacity(self.band_count);
        let mut peak: f32 = 0.0;

        for i in 0..self.band_count {
            let target = if !is_playing {
                0.0
            } else {
                let norm = i as f32 / self.band_count.max(1) as f32;
                let wave = (t * (2.2 + norm * 5.4) + i as f32 * 0.65).sin().abs();
                let envelope = 0.35 + 0.65 * (1.0 - (norm - 0.35).abs()).clamp(0.0, 1.0);
                (wave * envelope).clamp(0.0, 1.0)
            };

            let prev = self.previous_bands[i];
            let smoothed = prev * self.smoothing + target * (1.0 - self.smoothing);
            self.previous_bands[i] = smoothed;

            if smoothed > peak {
                peak = smoothed;
            }
            bands.push((smoothed * 1000.0).round() / 1000.0);
        }

        EqualizerFrame {
            band_count: self.band_count,
            bands,
            peak: (peak * 1000.0).round() / 1000.0,
            active: is_playing && peak > 0.01,
        }
    }

    pub fn reset(&mut self) {
        self.previous_bands.fill(0.0);
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn equalizer_engine_samples_and_resets() {
        let mut engine = EqualizerEngine::new(8, 0.35);
        let playing: EqualizerFrame = engine.sample(true, 1_500, 180_000);
        assert_eq!(playing.bands.len(), 8);
        engine.reset();
        let paused = engine.sample(false, 1_500, 180_000);
        assert!(paused.bands.iter().all(|&v| v == 0.0));
    }
}