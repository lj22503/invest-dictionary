// A7s 服务端 AI 爬虫上报 — Cloudflare Worker（dictionary.mangofolio.com）
// 模板来源：https://a7s.ai/docs/server-side.md（Cloudflare Worker 章节）
// 部署方式：wrangler deploy 后绑定路由 dictionary.mangofolio.com/*，
//          并以 secret 形式提供 A7S_SECRET_KEY（wrangler secret put A7S_SECRET_KEY）。
// 密钥只从 Worker 环境读取，不写入仓库、浏览器代码。

const AUTOMATED =
  /bot|crawl|spider|slurp|scrap|fetch|preview|headless|python|curl|wget|http-?client|okhttp|axios|undici|go-http|java\/|ChatGPT|OpenAI|Claude|Anthropic|Perplexity|GoogleOther|Bytespider|meta-external|Mistral|cohere|DeepSeek/i;
const ASSET = /\.(?:js|mjs|css|map|png|jpe?g|gif|webp|avif|svg|ico|woff2?|ttf|mp4|webm)$/i;
const SIGNATURE_AGENT = /"https?:\/\/[^"]+"/i;
const SKIP_PATH =
  /^\/(?:api(?:\/|$)|\.env(?:\.|$)|\.git(?:\/|$)|wp-login\.php|wp-admin(?:\/|$)|xmlrpc\.php|phpmyadmin(?:\/|$))/i;

export default {
  async fetch(request, env, ctx) {
    const response = await fetch(request);
    if (request.method !== 'GET' && request.method !== 'HEAD') return response;
    const url = new URL(request.url);
    const ua = request.headers.get('user-agent') ?? '';
    const sa = (request.headers.get('signature-agent') ?? '')
      .replace(/[\u0000-\u001f\u007f]/g, ' ')
      .trim()
      .slice(0, 256);
    // Keep Cloudflare Pseudo IPv4 "Overwrite headers" disabled so cf-connecting-ip stays the client's real IP.
    const ip = request.headers.get('cf-connecting-ip')?.trim();
    const singleIp = ip && !ip.includes(',') && !/\s/.test(ip) ? ip : '';

    if (
      env.A7S_SECRET_KEY &&
      singleIp &&
      !ASSET.test(url.pathname) &&
      !SKIP_PATH.test(url.pathname) &&
      (AUTOMATED.test(ua) || SIGNATURE_AGENT.test(sa))
    ) {
      ctx.waitUntil(
        fetch('https://a7s.ai/api/collect', {
          method: 'POST',
          headers: {
            Authorization: `Bearer ${env.A7S_SECRET_KEY}`,
            'Content-Type': 'application/json',
          },
          body: JSON.stringify({
            events: [
              {
                t: Math.floor(Date.now() / 1000),
                u: `${url.origin}${url.pathname}`,
                ua,
                ip: singleIp,
                r: request.headers.get('referer') ?? '',
                st: response.status,
                ...(sa ? { sa } : {}),
              },
            ],
          }),
          signal: AbortSignal.timeout(5000),
        })
          .then(async (res) => {
            if (!res.ok) console.warn('A7s', res.status, await res.text());
          })
          .catch(() => {})
      );
    }
    return response;
  },
};