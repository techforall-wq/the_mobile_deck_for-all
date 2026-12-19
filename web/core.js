/* NEXUS DECK — noyau : utilitaires, état, connexion WebSocket, configuration, Wake Lock */
'use strict';

/* ------------------------------------------------------------------ */
/* Utilitaires                                                         */
/* ------------------------------------------------------------------ */
function h(tag, props, ...kids) {
  const el = document.createElement(tag);
  if (props) {
    for (const [k, v] of Object.entries(props)) {
      if (v == null || v === false) continue;
      if (k === 'class') el.className = v;
      else if (k === 'style' && typeof v === 'object') {
        for (const [sk, sv] of Object.entries(v)) {
          if (sk.startsWith('--')) el.style.setProperty(sk, sv); else el.style[sk] = sv;
        }
      } else if (k.startsWith('on') && typeof v === 'function') el.addEventListener(k.slice(2).toLowerCase(), v);
      else if (k === 'value') el.value = v;
      else if (k === 'checked' || k === 'disabled' || k === 'selected') el[k] = !!v;
      else el.setAttribute(k, v === true ? '' : v);
    }
  }
  for (const c of kids.flat(Infinity)) {
    if (c == null || c === false) continue;
    el.append(c instanceof Node ? c : document.createTextNode(String(c)));
  }
  return el;
}
const $ = (sel, root = document) => root.querySelector(sel);
const clone = (o) => JSON.parse(JSON.stringify(o));
const uid = () => (crypto.getRandomValues ? Array.from(crypto.getRandomValues(new Uint8Array(5)), b => b.toString(16).padStart(2, '0')).join('') : Math.random().toString(16).slice(2, 12));

const LS = {
  k: (n) => 'nexusdeck.' + n,
  get(n, d = null) { try { const v = localStorage.getItem(this.k(n)); return v == null ? d : JSON.parse(v); } catch { return d; } },
  set(n, v) { try { localStorage.setItem(this.k(n), JSON.stringify(v)); return true; } catch { return false; } },
  del(n) { try { localStorage.removeItem(this.k(n)); } catch { /* ignore */ } },
};

function toast(msg, kind = '', ms = 2600) {
  const root = $('#toast-root');
  if (!root) return;
  for (const old of root.children) if (old.dataset.msg === msg) old.remove();  // pas de doublons
  const t = h('div', { class: 'toast ' + kind, 'data-msg': msg }, kind === 'ok' ? '✅' : kind === 'err' ? '⚠️' : 'ℹ️', h('span', null, msg));
  root.append(t);
  while (root.children.length > 3) root.firstChild.remove();
  setTimeout(() => { t.style.transition = 'opacity .3s'; t.style.opacity = '0'; setTimeout(() => t.remove(), 320); }, ms);
}

/* Petit bus d'événements pour rafraîchir les vues ouvertes */
const Bus = {
  map: new Map(),
  on(evt, fn) { if (!this.map.has(evt)) this.map.set(evt, new Set()); this.map.get(evt).add(fn); return () => this.map.get(evt).delete(fn); },
  emit(evt, data) { (this.map.get(evt) || []).forEach(fn => { try { fn(data); } catch (e) { console.error(e); } }); },
};

function timeAgo(ts) {
  if (!ts) return 'jamais';
  const s = Math.max(0, Date.now() / 1000 - ts);
  if (s < 60) return 'à l’instant';
  if (s < 3600) return `il y a ${Math.floor(s / 60)} min`;
  if (s < 86400) return `il y a ${Math.floor(s / 3600)} h`;
  return new Date(ts * 1000).toLocaleDateString('fr-FR');
}

function downloadJSON(obj, filename) {
  const blob = new Blob([JSON.stringify(obj, null, 2)], { type: 'application/json' });
  const a = h('a', { href: URL.createObjectURL(blob), download: filename });
  document.body.append(a);
  a.click();
  setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 1000);
}

function pickFile(accept) {
  return new Promise(resolve => {
    const inp = h('input', { type: 'file', accept, style: { display: 'none' } });
    inp.addEventListener('change', () => { resolve(inp.files[0] || null); inp.remove(); });
    document.body.append(inp);
    inp.click();
  });
}

/* ------------------------------------------------------------------ */
/* Constantes                                                          */
/* ------------------------------------------------------------------ */
const CATEGORIES = ['Général', 'Gaming', 'Stream', 'Musique', 'Bureau', 'Création', 'Système', 'Autre'];
const CAT_EMOJI = { 'Général': '🏠', 'Gaming': '🎮', 'Stream': '🎥', 'Musique': '🎵', 'Bureau': '💼', 'Création': '🎨', 'Système': '⚙️', 'Autre': '📦' };
const APP_CAT_COLOR = { 'Navigateurs': '#4285f4', 'Jeux': '#f97316', 'Communication': '#5865f2', 'Multimédia': '#a855f7', 'Bureautique': '#2563eb', 'Création': '#ec4899', 'Développement': '#22c55e', 'Système': '#64748b', 'Autres': '#00e5ff' };
const COLORS = ['#00e5ff', '#3b82f6', '#6366f1', '#a855f7', '#ec4899', '#ef4444', '#f97316', '#f59e0b', '#eab308', '#22c55e', '#14b8a6', '#64748b', '#ffffff'];
const EMOJIS = ('🌐 ▶️ 🎮 🕹️ 🎧 🎵 🎤 🎥 📹 📷 🔴 ⏺️ ⏯️ ⏭️ ⏮️ ⏹️ 🔊 🔉 🔇 🔈 💬 📞 📧 📁 📂 📄 📝 📋 📌 ✂️ 🖥️ 💻 ⌨️ 🖱️ 🖨️ ⚙️ 🔧 🛠️ 🔒 🔓 🔑 💡 🔦 ⭐ ✨ 🔥 ⚡ 💎 🚀 🎯 🏆 🎁 ❤️ 💜 💙 💚 🧡 ✅ ❌ ⚠️ ❓ 🔍 🏠 🌙 ☀️ ☕ 🍕 🎨 🖌️ 📊 📈 🧮 🧩 🎲 ♟️ 👾 🤖 👻 💀 🐉 🦊 🐱 🐶 🌍 🛒 💰 🕐 ⏰ 📅 🗓️ 🔔 📣 🎬 🎞️ 📺 📻 🎸 🥁 🎹 🧠 👍 👋 🙏 💪 🎉 🔁 🔀 ⬆️ ⬇️ ⬅️ ➡️ 🆗 🆕 💤').split(' ');
const MODIFIERS = ['ctrl', 'alt', 'shift', 'win'];
const KEY_LIST = [
  ...'abcdefghijklmnopqrstuvwxyz'.split(''), ...'0123456789'.split(''),
  ...Array.from({ length: 24 }, (_, i) => 'f' + (i + 1)),
  'enter', 'esc', 'tab', 'space', 'backspace', 'delete', 'insert', 'home', 'end', 'pageup', 'pagedown',
  'up', 'down', 'left', 'right', 'printscreen', 'capslock', 'numlock', 'scrolllock', 'pause', 'menu',
  'plus', 'minus', 'comma', 'period', 'slash', 'semicolon', 'quote', 'bracketleft', 'bracketright', 'backslash', 'backquote',
];
const KEY_LABEL = { ctrl: 'Ctrl', alt: 'Alt', shift: 'Maj', win: 'Win', enter: 'Entrée', esc: 'Échap', tab: 'Tab', space: 'Espace', backspace: 'Retour arrière', delete: 'Suppr', insert: 'Inser', home: 'Début', end: 'Fin', pageup: 'Page ↑', pagedown: 'Page ↓', up: '↑', down: '↓', left: '←', right: '→', printscreen: 'Impr. écran', capslock: 'Verr. Maj', numlock: 'Verr. Num', scrolllock: 'Arrêt défil', pause: 'Pause', menu: 'Menu', plus: '= / +', minus: '-', comma: ',', period: '.', slash: '/', semicolon: ';', quote: "'", bracketleft: '[', bracketright: ']', backslash: '\\', backquote: '`' };
const keyLabel = (k) => KEY_LABEL[k] || k.toUpperCase();
const KNOWN_FOLDERS = { downloads: ['Téléchargements', 'download'], documents: ['Documents', 'file-text'], desktop: ['Bureau', 'monitor'],
  pictures: ['Images', 'image'], videos: ['Vidéos', 'film'], music: ['Musique', 'music'], thispc: ['Ce PC', 'hard-drive'],
  recycle: ['Corbeille', 'trash-2'], home: ['Dossier personnel', 'home'] };
const SYSTEM_OPS = { lock: ['Verrouiller le PC', 'lock', 'Verrouiller'], sleep: ['Mettre en veille', 'moon', 'Veille'],
  shutdown: ['Éteindre le PC', 'power', 'Éteindre'], restart: ['Redémarrer le PC', 'rotate-ccw', 'Redémarrer'],
  signout: ['Se déconnecter de Windows', 'log-out', 'Déconnexion'], monitor_off: ['Éteindre l’écran', 'monitor-off', 'Écran off'],
  showdesktop: ['Afficher le bureau', 'monitor', 'Bureau'], taskview: ['Voir toutes les fenêtres', 'layers', 'Fenêtres'],
  screenshot: ['Capture d’une zone', 'scissors', 'Capture'], screenshot_full: ['Capture de tout l’écran', 'camera', 'Capture écran'],
  explorer: ['Explorateur de fichiers', 'folder', 'Explorateur'], taskmgr: ['Gestionnaire des tâches', 'activity', 'Gest. tâches'],
  settings: ['Paramètres Windows', 'settings', 'Paramètres'] };
const DANGEROUS_OPS = ['shutdown', 'restart', 'signout', 'sleep'];
const SETTINGS_PAGES = { '': 'Accueil des paramètres', display: 'Affichage', sound: 'Son', bluetooth: 'Bluetooth', network: 'Réseau et Internet',
  personalization: 'Personnalisation', 'apps-feature': 'Applications', windowsupdate: 'Windows Update', batterysaver: 'Batterie',
  notifications: 'Notifications', privacy: 'Confidentialité', printers: 'Imprimantes', mousetouchpad: 'Souris' };
const OBS_OPS = { stream_toggle: ['Démarrer / arrêter le live', 'radio', 'Live'], record_toggle: ['Démarrer / arrêter l’enregistrement', 'circle-dot', 'Enregistrer'],
  record_pause: ['Pause de l’enregistrement', 'pause', 'Pause enreg.'], scene: ['Changer de scène', 'clapperboard', 'Scène'],
  mute_toggle: ['Couper / remettre un micro ou un son', 'mic-off', 'Micro'], replay_save: ['Sauvegarder le replay', 'save', 'Replay'],
  virtualcam_toggle: ['Caméra virtuelle', 'video', 'Caméra virtuelle'], stream_start: ['Démarrer le live', 'radio', 'Live on'],
  stream_stop: ['Arrêter le live', 'radio', 'Live off'] };
const QUICK_SITES = [['YouTube', 'https://www.youtube.com'], ['Google', 'https://www.google.com'], ['Gmail', 'https://mail.google.com'],
  ['Netflix', 'https://www.netflix.com'], ['Twitch', 'https://www.twitch.tv'], ['Spotify', 'https://open.spotify.com'],
  ['WhatsApp', 'https://web.whatsapp.com'], ['Instagram', 'https://www.instagram.com'], ['TikTok', 'https://www.tiktok.com'],
  ['Facebook', 'https://www.facebook.com'], ['Amazon', 'https://www.amazon.fr'], ['Wikipédia', 'https://fr.wikipedia.org']];

/** Pictogramme de secours pour une action (quand il n'y a pas de vrai logo). */
function pictoFor(a) {
  a = a || {};
  switch (a.type) {
    case 'app': return a.preset === 'game' ? 'gamepad-2' : 'app-window';
    case 'close': return 'x-circle';
    case 'url': return a.preset === 'youtube' ? 'square-play' : 'globe';
    case 'hotkey': return 'keyboard';
    case 'volume': return { up: 'volume-2', down: 'volume-1', mute: 'volume-x', set: 'volume-2' }[a.op] || 'volume-2';
    case 'media': return { playpause: 'play-circle', next: 'skip-forward', prev: 'skip-back', stop: 'square' }[a.op] || 'music';
    case 'text': return 'type';
    case 'open': { const [k, v] = String(a.target || '').split(':'); if (k === 'known') return (KNOWN_FOLDERS[v] || [])[1] || 'folder'; const pl = App.places.find(x => x.id === v); return pl && pl.kind === 'file' ? 'file' : 'folder-open'; }
    case 'system': return (SYSTEM_OPS[a.op] || [])[1] || 'monitor';
    case 'obs': return (OBS_OPS[a.op] || [])[1] || 'radio';
    case 'multi': return 'zap';
    case 'folder': return 'folder';
    case 'page': return a.target === 'prev' ? 'arrow-left' : a.target === 'next' ? 'arrow-right' : 'layout-dashboard';
    default: return 'square';
  }
}
function svgIcon(name, cls = '') {
  const ic = (typeof ICONS !== 'undefined' && ICONS[name]) || (typeof ICONS !== 'undefined' && ICONS.square);
  const el = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
  el.setAttribute('viewBox', '0 0 24 24'); el.setAttribute('fill', 'none'); el.setAttribute('stroke', 'currentColor');
  el.setAttribute('stroke-width', '2'); el.setAttribute('stroke-linecap', 'round'); el.setAttribute('stroke-linejoin', 'round');
  if (cls) el.setAttribute('class', cls);
  el.innerHTML = ic ? ic.s : '';  // contenu statique de icons.js
  return el;
}

/* ------------------------------------------------------------------ */
/* État global                                                         */
/* ------------------------------------------------------------------ */
const App = {
  env: { companion: false, local: false, secure: window.isSecureContext, file: location.protocol === 'file:' },
  mode: null,              // 'phone' | 'pc' | 'web'
  source: 'companion',     // 'companion' (config sur le PC) | 'web' (config dans ce navigateur)
  config: null,
  rev: 0,
  profileId: LS.get('profileId'),
  apps: null,
  appsMeta: {},
  appsScanning: false,
  pc: null,
  code: null,
  codeOffset: 0,
  devices: [],
  autostart: null,
  status: {},
  auth: LS.get('auth'),
  icons: {},               // logos automatiques : id du bouton -> /icons/xxx.png
  places: [],              // dossiers et fichiers favoris (choisis sur le PC)
  obs: null,               // configuration OBS (sans mot de passe)
  skipped: [], sources: {},
  deck: { pageId: null, stack: [], edit: false, moveFrom: null },
  deckRoot: null,
  deckEmbedded: false,
};

/* ------------------------------------------------------------------ */
/* Configuration par défaut (mode Web — identique à celle du compagnon) */
/* ------------------------------------------------------------------ */
function makeButton(label, color, action) { return { id: uid(), label, icon: { type: 'auto' }, color, action }; }
function sysBtn(label, op, color = '#64748b', extra = {}) { return makeButton(label, color, { type: 'system', op, ...extra }); }
function defaultConfig() {
  const cols = 5, rows = 3, n = cols * rows, folder = uid(), p1 = uid(), p2 = uid(), p3 = uid();
  const home = [
    makeButton('Chrome', '#4285f4', { type: 'app', appId: '', appName: 'Google Chrome', preset: 'chrome' }),
    makeButton('YouTube', '#ff0033', { type: 'url', url: 'https://www.youtube.com', preset: 'youtube' }),
    makeButton('Volume −', '#22c55e', { type: 'volume', op: 'down', steps: 2 }),
    makeButton('Volume +', '#22c55e', { type: 'volume', op: 'up', steps: 2 }),
    makeButton('Muet', '#ef4444', { type: 'volume', op: 'mute', steps: 1 }),
    makeButton('Précédent', '#a855f7', { type: 'media', op: 'prev' }),
    makeButton('Lecture / Pause', '#a855f7', { type: 'media', op: 'playpause' }),
    makeButton('Suivant', '#a855f7', { type: 'media', op: 'next' }),
    makeButton('Téléchargements', '#f59e0b', { type: 'open', target: 'known:downloads', name: 'Téléchargements' }),
    sysBtn('Capture', 'screenshot', '#06b6d4'), sysBtn('Bureau', 'showdesktop', '#06b6d4'), sysBtn('Gest. tâches', 'taskmgr', '#f59e0b'),
    makeButton('Jeux', '#f97316', { type: 'folder', boardId: folder }), sysBtn('Verrouiller', 'lock', '#6366f1'), null,
  ];
  const windows = [
    sysBtn('Explorateur', 'explorer', '#f59e0b'), sysBtn('Paramètres', 'settings', '#64748b', { page: '' }),
    makeButton('Documents', '#3b82f6', { type: 'open', target: 'known:documents', name: 'Documents' }),
    makeButton('Images', '#ec4899', { type: 'open', target: 'known:pictures', name: 'Images' }),
    makeButton('Corbeille', '#64748b', { type: 'open', target: 'known:recycle', name: 'Corbeille' }),
    makeButton('Copier', '#64748b', { type: 'hotkey', keys: ['ctrl', 'c'] }), makeButton('Coller', '#64748b', { type: 'hotkey', keys: ['ctrl', 'v'] }),
    sysBtn('Vue des tâches', 'taskview', '#06b6d4'), sysBtn('Capture écran', 'screenshot_full', '#06b6d4'),
    sysBtn('Éteindre l’écran', 'monitor_off', '#334155'), sysBtn('Veille', 'sleep', '#6366f1'),
    sysBtn('Redémarrer', 'restart', '#f97316'), sysBtn('Éteindre', 'shutdown', '#ef4444'), null, null,
  ];
  const stream = [
    makeButton('Live', '#ef4444', { type: 'obs', op: 'stream_toggle' }), makeButton('Enregistrer', '#ef4444', { type: 'obs', op: 'record_toggle' }),
    makeButton('Pause enreg.', '#f59e0b', { type: 'obs', op: 'record_pause' }), makeButton('Replay', '#22c55e', { type: 'obs', op: 'replay_save' }),
    makeButton('Caméra virtuelle', '#6366f1', { type: 'obs', op: 'virtualcam_toggle' }), ...Array(n - 5).fill(null),
  ];
  return {
    format: 'nexus-deck-config', version: 1,
    profiles: [{
      id: uid(), name: 'Principal', cols, rows, pages: [p1, p2, p3],
      boards: {
        [p1]: { id: p1, name: 'Accueil', kind: 'page', category: 'Général', buttons: home },
        [p2]: { id: p2, name: 'Windows', kind: 'page', category: 'Système', buttons: windows },
        [p3]: { id: p3, name: 'Stream', kind: 'page', category: 'Stream', buttons: stream },
        [folder]: { id: folder, name: 'Jeux', kind: 'folder', category: 'Gaming', buttons: Array(n).fill(null) },
      },
    }],
  };
}

/* ------------------------------------------------------------------ */
/* Accès à la configuration                                            */
/* ------------------------------------------------------------------ */
function curProfile() {
  const ps = App.config ? App.config.profiles : [];
  let p = ps.find(x => x.id === App.profileId);
  if (!p) { p = ps[0]; if (p) { App.profileId = p.id; LS.set('profileId', p.id); } }
  return p || null;
}
function slotCount(p) { return p.cols * p.rows; }
function currentBoard() {
  const p = curProfile();
  if (!p) return null;
  const d = App.deck;
  d.stack = d.stack.filter(id => p.boards[id]);
  if (d.stack.length) return p.boards[d.stack[d.stack.length - 1]];
  if (!p.pages.includes(d.pageId)) d.pageId = p.pages[0];
  return p.boards[d.pageId];
}
function setConfig(cfg, rev) {
  App.config = cfg;
  App.rev = rev;
  if (App.source === 'companion') LS.set('configCache', { config: cfg, rev });
  curProfile();
  Bus.emit('config');
}
function findAppByName(rx) { return (App.apps || []).find(a => rx.test(a.name)) || null; }
function findApp(action) {
  if (!App.apps || !action) return null;
  return App.apps.find(a => a.id === action.appId) || App.apps.find(a => a.name.toLowerCase() === String(action.appName || '').toLowerCase()) || null;
}

/** Enregistre une nouvelle configuration (sur le PC ou dans ce navigateur). */
async function commit(cfg) {
  if (App.source === 'web') {
    App.config = cfg;
    LS.set('webConfig', cfg);
    Bus.emit('config');
    return true;
  }
  if (!Conn.authed) {
    toast('Connexion au PC nécessaire pour enregistrer une modification', 'err');
    return false;
  }
  const prev = App.config, prevRev = App.rev;
  App.config = cfg;
  Bus.emit('config');
  const r = await Conn.request({ t: 'config_set', config: cfg, baseRev: prevRev });
  if (!r.ok) {
    if (r.error !== 'conflict') { App.config = prev; Bus.emit('config'); }
    toast(r.message || 'Enregistrement impossible', 'err', 4000);
    return false;
  }
  return true;
}

/* ------------------------------------------------------------------ */
/* Connexion WebSocket au compagnon                                    */
/* ------------------------------------------------------------------ */
const Conn = {
  ws: null, state: 'idle', authed: false, role: null, retry: 0, timer: null, manual: true,
  pending: new Map(), seq: 0, pingTimer: null,
  url() { return (location.protocol === 'https:' ? 'wss://' : 'ws://') + location.host + '/ws'; },
  connect(role) { this.role = role; this.manual = false; this.retry = 0; this.open(); },
  open() {
    clearTimeout(this.timer);
    if (this.manual) return;
    if (this.ws && this.ws.readyState < 2) return;
    this.state = 'connecting';
    Bus.emit('conn');
    let ws;
    try { ws = new WebSocket(this.url()); } catch { this.schedule(); return; }
    this.ws = ws;
    ws.onopen = () => {
      if (ws !== this.ws) return;
      this.state = 'open';
      this.retry = 0;
      const a = App.auth || {};
      this.send({ t: 'hello', role: this.role, deviceId: a.deviceId, token: a.token });
      clearInterval(this.pingTimer);
      this.pingTimer = setInterval(() => this.send({ t: 'ping' }), 20000);
      Bus.emit('conn');
    };
    ws.onmessage = (ev) => { if (ws !== this.ws) return; let m; try { m = JSON.parse(ev.data); } catch { return; } onMessage(m); };
    ws.onclose = () => {
      if (ws !== this.ws) return;
      this.state = 'closed';
      this.authed = false;
      clearInterval(this.pingTimer);
      for (const p of this.pending.values()) p.resolve({ ok: false, error: 'disconnected', message: 'Connexion au PC perdue' });
      this.pending.clear();
      Bus.emit('conn');
      if (!this.manual) this.schedule();
    };
    ws.onerror = () => { /* onclose suit */ };
  },
  schedule() {
    clearTimeout(this.timer);
    const delay = Math.min(10000, 1000 * 2 ** Math.min(this.retry, 4));
    this.retry++;
    this.timer = setTimeout(() => this.open(), delay);
  },
  close() {
    this.manual = true;
    clearTimeout(this.timer);
    clearInterval(this.pingTimer);
    const ws = this.ws;
    this.ws = null; this.authed = false; this.state = 'idle';
    if (ws) try { ws.close(); } catch { /* ignore */ }
    Bus.emit('conn');
  },
  send(o) { if (this.ws && this.ws.readyState === 1) { this.ws.send(JSON.stringify(o)); return true; } return false; },
  request(o, timeout = 15000) {
    return new Promise(resolve => {
      const id = 'r' + (++this.seq);
      o.reqId = id;
      if (!this.send(o)) { resolve({ ok: false, error: 'offline', message: 'PC non connecté' }); return; }
      const timer = setTimeout(() => { this.pending.delete(id); resolve({ ok: false, error: 'timeout', message: 'Le PC ne répond pas' }); }, timeout);
      this.pending.set(id, { resolve: (r) => { clearTimeout(timer); resolve(r); } });
    });
  },
};

function onMessage(m) {
  switch (m.t) {
    case 'welcome':
      Conn.authed = true;
      App.pc = m.pc;
      App.appsMeta = m.appsMeta || {};
      App.appsScanning = !!(m.appsMeta && m.appsMeta.scanning);
      if (m.admin) { setCode(m.code); App.devices = m.devices || []; App.autostart = m.autostart; }
      if (m.device && App.auth) { App.auth.name = m.device.name; LS.set('auth', App.auth); }
      App.icons = m.icons || {}; App.places = m.places || []; App.obs = m.obs || null;
      setConfig(m.config, m.rev);
      Bus.emit('conn'); Bus.emit('welcome', m); Bus.emit('devices'); Bus.emit('status');
      if (App.apps) Conn.send({ t: 'apps_get' });
      break;
    case 'auth_required':
      if (Conn.role === 'phone') {
        if (m.reason === 'invalid_token' && App.auth) {
          App.auth = null; LS.del('auth');
          toast('Cet iPhone n’est plus autorisé par le PC. Saisis un nouveau code.', 'err', 4500);
        }
        Bus.emit('auth_required');
      }
      break;
    case 'paired':
      App.auth = { deviceId: m.deviceId, token: m.token, name: m.name };
      LS.set('auth', App.auth);
      toast('Connecté au PC', 'ok');
      Bus.emit('paired');
      break;
    case 'pair_error': Bus.emit('pair_error', m); break;
    case 'config':
      if (m.by && App.config && m.rev !== App.rev && Conn.role === 'phone' && !document.querySelector('.modal')) toast('Boutons mis à jour depuis ' + m.by, '', 1800);
      if (m.icons) App.icons = m.icons;
      setConfig(m.config, m.rev);
      break;
    case 'icons': App.icons = m.icons || {}; Bus.emit('config'); break;
    case 'places': App.places = m.places || []; Bus.emit('places'); break;
    case 'obs': App.obs = m.obs; Bus.emit('obs'); break;
    case 'apps':
      App.apps = m.apps; App.appsScanning = !!m.scanning; App.skipped = m.skipped || []; App.sources = m.sources || {};
      App.appsMeta = { count: m.apps.length, scannedAt: m.scannedAt };
      Bus.emit('apps');
      break;
    case 'apps_meta':
      App.appsMeta = m; App.appsScanning = false;
      Bus.emit('apps');
      break;
    case 'apps_scanning': App.appsScanning = true; Bus.emit('apps'); break;
    case 'code': setCode(m); break;
    case 'devices': App.devices = m.devices || []; Bus.emit('devices'); break;
    case 'status': App.status = m; Bus.emit('status'); break;
    case 'result': { const p = Conn.pending.get(m.reqId); if (p) { Conn.pending.delete(m.reqId); p.resolve(m); } break; }
    case 'revoked':
    case 'logged_out':
      App.auth = null; LS.del('auth');
      toast(m.t === 'revoked' ? 'Cet iPhone a été déconnecté depuis le PC' : 'iPhone déconnecté du PC', '', 4000);
      Conn.close();
      Bus.emit('revoked');
      break;
    case 'error':
      if (m.error === 'pc_mode_local_only') { toast('Le mode PC s’ouvre uniquement sur le PC lui-même (http://localhost:8765)', 'err', 5000); Conn.close(); }
      break;
    default: break;
  }
}
function setCode(c) {
  if (!c) return;
  App.code = { code: c.code, expiresAt: c.expiresAt };
  if (c.now) App.codeOffset = c.now * 1000 - Date.now();
  Bus.emit('code');
}

document.addEventListener('visibilitychange', () => {
  if (document.visibilityState === 'visible' && !Conn.manual && Conn.state !== 'open') { Conn.retry = 0; Conn.open(); }
  Wake.onVisibility();
});
window.addEventListener('online', () => { if (!Conn.manual && Conn.state !== 'open') { Conn.retry = 0; Conn.open(); } });
window.addEventListener('pageshow', () => { if (!Conn.manual && Conn.state !== 'open') { Conn.retry = 0; Conn.open(); } });

/* ------------------------------------------------------------------ */
/* Garder l'écran allumé — Screen Wake Lock API                         */
/* ------------------------------------------------------------------ */
const Wake = {
  want: LS.get('wake', false),
  lock: null,
  state: 'off',   // off | on | paused | insecure | unsupported | error
  error: '',
  supported() { return 'wakeLock' in navigator; },
  async request() {
    if (!this.supported()) {
      this.state = window.isSecureContext ? 'unsupported' : 'insecure';
      Bus.emit('wake');
      return false;
    }
    if (this.lock) return true;
    try {
      const lock = await navigator.wakeLock.request('screen');
      this.lock = lock;
      this.state = 'on';
      this.error = '';
      lock.addEventListener('release', () => {
        if (this.lock === lock) this.lock = null;
        this.state = this.want ? 'paused' : 'off';
        Bus.emit('wake');
      });
      Bus.emit('wake');
      return true;
    } catch (e) {
      this.lock = null;
      this.state = 'error';
      this.error = e && e.name === 'NotAllowedError'
        ? 'Le système a refusé (mode Économie d’énergie, batterie faible ou retour depuis l’écran d’accueil). Touche à nouveau « Garder l’écran allumé ».'
        : ((e && e.message) || String(e));
      Bus.emit('wake');
      return false;
    }
  },
  async enable() { this.want = true; LS.set('wake', true); return this.request(); },
  async disable() {
    this.want = false; LS.set('wake', false);
    const l = this.lock; this.lock = null;
    if (l) { try { await l.release(); } catch { /* ignore */ } }
    this.state = 'off';
    Bus.emit('wake');
  },
  onVisibility() { if (this.want && document.visibilityState === 'visible' && !this.lock) this.request(); },
  onGesture() { if (this.want && !this.lock && document.visibilityState === 'visible') this.request(); },
};
