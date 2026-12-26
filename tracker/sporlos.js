/* Sporløs tracker: no cookies, no localStorage, no fingerprinting.
 * Embed:  <script async data-site="PUBLIC_ID" src="https://.../sporlos.js"></script>
 * With `async`, an unreachable analytics host never holds up the page's DOMContentLoaded.
 * Pages that have it with `defer` keep working. A site that calls sporlos() before the
 * script has loaded adds this stub first, and the tracker replays the queued calls, in
 * order, after the pageview:
 *   <script>window.sporlos=window.sporlos||function(){(window.sporlos.q=window.sporlos.q||[]).push(arguments)}</script>
 * Sends only: site id, path, referrer and the whitelisted utm_* campaign parameters, plus
 * the events the site itself reports. Never the query string. Sends nothing when the browser
 * asks for Global Privacy Control or Do Not Track. Automated browsers (navigator.webdriver)
 * are flagged wd:1 and counted as robots, never as visitors.
 * Open source (MIT): https://github.com/datamynt/sporlos-tracker */
(function () {
  var s = document.currentScript;
  var site = s && s.getAttribute("data-site");
  var endpoint = (s && s.getAttribute("data-api")) || "/api/event";
  if (!site) return;

  // Campaign parameters: ONLY the whitelisted utm_* keys, never the whole query string.
  var utm = {};
  try {
    var q = new URLSearchParams(location.search);
    ["source", "medium", "campaign"].forEach(function (k) {
      var v = q.get("utm_" + k);
      if (v) utm[k] = v.slice(0, 120);
    });
  } catch (e) { /* older browsers: drop the campaign, count the rest */ }

  // A visitor who has asked not to be tracked is not counted: Global Privacy
  // Control, or Do Not Track (including the old window.doNotTrack and IE's
  // msDoNotTrack). Nothing is sent, and window.sporlos() becomes a no-op so a
  // site that calls it for its own events keeps working.
  if (navigator.globalPrivacyControl === true ||
      navigator.doNotTrack === "1" || navigator.doNotTrack === "yes" ||
      window.doNotTrack === "1" || navigator.msDoNotTrack === "1") {
    window.sporlos = function () {};
    return;
  }

  // Automated browsers (headless test runs, scrapers, an AI agent driving a real
  // Chrome) pass the server's user-agent filter. They are not visitors: the beacon
  // carries wd:1, and the server counts it as a robot, never as a person.
  var wd = navigator.webdriver === true;

  // Referrer for the NEXT pageview. The first one is the real document.referrer.
  // After an in-page navigation it is the page we came from on this site, which
  // is what a full page load would have reported. Without this, every pushState
  // pageview in a single-page app repeated the external referrer, so one visit
  // from Google counted as many.
  var ref = document.referrer || null;
  var lastPath = null;

  function send(name, extra) {
    try {
      var b = {
        s: site,
        n: name,
        p: location.pathname,        // no query string, so no personal data by accident
        r: ref,
        us: utm.source || null,
        um: utm.medium || null,
        uc: utm.campaign || null,
      };
      if (extra) for (var k in extra) b[k] = extra[k];
      if (wd) b.wd = 1;
      var body = JSON.stringify(b);
      // sendBeacon survives a page change and does not hold up navigation
      if (navigator.sendBeacon) {
        navigator.sendBeacon(endpoint, body);
      } else {
        fetch(endpoint, { method: "POST", body: body, keepalive: true });
      }
    } catch (e) { /* analytics must never break the page */ }
  }

  function pageview(force) {
    // pushState with only the query string or hash changed (filters, tabs, sort
    // order) is the same page. It used to count as a new pageview every time.
    if (!force && lastPath === location.pathname) return;
    if (lastPath !== null) ref = location.origin + lastPath;
    lastPath = location.pathname;
    send("pageview");
  }

  // Single-page apps: send again on history navigation
  var push = history.pushState;
  history.pushState = function () {
    push.apply(this, arguments);
    pageview();
  };
  addEventListener("popstate", function () { pageview(); });
  // Back/forward restored from the browser's page cache: no script runs again,
  // but the visitor is looking at the page again.
  addEventListener("pageshow", function (e) { if (e.persisted) pageview(true); });

  // E-commerce: whole amounts in (1198 or 49.50), hundredths as an integer on the wire.
  // Only amounts and product names. There are no fields for order IDs or customer data,
  // so do not put order numbers or personalised names in the name field.
  //   sporlos("purchase", {revenue: 1198, currency: "NOK", payment: "vipps",
  //     items: [{name: "eSIM Europa 10 GB", qty: 1, price: 599}]});
  function money(v) {
    return typeof v === "number" && isFinite(v) && v >= 0 ? Math.round(v * 100) : null;
  }
  function ecom(d) {
    if (!d || typeof d !== "object") return null;
    var o = {}, rv = money(d.revenue);
    if (rv !== null) o.rv = rv;
    if (typeof d.currency === "string") o.cur = d.currency.toUpperCase().slice(0, 3);
    if (typeof d.payment === "string") {
      var pm = d.payment.trim().toLowerCase().slice(0, 32);
      if (pm) o.pm = pm;
    }
    if (Array.isArray(d.items)) {
      var it = [];
      d.items.slice(0, 25).forEach(function (x) {
        if (!x || typeof x.name !== "string") return;
        var line = { n: x.name.slice(0, 160) };
        if (typeof x.qty === "number" && x.qty >= 1) line.q = Math.min(999, Math.round(x.qty));
        var p = money(x.price);
        if (p !== null) line.p = p;
        it.push(line);
      });
      if (it.length) o.it = it;
    }
    return o.rv != null || o.it ? o : null;
  }

  // Calls made through the async stub before this script loaded.
  var queued = window.sporlos && window.sporlos.q;
  // Custom events: sporlos("signup") from the site's own code.
  // Also automatic: clicks on elements with data-sporlos-event="name".
  window.sporlos = function (name, data) {
    if (!name) return;
    var extra = null;
    try { extra = ecom(data); } catch (e) { /* invalid data: send the event without it */ }
    send(String(name), extra);
  };
  document.addEventListener("click", function (e) {
    var el = e.target.closest ? e.target.closest("[data-sporlos-event]") : null;
    if (el) send(el.getAttribute("data-sporlos-event"));
  });

  // The pageview first, then the queued calls in the order the site made them.
  function start() {
    pageview();
    if (Array.isArray(queued)) for (var i = 0; i < queued.length; i++) {
      try { window.sporlos(queued[i][0], queued[i][1]); } catch (e) { /* skip a bad entry */ }
    }
  }
  // A prerendered page (Chrome speculation rules, "instant" navigation) runs
  // scripts before anyone looks at it, and may never be shown at all. Count it
  // when it is activated, not when it is prepared.
  if (document.prerendering) {
    document.addEventListener("prerenderingchange", start, { once: true });
  } else {
    start();
  }
})();
