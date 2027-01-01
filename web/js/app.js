// HOCKEY+ browser edition — application controller.
// Owns screens, input (keyboard + touch), match sessions, WebSocket rooms and
// the requestAnimationFrame loop. Rendering lives in render.js, rules in
// engine.js.

import { WIDTH, HEIGHT, WIN_SCORE, PADDLE_MIN_X, PADDLE_MAX_X, clamp } from './config.js';
import { GameState, makeInput, ZERO_INPUT } from './engine.js';
import { MatchView } from './view.js';
import { Renderer } from './render.js';
import { Renderer3D } from './render3d.js';
import { GameAudio } from './audio.js';
import { CpuBrain, CPU_LEVELS, CPU_DIFFICULTY_LABELS } from './ai.js';
import { RoomClient, onlineAvailable, roomSocketUrl, shareBaseUrl } from './net.js';

const $ = (id) => document.getElementById(id);
const CALLSIGNS = ['NOVA', 'ORBIT', 'COMET', 'PULSE', 'LUNA', 'ASTRO', 'VEGA', 'LYRA', 'RIGEL', 'DRACO'];
const PEER_TIMEOUT_MS = 30000;
const STATE_TIMEOUT_MS = 30000;
// Touch "slide" mode: drag anywhere to move (relative, amplified slightly) and
// press/hold hard to charge.  A measurable pressure jump can also start the
// charge immediately on pressure-sensitive screens.
const SLIDE_GAIN = 1.5;
const SLIDE_HOLD_MS = 240;
const SLIDE_PRESSURE_START = 0.65;
const SLIDE_PRESSURE_DELTA = 0.2;

function randomCallsign() {
  const name = CALLSIGNS[Math.floor(Math.random() * CALLSIGNS.length)];
  return `${name}-${10 + Math.floor(Math.random() * 90)}`;
}

class App {
  constructor() {
    this.canvas = $('game');
    this.renderer = new Renderer(this.canvas);
    this.renderer3d = new Renderer3D(this.canvas);
    this.audio = new GameAudio();
    this.cpu = new CpuBrain();

    this.els = {
      screens: {
        menu: $('screen-menu'), cpu: $('screen-cpu'), localSetup: $('screen-local-setup'),
        howto: $('screen-howto'), host: $('screen-host'),
        join: $('screen-join'), connecting: $('screen-connecting'),
      },
      app: $('app'),
      modals: { paused: $('modal-pause'), over: $('modal-over'), notice: $('modal-notice'), quickStart: $('modal-quick-start') },
      muteBtn: $('mute-btn'), fullscreenBtn: $('fullscreen-btn'), renderModeBtn: $('render-mode-btn'), touchControls: $('touch-controls'), touchMute: document.querySelector('.touch-mute'),
      touchHint: $('touch-mode-hint'),
      toast: $('toast'),
      joinForm: $('join-form'), joinCode: $('join-code'), joinSubmit: $('join-submit'),
      joinError: $('join-error'), joinServerNote: $('join-server-note'),
      connectingCode: $('connecting-code'), connectingStatus: $('connecting-status'),
      hostSubtitle: $('host-subtitle'), hostServerState: $('host-server-state'), hostCode: $('host-code'),
      hostLink: $('host-link'), hostStatus: $('host-status'), hostError: $('host-error'), hostFoot: $('host-foot'),
      btnCopyLink: $('btn-copy-link'), btnCopyCode: $('btn-copy-code'),
      hostPointsRow: $('host-points-row'), hostTimeRow: $('host-time-row'),
      cpuPointsRow: $('cpu-points-row'), cpuTimeRow: $('cpu-time-row'),
      cpuDeviceBtns: $('cpu-device-btns'), cpuDeviceHint: $('cpu-device-hint'),
      hostDeviceBtns: $('host-device-btns'), hostDeviceHint: $('host-device-hint'),
      joinDeviceBtns: $('join-device-btns'), joinDeviceHint: $('join-device-hint'),
      localBlueName: $('local-blue-name'), localRedName: $('local-red-name'),
      localBlueBadge: $('local-blue-badge'), localRedBadge: $('local-red-badge'),
      localBlueNote: $('local-blue-note'), localRedNote: $('local-red-note'),
      localDeviceList: $('local-device-list'), localListHint: $('local-list-hint'), localFoot: $('local-foot'),
      overCard: $('over-card'), overTitle: $('over-title'), overSub: $('over-sub'),
      overScore0: $('over-score-0'), overScore1: $('over-score-1'),
      rematch: $('btn-rematch'), rematchSub: $('rematch-sub'), overLeave: $('btn-over-leave'),
      resume: $('btn-resume'), noticeMsg: $('notice-msg'), noticeLeave: $('btn-notice-leave'),
    };
    this.clusterEls = Array.from(document.querySelectorAll('#touch-controls .dpad'));
    this.tbtnEls = Array.from(document.querySelectorAll('#touch-controls .tbtn'));

    // Persisted mute preference
    try {
      if (localStorage.getItem('hockeyplus-muted') === '1') this.audio.setMuted(true);
    } catch (err) { /* private mode */ }

    // URL options: ?room=ABCD opens the Join screen prefilled; ?touch=1/0
    // forces the on-screen touch controls on or off.
    this.params = new URLSearchParams(location.search);
    const touchParam = this.params.get('touch');
    const coarse = !!(window.matchMedia && window.matchMedia('(pointer: coarse)').matches);
    this.coarse = coarse;
    this.touchForced = touchParam === '1' ? true : touchParam === '0' ? false : null;
    this.touchEnabled = this.touchForced !== null ? this.touchForced : coarse;
    this.touchState = [
      { left: false, right: false, charge: false },
      { left: false, right: false, charge: false },
    ];
    this.touchMode = 'auto';        // 'auto' -> 'slide' or 'dpad' as soon as used
    this.slide = this.newSlideState();
    this.keys = new Set();

    // Session / match state
    this.screen = 'menu';
    this.modal = null;
    this.lastOverKey = null;
    this.callsign = randomCallsign();
    this.room = null;
    this.serverInfo = null;
    this.pendingClientStart = null;
    this.roomCode = '';
    this.shareLink = '';
    this.hostName = '';
    this.hostWaiting = false;
    this.lastHostDots = -1;
    // Host-chosen match rules: first to N points or a timed match.
    this.hostFormat = 'first';
    this.hostPoints = WIN_SCORE;
    this.hostTime = 300;          // 5:00 default timed match
    // CPU match rules (chosen on the CPU setup screen; same defaults).
    this.cpuFormat = 'first';
    this.cpuPoints = WIN_SCORE;
    this.cpuTime = 300;
    // Device chosen for each solo/online mode ('keyboard' or a pad id).
    this.soloDevices = { cpu: 'keyboard', host: 'keyboard', join: 'keyboard' };
    // Local 2P device links (shared keyboard + controllers via Gamepad API).
    this.localDevices = [];
    this.localBlueId = null;
    this.localRedId = null;
    this.padBuffPrev = [false, false];
    this.menuPadPrev = null;
    this.lastMenuPadPoll = 0;
    this.mode = null;
    this.engine = null;
    this.view = null;
    this.currentState = null;
    this.clientState = null;
    this.remoteInput = makeInput();
    this.flipView = false;
    this.cpuDifficulty = 'normal';
    this.matchStatus = '';
    this.matchNotice = null;
    this.matchElapsed = 0;
    // Quick-start tutorial: shown once (first match), then gated by localStorage.
    this.quickStartStep = 0;
    this.quickStartDone = false;
    try {
      this.quickStartDone = localStorage.getItem('hockeyplus-quick-start-done') === '1';
    } catch (err) { /* private mode */ }
    this.rematchClicked = false;
    this.lastRematchSend = 0;
    this.lastSentInput = null;
    this.lastStateTime = 0;
    this.lastPeerTime = 0;
    this.lastHeartbeat = 0;
    this.toastTimer = null;
    this.lastFrameMs = performance.now();

    document.body.classList.toggle('touch-enabled', this.touchEnabled);
    this.bindEvents();
    this.bindTouchControls();
    this.syncMuteUI();
    this.syncFullscreenUI();
    this.syncRenderModeUI();
    this.syncHostSettingsUI();
    this.syncCpuSettingsUI();
    this.syncAllDevicePickers();
    this.showScreen('menu');
    this.loadServerInfo();

    const roomParam = this.normalizeRoom(this.params.get('room'));
    if (roomParam) {
      this.els.joinCode.value = roomParam;
      this.roomCode = roomParam;
      this.showScreen('join');
      this.focusJoinInput();
    }

    requestAnimationFrame((ts) => this.frame(ts));
  }

  // ------------------------------------------------------------ helpers
  normalizeRoom(value) {
    return String(value || '').toUpperCase().replace(/[^A-Z0-9]/g, '').slice(0, 4);
  }

  blurActive() {
    const ae = document.activeElement;
    if (ae && typeof ae.blur === 'function') ae.blur();
  }

  showToast(text) {
    const el = this.els.toast;
    el.textContent = text;
    el.classList.remove('hidden');
    if (this.toastTimer) clearTimeout(this.toastTimer);
    this.toastTimer = setTimeout(() => el.classList.add('hidden'), 1700);
  }

  // ------------------------------------------------------- menu navigation
  menuScope() {
    if (this.modal) return this.els.modals[this.modal] || null;
    return this.els.screens[this.screen] || null;
  }

  menuFocusables() {
    const scope = this.menuScope();
    if (!scope) return [];
    return Array.from(scope.querySelectorAll('button:not([disabled]), [data-action]:not([disabled])'))
      .filter((el) => !el.classList.contains('hidden') && !el.closest('.hidden') && el.getClientRects().length > 0);
  }

  setMenuNavMode(active) {
    document.body.classList.toggle('nav-focus', !!active);
  }

  menuNavigate(dx, dy) {
    if (this.screen === 'match' && !this.modal) return false;
    const els = this.menuFocusables();
    if (!els.length) return false;
    this.setMenuNavMode(true);
    const curIdx = els.indexOf(document.activeElement);
    this.audio.play('hover', 0.04);
    if (curIdx < 0) {
      els[dx < 0 || dy < 0 ? els.length - 1 : 0].focus();
      return true;
    }
    const cur = els[curIdx].getBoundingClientRect();
    const cx = cur.left + cur.width / 2;
    const cy = cur.top + cur.height / 2;
    let best = -1;
    let bestScore = Infinity;
    els.forEach((el, i) => {
      if (i === curIdx) return;
      const r = el.getBoundingClientRect();
      const vx = (r.left + r.width / 2) - cx;
      const vy = (r.top + r.height / 2) - cy;
      const primary = dx ? vx * dx : vy * dy;
      if (primary <= 2) return;
      const perp = dx ? Math.abs(vy) : Math.abs(vx);
      const score = primary + perp * 2.2;
      if (score < bestScore) { bestScore = score; best = i; }
    });
    if (best < 0) {
      // Sequential fallback (useful for single-row or irregular layouts).
      best = (curIdx + (dx < 0 || dy < 0 ? -1 : 1) + els.length) % els.length;
    }
    els[best].focus();
    return true;
  }

  menuConfirm() {
    const els = this.menuFocusables();
    if (!els.length) return false;
    this.setMenuNavMode(true);
    const active = els.includes(document.activeElement) ? document.activeElement : els[0];
    active.click();
    return true;
  }

  menuBack() {
    if (this.modal === 'paused') { this.setMenuNavMode(true); this.requestPause(false); return true; }
    if (this.modal === 'over' || this.modal === 'notice') { this.setMenuNavMode(true); this.leaveMatchToMenu(); return true; }
    if (this.modal === 'quickStart') { this.setMenuNavMode(true); this.completeQuickStart(); return true; }
    if (this.screen === 'match') return false;
    if (this.screen === 'menu') return false;
    this.setMenuNavMode(true);
    this.audio.ensure();
    this.audio.play('click');
    if (this.screen === 'host') this.cancelHost();
    else if (this.screen === 'connecting') this.cancelConnect();
    else this.returnToMenu();
    return true;
  }

  pollMenuGamepad(now) {
    if (now - this.lastMenuPadPoll < 0.03) return;
    this.lastMenuPadPoll = now;
    let pads = [];
    try { pads = navigator.getGamepads ? Array.from(navigator.getGamepads()) : []; } catch (err) { pads = []; }
    const pad = pads.find((p) => p && p.connected !== false);
    if (!pad) { this.menuPadPrev = null; return; }
    const val = (i) => {
      const b = pad.buttons && pad.buttons[i];
      if (!b) return 0;
      if (typeof b === 'object') return Number(b.value ?? (b.pressed ? 1 : 0)) || 0;
      return b ? 1 : 0;
    };
    const axes = pad.axes || [];
    const ax = axes.length ? (Number(axes[0]) || 0) : 0;
    const ay = axes.length > 1 ? (Number(axes[1]) || 0) : 0;
    let dx = 0, dy = 0;
    if (val(14) > 0.5 || ax < -0.55) dx = -1; else if (val(15) > 0.5 || ax > 0.55) dx = 1;
    if (val(12) > 0.5 || ay < -0.55) dy = -1; else if (val(13) > 0.5 || ay > 0.55) dy = 1;
    const confirm = val(0) > 0.5 || val(9) > 0.5;
    const back = val(1) > 0.5;
    const start = val(9) > 0.5;
    const prev = this.menuPadPrev || {
      dx: 0, dy: 0, confirm: false, back: false, start: false, nextAt: 0,
    };
    const liveMatch = this.screen === 'match' && !this.modal;
    if (liveMatch) {
      // In live Local 2P the face buttons belong to gameplay (A charge, B buff).
      // Only Start pauses from a live match; other modes may use Start too.
      if (start && !prev.start) {
        this.setMenuNavMode(true);
        this.requestPause(true);
        this.menuPadPrev = { dx: 0, dy: 0, confirm: true, back: false, start: true, nextAt: now + 0.4 };
      } else {
        this.menuPadPrev = null;
      }
      return;
    }
    let nextAt = prev.nextAt || 0;
    if (dx || dy) {
      if (dx !== prev.dx || dy !== prev.dy) {
        this.menuNavigate(dx, dy);
        nextAt = now + 0.36;
      } else if (now >= nextAt) {
        this.menuNavigate(dx, dy);
        nextAt = now + 0.13;
      }
    }
    if (confirm && !prev.confirm) this.menuConfirm();
    if (back && !prev.back) this.menuBack();
    this.menuPadPrev = { dx, dy, confirm, back, start, nextAt };
  }

  syncMuteUI() {
    const label = this.audio.muted ? 'SOUND OFF' : 'SOUND ON';
    this.els.muteBtn.textContent = label;
    this.els.touchMute.textContent = label;
    this.els.muteBtn.classList.toggle('off', this.audio.muted);
  }

  toggleMute() {
    const muted = this.audio.toggle();
    try { localStorage.setItem('hockeyplus-muted', muted ? '1' : '0'); } catch (err) { /* ignore */ }
    this.syncMuteUI();
    this.showToast(muted ? 'SOUND MUTED' : 'SOUND ON');
  }

  toggleFullscreen() {
    try {
      if (!document.fullscreenElement) {
        const el = document.documentElement;
        if (el.requestFullscreen) el.requestFullscreen().then(() => this.syncFullscreenUI()).catch(() => {});
      } else if (document.exitFullscreen) {
        document.exitFullscreen().then(() => this.syncFullscreenUI()).catch(() => {});
      }
    } catch (err) { /* unsupported */ }
  }

  syncFullscreenUI() {
    if (!this.els.fullscreenBtn) return;
    const active = !!document.fullscreenElement;
    this.els.fullscreenBtn.textContent = active ? '⛶ EXIT FULLSCREEN' : '⛶ FULLSCREEN';
  }

  syncRenderModeUI() {
    const mode = this.renderer3d.getRenderMode();
    const button = this.els.renderModeBtn;
    if (!button) return;
    const label = `${mode.toUpperCase()} VIEW`;
    const pressed = mode === '3d' ? 'true' : 'false';
    if (button.textContent !== label) button.textContent = label;
    if (button.classList.contains('active') !== (mode === '3d')) button.classList.toggle('active');
    if (button.getAttribute('aria-pressed') !== pressed) button.setAttribute('aria-pressed', pressed);
  }

  _toggleRenderMode3D() {
    const was3d = this.renderer3d.getRenderMode() === '3d';
    this.renderer3d.setRenderMode(was3d ? '2d' : '3d');
    this.syncRenderModeUI();
    this.showToast(`3D VIEW ${this.renderer3d.getRenderMode().toUpperCase()}`);
  }

  showError(el, message) {
    el.textContent = message;
    el.classList.remove('hidden');
  }

  hideError(el) {
    el.textContent = '';
    el.classList.add('hidden');
  }

  copyText(text, label) {
    if (!text) return;
    const fallback = () => {
      let ok = false;
      try {
        const ta = document.createElement('textarea');
        ta.value = text;
        ta.setAttribute('readonly', '');
        ta.style.cssText = 'position:fixed;left:-9999px;top:0;opacity:0';
        document.body.appendChild(ta);
        ta.select();
        ta.setSelectionRange(0, text.length);
        ok = document.execCommand('copy');
        ta.remove();
      } catch (err) { ok = false; }
      this.showToast(ok ? label : 'COPY FAILED — SELECT THE TEXT');
    };
    if (navigator.clipboard && window.isSecureContext) {
      navigator.clipboard.writeText(text).then(() => this.showToast(label)).catch(fallback);
    } else {
      fallback();
    }
  }

  shareBase() {
    return shareBaseUrl(this.serverInfo);
  }

  updateJoinServerNote() {
    if (!onlineAvailable()) {
      this.els.joinServerNote.textContent = 'ONLINE PLAY NEEDS THE BUNDLED ROOM SERVER (python web_server.py)';
      return;
    }
    const base = this.shareBase().replace(/\/$/, '');
    this.els.joinServerNote.textContent = `ROOM SERVER: ${base}`;
  }

  async loadServerInfo() {
    if (!onlineAvailable()) {
      this.updateJoinServerNote();
      return;
    }
    try {
      const res = await fetch('/api/info', { cache: 'no-store' });
      if (res.ok) this.serverInfo = await res.json();
    } catch (err) { /* server info is optional */ }
    this.updateJoinServerNote();
    if (this.screen === 'host' && this.roomCode) {
      this.buildShareLink();
      this.updateHostReadyUI();
    }
  }

  clearRoomParam() {
    try {
      const url = new URL(location.href);
      if (!url.searchParams.has('room')) return;
      url.searchParams.delete('room');
      const qs = url.searchParams.toString();
      history.replaceState(null, '', url.pathname + (qs ? `?${qs}` : ''));
    } catch (err) { /* ignore */ }
  }

  // -------------------------------------------------------- screen plumbing
  hideModalsDom() {
    for (const el of Object.values(this.els.modals)) el.classList.add('hidden');
    this.modal = null;
    this.lastOverKey = null;
  }

  showScreen(name) {
    this.screen = name;
    for (const [key, el] of Object.entries(this.els.screens)) {
      el.classList.toggle('hidden', key !== name);
    }
    if (name === 'cpu' || name === 'host' || name === 'join') this.syncAllDevicePickers();
    if (name !== 'match') {
      this.hideModalsDom();
    }
    this.updateJoinServerNote();
    this.updateTouchVisibility();
  }

  returnToMenu() {
    this.closeRoom();
    this.setHeldClear();
    this.mode = null;
    this.engine = null;
    this.view = null;
    this.currentState = null;
    this.clientState = null;
    this.remoteInput = makeInput();
    this.flipView = false;
    this.matchNotice = null;
    this.pendingClientStart = null;
    this.rematchClicked = false;
    this.roomCode = '';
    this.shareLink = '';
    this.hostName = '';
    this.hostWaiting = false;
    this.cpu.reset();
    this.hideModalsDom();
    this.clearRoomParam();
    this.showScreen('menu');
  }

  leaveMatchToMenu() {
    this.returnToMenu();
  }

  // --------------------------------------------------------------- actions
  handleAction(action, data = {}) {
    switch (action) {
      case 'host': this.startHost(); break;
      case 'join': this.gotoJoin(); break;
      case 'cpu': this.showScreen('cpu'); break;
      case 'cpu_start': this.startCpu(data.difficulty || 'normal'); break;
      case 'local': this.showLocalSetup(); break;
      case 'local_refresh': this.refreshLocalDevices(true); break;
      case 'local_start': this.startLocalMatch(); break;
      case 'local_pick': this.assignLocalDevice(+data.slot, data.device); break;
      case 'howto': this.showScreen('howto'); break;
      case 'back': this.returnToMenu(); break;
      case 'cancel_host': this.cancelHost(); break;
      case 'cancel_connect': this.cancelConnect(); break;
      case 'copy_link': this.copyText(this.shareLink, 'ROOM LINK COPIED'); break;
      case 'copy_code': this.copyText(this.roomCode, 'ROOM CODE COPIED'); break;
      case 'host_format':
        this.hostFormat = data.value === 'timed' ? 'timed' : 'first';
        this.syncHostSettingsUI();
        break;
      case 'host_points':
        this.hostPoints = [3, 5, 7, 10].includes(+data.value) ? +data.value : WIN_SCORE;
        this.syncHostSettingsUI();
        break;
      case 'host_time':
        this.hostTime = [60, 120, 180, 300].includes(+data.value) ? +data.value : 300;
        this.syncHostSettingsUI();
        break;
      case 'cpu_format':
        this.cpuFormat = data.value === 'timed' ? 'timed' : 'first';
        this.syncCpuSettingsUI();
        break;
      case 'cpu_points':
        this.cpuPoints = [3, 5, 7, 10].includes(+data.value) ? +data.value : WIN_SCORE;
        this.syncCpuSettingsUI();
        break;
      case 'cpu_time':
        this.cpuTime = [60, 120, 180, 300].includes(+data.value) ? +data.value : 300;
        this.syncCpuSettingsUI();
        break;
      case 'device_pick': this.pickSoloDevice(data.mode, data.device); break;
      case 'device_refresh': this.syncAllDevicePickers(); break;
      case 'resume': this.requestPause(false); break;
      case 'pause_toggle':
        if (this.screen === 'match' && this.mode) {
          if (this.modal === 'paused') this.requestPause(false);
          else if (!this.modal) this.requestPause(true);
        }
        break;
      case 'rematch': this.requestRematch(); break;
      case 'leave': this.leaveMatchToMenu(); break;
      case 'mute': this.toggleMute(); break;
      case 'fullscreen': this.toggleFullscreen(); break;
      case 'render_mode': this._toggleRenderMode3D(); break;
      case 'quick_start_next': this.nextQuickStartStep(); break;
      case 'quick_start_skip': this.completeQuickStart(); break;
      default: break;
    }
  }

  prepareLocalMatch(mode, status, engine = null) {
    this.closeRoom();
    this.pendingClientStart = null;
    this.setHeldClear();
    this.mode = mode;
    this.engine = engine || new GameState(WIN_SCORE);
    this.view = new MatchView(this.audio);
    this.view.flipped = false;
    this.flipView = false;
    this.currentState = this.engine.snapshot();
    this.clientState = null;
    this.remoteInput = makeInput();
    this.matchNotice = null;
    this.matchElapsed = 0;
    this.rematchClicked = false;
    this.matchStatus = status;
    this.lastOverKey = null;
    this.padBuffPrev = [false, false];
    this.cpu.reset();
    this.hideModalsDom();
    this.showScreen('match');
    this.maybeShowQuickStart();
    this.resetTouchMode();
    this.blurActive();
  }

  // ------------------------------------------------------------- devices
  discoverControllers() {
    const controllers = [];
    let pads = [];
    try {
      if (typeof navigator.getGamepads === 'function') {
        pads = Array.from(navigator.getGamepads()).filter((p) => p && p.connected !== false);
      }
    } catch (err) { pads = []; }
    for (const pad of pads) {
      const rawId = String(pad.id || 'Controller');
      const bluetooth = /bluetooth|\bbt\b/i.test(rawId);
      const cleaned = rawId.replace(/\s*\([^)]*\)\s*/g, ' ').replace(/\s+/g, ' ').trim();
      const name = cleaned || `Controller ${pad.index + 1}`;
      controllers.push({
        id: `pad:${pad.index}:${rawId}`, category: 'controller', name,
        kind: bluetooth ? 'Bluetooth Controller' : 'Controller',
        badge: bluetooth ? 'BT CONTROLLER' : 'CONTROLLER',
        bluetooth, readable: true, padIndex: pad.index, controllerId: rawId,
      });
    }
    return controllers;
  }

  deviceHintText(selectedDev, controllers) {
    const secure = window.isSecureContext !== false;
    const padApi = typeof navigator.getGamepads === 'function';
    if (!secure || !padApi) {
      const localUrl = `http://127.0.0.1:${location.port || '8080'}/`;
      return !secure
        ? `CONTROLLERS NEED A SECURE PAGE (LOCALHOST / HTTPS) · OPEN ${localUrl} ON THIS COMPUTER`
        : 'THIS BROWSER DOES NOT SUPPORT THE GAMEPAD API · KEYBOARD ONLY';
    }
    if (selectedDev && selectedDev.category === 'controller') {
      return 'CONTROLLER: LEFT STICK / D-PAD MOVE · A / B / X / RT CHARGE · Y STORED BUFF (QUICK)';
    }
    if (!controllers.length) {
      return 'KEYBOARD: A/D OR ARROWS MOVE · SPACE CHARGE · Q/E STORED BUFF · PRESS A BUTTON ON A CONTROLLER, THEN REFRESH';
    }
    return 'KEYBOARD: A/D OR ARROWS MOVE · SPACE CHARGE · Q/E STORED BUFF · PICK A CONTROLLER ABOVE TO USE IT';
  }

  syncDevicePicker(mode) {
    const wrap = this.els[`${mode}DeviceBtns`];
    const hint = this.els[`${mode}DeviceHint`];
    if (!wrap) return;
    const controllers = this.discoverControllers();
    const ids = new Set(controllers.map((d) => d.id));
    if (this.soloDevices[mode] !== 'keyboard' && !ids.has(this.soloDevices[mode])) {
      this.soloDevices[mode] = 'keyboard';
    }
    const selectedId = this.soloDevices[mode];
    wrap.replaceChildren();
    const addBtn = (label, deviceId, title) => {
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'seg-btn' + (selectedId === deviceId ? ' active' : '');
      btn.dataset.action = 'device_pick';
      btn.dataset.mode = mode;
      btn.dataset.device = deviceId;
      btn.textContent = label;
      if (title) btn.title = title;
      wrap.appendChild(btn);
    };
    addBtn('KEYBOARD', 'keyboard', 'Keyboard and touch controls');
    for (const dev of controllers) {
      const short = dev.name.length > 20 ? dev.name.slice(0, 19).trim() + '…' : dev.name;
      addBtn(short, dev.id, `${dev.name} · ${dev.badge}`);
    }
    const refresh = document.createElement('button');
    refresh.type = 'button';
    refresh.className = 'seg-btn seg-refresh';
    refresh.dataset.action = 'device_refresh';
    refresh.textContent = 'REFRESH';
    refresh.title = 'Scan for controllers again';
    wrap.appendChild(refresh);
    const selectedDev = selectedId === 'keyboard'
      ? null
      : controllers.find((d) => d.id === selectedId) || null;
    if (hint) {
      hint.textContent = this.deviceHintText(selectedDev, controllers);
      hint.classList.toggle('warn', window.isSecureContext === false || typeof navigator.getGamepads !== 'function');
    }
  }

  syncAllDevicePickers() {
    for (const mode of ['cpu', 'host', 'join']) this.syncDevicePicker(mode);
  }

  pickSoloDevice(mode, deviceId) {
    if (!['cpu', 'host', 'join'].includes(mode)) return;
    if (deviceId !== 'keyboard' && !this.discoverControllers().some((d) => d.id === deviceId)) return;
    this.soloDevices[mode] = deviceId;
    this.syncDevicePicker(mode);
  }

  selectedPadIndex(mode) {
    const modeKey = mode === 'client' ? 'join' : mode;
    const id = this.soloDevices[modeKey];
    if (!id || id === 'keyboard' || !id.startsWith('pad:')) return null;
    const idx = Number(id.slice(4).split(':')[0]);
    return Number.isInteger(idx) ? idx : null;
  }

  // ---------------------------------------------------------- local 2P setup
  discoverBrowserDevices() {
    return [{
      id: 'keyboard:shared', category: 'keyboard', name: 'Keyboard (shared)', kind: 'Keyboard',
      badge: 'SHARED', bluetooth: false, readable: false, padIndex: null,
    }, ...this.discoverControllers()];
  }

  defaultLocalLinks() {
    const devices = this.localDevices;
    const controllers = devices.filter((d) => d.category === 'controller');
    const keyboard = devices.find((d) => d.category === 'keyboard') || devices[0];
    let blue, red;
    if (controllers.length >= 2) { blue = controllers[0]; red = controllers[1]; }
    else if (controllers.length === 1) { blue = controllers[0]; red = keyboard || controllers[0]; }
    else { blue = keyboard || null; red = blue; }
    this.localBlueId = blue ? blue.id : null;
    this.localRedId = red ? red.id : null;
  }

  showLocalSetup() {
    this.closeRoom();
    this.hideModalsDom();
    this.localDevices = this.discoverBrowserDevices();
    this.defaultLocalLinks();
    this.showScreen('localSetup');
    this.syncLocalSetupUI();
  }

  refreshLocalDevices(preserve = true) {
    const oldBlue = this.localBlueId, oldRed = this.localRedId;
    this.localDevices = this.discoverBrowserDevices();
    const ids = new Set(this.localDevices.map((d) => d.id));
    if (preserve && ids.has(oldBlue) && ids.has(oldRed)) {
      this.localBlueId = oldBlue; this.localRedId = oldRed;
    } else {
      this.defaultLocalLinks();
    }
    this.syncLocalSetupUI();
  }

  assignLocalDevice(slot, deviceId) {
    const ids = this.localDevices.map((d) => d.id);
    if (!ids.includes(deviceId)) return;
    if (slot === 0) {
      if (deviceId === this.localBlueId) return;
      const oldBlue = this.localBlueId;
      this.localBlueId = deviceId;
      if (ids.length >= 2 && this.localRedId === deviceId) {
        this.localRedId = ids.includes(oldBlue) ? oldBlue : ids.find((id) => id !== deviceId);
      }
    } else {
      if (deviceId === this.localRedId) return;
      const oldRed = this.localRedId;
      this.localRedId = deviceId;
      if (ids.length >= 2 && this.localBlueId === deviceId) {
        this.localBlueId = ids.includes(oldRed) ? oldRed : ids.find((id) => id !== deviceId);
      }
    }
    this.syncLocalSetupUI();
  }

  _localDevice(id) { return this.localDevices.find((d) => d.id === id) || null; }

  _localDeviceClass(dev) {
    if (!dev) return 'keyboard';
    if (dev.category === 'controller') return dev.bluetooth ? 'bluetooth' : 'controller';
    return dev.bluetooth ? 'bluetooth' : 'keyboard';
  }

  _localDeviceNote(dev, team = 0, fullKeyboard = false) {
    if (!dev) return '';
    if (dev.category === 'controller') return 'LIVE · STICK/D-PAD MOVE · A/B/X/RT CHARGE · Y QUICK BUFF';
    if (fullKeyboard) return 'REGULAR KEYBOARD · A/D OR ←/→ MOVE · SPACE CHARGE · Q/E BUFF';
    return team === 1
      ? 'SHARED KEYBOARD · ←/→ MOVE · R-SHIFT/ENTER CHARGE · E BUFF'
      : 'SHARED KEYBOARD · A/D MOVE · SPACE CHARGE · Q BUFF';
  }

  _localStatusText() {
    const blue = this._localDevice(this.localBlueId);
    const red = this._localDevice(this.localRedId);
    if (!blue && !red) return 'SHARED KEYBOARD  ·  RED: A/D + SPACE + Q  ·  BLUE: ARROWS + R-SHIFT + E';
    if (blue && red && blue.id === red.id) {
      return `SHARED ${blue.badge}  ·  RED: A/D + SPACE + Q  ·  BLUE: ARROWS + R-SHIFT/ENTER + E`;
    }
    const short = (d) => (d ? (d.name.length > 18 ? d.name.slice(0, 17).trim() + '…' : d.name) : '—');
    const parts = [];
    if (blue) parts.push(`BLUE: ${short(blue)} [${blue.badge}]`);
    if (red) parts.push(`RED: ${short(red)} [${red.badge}]`);
    return parts.join('  ·  ');
  }

  syncLocalSetupUI() {
    if (!this.els.localDeviceList) return;
    const setCard = (team, nameEl, badgeEl, noteEl) => {
      const dev = this._localDevice(team === 1 ? this.localBlueId : this.localRedId);
      const other = this._localDevice(team === 1 ? this.localRedId : this.localBlueId);
      const fullKbd = !!(dev && dev.category !== 'controller' && other && other.category === 'controller');
      nameEl.textContent = dev ? dev.name : 'No device';
      badgeEl.textContent = dev ? dev.badge : 'NONE';
      badgeEl.className = 'local-badge ' + this._localDeviceClass(dev);
      if (dev && dev.category === 'controller') {
        noteEl.textContent = this._localDeviceNote(dev, team, false);
        noteEl.className = 'local-link-note';
      } else if (dev) {
        noteEl.textContent = this._localDeviceNote(dev, team, fullKbd);
        noteEl.className = 'local-link-note' + (fullKbd ? '' : ' warn');
      } else {
        noteEl.textContent = '';
        noteEl.className = 'local-link-note';
      }
    };
    setCard(1, this.els.localBlueName, this.els.localBlueBadge, this.els.localBlueNote);
    setCard(0, this.els.localRedName, this.els.localRedBadge, this.els.localRedNote);

    const list = this.els.localDeviceList;
    list.replaceChildren();
    if (!this.localDevices.length) {
      const empty = document.createElement('div');
      empty.className = 'local-empty';
      empty.textContent = 'No devices detected. Press a button on a controller, then press REFRESH.';
      list.appendChild(empty);
    }
    for (const dev of this.localDevices) {
      const row = document.createElement('div');
      row.className = 'local-device-row';
      const badge = document.createElement('span');
      badge.className = 'local-device-badge ' + this._localDeviceClass(dev);
      badge.textContent = dev.badge;
      const info = document.createElement('div');
      info.className = 'local-device-info';
      const name = document.createElement('div');
      name.className = 'local-device-name';
      name.textContent = dev.name;
      const status = document.createElement('div');
      const isCtrl = dev.category === 'controller';
      status.className = 'local-device-status' + (isCtrl ? ' live' : '');
      status.textContent = isCtrl ? 'LIVE · CONTROLLER' : 'SHARED KEYBOARD · BOTH PLAYERS CAN USE IT';
      info.append(name, status);
      const pickWrap = document.createElement('div');
      pickWrap.className = 'local-pick-btns';
      for (const [slot, label, cls] of [[0, 'BLUE', 'blue'], [1, 'RED', 'red']]) {
        const active = slot === 0 ? this.localBlueId === dev.id : this.localRedId === dev.id;
        const btn = document.createElement('button');
        btn.type = 'button';
        btn.className = `local-pick ${cls}${active ? ' active' : ''}`;
        btn.dataset.action = 'local_pick';
        btn.dataset.slot = String(slot);
        btn.dataset.device = dev.id;
        btn.textContent = label;
        pickWrap.appendChild(btn);
      }
      row.append(badge, info, pickWrap);
      list.appendChild(row);
    }
    const hasCtrl = this.localDevices.some((d) => d.category === 'controller');
    const linkedCtrl = [this._localDevice(this.localBlueId), this._localDevice(this.localRedId)]
      .some((d) => d && d.category === 'controller');
    const padApi = typeof navigator.getGamepads === 'function';
    const secure = window.isSecureContext !== false;
    if (!secure || !padApi) {
      const localUrl = `http://127.0.0.1:${location.port || '8080'}/`;
      this.els.localListHint.textContent = !secure
        ? 'CONTROLLERS NEED A SECURE PAGE (LOCALHOST / HTTPS)'
        : 'THIS BROWSER DOES NOT SUPPORT THE GAMEPAD API';
      this.els.localFoot.textContent = !secure
        ? `OPEN ${localUrl} ON THIS COMPUTER (NOT ${location.host}) TO DETECT CONTROLLERS · SHARED KEYBOARD STILL WORKS`
        : 'SHARED KEYBOARD: RED USES A/D + SPACE + Q · BLUE USES ARROWS + R-SHIFT/ENTER + E';
      this.els.localFoot.className = 'local-foot warn';
      return;
    }
    this.els.localListHint.textContent = this.localDevices.length >= 2
      ? 'SELECTING THE OTHER SIDE\'S DEVICE SWAPS THEM'
      : 'PRESS A BUTTON ON A CONTROLLER, THEN REFRESH IF IT IS NOT LISTED';
    const blueDev = this._localDevice(this.localBlueId);
    const redDev = this._localDevice(this.localRedId);
    const blueCtrl = !!(blueDev && blueDev.category === 'controller');
    const redCtrl = !!(redDev && redDev.category === 'controller');
    if (blueCtrl && redCtrl) {
      this.els.localFoot.textContent = 'BLUE + RED CONTROLLER: STICK / D-PAD MOVE · A / B / X / RT CHARGE · Y QUICK STORED BUFF';
    } else if (!blueCtrl && !redCtrl) {
      this.els.localFoot.textContent = hasCtrl
        ? 'CONTROLLER DETECTED · PICK IT ABOVE · SHARED KEYBOARD: RED A/D + SPACE + Q · BLUE ←/→ + R-SHIFT/ENTER + E'
        : 'SHARED KEYBOARD: RED USES A/D + SPACE + Q · BLUE USES ARROWS + R-SHIFT/ENTER + E';
    } else {
      const ctrlTeam = blueCtrl ? 'BLUE' : 'RED';
      const kbdTeam = blueCtrl ? 'RED' : 'BLUE';
      this.els.localFoot.textContent =
        `${ctrlTeam} CONTROLLER: STICK/D-PAD · A/B/X/RT CHARGE · Y QUICK BUFF  ·  ${kbdTeam} KEYBOARD: A/D OR ←/→ MOVE · SPACE CHARGE · Q/E BUFF`;
    }
    this.els.localFoot.className = 'local-foot';
  }

  startLocalMatch() {
    this.padBuffPrev = [false, false];
    this.prepareLocalMatch('local', this._localStatusText());
  }

  startLocal() {
    // Direct-start compatibility (e.g. tests/tools that bypass the setup screen).
    this.startLocalMatch();
  }

  startCpu(difficulty = 'normal') {
    const level = Object.prototype.hasOwnProperty.call(CPU_LEVELS, difficulty) ? difficulty : 'normal';
    this.cpuDifficulty = level;
    this.cpu.setDifficulty(level);
    const timed = this.cpuFormat === 'timed';
    const engine = new GameState(
      timed ? WIN_SCORE : this.cpuPoints,
      null,
      timed ? this.cpuTime : 0,
    );
    this.prepareLocalMatch(
      'cpu',
      `YOU ARE BLUE  ·  ${CPU_DIFFICULTY_LABELS[level]} DIFFICULTY  ·  DEFEND THE BOTTOM`,
      engine,
    );
  }

  // --------------------------------------------------------------- online
  closeRoom() {
    const room = this.room;
    this.room = null;
    this.pendingClientStart = null;
    if (room) room.close();
  }

  gotoJoin(prefill = null, error = null) {
    this.closeRoom();
    this.hideModalsDom();
    this.clearRoomParam();
    if (prefill !== null) this.els.joinCode.value = this.normalizeRoom(prefill);
    this.hideError(this.els.joinError);
    this.showScreen('join');
    if (error) this.showError(this.els.joinError, error);
    this.focusJoinInput();
  }

  focusJoinInput() {
    if (this.coarse) return;
    try {
      this.els.joinCode.focus({ preventScroll: true });
      this.els.joinCode.select();
    } catch (err) { /* ignore */ }
  }

  resetHostUI() {
    this.roomCode = '';
    this.shareLink = '';
    this.els.hostCode.textContent = '····';
    this.els.hostLink.textContent = 'Connecting to the room server…';
    this.els.hostServerState.textContent = 'CONNECTING…';
    this.els.hostSubtitle.textContent = 'OPENING A ROOM...';
    this.els.hostStatus.textContent = 'OPENING ROOM...';
    this.els.btnCopyLink.disabled = true;
    this.els.btnCopyCode.disabled = true;
    this.els.hostFoot.textContent = 'PRESS C TO COPY THE ROOM CODE  ·  ESC TO CANCEL';
    this.hideError(this.els.hostError);
    this.hostWaiting = false;
    this.lastHostDots = -1;
  }

  syncHostSettingsUI() {
    const timed = this.hostFormat === 'timed';
    document.querySelectorAll('[data-action="host_format"]').forEach((el) => {
      el.classList.toggle('active', el.dataset.value === this.hostFormat);
    });
    document.querySelectorAll('[data-action="host_points"]').forEach((el) => {
      el.classList.toggle('active', +el.dataset.value === this.hostPoints);
    });
    document.querySelectorAll('[data-action="host_time"]').forEach((el) => {
      el.classList.toggle('active', +el.dataset.value === this.hostTime);
    });
    if (this.els.hostPointsRow) this.els.hostPointsRow.classList.toggle('hidden', timed);
    if (this.els.hostTimeRow) this.els.hostTimeRow.classList.toggle('hidden', !timed);
  }

  syncCpuSettingsUI() {
    const timed = this.cpuFormat === 'timed';
    document.querySelectorAll('[data-action="cpu_format"]').forEach((el) => {
      el.classList.toggle('active', el.dataset.value === this.cpuFormat);
    });
    document.querySelectorAll('[data-action="cpu_points"]').forEach((el) => {
      el.classList.toggle('active', +el.dataset.value === this.cpuPoints);
    });
    document.querySelectorAll('[data-action="cpu_time"]').forEach((el) => {
      el.classList.toggle('active', +el.dataset.value === this.cpuTime);
    });
    if (this.els.cpuPointsRow) this.els.cpuPointsRow.classList.toggle('hidden', timed);
    if (this.els.cpuTimeRow) this.els.cpuTimeRow.classList.toggle('hidden', !timed);
  }

  updateHostReadyUI() {
    this.els.hostCode.textContent = this.roomCode || '····';
    this.els.hostLink.textContent = this.shareLink || '—';
    this.els.hostServerState.textContent = 'ROOM OPEN';
    this.els.btnCopyLink.disabled = !this.shareLink;
    this.els.btnCopyCode.disabled = !this.roomCode;
    this.hideError(this.els.hostError);
    this.hostWaiting = !!this.roomCode;
    this.lastHostDots = -1;
  }

  showHostError(message) {
    this.hostWaiting = false;
    this.roomCode = '';
    this.shareLink = '';
    this.els.hostCode.textContent = '····';
    this.els.hostLink.textContent = '—';
    this.els.hostServerState.textContent = 'OFFLINE';
    this.els.hostSubtitle.textContent = 'ROOM SERVER UNAVAILABLE';
    this.els.hostStatus.textContent = 'SERVER OFFLINE';
    this.els.btnCopyLink.disabled = true;
    this.els.btnCopyCode.disabled = true;
    this.showError(this.els.hostError, message);
  }

  updateHostDots(now) {
    if (this.screen !== 'host' || !this.hostWaiting) return;
    const dots = '.'.repeat(1 + (Math.floor(now * 2) % 3));
    const count = dots.length;
    if (count === this.lastHostDots) return;
    this.lastHostDots = count;
    this.els.hostSubtitle.textContent = 'WAITING FOR A CHALLENGER' + dots;
    this.els.hostStatus.textContent = 'WAITING FOR A CHALLENGER' + dots;
  }

  buildShareLink() {
    const base = this.shareBase();
    this.shareLink = `${base}?room=${this.roomCode}`;
  }

  startHost() {
    this.returnToMenu();
    this.resetHostUI();
    this.audio.ensure();
    this.showScreen('host');
    if (!onlineAvailable()) {
      this.showHostError('Online play needs the bundled room server. Start it with: python web_server.py');
      return;
    }
    const room = new RoomClient(roomSocketUrl());
    this.room = room;
    this.roomCode = '';
    this.shareLink = '';

    room.on('room', (msg) => {
      if (this.room !== room) return;
      this.roomCode = this.normalizeRoom(msg.code);
      this.buildShareLink();
      this.updateHostReadyUI();
    });
    room.on('peer', (msg) => {
      if (this.room !== room) return;
      if (this.screen === 'host') this.startHostMatch(msg.name || 'CHALLENGER');
    });
    room.on('input', (msg) => {
      if (this.room !== room || this.mode !== 'host' || !this.engine) return;
      this.lastPeerTime = performance.now();
      this.remoteInput = makeInput(msg.l, msg.r, msg.c);
    });
    room.on('use', () => {
      if (this.room !== room || this.mode !== 'host' || !this.engine) return;
      this.lastPeerTime = performance.now();
      if (this.engine.activateBuff(1)) {
        this.currentState = this.engine.snapshot();
        if (this.room && this.room.isOpen()) this.room.send(this.currentState);
      }
    });
    room.on('pause', (msg) => {
      if (this.room !== room || this.mode !== 'host' || !this.engine) return;
      this.lastPeerTime = performance.now();
      if ('v' in msg) {
        this.engine.setPaused(!!msg.v);
        this.currentState = this.engine.snapshot();
        this.syncModal(this.currentState);
      }
    });
    room.on('rematch', () => {
      if (this.room !== room || this.mode !== 'host' || !this.engine) return;
      this.lastPeerTime = performance.now();
      this.engine.requestRematch(1);
      this.currentState = this.engine.snapshot();
      this.syncModal(this.currentState);
    });
    room.on('ping', (msg) => {
      if (this.room !== room) return;
      if (this.mode === 'host') this.lastPeerTime = performance.now();
      room.send({ t: 'pong', ts: msg.ts });
    });
    room.on('peer_left', (msg) => {
      if (this.room !== room) return;
      if (this.mode === 'host' && this.screen === 'match') {
        this.setNotice(msg.msg || 'Opponent disconnected.');
      } else if (this.screen === 'host') {
        this.closeRoom();
        this.showHostError(msg.msg || 'The room was closed.');
      }
    });
    room.on('error', (msg) => {
      if (this.room !== room) return;
      if (this.screen === 'host') {
        this.closeRoom();
        this.showHostError(msg.msg || 'Room server error.');
      }
    });
    room.on('close', () => {
      if (this.room !== room) return;
      this.room = null;
      if (this.screen === 'host') {
        this.showHostError('Lost connection to the room server.');
      } else if (this.mode === 'host' && this.screen === 'match' && this.modal !== 'notice') {
        this.setNotice('Connection to the room server was lost.');
      }
    });

    room.connect(4500).then(() => {
      if (this.room !== room) return;
      room.send({ t: 'create', name: this.callsign });
    }).catch(() => {
      if (this.room !== room) return;
      this.closeRoom();
      this.showHostError('Could not reach the room server. Start it with: python web_server.py');
    });
  }

  cancelHost() {
    this.closeRoom();
    this.hostWaiting = false;
    this.returnToMenu();
  }

  startHostMatch(peerName) {
    this.mode = 'host';
    const timed = this.hostFormat === 'timed';
    this.engine = new GameState(
      timed ? WIN_SCORE : this.hostPoints,
      null,
      timed ? this.hostTime : 0,
    );
    this.view = new MatchView(this.audio);
    this.view.flipped = true;      // LAN host POV: RED at the bottom
    this.flipView = true;
    this.currentState = this.engine.snapshot();
    this.remoteInput = makeInput();
    this.matchStatus = `YOU ARE RED  ·  VS ${String(peerName || 'CHALLENGER').toUpperCase()}  ·  ROOM ${this.roomCode}`;
    this.matchNotice = null;
    this.matchElapsed = 0;
    this.rematchClicked = false;
    this.lastPeerTime = performance.now();
    this.lastHeartbeat = 0;
    this.lastSentInput = null;
    this.lastOverKey = null;
    this.padBuffPrev = [false, false];
    this.cpu.reset();
    this.hideModalsDom();
    this.showScreen('match');
    this.maybeShowQuickStart();
    this.resetTouchMode();
    this.blurActive();
    this.setHeldClear();
  }

  submitJoin() {
    const code = this.normalizeRoom(this.els.joinCode.value);
    this.els.joinCode.value = code;
    if (code.length !== 4) {
      this.audio.play('wall', 0.1);
      this.showError(this.els.joinError, 'Enter the 4-character room code.');
      this.focusJoinInput();
      return;
    }
    if (!onlineAvailable()) {
      this.audio.play('wall', 0.1);
      this.showError(this.els.joinError, 'Online play needs the bundled room server. Run: python web_server.py');
      return;
    }
    this.hideError(this.els.joinError);
    this.beginJoin(code);
  }

  async beginJoin(code) {
    this.closeRoom();
    this.hideModalsDom();
    this.roomCode = code;
    this.els.connectingCode.textContent = code;
    this.els.connectingStatus.textContent = 'CONNECTING TO ROOM SERVER...';
    this.showScreen('connecting');

    const room = new RoomClient(roomSocketUrl());
    this.room = room;
    room.on('start', (msg) => {
      if (this.room !== room) return;
      this.pendingClientStart = { host: String(msg.host || 'HOST'), code: this.normalizeRoom(msg.code) || code };
      this.els.connectingStatus.textContent = 'WAITING FOR THE RINK...';
    });
    room.on('state', (msg) => {
      if (this.room !== room) return;
      this.lastStateTime = performance.now();
      if (this.pendingClientStart) {
        const pending = this.pendingClientStart;
        this.pendingClientStart = null;
        this.startClientMatch(pending.host, pending.code);
      }
      if (this.mode === 'client' && this.screen === 'match') {
        this.clientState = msg;
        this.currentState = msg;
      }
    });
    room.on('error', (msg) => {
      if (this.room !== room) return;
      this.handleJoinFailure(msg.msg || 'Could not join that room.');
    });
    room.on('peer_left', (msg) => {
      if (this.room !== room) return;
      if (this.mode === 'client' && this.screen === 'match') {
        this.setNotice(msg.msg || 'The host closed the room.');
      } else if (this.screen === 'connecting') {
        this.handleJoinFailure(msg.msg || 'The host closed the room.');
      }
    });
    room.on('close', () => {
      if (this.room !== room) return;
      this.room = null;
      if (this.screen === 'connecting') {
        this.handleJoinFailure('Could not reach the room server. Make sure it is running.');
      } else if (this.mode === 'client' && this.screen === 'match' && this.modal !== 'notice') {
        this.setNotice('Connection to the room server was lost.');
      }
    });

    try {
      await room.connect(4500);
    } catch (err) {
      if (this.room === room) {
        this.handleJoinFailure(onlineAvailable()
          ? 'Could not reach the room server. Make sure web_server.py is running.'
          : 'Online play needs the bundled room server.');
      }
      return;
    }
    if (this.room !== room) return;
    room.send({ t: 'join', code, name: this.callsign });
    this.els.connectingStatus.textContent = 'WAITING FOR THE HOST TO ANSWER...';
  }

  handleJoinFailure(message) {
    this.closeRoom();
    this.pendingClientStart = null;
    this.els.joinCode.value = this.roomCode || this.els.joinCode.value;
    this.showScreen('join');
    this.showError(this.els.joinError, message);
    this.updateJoinServerNote();
    this.focusJoinInput();
  }

  cancelConnect() {
    this.closeRoom();
    this.els.joinCode.value = this.roomCode || this.els.joinCode.value;
    this.hideError(this.els.joinError);
    this.showScreen('join');
    this.focusJoinInput();
  }

  startClientMatch(hostName, code) {
    this.mode = 'client';
    this.engine = null;
    this.clientState = null;
    this.currentState = null;
    this.view = new MatchView(this.audio);
    this.view.flipped = false;     // LAN joiner POV: BLUE is already at the bottom
    this.flipView = false;
    this.hostName = hostName;
    this.roomCode = code || this.roomCode;
    this.matchStatus = `YOU ARE BLUE  ·  HOST ${String(hostName || 'HOST').toUpperCase()}  ·  ROOM ${this.roomCode}`;
    this.matchNotice = null;
    this.matchElapsed = 0;
    this.rematchClicked = false;
    this.lastSentInput = null;
    this.lastHeartbeat = 0;
    this.lastStateTime = performance.now();
    this.lastOverKey = null;
    this.padBuffPrev = [false, false];
    this.hideModalsDom();
    this.showScreen('match');
    this.maybeShowQuickStart();
    this.resetTouchMode();
    this.blurActive();
    this.setHeldClear();
  }

  setNotice(message) {
    if (this.modal === 'notice' || this.matchNotice) return;
    this.matchNotice = message || 'Connection lost.';
    this.closeRoom();
    this.setHeldClear();
    this.syncModal(this.currentState);
  }

  // ------------------------------------------------------------- controls
  bindEvents() {
    document.addEventListener('click', (e) => {
      const el = e.target.closest('[data-action]');
      if (!el || el.disabled) return;
      e.preventDefault();
      this.audio.ensure();
      this.audio.play('click');
      this.handleAction(el.dataset.action, el.dataset);
    });

    // Menu hover cue (same as the desktop edition's mouse-motion sound).
    let hoveredAction = null;
    document.addEventListener('pointerover', (e) => {
      if (e.pointerType === 'touch') return;
      const el = e.target.closest && e.target.closest('[data-action]');
      if (!el || el.disabled || el === hoveredAction) return;
      hoveredAction = el;
      this.audio.play('hover', 0.04);
    });
    document.addEventListener('pointerout', (e) => {
      const el = e.target.closest && e.target.closest('[data-action]');
      if (el && el === hoveredAction && !el.contains(e.relatedTarget)) hoveredAction = null;
    });

    this.els.joinForm.addEventListener('submit', (e) => {
      e.preventDefault();
      this.audio.ensure();
      this.audio.play('click');
      this.submitJoin();
    });
    this.els.joinCode.addEventListener('input', () => {
      const clean = this.normalizeRoom(this.els.joinCode.value);
      if (this.els.joinCode.value !== clean) this.els.joinCode.value = clean;
      this.hideError(this.els.joinError);
    });
    this.els.joinCode.addEventListener('focus', () => this.els.joinCode.select());

    window.addEventListener('keydown', (e) => this.onKeyDown(e));
    window.addEventListener('keyup', (e) => { this.keys.delete(e.code); });
    window.addEventListener('blur', () => this.setHeldClear());
    document.addEventListener('visibilitychange', () => {
      if (document.hidden) {
        this.setHeldClear();
      } else {
        const now = performance.now();
        this.lastPeerTime = now;
        this.lastStateTime = now;
        this.lastHeartbeat = 0;
      }
    });
    const refreshPads = () => {
      if (this.screen === 'localSetup') this.refreshLocalDevices(true);
      this.syncAllDevicePickers();
    };
    window.addEventListener('gamepadconnected', refreshPads);
    window.addEventListener('gamepaddisconnected', refreshPads);
    window.addEventListener('pointerdown', (e) => {
      this.audio.ensure();
      this.setMenuNavMode(false);
      if (e.pointerType === 'touch') this.enableTouch();
    }, { capture: true, passive: true });
    window.addEventListener('mousemove', () => this.setMenuNavMode(false), { passive: true });
    document.addEventListener('fullscreenchange', () => this.syncFullscreenUI());
    // Click/tap a saved-buff row on either side card to activate it.
    this.canvas.addEventListener('click', (e) => this.onGameCanvasClick(e));
    this.canvas.addEventListener('dblclick', () => this.toggleFullscreen());
  }

  onGameCanvasClick(e) {
    if (this.screen !== 'match' || this.modal || !this.currentState) return;
    const rect = this.canvas.getBoundingClientRect();
    if (!rect.width || !rect.height) return;
    const x = (e.clientX - rect.left) * (WIDTH / rect.width);
    const y = (e.clientY - rect.top) * (HEIGHT / rect.height);
    // Buff row sits at the bottom of each side card (cards: x 28..290 and 990..1252, y 84..406).
    if (y < 84 + 266 || y > 84 + 322) return;
    if (x >= 28 && x <= 290) this.useHeldBuff(0);
    else if (x >= 990 && x <= 1252) this.useHeldBuff(1);
  }

  onKeyDown(e) {
    const target = e.target;
    const typing = target && (target.tagName === 'INPUT' || target.tagName === 'TEXTAREA' || target.isContentEditable);
    if (typing) {
      if (e.code === 'Escape' && this.screen === 'join' && !this.modal) {
        e.preventDefault();
        this.audio.ensure();
        this.audio.play('click');
        this.returnToMenu();
      }
      return;
    }
    const code = e.code;
    const matchLive = this.screen === 'match' && !this.modal;
    if (matchLive) {
      if (['ArrowLeft', 'ArrowRight', 'ArrowUp', 'ArrowDown', 'Space', 'Enter', 'NumpadEnter'].includes(code)) {
        e.preventDefault();
      }
      this.keys.add(code);
    }
    if (e.repeat) return;
    this.audio.ensure();

    if (code === 'KeyM') { e.preventDefault(); this.toggleMute(); return; }
    if (code === 'KeyF' && !e.ctrlKey && !e.metaKey && !e.altKey) { e.preventDefault(); this.toggleFullscreen(); return; }
    if (code === 'KeyV' && !e.ctrlKey && !e.metaKey && !e.altKey && this.screen === 'match' && !this.modal) { e.preventDefault(); this._toggleRenderMode3D(); return; }

    if (this.screen === 'match') {
      if (this.modal) {
        const modalDirs = {
          ArrowUp: [0, -1], KeyW: [0, -1], ArrowDown: [0, 1], KeyS: [0, 1],
          ArrowLeft: [-1, 0], KeyA: [-1, 0], ArrowRight: [1, 0], KeyD: [1, 0],
        };
        if (modalDirs[code]) {
          e.preventDefault();
          this.menuNavigate(modalDirs[code][0], modalDirs[code][1]);
          return;
        }
        if (code === 'Enter' || code === 'NumpadEnter' || code === 'Space') {
          const foc = document.activeElement;
          const onButton = foc && foc.nodeType === 1 && foc.matches
            && foc.matches('button:not([disabled]), [data-action]:not([disabled])')
            && !foc.closest('.hidden');
          if (onButton) return; // native button click
          e.preventDefault();
          this.menuConfirm();
          return;
        }
        if (code === 'Backspace') {
          e.preventDefault();
          this.menuBack();
          return;
        }
      }
      if (this.modal === 'paused') {
        if (code === 'Escape' || code === 'KeyP') { e.preventDefault(); this.requestPause(false); }
        return;
      }
      if (this.modal === 'over') {
        if (code === 'Escape') { e.preventDefault(); this.leaveMatchToMenu(); }
        return;
      }
      if (this.modal === 'notice') {
        if (code === 'Escape') { e.preventDefault(); this.leaveMatchToMenu(); return; }
        const inModal = document.activeElement && document.activeElement.closest && document.activeElement.closest('.modal');
        if ((code === 'Enter' || code === 'NumpadEnter' || code === 'Space') && !inModal) {
          e.preventDefault();
          this.leaveMatchToMenu();
        }
        return;
      }
      if (code === 'KeyQ' || code === 'KeyE') {
        e.preventDefault();
        // Q quick-activates your Stored buff in every mode (E also works).
        // In Local 2P, Q is RED's buff and E is BLUE's buff; controllers use
        // their own B / Y / LB button instead.
        if (this.mode === 'local') {
          const ctrl = [0, 1].map((team) => {
            const dev = this.localTeamDevice(team);
            return !!(dev && dev.category === 'controller');
          });
          if (ctrl[0] !== ctrl[1]) {
            // One keyboard player + one controller player: the keyboard
            // player owns the whole keyboard, so Q and E both activate their
            // own Stored buff.
            this.useHeldBuff(ctrl[0] ? 1 : 0);
          } else {
            const team = code === 'KeyQ' ? 0 : 1;
            if (!ctrl[team]) this.useHeldBuff(team);
          }
        } else {
          this.useHeldBuff(this.humanTeam());
        }
        return;
      }
      if (code === 'Escape' || code === 'KeyP') { e.preventDefault(); this.setMenuNavMode(true); this.requestPause(true); }
      return;
    }
    // Keyboard menu navigation on every non-match screen (arrows or WASD,
    // Enter/Space to confirm, Esc/Backspace to go back).
    if (this.screen !== 'match') {
      if (this.screen === 'localSetup' && code === 'Escape') {
        e.preventDefault();
        this.audio.play('click');
        this.returnToMenu();
        return;
      }
      const dirs = {
        ArrowUp: [0, -1], KeyW: [0, -1], ArrowDown: [0, 1], KeyS: [0, 1],
        ArrowLeft: [-1, 0], KeyA: [-1, 0], ArrowRight: [1, 0], KeyD: [1, 0],
      };
      if (dirs[code]) {
        e.preventDefault();
        this.menuNavigate(dirs[code][0], dirs[code][1]);
        return;
      }
      if (code === 'Enter' || code === 'NumpadEnter' || code === 'Space') {
        const foc = document.activeElement;
        const onButton = foc && foc.nodeType === 1 && foc.matches
          && foc.matches('button:not([disabled]), [data-action]:not([disabled])')
          && !foc.closest('.hidden');
        if (onButton) return; // native button activation handles the click
        e.preventDefault();
        this.menuConfirm();
        return;
      }
      if (code === 'Backspace') {
        e.preventDefault();
        this.menuBack();
        return;
      }
    }
    if (this.screen === 'cpu') {
      if (code === 'Escape') { e.preventDefault(); this.audio.play('click'); this.returnToMenu(); }
      else if (code === 'Digit1' || code === 'Numpad1') { e.preventDefault(); this.audio.play('click'); this.startCpu('easy'); }
      else if (code === 'Digit2' || code === 'Numpad2') { e.preventDefault(); this.audio.play('click'); this.startCpu('normal'); }
      else if (code === 'Digit3' || code === 'Numpad3') { e.preventDefault(); this.audio.play('click'); this.startCpu('hard'); }
      return;
    }
    if (this.screen === 'host' && code === 'Escape') { e.preventDefault(); this.audio.play('click'); this.cancelHost(); }
    else if (this.screen === 'host' && code === 'KeyC' && this.roomCode) { e.preventDefault(); this.audio.play('click'); this.copyText(this.roomCode, 'ROOM CODE COPIED'); }
    else if (this.screen === 'join' && code === 'Escape') { e.preventDefault(); this.audio.play('click'); this.returnToMenu(); }
    else if (this.screen === 'howto' && code === 'Escape') { e.preventDefault(); this.audio.play('click'); this.returnToMenu(); }
    else if (this.screen === 'connecting' && code === 'Escape') { e.preventDefault(); this.audio.play('click'); this.cancelConnect(); }
  }

  setHeldClear() {
    this.keys.clear();
    this.clearTouchState();
  }

  localTeamDevice(team) {
    return this._localDevice(team === 1 ? this.localBlueId : this.localRedId);
  }

  localKeyboardFull(team) {
    // In Local 2P a keyboard player whose rival is on a controller owns the
    // whole keyboard, so they get the regular controls (A/D or arrows, Space,
    // Q/E for their own Stored buff) instead of the shared-keyboard split.
    const own = this.localTeamDevice(team);
    const other = this.localTeamDevice(1 - team);
    const ownCtrl = !!(own && own.category === 'controller');
    const otherCtrl = !!(other && other.category === 'controller');
    return !ownCtrl && otherCtrl;
  }

  readControllerState(padIndex) {
    let pads = [];
    try { pads = navigator.getGamepads ? Array.from(navigator.getGamepads()) : []; } catch (err) { pads = []; }
    let pad = pads.find((p) => p && p.connected !== false && p.index === padIndex);
    if (!pad) pad = pads[padIndex] || null;
    if (!pad || pad.connected === false) return { left: false, right: false, charge: false, buff: false };
    const axes = pad.axes || [];
    const ax = axes.length ? (Number(axes[0]) || 0) : 0;
    const val = (i) => {
      const b = pad.buttons && pad.buttons[i];
      if (!b) return 0;
      if (typeof b === 'object') return Number(b.value ?? (b.pressed ? 1 : 0)) || 0;
      return b ? 1 : 0;
    };
    const left = ax < -0.35 || val(14) > 0.5;
    const right = ax > 0.35 || val(15) > 0.5;
    const charge = val(0) > 0.5 || val(1) > 0.5 || val(2) > 0.5 || val(7) > 0.25
      || (axes.length > 5 && (Number(axes[5]) || 0) > 0.3);
    const buff = val(3) > 0.5 || val(9) > 0.5;
    return { left, right, charge, buff };
  }

  pollLocalControllerBuffs() {
    for (const team of [0, 1]) {
      const dev = this.localTeamDevice(team);
      let buff = false;
      if (dev && dev.category === 'controller') buff = this.readControllerState(dev.padIndex).buff;
      if (buff && !this.padBuffPrev[team]) this.useHeldBuff(team);
      this.padBuffPrev[team] = buff;
    }
  }

  readLocalInputs() {
    const k = this.keys;
    const t = this.touchState;
    const result = [];
    for (const team of [0, 1]) {
      const dev = this.localTeamDevice(team);
      if (dev && dev.category === 'controller') {
        const c = this.readControllerState(dev.padIndex);
        result.push(makeInput(c.left || t[team].left, c.right || t[team].right, c.charge || t[team].charge));
      } else if (this.localKeyboardFull(team)) {
        result.push(makeInput(
          k.has('KeyA') || k.has('ArrowLeft') || t[team].left,
          k.has('KeyD') || k.has('ArrowRight') || t[team].right,
          k.has('Space') || k.has('ShiftRight') || k.has('Enter') || k.has('NumpadEnter') || t[team].charge,
        ));
      } else if (team === 0) {
        result.push(makeInput(k.has('KeyA') || t[0].left, k.has('KeyD') || t[0].right,
          k.has('Space') || t[0].charge));
      } else {
        result.push(makeInput(k.has('ArrowLeft') || t[1].left, k.has('ArrowRight') || t[1].right,
          k.has('ShiftRight') || k.has('Enter') || k.has('NumpadEnter') || t[1].charge));
      }
    }
    return result;
  }

  readSoloInput(team) {
    const k = this.keys;
    const t = this.touchState[team];
    let left = k.has('KeyA') || k.has('ArrowLeft') || t.left;
    let right = k.has('KeyD') || k.has('ArrowRight') || t.right;
    let charge = k.has('Space') || t.charge;

    // Slide mode: the paddle tracks the dragged target, and holding still (or
    // pressing measurably harder) while touching charges the pulse.
    const s = this.slide;
    if (s.active && s.team === team) {
      left = k.has('KeyA') || k.has('ArrowLeft');
      right = k.has('KeyD') || k.has('ArrowRight');
      if (s.targetX !== null) {
        const px = this.getPaddleX(team);
        if (px > s.targetX + 2.5) left = true;
        else if (px < s.targetX - 2.5) right = true;
      }
      charge = !!s.charging || k.has('Space');
    }
    const padIndex = this.selectedPadIndex(this.mode);
    if (padIndex !== null) {
      const ctrl = this.readControllerState(padIndex);
      left = left || ctrl.left;
      right = right || ctrl.right;
      charge = charge || ctrl.charge;
    }
    return makeInput(left, right, charge);
  }

  pollSoloControllerBuff(team) {
    const padIndex = this.selectedPadIndex(this.mode);
    let buff = false;
    if (padIndex !== null) buff = this.readControllerState(padIndex).buff;
    if (buff && !this.padBuffPrev[team]) this.useHeldBuff(team);
    this.padBuffPrev[team] = buff;
  }

  requestPause(paused) {
    if (this.screen !== 'match' || this.modal === 'notice' || this.matchNotice) return;
    if (this.mode === 'client') {
      if (this.room && this.room.isOpen()) this.room.send({ t: 'pause', v: !!paused });
      return;
    }
    if (!this.engine) return;
    if (this.engine.phase === 'over') return;
    this.engine.setPaused(!!paused);
    this.currentState = this.engine.snapshot();
    this.syncModal(this.currentState);
  }

  requestRematch() {
    if (this.modal !== 'over' && !(this.currentState && this.currentState.phase === 'over')) return;
    const state = this.currentState;
    if (!state || state.phase !== 'over') return;
    if (this.mode === 'local' || this.mode === 'cpu') {
      this.engine.resetMatch();
      this.currentState = this.engine.snapshot();
      this.syncModal(this.currentState);
      return;
    }
    if (this.mode === 'host') {
      if (this.engine && !state.rematch[0]) {
        this.engine.requestRematch(0);
        this.currentState = this.engine.snapshot();
        this.syncModal(this.currentState);
      }
      return;
    }
    if (this.mode === 'client' && this.room) {
      if (!state.rematch[1] && !this.rematchClicked) {
        this.rematchClicked = true;
        this.lastRematchSend = performance.now();
        this.room.send({ t: 'rematch' });
      }
    }
  }

  // -------------------------------------------------------------- touch UI
  newSlideState() {
    return {
      active: false, pointerId: null, team: 0,
      startX: 0, startPaddleX: 0, targetX: null, lastX: 0,
      lastMoveTime: 0, charging: false, pressureStart: 0,
    };
  }

  humanTeam() {
    return this.mode === 'client' || this.mode === 'cpu' ? 1 : 0;
  }

  matchTeamDevices() {
    const kindOf = (dev) => (dev && dev.category === 'controller' ? 'controller' : 'keyboard');
    if (this.mode === 'local') {
      const redCtrl = kindOf(this.localTeamDevice(0)) === 'controller';
      const blueCtrl = kindOf(this.localTeamDevice(1)) === 'controller';
      if (redCtrl !== blueCtrl) {
        return [redCtrl ? 'controller' : 'keyboard-full', blueCtrl ? 'controller' : 'keyboard-full'];
      }
      return [redCtrl ? 'controller' : 'keyboard', blueCtrl ? 'controller' : 'keyboard'];
    }
    const modeKey = this.mode === 'client' ? 'join' : this.mode;
    const selected = this.soloDevices[modeKey];
    const humanDev = selected && selected !== 'keyboard' ? 'controller' : 'keyboard';
    const devices = ['keyboard', 'keyboard'];
    devices[this.humanTeam()] = humanDev;
    return devices;
  }

  useHeldBuff(team) {
    if (this.screen !== 'match' || this.modal || !this.currentState) return false;
    const state = this.currentState;
    if (state.phase !== 'play' || state.paused) return false;
    if (this.mode === 'cpu' && team !== 1) return false;
    if (this.mode === 'host' && team !== 0) return false;
    if (this.mode === 'client' && team !== 1) return false;
    const held = state.buffs_held || [-1, -1];
    if (!(held[team] >= 0)) return false;
    if (this.mode === 'client') {
      if (!this.room || !this.room.isOpen()) return false;
      this.room.send({ t: 'use' });
    } else if (this.engine) {
      if (!this.engine.activateBuff(team)) return false;
      this.currentState = this.engine.snapshot();
      if (this.mode === 'host' && this.room && this.room.isOpen()) this.room.send(this.currentState);
    } else {
      return false;
    }
    this.audio.ensure();
    this.audio.play('buff', 0.08);
    return true;
  }

  getPaddleX(team) {
    if (this.engine) return team === 0 ? this.engine.red.x : this.engine.blue.x;
    const s = this.currentState;
    return s && s.pads && s.pads[team] ? s.pads[team][0] : 640;
  }

  resetTouchMode() {
    this.touchMode = 'auto';
    this.clearDpadState();
    this.cancelSlide();
    this.updateTouchVisibility();
  }

  setTouchMode(mode) {
    if (this.touchMode === mode) return;
    this.touchMode = mode;
    this.applyTouchModeClasses();
    this.updateTouchHint();
  }

  applyTouchModeClasses() {
    const root = this.els.touchControls;
    if (!root) return;
    root.classList.toggle('mode-slide', this.touchMode === 'slide');
    root.classList.toggle('mode-dpad', this.touchMode === 'dpad');
    root.classList.toggle('mode-auto', this.touchMode === 'auto');
  }

  updateTouchHint() {
    if (!this.els.touchHint) return;
    let text;
    if (this.mode === 'local') {
      text = 'LOCAL 2P · RED PAD LEFT · BLUE PAD RIGHT';
    } else if (this.touchMode === 'slide') {
      text = 'SLIDE MODE · DRAG TO MOVE · PRESS HARD (HOLD) TO CHARGE';
    } else if (this.touchMode === 'dpad') {
      text = 'D-PAD MODE · YELLOW = MOVE · RED = CHARGE';
    } else {
      text = 'SLIDE TO MOVE · PRESS HARD (HOLD) TO CHARGE · OR USE THE PAD';
    }
    if (this.els.touchHint.textContent !== text) this.els.touchHint.textContent = text;
  }

  enableTouch() {
    if (this.touchForced === false || this.touchEnabled) return;
    this.touchEnabled = true;
    document.body.classList.add('touch-enabled');
    this.updateTouchVisibility();
  }

  bindTouchControls() {
    const release = (btn, pointerId) => {
      if (!btn._pids) return;
      btn._pids.delete(pointerId);
      if (btn._pids.size === 0) {
        const team = +btn.dataset.team;
        const key = btn.dataset.key;
        this.touchState[team][key] = false;
        btn.classList.remove('pressed');
      }
    };
    for (const btn of this.tbtnEls) {
      btn._pids = new Set();
      const team = +btn.dataset.team;
      const key = btn.dataset.key;
      btn.addEventListener('pointerdown', (e) => {
        if (e.pointerType === 'mouse' && e.button !== 0) return;
        e.preventDefault();
        this.audio.ensure();
        // Using the pad auto-selects D-pad mode and ends any slide gesture.
        this.setTouchMode('dpad');
        this.cancelSlide();
        btn._pids.add(e.pointerId);
        try { btn.setPointerCapture(e.pointerId); } catch (err) { /* ignore */ }
        this.touchState[team][key] = true;
        btn.classList.add('pressed');
      });
      btn.addEventListener('pointerup', (e) => release(btn, e.pointerId));
      btn.addEventListener('pointercancel', (e) => release(btn, e.pointerId));
      btn.addEventListener('lostpointercapture', (e) => release(btn, e.pointerId));
      btn.addEventListener('contextmenu', (e) => e.preventDefault());
    }
    window.addEventListener('pointerup', (e) => {
      for (const btn of this.tbtnEls) if (btn._pids && btn._pids.has(e.pointerId)) release(btn, e.pointerId);
    });
    window.addEventListener('pointercancel', (e) => {
      for (const btn of this.tbtnEls) if (btn._pids && btn._pids.has(e.pointerId)) release(btn, e.pointerId);
    });

    // Slide gestures: touch/drag anywhere outside the on-screen buttons.
    window.addEventListener('pointerdown', (e) => this.onSurfacePointerDown(e), { capture: true, passive: false });
    window.addEventListener('pointermove', (e) => this.onSurfacePointerMove(e), { capture: true, passive: false });
    window.addEventListener('pointerup', (e) => this.onSurfacePointerUp(e), { capture: true, passive: true });
    window.addEventListener('pointercancel', (e) => this.onSurfacePointerUp(e), { capture: true, passive: true });
  }

  onSurfacePointerDown(e) {
    if (e.pointerType === 'mouse' && e.button !== 0) return;
    if (this.screen !== 'match' || !this.touchEnabled || this.modal) return;
    const target = e.target;
    if (target && target.closest && target.closest('#touch-controls button')) return;
    if (target && target.closest && (target.closest('.screen') || target.closest('.modal'))) return;
    if (this.slide.active) return;
    if (this.mode !== 'host' && this.mode !== 'client' && this.mode !== 'cpu') return;
    if (!this.els.touchControls || this.els.touchControls.classList.contains('hidden')) return;
    const team = this.humanTeam();
    const paddleX = this.getPaddleX(team);
    const now = performance.now();
    // Sliding overrides any held pad buttons and auto-selects slide mode.
    this.clearDpadState();
    this.slide = {
      active: true, pointerId: e.pointerId, team,
      startX: e.clientX, startPaddleX: paddleX, targetX: paddleX, lastX: e.clientX,
      lastMoveTime: now, charging: false,
      pressureStart: typeof e.pressure === 'number' ? e.pressure : 0,
    };
    this.setTouchMode('slide');
    if (e.cancelable) e.preventDefault();
  }

  onSurfacePointerMove(e) {
    const s = this.slide;
    if (!s.active || e.pointerId !== s.pointerId) return;
    const now = performance.now();
    if (Math.abs(e.clientX - s.lastX) >= 1.2) {
      s.lastMoveTime = now;
      s.lastX = e.clientX;
    }
    s.targetX = clamp(s.startPaddleX + (e.clientX - s.startX) * SLIDE_GAIN, PADDLE_MIN_X, PADDLE_MAX_X);
    if (!s.charging && typeof e.pressure === 'number') {
      // Extra-hard press on pressure-sensitive screens starts charging at once.
      if (e.pressure >= SLIDE_PRESSURE_START && e.pressure - s.pressureStart >= SLIDE_PRESSURE_DELTA) {
        s.charging = true;
      }
    }
    if (e.cancelable) e.preventDefault();
  }

  onSurfacePointerUp(e) {
    const s = this.slide;
    if (!s.active || e.pointerId !== s.pointerId) return;
    s.active = false;
    s.pointerId = null;
    s.targetX = null;
    s.charging = false;
  }

  updateSlideHold(now) {
    const s = this.slide;
    if (!s.active || s.charging) return;
    // Pressing/holding still for a moment acts as a hard press and charges.
    if (now - s.lastMoveTime >= SLIDE_HOLD_MS) s.charging = true;
  }

  clearDpadState() {
    for (const btn of this.tbtnEls) {
      if (btn._pids) btn._pids.clear();
      btn.classList.remove('pressed', 'full');
      if (btn.classList.contains('tcharge')) {
        const label = btn.querySelector('span');
        if (label) label.textContent = 'CHARGE';
      }
    }
    for (const t of this.touchState) { t.left = false; t.right = false; t.charge = false; }
  }

  cancelSlide() {
    const s = this.slide;
    if (!s) return;
    s.active = false;
    s.pointerId = null;
    s.targetX = null;
    s.charging = false;
  }

  clearTouchState() {
    this.clearDpadState();
    this.cancelSlide();
  }

  updateTouchVisibility() {
    const inMatch = this.screen === 'match' && !!this.mode;
    const show = inMatch && this.touchEnabled && !this.modal;
    // Reserve the bottom strip for the controls for the whole touch match so
    // the rink does not jump when a pause/result modal opens.
    this.els.app.classList.toggle('touch-controls-active', inMatch && this.touchEnabled);
    this.els.touchControls.classList.toggle('hidden', !show);
    this.els.touchControls.setAttribute('aria-hidden', show ? 'false' : 'true');
    const local = this.mode === 'local';
    const humanTeam = this.humanTeam();
    this.els.touchControls.classList.toggle('local-pads', show && local);
    this.applyTouchModeClasses();
    for (const cluster of this.clusterEls) {
      const team = +cluster.dataset.cluster;
      const visible = show && (local || team === humanTeam);
      cluster.classList.toggle('hidden', !visible);
    }
    if (!show) this.clearTouchState();
    this.updateTouchHint();
    const hideTop = show || this.screen === 'match';
    this.els.muteBtn.classList.toggle('hidden', hideTop);
    if (this.els.fullscreenBtn) this.els.fullscreenBtn.classList.toggle('hidden', hideTop);
    this.els.app.classList.toggle('match-render-mode', this.screen === 'match');
    this.syncRenderModeUI();
  }

  updateTouchUI() {
    this.updateTouchVisibility();
    if (!this.touchEnabled || this.screen !== 'match' || this.modal || this.els.touchControls.classList.contains('hidden')) return;
    const state = this.currentState;
    for (const cluster of this.clusterEls) {
      if (cluster.classList.contains('hidden')) continue;
      const team = +cluster.dataset.cluster;
      const btn = cluster.querySelector('.tcharge');
      if (!btn) continue;
      const label = btn.querySelector('span');
      let held;
      if (this.mode === 'local') held = this.touchState[team].charge;
      else if (this.touchMode === 'slide') held = this.slide.active && this.slide.charging;
      else held = this.touchState[team].charge;
      const charge = state && state.pads ? state.pads[team][1] : 0;
      const full = charge >= 0.995;
      const text = held ? (full ? 'RELEASE!' : 'CHARGING…') : 'CHARGE';
      if (label.textContent !== text) label.textContent = text;
      btn.classList.toggle('full', held && full);
    }
  }

  // ------------------------------------------------------------- modals
  updateOverModal(state, force = false) {
    if (!state) return;
    const draw = state.score[0] === state.score[1] && state.winner !== 0 && state.winner !== 1;
    const winner = state.winner === 0 || state.winner === 1
      ? state.winner
      : (state.score[0] >= state.score[1] ? 0 : 1);
    const ownReady = this.mode === 'host' ? !!state.rematch[0] : this.mode === 'client' ? !!state.rematch[1] : false;
    const key = `${draw ? 'd' : winner}|${state.score[0]}|${state.score[1]}|${ownReady}|${this.mode}`;
    if (!force && key === this.lastOverKey) return;
    this.lastOverKey = key;
    const card = this.els.overCard;
    card.classList.toggle('red', !draw && winner === 0);
    card.classList.toggle('blue', !draw && winner === 1);
    this.els.overTitle.textContent = draw ? 'DRAW' : (winner === 0 ? 'RED WINS' : 'BLUE WINS');
    this.els.overSub.textContent = (state.timed
      ? 'TIMED MATCH'
      : `FIRST TO ${state.win_score || WIN_SCORE}`) + '  ·  MATCH COMPLETE';
    this.els.overScore0.textContent = String(state.score[0]);
    this.els.overScore1.textContent = String(state.score[1]);
    this.els.rematch.disabled = ownReady;
    this.els.rematchSub.textContent = ownReady ? 'WAITING FOR RIVAL…' : 'PRESS ENTER';
  }

  syncModal(state) {
    // The quick-start modal is driven by user action, not by match state.
    if (this.modal === 'quickStart') return;

    let want = null;
    if (this.matchNotice) want = 'notice';
    else if (state && state.phase === 'over') want = 'over';
    else if (state && state.paused) want = 'paused';

    if (want !== this.modal) {
      this.modal = want;
      for (const [key, el] of Object.entries(this.els.modals)) el.classList.toggle('hidden', key !== want);
      if (this.modal === null) this.lastOverKey = null;
      this.setHeldClear();
      this.blurActive();
      if (want === 'paused') {
        this.els.resume.focus({ preventScroll: true });
      } else if (want === 'notice') {
        this.els.noticeMsg.textContent = this.matchNotice || 'Connection lost.';
        this.els.noticeLeave.focus({ preventScroll: true });
      } else if (want === 'over') {
        this.lastOverKey = null;
        this.updateOverModal(state, true);
        this.els.rematch.focus({ preventScroll: true });
      }
      this.updateTouchVisibility();
    }
    if (want === 'over') this.updateOverModal(state, false);
  }

  // -------------------------------------------------------------- quick start
  // Quick-start tutorial: shown once (first match), then gated by localStorage.
  maybeShowQuickStart() {
    if (this.quickStartDone) return;
    this.showQuickStart();
  }

  showQuickStart() {
    this.quickStartStep = 0;
    this.renderQuickStartStep();
    this.modal = 'quickStart';
    this.els.modals.quickStart.classList.remove('hidden');
    this.setHeldClear();
    this.blurActive();
    this.updateTouchVisibility();
    // Pause the underlying match so the tutorial can be read without the game
    // progressing behind the modal.
    if (this.engine) this.engine.setPaused(true);
  }

  renderQuickStartStep() {
    const steps = this.els.modals.quickStart.querySelectorAll('.quick-start-step');
    steps.forEach((el, i) => {
      el.classList.toggle('active', i === this.quickStartStep);
      el.classList.toggle('hidden', i !== this.quickStartStep);
    });
    const sub = $('quick-start-sub');
    if (sub) sub.textContent = this.quickStartStep === 0 ? 'MOVE · 1 OF 3'
      : this.quickStartStep === 1 ? 'CHARGE & BLAST · 2 OF 3'
      : 'BUFFS · 3 OF 3';
    const next = $('quick-start-next');
    const nextSub = $('quick-start-next-sub');
    if (next && nextSub) {
      const last = this.quickStartStep >= steps.length - 1;
      nextSub.textContent = last ? 'DONE · PLAY' : (this.quickStartStep === 0 ? 'CHARGE & BLAST' : 'USE BUFFS');
    }
  }

  nextQuickStartStep() {
    this.audio.ensure();
    this.audio.play('click');
    const steps = this.els.modals.quickStart.querySelectorAll('.quick-start-step');
    if (this.quickStartStep < steps.length - 1) {
      this.quickStartStep++;
      this.renderQuickStartStep();
    } else {
      this.completeQuickStart();
    }
  }

  completeQuickStart() {
    this.quickStartDone = true;
    try { localStorage.setItem('hockeyplus-quick-start-done', '1'); } catch (err) { /* ignore */ }
    this.hideQuickStart();
  }

  hideQuickStart() {
    this.modal = null;
    this.els.modals.quickStart.classList.add('hidden');
    this.setHeldClear();
    this.blurActive();
    this.updateTouchVisibility();
    // Resume the match once the tutorial is done.
    if (this.engine) this.engine.setPaused(false);
  }

  // -------------------------------------------------------------- gameplay
  updateMatch(dt, nowMs) {
    if (!this.mode) return;
    if (this.matchNotice || this.modal === 'notice') return;
    if (this.slide.active) this.updateSlideHold(performance.now());
    this.matchElapsed += dt;

    if (this.mode === 'local') {
      this.pollLocalControllerBuffs();
      const [redIn, blueIn] = this.readLocalInputs();
      this.engine.update(dt, redIn, blueIn);
      this.currentState = this.engine.snapshot();
      this.view.update(this.currentState, dt);
      return;
    }

    if (this.mode === 'cpu') {
      this.pollSoloControllerBuff(1);
      const redIn = this.cpu.nextInput(this.engine, this.matchElapsed, dt);
      const blueIn = this.readSoloInput(1);
      this.engine.update(dt, redIn, blueIn);
      this.currentState = this.engine.snapshot();
      this.view.update(this.currentState, dt);
      return;
    }

    if (this.mode === 'host') {
      if (!this.room || !this.room.isOpen()) {
        this.setNotice('Connection to the room server was lost.');
        return;
      }
      this.pollSoloControllerBuff(0);
      const redIn = this.readSoloInput(0);
      this.engine.update(dt, redIn, this.remoteInput);
      this.currentState = this.engine.snapshot();
      this.view.update(this.currentState, dt);
      if (nowMs - this.lastPeerTime > PEER_TIMEOUT_MS) {
        this.setNotice('Opponent disconnected.');
        return;
      }
      if (this.room.bufferedAmount() < 65536) this.room.send(this.currentState);
      return;
    }

    if (this.mode === 'client') {
      if (!this.room || !this.room.isOpen()) {
        this.setNotice('Connection to the room server was lost.');
        return;
      }
      const state = this.currentState;
      if (!state) return;
      this.pollSoloControllerBuff(1);
      const human = this.readSoloInput(1);
      const key = `${human.left ? 1 : 0}${human.right ? 1 : 0}${human.charge ? 1 : 0}`;
      if (key !== this.lastSentInput) {
        this.lastSentInput = key;
        this.room.send({ t: 'input', l: human.left, r: human.right, c: human.charge });
      }
      if (nowMs - this.lastHeartbeat > 1000) {
        this.lastHeartbeat = nowMs;
        this.room.send({ t: 'ping', ts: nowMs });
      }
      if (nowMs - this.lastStateTime > STATE_TIMEOUT_MS) {
        this.setNotice('Connection timed out.');
        return;
      }
      if (state.phase !== 'over') {
        this.rematchClicked = false;
      } else if (this.rematchClicked && !state.rematch[1] && nowMs - this.lastRematchSend > 450) {
        this.lastRematchSend = nowMs;
        this.room.send({ t: 'rematch' });
      }
      this.view.update(state, dt);
    }
  }

  frame(tsMs) {
    const rawDt = (tsMs - this.lastFrameMs) / 1000;
    this.lastFrameMs = tsMs;
    const dt = clamp(Number.isFinite(rawDt) ? rawDt : 0, 0, 0.05);
    const now = tsMs / 1000;
    this.pollMenuGamepad(now);

    if (this.screen === 'match' && this.mode && this.view) {
      if (!this.matchNotice) this.updateMatch(dt, tsMs);
      this.syncModal(this.currentState);
      if (this.currentState) {
        if (this.renderer3d.getRenderMode() === '3d') {
          this.renderer3d.render(this.currentState, this.view, {
            mode: this.mode,
            flipped: this.flipView,
            teamDevices: this.matchTeamDevices(),
          });
        }
        this.renderer.renderMatch(this.currentState, this.view, {
          mode: this.mode,
          modeLabel: this.mode === 'cpu' ? `SOLO · ${CPU_DIFFICULTY_LABELS[this.cpuDifficulty]}` : null,
          cpuDifficulty: this.mode === 'cpu' ? this.cpuDifficulty : null,
          statusLine: this.matchStatus,
          muted: this.audio.muted,
          flipped: this.flipView,
          teamDevices: this.matchTeamDevices(),
          renderMode: this.renderer3d.getRenderMode(),
          modeLabel3d: this.renderer3d.getRenderMode() === '3d' ? '3D' : null,
        });
      } else {
        this.renderer.renderMenuBackdrop(now);
      }
      this.updateTouchUI();
    } else {
      this.renderer.renderMenuBackdrop(now);
      if (this.screen === 'host') this.updateHostDots(now);
      this.updateTouchUI();
    }
    requestAnimationFrame((ts) => this.frame(ts));
  }
}

const app = new App();
// Exposed for debugging in the browser console and for automated browser tests.
window.hockeyApp = app;
