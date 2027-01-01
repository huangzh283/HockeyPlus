// HOCKEY+ browser edition — WebSocket room client.
// The bundled web_server.py relays messages between a host and one joiner.
// Browsers cannot open raw LAN sockets, so this is the browser equivalent of
// the desktop edition's TCP transport.

export function onlineAvailable() {
  return location.protocol === 'http:' || location.protocol === 'https:';
}

export function roomSocketUrl() {
  const proto = location.protocol === 'https:' ? 'wss:' : 'ws:';
  return `${proto}//${location.host}/ws`;
}

export function shareBaseUrl(serverInfo) {
  const addresses = (serverInfo && serverInfo.addresses) || [];
  const lan = addresses.find((ip) => ip && !ip.startsWith('127.'));
  const host = lan || location.hostname || '127.0.0.1';
  const defaultPort = location.protocol === 'https:' ? '443' : '80';
  const port = serverInfo && serverInfo.port ? serverInfo.port : (location.port || defaultPort);
  return `${location.protocol}//${host}:${port}/`;
}

export class RoomClient {
  constructor(url) {
    this.url = url;
    this.ws = null;
    this.handlers = new Map();
    this.lastRecv = performance.now();
    this.lastSend = performance.now();
  }

  on(type, fn) {
    if (!this.handlers.has(type)) this.handlers.set(type, []);
    this.handlers.get(type).push(fn);
    return this;
  }

  _emit(type, payload) {
    const list = this.handlers.get(type);
    if (!list) return;
    for (const fn of list) {
      try { fn(payload); } catch (err) { console.error(err); }
    }
  }

  connect(timeoutMs = 4500) {
    return new Promise((resolve, reject) => {
      let done = false;
      let ws;
      try {
        ws = new WebSocket(this.url);
      } catch (err) {
        reject(new Error('connect'));
        return;
      }
      this.ws = ws;
      const timer = setTimeout(() => {
        if (done) return;
        done = true;
        try { ws.close(); } catch (err) { /* ignore */ }
        reject(new Error('timeout'));
      }, timeoutMs);
      ws.onopen = () => {
        if (done) return;
        done = true;
        clearTimeout(timer);
        this.lastRecv = performance.now();
        resolve();
      };
      ws.onerror = () => {
        if (done) return;
        done = true;
        clearTimeout(timer);
        reject(new Error('connect'));
      };
      ws.onclose = (ev) => {
        if (!done) {
          done = true;
          clearTimeout(timer);
          reject(new Error('connect'));
          return;
        }
        if (this.ws === ws) this.ws = null;
        this._emit('close', ev);
      };
      ws.onmessage = (ev) => {
        let msg;
        try { msg = JSON.parse(ev.data); } catch (err) { return; }
        if (!msg || typeof msg !== 'object') return;
        this.lastRecv = performance.now();
        this._emit(msg.t || '', msg);
      };
    });
  }

  isOpen() {
    return !!(this.ws && this.ws.readyState === WebSocket.OPEN);
  }

  send(obj) {
    if (!this.isOpen()) return false;
    try {
      this.ws.send(JSON.stringify(obj));
      this.lastSend = performance.now();
      return true;
    } catch (err) {
      return false;
    }
  }

  bufferedAmount() {
    return this.ws ? (this.ws.bufferedAmount || 0) : 0;
  }

  close() {
    const ws = this.ws;
    this.ws = null;
    if (!ws) return;
    ws.onopen = null;
    ws.onerror = null;
    ws.onmessage = null;
    ws.onclose = null;
    try { ws.close(1000, 'bye'); } catch (err) { /* ignore */ }
  }
}
