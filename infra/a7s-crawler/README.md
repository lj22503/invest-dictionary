# A7s 边缘 AI 爬虫上报 Worker

为 `dictionary.mangofolio.com` 提供 A7s 服务端（边缘）AI 爬虫上报能力。

## 为什么需要

浏览器端 `a7s-privacy.js` 只能在真实浏览器里执行。AI 爬虫、AI 助理拉取页面时不会运行 JS，
因此这部分访问必须由服务端或边缘上报。该 Worker 绑定在站点路由前，透传所有请求给源站，
并把自动化客户端（AI 爬虫 / AI 助理 / 其他 bot）的访问异步上报给 A7s。

模板取自 <https://a7s.ai/docs/server-side.md> 的 Cloudflare Worker 章节。

## 部署

```bash
cd infra/a7s-crawler
npx wrangler secret put A7S_SECRET_KEY   # 值取站点服务端密钥（a7s_sk_...），不要写进仓库
npx wrangler deploy
```

`A7S_SECRET_KEY` 只在 Cloudflare Worker 环境中保存。本地开发用 `.dev.vars`，该文件已被 `.gitignore` 忽略。

## 密钥说明

| 值形态 | 用途 | 能否用于本 Worker |
| --- | --- | --- |
| `s_xxxxxxxx` | 浏览器脚本的 public site id（`data-site`） | 不能 |
| `a7s_xxxxx`（不带 `sk_`） | 面板 API key，权限为工作区只读 | 不能 |
| `a7s_sk_xxxxx` | 站点服务端密钥（site secret key） | **可以** |

上报失败时，A7s 会在响应里说明原因。常见 `reasons`：

- `wrong_host`：事件里的 URL 主机不属于该密钥绑定的站点。多半是站点域名配置写错。
- `human_on_collect`：请求看起来来自真人，A7s 丢弃（正常现象）。
- `bad_timestamp`：`t` 字段必须是 Unix 秒时间戳，且不能早于 7 天前或晚于 5 分钟后。
- `paused` / `fair_use`：工作区当月配额已用完。

## 接口格式要点

`POST https://a7s.ai/api/collect`，请求体必须是批量结构：

```json
{
  "events": [
    {
      "t": 1796720000,
      "u": "https://dictionary.mangofolio.com/terms/流动性风险",
      "ua": "Mozilla/5.0 (compatible; GPTBot/1.2; +https://openai.com/gptbot)",
      "ip": "20.171.207.1",
      "r": "",
      "st": 200
    }
  ]
}
```

单次最多 500 条事件、256 KB。成功返回 `202`。

## 与 Cloudflare 验证爬虫的关系

Cloudflare 对「已验证爬虫」和「冒充者」区别对待：真实 GPTBot / ClaudeBot 带官方 IP 段访问会被放行，
而从普通宽带伪造同样 UA 会被 403 拦下。因此用 curl 伪造 UA 测试得到 403 属于正常现象，
不代表真实 AI 爬虫被拦截。要确认链路是否通，应查看 A7s 后台的自动化事件计数。