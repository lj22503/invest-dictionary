## 2026-12-11 · 纠错：不是「每天全站刷日期」，是 CRLF 假 diff

### 我上一轮说错了一件事

上一轮我告诉用户「收尾脚本每天把全站 1175 页的 dateModified 刷成当天，lastmod 因此失去信息量」，
并把改造 `stamp-freshness.py` 说成「影响 1175 个文件、等你点头」。

实测下来这条是错的：

| 我原来说的 | 实测 |
|---|---|
| 全站 1175 页日期每天跳到今天 | `git status` 1175 个 M 里，**1154 个内容与 HEAD 完全一致**，只是换行符不同 |
| 脚本无条件刷今天 | 脚本用的是 **git 最后一次提交时间**，不是 today；干跑 0 变动，本来是幂等的 |
| sitemap lastmod 全站同一个日期 | 分布是 1186 条 12-10 / 23 条 12-11 / 10 条 12-09，**本来就有区分度** |

真实情况：今天只有 **21 页**日期从 12-10 变 12-11，而这 21 页今天确实被改过
（18 条 meta 描述 + 2 个新页 + 海南页翻页链接）。日期是对的。

### 真正的病根：写文件没指定换行

`fix-term-tdk.py`（2 处）和 `fix-broken-jsonld.py`（1 处）用 `open(path, "w", encoding="utf-8")`，
Windows 下会把 LF 写成 CRLF。每跑一次收尾流水线就脏一批，最严重时 1154 页挂着假 diff，
真正的改动（21 页）被淹在 1100 多条噪音里——**这才是「git add -A 超时、留锁文件」的成因**。

### 改动

- 三处写入补 `newline="\n"`
- 工作区 1175 个词条页 + 2 个新页全部归一为 LF（现在全站 CRLF 数 = 0）
- `git config core.autocrlf false`（仅本仓库）。`.gitattributes` 已声明 `eol=lf`，
  autocrlf=true 会在检出时再转一次，两者打架。`scripts/*.py -text` 那条保留不动。
- 提交 21 页的日期对齐（12-10 → 12-11，与它们实际改动日一致）
- cheatsheet 的 1175 → 1177（条数变了没同步；篇章数 22 是对的，我一度记成 25）

### 教训

**先数，再判断。**「1175 个文件被改」和「1175 个文件里的内容被改」是两件事，
差别就在 `git diff --numstat` 那一步。我先看了 status 的数量就下结论，
把换行噪音说成了内容变更，还据此提出一个影响 1175 个文件的改造方案——
如果用户当时点头，我会去改一个本来就正确的脚本。

以后遇到「全站都被改过」这种量级，第一步固定是：
`git status 数量` vs `git diff --numstat 数量`，两个数对不上就是行尾或权限，不是内容。

## 2026-12-11 · Bing 收录接入实操：BWT 全流程走通

### 分工

登录（微软账号）由用户完成，其余全部由我用浏览器代做：
添加站点 → 选验证方式 → 提交 sitemap → URL Inspection → 请求索引 → 启动 Site Scan。

### 做了什么

1. **验证**：选根目录 XML 文件（`web/BingSiteAuth.xml`，用户 ID `41BABC62718763E589FE2B9F8D0FEF18`）。
   理由：四种方式里只有它**不动首页 `<head>`、不碰 DNS**，验证完想撤删文件即可。
   第一次点 Verify 返回仍是 Not verified，排查过 Bingbot UA 抓这个文件是 200（没被 CDN 挡），
   是点击时机问题——SPA 弹窗重新渲染后点到别处。换标签页重开、再点一次就过了。
2. **sitemap**：提交 `sitemap.xml` → `Submitted`，**Last crawl 12/11/2026 Success，发现 1.2K URL**。
   提交后几分钟内就抓了。
3. **URL Inspection**：`中央经济工作会议` 页显示 `Discovered but not crawled`，
   **`Discovered on 11 Dec 2026`**。这条是上午 IndexNow 推送生效的唯一证据。
4. **Request indexing** → `Indexing requested.`
5. **Live URL 测试**：`URL can be indexed by Bing` + `No SEO/GEO issues found` + 2 种标记（JSON-LD、OpenGraph）。
   这台站第一次被引擎正面确认可索引。
6. **Site Scan** 启动（`dictionary-20261211`，Scope=Website，限 300 页，配额 1000 页/月），进队列。

### 三条被实测推翻/修正的认知

- **IndexNow 在 BWT 里没有记录看板**。那一栏只有一个 `Get Started` 引流按钮指向文档页，
  点了不跳转。想验证推送是否生效，只能看 URL Inspection 的 `Discovered on`。
  原来 skill 里写「去 IndexNow 栏看推送是否成功」是错的，已改。
- **Recommendations 在没收录内页之前一定是 `No pages found`**，不是故障。
  早期要问题清单得用 **Site Scan**（主动扫）。
- **验证方式不该默认推荐「从 GSC 导入」**。这次界面上它没有出现（站点归属/授权不匹配时不显示）。
  最稳的是 XML 文件：改动最小、可撤回。skill 里的排序已改成 XML 首选。

### 顺手补的证据

用 bingbot UA 直接抓目标页：`200 text/html`、`29775 bytes`、去标签正文 **1310 字**、1 个 ld+json 块。
和 Live URL 的结论互相印证——正文在静态 HTML 里，不依赖 JS。

### 产出

- `docs/投资词典_Bing收录接入操作卡_20261211.md`：从「3 步要你点」改成「实际执行记录 + 4 条实测结论」，
  第 4 步里指出 IndexNow 栏没有记录、Recommendations 早期为空的替代做法
- skill `seo-site-audit/references/submission.md`：验证方式排序重排、补 URL Inspection 三种用法、
  补 IndexNow 无看板与 Recommendations 空白期两条坑
- 截图在 `seo-audit/bing-04-liveurl-ok.png`、`bing-06-sitemaps.png` 等（已 gitignore）

## 2026-12-11 · 收录提交通道：把 Bing/IndexNow 沉淀进 seo-skill，并用词典实跑

### 起因

体检（TDK、内链、canonical）一直只回答"能不能排"，没回答"什么时候被收"。
这两条链路不重叠：页面 TDK 全对也可能一个月不收录，那是抓取问题。
把这套 SOP 并进 `seo-site-audit` skill，然后用词典本身做第一个验证对象。

### skill 从"五查一挖"变成"五查一挖一提交"

- 新增 `references/submission.md`：可抓性 5 检、BWT 接入、IndexNow 两种做法、不收录排查顺序、观察指标链路
- 新增 `scripts/check_indexability.py`：7 项检查，重点是三项"不报错但很贵"的——
  robots.txt/sitemap.xml 被 SPA fallback 跳回首页（200 但内容是 HTML）、soft 404、正文依赖 JS
- 新增 `scripts/indexnow.py`：生成 key、写 key 文件、按 git 差异/清单/全量取 URL，默认 dry-run
- SKILL.md 加步骤 5、补 4 条坑（SPA fallback、soft 404、IndexNow 顺序、Windows 行尾 `\r`）

### 词典实跑结果

```
FAIL 0 / WARN 1 / PASS 11 → 可以提交收录
```
唯一 WARN 是 `www.` 打不开——子域本来就不用 www，符合预期。

真正的收获是三项"看着没问题"的项都过了：random 路径返回 404（不是 soft 404）、
抽 15 页无 noindex、canonical 全部指向自身、静态 HTML 里有正文。
磁盘 1220 个 HTML 全部在 sitemap 里。

IndexNow 已接通：key 文件 `web/30a4ca6a45eb498f864e96d8560a73d6.txt` 上线并验证 200，
首次推 14 条（近 10 天新增的 13 个词条 + 词库页），返回 `202 已接受`。

### 脚本自己踩的两个坑（都已修）

1. `check_indexability.py` 第一版单次请求失败就判 FAIL，「存款搬家」被误报不可访问。
   单独 curl 三次全是 200 —— 网络抖动。改成请求失败重试 2 次，且 `status=0` 单独归为 WARN，
   不跟真 404 混在一起。**误报比漏报更贵**：它会让人去修一个不存在的错。
2. sitemap 覆盖检查把 `index.html`、`hot/index.html`、`404.html` 判成漏收。
   `index.html` 对应目录地址、404 页本来就不该收，改成按目录归一 + 排除错误页。

### 顺手清掉的东西

`.git/index.lock`、`HEAD.lock`、`AUTO_MERGE.lock`、`packed-refs.lock` 四个锁文件停在 09:33，
6 小时没人释放，进程列表里也没有 git 进程——之前 `git add -A` 超时留下的。
确认无未完成 merge 后删掉，否则后面所有 git 操作都起不来。

### 两个没动、但要你定的

1. **全站 dateModified 每天刷新**：收尾脚本把 1175 页的日期刷成当天，sitemap 的 lastmod 跟着全站变。
   lastmod 一旦失去信息量，Google 会判定不可信并直接忽略，Bing 也一样。
   要改的是 `stamp-freshness.py` 的判断逻辑（按 diff 决定要不要更新），影响 1175 个文件，没你点头不动。
2. **工作区 1175 页日期戳改动未提交**：和热词 JSON 一样，是每日任务的产物。
   提交它们等于承认"全站今天都改了"，反而不利，先留着。

### 下一步

Bing Webmaster 的注册与验证要微软账号，脚本替不了。操作卡在
`docs/投资词典_Bing收录接入操作卡_20261211.md`，优先用"从 GSC 导入"那条路。

## 2026-12-11 · 收尾：2 个孤儿页、391 处失效引用、516 个 .bak

### 起因

上一轮列了四类遗留问题，用户问「这几个问题怎么改，不影响 Google 收录的情况下」。
先把「会影响收录的」和「只影响体验/维护的」分开，再逐项动。

### 一、真正影响收录的：2 个页面不在 sitemap

`check-consistency.py` 当时 13 项里 **FAIL 5 项**，全部来自同一个原因：
磁盘有 `中央经济工作会议.html`、`指数样本调整.html` 两页，`dictionary.json` 里没有。
sitemap 按字典生成 → 这两页不进 sitemap；manifest / llms / 首页计数也停在 1175。

这两页的 pager 已经串好了（海南自贸港封关 → 中央经济工作会议 → 指数样本调整），
只是没人回头补字典。补进去（id 1176/1177）、把海南页的「已是最后一篇」换成真链接，
再跑 `sync_all_entries.py` → `update-manifest-count.py` → `generate-llms.py` →
`generate-sitemap.py`，13 项全 PASS。

- sitemap 只多 2 个 `<loc>`；另外 2 条 lastmod 从 12-08 修正到 12-10（与页面 dateModified 同源）
- 不动 URL、canonical、title、H1 —— 对 Google 来说这是「新增 2 条 URL 提交」，不是改结构

### 二、只会污染「下次重建」的：related / next

`dictionary.json` 里 related 有 391 处、next 有 55 处写的是改名前的旧标题
（「通货膨胀」→「通货膨胀（CPI）」）或文件名形式（「降息 _ 加息」）。
现网页面没问题（早已渲染好），但 `_term-render.js` 重建时会取不到 → 降级成纯文本，
**每重建一次丢一批内链**。

新增 `scripts/repair-dictionary-links.py`（可复跑）：
- related 按「标题精确 → 文件名 → 别名唯一 → 唯一前缀」归一，**有歧义就不猜**；
  659 处归一、18 处去重/自指、36 处保留原样（27 种写法，如「资产」「负债」「还款日」）
- next 按数组顺序重算 577 条 —— 翻页顺序的唯一权威是数组顺序，字段值早就漂了

### 三、只影响摘要点击率的：18 条 meta description

最短 29 字，且不是定义（「小王每月定投500块…」「你以为在谈恋爱」）。
机器规则（fix-term-tdk.py）从正文首段挑句子，挑到的还是故事，所以人工写了 18 条，
写进 `dictionary.json` 的 `description` 字段；`fix-term-tdk.py` 改为优先读它，
以后跑收尾流水线不会冲掉。全站最短描述从 29 → 51 字，<70 字的从 185 → 173 条。

### 四、清理：516 个 *.bak 移出 web/

`*.bak*` 516 个（467 个在 `web/terms`），全未入库、不会部署，但留在 web 里
一旦 `git add -A` 就会进仓库。整体移到 `_archive/bak-20261211/`（保留原相对路径，
可回滚），`_archive/` 加进 `.gitignore`。

### 顺带修的两个脚本坑

- `sync_all_entries.py` 三处 `open(..., "w")` 没写 `newline="\n"`：Windows 上会把
  index.html / dictionary.html 写成 CRLF（和 12-10 那次 81 页假 diff 同源）。已补。
- 同一个脚本的计数同步只扫首页，词库页的「1175 个理财词条」一直没更新，
  第 12 项 FAIL 长期挂着。改成两页一起扫，并补上通用的「N 个词条」规则。

### 没动的

- 工作区 10 个未提交文件里，9 个是热词定时任务的产物（11-11 → 12-10），
  线上热词页还停在 11 月 11 日。**这不是我能替用户发布的**：内容涉及当日宏观数据，
  要发布得先核事实。留给用户定。
- 36 处 related 指向不存在的词条（「MLF（麻辣粉）」「量化宽松（QE）」等），
  可能是词条还没建，保留原样比乱指一条强。

## 2026-12-10 · 翻页链路：1175 页全量核对，12 页是断的

### 起因

上一轮修完「生成器按标题拼 URL」后，我留了一句「pager 没有实际点开线上确认，
是最没把握的一处」。用户说「你这个得检查下」，于是全量查。

### 查出来的三件事

**1）12 页翻页残缺（真问题）**
- 10 页只有「上一篇」段，没有「下一篇」段：中央银行票据、净回笼、服务贸易、
  融资保证金比例、碳边境调节机制、商业航天、半导体周期、房地产发展新模式…
- 公募基金自购：两个 `<span class="pager-placeholder"></span>` 空占位，连 prev 都没有
- 货物贸易进出口：next 指向首页（「返回目录」），但它后面还有「海南自贸港封关」

**2）根因在 add-term.py**
新建词条的 pager 是写死的字面量：
```
<span class="pager-disabled">← 暂无上篇</span>
<a href="/" class="pager-next" title="返回目录">返回目录 →</a>
```
即「新词条一律当最后一篇、上一篇空缺」。所以每建一条留下两条断链：
新页的 prev 丢了，原最后一页的 next 永远停在「返回目录」。
海南那条就是典型——加它时补了自己的 prev，没人回头改货物贸易进出口那页。

**3）`.gitattributes` 早就该加 eol=lf**
第一次提交触发 pre-commit 钩子（`finalize-terms.py` 流水线），
某个子脚本用默认 `open(..., "w")` 写文件，Windows 上把 LF 全换成 CRLF。
结果 **81 个内容一个字节都没变的词条页被标成「已修改」**，git status 一片红。
真正改动被淹在里面，我自己也差点看错。

### 改动

- `add-term.py`：`render_page` 接收 `prev_term`，按字典顺序生成真实 prev；
  新建后调 `patch_next_link` 回改上一篇的 next。改法是「保住 prev 段、
  其余整段换掉」，兼容三种 next 形态（`<a class="pager-next">`、
  `<span class="pager-next pager-disabled">`、`<span class="pager-disabled">已是最新词条</span>`）
- `add-term.py` 顺带修跨盘崩溃：md 在 C:、仓库在 D: 时 `os.path.relpath` 抛 ValueError
- 存量 12 页按 `dictionary.json` 顺序重算补齐（先验证已有 prev 与顺序一致，
  11 页一致，只有公募基金自购是全空的）
- `.gitattributes` 加 `text eol=lf`（词条页 / md / json / 顶层 html / js）

### 验证

- 1175 页全量扫 pager：断链 0，结构残缺 0（每页都有 prev 段 + next 段）
- 新建流程实测：造一条临时词条 → 新页 prev 指向「海南自贸港封关」、
  next 是「已是最后一篇」；海南页 next 从「已是最新词条」变成新词条。测完已回滚
- 门禁 13 项全 PASS
- 线上抽查 8 页、15 个 pager 链接：全部 200

### 沉淀下来的两条规矩

1. **写词条页的脚本一律 `newline="\n"`**。这台机器 `core.autocrlf=true`，
   用默认 `open(w)` 写出来的就是 CRLF，而仓库里存的是 LF —— 每跑一次收尾
   流水线就制造几十个假 diff。
2. **`git add -A web` 在这个仓库不要用**。1175 个中文名文件逐个哈希，
   这台机器要 8 分钟，很容易被工具超时杀掉并留下 `index.lock`。
   要么精确定文件列表，要么后台跑。

## 2026-12-10 · 生成器按标题拼 URL：268 条斜杠词条全在 404

### 起因

收尾体检时把 1175 条词条的内链和「相关词条」全跑了一遍，页面本身 0 死链。
但顺着 `api/_term-render.js` 往下看，发现它拼 URL 的方式是：

```js
const termUrl = (title) => `${SITE}/terms/${encodeURIComponent(title)}`;
```

直接用标题拼。1175 条里有 268 条标题带斜杠（「茅指数 / 宁组合」「M0 / M1 / M2」），
文件名规则是把「/」换成「_」。于是生成出来的地址指向不存在的地方：

```
/terms/茅指数 / 宁组合   → 404
/terms/茅指数 _ 宁组合   → 200
```

存量页面用的是文件名规则，所以看起来一切正常；只有新生成 / 重建的页面会错。
这也是 846 条 redirect 的来源。

### 改动

- **`_term-render.js` 一律读索引的 u**。索引每条都带 `u`（由 dictionary.json 的
  filename 生成），那才是权威，不再从标题推。页内链接用相对路径，绝对 URL 只留
  canonical / og:url / 分享。
- **`add-term.py` 加 `norm_filename`**。新建词条时 filename 直接取标题
  （`"%s.html" % title`），标题带斜杠就是路径分隔符，Windows 上直接
  FileNotFoundError。归一化后和存量规则一致。
- **related 的四种脏写法统一接住**：4188 处 related 里混着标题、文件名
  （「停牌 _ 退市」）、带 .html 后缀、纯数字 id（「237」）。findTerm 逐层归一，
  数字 id 渲染时过滤；查不到的名字不给 href，降级纯文本 —— 宁可少一个链接，不留 404。
- **aliases 补 `vs` 切分**：「贪婪 vs 恐惧」这类标题，related 常写成单边
  （「贪婪」），原规则只按 /／、 切，全落空。
- **`check-consistency` 补两项门禁**：filename 不得含路径分隔符；dictionary 的
  filename 必须全部落盘。另修第 3 项：此前一律跳过以「/」开头的链接，
  导致 `/terms/xxx` 这类站内死链从来没被检查过。

### 结果

| 项 | 修前 | 修后 |
|---|---|---|
| related 能解析到词条 | 3694 / 4188 | 4055 / 4188 |
| next 能解析到词条 | 746 / 772 | 760 / 772 |
| 仍解析不到（渲染成纯文本，不产生 404） | 494 | 42 |
| 门禁项 | 11 | 13（全 PASS） |

线上实测 `POST /api/term-page`：标题填「资产 / 负债」→ 生成
`/terms/资产 _ 负债`（200），相关词条里「停牌 _ 退市」按文件名命中、
「237」被过滤、不存在的名字降级成纯文本。

### 没做的事，和为什么

**19 条 slug 与文件名不一致，没动。** 查下来 slug 不参与 URL 生成——
索引 u 走 filename，sitemap 走 filename，generate-llms 标题优先用 title，
slug 只是 fallback。所以那 19 条「DR利率（银行间质押式回购利率）」vs
「DR利率.html」不是错误，是 slug 保留了更长的可读名。真正的危害在 add-term
写文件名时没归一化，已经修掉，并加了门禁防复发。改数据没有收益，只会给
add-term 的 related 校验集合带来连锁风险。

# PROGRESS — invest-dictionary（投资词典）

> mangofolio 生态第 3 块 · 术语平权（听得懂）。1083 个中文投资术语，"说人话不装逼"。
> 进度记录：每次对话收尾更新（项目线规范②）。

## 2026-11-06 · Skill 包上架改造（批 1）：从 8 个裸目录变成可提交审核的 plugin

### 起因
要上架 WorkBuddy Marketplace / SkillHub，并按规范 review `skill/`。审阅发现方法论质量高（8/8 过官方格式校验），但"上架就绪度"只有约 55%：包形态不对、2 个 Skill 硬依赖仓库文件、6 个被点名词条在词典里不存在、词条数过期、5 组触发词互撞。审阅报告见 `docs/SKILL_REVIEW_20261106.md`。

### 改法
| 类别 | 改动 |
|---|---|
| 包形态 | 8 个目录 `git mv` 进 `skill/skills/`；新增 `.codebuddy-plugin/plugin.json`（对齐已上架包 `a-share-analysis` 字段）、`README.md`（上架页文案 + 8 技能路由表）、`LICENSE`；新增 `references/routing.md` 处理 5 组触发词互撞 |
| 元数据 | 8 个 SKILL.md 全部补 `agent_created: true`；description 统一收敛为「做什么 + 何时用 + 2-3 个高辨识触发词」，去掉泛词（说人话）与撞车词（靠谱吗 / 提前还贷 / 增额寿 / 解读这段内容） |
| 词条真实性 | 缺失的 5 个词条**换成词典里真实存在的**：浮亏vs实亏→割肉（亏损卖出）、净值型理财→银行理财（净值型 / 预期收益型）、赎回踩踏→流动性风险、增额寿→增额终身寿险、长期资金→货币乘数；decision-mosaic 场景库 7 个同类问题一并换（租售比/折旧/地段/交易成本/配置比例/风险承受能力） |
| 过期数据 | 448 / 472 词条 → "1000+，以站点实时为准"（不再写死，避免每次 cron 都要改） |
| 失效路径 | `web/terms/14天期逆回购.html` → 包内 `templates/term-page-baseline.html`（34KB 基准页随包分发）；`../../docs/*` 删除；`~/.claude/skills/` → `~/.workbuddy/skills/` |
| 词条校验 | 新增 `scripts/sync-skill-term-index.py` 为 8 个 skill 各生成一份 `references/term-index.txt`（1115 条 / 50KB），SKILL.md 统一加「词条校验（输出前必做）」一节——这是原来最系统性的缺口：红线要求"词条必须存在"，但包里根本没有可查的东西 |
| 冗余清理 | 删 7 个 `.bak`（-148KB，占包 35%） |

### 门禁与验证
- `site-audit.py` 新增 4 项 skill 维度检查（plugin.json 齐备 / 索引与词库同步 / agent_created / 无仓库私有路径），24 → **31 项全 PASS**
- 新增 `scripts/check-skill-terms.py`：提取场景库、候选池、【最该先看】、【关键概念】、示例里的点名词条，逐个校验存在性——当前 **6 个 skill 提及 56 个词条，0 缺失**
- 8 个 skill 官方 `package_skill.py` 全部打包通过；plugin 包 226.8 KB / 29 文件
- `sync-skill-term-index.py` 已接入 `sync-site.py` 链路（词库一变就重刷，防漂移）

### 遗留（批 2）
- `question-probe` 第 2 步"每类产品 3-5 个必问问题"仍是空壳，需补 6 类清单
- `concept-combinator` 855 行超载，需拆 `references/template-s1..s6.md`
- 2 处红线/示例矛盾（combo-narrative "大概率下降" vs 不预测；symptom-lookup "不急着卖" vs 不给买卖结论）
- `daily-hotword` 无实时数据防线（可能编造当日热点）
- `generator` 待重构后上架（老板确认本轮不动）

---

## 2026-11-03 · 热搜榜 v2：只展示能落到词条的词（并与今日热词分工）

### 起因
老板反馈第一版热搜榜「不行，没法关联到词条」，并问是否和「今日热词」逻辑冲突。
复查确认：全网热榜里大量是新闻标题（「吉林省职工养老金计发基数出炉」），命不中词条 → 点击落到 `/?q=` 搜索页，等于点了没地方去。

### 改法（三层）
| 层 | 改动 |
|---|---|
| 数据 `/api/hot-search.js` | 改成两路：①**站内真实搜索/查词**（KV 里 7 天的 `word_lookup` / `search_submit` 聚合，这才是真正的「大家都在搜」）②全网热榜（百度/微博/头条 → 财经词根 + 负向过滤，**只当排序信号**）③`daily_hot` 补位；返回 `search / hot / daily` |
| 展示 `index.html` | 三路数据**先映射到词条再渲染**：标题精确 → 去括注 → 60+ 条别名表（养老金→社保养老金…）→ 互相包含；**映射不上的一律不显示**；每条都是 `/terms/xxx` clean URL，100% 可点进词条 |
| 静态兜底 | HTML 里 10 条链接改成真实词条链接（no-JS 也能直达，顺带抬高首页静态词条内链覆盖率） |

### 与「今日热词」的分工（回答冲突问题）
- **热搜 = 查词入口**：标题改「大家在搜的词条」，只出现词条，点进去就是词条页
- **今日热词 = 当天事件**：保留 5 条 + AI 解读 + 邮件订阅，说明文案改成「每天 5 条市场事件，点开让 AI 讲人话。只想查一个词，用上面的搜索框或热搜。」
- 两者不再展示同一批词（热搜走词条，热词走事件标题）

### 验证（本地 demo 载荷回放真实线上数据形态）
| 输入 | 落到词条 |
|---|---|
| 公积金怎么提（站内搜 7 次） | 住房公积金 |
| 房贷利率（5 次） | 房贷利率 / 首付比例 |
| 增额寿 | 增额终身寿险 |
| 黄金归国潮提速 | 黄金（避险资产） |
| A股羊字辈集体涨停 | A股 / H股 / 美股 / B股 |
| 随便乱打的词 | 丢弃（不渲染） |
- 10 条全部是 `terms/` 链接，无 `/?q=`；「换一批」正常轮换；meta 显示「站内搜 N 词 · 全网热榜 M 条 · 时间」

### 已上线（2026-11-03 15:47 起）
- 提交：`71f5e56` feat（热搜榜 v2 数据+展示）、`1c9e1fd` fix（去掉「热」角标、改颜色区分主次）、
  `7263a06` fix（不再借用 `daily_hot` 的词，避免与「今日热词」同屏重复）
- 线上实测 `/api/hot-search`：返回 `{ search: [], hot: [6 条], daily: [2 条] }`；
  首屏最终形态：**A股 / 黄金 / 养老金**（热榜映射）+ 可转债 / LPR / 最大回撤 / 国债逆回购 / ETF / 美联储 / 存款利率（兜底池），
  **10 条全是 `terms/` 链接**，且与下方「今日热词」（股票回购增持再贷款、AI算力…）不再重复
- `search` 目前为空：站内埋点刚上线、流量还小；等有真实搜索/查词数据后会自动顶到最前面（这本就是最该要的数据源）
- 超长词条名（「股票回购增持再贷款」）：老板要求「在词条位置内滚动展示」→ 已改成**格子内跑马灯**（`f6d60e1`）：
  运行时量 `scrollWidth - clientWidth`，放不下才滚；来回 alternate、时长按距离 3-8s；悬停/键盘聚焦暂停；
  `prefers-reduced-motion` 下关闭动画；字体加载完 / 窗口 resize 后重新量。
  实测 124px 内容塞进 76px 格子 → 位移 -48px、3s，短词不滚

## 2026-11-03 · 首页两处优化：热搜榜重做 + 7 场景改一屏轮播

### 起因
老板两条反馈：① 首屏那行小字「MANGOFOLIO · 投资词典」改成「把投资的词，翻译成人话」，副标里重复的那句删掉；「大家都在搜」只有一行、观感差，希望重新设计并**从互联网取热词**；② 7 个场景的卡片墙展示太差，要做成**一屏内滑动**（参考 Betterment 截图）：2s 自动轮播 + 定位，左边内容与操作，右边截图。

### 本轮改动
| 文件 | 改动 |
|---|---|
| `web/index.html` | 首屏：kicker 换句 + 副标去重；「大家都在搜」重做成**热搜榜**（2 行 × 5、排名、热标、换一批、实时更新时刻）；7 场景改成 **标签切换轮播**（单张面板、2s 自动、圆点定位、悬停/聚焦暂停、键盘 ←→、手机左右滑、`prefers-reduced-motion` 不自动播）；`entryLink()` 去 `.html`（P0-1 clean URL） |
| `web/api/hot-search.js`（新增） | 热词源：百度热搜 / 微博热搜 / 头条热榜（公开 JSON）→ 财经词根过滤 → 与 `daily_hot` 合并补齐 → KV 缓存 10 分钟；全失败返回 `ok:false`，前端保留静态兜底，不留白 |
| 前端匹配 | 热词→词条三级匹配：去括注后精确（「可转债（下有保底…）」→ 可转债）→ 热词含词条（取最长）→ 词条含热词（取最短）；命中直接进词条页，否则走 `/?q=` 搜索 |
| `web/terms/裸贷.html` | description 里嵌套英文双引号（`作"抵押"借`）导致 meta 解析为空 → 改「」，门禁最后 1 项转绿 |

### 数据 / 门禁
- 跑 `scripts/sync-site.py` 补齐：词条 1049 → 1083，ALL_ENTRIES / sitemap / llms / manifest 全部对齐
- `check-consistency.py` **10/10 PASS**；`site-audit.py` **27/27 PASS**（含 backfill 5 项、AIGC 头 0 个）

### 验收
- 轮播：2.4s 后自动切到下一张；点标签/圆点同步；键盘与手机滑动可用；桌面一屏装下（1440×900）
- 热搜：10 条，词条匹配率 **10/10**（含「房贷利率 → 房贷利率 / 首付比例」这类去括注命中）；「换一批」轮换正常
- 截图：`docs/review/2026-11-03/`

### 已上线（2026-11-03 15:40 前后，老板拍板后立即 push）
- 提交链（main）：
  - `b3be819` feat：热搜榜接互联网热榜 + 7 场景一屏轮播（含 sync-site 数据补齐 1049→1083、裸贷 description 引号修复）
  - `0e31422` fix：热搜词收口——裁新闻标题后半段 / 同前缀去重 / 短词优先
  - `5ed1550` fix：放宽收口——14 字上限、同前缀允许 2 条（实测从只剩 4 个词回到 7-9 个）
  - `cd04563` fix：词根去掉裸「AI」（改用「大模型」）
  - `ce18e20` fix：加非财经负向过滤（娱乐 / 体育 / 社会花边）
  - `710d438` 已被 amend 覆盖（仅修掉提交信息里的 BOM）
- 线上实测：`/api/hot-search` 返回 200，**能抓通国内热榜**（百度 / 微博 / 头条），
  返回形如 `A股 / 黄金归国潮提速 / 金银降温原油走高 / 吉林省职工养老金计发基数出炉 / 股票回购增持再贷款`；
  首页 `kicker / scene-slider / hero__trending` 三处均已生效
- 仍需观察：①热榜词质量随当天热榜波动，负向词表按需补；②`/api/hot-search` 响应带 `s-maxage=300`，
  **改词规则后必须升 `CACHE_KEY`**（现 v6），否则边缘缓存会继续吐旧词

## 2026-11-02 · SEO/GEO 深度体检 + 四批修复（门禁 27 项）

### 起因
用户反馈首页搜不到时弹出三块重复提示（橙色横幅 + 词条簇卡 + AI 提示词框），并要求做一次 SEO / GEO 深度体检。

### 本轮改动
| 文件 | 改动 |
|---|---|
| `web/index.html` | 搜索未命中提示去重：删橙色横幅与「复制提示词」框，加**顺子串兜底匹配**（「业绩基准」→「业绩比较基准」） |
| `docs/SEO_GEO深度体检报告_20261102.md`（新增） | 1044 URL 全量扫描 + 线上实测，P0×6 / P1×5，四批修复路线图 |
| `web/terms/*.html`（204 页） | description 补齐：6 页空值手工写、198 页 <20 字用「一句话」金句回填；**28 页 JSON-LD 因引号未转义整块失效**已修复 |
| `web/about.html`（新增） | E-E-A-T 信任页：我们是谁 / 三条编辑红线 / 来源与校订 / 免责 / 联系；AboutPage + Organization JSON-LD |
| 五个主页面 | 补齐 JSON-LD（WebSite+Organization / CollectionPage+DefinedTermSet / WebPage），此前 0 个 |
| `web/robots.txt` | 删 AI 水印行；补 AI 爬虫清单（OAI-SearchBot / PerplexityBot / Bytespider / Google-Extended 等 11 个） |
| `web/404.html`（新增） | 三条出路 + 8 个高频词条链接，noindex |
| `scripts/stamp-freshness.py`（新增） | 全站 dateModified + 可见「最后更新」；日期取 git 提交时间（坑 #36） |
| `scripts/generate-sitemap.py` | sitemap 补 lastmod（与 dateModified 同口径），新增 /about |
| `scripts/sync-site.py` | STEPS 扩到 8 步：接入 build-static-terms / normalize-urls / stamp-freshness |
| `web/.vercelignore` | 排除 5 个零引用 md 源目录与 3 个转储文本（4MB 草稿不再随站部署） |

### 门禁演进（调研回填闸门精神）
新增 3 项检查，24 → 27 项：词条页 description 非空（≥20 字）、主页面 JSON-LD 存在性、工作文件随站部署。

### 未完成
- `www.dictionary.mangofolio.com` 无 DNS 解析（需域名侧配置，代码改不了）
- 静态锚点体积：index/dictionary 靠「目录页阈值 600KB」豁免，真瘦身后需改路由
- cron 在途批次：提交时磁盘 1053 页 vs dictionary.json 1049 条，落库后跑 sync-site.py 即恢复

## 2026-10-31 · 审计收口 + 词库缺口补齐（995 → 1017）+ 同步链路加固

### 本轮改动
| 文件 | 改动 |
|---|---|
| `web/dictionary.json` | 995 → 1015（每日热词两批扩充）→ 1017（补社媒内容线发现的缺口「七日年化收益率」「业绩比较基准」） |
| `web/terms/七日年化收益率.html`（新增） | 第六篇：投资武器库 · 基金篇，4 卡（是什么/为什么重要/怎么用/常见坑） |
| `web/terms/业绩比较基准.html`（新增） | 第五篇：投资武器库 · 债券与固收篇，4 卡 |
| `scripts/add-term.py`（新增） | 手工补词条入口：以现网标准页为外壳做局部替换，避免重蹈旧生成器的绝对 URL + .html 后缀；含 related slug 存在性校验、dictionary.json 行尾保留 |
| `scripts/strip-aigc-metadata.py` | 修「一跑多出 103 个噪声 diff」：记录并还原行尾与末尾换行；并排入 sync-site 链路第 0 步 |
| `scripts/sync-site.py` | STEPS 扩为 7 步，把 AIGC 清理排在最前 |
| `web/index.html` / `web/dictionary.html` / `sitemap.xml` / `llms.txt` / `manifest.json` | 全链路同步产物（`python scripts/sync-site.py` 一条命令） |

### 守门状态
- `check-consistency.py`：10/10 PASS（terms=1017 / manifest=1017 / llms=1017 / 断链 0 / sitemap 双向一致 / ALL_ENTRIES 同步）
- `site-audit.py`：24/24 PASS，0 WARN 0 FAIL（perf / brand / a11y / seo / backfill 5/5 / hygiene 2/2）

### 未完成（下一轮优先）
1. **存量 31 页字面 `**` 未修**（详见 PITFALLS #32）：CRS/FATCA/鸵鸟效应/拖延症 等外部生成器产出的词条页，正文把 `**加粗**` 原样渲染；新补词条已规避，存量待批量修 + site-audit 补检查。
2. **外部生成器仍活跃**：19:47 往 `docs/scenarios/场景-看新闻-20261030.md`、`docs/specs/信源抓取管线设计.md` 又注入了 AIGC 头（已清）。这两份文件本身是 untracked 外部产物，是否纳入本仓待确认。
3. **社媒内容线**（`docs/投资词典_社媒内容线方案.md`）方案已齐（四周排期 + 首批 10+5 选题），尚未开写开排。

### 卡点
- 无代码卡点。外部生成器的注入行为只能事后清理，根治需要找到并停掉它的模板（不在本仓）。

---

## 2026-10-29 · M2 三页改版（首页 / 全部词条 / 使用指南）

### 背景
首页 M2 改版"做得太差"：六屏全是纯白底只靠 1px 分隔线，7 张场景卡直接套用 Betterment 原始色板（蓝/紫/金/青/红），还把外来令牌文件 `web/css/betterment-tokens.css` 引进站点（且 untracked，clone 后样式会塌）。

### 本轮改动
| 文件 | 改动 |
|---|---|
| `web/css/site.css`（新增） | 三页共用外壳：色带（`.band--base/paper/mango/grey/dark`）、容器、页头、页脚、区块头、按钮、卡片、侧边目录、代码块、移动端断点、reduced-motion |
| `web/index.html` | 重写首屏：6 个色带（暖白 hero → 纸色热词 → 芒果 7 场景 → 白 三步 → 墨色初心 → 纸色页脚）；7 场景改 3 列网格 + 跨列 CTA（不再横向滚动藏 2 张）；删除外来色板；信任行数字改读 `ALL_ENTRIES` |
| `web/dictionary.html` | 重做：mango 页头 + sticky 工具条 + 左「22 篇章」sticky 目录 + 右逐章交替底色；924 条两列网格；搜索高亮 / 章节筛选 / 折叠 / 滚动高亮 / `/` 聚焦 / URL 同步 `?q=` |
| `web/guide.html` | 重做：mango 页头 + 白「先装 Skill」（三步 + 墨底命令块）+ 暖灰「8 个场景」（左 sticky 目录 + 右逐条：提示词一键复制 / 配套 Skill / 心法）+ 纸色「知识库入口 + 合规红线」 |
| `docs/specs/三页改版设计规格.md`（新增） | 色带表 / 三页信息架构 / 组件清单 / 硬规则 / 验收标准 |
| `docs/reference/betterment-tokens.css`（移动） | 外来参考包移出 `web/css/`，只作结构参考，不进站点 |

### 数据 / 门禁修复
- `ALL_ENTRIES` 914 → 924（`sync_all_entries.py`）：修掉首页 10 个新词条搜不到
- `sitemap.xml` 914 → 924，并补 `/dictionary`、`/guide` 两个静态页（`generate-sitemap.py` 扩展后重建）
- `manifest.json` 914 → 924；`llms.txt` 914 → 924，另补 62 条缺失词条 + 词库/指南入口
- `check-consistency.py`：**10/10 PASS**（改前 6 PASS / 4 FAIL）

### 验证
- 三页 390px 真视口（iframe）横向溢出 = 0；三页页头/页脚同源一致（导航 5 项 + 随机一词）
- 词库页：924 条、22 篇章、TOC 22 链接死锚点 0、搜索「可转债」命中 3 条、章节筛选后仅 1 章可见
- 指南页：8 场景 / 8 条提示词原文一致 / 9 个复制按钮 / TOC 8 死锚点 0
- 验收截图：`docs/review/2026-10-29/`

### 下一步（待批）
- **git commit + push 等老板拍板**：push 会触发 Vercel 重新部署，直接影响线上站
- 概念关系链 P2 / ima 全量同步：仍按原计划后置


## 2026-09-22 · neat-freak 审计 + 一致性收尾（品牌 v1.0 push 后）

### 修复（本轮）
| # | 问题 | 修复 |
|---|---|---|
| 1 | 214 个词条页的微博分享链接仍指向旧域名 `investbuddy.com` | 全量替换为 `dictionary.mangofolio.com` + 写盘回读校验（残留 0） |
| 2 | `manifest.json` / `llms.txt` 计数 `461` ≠ 实际 472 页 | 统一为 **472** |
| 3 | `sitemap.xml` 仅 439 个词条 URL，缺 33 页 | `scripts/generate-sitemap.py` 同源重建 → 472 + 首页，双向差集 0 |
| 4 | 页内断链 6 处（链接用了斜杠版文件名） | 改为下划线归一化文件名；复验断链 = 0 |
| 5 | 首页内嵌 `ALL_ENTRIES` 461 ≠ dictionary 473（11 条搜不到） | `scripts/sync_all_entries.py` 同步 → 473，缺/多 = 0 |
| 6 | 篇章名「第九篇…市场情绪与风险」与「…风险篇」并存（篇章数 23 ≠ 首页声称 22） | `dictionary.json` 统一为「…风险篇」→ 22 篇 |
| 7 | 文档数字漂移（AGENTS / README / PROJECT_GOALS / HANDOFF / PROGRESS 写 213 · 461 · 旧 commit） | 统一为 472；HANDOFF 现役化、旧结论标注作废 |

### 新增
- `scripts/check-consistency.py` — 提交前门禁：计数一致性 / id·slug·filename 唯一性 / 页内断链 / sitemap 覆盖 / 旧域名残留 / ALL_ENTRIES 同步
- `scripts/generate-sitemap.py` — sitemap 由 `dictionary.json` 同源生成（禁止手改）
- `docs/PITFALLS.md` 新增 #20-#25（分享链接旧域名、批量空转、计数漂移、sitemap 脱节、ALL_ENTRIES 不同步、`.bak` 被跟踪）

### 未修（待拍板）
- `dictionary.json` 去重「信用卡」+ id 352/353 撞号（473 → 472）
- 清理候选：tracked `.bak` 5 个、`docs/prod_*.md.md` 3 个、根目录 `task6-*.ps1` 6 个、磁盘 `.bak*` 492 个

---

## 2026-09-21 → 2026-09-22 · 品牌视觉 v1.0 全量落地（Wave 2 + 存量页 + 数据层 + 令牌集中化）

### 背景
Wave 1 只覆盖首页与模板；本阶段把 v1.0 推到入口层（Skill）、模板层、存量词条页、数据层，并补一份令牌速查文档收口"令牌散落多处、无唯一速查"的问题。

### 各层落地
| 层 | 改动 | 文件 |
|---|---|---|
| 入口层 | SKILL.md 写入品牌视觉硬约束 + 产出前自检清单；HANDOFF 修正会误导后续 agent 的旧结论 | `skill/invest-dictionary-generator/SKILL.md`、`docs/HANDOFF.md` |
| 模板层 | 两个词条模板切 Token 体系：字体链补 emoji 段、圆角走 `--mf-radii-*`、页脚单次注入、内联硬编码色改 `:root` 变量 | `skill/.../templates/term-page.html`、`term-page-regular.html` |
| 存量页 | `web/terms` 459 个词条页品牌 sweep（朱砂红 / 米色 rgba / 老国风橙 / 楷体字面清零）；删除 1 个重复页 `资产 _  负债.html` | `web/terms/*.html` |
| 数据层 | 词条同步脚本修正；manifest 的 theme_color / background_color 切 v1.0 值 | `scripts/sync_all_entries.py`、`web/manifest.json`、`web/llms.txt` |
| 首页 | 补 `:root --accent`，修复 hero 主按钮隐形 | `web/index.html` |
| 令牌文档 | 新增集中速查 `docs/design-tokens.md` | `docs/design-tokens.md` |
| 图文线 | 08-每日热词图文曾改品牌暖白底，**2026-09-22 按偏好回滚**为原暖灰宣纸底（`#F7F5F2→#EFEAE2`） | 仓库外 `D:\ANT\...\08-每日热词图文\main.py` |

### 令牌文档（新增）
`docs/design-tokens.md` 汇总：品牌基调 5 条、色彩（背景 / 文字 / 描边 / 图表 / 橙阶）、排版（字体栈 / 字号 / 字重）、间距尺寸圆角阴影、组件令牌、hero 令牌、暗色模式、落地对象与例外、落地自检清单。权威源仍为 `web/css/mangofolio-tokens-v09.css`。

### 数据一致性（2026-09-22 neat-freak 收尾后）
- ✅ 计数：`manifest.json`（1 处）、`llms.txt`（2 处）461 → **472**；首页内嵌 `ALL_ENTRIES` 461 → **473**（`scripts/sync_all_entries.py`）
- ✅ `sitemap.xml` 重建：439 → **472** 词条 URL + 首页（补齐 33 页缺口）
- ✅ 页内断链 6 处修复（斜杠版 → 下划线版）
- ✅ 篇章笔误统一：「第九篇：读懂指标 · 市场情绪与风险」→「…风险篇」，篇章数 23 → **22**（与首页一致）
- ⏳ **待批**：`dictionary.json` **473 条**含重复「信用卡」（同 slug 同 filename）+ **id 352/353 撞号**；去重后应为 **472** 条（删哪条需你拍板）

---

## 2026-09-19 → 2026-09-20 · 首页品牌对齐 v1.0 · **Wave 1 ✅ 完成（9/9 tasks）**

### 背景
dictionary 是 mangofolio 生态里**唯一未对齐** v1.0 的站——iAsk / fintools / brain 都已 v1.0，dictionary 还停留在朱砂红 + 宣纸 + 楷体国风老体系。BRAND_AUDIT 完成（35 分符合度）。开始三波对齐改造。

### 文档
- spec: `docs/superpowers/specs/2026-09-19-homepage-v1-design.md`
- plan: `docs/superpowers/plans/2026-09-19-homepage-v1.md`
- cron 验证: `docs/superpowers/specs/2026-09-20-wave1-cron-verify.md`
- BRAND_AUDIT: `docs/BRAND_AUDIT_2026-09-19.md`
- HANDOFF: `docs/HANDOFF.md`

### 已完成（9/9 · Wave 1 闭环）
| Task | 改动 | Commits |
|---|---|---|
| 1. 引入 v09.css | web/css/mangofolio-tokens-v09.css（从 OPC OS 拷贝） | fd42597 |
| 3. index.html :root 改 v1.0 | `--paper` / `--cinnabar` / `--ink` 等 6 个变量映射到 var(--mf-colors-*)；line 478 inline hover 也修复 | cf00075 + 0b22932 |
| 4. term-page-regular.html v1.0 | 7 :root vars + 11 font-family + 10 borders + 6 cinnabar + 4 card-bg + 30+ legacy hex 全清；grep = 0 | e307f1c + c2659c3 |
| 5. term-page.html v1.0（**真 cron 模板**）| 同 Task 5 sweep | 243a667 |
| 6. **redo** sed 446 terms（扩范围）| plan 14 模式太窄；扩到 ~40 模式覆盖米色 rgba（5 类）/ 老国风橙（#e8784a #d4745c）/ 楷体字面（含 unicode codepoint + HTML-encoded inline style 残段）/ 朱砂红 rgba（#C43A31 rgba）/ 米色卡面 (#fdfaf4) / 米色文字 (#4a4035 等)；脚本 scripts/brand-sweep.pl 沉淀 | d87a66e |
| 7. **redo** manifest + index.html sweep（同扩范围）| manifest.json `theme_color`→#F97316、`background_color`→#FFFFFF；index.html 全文件 + 446 terms 一次性扩 sweep；grep 全 4 类残留 = 0；amend 后 `0122524` | 0122524（amend from 07bcd62）|
| 8. cron 模板验证 | one-shot 渲染 `term-page-regular.html` × 2 个 placeholder，验证产物 grep = 0 残留；模板 v1.0 化干净，下次 cron 自动合规 | 5ba03ed |
| 9. Wave 1 收尾 | 本表 + HANDOFF + PITFALLS 同步；commit 待 push | (本 commit) |

### Wave 1 终验（grep = 0）
- 朱砂红 hex + rgba（#C43A31 / rgba(196,58,49,*) / rgba(184,34,30,*)）：0
- 米色 rgba（rgba(180,160,130,*) / rgba(180,155,120,*) / rgba(230,215,190,*) / rgba(220,205,175,*) / rgba(160,140,110,*)）：0
- 老国风橙（#e8784a / #d4745c / rgba(232,120,74,*)）：0
- 楷体 / 仿宋 / KaiTi / FangSong / STFangsong / STKaiti（含 HTML-encoded inline 残段）：0
- theme-color：全站 ~451 处均为 `#F97316`

### 关键 cron 路径修正
之前以为 `batch_fill_1000.py` 是 cron，实际 cron 是 **Marvis 11_1_0.yaml**，直接读 `templates/term-page.html`（hot-word 模板）。Task 5 已改 v1.0，下次 cron 产出就是新体系（Task 8 验证确认）。

### 沉淀工具
- `scripts/brand-sweep.pl`（永久）— v1.0 brand sweep，支持单目录 / 递归（`web` 或 `web/terms`），覆盖米色/楷体/老国风/朱砂红 rgba/HTML-encoded inline 残段，加 emoji 字体。
- `scripts/task6-extended-sweep.pl`（已删除，被 brand-sweep.pl 取代）

### 工作区状态
- 本地 ahead origin/main by 5 commits（Task 6 redo + Task 7 redo + Task 8 + 之前 3）
- 待 push（Wave 1 push 是 gate R3，等用户批）
- docs/terms-md/ 10 文件 pending（cron AIGC 元数据 housekeeping，**不在 wave 1 scope**，下次单独 commit）
- *.bak-* 备份按 plan Task 6 Step 6 建议保留 7 天后清理
- index.html line 163 `.entry-grid` 折叠动画（max-height + padding）：impeccable layout-transition hook 报 layout thrash；**false positive**（accordion 折叠合理需要 max-height），defer 到 Wave 2 Task 12 按 grid-template-rows 0fr/1fr 重构

### 下一步（Wave 2/3）
- Wave 2（Tasks 10-14）：Google Fonts + emoji 字体链 + 卡面圆角 + footer 重做
- Wave 3（Tasks 15-17）：暗色模式 + 涨红跌绿 + 终验

---

## 2026-09-19 · 知识卡片 v3

### 改动
- `web/js/knowledge-card.js` — 整个 `buildCard()` 重写为 v3
  - 主色朱砂红 `#C43A31` → 芒果橙 `#F97316`（v1.0 严禁色移除）
  - 底色羊皮纸 `#f5efe0` → 纯白 `#FFFFFF`
  - 字体链 `"PingFang SC","Microsoft YaHei"` → Noto Serif SC 主导（中文衬线）
  - 字号 1242px 宽（朋友圈封面标准），高度自适应（最小 1500）
  - 加 Eyebrow 眉题 + En-title Fraunces italic + 80% 宽 2px 橙条
  - 章节序号移除；章节间分隔：橙色 4px 短条 → 暖墨 12% 50% 虚线 dashed 6px
  - 字体链补 emoji 3 段
  - 底部距底 40px 留白 + URL 右对齐

### 验证
- 4 个抽样词条页强刷 + 生成 PNG + 视觉清单逐项核对
- 全 438 个 terms 页共用同一份 JS

## 2026-09-10 · 埋点 SDK 引入

按 OPC OS 事实标准核对，invest-dictionary **此前 0 埋点**。

### 改动
- `web/js/tracker.js`（新增）— 与 invest-tools 同源的零依赖 SDK
- `web/index.html`：引入 `/js/tracker.js`

## 2026-08-12
每日热词持续产出；一鱼多吃（T2-T7）落地；222 词条完成；邮箱订阅 E8。

## 2026-10-19 · 二期：概念串联 Skill 上线（投顾工作台）

### 背景

一期解决了"有 472 个词条，能逐个查"。但用户拿到一段复杂内容（央行数据、政策、事件、异动、财报、个人决策）时，仍然不知道怎么把多个词条**串成一条线**给客户 / 朋友讲清楚。

二期把这个"组合应用"沉淀为可复用方法论——`invest-dictionary-concept-combinator` skill，让 AI 把一段复杂内容自动拆成 3-5 个核心词条，沿着因果链串成 6 屏叙事，输出客户能看懂的网页。

### 定位

不是 generator 的"另一个 skill"，而是 generator 的**姐妹 skill**：

| Skill | 输入 | 输出 |
|---|---|---|
| `invest-dictionary-generator`（一期）| 一个词条名（"M1""剪刀差"）| 单个词条 markdown + HTML |
| `invest-dictionary-concept-combinator`（二期）| 一段复杂内容（数据/事件/政策/异动/财报/决策）| 3-5 个词条串成的 6 屏叙事网页 |

### 交付（这次）

| 项 | 路径 |
|---|---|
| SKILL 方法论 | `skill/invest-dictionary-concept-combinator/SKILL.md` |
| HTML 模板 | `skill/invest-dictionary-concept-combinator/templates/narrative-page.html` |
| Markdown 草稿骨架 | `skill/invest-dictionary-concept-combinator/templates/narrative-outline.md` |
| Q3 worked example | `skill/invest-dictionary-concept-combinator/examples/q3-2026.html` |
| Q3 方法论回放 | `skill/invest-dictionary-concept-combinator/examples/q3-2026.md` |

### 6 模板系统（S1-S6）

| 模板 | 起点 | 核心动作 | 状态 |
|---|---|---|---|
| S1 宏观数据 | 数字 | 概念提取 3-5 | **完整 + Q3 worked example** |
| S2 事件解读 | 反直觉事实 | 传导链 ≤4 步 | 骨架 |
| S3 政策解读 | 政策与钱包连接点 | 逐条翻译 | 骨架 |
| S4 市场异动 | 情绪降温 | 短因/长逻 + 历史对照 | 骨架 |
| S5 公司财报 | 数字 vs 股价反差 | 预期差 + 利润质量 | 骨架 |
| S6 个人决策 | 你妈说…你朋友说… | 变量拆解 3-4 个 | 骨架 |

骨架内容已写齐（角色 / 输入 / 处理流程 / 六屏结构 / 质量标准 / 输出格式），worked example 待续。后续按用户需求逐模板补 worked example。

### Spec 来源

- 第一版（方法论雏形）：`docs/specs/概念组合应用.txt`（5000+ 行 LLM 对话残留里提炼）
- 第二版（投顾定位）：`docs/specs/投顾写文工作台.txt`（3400+ 行 6 模板骨架）

### 品牌视觉一致性

Q3 HTML 示例 已 grep 验证（本地）：
- 0 处 #C43A31 老朱砂红
- 0 处老米色 rgba
- 0 处老国风橙 #e8784a/#d4745c
- 0 处楷体/仿宋/KaiTi/FangSong
- 4 处 emoji 字体段（CSS variables 中）
- border-radius 全用 var(--mf-radius-*) 引用，0 处硬编码
- footer.mangofolio-nav 仅 1 处 <footer> 注入
- UTF-8 round-trip clean

### 下一步

- 公众号续篇（基于 Q3 example 改写）—— 任务列表另列
- 投顾工作台 HTML 工具（2000+ 行 form+iframe 生成器）—— 当前**不在范围**，按用户决定未来是否集成到 skill
- S2-S6 各补 worked example —— 按用户决定逐个补
- Wave 3（暗色 + 语义色）/ dictionary.json 去重 —— 一期遗留，与本期独立

### 待批

- 二期内容是否推 origin/master？push 会触发 Vercel 重新部署（注意：本次仅 skill/ 改动不部署 web/，但仍要确认是否推送）
- Q3 worked example 是否直接 publish 到 `dictionary.mangofolio.com/narratives/q3-2026.html`？（需另开一个 web/ 提交流程，先不入库）

---

## 待办（一期遗留 + 二期新增）

### 一期遗留（仍 pending）

- [x] **Wave 1 push gate**（2026-09-22 放行，随本 commit 入库）
- [x] docs/terms-md cron housekeeping commit（2026-09-22 单独 commit）
- [x] Wave 2 推进（字体 + 圆角 + footer）
- [x] **数据一致性修正**（2026-09-22）：manifest / llms 461 → 472；sitemap 补齐 33 页；断链 6 处；ALL_ENTRIES 同步 473；篇章笔误统一
- [ ] **待拍板**：`dictionary.json` 去重「信用卡」+ 修正 id 352/353 撞号（473 → 472）
- [ ] 清理候选（待批）：tracked `.bak` 5 个 / `docs/prod_*.md.md` 3 个 / `task6-*.ps1` 6 个 / 磁盘 `.bak*` 492 个
- [ ] Wave 3 推进（暗色 + 语义色）
- [x] neat-freak 6 面审计 + 终验（2026-09-22）

### 二期新增（Concept Combinator 上线）

- [x] SKILL.md 初稿（11 节，~860 行，6 模板架构）
- [x] templates/narrative-page.html（v1.0 brand-token 兼容）
- [x] templates/narrative-outline.md（Markdown 草稿骨架）
- [x] examples/q3-2026.html（5 概念 + 6 屏 + ASCII 流程图 + 行动清单）
- [x] examples/q3-2026.md（方法论三阶段回放）
- [x] 本地验证（HTML 标签平衡 / UTF-8 round-trip / 品牌色 grep 全 OK）
- [x] PROGRESS.md + HANDOFF.md 同步
- [ ] git commit + push（等用户批）
- [ ] 公众号续篇（基于 Q3 example）

*（内容由AI生成，仅供参考）*
