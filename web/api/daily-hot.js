// GET /api/daily-hot
// 公开接口：读取 Upstash KV 中 hotwords.js 每日写入的 daily_hot 键
// KV 结构: { date: "2026-08-08", items: [{ title, desc, url }], summary: "一句话导读" }
// 返回: { ok: true, date, items, summary }；无数据时返回空结构
import { kv } from '@vercel/kv';

export const config = {
  runtime: 'edge'
};

export default async function handler(req) {
  if (req.method !== 'GET') {
    return new Response(JSON.stringify({ error: 'method not allowed' }), {
      status: 405,
      headers: { 'Content-Type': 'application/json' }
    });
  }

  try {
    const raw = await kv.get('daily_hot');
    let data = {};
    if (typeof raw === 'string') {
      try {
        data = JSON.parse(raw);
      } catch (e) {
        data = {};
      }
    } else if (raw && typeof raw === 'object') {
      data = raw;
    }
    const date = data.date || '';
    const items = Array.isArray(data.items) ? data.items : [];
    const summary = data.summary || '';
    // 有数据才允许边缘缓存：每日热词按天更新，5 分钟延迟无感；
    // 空数据/未写入时保持 no-store，避免把"空"缓存住让首页空白 5 分钟。
    const hasData = items.length > 0 || date !== '';
    return new Response(JSON.stringify({ ok: true, date, items, summary }), {
      status: 200,
      headers: {
        'Content-Type': 'application/json; charset=utf-8',
        'Cache-Control': hasData
          ? 'public, s-maxage=300, stale-while-revalidate=600'
          : 'no-store'
      }
    });
  } catch (e) {
    // 读取异常按无数据处理，前端走兜底
    return new Response(JSON.stringify({ ok: true, date: '', items: [], summary: '' }), {
      status: 200,
      headers: { 'Content-Type': 'application/json' }
    });
  }
}
