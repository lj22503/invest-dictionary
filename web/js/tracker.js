/**
 * Invest Dictionary — 行为追踪器 (tracker.js)
 * 零依赖 · 声明式绑定 · localStorage 持久化
 *
 * 事件：page_view / landing_view / word_lookup / search_submit / hot_click /
 *       subscribe_click / footer_click / nav_click / share_click
 *
 * 公共属性（OPA 事实标准）：
 *   page_referrer  来源页面路径（同源）
 *   utm_source / utm_medium / utm_campaign / utm_term / utm_content
 *
 * 上报策略（2026-12-30 收敛 · P0-4）：
 *   1. 爬虫/无头浏览器不采集、不发请求（navigator.webdriver + UA 特征）
 *   2. 事件先进内存队列，2s 内合并为一次 POST /api/events（{events:[...]} 批量）
 *   3. pagehide / visibilitychange=hidden 强制 flush（移动端 beforeunload 不触发）
 *   4. 滚动深度只保留最大值，离场时合并上报一条，不再逐次上报
 */
(function () {
  'use strict';

  var STORAGE_KEY = 'invest_dictionary_events';
  var DEBOUNCE_MS = 500;
  var MAX_EVENTS = 1000;
  var UTM_KEYS = ['utm_source', 'utm_medium', 'utm_campaign', 'utm_term', 'utm_content'];

  /* === 上报节流参数 === */
  var FLUSH_DELAY_MS = 2000;   /* 攒批窗口 */
  var FLUSH_MAX_BATCH = 15;    /* 单批上限，远低于 sendBeacon 64KB 限制 */
  var BOT_RE = /bot|crawler|spider|crawl|headless|phantom|slurp|bingpreview|facebookexternalhit|meta-webindexer|python-requests|python-urllib|curl\/|wget|go-http-client|node-fetch|axios|scrapy|puppeteer|playwright|googlebot|bingbot|baiduspider|yandex/i;

  var writeTimer = null;
  var pendingWrite = null;
  var sendQueue = [];
  var flushTimer = null;
  var disabled = false;

  /* === 爬虫识别 === */
  function isBot() {
    try {
      if (navigator.webdriver) return true;
      var ua = navigator.userAgent || '';
      if (!ua) return true;
      return BOT_RE.test(ua);
    } catch (e) {
      return false;
    }
  }

  /* === 事件存储 === */

  function loadEvents() {
    try {
      var raw = localStorage.getItem(STORAGE_KEY);
      return raw ? JSON.parse(raw) : [];
    } catch (e) {
      return [];
    }
  }

  function saveEvents(events) {
    try {
      var trimmed = events.slice(-MAX_EVENTS);
      localStorage.setItem(STORAGE_KEY, JSON.stringify(trimmed));
    } catch (e) {
      /* localStorage 满则静默失败 */
    }
  }

  /* 500ms 防抖写入 */
  function debouncedSave(events) {
    pendingWrite = events;
    if (writeTimer) return;
    writeTimer = setTimeout(function () {
      writeTimer = null;
      if (pendingWrite) {
        saveEvents(pendingWrite);
        pendingWrite = null;
      }
    }, DEBOUNCE_MS);
  }

  /* === 批量上报（一个批次 = 一次请求） === */

  function flushEvents() {
    if (flushTimer) {
      clearTimeout(flushTimer);
      flushTimer = null;
    }
    if (!sendQueue.length) return;
    var batch = sendQueue;
    sendQueue = [];
    var body;
    try {
      body = JSON.stringify({ events: batch });
    } catch (e) {
      return;
    }
    var sent = false;
    try {
      if (navigator.sendBeacon) {
        sent = navigator.sendBeacon('/api/events', new Blob([body], { type: 'application/json' }));
      }
    } catch (e) {
      sent = false;
    }
    if (sent) return;
    try {
      fetch('/api/events', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: body,
        keepalive: true
      }).catch(function () {});
    } catch (e2) {
      /* 上报失败静默 */
    }
  }

  function enqueue(entry) {
    if (disabled || !entry) return;
    sendQueue.push(entry);
    if (sendQueue.length >= FLUSH_MAX_BATCH) {
      flushEvents();
      return;
    }
    if (!flushTimer) flushTimer = setTimeout(flushEvents, FLUSH_DELAY_MS);
  }

  function pushEvent(eventName, params) {
    if (disabled) return;
    var events = loadEvents();
    var common = readCommon();
    var merged = {};
    var k;
    for (k in common) merged[k] = common[k];
    if (params) for (k in params) merged[k] = params[k];
    events.push({
      event: eventName,
      params: merged,
      timestamp: Date.now(),
      page: location.pathname
    });
    debouncedSave(events);
    /* 入队合并上报（kv.rpush 接收 e/p/t/d 简化结构） */
    var entry = { e: eventName, p: location.pathname, t: Date.now() };
    var d = {};
    for (var key in merged) {
      if (merged[key] !== undefined) d[key] = merged[key];
    }
    if (Object.keys(d).length) entry.d = d;
    enqueue(entry);
  }

  /* OPA 标准：公共属性（page_referrer 同源 + utm_* 透传） */
  function readCommon() {
    var out = {};
    try {
      var ref = document.referrer;
      if (ref) {
        var u = parseUrl(ref);
        if (u && u.origin === location.origin) {
          out.page_referrer = u.pathname;
        }
      }
      var pageUrl = parseUrl(location.href);
      if (pageUrl) {
        for (var i = 0; i < UTM_KEYS.length; i++) {
          var key = UTM_KEYS[i];
          var v = pageUrl.searchParams.get(key);
          if (v) out[key] = v;
        }
      }
    } catch (e) {
      /* ignore */
    }
    return out;
  }

  function parseUrl(s) {
    try { return new URL(s); } catch (e) { return null; }
  }

  /* === 公开 API === */

  window.track = function (eventName, params) {
    pushEvent(eventName, params);
  };

  var durationStart = {};
  window.recordDuration = function (label) {
    durationStart[label] = Date.now();
  };
  window.endDuration = function (label) {
    var start = durationStart[label];
    if (!start) return;
    var durationSec = Math.round((Date.now() - start) / 1000);
    pushEvent(label, { duration_sec: durationSec });
    delete durationStart[label];
  };

  /* === 声明式绑定 === */

  function bindDataTrack() {
    var nodes = document.querySelectorAll('[data-track]');
    for (var i = 0; i < nodes.length; i++) {
      (function (el) {
        el.addEventListener('click', function () {
          var eventName = el.getAttribute('data-track');
          if (!eventName) return;
          var params = null;
          var raw = el.getAttribute('data-track-params');
          if (raw) {
            try { params = JSON.parse(raw); } catch (e) { params = null; }
          }
          pushEvent(eventName, params);
        });
      })(nodes[i]);
    }
  }

  /* === 页面追踪 === */

  function isLandingPage() {
    return location.pathname === '/' || location.pathname.endsWith('/index.html');
  }

  function trackPageView() {
    pushEvent('page_view', {
      page_title: document.title,
      page_location: location.href
    });
    if (isLandingPage()) {
      pushEvent('landing_view', { scroll_depth: 0 });
    }
  }

  /* 滚动深度：只记录最大值，不逐次上报 */
  var maxScrollDepth = 0;
  var scrollReported = false;

  function trackScroll() {
    var scrollTop = window.pageYOffset || document.documentElement.scrollTop;
    var docHeight = document.documentElement.scrollHeight - window.innerHeight;
    if (docHeight <= 0) return;
    var depth = Math.round((scrollTop / docHeight) * 100);
    depth = Math.min(100, Math.max(0, depth));
    if (depth > maxScrollDepth) maxScrollDepth = depth;
  }

  function reportScroll() {
    if (scrollReported || maxScrollDepth <= 0) return;
    scrollReported = true;
    pushEvent('landing_view', { scroll_depth: maxScrollDepth });
  }

  /* === 离场收敛：补写 localStorage + 补报滚动深度 + 冲刷队列 === */

  function onHide() {
    try {
      if (writeTimer) {
        clearTimeout(writeTimer);
        writeTimer = null;
        if (pendingWrite) {
          saveEvents(pendingWrite);
          pendingWrite = null;
        }
      }
      if (isLandingPage()) reportScroll();
    } catch (e) {
      /* ignore */
    }
    flushEvents();
  }

  /* === 初始化 === */

  function init() {
    bindDataTrack();
    trackPageView();

    if (isLandingPage()) {
      window.addEventListener('scroll', trackScroll, { passive: true });
    }

    window.addEventListener('beforeunload', onHide);
    window.addEventListener('pagehide', onHide);
    document.addEventListener('visibilitychange', function () {
      if (document.visibilityState === 'hidden') onHide();
    });
  }

  if (isBot()) {
    /* 爬虫/无头浏览器：保留 API 空实现（页面会直接调用 window.track），但不采集、不发请求 */
    disabled = true;
  } else if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }
})();
