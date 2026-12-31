// POST /api/events   写入业务事件（Vercel KV / Upstash Redis）
// GET  /api/events?token=xxx&date=YYYY-MM-DD   读取当日汇总（需 EVENTS_READ_TOKEN）
// key 命名：evt:dictionary:YYYY-MM-DD（按天 list，30 天过期）
//
// 协议约定（2026-12-14 修）：同时接受两种字段名，避免前后端再次断链
//   短格式（tracker.js 实际发送）：{ e, p, t, d }
//   长格式（历史文档写的）：      { event, path, ts, payload }
// 写入 KV 时统一存短格式 { e, p, t, d }，读取侧只认这一种。
import { kv } from '@vercel/kv';

export const config = {
  runtime: 'edge',
};

const SITE = 'dictionary';

const SAFE_PAYLOAD_KEYS = new Set([
  'cta',
  'ref',
  'qid',
  'word',
  'query',
  'site',
  'page_referrer',
  'page_title',
  'page_location',
  'duration_sec',
  'scroll_depth',
  'utm_source',
  'utm_medium',
  'utm_campaign',
  'utm_term',
  'utm_content',
]);

function sanitizePayload(raw) {
  if (!raw || typeof raw !== 'object') return undefined;
  const out = {};
  for (const [k, v] of Object.entries(raw)) {
    if (!SAFE_PAYLOAD_KEYS.has(k)) continue;
    if (typeof v === 'string' || typeof v === 'number' || typeof v === 'boolean') {
      out[k] = String(v).slice(0, 256);
    }
  }
  return Object.keys(out).length ? out : undefined;
}

/** 两种协议归一：返回 {e,p,t,d} 或 null */
function normalize(body) {
  if (!body || typeof body !== 'object') return null;
  const rawEvent = body.event !== undefined ? body.event : body.e;
  if (typeof rawEvent !== 'string' || !rawEvent) return null;
  const rawPath = body.path !== undefined ? body.path : body.p;
  const rawTs = body.ts !== undefined ? body.ts : body.t;
  const rawPayload = body.payload !== undefined ? body.payload : body.d;
  return {
    e: rawEvent.slice(0, 64),
    p: typeof rawPath === 'string' ? rawPath.slice(0, 256) : '',
    t: typeof rawTs === 'number' && rawTs > 1600000000000 && rawTs < Date.now() + 86400000 ? rawTs : Date.now(),
    d: sanitizePayload(rawPayload),
  };
}

/**
 * 批量归一：兼容三种形态
 *   { events: [{e,p,t,d}, ...] }  ← tracker.js 2026-12-30 起批量发送
 *   [ {e,p,t,d}, ... ]
 *   { e, p, t, d }                ← 旧客户端单条，保持兼容
 * 单批最多 50 条，超出的丢弃（防刷）。
 */
function normalizeBatch(body) {
  if (!body || typeof body !== 'object') return [];
  let list;
  if (Array.isArray(body)) list = body;
  else if (Array.isArray(body.events)) list = body.events;
  else list = [body];
  const out = [];
  for (let i = 0; i < list.length && out.length < 50; i++) {
    const rec = normalize(list[i]);
    if (rec) out.push(rec);
  }
  return out;
}

function dayKey(ts) {
  return `evt:${SITE}:${new Date(ts).toISOString().slice(0, 10)}`;
}

function json(obj, status = 200) {
  return new Response(JSON.stringify(obj), {
    status,
    headers: { 'Content-Type': 'application/json', 'Cache-Control': 'no-store' },
  });
}

async function readDay(date, token, url) {
  const expect = process.env.EVENTS_READ_TOKEN;
  if (!expect) return json({ error: 'read_disabled', hint: '未配置 EVENTS_READ_TOKEN' }, 503);
  if (token !== expect) return json({ error: 'unauthorized' }, 401);

  const day = /^\d{4}-\d{2}-\d{2}$/.test(date || '') ? date : new Date().toISOString().slice(0, 10);
  const limit = Math.min(Number(url.searchParams.get('limit') || 20000), 50000);
  let raw;
  try {
    raw = await kv.lrange(`evt:${SITE}:${day}`, 0, limit - 1);
  } catch (e) {
    return json({ ok: false, error: 'kv' }, 502);
  }

  const byEvent = {};
  const byPath = {};
  const byDay = {};
  let parsed = 0;
  for (const item of raw || []) {
    let o;
    try {
      o = typeof item === 'string' ? JSON.parse(item) : item;
    } catch (e) {
      continue;
    }
    if (!o || !o.e) continue;
    parsed++;
    byEvent[o.e] = (byEvent[o.e] || 0) + 1;
    const p = o.p || '(unknown)';
    byPath[p] = (byPath[p] || 0) + 1;
  }

  const top = (obj, n) =>
    Object.entries(obj)
      .sort((a, b) => b[1] - a[1])
      .slice(0, n)
      .map(([k, v]) => ({ key: k, count: v }));

  return json({
    ok: true,
    site: SITE,
    date: day,
    total: parsed,
    by_event: byEvent,
    top_paths: top(byPath, 30),
    top_events: top(byEvent, 30),
    _raw_len: (raw || []).length,
    _note: parsed === 0 ? '该日无事件（可能仍在上报链路上失败，检查前端 400/网络）' : undefined,
  });
}

export default async function handler(req) {
  const url = new URL(req.url);

  if (req.method === 'GET') {
    return readDay(url.searchParams.get('date'), url.searchParams.get('token'), url);
  }

  if (req.method === 'OPTIONS') {
    return new Response(null, { status: 204, headers: { 'Access-Control-Allow-Origin': '*' } });
  }

  if (req.method !== 'POST') return json({ error: 'method not allowed' }, 405);

  let body;
  try {
    body = await req.json();
  } catch (e) {
    return json({ error: 'invalid json' }, 400);
  }

  // 批量优先：一次请求写入多条，避免 tracker 每个事件都触发一次函数调用
  const entries = normalizeBatch(body);
  if (!entries.length) return json({ error: 'bad_request' }, 400);

  try {
    // 按自然日分组（跨零点的一批事件分别落 key）
    const groups = new Map();
    for (const entry of entries) {
      const key = dayKey(entry.t);
      const record = { e: entry.e, p: entry.p, t: entry.t, ...(entry.d ? { d: entry.d } : {}) };
      if (!groups.has(key)) groups.set(key, []);
      groups.get(key).push(JSON.stringify(record));
    }

    let lastKey = null;
    let accepted = 0;
    for (const [key, records] of groups) {
      await kv.rpush(key, ...records);
      await kv.expire(key, 60 * 60 * 24 * 30);
      lastKey = key;
      accepted += records.length;
    }

    // 返回当日累计条数：用于自检「数据真的进库了」，不含任何内容
    let n = null;
    if (lastKey) {
      try {
        n = await kv.llen(lastKey);
      } catch (e) {
        n = null;
      }
    }
    return json({ ok: true, n, accepted });
  } catch (e) {
    return json({ ok: false, error: 'kv' }, 502);
  }
}
