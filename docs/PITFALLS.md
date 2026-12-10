# Invest Dictionary · 已知坑点（PITFALLS）

> 开发与发布过程中踩过的坑，供后续维护者和 AI Agent 排雷。
> 每条均标注：现象 → 根因 → 修复 → 预防。
> 创建日期：2026-08-01

## 1. 词条 slug 特殊字符导致文件名/链接断链（最高频）

- **现象**：词条名含 `/`（如 `M0 / M1 / M2`）、`*`（如 `新股（IPO / 打新）`）、`>`（如 `股票（普通股 / 优先股）`）时，相关词条链接 308 处断链、首页卡片约 30+ 张点击报错。
- **根因**：文件名必须把 `/`、`*`、`>` 替换为 `_`（Windows 文件系统不允许），但链接生成仍直接使用原始标题/slug。
- **修复**：建立 id → 真实文件名映射表（`entry_file_map.json`），所有链接（相关词条、首页卡片、pager）统一用映射后的文件名。
- **预防**：新增词条时必须用归一化 slug 命名（`/`、`*`、`>` → `_`），相关词条 href 禁止直接用标题。

### 1.1 同一坑 2026-12-10 复发：修了页面，没修生成器

- **现象**：线上存量页面链接全是好的（`/terms/茅指数 _ 宁组合` 200），
  但 `POST /api/term-page` 生成新词条时返回的地址是 `/terms/茅指数 / 宁组合` —— 404。
- **根因**：上面第 1 条当年的修复是「建立一个 id → 文件名映射表，页面生成时查表」。
  但这个映射只覆盖了**当时已知的 1175 个词条**，而 `api/_term-render.js` 是后来
  才加的生成器，它自己又写了一套 `${SITE}/terms/${encodeURIComponent(title)}`。
  同一个坑换了个入口重新长出来：老代码被修过，新代码没继承那条规矩。
- **修复**：链接生成统一走 `pathOf()` —— 先查索引的 `u`（由 filename 生成），
  查不到才退回文件名规则（`/` → `_`）。页内链接用相对路径，绝对 URL 只留 canonical。
  `add-term.py` 写文件名时也加了 `norm_filename`，避免新建时直接崩。
- **预防**：
  - **任何"拼 URL"的代码只能有一个函数**。这个仓库现在就是 `pathOf()`，
    新增入口（小程序、Skill、分享卡片）必须 import 它，不许自己拼。
  - 门禁加了两条：`filename` 不得含路径分隔符；dictionary 的 filename 必须全部落盘。
  - `check-consistency` 第 3 项此前 `h.startswith("/")` 一律跳过，`/terms/xxx`
    这类站内死链从来没被检查过 —— 已修。**检查器漏掉的一类链接，等于没有这类链接的检查**。

## 17. plan sed 模式太窄导致 wave 1 "完成"假象（2026-09-20）

- **现象**：plan Task 6 sed 14 模式只覆盖 #C43A31 / #f5efe0 / KaiTi 字面，**漏了米色 rgba（5 类）/ 老国风橙 hex+rgba / 朱砂红 rgba / 米色卡面 #fdfaf4 / 米色文字 #4a4035 等**。Task 7 sweep 也只补 index.html #C43A31 残留，没扩到米色/楷体/老国风。grep 报"0 残留"但**用户浏览器看仍是老国风宣纸视觉**。
- **根因**：plan 写"grep 朱砂红 = 0"作为验收，但 grep 模式不完整；agent 信 plan 拍板，没实际打开浏览器看视觉就 commit。
- **修复**：Task 6 redo（`d87a66e`）+ Task 7 redo（`0122524`）扩到 ~40 模式，覆盖全部米色/老国风/朱砂红 rgba/楷体字面（含 HTML-encoded inline 残段）。grep 全 4 类残留 = 0 ✅
- **预防**：
  - 任何 sed 批量前先抽样 1 个文件用浏览器看视觉，再决定模式范围
  - grep 验证不仅查 plan 列的"严禁色"，要查 rgba 等变体（plan 没列的不代表没漏）
  - "完成"的最终标准是浏览器视觉一致，不是 grep = 0
  - 用完美截图工具（如 Playwright）截图前/后对比，不靠肉眼

## 18. Windows perl 中文 regex 不匹配（2026-09-20）

- **现象**：perl regex `"[^"]*(?:楷体|仿宋)[^"]*"` 在 Windows + `<:raw` 读 UTF-8 文件时**不匹配**，残留 5259 处楷体字面。改用 `\x{6977}\x{4F53}` unicode codepoint 也不匹配。
- **根因**：`<:raw` 把文件当 latin1 字节流读入，perl regex 编译时把 `\x{6977}` 当 latin1 codepoint（U+6977 = '横'），跟 UTF-8 字节序列不匹配。
- **修复**：改 `<:encoding(UTF-8)` 读入，perl 自动 UTF-8 解码成内部 unicode 字符串，regex 才能正确匹配中文。脚本 `scripts/brand-sweep.pl` 已用此模式。
- **预防**：
  - Windows + perl 处理 UTF-8 文件必用 `<:encoding(UTF-8)` 或 `<:utf8`
  - 中文 regex 用字面词要 `use utf8` + 文件 BOM/声明 utf-8
  - 测试时写一段最小 repro 验证 regex 命中再批量（避免扫 449 文件跑 30s）

## 19. inline style 属性里 CSS 引号用 `&quot;` HTML encode（2026-09-20）

- **现象**：词条页底部 `ft-tool-link` 块的 inline style 用 `font-family:&quot;KaiTi&quot;,&quot;楷体&quot;,...`（HTML-encoded 引号），外层 regex `font-family\s*:\s*([^;]+?)` 抓到第一个 `;` 之前的段做替换，**`;KaiTi&quot;,&quot;楷体&quot;,...;` 残段留在后面**。9 处残留。
- **根因**：CSS 在 inline `style=""` 属性里 `"` 必须 encode 成 `&quot;`（否则破坏 HTML 属性）；font-family 段被前次 sweep 拆开后，断尾的 `KaiTi&quot;,&quot;楷体&quot;,...` 变成 orphan CSS declaration（浏览器丢弃但源码残留）。
- **修复**：sweep 脚本里加了 `KaiTi&quot;,&quot;楷体&quot;,&quot;PingFang SC&quot;,sans-serif` 这类固定 broken 模式的直接删 pattern。9 处残留清 0。
- **预防**：
  - sweep inline style 段时，把 `&quot;` 当 `"` 等价处理（解码后再匹配）
  - 重写后的 chain 如果原段有 `&quot;`，重新 encode（保持 inline style 合法）
  - 验证时不仅 grep 字面残留，要 grep 任何 inline `style="..."` 里的 font 字段

## 2. encodeURIComponent(slug) 产生 %2F 导致 ERR_INVALID_URL

- **现象**：首页卡片点击含斜杠词条报 `ERR_INVALID_URL`（file:// 协议下）。
- **根因**：JS 用 `encodeURIComponent(e.slug)` 生成 href，`/` 被编码为 `%2F`，而磁盘上文件名是 `_` 版本，两者不一致。
- **修复**：改为 `encodeURIComponent(e.file)`（真实文件名映射字段）。
- **预防**：链接生成永远以磁盘文件名为准，不要用 slug 直接拼 URL。

## 3. 旧域名残留（investbuddy.com → dictionary.mangofolio.com）

- **现象**：213 个详情页 canonical、sitemap.xml 214 条 URL、robots.txt 的 Sitemap 声明全部指向 investbuddy.com。
- **根因**：词条页由 InvestBuddy 历史项目继承而来，域名未同步替换。
- **修复**：全量批量替换 + 终验（残留文件数 = 0）。
- **预防**：任何项目独立发布前，先扫 canonical/og:url/sitemap/robots 的域名残留。
- **补注（2026-09-22）**：本次清理范围**未覆盖页内社交分享链接**——214 个词条页的微博分享 `url=` 仍指向旧域名，直到 neat-freak 全站扫描才暴露（见 #20）。"残留 = 0" 仅对 canonical/og/sitemap/robots 成立，**不等于全站无残留**。

## 4. 页面声称条目数与实际数据不一致

- **现象**：首页副标题写"217 个投资术语"，实际数据源只有 213 条。
- **根因**：文案与数据源脱节，未同步校验。
- **修复**：统一改为 213。
- **预防**：条目数等硬数字必须从数据源（dictionary.json）读取或校验，禁止手写。

## 5. body display:flex 布局塌陷

- **现象**：详情页新增区块被挤成单行（卡片并排而非纵向堆叠）。
- **根因**：ianneo 原始样式 `body { display: flex }` 假设只有一个 `.paper` 子元素，新增元素后被横向排列。
- **修复**：`flex-direction: column`。
- **预防**：改造继承样式时，先确认 flex 方向假设。

## 6. 微信分享"假二维码"

- **现象**：426 处微信分享按钮使用占位灰色方块冒充二维码。
- **根因**：历史模板遗留占位图，无真实二维码生成。
- **修复**：替换为真实分享降级方案（复制链接引导）。
- **预防**：上线前扫描所有图片占位；无真实素材就不放二维码。

## 7. git 分支名不一致（master vs main）

- **现象**：本地 `git init` 默认 master，远程默认分支 main，push 报 `src refspec main does not match any`。
- **根因**：git 默认分支名与 GitHub 新建仓库默认分支不一致。
- **修复**：`git branch -m main` 后重新 push。
- **预防**：`git init -b main` 或在 init 后立即改名。

## 8. pull 后 commit 未执行（staged 但未提交）

- **现象**：`git pull --allow-unrelated-histories` 后执行 commit，看似成功，实际只完成了 staged，log 仍停留在远程 Initial commit。
- **根因**：pull 的 merge 状态 + 多行输出导致 commit 未真正提交（工作区处于 staged 状态）。
- **修复**：重新执行 `git commit` + `git push`。
- **预防**：推送前用 `git log` / `git status` 确认 commit 真实生成。

## 9. Vercel CLI 未登录（部署阻塞）

- **现象**：`vercel whoami` 为空，无 auth.json、无 VERCEL_TOKEN 环境变量。
- **根因**：CLI 已安装但从未登录授权。
- **修复**：需用户执行 `vercel login`（浏览器授权）或提供 VERCEL_TOKEN。
- **预防**：部署前先确认 `vercel whoami` 通过。

## 10. market skill 未注册导致 use_skill 不可用

- **现象**：neat-freak 位于 skills/market 目录，但 `use_skill` 报"对当前 Agent 不可用"。
- **根因**：market 目录 skill 未注册进当前 Agent 的可用 skill 列表。
- **修复**：直接读取 `skills/market/neat-freak/SKILL.md` 按其方法论手动执行。
- **预防**：引用外部 skill 前先确认在可用列表，否则降级为读取方法论执行。

## 11. Vercel Git 集成必须设置 Root Directory

- **现象**：仓库根目录无 index.html（站点在 web/ 子目录），直接导入部署会失败或部署出空壳。
- **根因**：Vercel 默认以仓库根为项目根；本项目静态站点在 `web/`。
- **修复**：导入时在 Project Settings → Root Directory 设为 `web/`。
- **预防**：Git 集成部署前确认站点根目录与仓库结构关系。

## 12. 自定义域名需先配置 DNS（Cloudflare 托管场景）

- **现象**：Vercel Domains 添加 dictionary.mangofolio.com 后状态为 Invalid Configuration。
- **根因**：mangofolio.com 由 Cloudflare 托管，Vercel 无法自动接管 DNS。
- **修复**：在 Cloudflare 添加 CNAME `dictionary` → `8f73e94d8020e067.vercel-dns-017.com`，等待生效后 Vercel 自动变 Valid。
- **预防**：第三方 DNS 托管的域名绑定前，先准备 DNS 记录。

## 13. Cloudflare 代理（橙云）导致 Vercel 提示 Proxy Detected + 可能 525

- **现象**：CNAME 走 Cloudflare Proxied 后，Vercel Domains 显示 Proxy Detected 警告；域名刚生效初期访问偶发 `525 SSL handshake failed`。
- **根因**：① Cloudflare 橙云代理使 Vercel 的 DDoS 防护/性能优化失效，Vercel 显示功能警告；② 域名生效初 Vercel 侧证书签发/握手未就绪，Cloudflare 转发时出现临时 525。
- **修复**：525 为临时状态，等待证书签发完成即可；如要消除 Proxy Detected 警告，将 Cloudflare 记录改为 DNS only（灰云）。
- **预防**：绑定第三方代理时预知 Vercel 会提示 Proxy Detected；域名生效后先等 1-3 分钟再验证，避免误判 525 为失败。

## 14. 热词词条页 pager/related 链接使用斜杠版 URL 导致 404

- **现象**：主页热词「期限错配」「中签率」词条页内，pager-prev 与 related-links 第一个词条点击报 404（如 `%E6%96%B0%E8%82%A1%EF%BC%88IPO%20/%20%E6%89%93%E6%96%B0%EF%BC%89.html`），用户反馈"所有热词的第一个词都点不开"。
- **根因**：词条页内链接（pager/related）用词条名直接编码生成，含 `/` 的词条名生成斜杠版 URL（`%20/%20`），而磁盘文件名是下划线版（`%20_%20`）；线上 308 重定向去 .html 后缀后无法匹配任何文件，最终 404。全站 234 处 terms 链接仅这 4 处断链，均集中在热词新词条页。
- **修复**：将 `中签率.html`、`期限错配.html` 的 pager-prev 与 related-links 首词 href 从斜杠版改为下划线版；同时修正 `index.html` renderFallback 用 `e.title` 拼链接的隐患（改 `e.file`），避免兜底热词再踩同样的坑。
- **预防**：新增含 `/`、`*`、`>` 词条时，页内所有链接（pager、related、canonical、og:url）必须以真实文件名（下划线版）编码；热词写入 KV 前用线上请求验证 url 返回 200；全量校验脚本（扫描 terms/ 链接与本地文件名一致性）在每次提交前运行。

## 15. 首页 hero 主按钮隐形（:root 缺 `--accent` 变量）

- **现象**：v1.0 改造后首页 hero 主 CTA 白字落白底，按钮整体不可见（点击区域仍在）。
- **根因**：`index.html` 的 `:root` 未定义 `--accent`，而按钮 `background: var(--accent)` 解析失败 → 背景缺失；`color` 仍是 token 里的白字，于是白底白字。
- **修复**：`:root` 补 `--accent: var(--mf-colors-text-link);`（映射到芒果橙 #F97316），不写裸 hex。
- **预防**：改 `:root` 时跑一遍"变量引用 vs 定义"清单；页面里所有 `var(--x)` 必须能在本页 `:root` 或 token CSS 中找到定义；品牌色一律走 token CSS，不在页内另起变量名。

## 16. 下游图文线直接套网页品牌色，观感被否后回滚

- **现象**：08-每日热词图文 `main.py` 的宣纸渐变底 `#F7F5F2→#EFEAE2` 被改为品牌暖白 `#FFFFFF→#FFF3EA`（README 同步改），用户看过成品后认为"之前的版本更好"。
- **根因**：把网页端 v1.0 令牌直接套到图片产物上，未先确认该图文线是否属于本次品牌改造范围；图片场景的暖灰底观感与网页不同。
- **修复**：从 `main.py.bak-step5-20260921` / `README.md.bak-step5-20260921` 回滚，回滚后 md5 与备份一致；回滚前把品牌色版另存 temp 以备对比。
- **预防**：改下游图文 / 视频产物配色前，先确认这条线要不要纳入改造；改动前留一份带日期的备份；`docs/design-tokens.md` 已把该线标注为例外。

## 20. 社交分享链接旧域名漏网（2026-09-22）

- **现象**：neat-freak 全站扫描发现 **214 个词条页**的微博分享链接 `service.weibo.com/share/share.php?url=…investbuddy.com/terms/…` 仍指向旧域名；而 #3 早已记"残留 = 0"。
- **根因**：#3 的清理与校验模式只覆盖 canonical / og:url / sitemap / robots，**页内嵌入的绝对 URL（社交分享、复制链接）不在扫描口径内**；单点 grep 命中旧域名却不构成"清理完毕"的证据。
- **修复**：214 页批量替换为 `dictionary.mangofolio.com`，写盘回读校验（0 失败），全站复查残留 = 0。
- **预防**：域名残留扫描模式统一用 `//investbuddy.com`，覆盖**所有** HTML 属性中的绝对 URL；模式用 `//old-domain` 精确匹配，避免误伤合法子站 `investbuddy.mangofolio.com`；扫描口径写进 `scripts/check-consistency.py`。

## 21. 批量补丁 stdout 报成功但实际空转（2026-09-22）

- **现象**：批量替换脚本（perl / 正则）自称"成功 26 项"，实际因跨行匹配失效**一项都没改**，误判存量页已刷 token。
- **根因**：仅凭 stdout 输出判定成功，未校验写盘后的文件真实内容。
- **修复**：改为**写盘后强制回读**——重新读文件确认旧模式已消失、新模式存在，逐文件计数。
- **预防**：批量补丁三件套 = 幂等 + 备份（`.bak-{step}-{date}`）+ 写盘回读校验；**禁止凭 stdout 判成功**。

## 22. 计数多处人肉维护导致漂移（2026-09-22）

- **现象**：`manifest.json`（1 处）、`llms.txt`（2 处）写 **461** 词条，`web/terms` 实际 **472** 页；`PROGRESS.md` / `design-tokens.md` 同样残留旧数字。461 的真实来源是首页内嵌 `ALL_ENTRIES` 的长度。
- **根因**：同一事实在 4+ 处手写维护，扩充词条后没同步全部位置。
- **修复**：三处统一改为 **472**（= `dictionary.json` 去重后条数 = `terms` 页数）；首页 `ALL_ENTRIES` 重新同步。
- **预防**：条目数只认 `dictionary.json`，其余位置由脚本生成或由 `scripts/check-consistency.py` 校验；任何数字改动跑一次校验脚本。

## 23. sitemap 与页数脱节（2026-09-22）

- **现象**：`sitemap.xml` 只有 439 个词条 URL，磁盘 **472** 页——**33 个已发布词条页不在 sitemap**（SEO 收录缺失）。
- **根因**：sitemap 在早期一次性手写/生成，后续扩词条（含热词 cron）没有增量更新机制。
- **修复**：`scripts/generate-sitemap.py` 按 `dictionary.json` 顺序同源重建（保持原 `changefreq/priority` 规则），439 → 472 + 首页；回读校验覆盖 0 缺 0 多。
- **预防**：sitemap 一律由脚本从数据源生成，禁止手改；发布前跑覆盖差集。

## 24. 首页内嵌 ALL_ENTRIES 不同步导致新词条搜不到（2026-09-22）

- **现象**：`index.html` 内嵌 `ALL_ENTRIES` 461 条，`dictionary.json` 473 条——**11 个新词条在首页搜索与目录里不可见**（含"中概股""上证指数""人形机器人"等）。
- **根因**：首页搜索/目录渲染读的是内嵌静态数组，而非直接读 `dictionary.json`；新增词条后忘记跑同步脚本。
- **修复**：跑 `python scripts/sync_all_entries.py`（473 条，自动备份 `web/temp/index.html.bak`），校验首页缺/多 = 0。
- **预防**：新增或修改词条后**必须**跑同步脚本；`check-consistency.py` 已将该一致性纳入校验。

## 25. 备份文件被 git 跟踪入库（2026-09-22）

- **现象**：`web/terms/*.html.bak`（4 个）、`web/js/knowledge-card.js.bak-20260919` 已提交进版本库；磁盘上 `.bak*` 共 492 个（多数已被 `.gitignore` 忽略）。
- **根因**：`.gitignore` 规则是后加的，**加规则不会让已跟踪文件自动脱管**；提交时只核对了 `git status`，未查 `git ls-files` 中的备份残留。
- **修复**：已列入清理候选（待批，见 PROGRESS.md 待办）。
- **预防**：提交前用 `git ls-files | Select-String '\.bak'` 核对备份残留；备份文件一律写入 `web/temp/`（已忽略）或仓库外。

## 26. 首页内嵌 ALL_ENTRIES 再次脱节（914 vs 924，2026-10-29）

- **现象**：首页搜索漏掉最新 10 个词条（美股交易时间、双基金经理、基金经理变更、每股净资产…）。
- **根因**：10-28/29 两批热词入库后只提交了词条页与登记，没跑 `sync_all_entries.py`；提交前也没跑门禁。
- **修复**：跑同步脚本 → 924；`check-consistency.py` 10/10 PASS。
- **预防**：每天热词入库后固定跑 `python scripts/check-consistency.py`，不看结果不提交。

## 27. 改版把外来设计令牌引进站点（2026-10-29）

- **现象**：首页引用 `css/betterment-tokens.css`（456 个 `--bmt-*` 变量 = Betterment 的蓝/金/青），7 张场景卡直接用 `--bmt-colors-primitives-blue-60` 等；该文件还是 untracked，clone 或部署后样式直接塌。
- **根因**：把"参考网站"的令牌当成本站令牌。参考包只能借**结构**，不能借颜色。
- **修复**：令牌统一回 `mangofolio-tokens-v09.css`；参考包移到 `docs/reference/`；新增 `web/css/site.css` 只放本项目色带与组件。
- **预防**：`grep -r "--bmt-" web/` 必须为 0；新页面只允许引用 mangofolio 令牌。

## 28. 移动端 1fr 网格被 min-content 撑破（2026-10-29）

- **现象**：390px 下热词卡/场景卡横向溢出，整页 `scrollWidth` 591 > 390，文字看着像被裁。
- **根因**：`grid-template-columns: 1fr` 的自动最小值是 min-content，卡里 `white-space: nowrap` 的文本把轨道撑宽；flex 子项同理（默认 `min-width:auto`）。
- **修复**：移动端轨道改 `minmax(0, 1fr)`；热词项加 `min-width: 0`。
- **预防**：含 nowrap 内容或长词的网格/弹性子项，一律 `minmax(0,1fr)` / `min-width:0`。

## 29. headless 截图的手机视口不可信（2026-10-29）

- **现象**：`msedge --headless --window-size=390,844` 截出来的图右侧全被裁，看起来像横向溢出；但 390 真视口探测 `scrollWidth=375`、溢出元素 0。
- **根因**：Windows 下浏览器窗口有最小宽度（约 500px），`--window-size` 只是窗口尺寸，布局视口比截图宽。
- **预防**：移动端校验用 iframe 真视口（`web/temp/mobile-view.html?page=&y=`）+ `--dump-dom` 打印 `scrollWidth` 与溢出元素清单，别只看截图。

## 30. 清理脚本跑完多出 103 个文件的纯噪声 diff（2026-10-31）

- **现象**：`strip-aigc-metadata.py` 本该只删 10 个文件的 AIGC 头，跑完 `git status` 却出现 113 个改动文件。
- **根因**：`strip()` 无条件 `"\n".join(lines) + "\n"` 重建全文，把 103 个原本没有末尾换行的 md 各补了一个换行。
- **修复**：拆行前记录「原文末尾是否有换行」与主导行尾（CRLF/LF），按原行尾拼回；无替换时 `new == raw` 直接跳过。
- **预防**：任何 md 批处理脚本，除目标内容外其余字节必须原样（行尾 + 末尾换行都要还原），写完先 `git diff --numstat` 对账再提交。

## 31. 清理脚本没进同步链路，问题一复发就没人管（2026-10-31）

- **现象**：AIGC 全量清除 484 处后，外部生成器一扩词，10 个新词条立刻又被注入水印头。
- **根因**：`strip-aigc-metadata.py` 从未接入 `sync-site.py` 的 STEPS，链路跑完不产生清理动作。
- **修复**：把 strip 排到链路第 0 步（sync/sitemap/llms 之前），并确保幂等（第二次跑 0 改动）。
- **预防**：新写任何「对抗性清理」脚本，必须同时决定「挂在链路的哪一步」，否则它只能管当时。

## 32. 新增词条页把 `**加粗**` 原样渲染成字面星号（2026-10-31 发现，存量未修）

- **现象**：CRS/FATCA/鸵鸟效应/拖延症 等 31 个新词条页，正文出现字面 `**` 而不是加粗。
- **根因**：外部生成器把 md 段落直接塞进 `<p>`，没做 `**x** → <strong>x</strong>`；旧生成脚本 `batch_fill_1000.md_to_cards` 其实有这步，新的生成链路丢了它。
- **修复**：本轮补词条改用 `scripts/add-term.py`（含 inline 转换）；存量 31 页待批量修（待办，未做）。
- **预防**：md→HTML 的所有生成入口必须共用同一套 inline 转换；site-audit 应加「字面 `**` 残留」检查。

## 33. 手工新增词条页时照抄旧生成器，URL 形态被 P0-1 打回（2026-10-31）

- **现象**：`batch_fill_1000.render_html` 产出的关联链接是绝对 URL 且带 `.html` 后缀，与现网「相对 + 百分号编码 + 无后缀」不一致。
- **根因**：现网词条页在 P0-1 阶段改过 URL 规范，旧生成器没跟上，两个生成器并存且口径不一。
- **修复**：`scripts/add-term.py` 不手写外壳，以现网标准页（`web/terms/鸵鸟效应.html`）为模板做局部替换。
- **预防**：凡「生成一个跟现网同形的页面」，一律以现网真实页面为模板做局部替换，不从旧脚本/旧模板出发。

## 34. dictionary.json 重写一次，行尾/末尾换行全变，上千行假 diff（2026-10-31）

- **现象**：给 dictionary.json 追加 2 条，`git diff` 却显示全文件改动。
- **根因**：这个文件是 CRLF 且末尾无换行；`json.dump` 默认 LF，包装层又补了换行。
- **修复**：`write_dict()` 先读原文件记录行尾风格与「末尾是否有换行」，按原样写回。
- **预防**：全站唯一数据源类文件（dictionary.json / index.html），任何程序化重写都必须保留原行尾约定，先 `git diff --numstat` 对账。

## 35. 首页静态锚点冻结在旧条数：脚本没进同步链路（2026-11-02）

- **现象**：词条已 1049 条，首页/词库页的服务端静态锚点只有 995 条，P0-2 覆盖率 94%（下限 95%）→ FAIL。
- **根因**：`build-static-terms.py` 从来不在 `sync-site.py` 的 STEPS 里，静态块是「那时候跑过一次」的快照；cron 每天加词条，块里的条数就永远差一截。
- **修复**：把它排进链路（紧随 sync_all_entries，必须在 slim 之前——它要读完整 ALL_ENTRIES 取副标题）。
- **预防**：**凡是「产物依赖 dictionary.json」的脚本，都必须进 STEPS**。判断方法：跑完 `sync-site.py` 后 `git status` 应当只剩脚本自身改动；任何站点产物没被链路覆盖，都会以这种「慢慢漂移」的形式暴露。

## 36. 盖章脚本用 mtime 当「最后更新」，自己把自己刷新成今天（2026-11-02）

- **现象**：`stamp-freshness.py` 第一轮盖 1053 页，第二轮又改 816 页，日期全变成今天。
- **根因**：脚本写文件 → mtime 变今天 → 下一轮读到的 mtime 就是今天 → 日期自引用漂移。跑几次全站日期就全等于「今天」，是彻头彻尾的假新鲜度。
- **修复**：改用 **git 最后一次改动该文件的提交时间**（`git log --pretty=format:%ct --name-only` 一次取全库映射）；未入库新文件才回退 mtime；写盘后再 `os.utime` 把 mtime 还原，保证「跑脚本」本身不算一次内容更新。改完第二轮 0 改。
- **预防**：凡是「从文件自身读状态、又写回该文件」的脚本，先问一句：我写这一下会不会改变我下次读到的东西？会，就必须先快照再还原。

## 37. 连带踩坑：文件名带连字符不能当模块 import（2026-11-02）

- **现象**：`generate-sitemap.py` 想复用 `stamp-freshness.py` 的日期口径，`sys.path.insert` 后 `from stamp_freshness import ...` 报 ModuleNotFoundError。
- **根因**：脚本文件名用连字符（`stamp-freshness.py`），不是合法模块名。
- **修复**：`importlib.util.spec_from_file_location` 按路径加载。
- **预防**：脚本间复用逻辑，统一走按路径加载，别指望 `import`。

## 38. Skill 上架包不能引用仓库里的一切（2026-11-06）

- **现象**：`generator/SKILL.md` 写"必须先 read_text `web/terms/14天期逆回购.html`"，`concept-combinator` 引用 `../../docs/specs/*.txt`、`templates/narrative-page.html`，还有 Claude 平台路径 `~/.claude/skills/`。
- **根因**：Skill 在仓库里写、在仓库里用，所有相对路径都"恰好能跑"。上架后包里只有 SKILL.md 与自带资源，这些路径全部不存在——AI 要么报错中断，要么凭空编样式。
- **修复**：基准页复制进 `templates/term-page-baseline.html` 随包分发，路径改成包内相对路径；删掉 `../../docs/*`；平台路径改 `~/.workbuddy/skills/`；并补一句"资源不可读时按内联规则生成，不要中断"。
- **预防**：`site-audit.py` 新增扫描项「Skill 无仓库私有路径」（`web/terms/`、`../../docs/`、`~/.claude/` 三个模式）。写 Skill 时把"这个文件上架后还在吗"当成必答问题。

## 39. 红线写着"必须存在"，但包里没东西可查（2026-11-06）

- **现象**：8 个 Skill 都有「✅ 热词必须是词典里能查到的词条」这类红线，实际示例里却在用 `浮亏 vs 实亏`、`净值型理财`、`赎回踩踏`、`增额寿`、`长期资金` 五个**词典里根本不存在**的词条（另有 decision-mosaic 场景库 7 个）。
- **根因**：红线的约束对象是"词条存在性"，但包里没有任何词条清单，AI 只能凭记忆判断——红线等于没写。这和 #35（脚本没进链路）、#34（调研不回填）是同一类病：**规则没有可执行的校验载体**。
- **修复**：`scripts/sync-skill-term-index.py` 为每个 skill 生成 `references/term-index.txt`（title + filename，1115 条约 50KB）；SKILL.md 加「词条校验（输出前必做）」，规定匹配顺序与"未命中时不得输出索引外词条"；`scripts/check-skill-terms.py` 反向校验 Skill 里点名的词条是否都在索引里。
- **预防**：索引生成已进 `sync-site.py` 链路；词库增删后忘了重刷，`site-audit` 的「Skill 词条索引与词库同步」会直接 FAIL。

## 40. 词条校验要求「读全索引」，把专家拖成龟速（2026-11-09）

- **现象**：Mango 专家连挂 8 个技能后，经常几十秒不返回，用户以为卡死。
- **根因**：这是 #39 的续集。#39 为了让 AI 不编造词条，规定它"输出前读取 `references/term-index.txt`"。索引 1100+ 行 / 50KB，等于**每次回答前先往上下文灌 1.5 万 token，还要求它扫全表**；再叠加 `concept-combinator` 一个文件里内联的 6 套模板（44KB，实际只用到一套），单次最坏加载 93KB。规则写得越严，AI 读得越多，响应越慢——**正确性和速度在这里是同一个旋钮**。
- **修复**：① 校验改成 `grep -F "词条名" references/term-index.txt`，命中 128 字节，省 99.7%；② `concept-combinator` 拆成主文件 12KB + 6 个模板文件，只读选中的那一份（879 行 → 202 行）；③ `mango.md` 增设「上下文纪律」：一次只加载一个技能、不预读、不整份读索引。改造后单次加载 63–71KB → 12–20KB。
- **预防**：**写给 AI 的规则要先算读取成本**。凡是「必须先读 XX 才能保证正确」的条款，问一句"AI 是不是只能靠读全文"——能换成 grep / 查询 / 分片的，就别让它读全文。单个 SKILL.md 超过 300 行、单个 references 超过 10KB，都该考虑拆分或改成检索式访问。

## 41. 把外部 AI 对话记录当设计依据（2026-11-10）

- **现象**：为了给 `/cases/narrative` 找入口，翻出 `docs/specs/理财词典二期思路.txt`（167KB / 2362 行）当"原始设计"，照着里面第 2114–2126 行的 ASCII 图改了词条页底部的成品区块，做完被判定"词条底部不对"，整块回滚。
- **根因**：这份文件是与外部 AI 的对话记录，不是项目规范。同一件事在文里有四五个版本（五个入口 → 只剩三块 → 成品陈列首屏 → 六屏定稿），前后互相否定；ASCII 图也不含色带、令牌、组件约束。把它当"设计稿"读，等于把对话过程的中间态当成结论。
- **修复**：`git checkout -- web/terms/M1-M2剪刀差.html` 回滚；首页场景图恢复为不可点的展示图（`web/index.html` 撤掉链接包裹与角标）。
- **预防**：设计口径只有两个来源——`docs/specs/三页改版设计规格.md`（结构与视觉）+ 线上已上线的页面本身。`docs/specs/*.txt`（思路、工作台、概念组合）一律当**素材库**用：找用户原话、找场景、找措辞，不当规范；要引用其中某条，先把它落进 `.md` 规格并确认，再动代码。

## 42. 让模型当模板引擎（2026-11-12）

- **现象**：「投资翻译」出 HTML 词条页一次要两三分钟，用户反馈"使用的时候很慢"；同时 32KB 基准页随包下发，用户在自己机器上就能看到全部版式。
- **根因**：技能里写的是"生成任何 HTML 页之前必须先读基准页，逐项对齐色板字体圆角"，于是模型每次都要读 32KB 模板（约 8k token）、再逐字写出 31KB HTML（约 8k token）。输出是串行吐出来的，40–60 tok/s 下光写 HTML 就是两三分钟。界面越精致，模型越慢——这条不是提示词写得不好，是结构问题。
- **修复**：加 `POST /api/term-page`（结构化 JSON → 服务端套模板出整页），`GET /api/term-search`（1130 条词条 → 约 1KB 精简结果）。技能改为只产出几百字 JSON，模板不再随包下发，`templates/term-page*.html` 移到 `assets/templates/`。详见 `docs/specs/词条接口设计.md`。
- **预防**：凡是"让模型照着模板写一长段结构化文本"的活，都先问一句——这段文本能不能由服务端拼？能就不要让模型写。判据：输出体量 > 2KB 且结构固定，就该走接口。

## 43. MCP 的 GET 回 200 JSON，让每个客户端静置一小时空转 2500 次（2026-11-13）

- **现象**：MCP 端点用浏览器打开很正常——返回一段说明 JSON，写着"这是 MCP 端点，用 POST 发 JSON-RPC"。换成官方 TS SDK 连上、什么都不做、静置 24 秒，实测发出 **17 次 GET**，平均间隔 1.40 秒，而 `transport.onerror = 0`：客户端不觉得有任何问题，只是在安静地重连。
- **根因**：Streamable HTTP 客户端连上后会开一个 GET 监听服务端推送。规范只给两种合法回应——`text/event-stream` 的 SSE 流，或者 `405 Method Not Allowed`。回 `200 + application/json` 等于告诉 SDK"流建立过、又被意外关掉了"，它就按退避重连，节奏正好 1.4 秒。按这个节奏单客户端挂 8 小时约 2 万次请求，全部零业务价值。更糟的是这条完全静默：客户端不报错，服务端日志正常，两端都发现不了。
- **修复**：GET 一律 `405` + `Allow: POST, OPTIONS`，说明页搬到 `GET /api/mcp-info`，405 响应带 `Link: <…/api/mcp-info>; rel="help"` 指过去。对照实验（客户端侧把 GET 拦成 405、POST 照常打线上）：24 秒内 GET = 1 次，`listTools` / `callTool` / `ping` 全部正常，业务零损失。
- **预防**：**规范说"必须二选一"的地方，第三选项通常不是"更宽容"，而是把对端推进未定义状态。** 一个给人看的兜底页挂在协议端点上，就是每个真客户端的负担。同类判断：健康检查别挂在业务端点上、HTML 报错页别挂在 API 上、`200` 别用来表示"我不支持这个功能"。

## 44. 用 curl 测 MCP，只测得出"格式对不对"，测不出"行为对不对"（2026-11-13）

- **现象**：同一份代码，curl 逐条打协议能判出 7 条 MUST 违反，但把 GET 200 判成"违反 MUST、偶发探测风险，P1"。装上官方 SDK 之后它才变成"每 1.4 秒一次、一小时 2500 次的静默循环，P0"——优先级差了两级。
- **根因**：curl 是"发一条看一条"，看不到客户端的状态机。GET 200 的危害不在这一次响应里，而在它把客户端推进了重连循环，这个只在有状态机的东西上才显现。反过来也成立：只看 SDK 行为会漏掉规范条文（比如 `notifications/cancelled` 收到 `id:null` 回包，主流 SDK 静默丢弃，行为上完全看不出来，但它是明确的 MUST 违反）。
- **修复**：`scripts/test-mcp.mjs` 改断言式，覆盖 73 项（版本协商、通知不应答、非法请求 -32600、参数 -32602、GET 405、Origin/Content-Type/版本头、体积预算），`exit 1` 失败即红；另用真实 SDK 写探针跑静置观测。
- **预防**：**协议类改动验证分两层**——`test-mcp.mjs` 保证"格式与错误码对不对"，真实 SDK 探针保证"接进去之后行为对不对"。只跑前者会漏掉全部自激类缺陷；只跑后者会把明确违规当成"反正能跑"。另：探针要装 `@modelcontextprotocol/sdk`，目前留在临时目录未入库，长期使用应加 devDependency 后搬进 `scripts/`。

---
---
*本文档与 docs/PROJECT_GOALS.md 一同维护，同步副本见 Obsidian `D:\ObsidianVault\02-Projects\`。*
