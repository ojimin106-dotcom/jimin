/* 꽃 편지 잡기 — 30초 두더지 잡기 게임
   규칙: 꽃 편지 +1 (3콤보부터 +2) · 꿀벌 −3 (0점 아래로 안 내려감) · 빈 화분 누르면 콤보 초기화
   10초마다 빨라짐 · 최고 기록은 이 기기에 저장 · 20/30/40점 등급별 가상 쿠폰 */
(function () {
  var GAME_TIME = 30;
  // 10초 구간마다: [다음 등장까지(ms), 머무는 시간(ms), 동시에 나올 수 있는 수]
  var LEVELS = [[820, 1150, 1], [640, 880, 2], [480, 680, 2]];
  var BEE_CHANCE = 0.16;
  var COUPONS = [
    { min: 40, tier: 'GOLD · 40점 이상', text: '편지 + 꽃다발 5,000원 할인', code: 'FP-GOLD-40' },
    { min: 30, tier: 'SILVER · 30점 이상', text: '택배 배송비 무료 (4,000원)', code: 'FP-SILVER-30' },
    { min: 20, tier: 'BRONZE · 20점 이상', text: '꽃말 꽃 1송이 추가 증정', code: 'FP-BRONZE-20' }
  ];
  var BEST_KEY = 'fp-game-best', MUTE_KEY = 'fp-game-mute';

  var $ = function (id) { return document.getElementById(id); };
  var board = $('board'), holes = Array.prototype.slice.call(board.querySelectorAll('.hole'));
  var scoreEl = $('score'), timeEl = $('time'), comboEl = $('combo'), comboBox = $('combo-box');
  var fill = $('time-fill'), soundBtn = $('sound-btn');
  var startScr = $('start-screen'), countScr = $('count-screen'), resultScr = $('result-screen');

  var store = {
    get: function (k) { try { return localStorage.getItem(k); } catch (e) { return null; } },
    set: function (k, v) { try { localStorage.setItem(k, v); } catch (e) {} }
  };

  var state = { running: false, score: 0, combo: 0, endAt: 0, startAt: 0 };
  var timers = [], tick = null;
  var muted = store.get(MUTE_KEY) === '1';
  var best = parseInt(store.get(BEST_KEY), 10) || 0;
  $('best').textContent = best;

  /* ---------- 소리 (파일 없이 브라우저에서 합성) ---------- */
  var ctx = null;
  function audio() {
    try {
      if (!ctx) { var AC = window.AudioContext || window.webkitAudioContext; ctx = AC ? new AC() : null; }
      if (ctx && ctx.state === 'suspended' && ctx.resume) { var r = ctx.resume(); if (r && r.catch) r.catch(function () {}); }
    } catch (e) { ctx = null; }
    return ctx;
  }
  function tone(freq, dur, type, vol, slideTo) {
    if (muted) return;
    try {
      var a = audio(); if (!a) return;
      var o = a.createOscillator(), g = a.createGain(), t = a.currentTime;
      o.type = type || 'sine'; o.frequency.setValueAtTime(freq, t);
      if (slideTo) o.frequency.exponentialRampToValueAtTime(slideTo, t + dur);
      g.gain.setValueAtTime(vol || 0.18, t); g.gain.exponentialRampToValueAtTime(0.001, t + dur);
      o.connect(g); g.connect(a.destination); o.start(t); o.stop(t + dur + 0.02);
    } catch (e) { /* 소리가 안 나도 게임은 계속 */ }
  }
  var sfx = {
    hit: function (c) { tone(c >= 3 ? 880 : 660, 0.12, 'triangle', 0.2, c >= 3 ? 1320 : 990); },
    bee: function () { tone(220, 0.3, 'sawtooth', 0.14, 90); },
    miss: function () { tone(180, 0.07, 'square', 0.05); },
    count: function (n) { tone(n ? 520 : 1040, 0.15, 'sine', 0.18); },
    end: function () { tone(523, 0.15, 'triangle', 0.18); setTimeout(function () { tone(659, 0.15, 'triangle', 0.18); }, 140); setTimeout(function () { tone(784, 0.3, 'triangle', 0.18); }, 280); }
  };
  function paintSound() {
    soundBtn.textContent = muted ? '소리 꺼짐' : '소리 켜짐';
    soundBtn.setAttribute('aria-pressed', muted ? 'true' : 'false');
  }
  soundBtn.addEventListener('click', function () {
    muted = !muted; store.set(MUTE_KEY, muted ? '1' : '0'); paintSound();
    if (!muted) { audio(); tone(660, 0.1, 'triangle', 0.15); }
  });
  paintSound();

  /* ---------- 화면 갱신 ---------- */
  function paint() {
    scoreEl.textContent = state.score;
    comboEl.textContent = state.combo;
    comboBox.classList.toggle('hot', state.combo >= 3);
  }
  function shake(big) {
    var c = big ? 'shake-big' : 'shake';
    board.classList.remove('shake', 'shake-big'); void board.offsetWidth; board.classList.add(c);
    if (big && navigator.vibrate) { try { navigator.vibrate(120); } catch (e) {} }
  }
  function popText(hole, txt, minus) {
    var r = hole.getBoundingClientRect(), b = board.getBoundingClientRect();
    var p = document.createElement('span');
    p.className = 'pop' + (minus ? ' minus' : ''); p.textContent = txt;
    p.style.left = (r.left - b.left + r.width / 2) + 'px';
    p.style.top = (r.top - b.top + r.height * 0.35) + 'px';
    board.appendChild(p); setTimeout(function () { p.remove(); }, 700);
  }

  /* ---------- 등장 ---------- */
  function level() { return LEVELS[Math.min(2, Math.floor((Date.now() - state.startAt) / 10000))]; }
  function later(fn, ms) { var t = setTimeout(fn, ms); timers.push(t); return t; }
  function hide(h) { h.classList.remove('up', 'hit', 'bee'); h.dataset.kind = ''; }

  function spawn() {
    if (!state.running) return;
    var lv = level();
    var upCount = holes.filter(function (h) { return h.classList.contains('up'); }).length;
    var free = holes.filter(function (h) { return !h.classList.contains('up'); });
    if (upCount < lv[2] && free.length) {
      var h = free[Math.floor(Math.random() * free.length)];
      var isBee = Math.random() < BEE_CHANCE;
      h.dataset.kind = isBee ? 'bee' : 'letter';
      h.classList.toggle('bee', isBee);
      h.classList.add('up');
      var id = String(Math.random());
      h.dataset.id = id;
      later(function () { if (h.dataset.id === id && !h.classList.contains('hit')) hide(h); }, lv[1]);
    }
    later(spawn, lv[0] * (0.75 + Math.random() * 0.5));
  }

  function safe(fn) { try { fn(); } catch (e) {} }
  function press(h) {
    if (!state.running) return;
    var kind = h.classList.contains('up') && !h.classList.contains('hit') ? h.dataset.kind : '';
    if (kind === 'letter') {
      state.combo += 1;
      var pts = state.combo >= 3 ? 2 : 1;
      state.score += pts; paint();
      h.classList.add('hit'); later(function () { hide(h); }, 160);
      safe(function () { popText(h, '+' + pts); }); safe(function () { shake(false); }); safe(function () { sfx.hit(state.combo); });
    } else if (kind === 'bee') {
      state.score = Math.max(0, state.score - 3);
      state.combo = 0; paint();
      h.classList.add('hit'); later(function () { hide(h); }, 200);
      safe(function () { popText(h, '−3', true); }); safe(function () { shake(true); }); safe(sfx.bee);
    } else {
      var had = state.combo;
      state.combo = 0; paint();
      if (had) safe(function () { popText(h, '콤보 끝', true); });
      safe(sfx.miss);
    }
  }
  // 휴대폰마다 터치 방식이 달라서 여러 신호를 모두 받고, 한 번 누름은 한 번만 셈
  function bindTap(el, fn) {
    var last = 0;
    function go(ev) {
      var now = Date.now();
      if (ev.cancelable) ev.preventDefault();
      if (now - last < 120) return;
      last = now; fn();
    }
    // 터치 · 마우스 · 펜 모두: 먼저 오는 신호 하나만 점수로 셈
    if (window.PointerEvent) el.addEventListener('pointerdown', function (ev) { if (ev.button > 0) return; go(ev); });
    el.addEventListener('touchstart', go, { passive: false });
    el.addEventListener('mousedown', function (ev) { if (ev.button > 0) return; go(ev); });
    // 위 신호가 막힌 브라우저를 위한 예비 (키보드 Enter도 여기로 옴)
    el.addEventListener('click', function (ev) { ev.preventDefault(); if (Date.now() - last > 450) { last = Date.now(); fn(); } });
  }
  holes.forEach(function (h) { bindTap(h, function () { press(h); }); });

  // 컴퓨터 키보드: 숫자 1~9 = 화분 위치 (휴대폰 숫자 패드 배열과 같게 7 8 9 / 4 5 6 / 1 2 3)
  var KEYPAD = { '7': 0, '8': 1, '9': 2, '4': 3, '5': 4, '6': 5, '1': 6, '2': 7, '3': 8 };
  document.addEventListener('keydown', function (ev) {
    if (!state.running || ev.repeat) return;
    var k = ev.key; if (ev.code && /^Numpad[1-9]$/.test(ev.code)) k = ev.code.slice(-1);
    if (KEYPAD.hasOwnProperty(k)) { ev.preventDefault(); press(holes[KEYPAD[k]]); }
  });

  /* ---------- 진행 ---------- */
  function clearAll() { timers.forEach(clearTimeout); timers = []; clearInterval(tick); holes.forEach(hide); }

  function countdown() {
    audio();
    startScr.hidden = true; resultScr.hidden = true; countScr.hidden = false;
    // 게임판 전체가 화면에 보이도록 (컴퓨터 화면이 낮을 때)
    try {
      var shell = document.querySelector('.game-shell'), r = board.getBoundingClientRect(), s = shell.getBoundingClientRect();
      var hdr = document.querySelector('.site-header'), top = hdr ? hdr.getBoundingClientRect().bottom : 0;
      var room = window.innerHeight - top - 12;
      var want = (r.bottom - s.top <= room) ? s.top - top - 12 : r.top - top - 12; // 점수판까지 보이면 같이, 아니면 게임판 우선
      if (s.top < top || r.bottom > window.innerHeight) window.scrollBy({ top: want, behavior: 'smooth' });
    } catch (e) {}
    clearAll();
    state.score = 0; state.combo = 0; paint();
    timeEl.textContent = GAME_TIME; fill.style.width = '100%'; fill.classList.remove('low');
    var n = 3, num = $('count-num');
    num.textContent = n; sfx.count(n);
    var iv = setInterval(function () {
      n -= 1;
      if (n > 0) { num.textContent = n; sfx.count(n); }
      else { clearInterval(iv); sfx.count(0); countScr.hidden = true; start(); }
    }, 700);
  }

  function start() {
    state.running = true; state.startAt = Date.now(); state.endAt = state.startAt + GAME_TIME * 1000;
    later(spawn, 300);
    tick = setInterval(function () {
      var left = Math.max(0, state.endAt - Date.now());
      timeEl.textContent = Math.ceil(left / 1000);
      fill.style.width = (left / (GAME_TIME * 10)) + '%';
      fill.classList.toggle('low', left <= 5000);
      if (left <= 0) finish();
    }, 100);
  }

  function finish() {
    state.running = false; clearAll(); sfx.end();
    var s = state.score, isNew = s > best;
    if (isNew) { best = s; store.set(BEST_KEY, String(best)); }
    $('best').textContent = best;
    $('final-score').textContent = s;
    $('best-line').innerHTML = isNew && s > 0
      ? '<span class="new-best">최고 기록 경신!</span> 이 휴대폰 최고 기록 ' + best + '점'
      : '이 휴대폰 최고 기록 ' + best + '점';

    var c = null;
    for (var i = 0; i < COUPONS.length; i++) if (s >= COUPONS[i].min) { c = COUPONS[i]; break; }
    var box = $('coupon');
    if (c) {
      box.className = 'coupon';
      box.innerHTML = '<span class="tier">' + c.tier + '</span><strong>' + c.text + '</strong>' +
        '<span class="code">쿠폰 번호 ' + c.code + '</span><span class="fake">(수업용 가상 쿠폰 · 실제로 사용할 수 없어요)</span>';
      $('result-title').textContent = '쿠폰이 도착했어요!';
      $('order-btn').hidden = false;
    } else {
      box.className = 'coupon none';
      box.innerHTML = '<strong>20점부터 쿠폰을 드려요</strong><span class="fake">' + (20 - s) + '점만 더 모으면 첫 쿠폰이에요. 꿀벌은 피하세요!</span>';
      $('result-title').textContent = '아쉬워요, 한 번 더!';
      $('order-btn').hidden = true;
    }
    resultScr.hidden = false;
    $('again-btn').focus({ preventScroll: true });
  }

  $('start-btn').addEventListener('click', countdown);
  $('again-btn').addEventListener('click', countdown);
  // 다른 탭으로 가면 게임을 멈추지 않고 끝냄 (시간은 계속 흐르므로)
  document.addEventListener('visibilitychange', function () {
    if (document.hidden && state.running && Date.now() >= state.endAt) finish();
  });

  /* ---------- 게임 주소 QR ---------- */
  var url = (window.FP && window.FP.siteUrl ? window.FP.siteUrl : '') + 'game.html';
  if (/github\.io$/.test(location.hostname)) url = location.origin + location.pathname;
  var urlEl = $('game-url'); if (urlEl) urlEl.textContent = url;
  var qr = $('game-qr');
  if (qr && window.QRCode) {
    new QRCode(qr, { text: url, width: 300, height: 300, colorDark: '#4E1F2B', colorLight: '#FFFFFF', correctLevel: QRCode.CorrectLevel.M });
  } else if (qr) { qr.textContent = 'QR 코드를 불러오지 못했어요.'; }
})();
