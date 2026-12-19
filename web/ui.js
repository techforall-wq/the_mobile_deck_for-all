/* NEXUS DECK — écrans, deck, éditeur de boutons, panneau PC */
'use strict';

const root = () => $('#app');
let screenCleanup = [];
/** À appeler au tout début de chaque écran : libère les abonnements de l'écran précédent. */
function beginScreen() {
  screenCleanup.forEach(fn => { try { fn(); } catch { /* ignore */ } });
  screenCleanup = [];
  App.deckRoot = null;
  closeAllModals();
}
function setScreen(name, el) {
  document.body.dataset.screen = name;
  root().replaceChildren(el);
  window.scrollTo(0, 0);
}
function onScreen(evt, fn) { screenCleanup.push(Bus.on(evt, fn)); }
function brand(back) {
  return h('div', { class: 'row' },
    back ? h('button', { class: 'iconbtn', 'aria-label': 'Retour', onclick: back }, '←') : null,
    h('div', { class: 'brand' }, h('div', { class: 'logo-mark' }), 'NEXUS DECK'));
}

/* ================================================================== */
/* Accueil                                                             */
/* ================================================================== */
function showHome() {
  beginScreen();
  Conn.close();
  App.mode = null;
  LS.del('mode');
  location.hash = '';
  setScreen('home', h('div', { class: 'screen' }, h('div', { class: 'wrap' },
    brand(),
    h('h1', null, 'Que veux-tu connecter ?'),
    h('p', { class: 'lead' }, 'Ton iPhone devient un Stream Deck. Ton PC Windows reçoit et exécute les commandes. Les deux doivent être sur le même réseau Wi-Fi.'),
    h('div', { class: 'grid2' },
      h('button', { class: 'card choice', onclick: startPhone },
        h('div', { class: 'big-ico' }, '📱'), h('strong', null, 'Je suis sur mon téléphone'),
        h('span', null, 'Connecter mon téléphone à mon PC avec le code à 6 chiffres, puis utiliser le tableau de boutons.')),
      h('button', { class: 'card choice', onclick: startPc },
        h('div', { class: 'big-ico' }, '🖥️'), h('strong', null, 'Je suis sur mon PC'),
        h('span', null, 'Afficher le code de connexion, gérer les appareils, mes boutons et mes applications.'))),
    h('p', { class: 'muted small', style: { marginTop: '22px' } },
      App.env.companion ? '● Compagnon Windows détecté' : '○ Page ouverte sans le compagnon Windows'))));
}

/* ================================================================== */
/* TÉLÉPHONE                                                           */
/* ================================================================== */
function startPhone() {
  App.mode = 'phone'; LS.set('mode', 'phone');
  location.hash = 'phone';
  if (!App.env.companion) { showPhoneHelp(); return; }
  App.source = 'companion';
  const cache = LS.get('configCache');
  if (cache && !App.config) { App.config = cache.config; App.rev = cache.rev; }
  Conn.connect('phone');
  if (App.auth) showDeck(); else showPhoneConnect();
}

function showPhoneHelp() {
  beginScreen();
  const inp = h('input', { type: 'text', placeholder: '192.168.1.20', inputmode: 'decimal', autocomplete: 'off' });
  const go = () => {
    const v = inp.value.trim().replace(/^https?:\/\//, '').replace(/\/.*$/, '');
    if (!/^[a-zA-Z0-9.\-]+(:\d+)?$/.test(v)) { toast('Adresse invalide', 'err'); return; }
    location.href = 'http://' + (v.includes(':') ? v : v + ':8765') + '/#phone';
  };
  setScreen('phone-help', h('div', { class: 'screen' }, h('div', { class: 'wrap' },
    brand(showHome),
    h('h1', null, 'Ouvre NEXUS DECK depuis ton PC'),
    h('p', { class: 'lead' }, 'Pour piloter le PC, cette page doit être ouverte à l’adresse fournie par le compagnon Windows installé sur ton PC.'),
    h('div', { class: 'card', style: { display: 'grid', gap: '14px' } },
      h('ol', { class: 'steps' },
        h('li', null, 'Sur le PC, lance NEXUS DECK (icône dans la zone de notification).'),
        h('li', null, 'Ouvre le panneau → onglet « Connexion ».'),
        h('li', null, 'Scanne le QR code avec l’appareil photo de l’iPhone, ou tape l’adresse ci-dessous.')),
      h('label', { class: 'field' }, 'Adresse IP du PC', inp),
      h('button', { class: 'btn primary', onclick: go }, 'Ouvrir NEXUS DECK sur ce PC'),
      h('div', { class: 'note warn' }, 'Le téléphone et le PC doivent être sur le même Wi-Fi, et le réseau Wi-Fi du PC doit être de type « Privé » dans Windows.')))));
}

function showPhoneConnect() {
  beginScreen();
  const codeIn = h('input', { type: 'text', inputmode: 'numeric', pattern: '[0-9]*', maxlength: '6', autocomplete: 'one-time-code', placeholder: '••••••', 'aria-label': 'Code à 6 chiffres' });
  const nameIn = h('input', { type: 'text', value: (App.auth && App.auth.name) || LS.get('deviceName', 'iPhone'), maxlength: '40' });
  const msg = h('div', { class: 'note', style: { display: 'none' } });
  const btn = h('button', { class: 'btn primary', style: { width: '100%' } }, 'Se connecter');
  const dot = h('span', { class: 'dot wait' });
  const stateTxt = h('span', null, 'Recherche du PC…');
  let lockTimer = null;

  const updateConn = () => {
    const open = Conn.state === 'open';
    dot.className = 'dot ' + (open ? 'on' : Conn.state === 'connecting' ? 'wait' : '');
    stateTxt.textContent = open ? 'PC joignable — saisis le code affiché sur l’écran du PC' : Conn.state === 'connecting' ? 'Recherche du PC…' : 'PC injoignable, nouvelle tentative…';
  };
  const submit = () => {
    const code = codeIn.value.replace(/\D/g, '');
    if (code.length !== 6) { showMsg('Le code contient 6 chiffres.', 'err'); return; }
    LS.set('deviceName', nameIn.value.trim() || 'iPhone');
    if (!Conn.send({ t: 'pair', code, name: nameIn.value.trim() || 'iPhone' })) { showMsg('PC injoignable. Vérifie que le compagnon est lancé et que tu es sur le même Wi-Fi.', 'err'); return; }
    btn.disabled = true; btn.textContent = 'Vérification…';
  };
  function showMsg(t, kind) { msg.style.display = ''; msg.className = 'note ' + (kind || ''); msg.textContent = t; }
  codeIn.addEventListener('input', () => { codeIn.value = codeIn.value.replace(/\D/g, '').slice(0, 6); if (codeIn.value.length === 6) submit(); });
  btn.addEventListener('click', submit);

  onScreen('conn', updateConn);
  onScreen('pair_error', (m) => {
    btn.disabled = false; btn.textContent = 'Se connecter'; codeIn.value = ''; codeIn.focus();
    const reasons = {
      invalid_code: 'Code incorrect.', code_expired: 'Ce code a expiré. Génère un nouveau code sur le PC.',
      too_many_attempts: 'Trop de tentatives.', too_many_devices: 'Trop d’appareils autorisés : retire un ancien appareil sur le PC.',
    };
    let t = reasons[m.reason] || 'Connexion refusée.';
    if (m.retryAfter) {
      let left = m.retryAfter;
      btn.disabled = true;
      clearInterval(lockTimer);
      const tick = () => {
        if (left <= 0) { clearInterval(lockTimer); btn.disabled = false; btn.textContent = 'Se connecter'; showMsg('Tu peux réessayer.', ''); return; }
        btn.textContent = `Réessaie dans ${left} s`; showMsg(t + ` Nouvel essai possible dans ${left} s.`, 'err'); left--;
      };
      tick(); lockTimer = setInterval(tick, 1000);
    } else showMsg(t, 'err');
  });
  onScreen('welcome', () => { clearInterval(lockTimer); showDeck(); });
  screenCleanup.push(() => clearInterval(lockTimer));

  setScreen('phone-connect', h('div', { class: 'screen' }, h('div', { class: 'wrap', style: { maxWidth: '460px' } },
    brand(showHome),
    h('h1', null, 'Connexion au PC'),
    h('p', { class: 'lead' }, 'Saisis le code à 6 chiffres affiché sur ton PC (NEXUS DECK › Connexion).'),
    h('div', { class: 'card', style: { display: 'grid', gap: '16px' } },
      h('div', { class: 'row small' }, dot, stateTxt),
      h('div', { class: 'code-input' }, codeIn),
      h('label', { class: 'field' }, 'Nom de cet appareil', nameIn),
      btn, msg,
      h('p', { class: 'muted small', style: { margin: 0 } }, 'Le code est vérifié par le PC. Il change après chaque connexion et expire au bout de 10 minutes.')))));
  updateConn();
  setTimeout(() => codeIn.focus(), 250);
}

/* ================================================================== */
/* DECK (téléphone plein écran, ou intégré dans le panneau PC / mode Web) */
/* ================================================================== */
function showDeck() {
  beginScreen();
  const el = h('div', { class: 'deck' });
  setScreen('deck', el);
  mountDeck(el, false);
  onScreen('auth_required', () => showPhoneConnect());
  onScreen('revoked', () => { Conn.connect('phone'); showPhoneConnect(); });
  const g = () => Wake.onGesture();
  document.addEventListener('pointerdown', g, { passive: true });
  screenCleanup.push(() => document.removeEventListener('pointerdown', g));
  if (Wake.want) Wake.request();
}

function mountDeck(container, embedded, cleanupList = screenCleanup) {
  App.deckRoot = container;
  App.deckEmbedded = embedded;
  container.classList.toggle('embedded', embedded);
  renderDeck();
  const offs = [Bus.on('config', renderDeck), Bus.on('conn', updateDeckConn), Bus.on('wake', updateDeckConn)];
  const ro = new ResizeObserver(() => sizeGrid());
  ro.observe(container);
  cleanupList.push(() => { offs.forEach(f => f()); ro.disconnect(); });
}

function updateDeckConn() {
  const r = App.deckRoot;
  if (!r) return;
  const dot = $('.conn-dot', r);
  if (dot) dot.className = 'dot conn-dot ' + (App.source === 'web' ? '' : Conn.authed ? 'on' : Conn.state === 'connecting' ? 'wait' : '');
  const off = $('.offline-overlay', r);
  if (off) off.classList.toggle('hidden', App.source === 'web' || Conn.authed || App.deckEmbedded);
  const wb = $('.wake-btn', r);
  if (wb) { wb.classList.toggle('on', Wake.state === 'on'); wb.textContent = Wake.state === 'on' ? '☀️' : '🌙'; }
}

function renderDeck() {
  const r = App.deckRoot;
  if (!r) return;
  const p = curProfile();
  if (!p) { r.replaceChildren(h('div', { class: 'boot' }, h('div', { class: 'logo-mark' }), h('p', null, 'Chargement…'))); return; }
  const board = currentBoard();
  const d = App.deck;
  const inFolder = d.stack.length > 0;
  const embedded = App.deckEmbedded;

  const bar = h('div', { class: 'deck-bar' },
    embedded ? null : h('button', { class: 'iconbtn', 'aria-label': 'Menu', onclick: openMenu }, '☰'),
    h('div', { class: 'deck-title' },
      inFolder ? h('button', { class: 'iconbtn', 'aria-label': 'Retour', onclick: () => { d.stack.pop(); renderDeck(); } }, '←') : null,
      h('button', { class: 'prof', onclick: openProfiles, title: 'Profils' }, '👤 ' + p.name),
      h('span', { class: 'name' }, (inFolder ? '📁 ' : '') + board.name)),
    h('span', { class: 'dot conn-dot', title: 'Connexion au PC' }),
    embedded ? null : h('button', { class: 'iconbtn wake-btn', 'aria-label': 'Garder l’écran allumé', onclick: openWake }, '🌙'),
    embedded ? h('button', { class: 'iconbtn', title: 'Pages et grille', onclick: openPages }, '🗂️') : null,
    h('button', { class: 'editbtn' + (d.edit ? ' on' : ''), 'aria-label': 'Modifier', title: 'Modifier les boutons', onclick: toggleEdit }, d.edit ? '✓ Terminé' : '✏️ Modifier'));

  const banner = h('div', { class: 'edit-banner' }, d.moveFrom ? 'Touche l’emplacement de destination (ou ✓ pour annuler)' : d.edit ? 'Touche un bouton pour le modifier, ou + pour en ajouter un' : '');
  const grid = h('div', { class: 'deck-grid' + (d.edit ? ' editing' : '') });
  const n = slotCount(p);
  for (let i = 0; i < n; i++) grid.append(renderKey(board, i, board.buttons[i] || null));
  if (board.buttons.slice(n).some(Boolean)) banner.textContent = '⚠ Certains boutons sont masqués : agrandis la grille pour les voir';
  const wrap = h('div', { class: 'deck-grid-wrap' }, grid);
  attachSwipe(wrap);

  let pagesBar;
  if (inFolder) {
    pagesBar = h('div', { class: 'deck-pages' }, h('button', { onclick: () => { d.stack = []; renderDeck(); } }, '← Retour aux pages'));
  } else {
    pagesBar = h('div', { class: 'deck-pages' },
      p.pages.map(pid => {
        const b = p.boards[pid];
        return h('button', { class: pid === board.id ? 'active' : '', onclick: () => { d.pageId = pid; d.stack = []; renderDeck(); } }, (CAT_EMOJI[b.category] || '') + ' ' + b.name);
      }),
      d.edit ? h('button', { onclick: openPages }, '＋ Pages') : null);
  }
  const offline = h('div', { class: 'offline-overlay hidden' }, h('span', { class: 'dot wait' }), 'PC déconnecté — reconnexion…');
  // Conserve la taille courante pendant le remplacement pour éviter tout décalage visuel
  const prevGrid = $('.deck-grid', r);
  if (prevGrid) for (const v of ['--cols', '--size', '--g']) grid.style.setProperty(v, prevGrid.style.getPropertyValue(v));
  r.replaceChildren(bar, banner, wrap, pagesBar, offline);
  updateDeckConn();
  sizeGrid();
  requestAnimationFrame(sizeGrid);
}

function sizeGrid() {
  const r = App.deckRoot;
  if (!r) return;
  const wrap = $('.deck-grid-wrap', r), grid = $('.deck-grid', r);
  const p = curProfile();
  if (!wrap || !grid || !p) return;
  const W = wrap.clientWidth, H = wrap.clientHeight - 8;
  if (W <= 0 || H <= 0) return;
  let cols = p.cols, rows = p.rows;
  if (H > W * 1.15 && cols > rows) [cols, rows] = [rows, cols];  // portrait : grille pivotée
  const gap = Math.max(6, Math.min(14, Math.round(Math.min(W, H) / 40)));
  const size = Math.floor(Math.min((W - gap * (cols - 1)) / cols, (H - gap * (rows - 1)) / rows, 170));
  grid.style.setProperty('--cols', cols);
  grid.style.setProperty('--size', Math.max(40, size) + 'px');
  grid.style.setProperty('--g', gap + 'px');
}

function attachSwipe(el) {
  let sx = 0, sy = 0, t0 = 0;
  el.addEventListener('touchstart', e => { const t = e.touches[0]; sx = t.clientX; sy = t.clientY; t0 = Date.now(); }, { passive: true });
  el.addEventListener('touchend', e => {
    if (App.deck.edit || App.deck.stack.length) return;
    const t = e.changedTouches[0], dx = t.clientX - sx, dy = t.clientY - sy;
    if (Math.abs(dx) > 70 && Math.abs(dx) > Math.abs(dy) * 1.5 && Date.now() - t0 < 600) gotoPage(dx < 0 ? 'next' : 'prev');
  }, { passive: true });
}

function gotoPage(target) {
  const p = curProfile(), d = App.deck;
  const i = Math.max(0, p.pages.indexOf(currentBoard().id));
  if (target === 'next') d.pageId = p.pages[(i + 1) % p.pages.length];
  else if (target === 'prev') d.pageId = p.pages[(i - 1 + p.pages.length) % p.pages.length];
  else if (p.pages.includes(target)) d.pageId = target;
  d.stack = [];
  renderDeck();
}

function toggleEdit() {
  App.deck.edit = !App.deck.edit;
  App.deck.moveFrom = null;
  renderDeck();
}

function iconNode(icon, btn) {
  const ic = icon || { type: 'auto' };
  if (ic.type === 'image' && ic.value) return h('span', { class: 'ki' }, h('img', { src: ic.value, alt: '', class: 'photo' }));
  if (ic.type === 'text') return h('span', { class: 'ki txt' }, ic.value);
  if (ic.type === 'emoji') return h('span', { class: 'ki' }, ic.value || '⬛');
  if (ic.type === 'icon') return h('span', { class: 'ki picto' }, svgIcon(ic.value));
  // Automatique : vrai logo (application, site, dossier Windows…) sinon pictogramme
  const url = btn && (btn._preview || App.icons[btn.id]);
  if (url) {
    const img = h('img', { src: url, alt: '' });
    img.addEventListener('error', () => img.replaceWith(svgIcon(pictoFor(btn.action))));
    return h('span', { class: 'ki logo' }, img);
  }
  return h('span', { class: 'ki picto' }, svgIcon(pictoFor(btn && btn.action)));
}

function renderKey(board, idx, btn) {
  const d = App.deck;
  if (!btn) {
    const isTarget = !!d.moveFrom;
    const el = h('button', { class: 'key empty' + (d.edit ? ' add' : ''), 'aria-label': d.edit ? 'Ajouter un bouton' : 'Emplacement vide' }, d.edit ? (isTarget ? '⤓' : '+') : '');
    if (d.edit) el.addEventListener('click', () => (d.moveFrom ? doMove(board.id, idx) : openEditor(board.id, idx)));
    return el;
  }
  const isMoving = d.moveFrom && d.moveFrom.boardId === board.id && d.moveFrom.index === idx;
  const el = h('button', { class: 'key' + (btn.action.type === 'folder' ? ' folder' : '') + (isMoving ? ' moving' : ''), style: { '--c': btn.color || '#00e5ff' }, 'aria-label': btn.label || 'Bouton' },
    iconNode(btn.icon, btn), btn.label ? h('span', { class: 'kl' + (/\S{11,}/.test(btn.label) ? ' long' : '') }, btn.label) : null,
    d.edit && !d.moveFrom ? h('span', { class: 'edit-dot' }, '✎') : null);
  let lp = null, longFired = false;
  el.addEventListener('pointerdown', () => {
    el.classList.add('pressed');
    longFired = false;
    if (!d.edit) lp = setTimeout(() => { longFired = true; el.classList.remove('pressed'); openEditor(board.id, idx); }, 650);
  });
  const end = () => { el.classList.remove('pressed'); clearTimeout(lp); };
  el.addEventListener('pointerup', end); el.addEventListener('pointerleave', end); el.addEventListener('pointercancel', end);
  el.addEventListener('contextmenu', e => e.preventDefault());
  el.addEventListener('click', () => {
    if (longFired) return;
    if (d.edit) { if (d.moveFrom) doMove(board.id, idx); else openEditor(board.id, idx); return; }
    pressButton(btn, el);
  });
  return el;
}

async function pressButton(btn, el) {
  const a = btn.action || { type: 'none' };
  const d = App.deck;
  if (a.type === 'folder') {
    const p = curProfile();
    if (p.boards[a.boardId]) { d.stack.push(a.boardId); renderDeck(); } else toast('Ce dossier n’existe plus', 'err');
    return;
  }
  if (a.type === 'page') { gotoPage(a.target); return; }
  if (a.type === 'none') return;
  // Éteindre, redémarrer, veille, déconnexion : deuxième appui pour confirmer
  if (a.type === 'system' && DANGEROUS_OPS.includes(a.op) && App.source !== 'web') {
    if (!el.classList.contains('armed')) {
      el.classList.add('armed');
      toast(`Appuie encore sur « ${btn.label || 'ce bouton'} » pour confirmer`, '', 3000);
      setTimeout(() => el.classList.remove('armed'), 3000);
      return;
    }
    el.classList.remove('armed');
  }
  const fail = (m) => { el.classList.remove('err'); void el.offsetWidth; el.classList.add('err'); toast(m, 'err', 3800); };
  if (App.source === 'web') { fail('Mode Web : aucun PC n’est connecté, ce bouton ne peut pas s’exécuter. Installe le compagnon Windows.'); return; }
  if (!Conn.authed) { fail('PC déconnecté — reconnexion en cours…'); Conn.retry = 0; Conn.open(); return; }
  el.classList.add('busy');
  const r = await Conn.request({ t: 'run', profileId: curProfile().id, buttonId: btn.id }, 30000);
  el.classList.remove('busy', 'ok', 'err');
  void el.offsetWidth;
  if (r.ok) el.classList.add('ok'); else fail(r.message || 'Échec');
}

async function doMove(toBoardId, toIdx) {
  const from = App.deck.moveFrom;
  App.deck.moveFrom = null;
  if (!from || (from.boardId === toBoardId && from.index === toIdx)) { renderDeck(); return; }
  const cfg = clone(App.config);
  const p = cfg.profiles.find(x => x.id === App.profileId);
  const a = p.boards[from.boardId], b = p.boards[toBoardId];
  if (!a || !b) { renderDeck(); return; }
  const tmp = b.buttons[toIdx] || null;
  b.buttons[toIdx] = a.buttons[from.index] || null;
  a.buttons[from.index] = tmp;
  await commit(cfg);
  renderDeck();
}

/* ================================================================== */
/* Modales                                                             */
/* ================================================================== */
const openModals = [];
function modal(title, body, foot, { full = false, onClose } = {}) {
  const offs = [];
  const back = h('div', { class: 'modal-back' });
  const close = () => { offs.forEach(f => f()); back.remove(); const i = openModals.indexOf(close); if (i >= 0) openModals.splice(i, 1); if (onClose) onClose(); };
  const m = h('div', { class: 'modal' + (full ? ' full' : ''), role: 'dialog', 'aria-label': title },
    h('div', { class: 'modal-head' }, h('h2', null, title), h('button', { class: 'iconbtn', 'aria-label': 'Fermer', onclick: close }, '✕')),
    h('div', { class: 'modal-body' }, body),
    foot ? h('div', { class: 'modal-foot' }, foot) : null);
  back.append(m);
  back.addEventListener('click', e => { if (e.target === back) close(); });
  $('#modal-root').append(back);
  openModals.push(close);
  return { close, body: $('.modal-body', m), on: (evt, fn) => offs.push(Bus.on(evt, fn)), el: m, setTitle: (t) => { $('.modal-head h2', m).textContent = t; } };
}
function closeAllModals() { [...openModals].forEach(c => c()); }
function confirmBox(text, okLabel = 'Confirmer', danger = true) {
  return new Promise(res => {
    let done = false;
    const m = modal('Confirmation', h('p', { style: { margin: 0, lineHeight: 1.5 } }, text), [
      h('button', { class: 'btn ghost', onclick: () => { done = true; m.close(); res(false); } }, 'Annuler'),
      h('div', { class: 'spacer' }),
      h('button', { class: 'btn ' + (danger ? 'danger' : 'primary'), onclick: () => { done = true; m.close(); res(true); } }, okLabel)],
    { onClose: () => { if (!done) res(false); } });
  });
}

/* ---------------- Menu (téléphone) ---------------- */
function openMenu() {
  const item = (ico, label, fn, sub) => h('button', { class: 'list-item', style: { width: '100%', textAlign: 'left' }, onclick: () => { m.close(); fn(); } },
    h('span', { style: { fontSize: '20px' } }, ico), h('div', { class: 'grow' }, h('div', { class: 'title' }, label), sub ? h('div', { class: 'sub' }, sub) : null));
  const pcName = App.pc ? App.pc.hostname : '—';
  const m = modal('Menu', h('div', { class: 'list' },
    item('✏️', App.deck.edit ? 'Quitter le mode édition' : 'Modifier les boutons', toggleEdit),
    item('🗂️', 'Pages, dossiers et grille', openPages),
    item('👤', 'Profils, export et import', openProfiles),
    item('☀️', 'Garder l’écran allumé', openWake, { on: 'Actif', paused: 'En pause — touche l’écran pour réactiver', off: 'Désactivé', insecure: 'Nécessite le lien https', unsupported: 'Non pris en charge', error: 'Refusé par le système' }[Wake.state]),
    item('📲', 'Mode plein écran', openFullscreenHelp, 'Ajouter NEXUS DECK à l’écran d’accueil'),
    App.source === 'companion' ? item('🔌', 'Déconnecter cet iPhone du PC', logoutPhone, 'Connecté à ' + pcName) : null,
    item('🔁', 'Changer de mode', showHome)));
}

async function logoutPhone() {
  if (!await confirmBox('Déconnecter cet iPhone ? Il faudra saisir un nouveau code pour te reconnecter.', 'Déconnecter')) return;
  if (!Conn.send({ t: 'logout' })) { App.auth = null; LS.del('auth'); Conn.close(); Conn.connect('phone'); showPhoneConnect(); }
}

function openFullscreenHelp() {
  modal('Plein écran sur iPhone', h('div', { style: { display: 'grid', gap: '12px' } },
    h('ol', { class: 'steps' },
      h('li', null, 'Dans Safari, touche le bouton Partager (carré avec une flèche).'),
      h('li', null, 'Choisis « Sur l’écran d’accueil ».'),
      h('li', null, 'Ouvre NEXUS DECK depuis la nouvelle icône : il s’affiche sans barre d’adresse.')),
    h('div', { class: 'note warn' }, 'Selon la version d’iOS, la fonction « Garder l’écran allumé » peut ne pas fonctionner depuis l’icône de l’écran d’accueil. Si c’est le cas, utilise NEXUS DECK directement dans Safari ou règle le verrouillage automatique (voir « Garder l’écran allumé »).')));
}

/* ---------------- Garder l'écran allumé ---------------- */
function openWake() {
  const body = h('div', { style: { display: 'grid', gap: '14px' } });
  const render = () => {
    const st = Wake.state;
    const label = { on: ['ok', 'Actif — l’écran reste allumé tant que NEXUS DECK est ouvert et visible.'],
      paused: ['warn', 'En pause — le navigateur a libéré le verrou (changement d’app, verrouillage…). Il sera redemandé au prochain contact avec l’écran.'],
      off: ['', 'Désactivé.'],
      insecure: ['err', 'Indisponible sur cette adresse : Safari n’autorise cette fonction que sur une page sécurisée (https).'],
      unsupported: ['err', 'Ton navigateur ne prend pas en charge cette fonction (Safari iOS 16.4 ou plus récent requis).'],
      error: ['err', Wake.error || 'Refusé par le système.'] }[st];
    const httpsUrl = App.pc && App.pc.httpsPort ? `https://${location.hostname}:${App.pc.httpsPort}/#phone` : null;
    body.replaceChildren(...[
      h('div', { class: 'row' }, h('span', { class: 'badge ' + label[0] }, st === 'on' ? '☀️ Actif' : st === 'paused' ? '⏸ En pause' : st === 'off' ? '🌙 Désactivé' : '⚠ Indisponible'),
        h('div', { class: 'spacer' }),
        h('button', { class: 'btn ' + (Wake.want ? '' : 'primary'), onclick: async () => { if (Wake.want) await Wake.disable(); else await Wake.enable(); } }, Wake.want ? 'Désactiver' : 'Garder l’écran allumé')),
      h('div', { class: 'note ' + (label[0] === 'err' ? 'err' : label[0] === 'warn' ? 'warn' : '') }, label[1]),
      st === 'insecure' && httpsUrl ? h('div', { class: 'note' }, 'Ouvre cette adresse sécurisée : ', h('div', { class: 'url-pill', style: { margin: '8px 0' } }, httpsUrl),
        'Safari affichera « Cette connexion n’est pas privée » : touche « Afficher les détails » puis « visiter ce site web ». Le certificat est généré par ton PC, pour ton réseau local uniquement. Tu devras ensuite saisir un nouveau code (l’adresse est différente).',
        h('div', { style: { marginTop: '8px' } }, h('a', { class: 'btn sm', href: httpsUrl }, 'Ouvrir la version https'))) : null,
      st === 'insecure' && !httpsUrl && App.source === 'companion' ? h('div', { class: 'note warn' }, 'Le compagnon n’a pas activé l’adresse https (module « cryptography » absent ou port 8766 occupé). Utilise le réglage iOS ci-dessous.') : null,
      h('h3', null, 'Si l’écran s’éteint quand même'),
      h('p', { class: 'muted', style: { margin: 0, lineHeight: 1.5 } }, 'iOS peut refuser ou libérer cette fonction (mode Économie d’énergie, batterie faible, application en arrière-plan). NEXUS DECK ne peut pas l’empêcher. Solution fiable : ',
        h('strong', null, 'Réglages › Luminosité et affichage › Verrouillage automatique › Jamais'), '. Pense à le remettre ensuite. En mode Économie d’énergie, iOS limite le verrouillage automatique.'),
      h('p', { class: 'muted small', style: { margin: 0 } }, 'NEXUS DECK utilise uniquement l’API officielle Screen Wake Lock : aucune vidéo cachée ni astuce qui consommerait la batterie.')].filter(Boolean));
  };
  const m = modal('Garder l’écran allumé', body);
  m.on('wake', render);
  render();
}

/* ---------------- Sélecteur d'application ---------------- */
function appIcon(app, size = 38) {
  const src = app && (app.iconUrl || app.icon);
  return h('div', { class: 'app-ico', style: { width: size + 'px', height: size + 'px' } },
    src ? h('img', { src, alt: '', loading: 'lazy' }) : ((app && app.name) || '?').slice(0, 1).toUpperCase());
}

function openAppPicker({ category = null, title = 'Choisir une application' } = {}, onPick) {
  const search = h('input', { type: 'search', placeholder: '🔎 Tape le nom de l’application…', autocomplete: 'off', class: 'big-input' });
  const chips = h('div', { class: 'chips' });
  const list = h('div', { class: 'list' });
  const info = h('div', { class: 'muted small' });
  const refreshBtn = h('button', { class: 'btn sm', onclick: () => { Conn.request({ t: 'apps_refresh' }); App.appsScanning = true; render(); } }, '⟳ Actualiser');
  let cat = category || 'Toutes';
  const manual = h('div', { style: { display: 'grid', gap: '8px' } });

  const render = () => {
    const online = App.source === 'companion' && Conn.authed;
    refreshBtn.disabled = !online || App.appsScanning;
    refreshBtn.textContent = App.appsScanning ? 'Recherche…' : '⟳ Actualiser';
    if (!online) {
      list.replaceChildren(h('div', { class: 'note warn' }, App.source === 'web'
        ? 'Mode Web : la liste des applications du PC n’est disponible qu’avec le compagnon Windows. Tu peux écrire le nom exact de l’application ci-dessous.'
        : 'PC déconnecté : impossible de charger la liste des applications.'));
      chips.replaceChildren();
      info.textContent = '';
      return;
    }
    if (!App.apps) { list.replaceChildren(h('div', { class: 'muted' }, 'Chargement des applications du PC…')); return; }
    const cats = ['Toutes', 'Récentes', ...[...new Set(App.apps.map(a => a.category))].sort()];
    chips.replaceChildren(...cats.map(c => h('button', { class: 'chip' + (c === cat ? ' active' : ''), onclick: () => { cat = c; render(); } }, c)));
    const q = search.value.trim().toLowerCase();
    const items = App.apps.filter(a => (cat === 'Toutes' || (cat === 'Récentes' ? a.isNew : a.category === cat)) && (!q || a.name.toLowerCase().includes(q)));
    info.textContent = `${items.length} sur ${App.apps.length} applications trouvées sur ton PC`;
    if (!items.length) {
      list.replaceChildren(h('div', { class: 'note' }, App.apps.length
        ? 'Aucune application ne correspond. Elle n’apparaît pas ? Sur le PC : « Mes applications » › « Ajouter une application ».'
        : (App.appsScanning ? 'Recherche des applications sur le PC…' : 'Aucune application trouvée. Touche « Actualiser ».')));
      return;
    }
    const out = [];
    let letter = '';
    for (const a of items) {
      const L = (a.name[0] || '#').toUpperCase();
      if (L !== letter) { letter = L; out.push(h('div', { class: 'letter' }, L)); }
      out.push(h('button', { class: 'list-item big' + (a.available ? '' : ' unavail'), style: { width: '100%', textAlign: 'left' }, onclick: () => { if (!a.available) { toast('Application indisponible : actualise la liste', 'err'); return; } m.close(); onPick(a); } },
        appIcon(a, 44), h('div', { class: 'grow' },
          h('div', { class: 'title' }, a.name, ' ', a.isNew ? h('span', { class: 'badge new' }, 'Nouveau') : null, !a.available ? h('span', { class: 'badge err' }, 'Indisponible') : null),
          h('div', { class: 'sub' }, a.category + ' · ' + a.source))));
    }
    list.replaceChildren(...out);
  };
  const mi = h('input', { type: 'text', placeholder: 'Ex. : Google Chrome' });
  manual.append(h('label', { class: 'field' }, 'Nom exact de l’application', mi),
    h('button', { class: 'btn sm', onclick: () => { const v = mi.value.trim(); if (!v) return; m.close(); onPick({ id: '', name: v, iconUrl: null, manual: true }); } }, 'Utiliser ce nom'));
  search.addEventListener('input', render);
  const m = modal(title, [h('div', { class: 'row' }, h('div', { style: { flex: 1, minWidth: '180px' } }, search), refreshBtn), chips, info, list, App.source === 'web' ? manual : null], null, { full: true });
  m.on('apps', render);
  m.on('conn', render);
  if (App.source === 'companion' && Conn.authed && !App.apps) Conn.send({ t: 'apps_get' });
  render();
  setTimeout(() => { if (window.matchMedia('(pointer: fine)').matches) search.focus(); }, 200);
}

/* ---------------- Éditeur de boutons (ultra simple) ---------------- */
const UI_TYPES = [
  ['app', 'app-window', 'Ouvrir une application', '#00e5ff'],
  ['url', 'globe', 'Ouvrir un site web', '#3b82f6'],
  ['game', 'gamepad-2', 'Lancer un jeu', '#f97316'],
  ['volume', 'volume-2', 'Régler le son', '#22c55e'],
  ['media', 'play-circle', 'Musique et vidéos', '#a855f7'],
  ['text', 'type', 'Écrire un texte', '#14b8a6'],
  ['open', 'folder-open', 'Ouvrir un dossier ou un fichier', '#f59e0b'],
  ['system', 'monitor', 'Windows (verrouiller, éteindre…)', '#6366f1'],
  ['close', 'x-circle', 'Fermer une application', '#ef4444'],
  ['obs', 'radio', 'OBS (live, enregistrement)', '#ef4444'],
  ['hotkey', 'keyboard', 'Raccourci clavier', '#64748b'],
  ['multi', 'zap', 'Plusieurs actions d’un coup', '#14b8a6'],
  ['folder', 'folder', 'Groupe de boutons', '#f59e0b'],
  ['page', 'layout-dashboard', 'Changer de page', '#6366f1'],
];
const STEP_TYPES = UI_TYPES.filter(([t]) => !['multi', 'folder', 'page'].includes(t));
function uiTypeOf(a) {
  if (!a || !a.type || a.type === 'none') return 'none';
  if (a.type === 'app' && a.preset === 'game') return 'game';
  return a.type;
}
function actionForUiType(t) {
  switch (t) {
    case 'app': return { type: 'app', appId: '', appName: '' };
    case 'game': return { type: 'app', preset: 'game', appId: '', appName: '' };
    case 'close': return { type: 'close', appId: '', appName: '' };
    case 'url': return { type: 'url', url: '' };
    case 'hotkey': return { type: 'hotkey', keys: ['ctrl', 'c'] };
    case 'volume': return { type: 'volume', op: 'up', steps: 2 };
    case 'media': return { type: 'media', op: 'playpause' };
    case 'text': return { type: 'text', text: '', enter: false };
    case 'open': return { type: 'open', target: '' };
    case 'system': return { type: 'system', op: '' };
    case 'obs': return { type: 'obs', op: '' };
    case 'multi': return { type: 'multi', steps: [] };
    case 'folder': return { type: 'folder', boardId: '' };
    case 'page': return { type: 'page', target: 'next' };
    default: return { type: 'none' };
  }
}
function isServerAction(a) { return a && ['app', 'url', 'hotkey', 'volume', 'media', 'multi', 'text', 'open', 'system', 'close', 'obs'].includes(a.type); }

function hostLabel(url) {
  const q = QUICK_SITES.find(([, u]) => u === url);
  if (q) return q[0];
  try { const hn = new URL(url).hostname.replace(/^www\./, ''); return hn.charAt(0).toUpperCase() + hn.slice(1); } catch { return 'Site web'; }
}
/** Nom proposé automatiquement d'après l'action. */
function autoLabel(a) {
  if (!a) return '';
  switch (a.type) {
    case 'app': return a.appName || '';
    case 'close': return a.appName ? 'Fermer ' + a.appName : '';
    case 'url': return a.url && a.url.length > 10 ? hostLabel(a.url) : '';
    case 'volume': return { up: 'Volume +', down: 'Volume −', mute: 'Muet', set: `Volume ${a.level} %` }[a.op] || '';
    case 'media': return { playpause: 'Lecture / Pause', next: 'Suivant', prev: 'Précédent', stop: 'Stop' }[a.op] || '';
    case 'text': return a.text ? (a.text.length > 14 ? a.text.slice(0, 13) + '…' : a.text) : '';
    case 'open': { const [k, v] = (a.target || '').split(':'); if (k === 'known') return (KNOWN_FOLDERS[v] || [''])[0]; return a.name || ''; }
    case 'system': return a.op === 'settings' && a.page ? SETTINGS_PAGES[a.page] : (SYSTEM_OPS[a.op] || [, , ''])[2];
    case 'obs': return a.op === 'scene' ? (a.scene || 'Scène') : a.op === 'mute_toggle' ? (a.input || 'Micro') : (OBS_OPS[a.op] || [, , ''])[2];
    case 'hotkey': return a.keys.map(keyLabel).join('+');
    case 'multi': return 'Macro';
    case 'folder': return 'Groupe';
    case 'page': return a.target === 'prev' ? 'Page précédente' : a.target === 'next' ? 'Page suivante' : 'Page';
    default: return '';
  }
}

function validateAction(a) {
  const t = a && a.type;
  if (!t || t === 'none') return 'Choisis ce que doit faire le bouton.';
  if ((t === 'app' || t === 'close') && !a.appId && !a.appName) return 'Choisis une application.';
  if (t === 'url') {
    try { const u = new URL(a.url); if (!['http:', 'https:'].includes(u.protocol)) throw 0; } catch { return 'Adresse du site invalide (elle doit commencer par https://).'; }
    if (/[\s"<>\\^`{|}]/.test(a.url)) return 'L’adresse contient des caractères non autorisés (espaces, guillemets…).';
  }
  if (t === 'hotkey' && !a.keys.some(k => !MODIFIERS.includes(k))) return 'Choisis une touche principale pour le raccourci.';
  if (t === 'text' && !a.text) return 'Écris le texte à taper.';
  if (t === 'open' && !a.target) return 'Choisis un dossier ou un fichier.';
  if (t === 'system' && !a.op) return 'Choisis une action Windows.';
  if (t === 'obs') { if (!a.op) return 'Choisis une action OBS.'; if (a.op === 'scene' && !a.scene) return 'Choisis la scène OBS.'; if (a.op === 'mute_toggle' && !a.input) return 'Choisis le micro ou le son OBS.'; }
  if (t === 'multi') {
    if (!a.steps.length) return 'Ajoute au moins une étape.';
    if (a.steps.length > 20) return '20 étapes maximum.';
    for (const [i, s] of a.steps.entries()) { const e = validateAction(s.action); if (e) return `Étape ${i + 1} : ${e}`; }
  }
  return null;
}

function seg(options, value, onPick, cls = '') {
  return h('div', { class: 'seg ' + cls }, options.map(([v, l]) => h('button', { type: 'button', class: v === value ? 'active' : '', onclick: () => onPick(v) }, l)));
}
/** Grande liste de choix avec pictogramme (pensée pour être lisible par tous). */
function choiceList(items, value, onPick) {
  return h('div', { class: 'choice-list' }, items.map(([v, label, picto, img]) => h('button', { type: 'button', class: 'choice' + (v === value ? ' sel' : ''), onclick: () => onPick(v) },
    img ? h('img', { src: img, alt: '' }) : h('span', { class: 'cpicto' }, svgIcon(picto || 'square')), h('span', null, label), v === value ? h('span', { class: 'check' }, '✓') : null)));
}

function browserSelect(a, set) {
  const browsers = (App.apps || []).filter(x => x.category === 'Navigateurs' && x.available);
  const sel = h('select', null, h('option', { value: '' }, 'Navigateur habituel du PC'),
    browsers.map(b => h('option', { value: b.id, selected: a.browserAppId === b.id }, b.name)),
    a.browserAppId && !browsers.some(b => b.id === a.browserAppId) ? h('option', { value: a.browserAppId, selected: true }, a.browserName || 'Navigateur choisi') : null);
  sel.addEventListener('change', () => {
    const b = browsers.find(x => x.id === sel.value);
    const n = { ...a };
    if (b) { n.browserAppId = b.id; n.browserName = b.name; } else { delete n.browserAppId; delete n.browserName; }
    set(n, false);
  });
  return h('label', { class: 'field' }, 'Ouvrir avec', sel);
}

function hotkeyField(a, set) {
  const keys = a.keys || [];
  const mods = MODIFIERS.filter(m => keys.includes(m));
  const main = keys.find(k => !MODIFIERS.includes(k)) || '';
  const update = (newMods, newMain) => set({ ...a, type: 'hotkey', keys: [...MODIFIERS.filter(m => newMods.includes(m)), ...(newMain ? [newMain] : [])] }, true);
  const sel = h('select', null, h('option', { value: '' }, '— touche —'), KEY_LIST.map(k => h('option', { value: k, selected: k === main }, keyLabel(k))));
  sel.addEventListener('change', () => update(mods, sel.value));
  const capture = h('button', { type: 'button', class: 'btn sm' }, '⏺ Capturer au clavier');
  capture.addEventListener('click', () => {
    capture.textContent = 'Appuie sur la combinaison…';
    const onKey = (e) => {
      e.preventDefault(); e.stopPropagation();
      const code = e.code || '';
      let k = null;
      if (/^Key[A-Z]$/.test(code)) k = code.slice(3).toLowerCase();
      else if (/^Digit\d$/.test(code)) k = code.slice(5);
      else if (/^F\d{1,2}$/.test(code)) k = code.toLowerCase();
      else k = { Enter: 'enter', Escape: 'esc', Tab: 'tab', Space: 'space', Backspace: 'backspace', Delete: 'delete', Insert: 'insert', Home: 'home', End: 'end', PageUp: 'pageup', PageDown: 'pagedown', ArrowUp: 'up', ArrowDown: 'down', ArrowLeft: 'left', ArrowRight: 'right', PrintScreen: 'printscreen', Minus: 'minus', Equal: 'plus', Comma: 'comma', Period: 'period', Slash: 'slash', Semicolon: 'semicolon', Quote: 'quote', BracketLeft: 'bracketleft', BracketRight: 'bracketright', Backslash: 'backslash', Backquote: 'backquote' }[code] || null;
      if (!k) return;
      document.removeEventListener('keydown', onKey, true);
      const m = [];
      if (e.ctrlKey) m.push('ctrl'); if (e.altKey) m.push('alt'); if (e.shiftKey) m.push('shift'); if (e.metaKey) m.push('win');
      update(m, k);
    };
    document.addEventListener('keydown', onKey, true);
  });
  return h('div', { style: { display: 'grid', gap: '10px' } },
    h('div', { class: 'seg' }, MODIFIERS.map(m => h('button', { type: 'button', class: mods.includes(m) ? 'active' : '', onclick: () => update(mods.includes(m) ? mods.filter(x => x !== m) : [...mods, m], main) }, keyLabel(m)))),
    h('label', { class: 'field' }, 'Touche principale', sel),
    h('div', { class: 'row' }, h('span', { class: 'badge' }, keys.length ? keys.map(keyLabel).join(' + ') : '—'), capture));
}

function appField(a, set, { nested, game, close, onApp }) {
  const app = findApp(a);
  const known = !!(a.appId || a.appName);
  const notFound = known && App.apps && !app && App.source === 'companion';
  const title = close ? 'Quelle application fermer ?' : game ? 'Choisir un jeu' : 'Choisir une application';
  return h('div', { style: { display: 'grid', gap: '10px' } },
    known ? h('div', { class: 'picked-app' }, appIcon(app || { name: a.appName }, 48), h('div', { class: 'grow' },
      h('div', { class: 'title' }, a.appName || (app && app.name) || 'Application'),
      h('div', { class: 'sub' }, app ? app.source : (App.source === 'web' ? 'sera recherchée sur le PC' : '')))) : null,
    notFound ? h('div', { class: 'note warn' }, 'Cette application n’est plus trouvée sur le PC. Choisis-la de nouveau.') : null,
    h('button', { type: 'button', class: 'btn ' + (known ? '' : 'primary big'), onclick: () => openAppPicker({ category: game ? 'Jeux' : null, title }, (picked) => {
      set({ ...a, appId: picked.id, appName: picked.name }, true);
      if (!nested && onApp) onApp(picked);
    }) }, known ? 'Changer' : (game ? '🎮 Choisir le jeu' : '🗂️ ' + title)));
}

function placesChoices(a, set, admin) {
  const items = Object.entries(KNOWN_FOLDERS).map(([k, [label, picto]]) => ['known:' + k, label, picto]);
  const mine = App.places.map(p => ['place:' + p.id, p.name + (p.available === false ? ' (introuvable)' : ''), p.kind === 'file' ? 'file' : 'folder-open']);
  const pick = (v) => {
    const [k, id] = v.split(':');
    const name = k === 'known' ? KNOWN_FOLDERS[id][0] : (App.places.find(p => p.id === id) || {}).name || '';
    set({ type: 'open', target: v, name }, true);
  };
  const browse = async (kind) => {
    const r = await Conn.request({ t: 'place_browse', kind }, 600000);
    if (r.ok && r.place) pick('place:' + r.place.id); else if (r.error !== 'cancelled') toast(r.message, 'err');
  };
  return h('div', { style: { display: 'grid', gap: '12px' } },
    h('h3', null, 'Dossiers Windows'), choiceList(items, a.target, pick),
    h('h3', null, 'Mes dossiers et fichiers'),
    mine.length ? choiceList(mine, a.target, pick) : h('p', { class: 'muted small', style: { margin: 0 } }, 'Aucun pour l’instant.'),
    admin ? h('div', { class: 'row' }, h('button', { type: 'button', class: 'btn', onclick: () => browse('folder') }, '📁 Choisir un dossier sur le PC…'),
      h('button', { type: 'button', class: 'btn', onclick: () => browse('file') }, '📄 Choisir un fichier sur le PC…'))
      : h('div', { class: 'note' }, 'Pour ajouter un dossier ou un fichier précis : sur le PC, ouvre NEXUS DECK › Paramètres › « Dossiers et fichiers » › Parcourir. Il apparaîtra ici.'));
}

function obsFields(a, set) {
  const box = h('div', { style: { display: 'grid', gap: '12px' } });
  let info = null;
  const render = () => {
    const ops = Object.entries(OBS_OPS).filter(([k]) => !['stream_start', 'stream_stop'].includes(k)).map(([k, [label, picto]]) => [k, label, picto]);
    const parts = [];
    if (!App.obs || !App.obs.enabled) {
      parts.push(h('div', { class: 'note warn' }, 'OBS n’est pas encore relié. Sur le PC : NEXUS DECK › Paramètres › OBS (une seule fois).'));
    } else if (info && !info.connected) {
      parts.push(h('div', { class: 'note warn' }, info.error || 'OBS ne répond pas. Ouvre OBS sur le PC.'));
    }
    parts.push(choiceList(ops, a.op, (op) => set({ type: 'obs', op, scene: a.scene || '', input: a.input || '' }, true)));
    if (a.op === 'scene') {
      const scenes = (info && info.scenes) || [];
      const sel = h('select', null, h('option', { value: '' }, scenes.length ? '— choisis une scène —' : 'Ouvre OBS pour voir tes scènes'), scenes.map(s => h('option', { value: s, selected: s === a.scene }, s)),
        a.scene && !scenes.includes(a.scene) ? h('option', { value: a.scene, selected: true }, a.scene) : null);
      sel.addEventListener('change', () => set({ ...a, scene: sel.value }, true));
      parts.push(h('label', { class: 'field' }, 'Scène', sel));
    }
    if (a.op === 'mute_toggle') {
      const inputs = (info && info.inputs) || [];
      const sel = h('select', null, h('option', { value: '' }, inputs.length ? '— choisis le micro ou le son —' : 'Ouvre OBS pour voir tes sources'), inputs.map(s => h('option', { value: s, selected: s === a.input }, s)),
        a.input && !inputs.includes(a.input) ? h('option', { value: a.input, selected: true }, a.input) : null);
      sel.addEventListener('change', () => set({ ...a, input: sel.value }, true));
      parts.push(h('label', { class: 'field' }, 'Source audio', sel));
    }
    box.replaceChildren(...parts);
  };
  render();
  if (App.source === 'companion' && Conn.authed && App.obs && App.obs.enabled) {
    Conn.request({ t: 'obs_info' }).then(r => { info = r.obs || null; render(); });
  }
  return box;
}

/** Champs d'une action. set(newAction, rerender) */
function actionFields(a, set, opts = {}) {
  const t = uiTypeOf(a);
  const p = curProfile();
  switch (t) {
    case 'app': case 'game': case 'close': return appField(a, set, { ...opts, game: t === 'game', close: t === 'close' });
    case 'url': {
      const inp = h('input', { type: 'url', value: a.url || '', placeholder: 'https://…', autocapitalize: 'off', autocorrect: 'off', class: 'big-input' });
      inp.addEventListener('input', () => set({ ...a, url: inp.value.trim() }, false));
      inp.addEventListener('change', () => set({ ...a, url: inp.value.trim() }, true));
      return h('div', { style: { display: 'grid', gap: '12px' } },
        h('h3', null, 'Sites populaires'),
        h('div', { class: 'chips wrap' }, QUICK_SITES.map(([name, url]) => h('button', { type: 'button', class: 'chip' + (a.url === url ? ' active' : ''), onclick: () => set({ ...a, url, preset: name === 'YouTube' ? 'youtube' : undefined }, true) }, name))),
        h('label', { class: 'field' }, 'Ou l’adresse du site', inp), browserSelect(a, set));
    }
    case 'hotkey': return hotkeyField(a, set);
    case 'volume': {
      const parts = [seg([['up', '🔊 Monter'], ['down', '🔉 Baisser'], ['mute', '🔇 Couper'], ['set', '🎚️ Régler à…']], a.op, v => set(v === 'set' ? { type: 'volume', op: 'set', level: 50 } : { type: 'volume', op: v, steps: 2 }, true), 'big')];
      if (a.op === 'set') {
        const lab = h('strong', null, (a.level ?? 50) + ' %');
        const r = h('input', { type: 'range', min: '0', max: '100', step: '2', value: a.level ?? 50, class: 'range' });
        r.addEventListener('input', () => { lab.textContent = r.value + ' %'; set({ ...a, level: +r.value }, false); });
        parts.push(h('div', { class: 'row' }, r, lab));
      } else if (a.op !== 'mute') {
        const st = h('select', null, Array.from({ length: 10 }, (_, i) => h('option', { value: i + 1, selected: (a.steps || 1) === i + 1 }, `${(i + 1) * 2} % à chaque appui`)));
        st.addEventListener('change', () => set({ ...a, steps: +st.value }, false));
        parts.push(h('label', { class: 'field' }, 'Intensité', st));
      }
      return h('div', { style: { display: 'grid', gap: '12px' } }, parts);
    }
    case 'media': return choiceList([['playpause', 'Lecture / Pause', 'play-circle'], ['next', 'Morceau suivant', 'skip-forward'], ['prev', 'Morceau précédent', 'skip-back'], ['stop', 'Stop', 'square']], a.op, v => set({ type: 'media', op: v }, true));
    case 'text': {
      const ta = h('textarea', { rows: '4', maxlength: '1000', placeholder: 'Ex. : Bonjour, je suis en réunion, je te rappelle !', class: 'big-input' }, a.text || '');
      ta.addEventListener('input', () => set({ ...a, text: ta.value }, false));
      ta.addEventListener('change', () => set({ ...a, text: ta.value }, true));
      const cb = h('input', { type: 'checkbox', checked: !!a.enter });
      cb.addEventListener('change', () => set({ ...a, enter: cb.checked }, false));
      return h('div', { style: { display: 'grid', gap: '12px' } }, h('label', { class: 'field' }, 'Texte à écrire sur le PC', ta),
        h('label', { class: 'check-row' }, cb, 'Appuyer sur Entrée après (pour envoyer le message)'),
        h('p', { class: 'muted small', style: { margin: 0 } }, 'Le texte s’écrit là où se trouve le curseur sur le PC (message, document, jeu…). Accents et emojis acceptés.'));
    }
    case 'open': return placesChoices(a, set, App.mode === 'pc' && App.source === 'companion');
    case 'system': {
      const items = Object.entries(SYSTEM_OPS).map(([k, [label, picto]]) => [k, label + (DANGEROUS_OPS.includes(k) ? ' ⚠' : ''), picto]);
      const parts = [choiceList(items, a.op, op => set(op === 'settings' ? { type: 'system', op, page: '' } : { type: 'system', op }, true))];
      if (a.op === 'settings') {
        const sel = h('select', null, Object.entries(SETTINGS_PAGES).map(([k, l]) => h('option', { value: k, selected: (a.page || '') === k }, l)));
        sel.addEventListener('change', () => set({ ...a, page: sel.value }, true));
        parts.push(h('label', { class: 'field' }, 'Quelle page des paramètres ?', sel));
      }
      if (DANGEROUS_OPS.includes(a.op)) parts.push(h('div', { class: 'note warn' }, 'Par sécurité, il faudra appuyer deux fois sur ce bouton pour confirmer.'));
      return h('div', { style: { display: 'grid', gap: '12px' } }, parts);
    }
    case 'obs': return obsFields(a, set);
    case 'multi': return stepsEditor(a, set);
    case 'folder': {
      const b = p && p.boards[a.boardId];
      return h('div', { class: 'note' }, b ? `Ce bouton ouvre le groupe « ${b.name} ». Ouvre-le, puis touche « Modifier » pour y ajouter des boutons.` : 'Un nouveau groupe de boutons sera créé. Tu pourras ensuite y ranger d’autres boutons (par exemple tous tes jeux).');
    }
    case 'page': {
      const items = [['next', 'Page suivante', 'arrow-right'], ['prev', 'Page précédente', 'arrow-left'], ...(p ? p.pages.map(id => [id, 'Page « ' + p.boards[id].name + ' »', 'layout-dashboard']) : [])];
      return choiceList(items, a.target, v => set({ type: 'page', target: v }, true));
    }
    default: return h('div', { class: 'muted small' }, 'Choisis une action.');
  }
}

function stepsEditor(a, set) {
  const steps = a.steps || [];
  const upd = (ns) => set({ ...a, type: 'multi', steps: ns }, true);
  const box = h('div', { style: { display: 'grid', gap: '10px' } });
  steps.forEach((s, i) => {
    const typeSel = h('select', null, STEP_TYPES.map(([v, , l]) => h('option', { value: v, selected: uiTypeOf(s.action) === v }, l)));
    typeSel.addEventListener('change', () => { const ns = clone(steps); ns[i].action = actionForUiType(typeSel.value); upd(ns); });
    const delay = h('select', null, [0, 100, 300, 500, 1000, 2000, 3000, 5000, 10000].map(v => h('option', { value: v, selected: (s.delayMs || 0) === v }, v ? `Attendre ${v >= 1000 ? v / 1000 + ' s' : v + ' ms'} avant` : 'Sans attendre')));
    delay.addEventListener('change', () => { steps[i].delayMs = +delay.value; set({ ...a, steps }, false); });
    const fields = actionFields(s.action, (na, rr) => { const ns = clone(steps); ns[i].action = na; if (rr) upd(ns); else { steps[i].action = na; set({ ...a, steps }, false); } }, { nested: true });
    box.append(h('div', { class: 'step-card' },
      h('div', { class: 'row' }, h('strong', null, `Étape ${i + 1}`),
        h('div', { class: 'row' },
          h('button', { type: 'button', class: 'btn sm', disabled: i === 0, onclick: () => { const ns = clone(steps); [ns[i - 1], ns[i]] = [ns[i], ns[i - 1]]; upd(ns); } }, '↑'),
          h('button', { type: 'button', class: 'btn sm', disabled: i === steps.length - 1, onclick: () => { const ns = clone(steps); [ns[i + 1], ns[i]] = [ns[i], ns[i + 1]]; upd(ns); } }, '↓'),
          h('button', { type: 'button', class: 'btn sm danger', onclick: () => { const ns = clone(steps); ns.splice(i, 1); upd(ns); } }, '✕'))),
      h('div', { class: 'grid2', style: { gap: '8px' } }, typeSel, delay), fields));
  });
  box.append(h('button', { type: 'button', class: 'btn', disabled: steps.length >= 20, onclick: () => upd([...clone(steps), { delayMs: steps.length ? 300 : 0, action: { type: 'hotkey', keys: ['ctrl', 'c'] } }]) }, '＋ Ajouter une étape'),
    h('p', { class: 'muted small', style: { margin: 0 } }, 'Les étapes s’exécutent dans l’ordre, en un seul appui.'));
  return box;
}

function openEditor(boardId, idx) {
  const p = curProfile();
  const board = p && p.boards[boardId];
  if (!board) return;
  if (App.source === 'companion' && !Conn.authed) { toast('Connexion au PC nécessaire pour modifier les boutons', 'err'); return; }
  const existing = board.buttons[idx] || null;
  const draft = existing ? clone(existing) : { id: uid(), label: '', icon: { type: 'auto' }, color: '#00e5ff', action: { type: 'none' } };
  if (!draft.icon) draft.icon = { type: 'auto' };
  let labelAuto = !existing || draft.label === autoLabel(draft.action);
  let step = existing ? 'config' : 'type';
  let previewTimer = null;

  const body = h('div', { style: { display: 'grid', gap: '16px' } });
  const preview = h('div', { class: 'preview-wrap' });
  const labelIn = h('input', { type: 'text', value: draft.label, maxlength: '40', placeholder: 'Nom du bouton', class: 'big-input' });
  const fieldsBox = h('div');
  const looksBox = h('div', { style: { display: 'grid', gap: '12px' } });
  const testBtn = h('button', { class: 'btn' }, '▶ Essayer');
  const saveBtn = h('button', { class: 'btn primary big' }, '✓ Enregistrer');

  const updatePreview = () => {
    preview.replaceChildren(h('div', { class: 'key' + (draft.action.type === 'folder' ? ' folder' : ''), style: { '--c': draft.color, '--size': '120px' } },
      iconNode(draft.icon, draft), draft.label ? h('span', { class: 'kl' }, draft.label) : null));
    testBtn.disabled = !isServerAction(draft.action) || App.source !== 'companion' || !Conn.authed;
  };
  const refreshLogo = () => {
    clearTimeout(previewTimer);
    draft._preview = null;
    const a = draft.action;
    if (draft.icon.type !== 'auto' || !isServerAction(a) || validateAction(a)) { updatePreview(); return; }
    const local = (a.type === 'app' || a.type === 'close') ? findApp(a) : null;
    if (local && local.iconUrl) { draft._preview = local.iconUrl; updatePreview(); return; }
    if (existing && JSON.stringify(existing.action) === JSON.stringify(a) && App.icons[existing.id]) { draft._preview = App.icons[existing.id]; updatePreview(); return; }
    updatePreview();
    if (App.source !== 'companion' || !Conn.authed) return;
    previewTimer = setTimeout(async () => {
      const r = await Conn.request({ t: 'icon_preview', action: a }, 15000);
      if (r.ok && r.url && draft.action === a) { draft._preview = r.url; updatePreview(); }
    }, 400);
  };
  const setAction = (na, rerender) => {
    draft.action = na;
    if (labelAuto) { draft.label = autoLabel(na); labelIn.value = draft.label; }
    if (rerender) renderFields();
    refreshLogo();
  };
  const applyApp = (app) => {
    if (APP_CAT_COLOR[app.category]) draft.color = APP_CAT_COLOR[app.category];
    renderLooks();
  };
  function renderFields() { fieldsBox.replaceChildren(actionFields(draft.action, setAction, { onApp: applyApp })); }

  function renderLooks() {
    const modes = [['auto', '✨ Vrai logo'], ['icon', 'Pictogramme'], ['emoji', 'Emoji'], ['image', 'Image'], ['text', 'Texte']];
    const cur = draft.icon.type;
    let content = null;
    if (cur === 'auto') {
      content = h('p', { class: 'muted small', style: { margin: 0 } }, 'Le logo est trouvé automatiquement : icône de l’application installée sur ton PC, logo du site web, icône du dossier Windows… Pour les actions sans logo (son, verrouiller…), un pictogramme clair est utilisé.');
    } else if (cur === 'icon') {
      const q = h('input', { type: 'search', placeholder: 'Chercher un pictogramme (ex. : micro, jeu, maison)' });
      const grid = h('div', { class: 'emoji-grid picto-grid' });
      const fill = () => {
        const s = q.value.trim().toLowerCase();
        grid.replaceChildren(...Object.entries(ICONS).filter(([k, v]) => !s || k.includes(s) || v.k.includes(s)).map(([k]) =>
          h('button', { type: 'button', class: draft.icon.value === k ? 'sel' : '', title: k, onclick: () => { draft.icon = { type: 'icon', value: k }; fill(); updatePreview(); } }, svgIcon(k))));
      };
      q.addEventListener('input', fill);
      fill();
      content = h('div', { style: { display: 'grid', gap: '8px' } }, q, grid);
    } else if (cur === 'emoji') {
      content = h('div', { class: 'emoji-grid' }, EMOJIS.map(e => h('button', { type: 'button', class: draft.icon.value === e ? 'sel' : '', onclick: () => { draft.icon = { type: 'emoji', value: e }; renderLooks(); updatePreview(); } }, e)));
    } else if (cur === 'image') {
      content = h('div', { class: 'row' },
        h('button', { type: 'button', class: 'btn', onclick: async () => {
          const f = await pickFile('image/*');
          if (!f) return;
          try { draft.icon = { type: 'image', value: await imageToDataUrl(f) }; renderLooks(); updatePreview(); } catch { toast('Image illisible', 'err'); }
        } }, '📷 Choisir une photo ou une image'));
    } else {
      const ti = h('input', { type: 'text', maxlength: '4', value: draft.icon.value || '', placeholder: 'ex. OBS' });
      ti.addEventListener('input', () => { draft.icon = { type: 'text', value: ti.value }; updatePreview(); });
      content = h('label', { class: 'field' }, '1 à 4 caractères', ti);
    }
    const custom = h('input', { type: 'color', value: draft.color });
    custom.addEventListener('input', () => { draft.color = custom.value; updatePreview(); });
    looksBox.replaceChildren(
      seg(modes, cur, v => {
        if (v === 'auto') draft.icon = { type: 'auto' };
        else if (v === 'icon') draft.icon = { type: 'icon', value: pictoFor(draft.action) };
        else if (v === 'emoji') draft.icon = { type: 'emoji', value: '⭐' };
        else if (v === 'text') draft.icon = { type: 'text', value: (draft.label || 'A').slice(0, 2) };
        else draft.icon = { type: 'image', value: draft.icon.type === 'image' ? draft.icon.value : '' };
        renderLooks(); refreshLogo();
      }),
      content,
      h('div', null, h('div', { class: 'muted small', style: { marginBottom: '6px' } }, 'Couleur'),
        h('div', { class: 'swatches' }, COLORS.map(c => h('button', { type: 'button', class: 'swatch' + (c === draft.color ? ' sel' : ''), style: { background: c, '--c': c }, 'aria-label': c, onclick: () => { draft.color = c; renderLooks(); updatePreview(); } })), custom)));
  }

  function render() {
    if (step === 'type') {
      m.setTitle(existing ? 'Changer l’action' : 'Nouveau bouton');
      body.replaceChildren(h('h2', { class: 'q' }, 'Que doit faire ce bouton ?'),
        h('div', { class: 'tiles' }, UI_TYPES.filter(([t]) => !(t === 'folder' && board.kind === 'folder')).map(([t, picto, label, color]) =>
          h('button', { type: 'button', class: 'tile', style: { '--c': color }, onclick: () => {
            if (uiTypeOf(draft.action) !== t) { draft.action = actionForUiType(t); labelAuto = true; draft.label = ''; labelIn.value = ''; draft.color = color; }
            step = 'config'; render(); refreshLogo();
            if (t === 'app' || t === 'game' || t === 'close') openAppPicker({ category: t === 'game' ? 'Jeux' : null, title: t === 'close' ? 'Quelle application fermer ?' : t === 'game' ? 'Choisir un jeu' : 'Choisir une application' }, (app) => { setAction({ ...draft.action, appId: app.id, appName: app.name }, true); applyApp(app); });
          } }, h('span', { class: 'tpicto' }, svgIcon(picto)), h('span', null, label)))));
      footer.classList.add('hidden');
      return;
    }
    footer.classList.remove('hidden');
    m.setTitle(existing ? 'Modifier le bouton' : 'Nouveau bouton');
    const [t, picto, label] = UI_TYPES.find(x => x[0] === uiTypeOf(draft.action)) || ['none', 'square', 'Aucune action'];
    body.replaceChildren(
      preview,
      h('div', { class: 'type-chip' }, h('span', { class: 'tpicto' }, svgIcon(picto)), h('strong', null, label),
        h('button', { type: 'button', class: 'btn sm', onclick: () => { step = 'type'; render(); } }, 'Changer')),
      fieldsBox,
      h('label', { class: 'field' }, 'Nom affiché sur le bouton', labelIn),
      h('details', { class: 'looks' }, h('summary', null, '🎨 Logo et couleur (facultatif)'), looksBox));
    renderFields(); renderLooks(); updatePreview();
    void t;
  }

  labelIn.addEventListener('input', () => { draft.label = labelIn.value; labelAuto = false; updatePreview(); });
  testBtn.addEventListener('click', async () => {
    const err = validateAction(draft.action);
    if (err) { toast(err, 'err'); return; }
    testBtn.disabled = true;
    const r = await Conn.request({ t: 'test_action', action: draft.action }, 30000);
    testBtn.disabled = false;
    toast(r.ok ? (r.message || 'OK') : (r.message || 'Échec'), r.ok ? 'ok' : 'err', 3500);
  });
  saveBtn.addEventListener('click', async () => {
    const err = validateAction(draft.action);
    if (err) { toast(err, 'err', 3500); return; }
    if (draft.icon.type === 'image' && !draft.icon.value) draft.icon = { type: 'auto' };
    const cfg = clone(App.config);
    const cp = cfg.profiles.find(x => x.id === p.id);
    const b = cp.boards[boardId];
    while (b.buttons.length < slotCount(cp)) b.buttons.push(null);
    if (draft.action.type === 'folder' && !cp.boards[draft.action.boardId]) {
      const fid = uid();
      cp.boards[fid] = { id: fid, name: (draft.label || 'Groupe').slice(0, 30), kind: 'folder', category: b.category, buttons: Array(slotCount(cp)).fill(null) };
      draft.action = { type: 'folder', boardId: fid };
    }
    const out = clone(draft);
    delete out._preview;
    out.label = (out.label || autoLabel(out.action) || '').trim();
    b.buttons[idx] = out;
    if (await commit(cfg)) { if (draft._preview) App.icons[out.id] = draft._preview; m.close(); toast('Bouton enregistré', 'ok', 1500); }
  });
  const del = async () => {
    if (!await confirmBox(`Supprimer le bouton « ${draft.label || 'sans nom'} » ?`, 'Supprimer')) return;
    const cfg = clone(App.config);
    const cp = cfg.profiles.find(x => x.id === p.id);
    cp.boards[boardId].buttons[idx] = null;
    if (existing.action.type === 'folder' && cp.boards[existing.action.boardId] && cp.boards[existing.action.boardId].kind === 'folder') delete cp.boards[existing.action.boardId];
    if (await commit(cfg)) m.close();
  };
  const footer = h('div', { class: 'row', style: { width: '100%' } },
    testBtn,
    existing ? h('button', { class: 'btn', onclick: () => { App.deck.moveFrom = { boardId, index: idx }; App.deck.edit = true; m.close(); renderDeck(); } }, '↔ Déplacer') : null,
    existing ? h('button', { class: 'btn danger', onclick: del }, 'Supprimer') : null,
    h('div', { class: 'spacer' }), saveBtn);
  const m = modal(existing ? 'Modifier le bouton' : 'Nouveau bouton', body, footer, { full: true });
  m.on('apps', () => { if (step === 'config') { renderFields(); refreshLogo(); } });
  m.on('places', () => { if (step === 'config') renderFields(); });
  m.on('conn', updatePreview);
  if (App.source === 'companion' && Conn.authed && !App.apps) Conn.send({ t: 'apps_get' });
  render();
  refreshLogo();
}

function imageToDataUrl(file) {
  return new Promise((resolve, reject) => {
    const img = new Image();
    const url = URL.createObjectURL(file);
    img.onload = () => {
      const S = 160, c = document.createElement('canvas');
      c.width = S; c.height = S;
      const ctx = c.getContext('2d');
      const r = Math.max(S / img.width, S / img.height);
      const w = img.width * r, hh = img.height * r;
      ctx.drawImage(img, (S - w) / 2, (S - hh) / 2, w, hh);
      URL.revokeObjectURL(url);
      resolve(c.toDataURL('image/jpeg', 0.85));
    };
    img.onerror = () => { URL.revokeObjectURL(url); reject(new Error('image')); };
    img.src = url;
  });
}

/* ---------------- Pages, dossiers et grille ---------------- */
function openPages() {
  const body = h('div', { style: { display: 'grid', gap: '16px' } });
  const mut = async (fn) => { const cfg = clone(App.config); const cp = cfg.profiles.find(x => x.id === App.profileId); if (fn(cp, cfg) === false) return; await commit(cfg); };
  const render = () => {
    const p = curProfile();
    if (!p) return;
    const num = (val, min, max, onChange) => { const s = h('select', null, Array.from({ length: max - min + 1 }, (_, i) => h('option', { value: min + i, selected: val === min + i }, String(min + i)))); s.addEventListener('change', () => onChange(+s.value)); return s; };
    const setGrid = (cols, rows) => mut(cp => { cp.cols = cols; cp.rows = rows; for (const b of Object.values(cp.boards)) while (b.buttons.length < cols * rows) b.buttons.push(null); });
    const pageRow = (id, i) => {
      const b = p.boards[id];
      const name = h('input', { type: 'text', value: b.name, maxlength: '30' });
      name.addEventListener('change', () => mut(cp => { cp.boards[id].name = name.value.trim() || 'Page'; }));
      const cat = h('select', null, CATEGORIES.map(c => h('option', { value: c, selected: b.category === c }, (CAT_EMOJI[c] || '') + ' ' + c)));
      cat.addEventListener('change', () => mut(cp => { cp.boards[id].category = cat.value; }));
      return h('div', { class: 'step-card' },
        h('div', { class: 'row' }, h('strong', null, `Page ${i + 1}`), h('div', { class: 'row' },
          h('button', { class: 'btn sm', disabled: i === 0, onclick: () => mut(cp => { [cp.pages[i - 1], cp.pages[i]] = [cp.pages[i], cp.pages[i - 1]]; }) }, '↑'),
          h('button', { class: 'btn sm', disabled: i === p.pages.length - 1, onclick: () => mut(cp => { [cp.pages[i + 1], cp.pages[i]] = [cp.pages[i], cp.pages[i + 1]]; }) }, '↓'),
          h('button', { class: 'btn sm danger', disabled: p.pages.length <= 1, onclick: async () => { if (await confirmBox(`Supprimer la page « ${b.name} » et ses boutons ?`, 'Supprimer')) mut(cp => { cp.pages.splice(i, 1); delete cp.boards[id]; }); } }, '✕'))),
        h('div', { class: 'grid2', style: { gap: '10px' } }, h('label', { class: 'field' }, 'Nom', name), h('label', { class: 'field' }, 'Catégorie', cat)));
    };
    const folders = Object.values(p.boards).filter(b => b.kind === 'folder');
    body.replaceChildren(
      h('div', null, h('h3', null, 'Grille'), h('div', { class: 'row' },
        h('label', { class: 'field' }, 'Colonnes', num(p.cols, 2, 8, v => setGrid(v, p.rows))),
        h('label', { class: 'field' }, 'Lignes', num(p.rows, 2, 8, v => setGrid(p.cols, v))),
        h('span', { class: 'muted small' }, `${p.cols * p.rows} boutons par page · la grille pivote automatiquement en portrait`))),
      h('div', { style: { display: 'grid', gap: '10px' } }, h('h3', null, 'Pages'), p.pages.map(pageRow),
        h('button', { class: 'btn', disabled: Object.keys(p.boards).length >= 120, onclick: () => mut(cp => { const id = uid(); cp.boards[id] = { id, name: 'Page ' + (cp.pages.length + 1), kind: 'page', category: 'Général', buttons: Array(cp.cols * cp.rows).fill(null) }; cp.pages.push(id); }) }, '＋ Ajouter une page')),
      h('div', { style: { display: 'grid', gap: '8px' } }, h('h3', null, 'Dossiers'),
        folders.length ? folders.map(f => {
          const name = h('input', { type: 'text', value: f.name, maxlength: '30' });
          name.addEventListener('change', () => mut(cp => { cp.boards[f.id].name = name.value.trim() || 'Dossier'; }));
          return h('div', { class: 'list-item' }, h('span', null, '📁'), h('div', { class: 'grow' }, name),
            h('button', { class: 'btn sm', onclick: () => { App.deck.stack = [f.id]; m.close(); renderDeck(); } }, 'Ouvrir'));
        }) : h('p', { class: 'muted small', style: { margin: 0 } }, 'Pour créer un dossier : ajoute un bouton et choisis l’action « Dossier ».')));
  };
  const m = modal('Pages, dossiers et grille', body, null, { full: true });
  m.on('config', render);
  render();
}

/* ---------------- Profils, export / import ---------------- */
function exportConfig() {
  const d = new Date().toISOString().slice(0, 10);
  downloadJSON({ format: 'nexus-deck-config', version: 1, exportedAt: new Date().toISOString(), config: App.config }, `nexus-deck-config-${d}.json`);
}
async function importConfig() {
  const f = await pickFile('application/json,.json');
  if (!f) return;
  let data;
  try { data = JSON.parse(await f.text()); } catch { toast('Fichier illisible (JSON invalide)', 'err'); return; }
  const cfg = data && data.config ? data.config : data;
  if (!cfg || !Array.isArray(cfg.profiles) || !cfg.profiles.length) { toast('Ce fichier n’est pas une configuration NEXUS DECK', 'err'); return; }
  const replace = await confirmBox(`Ce fichier contient ${cfg.profiles.length} profil(s). Remplacer toute ta configuration actuelle ? (Annuler = les ajouter à tes profils existants)`, 'Tout remplacer');
  const next = replace ? { format: 'nexus-deck-config', version: 1, profiles: [] } : clone(App.config);
  for (const pr of clone(cfg.profiles)) {
    pr.id = uid();
    if (!replace && next.profiles.some(x => x.name === pr.name)) pr.name = (pr.name + ' (importé)').slice(0, 30);
    next.profiles.push(pr);
  }
  if (next.profiles.length > 20) { toast('20 profils maximum', 'err'); return; }
  if (await commit(next)) { App.profileId = next.profiles[replace ? 0 : next.profiles.length - 1].id; LS.set('profileId', App.profileId); App.deck.stack = []; App.deck.pageId = null; Bus.emit('config'); toast('Configuration importée', 'ok'); }
}

function openProfiles() {
  const body = h('div', { style: { display: 'grid', gap: '16px' } });
  const mut = async (fn) => { const cfg = clone(App.config); if (fn(cfg) === false) return; await commit(cfg); };
  const select = (id) => { App.profileId = id; LS.set('profileId', id); App.deck = { pageId: null, stack: [], edit: App.deck.edit, moveFrom: null }; Bus.emit('config'); };
  const render = () => {
    const ps = App.config ? App.config.profiles : [];
    body.replaceChildren(
      h('div', { class: 'list' }, ps.map(pr => {
        const name = h('input', { type: 'text', value: pr.name, maxlength: '30' });
        name.addEventListener('change', () => mut(cfg => { cfg.profiles.find(x => x.id === pr.id).name = name.value.trim() || 'Profil'; }));
        return h('div', { class: 'list-item', style: pr.id === App.profileId ? { borderColor: 'var(--accent)' } : null },
          h('button', { class: 'iconbtn' + (pr.id === App.profileId ? ' on' : ''), 'aria-label': 'Utiliser ce profil', onclick: () => select(pr.id) }, pr.id === App.profileId ? '●' : '○'),
          h('div', { class: 'grow' }, name, h('div', { class: 'sub', style: { marginTop: '4px' } }, `${pr.pages.length} page(s) · grille ${pr.cols}×${pr.rows}`)),
          h('button', { class: 'btn sm', title: 'Dupliquer', disabled: ps.length >= 20, onclick: () => mut(cfg => { const c = clone(pr); c.id = uid(); c.name = (pr.name + ' (copie)').slice(0, 30); for (const b of Object.values(c.boards)) for (const k of b.buttons) if (k) k.id = uid(); cfg.profiles.push(c); }) }, '⧉'),
          h('button', { class: 'btn sm danger', disabled: ps.length <= 1, onclick: async () => { if (await confirmBox(`Supprimer le profil « ${pr.name} » ?`, 'Supprimer')) mut(cfg => { cfg.profiles = cfg.profiles.filter(x => x.id !== pr.id); }); } }, '✕'));
      })),
      h('div', { class: 'row' },
        h('button', { class: 'btn', disabled: ps.length >= 20, onclick: () => mut(cfg => { const id = uid(), pid = uid(); cfg.profiles.push({ id, name: 'Profil ' + (cfg.profiles.length + 1), cols: 5, rows: 3, pages: [pid], boards: { [pid]: { id: pid, name: 'Accueil', kind: 'page', category: 'Général', buttons: Array(15).fill(null) } } }); }) }, '＋ Profil vide'),
        h('button', { class: 'btn', disabled: ps.length >= 20, onclick: () => mut(cfg => { const d = defaultConfig().profiles[0]; d.name = 'Profil ' + (cfg.profiles.length + 1); cfg.profiles.push(d); }) }, '＋ Profil modèle')),
      h('div', null, h('h3', null, 'Sauvegarde'), h('div', { class: 'row' },
        h('button', { class: 'btn', onclick: exportConfig }, '⬇ Exporter (.json)'),
        h('button', { class: 'btn', onclick: importConfig }, '⬆ Importer')),
        h('p', { class: 'muted small' }, App.source === 'web'
          ? 'Mode Web : la configuration est enregistrée dans ce navigateur. Exporte-la pour la transférer dans le compagnon Windows.'
          : 'La configuration est enregistrée sur le PC et partagée entre le téléphone et le panneau PC.')));
  };
  const m = modal('Profils', body, null, { full: true });
  m.on('config', render);
  render();
}

/* ================================================================== */
/* PC                                                                  */
/* ================================================================== */
function startPc() {
  App.mode = 'pc'; LS.set('mode', 'pc');
  location.hash = 'pc';
  showPcChoose();
}

function showPcChoose() {
  beginScreen();
  Conn.close();
  const active = App.env.companion && App.env.local;
  const remote = App.env.companion && !App.env.local;
  const yes = h('span', { class: 'badge ok' }, '✓'), no = h('span', { class: 'badge' }, '—');
  setScreen('pc-choose', h('div', { class: 'screen' }, h('div', { class: 'wrap' },
    brand(showHome),
    h('h1', null, 'NEXUS DECK sur PC'),
    h('p', { class: 'lead' }, 'Le PC reçoit les commandes du téléphone et les exécute. Choisis comment l’utiliser.'),
    remote ? h('div', { class: 'note warn', style: { marginBottom: '16px' } }, 'Tu consultes la page du compagnon depuis un autre appareil. Le mode PC s’utilise sur le PC lui-même, à l’adresse http://localhost:8765.') : null,
    h('div', { class: 'grid2' },
      h('div', { class: 'card choice' },
        active ? h('span', { class: 'badge ok' }, '● Installé et actif') : null,
        h('div', { class: 'big-ico' }, '⚡'), h('strong', null, 'Installer NEXUS DECK sur Windows'),
        h('span', null, 'Programme compagnon léger : détecte tes applications, lance les logiciels, raccourcis, volume et médias, fonctionne en arrière-plan et peut démarrer avec Windows.'),
        active
          ? h('button', { class: 'btn primary', onclick: showPcPanel }, 'Ouvrir le panneau du compagnon')
          : h('div', { style: { display: 'grid', gap: '8px' } },
            h('a', { class: 'btn primary', href: 'downloads/NexusDeck-Setup.exe', download: '' }, '⬇ Télécharger pour Windows'),
            h('span', { class: 'small' }, 'Déjà installé ? Ouvre ', h('a', { href: 'http://localhost:8765/#pc' }, 'http://localhost:8765'), ' sur ce PC.'))),
      h('div', { class: 'card choice' },
        h('div', { class: 'big-ico' }, '🌐'), h('strong', null, 'Utiliser NEXUS DECK sur le Web'),
        h('span', null, 'Sans installation : prépare tes profils, pages et boutons dans le navigateur, puis exporte-les. Ne peut pas piloter Windows (voir comparaison).'),
        h('button', { class: 'btn', onclick: showPcWeb }, 'Continuer sur le Web'))),
    h('div', { class: 'card', style: { marginTop: '16px' } },
      h('h2', null, 'Comparaison des deux modes'),
      h('table', { class: 'compare' },
        h('tr', null, h('th', null, ''), h('th', null, 'Windows (.exe)'), h('th', null, 'Web')),
        [['Connexion du téléphone avec code', yes, no], ['Détection des applications installées', yes, no], ['Icônes réelles des applications', yes, no],
          ['Lancer logiciels, jeux, Chrome, URL', yes, no], ['Raccourcis clavier, volume, médias, macros', yes, no], ['Fonctionne en arrière-plan', yes, no],
          ['Démarrage automatique (option)', yes, no], ['Créer et modifier boutons, pages, profils', yes, yes], ['Export / import de la configuration', yes, yes]]
          .map(([l, a, b]) => h('tr', null, h('td', null, l), h('td', null, a.cloneNode(true)), h('td', null, b.cloneNode(true))))),
      h('p', { class: 'muted small' }, 'Pourquoi ? Pour ta sécurité, un navigateur interdit à un site web de lire la liste des logiciels, d’extraire leurs icônes, de lancer des programmes ou d’ouvrir un serveur local pour recevoir le téléphone. Seul le compagnon Windows peut le faire. Ta configuration Web s’importe dans le compagnon sans rien perdre.')))));
}

/* ---------------- Mode Web (sans installation) ---------------- */
function showPcWeb() {
  beginScreen();
  App.mode = 'web';
  App.source = 'web';
  Conn.close();
  App.apps = null;
  App.config = LS.get('webConfig') || defaultConfig();
  LS.set('webConfig', App.config);
  App.deck = { pageId: null, stack: [], edit: true, moveFrom: null };
  location.hash = 'web';
  const deckBox = h('div', { class: 'pc-deck' });
  const canSend = App.env.companion && App.env.local;
  setScreen('pc-web', h('div', { class: 'screen' }, h('div', { class: 'wrap', style: { display: 'grid', gap: '16px' } },
    brand(() => { App.source = 'companion'; App.config = null; showPcChoose(); }),
    h('h1', { style: { margin: '8px 0 0' } }, 'NEXUS DECK — mode Web'),
    h('div', { class: 'note warn' },
      h('strong', null, 'Limites du mode Web. '),
      'Un site web seul ne peut pas détecter les logiciels installés, lire leurs icônes, lancer des programmes, envoyer des raccourcis clavier ni régler le volume de Windows. Il ne peut pas non plus recevoir la connexion du téléphone : un navigateur ne peut pas ouvrir de serveur local. ',
      h('strong', null, 'Pour piloter ton PC depuis l’iPhone, installe le compagnon Windows.')),
    h('div', { class: 'grid2' },
      h('div', { class: 'card' }, h('h3', null, 'Connexion du téléphone'),
        h('div', { class: 'row' }, h('span', { class: 'dot' }), 'Non disponible en mode Web'),
        h('p', { class: 'muted small' }, 'Aucun code n’est affiché ici : il ne pourrait pas être vérifié sans le compagnon.'),
        h('button', { class: 'btn sm', onclick: showPcChoose }, 'Installer le compagnon')),
      h('div', { class: 'card' }, h('h3', null, 'Ce que tu peux faire ici'),
        h('p', { class: 'muted small', style: { marginTop: 0 } }, 'Préparer profils, pages, dossiers et boutons. Tout est enregistré dans ce navigateur. Exporte ensuite le fichier et importe-le dans le compagnon.'),
        h('div', { class: 'row' }, h('button', { class: 'btn sm', onclick: exportConfig }, '⬇ Exporter'), h('button', { class: 'btn sm', onclick: importConfig }, '⬆ Importer'),
          canSend ? h('button', { class: 'btn sm primary', onclick: sendWebConfigToCompanion }, '➜ Envoyer au compagnon') : null))),
    deckBox)));
  mountDeck(deckBox, true);
}

async function sendWebConfigToCompanion() {
  const web = App.config;
  if (!await confirmBox('Ajouter les profils préparés en mode Web à la configuration du compagnon ?', 'Ajouter', false)) return;
  App.source = 'companion';
  App.config = null;
  Conn.connect('pc');
  const off = Bus.on('welcome', async () => {
    off();
    const next = clone(App.config);
    for (const pr of clone(web.profiles)) { pr.id = uid(); pr.name = (pr.name + ' (Web)').slice(0, 30); next.profiles.push(pr); }
    if (next.profiles.length > 20) { toast('20 profils maximum', 'err'); showPcPanel(); return; }
    if (await commit(next)) toast('Profils ajoutés au compagnon', 'ok');
    showPcPanel('buttons');
  });
}

/* ---------------- Panneau du compagnon ---------------- */
let pcTab = 'connect';
function showPcPanel(tab) {
  if (!(App.env.companion && App.env.local)) { showPcChoose(); return; }
  beginScreen();
  App.mode = 'pc'; App.source = 'companion';
  if (typeof tab === 'string') pcTab = tab;
  location.hash = 'pc';
  if (Conn.role !== 'pc' || Conn.manual) { App.config = null; Conn.connect('pc'); }
  const content = h('div', { style: { display: 'grid', gap: '16px' } });
  const tabs = h('div', { class: 'tabs' });
  const dot = h('span', { class: 'dot wait' });
  const stateTxt = h('span', { class: 'small' }, 'Connexion au compagnon…');
  const renderTabs = () => tabs.replaceChildren(...[['connect', '🔗 Connexion'], ['buttons', '🎛️ Mes boutons'], ['apps', '🗂️ Mes applications'], ['settings', '⚙️ Paramètres']]
    .map(([id, l]) => h('button', { class: pcTab === id ? 'active' : '', onclick: () => { pcTab = id; renderTabs(); renderTab(); } }, l)));
  const updateHead = () => {
    const ok = Conn.authed;
    const n = App.status.phones != null ? App.status.phones : (App.devices || []).filter(d => d.online).length;
    dot.className = 'dot ' + (ok ? (n ? 'on' : 'wait') : Conn.state === 'connecting' ? 'wait' : '');
    stateTxt.textContent = !ok ? (Conn.state === 'connecting' ? 'Connexion au compagnon…' : 'Compagnon injoignable') : n ? `${n} téléphone${n > 1 ? 's' : ''} connecté${n > 1 ? 's' : ''}` : 'En attente d’un téléphone';
  };
  let tabCleanup = [];
  const renderTab = () => {
    tabCleanup.forEach(f => f()); tabCleanup = [];
    App.deckRoot = null;
    if (!Conn.authed || !App.config) { content.replaceChildren(h('div', { class: 'card muted' }, Conn.state === 'connecting' ? 'Connexion au compagnon…' : 'Le compagnon ne répond pas. Vérifie qu’il est lancé (icône dans la zone de notification).')); return; }
    if (pcTab === 'connect') tabCleanup = pcTabConnect(content);
    else if (pcTab === 'buttons') {
      const box = h('div', { class: 'pc-deck' });
      content.replaceChildren(h('p', { class: 'muted small', style: { margin: 0 } }, 'Les modifications faites ici apparaissent instantanément sur le téléphone (et inversement). Touche ✏️ pour passer en mode édition ; en dehors du mode édition, les boutons s’exécutent sur ce PC.'), box);
      App.deck.moveFrom = null;
      mountDeck(box, true, tabCleanup);
    } else if (pcTab === 'apps') tabCleanup = pcTabApps(content);
    else tabCleanup = pcTabSettings(content);
  };
  setScreen('pc-panel', h('div', { class: 'screen' }, h('div', { class: 'wrap' },
    h('div', { class: 'pc-top' }, brand(showPcChoose), h('div', { class: 'spacer' }), h('div', { class: 'row' }, dot, stateTxt)),
    tabs, h('div', { style: { height: '16px' } }), content)));
  onScreen('conn', () => { updateHead(); if (!Conn.authed) renderTab(); });
  onScreen('welcome', () => { updateHead(); renderTab(); });
  onScreen('status', updateHead);
  onScreen('devices', updateHead);
  screenCleanup.push(() => tabCleanup.forEach(f => f()));
  renderTabs(); updateHead(); renderTab();
}

function pcTabConnect(content) {
  const codeEl = h('div', { class: 'code-display' }, '— — —');
  const bar = h('i', { style: { width: '100%' } });
  const left = h('div', { class: 'muted small' });
  const devBox = h('div', { class: 'list' });
  const fmt = (c) => c ? c.slice(0, 3) + ' ' + c.slice(3) : '— — —';
  const tick = () => {
    if (!App.code) return;
    codeEl.textContent = fmt(App.code.code);
    const now = (Date.now() + App.codeOffset) / 1000;
    const rest = Math.max(0, App.code.expiresAt - now);
    bar.style.width = Math.min(100, rest / 6) + '%';
    left.textContent = `Expire dans ${Math.floor(rest / 60)} min ${String(Math.floor(rest % 60)).padStart(2, '0')} s · usage unique`;
  };
  const renderDevices = () => {
    const devs = App.devices || [];
    devBox.replaceChildren(...(devs.length ? devs.map(d => h('div', { class: 'list-item' },
      h('span', { class: 'dot' + (d.online ? ' on' : '') }),
      h('div', { class: 'grow' }, h('div', { class: 'title' }, '📱 ' + d.name), h('div', { class: 'sub' }, (d.online ? 'Connecté' : 'Hors ligne · vu ' + timeAgo(d.last_seen)) + ' · ' + (d.last_ip || ''))),
      h('button', { class: 'btn sm danger', onclick: async () => { if (await confirmBox(`Retirer « ${d.name} » ? Il devra saisir un nouveau code pour se reconnecter.`, 'Retirer')) { const r = await Conn.request({ t: 'device_revoke', id: d.id }); toast(r.message, r.ok ? 'ok' : 'err'); } } }, 'Déconnecter')))
      : [h('div', { class: 'muted small' }, 'Aucun appareil autorisé pour le moment.')]));
  };
  const ips = (App.pc && App.pc.ips) || [];
  const port = App.pc ? App.pc.port : 8765, hp = App.pc && App.pc.httpsPort;
  content.replaceChildren(
    h('div', { class: 'grid2' },
      h('div', { class: 'card', style: { display: 'grid', gap: '12px' } }, h('h3', null, 'Code d’appairage'), codeEl, h('div', { class: 'progress' }, bar), left,
        h('div', { class: 'row' }, h('button', { class: 'btn', onclick: async () => { const r = await Conn.request({ t: 'new_code' }); if (!r.ok) toast(r.message, 'err'); } }, '⟳ Générer un nouveau code'))),
      h('div', { class: 'card', style: { display: 'grid', gap: '10px', alignContent: 'start' } }, h('h3', null, 'Comment connecter l’iPhone'),
        h('ol', { class: 'steps' },
          h('li', null, 'Connecte l’iPhone au même Wi-Fi que ce PC.'),
          h('li', null, 'Scanne le QR code ci-dessous avec l’appareil photo, ou tape l’adresse dans Safari.'),
          h('li', null, 'Choisis « Je suis sur mon téléphone » puis saisis le code ci-contre.')),
        h('p', { class: 'muted small', style: { margin: 0 } }, 'Le PC (' + (App.pc ? App.pc.hostname : '') + ') vérifie le code. Ensuite l’iPhone se reconnecte automatiquement.'))),
    h('div', { class: 'card' }, h('h3', null, 'Adresse à ouvrir sur l’iPhone'),
      ips.length ? h('div', { class: 'grid2' }, ips.map(ip => h('div', { class: 'row', style: { alignItems: 'flex-start' } },
        h('div', { class: 'qr' }, h('img', { src: `/api/qr.svg?ip=${encodeURIComponent(ip)}`, alt: 'QR code', onerror: (e) => { e.target.parentNode.style.display = 'none'; } })),
        h('div', { style: { display: 'grid', gap: '8px', minWidth: 0 } },
          h('div', { class: 'url-pill' }, `http://${ip}:${port}`),
          hp ? h('div', { class: 'small muted' }, 'Pour « Garder l’écran allumé » :', h('div', { class: 'url-pill', style: { marginTop: '6px' } }, `https://${ip}:${hp}`)) : null))))
        : h('div', { class: 'note err' }, 'Aucun réseau détecté. Connecte ce PC au Wi-Fi ou au routeur, puis redémarre NEXUS DECK.'),
      h('div', { class: 'note warn', style: { marginTop: '14px' } }, 'Si l’iPhone n’arrive pas à ouvrir l’adresse : dans Windows, le réseau Wi-Fi doit être de type « Privé », et le pare-feu doit autoriser NEXUS DECK (l’installateur ajoute la règle).')),
    h('div', { class: 'card', style: { display: 'grid', gap: '10px' } }, h('div', { class: 'row' }, h('h3', { style: { margin: 0 } }, 'Appareils autorisés'), h('div', { class: 'spacer' }),
      h('button', { class: 'btn sm danger', onclick: async () => { if (await confirmBox('Retirer tous les appareils ? Chacun devra saisir un nouveau code.', 'Tout retirer')) { const r = await Conn.request({ t: 'revoke_all' }); toast(r.message, r.ok ? 'ok' : 'err'); } } }, 'Tout déconnecter')), devBox));
  tick(); renderDevices();
  const iv = setInterval(tick, 1000);
  return [() => clearInterval(iv), Bus.on('code', tick), Bus.on('devices', renderDevices)];
}

function pcTabApps(content) {
  const search = h('input', { type: 'search', placeholder: '🔎 Rechercher une application…', class: 'big-input' });
  const chips = h('div', { class: 'chips' });
  const list = h('div', { class: 'list' });
  const info = h('div', { class: 'muted small' });
  const sourcesBox = h('div', { class: 'chips wrap' });
  const skippedBox = h('div');
  const refresh = h('button', { class: 'btn', onclick: () => { Conn.request({ t: 'apps_refresh' }); App.appsScanning = true; render(); } }, '⟳ Actualiser');
  const addBtn = h('button', { class: 'btn primary', onclick: async () => {
    addBtn.disabled = true; addBtn.textContent = 'Fenêtre ouverte sur le PC…';
    const r = await Conn.request({ t: 'app_browse' }, 600000);
    addBtn.disabled = false; addBtn.textContent = '＋ Ajouter une application';
    if (r.error !== 'cancelled') toast(r.message, r.ok ? 'ok' : 'err', 4000);
  } }, '＋ Ajouter une application');
  let cat = 'Toutes';
  const addButton = async (a) => {
    const cfg = clone(App.config);
    const cp = cfg.profiles.find(x => x.id === App.profileId) || cfg.profiles[0];
    const b = cp.boards[cp.pages.includes(App.deck.pageId) ? App.deck.pageId : cp.pages[0]];
    while (b.buttons.length < cp.cols * cp.rows) b.buttons.push(null);
    const i = b.buttons.slice(0, cp.cols * cp.rows).findIndex(x => !x);
    if (i < 0) { toast(`La page « ${b.name} » est pleine : ajoute une page ou libère une case`, 'err', 4000); return; }
    b.buttons[i] = { id: uid(), label: a.name.slice(0, 40), icon: { type: 'auto' }, color: APP_CAT_COLOR[a.category] || '#00e5ff', action: { type: 'app', appId: a.id, appName: a.name, ...(a.category === 'Jeux' ? { preset: 'game' } : {}) } };
    if (await commit(cfg)) toast(`« ${a.name} » ajouté sur la page « ${b.name} »`, 'ok');
  };
  const render = () => {
    refresh.disabled = App.appsScanning;
    refresh.textContent = App.appsScanning ? 'Recherche en cours…' : '⟳ Actualiser';
    if (!App.apps) { list.replaceChildren(h('div', { class: 'muted' }, 'Chargement…')); return; }
    const cats = ['Toutes', 'Récentes', 'Ajoutées par moi', 'Indisponibles', ...[...new Set(App.apps.map(a => a.category))].sort()];
    chips.replaceChildren(...cats.map(c => h('button', { class: 'chip' + (c === cat ? ' active' : ''), onclick: () => { cat = c; render(); } }, c)));
    sourcesBox.replaceChildren(...Object.entries(App.sources || {}).sort((x, y) => y[1] - x[1]).map(([k, v]) => h('span', { class: 'badge' }, `${k} : ${v}`)));
    const q = search.value.trim().toLowerCase();
    const items = App.apps.filter(a => (cat === 'Toutes' || (cat === 'Récentes' ? a.isNew : cat === 'Ajoutées par moi' ? a.manual : cat === 'Indisponibles' ? !a.available : a.category === cat)) && (!q || a.name.toLowerCase().includes(q) || (a.path || '').toLowerCase().includes(q)));
    const unav = App.apps.filter(a => !a.available).length;
    info.textContent = `${App.apps.length} applications trouvées sur ce PC · dernière recherche ${timeAgo(App.appsMeta.scannedAt)}` + (unav ? ` · ${unav} indisponible(s)` : '');
    const sk = (App.skipped || []);
    skippedBox.replaceChildren(sk.length ? h('details', { class: 'looks' }, h('summary', null, `Éléments ignorés (${sk.length}) — une appli manque ? regarde ici`),
      h('div', { class: 'list', style: { marginTop: '10px' } }, sk.map(s => h('div', { class: 'list-item' },
        h('div', { class: 'grow' }, h('div', { class: 'title' }, s.name), h('div', { class: 'sub' }, s.reason), h('div', { class: 'sub mono' }, s.path || '')),
        s.addable && /\.(exe|lnk|url)$/i.test(s.path || '') ? h('button', { class: 'btn sm', onclick: async () => { const r = await Conn.request({ t: 'app_add', path: s.path, name: s.name }); toast(r.message, r.ok ? 'ok' : 'err'); } }, 'Ajouter quand même') : null)))) : null);
    if (!items.length) { list.replaceChildren(h('div', { class: 'muted' }, App.apps.length ? 'Aucun résultat. L’application manque ? Clique sur « Ajouter une application ».' : (App.appsScanning ? 'Recherche des applications…' : 'Aucune application trouvée.'))); return; }
    const out = []; let letter = '';
    for (const a of items) {
      const L = (a.name[0] || '#').toUpperCase();
      if (L !== letter) { letter = L; out.push(h('div', { class: 'letter' }, L)); }
      out.push(h('div', { class: 'list-item' + (a.available ? '' : ' unavail') }, appIcon(a, 46),
        h('div', { class: 'grow' },
          h('div', { class: 'title' }, a.name, ' ', a.isNew ? h('span', { class: 'badge new' }, 'Nouveau') : null, a.available ? null : h('span', { class: 'badge err' }, 'Indisponible')),
          h('div', { class: 'sub' }, `${a.category} · ${a.source}`), h('div', { class: 'sub mono' }, a.path || '')),
        h('button', { class: 'btn sm', disabled: !a.available, onclick: async () => { const r = await Conn.request({ t: 'test_action', action: { type: 'app', appId: a.id, appName: a.name } }, 30000); toast(r.message || (r.ok ? 'OK' : 'Échec'), r.ok ? 'ok' : 'err'); } }, '▶ Lancer'),
        h('button', { class: 'btn sm primary', disabled: !a.available, onclick: () => addButton(a) }, '＋ Bouton'),
        a.manual ? h('button', { class: 'btn sm danger', onclick: async () => { const r = await Conn.request({ t: 'app_remove', id: a.id }); toast(r.message, r.ok ? 'ok' : 'err'); } }, '✕') : null));
    }
    list.replaceChildren(...out);
  };
  search.addEventListener('input', render);
  content.replaceChildren(h('div', { class: 'card', style: { display: 'grid', gap: '12px' } },
    h('div', { class: 'row' }, h('div', { style: { flex: '1', minWidth: '220px' } }, search), addBtn, refresh), chips, info, sourcesBox, skippedBox), list);
  Conn.send({ t: 'apps_get' });
  render();
  return [Bus.on('apps', render)];
}

function pcTabSettings(content) {
  const statBox = h('div', { class: 'list' });
  const auto = App.autostart || { supported: false, enabled: false };
  const tog = h('button', { class: 'toggle' + (auto.enabled ? ' on' : ''), 'aria-label': 'Démarrer avec Windows', disabled: !auto.supported });
  tog.addEventListener('click', async () => {
    const want = !tog.classList.contains('on');
    const r = await Conn.request({ t: 'autostart_set', enabled: want });
    if (r.ok) { tog.classList.toggle('on', !!r.enabled); App.autostart = { supported: true, enabled: !!r.enabled }; }
    toast(r.message, r.ok ? 'ok' : 'err');
  });
  const renderStat = () => {
    const s = App.status || {}, pc = App.pc || {};
    const line = (k, v) => h('div', { class: 'list-item' }, h('div', { class: 'grow' }, h('div', { class: 'sub' }, k), h('div', { class: 'title' }, v)));
    statBox.replaceChildren(line('Nom du PC', pc.hostname || '—'), line('Système', pc.os || '—'), line('Version NEXUS DECK', pc.version || '—'),
      line('Processeur', s.cpu != null ? s.cpu + ' %' : '—'), line('Mémoire', s.mem != null ? s.mem + ' %' : '—'),
      line('Téléphones connectés', String(s.phones != null ? s.phones : 0)), line('Dossier des données', pc.dataDir || '—'),
      line('Ports', `HTTP ${pc.port || '—'} · HTTPS ${pc.httpsPort || 'désactivé'}`));
  };
  // Dossiers et fichiers favoris
  const placesBox = h('div', { class: 'list' });
  const renderPlaces = () => placesBox.replaceChildren(...(App.places.length ? App.places.map(pl => h('div', { class: 'list-item' },
    h('span', { class: 'cpicto' }, svgIcon(pl.kind === 'file' ? 'file' : 'folder-open')),
    h('div', { class: 'grow' }, h('div', { class: 'title' }, pl.name, pl.available === false ? h('span', { class: 'badge err' }, ' introuvable') : null), h('div', { class: 'sub mono' }, pl.path)),
    h('button', { class: 'btn sm danger', onclick: async () => { const r = await Conn.request({ t: 'place_remove', id: pl.id }); toast(r.message, r.ok ? 'ok' : 'err'); } }, '✕')))
    : [h('div', { class: 'muted small' }, 'Aucun pour l’instant. Ils apparaîtront dans l’action « Ouvrir un dossier ou un fichier ».')]));
  const browse = (kind) => async () => { const r = await Conn.request({ t: 'place_browse', kind }, 600000); if (r.error !== 'cancelled') toast(r.message, r.ok ? 'ok' : 'err'); };
  // OBS
  const obs = App.obs || { enabled: false, host: '127.0.0.1', port: 4455, hasPassword: false };
  const host = h('input', { type: 'text', value: obs.host || '127.0.0.1' });
  const port = h('input', { type: 'number', value: obs.port || 4455, min: '1', max: '65535' });
  const pass = h('input', { type: 'password', placeholder: obs.hasPassword ? '•••••• (inchangé)' : 'Mot de passe affiché dans OBS', autocomplete: 'off' });
  const obsState = h('div', { class: 'small' }, obs.enabled ? 'Vérification…' : 'Pas encore relié.');
  const obsSave = h('button', { class: 'btn primary', onclick: async () => {
    obsSave.disabled = true;
    const r = await Conn.request({ t: 'obs_config', enabled: true, host: host.value, port: +port.value, password: pass.value || (obs.hasPassword ? null : '') }, 20000);
    obsSave.disabled = false;
    obsState.textContent = r.ok ? `✅ Relié à OBS : ${r.obs.scenes.length} scène(s), ${r.obs.inputs.length} source(s).` : '⚠ ' + r.message;
    toast(r.message, r.ok ? 'ok' : 'err', 4500);
  } }, 'Relier OBS');
  if (obs.enabled) Conn.request({ t: 'obs_info' }).then(r => { const i = r.obs || {}; obsState.textContent = i.connected ? `✅ Relié à OBS : ${i.scenes.length} scène(s).` : '⚠ ' + (i.error || 'OBS ne répond pas'); });

  content.replaceChildren(h('div', { class: 'grid2' },
    h('div', { class: 'card', style: { display: 'grid', gap: '12px', alignContent: 'start' } }, h('h3', null, 'Démarrage'),
      h('div', { class: 'row' }, h('div', { class: 'grow', style: { flex: 1 } }, h('strong', null, 'Démarrer avec Windows'),
        h('div', { class: 'muted small' }, auto.supported ? 'NEXUS DECK se lance tout seul en arrière-plan quand tu allumes le PC. Désactivable à tout moment.' : 'Disponible uniquement sous Windows.')), tog),
      h('p', { class: 'muted small', style: { margin: 0 } }, 'Arrêter ou quitter : clic droit sur l’icône NEXUS DECK près de l’horloge.')),
    h('div', { class: 'card', style: { display: 'grid', gap: '12px', alignContent: 'start' } }, h('h3', null, 'Dossiers et fichiers'),
      h('div', { class: 'row' }, h('button', { class: 'btn', onclick: browse('folder') }, '📁 Ajouter un dossier…'), h('button', { class: 'btn', onclick: browse('file') }, '📄 Ajouter un fichier…')),
      placesBox),
    h('div', { class: 'card', style: { display: 'grid', gap: '12px', alignContent: 'start' } }, h('h3', null, 'OBS Studio'),
      h('ol', { class: 'steps small' },
        h('li', null, 'Ouvre OBS › menu Outils › Paramètres du serveur WebSocket.'),
        h('li', null, 'Coche « Activer le serveur WebSocket ».'),
        h('li', null, 'Clique « Afficher les infos de connexion » et copie le mot de passe ici.')),
      h('div', { class: 'grid2', style: { gap: '8px' } }, h('label', { class: 'field' }, 'Adresse', host), h('label', { class: 'field' }, 'Port', port)),
      h('label', { class: 'field' }, 'Mot de passe', pass), h('div', { class: 'row' }, obsSave), obsState,
      h('p', { class: 'muted small', style: { margin: 0 } }, 'Le mot de passe reste sur ce PC : il n’est jamais envoyé au téléphone.')),
    h('div', { class: 'card', style: { display: 'grid', gap: '12px', alignContent: 'start' } }, h('h3', null, 'Sauvegarde'),
      h('div', { class: 'row' }, h('button', { class: 'btn', onclick: exportConfig }, '⬇ Exporter'), h('button', { class: 'btn', onclick: importConfig }, '⬆ Importer'), h('button', { class: 'btn', onclick: openProfiles }, '👤 Profils')),
      h('p', { class: 'muted small', style: { margin: 0 } }, 'Une configuration préparée en mode Web s’importe ici sans rien perdre.')),
    h('div', { class: 'card', style: { gridColumn: '1 / -1' } }, h('h3', null, 'État du PC'), statBox)));
  renderStat(); renderPlaces();
  return [Bus.on('status', renderStat), Bus.on('places', renderPlaces)];
}

/* ================================================================== */
/* Démarrage                                                           */
/* ================================================================== */
async function detectCompanion() {
  if (App.env.file) return false;
  try {
    const ctrl = new AbortController();
    const t = setTimeout(() => ctrl.abort(), 2500);
    const r = await fetch('/api/ping', { cache: 'no-store', signal: ctrl.signal });
    clearTimeout(t);
    const j = await r.json();
    return j && j.app === 'nexus-deck';
  } catch { return false; }
}

async function boot() {
  App.env.local = ['localhost', '127.0.0.1', '[::1]', '::1'].includes(location.hostname);
  App.env.companion = await detectCompanion();
  const hash = location.hash.replace('#', '');
  const saved = LS.get('mode');
  if (hash === 'pc') { App.mode = 'pc'; LS.set('mode', 'pc'); if (App.env.companion && App.env.local) showPcPanel(); else showPcChoose(); return; }
  if (hash === 'web') { showPcWeb(); return; }
  if (hash === 'phone' || (!hash && saved === 'phone')) { startPhone(); return; }
  if (!hash && saved === 'pc') { if (App.env.companion && App.env.local) showPcPanel(); else showPcChoose(); return; }
  showHome();
}
window.addEventListener('resize', () => sizeGrid());
document.addEventListener('DOMContentLoaded', boot);
