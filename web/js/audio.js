// HOCKEY+ browser edition — sound effects matching the desktop edition.
// No audio files are loaded: each cue is rendered with the same 44.1 kHz
// synthesis (sweep, decay envelope, harmonics and noise) as hockey.py's Audio.

export const SAMPLE_RATE = 44100;

// Cue definitions copied from the desktop Audio class.  Each part is
// { duration, f0, f1, volume, decay, wave, harmonic, noise }.
export const CUES = {
  hit: [{ duration: 0.085, f0: 330, f1: 150, volume: 0.55, decay: 20.0, harmonic: 0.3 }],
  wall: [{ duration: 0.060, f0: 175, f1: 105, volume: 0.38, decay: 30.0, wave: 'triangle' }],
  pulse: [{ duration: 0.280, f0: 150, f1: 680, volume: 0.34, decay: 5.0, noise: 0.38, harmonic: 0.25 }],
  explosion: [
    { duration: 0.090, f0: 920, f1: 170, volume: 0.30, decay: 22.0, noise: 0.28, harmonic: 0.2 },
    { duration: 0.460, f0: 170, f1: 32, volume: 0.62, decay: 5.2, noise: 0.42, harmonic: 0.35 },
    { duration: 0.300, f0: 72, f1: 34, volume: 0.28, decay: 8.0, wave: 'triangle', noise: 0.25 },
  ],
  goal: [
    { duration: 0.075, f0: 392, f1: 392, volume: 0.34, decay: 12.0, harmonic: 0.25 },
    { duration: 0.075, f0: 523, f1: 523, volume: 0.36, decay: 12.0, harmonic: 0.25 },
    { duration: 0.240, f0: 784, f1: 784, volume: 0.42, decay: 8.0, harmonic: 0.3 },
  ],
  win: [
    { duration: 0.110, f0: 523, f1: 523, volume: 0.34, decay: 8.0, harmonic: 0.2 },
    { duration: 0.110, f0: 659, f1: 659, volume: 0.34, decay: 8.0, harmonic: 0.2 },
    { duration: 0.110, f0: 784, f1: 784, volume: 0.36, decay: 8.0, harmonic: 0.2 },
    { duration: 0.340, f0: 1047, f1: 1047, volume: 0.40, decay: 5.0, harmonic: 0.25 },
  ],
  tick: [{ duration: 0.080, f0: 680, f1: 680, volume: 0.30, decay: 24.0, harmonic: 0.15 }],
  go: [{ duration: 0.220, f0: 980, f1: 980, volume: 0.36, decay: 10.0, harmonic: 0.25 }],
  buff: [
    { duration: 0.070, f0: 523, f1: 523, volume: 0.30, decay: 14.0, harmonic: 0.2 },
    { duration: 0.070, f0: 659, f1: 659, volume: 0.32, decay: 14.0, harmonic: 0.2 },
    { duration: 0.150, f0: 880, f1: 880, volume: 0.36, decay: 9.0, harmonic: 0.25 },
  ],
  spawn: [{ duration: 0.090, f0: 460, f1: 760, volume: 0.16, decay: 18.0, harmonic: 0.15 }],
  click: [{ duration: 0.050, f0: 560, f1: 640, volume: 0.22, decay: 32.0 }],
  hover: [{ duration: 0.030, f0: 820, f1: 820, volume: 0.10, decay: 40.0 }],
};

function mulberry32(seed) {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) | 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

export function synthPart(part) {
  const duration = part.duration;
  const n = Math.max(1, Math.trunc(SAMPLE_RATE * duration));
  const noiseRand = mulberry32(9001 + Math.trunc(part.f0) + Math.trunc(duration * 1000));
  const out = new Float32Array(n);
  const wave = part.wave || 'sine';
  const harmonic = part.harmonic || 0;
  const noise = part.noise || 0;
  let phase = 0;
  for (let i = 0; i < n; i++) {
    const t = i / SAMPLE_RATE;
    const k = i / Math.max(1, n - 1);
    const freq = part.f0 + (part.f1 - part.f0) * k;
    phase += (2 * Math.PI * freq) / SAMPLE_RATE;
    let sample;
    if (wave === 'triangle') sample = (2 / Math.PI) * Math.asin(Math.sin(phase));
    else if (wave === 'square') sample = Math.sin(phase) >= 0 ? 0.7 : -0.7;
    else sample = Math.sin(phase);
    if (harmonic) sample += harmonic * Math.sin(2 * phase) * 0.5;
    if (noise) sample = (1 - noise) * sample + noise * (noiseRand() * 2 - 1);
    let env = Math.min(1, t / 0.004) * Math.exp(-part.decay * t);
    const tail = duration - t;
    if (tail < 0.010) env *= Math.max(0, tail / 0.010);
    out[i] = Math.max(-1, Math.min(1, sample * part.volume * env));
  }
  return out;
}

export class GameAudio {
  constructor() {
    this.ctx = null;
    this.master = null;
    this.muted = false;
    this.last = new Map();
    this.buffers = {};
  }

  ensure() {
    if (!this.ctx) {
      const AC = window.AudioContext || window.webkitAudioContext;
      if (!AC) return false;
      try {
        this.ctx = new AC();
      } catch (err) {
        return false;
      }
      this.master = this.ctx.createGain();
      this.master.gain.value = this.muted ? 0 : 1;
      this.master.connect(this.ctx.destination);
      this._buildBuffers();
    }
    if (this.ctx.state === 'suspended') {
      this.ctx.resume().catch(() => {});
    }
    return true;
  }

  _buildBuffers() {
    if (!this.ctx) return;
    for (const [name, parts] of Object.entries(CUES)) {
      const chunks = parts.map(synthPart);
      const total = chunks.reduce((sum, chunk) => sum + chunk.length, 0);
      const buffer = this.ctx.createBuffer(1, total, SAMPLE_RATE);
      const data = buffer.getChannelData(0);
      let offset = 0;
      for (const chunk of chunks) {
        data.set(chunk, offset);
        offset += chunk.length;
      }
      this.buffers[name] = buffer;
    }
  }

  setMuted(muted) {
    this.muted = !!muted;
    if (this.master) {
      this.master.gain.value = this.muted ? 0 : 1;
    }
  }

  toggle() {
    this.setMuted(!this.muted);
    return this.muted;
  }

  play(name, gap = 0.035) {
    if (this.muted) return;
    // Browser autoplay rules: don't create an AudioContext just for hover.
    if (!this.ctx && name === 'hover') return;
    if (!this.ensure()) return;
    const now = performance.now() / 1000;
    if (now - (this.last.get(name) ?? -10) < gap) return;
    const buffer = this.buffers[name];
    if (!buffer) return;
    this.last.set(name, now);
    try {
      const src = this.ctx.createBufferSource();
      src.buffer = buffer;
      src.connect(this.master);
      src.start();
    } catch (err) {
      // Audio is a nice-to-have; never break the game for a sound error.
    }
  }
}
