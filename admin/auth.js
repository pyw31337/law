/* 렛츠 서비스 공통 관리 화면 잠금 — 브라우저 안에서만 동작하는 '화면 잠금'입니다.
 * 서버가 없는 정적 사이트라 진짜 인증이 아닙니다. 이 대시보드는 서버 인증이 없는
 * 공개 읽기 전용 화면입니다. 코드에 기본 비밀번호나 기본 해시를 두지 않습니다.
 * 화면 잠금은 이 기기의 브라우저 주인이 원할 때만 설정하는 선택 사항입니다.
 *  - 잠금을 설정하지 않으면 누구나 이 공개 대시보드를 볼 수 있습니다.
 *  - 잠금을 설정하면 비밀번호 해시(PBKDF2-SHA256, WebCrypto)만 이 기기의
 *    localStorage에 저장됩니다. 다른 기기에는 적용되지 않습니다.
 *  - 로그인 유지: sessionStorage (탭을 닫으면 해제, 최대 8시간)
 * 비밀번호 원문은 어디에도 저장하지 않습니다.
 */
(function () {
  "use strict";
  var K_HASH = "lets_admin_pw_v1", K_SESS = "lets_admin_session_v1", K_FAIL = "lets_admin_fail_v1", TTL = 8 * 3600 * 1000;
  var ITER = 150000;

  function hex(buf) { return Array.prototype.map.call(new Uint8Array(buf), function (b) { return ("0" + b.toString(16)).slice(-2); }).join(""); }
  function unhex(s) { var a = new Uint8Array(s.length / 2); for (var i = 0; i < a.length; i++) a[i] = parseInt(s.substr(i * 2, 2), 16); return a; }
  async function derive(pw, saltHex, iter) {
    var key = await crypto.subtle.importKey("raw", new TextEncoder().encode(pw), "PBKDF2", false, ["deriveBits"]);
    return hex(await crypto.subtle.deriveBits({ name: "PBKDF2", hash: "SHA-256", salt: unhex(saltHex), iterations: iter }, key, 256));
  }
  function same(a, b) { if (a.length !== b.length) return false; var r = 0; for (var i = 0; i < a.length; i++) r |= a.charCodeAt(i) ^ b.charCodeAt(i); return r === 0; }
  /* 이 기기에 설정된 잠금 해시. 없으면 null — 기본값으로 돌아가지 않는다. */
  function current() {
    try { var c = JSON.parse(localStorage.getItem(K_HASH) || "null"); if (c && c.salt && c.hash && c.iter) return c; } catch (e) {}
    return null;
  }
  // 실패 3회부터 잠깐(2·4·8…최대 60초) 쉬게 한다. 마지막 실패 시각 기준으로 시간이 지나면 풀린다(예전엔 시간이 아니라 횟수만 봐서 영구 잠김).
  function wait() {
    var f = parseInt(sessionStorage.getItem(K_FAIL) || "0", 10), t = parseInt(sessionStorage.getItem(K_FAIL + "_t") || "0", 10);
    if (f < 3) return 0;
    return Math.max(0, Math.ceil((t + Math.min(60, Math.pow(2, f - 2)) * 1000 - Date.now()) / 1000));
  }

  window.LPAuth = {
    supported: !!(window.crypto && crypto.subtle),
    /* 잠금이 없으면 공개 대시보드라 바로 들어갈 수 있다. */
    isLoggedIn: function () {
      if (!current()) return true;
      try { var s = JSON.parse(sessionStorage.getItem(K_SESS) || "null"); return !!(s && Date.now() - s.t < TTL); } catch (e) { return false; }
    },
    hasLock: function () { return !!current(); },
    logout: function () { sessionStorage.removeItem(K_SESS); },
    waitSeconds: wait,
    login: async function (pw) {
      var c = current();
      if (!c) return { ok: true };
      if (wait() > 0) return { ok: false, wait: wait() };
      var h = await derive(String(pw || ""), c.salt, c.iter), ok = same(h, c.hash);
      if (ok) { sessionStorage.setItem(K_SESS, JSON.stringify({ t: Date.now() })); sessionStorage.removeItem(K_FAIL); sessionStorage.removeItem(K_FAIL + "_t"); return { ok: true }; }
      var f = parseInt(sessionStorage.getItem(K_FAIL) || "0", 10) + 1; sessionStorage.setItem(K_FAIL, String(f)); sessionStorage.setItem(K_FAIL + "_t", String(Date.now()));
      return { ok: false, wait: wait() };
    },
    change: async function (oldPw, newPw) {
      var c = current();
      /* 잠금이 있으면 현재 비밀번호를 확인하고, 없으면 바로 새로 설정한다. */
      if (c && !same(await derive(String(oldPw || ""), c.salt, c.iter), c.hash)) return { ok: false, reason: "현재 비밀번호가 맞지 않아요." };
      if (String(newPw || "").length < 4) return { ok: false, reason: "새 비밀번호는 4자 이상이어야 해요." };
      var salt = hex(crypto.getRandomValues(new Uint8Array(16)));
      localStorage.setItem(K_HASH, JSON.stringify({ salt: salt, iter: ITER, hash: await derive(String(newPw), salt, ITER) }));
      return { ok: true };
    },
    resetLocal: function () { localStorage.removeItem(K_HASH); }
  };
})();
