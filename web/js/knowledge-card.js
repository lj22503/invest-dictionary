/* 投资词典 Invest Dictionary - 分享卡与知识长图
 * 纯前端 canvas，零外部依赖（内置 QR 编码器）。
 *
 * v4（2026-12-31）：
 *   - 分享卡升到 1080×1920，要点可容纳更多、说明行数更多
 *   - 底部名片区右侧加二维码，指向当前词条（带 ?s=qr 来源参数）
 *   - 署名改为 MangoFolio 出品 · invest for everyone
 *   - 卡片入口挪到页面头部 .share-bar，与微信/微博/复制链接并排
 *   - 长图能力保留
 */
(function () {
  'use strict';
  if (window.__dictShareCardLoaded) return;
  window.__dictShareCardLoaded = true;

  var SERIF = '"Noto Serif SC","Source Han Serif SC","Songti SC","SimSun",serif';
  var UI = '"Inter","PingFang SC","Microsoft YaHei","Segoe UI",sans-serif';
  var C = {
    ink: '#241610',
    body: '#3A332C',
    weak: '#8A7D70',
    orange: '#F97316',
    orangeDark: '#E05E0A',
    line: 'rgba(36,22,16,0.10)',
    lineStrong: 'rgba(36,22,16,0.18)'
  };
  var SITE = 'https://dictionary.mangofolio.com';

  // ================= 二维码（byte mode / 纠错 M / 版本 1-10 / 无依赖） =================
  var QR = (function () {
    var EXP = [], LOG = [];
    (function () {
      var x = 1;
      for (var i = 0; i < 255; i++) {
        EXP[i] = x;
        LOG[x] = i;
        x <<= 1;
        if (x & 0x100) x ^= 0x11D;
      }
      for (var j = 255; j < 512; j++) EXP[j] = EXP[j - 255];
    })();

    function mul(a, b) {
      if (a === 0 || b === 0) return 0;
      return EXP[LOG[a] + LOG[b]];
    }

    // 生成多项式（高次到低次），g = (x + a^0)(x + a^1)...(x + a^(n-1))
    function genPoly(n) {
      var g = [1];
      for (var i = 0; i < n; i++) {
        var ng = [];
        for (var k = 0; k <= g.length; k++) ng.push(0);
        for (var j = 0; j < g.length; j++) {
          ng[j] ^= g[j];                    // 乘以 x
          ng[j + 1] ^= mul(g[j], EXP[i]);   // 乘以 a^i
        }
        g = ng;
      }
      return g;
    }

    function ecc(data, n) {
      var g = genPoly(n);
      var res = data.slice();
      for (var k = 0; k < n; k++) res.push(0);
      for (var i = 0; i < data.length; i++) {
        var coef = res[i];
        if (coef !== 0) {
          for (var j = 0; j < g.length; j++) res[i + j] ^= mul(g[j], coef);
        }
      }
      return res.slice(data.length);
    }

    // 纠错等级 M 的块结构：[ [块数, 每块数据码字] , ... ]
    var VER = {
      1:  { ecc: 10, blocks: [[1, 16]] },
      2:  { ecc: 16, blocks: [[1, 28]] },
      3:  { ecc: 26, blocks: [[1, 44]] },
      4:  { ecc: 18, blocks: [[2, 32]] },
      5:  { ecc: 24, blocks: [[2, 43]] },
      6:  { ecc: 16, blocks: [[4, 27]] },
      7:  { ecc: 18, blocks: [[4, 31]] },
      8:  { ecc: 22, blocks: [[2, 38], [2, 39]] },
      9:  { ecc: 22, blocks: [[3, 36], [2, 37]] },
      10: { ecc: 26, blocks: [[4, 43], [1, 44]] }
    };
    var CAP = { 1: 14, 2: 26, 3: 42, 4: 62, 5: 84, 6: 106, 7: 122, 8: 152, 9: 180, 10: 213 };
    var ALIGN = {
      1: [], 2: [6, 18], 3: [6, 22], 4: [6, 26], 5: [6, 30],
      6: [6, 34], 7: [6, 22, 38], 8: [6, 24, 42], 9: [6, 26, 46], 10: [6, 28, 50]
    };

    function utf8(s) {
      var out = [];
      for (var i = 0; i < s.length; i++) {
        var c = s.charCodeAt(i);
        if (c < 0x80) out.push(c);
        else if (c < 0x800) { out.push(0xC0 | (c >> 6), 0x80 | (c & 0x3F)); }
        else if (c >= 0xD800 && c <= 0xDBFF) {
          var c2 = s.charCodeAt(++i);
          var cp = 0x10000 + ((c - 0xD800) << 10) + (c2 - 0xDC00);
          out.push(0xF0 | (cp >> 18), 0x80 | ((cp >> 12) & 0x3F), 0x80 | ((cp >> 6) & 0x3F), 0x80 | (cp & 0x3F));
        } else {
          out.push(0xE0 | (c >> 12), 0x80 | ((c >> 6) & 0x3F), 0x80 | (c & 0x3F));
        }
      }
      return out;
    }

    function bchDigit(d) { var n = 0; while (d !== 0) { n++; d >>>= 1; } return n; }

    function bchTypeInfo(d) {
      var G15 = 0x537, MASK = 0x5412;
      var v = d << 10;
      while (bchDigit(v) - bchDigit(G15) >= 0) v ^= G15 << (bchDigit(v) - bchDigit(G15));
      return ((d << 10) | v) ^ MASK;
    }

    function bchTypeNumber(d) {
      var G18 = 0x1F25;
      var v = d << 12;
      while (bchDigit(v) - bchDigit(G18) >= 0) v ^= G18 << (bchDigit(v) - bchDigit(G18));
      return (d << 12) | v;
    }

    function maskBit(m, r, c) {
      switch (m) {
        case 0: return (r + c) % 2 === 0;
        case 1: return r % 2 === 0;
        case 2: return c % 3 === 0;
        case 3: return (r + c) % 3 === 0;
        case 4: return (Math.floor(r / 2) + Math.floor(c / 3)) % 2 === 0;
        case 5: return ((r * c) % 2) + ((r * c) % 3) === 0;
        case 6: return (((r * c) % 2) + ((r * c) % 3)) % 2 === 0;
        case 7: return (((r * c) % 3) + ((r + c) % 2)) % 2 === 0;
      }
      return false;
    }

    function buildMatrix(ver, size, data, mask) {
      var mod = [];
      for (var r = 0; r < size; r++) {
        var row = [];
        for (var c = 0; c < size; c++) row.push(null);
        mod.push(row);
      }
      function set(r, c, v) {
        if (r < 0 || r >= size || c < 0 || c >= size) return;
        mod[r][c] = v ? 1 : 0;
      }

      function finder(r0, c0) {
        for (var dr = -1; dr <= 7; dr++) {
          for (var dc = -1; dc <= 7; dc++) {
            var on = 0;
            if (dr >= 0 && dr <= 6 && dc >= 0 && dc <= 6) {
              on = (dr === 0 || dr === 6 || dc === 0 || dc === 6 || (dr >= 2 && dr <= 4 && dc >= 2 && dc <= 4)) ? 1 : 0;
            }
            set(r0 + dr, c0 + dc, on);
          }
        }
      }
      finder(0, 0);
      finder(0, size - 7);
      finder(size - 7, 0);

      for (var i = 8; i < size - 8; i++) {
        var bit = (i % 2 === 0) ? 1 : 0;
        set(6, i, bit);
        set(i, 6, bit);
      }

      var ap = ALIGN[ver] || [];
      for (var a = 0; a < ap.length; a++) {
        for (var b = 0; b < ap.length; b++) {
          var cr = ap[a], cc = ap[b];
          if (mod[cr][cc] !== null) continue;   // 与定位图案重叠的跳过
          for (var dr2 = -2; dr2 <= 2; dr2++) {
            for (var dc2 = -2; dc2 <= 2; dc2++) {
              var on2 = (Math.abs(dr2) === 2 || Math.abs(dc2) === 2 || (dr2 === 0 && dc2 === 0)) ? 1 : 0;
              set(cr + dr2, cc + dc2, on2);
            }
          }
        }
      }

      set(size - 8, 8, 1);   // 固定暗模块

      // 格式信息（纠错等级 M = 00）
      var info = bchTypeInfo((0 << 3) | mask);
      for (var i2 = 0; i2 < 15; i2++) {
        var v = (info >> i2) & 1;
        if (i2 < 6) mod[i2][8] = v;
        else if (i2 < 8) mod[i2 + 1][8] = v;
        else mod[size - 15 + i2][8] = v;

        if (i2 < 8) mod[8][size - i2 - 1] = v;
        else if (i2 < 9) mod[8][15 - i2 - 1 + 1] = v;
        else mod[8][15 - i2 - 1] = v;
      }
      mod[size - 8][8] = 1;

      // 版本信息（v7 起）
      if (ver >= 7) {
        var vinfo = bchTypeNumber(ver);
        for (var i3 = 0; i3 < 18; i3++) {
          var vb = (vinfo >> i3) & 1;
          mod[Math.floor(i3 / 3)][(i3 % 3) + size - 11] = vb;
          mod[(i3 % 3) + size - 11][Math.floor(i3 / 3)] = vb;
        }
      }

      // 数据放置（之字形）
      var idx = 0, bitIdx = 7, row2 = size - 1, inc = -1;
      for (var col = size - 1; col > 0; col -= 2) {
        if (col === 6) col--;
        while (true) {
          for (var t = 0; t < 2; t++) {
            var cc2 = col - t;
            if (mod[row2][cc2] === null) {
              var dark = false;
              if (idx < data.length) dark = ((data[idx] >> bitIdx) & 1) === 1;
              if (maskBit(mask, row2, cc2)) dark = !dark;
              mod[row2][cc2] = dark ? 1 : 0;
              bitIdx--;
              if (bitIdx < 0) { idx++; bitIdx = 7; }
            }
          }
          row2 += inc;
          if (row2 < 0 || row2 >= size) { row2 -= inc; inc = -inc; break; }
        }
      }

      return mod;
    }

    function penalty(m, size) {
      var s = 0, r, c;
      for (r = 0; r < size; r++) {
        var run = 1;
        for (c = 1; c < size; c++) {
          if (m[r][c] === m[r][c - 1]) { run++; if (run === 5) s += 3; else if (run > 5) s += 1; }
          else run = 1;
        }
      }
      for (c = 0; c < size; c++) {
        var run2 = 1;
        for (r = 1; r < size; r++) {
          if (m[r][c] === m[r - 1][c]) { run2++; if (run2 === 5) s += 3; else if (run2 > 5) s += 1; }
          else run2 = 1;
        }
      }
      for (r = 0; r < size - 1; r++) {
        for (c = 0; c < size - 1; c++) {
          var v = m[r][c];
          if (v === m[r][c + 1] && v === m[r + 1][c] && v === m[r + 1][c + 1]) s += 3;
        }
      }
      var pat = [1, 0, 1, 1, 1, 0, 1, 0, 0, 0, 0];
      var pat2 = [0, 0, 0, 0, 1, 0, 1, 1, 1, 0, 1];
      function hit(arr, from) {
        var okA = true, okB = true;
        for (var k = 0; k < 11; k++) {
          if (arr[from + k] !== pat[k]) okA = false;
          if (arr[from + k] !== pat2[k]) okB = false;
        }
        return okA || okB;
      }
      for (r = 0; r < size; r++) {
        for (c = 0; c <= size - 11; c++) if (hit(m[r], c)) s += 40;
      }
      for (c = 0; c < size; c++) {
        var colArr = [];
        for (r = 0; r < size; r++) colArr.push(m[r][c]);
        for (r = 0; r <= size - 11; r++) if (hit(colArr, r)) s += 40;
      }
      var dark = 0;
      for (r = 0; r < size; r++) for (c = 0; c < size; c++) dark += m[r][c];
      var pct = dark * 100 / (size * size);
      s += Math.floor(Math.abs(pct - 50) / 5) * 10;
      return s;
    }

    function encode(text) {
      var bytes = utf8(text);
      var ver = 0;
      for (var v = 1; v <= 10; v++) { if (bytes.length <= CAP[v]) { ver = v; break; } }
      if (!ver) return null;

      var info = VER[ver];
      var totalData = 0;
      info.blocks.forEach(function (b) { totalData += b[0] * b[1]; });

      var bits = [];
      function push(val, len) { for (var i = len - 1; i >= 0; i--) bits.push((val >> i) & 1); }
      push(4, 4);
      push(bytes.length, ver < 10 ? 8 : 16);
      for (var i = 0; i < bytes.length; i++) push(bytes[i], 8);
      push(0, Math.min(4, totalData * 8 - bits.length));
      while (bits.length % 8) bits.push(0);

      var dc = [];
      for (var i2 = 0; i2 < bits.length; i2 += 8) {
        var v2 = 0;
        for (var j = 0; j < 8; j++) v2 = (v2 << 1) | bits[i2 + j];
        dc.push(v2);
      }
      var pads = [0xEC, 0x11], pi = 0;
      while (dc.length < totalData) dc.push(pads[pi++ % 2]);

      var dataBlocks = [], eccBlocks = [], off = 0;
      info.blocks.forEach(function (b) {
        for (var k = 0; k < b[0]; k++) {
          var blk = dc.slice(off, off + b[1]);
          off += b[1];
          dataBlocks.push(blk);
          eccBlocks.push(ecc(blk, info.ecc));
        }
      });

      var final = [];
      var maxLen = 0;
      dataBlocks.forEach(function (b) { if (b.length > maxLen) maxLen = b.length; });
      for (var i3 = 0; i3 < maxLen; i3++) {
        dataBlocks.forEach(function (b) { if (i3 < b.length) final.push(b[i3]); });
      }
      for (var i4 = 0; i4 < info.ecc; i4++) {
        eccBlocks.forEach(function (b) { if (i4 < b.length) final.push(b[i4]); });
      }

      var size = ver * 4 + 17;
      var best = null, bestScore = Infinity, bestMask = -1;
      for (var mask = 0; mask < 8; mask++) {
        var m = buildMatrix(ver, size, final, mask);
        var sc = penalty(m, size);
        if (sc < bestScore) { bestScore = sc; best = m; bestMask = mask; }
      }
      return { size: size, modules: best, version: ver, bytes: bytes.length, mask: bestMask, codewords: final };
    }

    return { encode: encode };
  })();

  // ---------- 内容提取 ----------

  function cleanText(s) {
    return String(s || '').replace(/\s+/g, ' ').trim();
  }

  function stripSeoSuffix(t) {
    return cleanText(t)
      .replace(/是什么意思.*$/, '')
      .replace(/是什么.*$/, '')
      .replace(/的含义.*$/, '')
      .replace(/怎么理解.*$/, '')
      .trim();
  }

  function getTermName() {
    var cur = document.querySelector('.term-breadcrumb .bc-current');
    if (cur) {
      var t = cleanText(cur.textContent);
      if (t) return t;
    }
    var h1 = document.querySelector('h1.main-title, h1');
    if (h1) return stripSeoSuffix(h1.textContent);
    return stripSeoSuffix(String(document.title).split('是什么意思')[0]);
  }

  function getChapter() {
    var crumbs = document.querySelectorAll('.term-breadcrumb span');
    if (crumbs && crumbs.length >= 3) {
      var c = cleanText(crumbs[crumbs.length - 2].textContent);
      if (c && c.indexOf('›') === -1) return c;
    }
    return '';
  }

  function stripLead(t) {
    return cleanText(t).replace(
      /^(一句话(解释|概括|说明|定义)?|简单说|简单来说|一句话讲清|核心是|本质上)[\s:：,，、]+/,
      ''
    );
  }

  function getOneLiner() {
    var q = document.querySelector('.card-quote');
    if (q) {
      var t = stripLead(q.textContent);
      if (t.length >= 8) return t;
    }
    var md = document.querySelector('meta[name="description"]');
    if (md) {
      var d = stripLead(md.getAttribute('content') || '');
      if (d.length >= 8) return d;
    }
    var p = document.querySelector('article.card .card-body p');
    return p ? stripLead(p.textContent) : '';
  }

  function getBullets(max) {
    var out = [];
    var seen = {};
    document.querySelectorAll('article.card').forEach(function (card) {
      var titleEl = card.querySelector('.card-title');
      var body = card.querySelector('.card-body');
      var title = titleEl ? cleanText(titleEl.textContent).replace(/^[①②③④⑤⑥⑦⑧⑨⑩\s]+/, '') : '';
      var desc = '';
      function usable(t) {
        if (!t) return false;
        if (/[：:]$/.test(t)) return false;
        return t.length >= 12;
      }
      if (body) {
        var cands = [];
        var ps = body.querySelectorAll('p');
        for (var i = 0; i < ps.length; i++) {
          var t = stripLead(ps[i].textContent);
          if (usable(t)) cands.push(t);
        }
        if (!cands.length) {
          var lis = body.querySelectorAll('li');
          for (var j = 0; j < lis.length; j++) {
            var t2 = stripLead(lis[j].textContent);
            if (usable(t2)) cands.push(t2);
          }
        }
        if (!cands.length) {
          var first = body.querySelector('p, li');
          if (first) {
            var t3 = stripLead(first.textContent);
            if (t3 && t3.length >= 6 && !/[：:]$/.test(t3)) cands.push(t3);
          }
        }
        // 合并前两段原文，让单条说明承载更完整的信息（总长控制在 88 字内）
        var acc = '';
        for (var k = 0; k < cands.length && k < 2; k++) {
          if (!acc) acc = cands[k];
          else if (acc.length + cands[k].length + 1 <= 88) {
            acc = acc.replace(/[。；;，,、\s]+$/, '') + '；' + cands[k];
          }
          else break;
        }
        desc = acc.replace(/[；;]+$/, '');
      }
      if (!title) title = desc;
      if (!title || seen[title]) return;
      seen[title] = 1;
      out.push({ title: title, desc: desc === title ? '' : desc });
    });
    return out.slice(0, max || 3);
  }

  function getCards() {
    var cards = [];
    document.querySelectorAll('article.card').forEach(function (card) {
      var titleEl = card.querySelector('.card-title');
      var body = card.querySelector('.card-body');
      var item = { title: titleEl ? cleanText(titleEl.textContent).replace(/^[①②③④⑤⑥⑦⑧⑨⑩\s]+/, '') : '', blocks: [] };
      if (body) {
        body.childNodes.forEach(function (node) {
          if (node.nodeType !== 1) return;
          var tag = node.tagName.toLowerCase();
          var cls = node.className || '';
          if (tag === 'p') {
            var t = cleanText(node.textContent);
            if (t) item.blocks.push({ type: 'p', text: t });
          } else if (tag === 'ul') {
            var lis = [];
            node.querySelectorAll('li').forEach(function (li) {
              var t2 = cleanText(li.textContent);
              if (t2) lis.push(t2);
            });
            if (lis.length) item.blocks.push({ type: 'ul', items: lis });
          } else if (tag === 'div' && String(cls).indexOf('card-quote') !== -1) {
            var q = cleanText(node.textContent);
            if (q) item.blocks.push({ type: 'quote', text: q });
          }
        });
      }
      if (item.title || item.blocks.length) cards.push(item);
    });
    return cards;
  }

  // ---------- 绘制工具 ----------

  function wrapLines(ctx, text, maxW) {
    var chars = String(text || '').split('');
    var lines = [];
    var line = '';
    for (var i = 0; i < chars.length; i++) {
      var test = line + chars[i];
      if (ctx.measureText(test).width > maxW && line) {
        if (/[，。、；：！？）」』】》%…·）]/.test(chars[i])) {
          line = test;
          continue;
        }
        lines.push(line);
        line = chars[i];
      } else {
        line = test;
      }
    }
    if (line) lines.push(line);
    return lines;
  }

  function clampLines(ctx, text, maxW, maxLines) {
    var lines = wrapLines(ctx, text, maxW);
    if (lines.length <= maxLines) return lines;
    var kept = lines.slice(0, maxLines);
    var last = kept[maxLines - 1];
    while (last.length > 1 && ctx.measureText(last + '…').width > maxW) {
      last = last.slice(0, -1);
    }
    kept[maxLines - 1] = last + '…';
    return kept;
  }

  function roundRect(ctx, x, y, w, h, r) {
    ctx.beginPath();
    ctx.moveTo(x + r, y);
    ctx.arcTo(x + w, y, x + w, y + h, r);
    ctx.arcTo(x + w, y + h, x, y + h, r);
    ctx.arcTo(x, y + h, x, y, r);
    ctx.arcTo(x, y, x + w, y, r);
    ctx.closePath();
  }

  // 在指定方框内画二维码（模块整数像素对齐，四周留静区）
  function drawQR(ctx, text, x, y, box) {
    var qr;
    try { qr = QR.encode(text); } catch (e) { return false; }
    if (!qr) return false;
    var n = qr.size;
    var cell = Math.floor(box / n);
    if (cell < 1) return false;
    var real = cell * n;
    var ox = x + Math.round((box - real) / 2);
    var oy = y + Math.round((box - real) / 2);

    ctx.fillStyle = '#FFFFFF';
    ctx.fillRect(x - 6, y - 6, box + 12, box + 12);
    ctx.fillStyle = C.ink;
    for (var r = 0; r < n; r++) {
      for (var c = 0; c < n; c++) {
        if (qr.modules[r][c]) ctx.fillRect(ox + c * cell, oy + r * cell, cell, cell);
      }
    }
    return true;
  }

  // 二维码目标：当前词条页 + 来源参数。中文直接放 UTF-8 字节，扫码后浏览器自动编码，
  // 比 %E5%A4%A9 这种百分号形态省三分之二长度，二维码版本更低、格子更大、更好扫。
  function qrUrl() {
    var name = getTermName() || '';
    var safe = /[&?#%]/.test(name) ? encodeURIComponent(name) : name.replace(/\s/g, '%20');
    return SITE + '/terms/' + safe + '?s=qr';
  }

  function download(canvas, filename) {
    try {
      canvas.toBlob(function (blob) {
        if (!blob) return;
        var url = URL.createObjectURL(blob);
        var a = document.createElement('a');
        a.href = url;
        a.download = filename;
        document.body.appendChild(a);
        a.click();
        document.body.removeChild(a);
        setTimeout(function () { URL.revokeObjectURL(url); }, 3000);
      }, 'image/png');
    } catch (e) {
      var url2 = canvas.toDataURL('image/png');
      var a2 = document.createElement('a');
      a2.href = url2;
      a2.download = filename;
      document.body.appendChild(a2);
      a2.click();
      document.body.removeChild(a2);
    }
  }

  // ---------- 分享卡（1080×1920，竖屏全屏） ----------

  function buildShareCard() {
    var W = 1080, H = 1920, M = 76;
    var MAXW = W - M * 2;
    var name = getTermName();
    var chapter = getChapter();
    var line = getOneLiner();

    var canvas = document.createElement('canvas');
    canvas.width = W;
    canvas.height = H;
    var ctx = canvas.getContext('2d');

    ctx.fillStyle = '#FFFFFF';
    ctx.fillRect(0, 0, W, H);

    // 顶部橙条
    ctx.fillStyle = C.orange;
    ctx.fillRect(0, 0, W, 8);

    // ---- 品牌行 ----
    ctx.textAlign = 'left';
    ctx.font = '600 30px ' + UI;
    ctx.fillStyle = C.orange;
    ctx.fillText('投资词典', M, 104);
    var wBrand = ctx.measureText('投资词典').width;
    ctx.font = '400 22px ' + UI;
    ctx.fillStyle = C.weak;
    ctx.fillText('INVEST DICTIONARY', M + wBrand + 20, 102);
    if (chapter) {
      ctx.textAlign = 'right';
      ctx.font = '400 24px ' + UI;
      ctx.fillStyle = C.weak;
      ctx.fillText(chapter, W - M, 104);
      ctx.textAlign = 'left';
    }

    // ---- 主标题 ----
    var titleSize = 92;
    ctx.font = '700 ' + titleSize + 'px ' + SERIF;
    var titleLines = wrapLines(ctx, name, MAXW);
    if (titleLines.length > 1) {
      titleSize = 72;
      ctx.font = '700 ' + titleSize + 'px ' + SERIF;
      titleLines = wrapLines(ctx, name, MAXW);
    }
    if (titleLines.length > 2) titleLines = clampLines(ctx, name, MAXW, 2);

    var titleTop = 200;
    var titleLH = Math.round(titleSize * 1.18);
    ctx.fillStyle = C.ink;
    titleLines.forEach(function (ln, i) {
      ctx.fillText(ln, M, titleTop + i * titleLH);
    });

    // 橙线
    var yLine = titleTop + (titleLines.length - 1) * titleLH + 46;
    ctx.fillStyle = C.orange;
    ctx.fillRect(M, yLine, 132, 8);

    // ---- 一句话 ----
    var y = yLine + 74;
    if (line) {
      ctx.font = '400 39px ' + SERIF;
      var qLines = clampLines(ctx, line, MAXW - 44, 3);
      var qLH = 62;
      ctx.fillStyle = C.orange;
      ctx.fillRect(M, y - 34, 6, (qLines.length - 1) * qLH + 40);
      ctx.fillStyle = C.body;
      qLines.forEach(function (ln, i) {
        ctx.fillText(ln, M + 38, y + i * qLH);
      });
      y = y + (qLines.length - 1) * qLH + 30;
    }

    // ---- 分隔线 ----
    var dividerY = y + 48;
    ctx.strokeStyle = C.line;
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.moveTo(M, dividerY);
    ctx.lineTo(W - M, dividerY);
    ctx.stroke();

    // ---- 底部名片（含二维码） ----
    var panelH = 300;
    var panelY = H - 130 - panelH;        // 1790 - 300 = 1490
    var qrBox = 190;
    var qrX = W - M - 34 - qrBox;
    var qrY = panelY + 34;

    // ---- 要点区 ----
    var listTop = dividerY + 44;
    var listBottom = panelY - 46;
    var available = listBottom - listTop;

    var bullets = getBullets(6);
    var TITLE_FONT = '600 38px ' + UI;
    var DESC_FONT = '400 29px ' + UI;
    var textW = MAXW - 88;

    var items = bullets.map(function (b) {
      ctx.font = TITLE_FONT;
      var tLines = clampLines(ctx, b.title, textW, 1);
      ctx.font = DESC_FONT;
      var dLines = b.desc ? clampLines(ctx, b.desc, textW, 3) : [];
      var h = 48 + (dLines.length ? dLines.length * 42 + 8 : 0);
      return { title: tLines, desc: dLines, h: h };
    });

    var totalH = items.reduce(function (s, it) { return s + it.h; }, 0);
    // 放不下就减少条目，保证不挤压
    while (items.length > 2 && totalH + 26 * (items.length - 1) > available) {
      totalH -= items.pop().h;
    }

    var gap = items.length > 1 ? (available - totalH) / (items.length + 1) : 0;
    gap = Math.max(22, Math.min(gap, 140));

    var cy = listTop + gap;
    items.forEach(function (it, i) {
      ctx.font = '700 26px ' + UI;
      ctx.fillStyle = C.orange;
      ctx.fillText('0' + (i + 1), M, cy + 30);
      ctx.fillStyle = 'rgba(249,115,22,0.30)';
      ctx.fillRect(M + 44, cy + 2, 2, it.h - 12);

      ctx.font = TITLE_FONT;
      ctx.fillStyle = C.ink;
      it.title.forEach(function (ln, k) {
        ctx.fillText(ln, M + 76, cy + 30 + k * 48);
      });

      if (it.desc.length) {
        ctx.font = DESC_FONT;
        ctx.fillStyle = '#6E6154';
        var dy = cy + 30 + 44;
        it.desc.forEach(function (ln, k) {
          ctx.fillText(ln, M + 76, dy + k * 42);
        });
      }
      cy += it.h + gap;
    });

    // ---- 底部名片 ----
    ctx.fillStyle = '#FFFFFF';
    roundRect(ctx, M, panelY, MAXW, panelH, 20);
    ctx.fill();
    ctx.strokeStyle = C.line;
    ctx.lineWidth = 1.5;
    roundRect(ctx, M, panelY, MAXW, panelH, 20);
    ctx.stroke();

    ctx.fillStyle = C.orange;
    roundRect(ctx, M + 34, panelY + 44, 6, panelH - 88, 3);
    ctx.fill();

    var textLeft = M + 68;
    var textMaxW = qrX - textLeft - 36;

    ctx.font = '700 40px ' + SERIF;
    ctx.fillStyle = C.ink;
    ctx.fillText('每天搞懂一个理财概念', textLeft, panelY + 92);

    ctx.font = '400 28px ' + UI;
    ctx.fillStyle = C.orangeDark;
    ctx.fillText('dictionary.mangofolio.com', textLeft, panelY + 146);

    // 署名
    ctx.font = '600 26px ' + UI;
    ctx.fillStyle = C.body;
    ctx.fillText('MangoFolio 出品', textLeft, panelY + 196);
    var wSign = ctx.measureText('MangoFolio 出品').width;
    ctx.font = '400 24px ' + UI;
    ctx.fillStyle = C.weak;
    ctx.fillText('· invest for everyone', textLeft + wSign + 12, panelY + 196);

    // 二维码
    var okQR = drawQR(ctx, qrUrl(), qrX, qrY, qrBox);
    if (okQR) {
      ctx.textAlign = 'center';
      ctx.font = '400 20px ' + UI;
      ctx.fillStyle = C.weak;
      ctx.fillText('扫码读这篇', qrX + qrBox / 2, qrY + qrBox + 30);
      ctx.textAlign = 'left';
    }

    // ---- 页脚免责 ----
    ctx.textAlign = 'center';
    ctx.font = '400 22px ' + UI;
    ctx.fillStyle = C.weak;
    ctx.fillText('内容由 AI 生成，仅供学习参考，不构成投资建议', W / 2, H - 62);
    ctx.textAlign = 'left';

    return canvas;
  }

  // ---------- 全文长图（原能力保留） ----------

  function buildLongCard() {
    var W = 1242, PAD = 90, MAXW = W - PAD * 2;
    var TITLE_LH = 64, BLOCK_LH = 70, QUOTE_LH = 60, CARD_GAP = 56, H2B = 28;
    var name = getTermName();
    var chapter = getChapter();
    var cards = getCards();

    var measureCtx = document.createElement('canvas').getContext('2d');
    var titleFont = '700 72px ' + SERIF;
    measureCtx.font = titleFont;
    if (measureCtx.measureText(name).width > MAXW) titleFont = '700 56px ' + SERIF;

    function measureBlock(b) {
      if (b.type === 'quote') { measureCtx.font = 'italic 36px ' + SERIF; return clampLines(measureCtx, b.text, MAXW - 32, 99).length * QUOTE_LH; }
      if (b.type === 'ul') {
        var h = 0;
        measureCtx.font = '400 38px ' + SERIF;
        b.items.forEach(function (it) { h += wrapLines(measureCtx, '· ' + it, MAXW - 16).length * BLOCK_LH + 8; });
        return h;
      }
      measureCtx.font = '400 38px ' + SERIF;
      return wrapLines(measureCtx, b.text, MAXW).length * BLOCK_LH;
    }

    var bodyH = 0;
    cards.forEach(function (card) {
      bodyH += CARD_GAP;
      if (card.title) {
        measureCtx.font = '700 48px ' + SERIF;
        bodyH += wrapLines(measureCtx, card.title, MAXW).length * TITLE_LH + H2B;
      }
      card.blocks.forEach(function (b) { bodyH += measureBlock(b); });
    });

    var H = Math.max(1400, 560 + bodyH + 220);
    var canvas = document.createElement('canvas');
    canvas.width = W;
    canvas.height = H;
    var ctx = canvas.getContext('2d');
    ctx.fillStyle = '#FFFFFF';
    ctx.fillRect(0, 0, W, H);

    var y = 90;
    ctx.font = '600 32px ' + UI;
    ctx.fillStyle = C.orange;
    ctx.fillText('MANGOFOLIO · 投资词典', PAD, y);

    y += 92;
    ctx.font = titleFont;
    ctx.fillStyle = C.ink;
    wrapLines(ctx, name, MAXW).forEach(function (ln) { ctx.fillText(ln, PAD, y); y += 80; });

    y += 4;
    ctx.font = 'italic 34px ' + SERIF;
    ctx.fillStyle = C.orange;
    ctx.fillText(chapter ? ('Invest Dictionary · ' + chapter) : 'Invest Dictionary', PAD, y);

    y += 30;
    ctx.fillStyle = C.orange;
    ctx.fillRect(PAD, y, MAXW * 0.8, 2);

    y += 84;
    cards.forEach(function (card, idx) {
      if (idx > 0) {
        ctx.strokeStyle = 'rgba(36,22,16,0.12)';
        ctx.lineWidth = 1;
        ctx.setLineDash([6, 6]);
        ctx.beginPath();
        ctx.moveTo(PAD + MAXW * 0.25, y - CARD_GAP / 2);
        ctx.lineTo(PAD + MAXW * 0.75, y - CARD_GAP / 2);
        ctx.stroke();
        ctx.setLineDash([]);
      }
      y += CARD_GAP;
      if (card.title) {
        ctx.font = '700 48px ' + SERIF;
        ctx.fillStyle = C.ink;
        wrapLines(ctx, card.title, MAXW).forEach(function (ln) { ctx.fillText(ln, PAD, y); y += TITLE_LH; });
        y += H2B;
      }
      card.blocks.forEach(function (b) {
        if (b.type === 'quote') {
          y += 10;
          var qStart = y;
          ctx.font = 'italic 36px ' + SERIF;
          ctx.fillStyle = C.body;
          var qLines = wrapLines(ctx, b.text, MAXW - 32);
          qLines.forEach(function (ln) { ctx.fillText(ln, PAD + 36, y); y += QUOTE_LH; });
          ctx.strokeStyle = 'rgba(249,115,22,0.40)';
          ctx.lineWidth = 3;
          ctx.beginPath();
          ctx.moveTo(PAD + 14, qStart - 12);
          ctx.lineTo(PAD + 14, y - QUOTE_LH + 14);
          ctx.stroke();
          y += 20;
        } else if (b.type === 'ul') {
          ctx.font = '400 38px ' + SERIF;
          ctx.fillStyle = C.body;
          b.items.forEach(function (it) {
            wrapLines(ctx, '· ' + it, MAXW - 16).forEach(function (ln) { ctx.fillText(ln, PAD + 16, y); y += BLOCK_LH; });
            y += 8;
          });
        } else {
          ctx.font = '400 38px ' + SERIF;
          ctx.fillStyle = C.body;
          wrapLines(ctx, b.text, MAXW).forEach(function (ln) { ctx.fillText(ln, PAD, y); y += BLOCK_LH; });
        }
      });
    });

    var fy = H - 96;
    ctx.strokeStyle = C.line;
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.moveTo(PAD, fy - 40);
    ctx.lineTo(W - PAD, fy - 40);
    ctx.stroke();
    ctx.font = '400 30px ' + UI;
    ctx.fillStyle = C.orangeDark;
    ctx.fillText('dictionary.mangofolio.com', PAD, fy + 12);
    ctx.textAlign = 'right';
    ctx.fillStyle = C.weak;
    ctx.font = '400 26px ' + UI;
    ctx.fillText('内容由 AI 生成，仅供学习参考，不构成投资建议', W - PAD, fy + 12);
    ctx.textAlign = 'left';

    return canvas;
  }

  // ---------- 分享文案与来源 ----------

  function shareUrl(source) {
    var u;
    try {
      u = new URL(window.location.href);
    } catch (e) {
      return window.location.href;
    }
    u.hash = '';
    if (u.hostname === 'localhost' || u.hostname === '127.0.0.1') {
      u.protocol = 'https:';
      u.hostname = 'dictionary.mangofolio.com';
      u.port = '';
    }
    u.searchParams.set('utm_source', source);
    u.searchParams.set('utm_medium', 'social');
    u.searchParams.set('utm_campaign', 'term_share');
    return u.toString();
  }

  function shareCopy(source) {
    var name = getTermName();
    var line = getOneLiner();
    var txt = '【投资词典】' + name;
    if (line) txt += '\n' + line;
    txt += '\n👉 ' + shareUrl(source);
    return txt;
  }

  function resolveSource(def) {
    var src = def || 'copy';
    try {
      var ev = window.event;
      var el = ev && ev.target;
      if (el) {
        var cls = ' ' + (el.className || '') + ' ';
        if (cls.indexOf('wechat') !== -1) src = 'wechat';
        else if (cls.indexOf('weibo') !== -1) src = 'weibo';
      }
    } catch (e) { /* 忽略 */ }
    return src;
  }

  function toast(msg) {
    var t = document.getElementById('copyToast');
    if (!t) return;
    var old = t.textContent;
    t.textContent = msg;
    t.classList.add('show');
    clearTimeout(t.__timer);
    t.__timer = setTimeout(function () {
      t.classList.remove('show');
      t.textContent = old;
    }, 2400);
  }

  function legacyCopy(text, cb) {
    try {
      var ta = document.createElement('textarea');
      ta.value = text;
      ta.style.cssText = 'position:fixed;left:-9999px;top:0;';
      document.body.appendChild(ta);
      ta.select();
      document.execCommand('copy');
      document.body.removeChild(ta);
      cb();
    } catch (e) {
      toast('复制失败，请手动选择链接');
    }
  }

  window.copyPageUrl = function () {
    var src = resolveSource('copy');
    var payload = shareCopy(src);
    var done = function () { toast('已复制：文案 + 带来源的链接'); };
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(payload).then(done).catch(function () { legacyCopy(payload, done); });
    } else {
      legacyCopy(payload, done);
    }
  };

  window.shareToWeibo = function () {
    var name = getTermName();
    var line = getOneLiner();
    var text = '【投资词典】' + name + (line ? ' —— ' + line : '');
    var url = 'https://service.weibo.com/share/share.php?url=' + encodeURIComponent(shareUrl('weibo'))
      + '&title=' + encodeURIComponent(text);
    window.open(url, '_blank', 'noopener');
  };

  // 调试预览入口
  window.__dictBuildShareCard = buildShareCard;
  window.__dictShareCopy = shareCopy;
  window.__dictBuildLongCard = buildLongCard;
  window.__dictQR = QR;
  window.__dictQRUrl = qrUrl;

  // ---------- 按钮注入（头部 share-bar，与其他分享并排） ----------

  // 部分老页面没有头部 share-bar：就地补一个，保证入口始终在头部与其他分享并排
  function ensureShareBar() {
    var bar = document.querySelector('.share-bar');
    if (bar) return bar;
    var crumb = document.querySelector('.term-breadcrumb');
    if (!crumb || !crumb.parentNode) return null;

    bar = document.createElement('div');
    bar.className = 'share-bar';

    var label = document.createElement('span');
    label.className = 'share-label';
    label.textContent = '分享给朋友：';
    bar.appendChild(label);

    function mkBtn(text, cls, fn) {
      var b = document.createElement('button');
      b.type = 'button';
      b.className = 'share-btn ' + cls;
      b.textContent = text;
      b.addEventListener('click', fn);
      return b;
    }
    bar.appendChild(mkBtn('复制链接', 'copy-btn', function () { window.copyPageUrl(); }));
    bar.appendChild(mkBtn('微博', 'weibo-btn', function () { window.shareToWeibo(); }));

    // 微信：与原页面同结构，hover 展示提示浮层，点击即复制链接
    var wx = document.createElement('span');
    wx.className = 'share-btn wechat-btn';
    wx.setAttribute('role', 'button');
    wx.setAttribute('tabindex', '0');
    wx.textContent = '微信';
    var pop = document.createElement('span');
    pop.className = 'qr-popup';
    var popUrl = document.createElement('span');
    popUrl.className = 'qr-popup-url';
    popUrl.textContent = shareUrl('wechat');
    var popHint = document.createElement('span');
    popHint.className = 'qr-popup-hint';
    popHint.textContent = '复制链接发微信';
    pop.appendChild(popUrl);
    pop.appendChild(popHint);
    wx.appendChild(pop);
    wx.addEventListener('click', function () { window.copyPageUrl(); });
    bar.appendChild(wx);

    crumb.parentNode.insertBefore(bar, crumb.nextSibling);
    return bar;
  }

  function init() {
    if (document.querySelector('.ft-knowledge-card-btn')) return;

    var bar = ensureShareBar();
    var back = document.querySelector('.term-back');
    if (!bar && !back) return;

    var mk = function (label, cls, handler, tip) {
      var b = document.createElement('button');
      b.type = 'button';
      b.className = 'share-btn ' + cls;
      b.textContent = label;
      if (tip) b.title = tip;
      b.onclick = handler;
      return b;
    };

    var btnShare = mk('生成分享卡', 'ft-knowledge-card-btn', function () {
      download(buildShareCard(), 'dictionary-card-' + getTermName() + '.png');
    }, '1080×1920 竖版卡片，适合朋友圈 / 小红书');

    var btnLong = mk('全文长图', 'ft-knowledge-card-long', function () {
      download(buildLongCard(), 'dictionary-full-' + getTermName() + '.png');
    }, '整篇词条渲染成一张长图，用于收藏');

    if (bar) {
      bar.appendChild(btnShare);
      bar.appendChild(btnLong);
      // 微信浮层链接统一用带来源的正式地址，避免页面静态值停在本地区名
      var popUrl = bar.querySelector('.qr-popup-url');
      if (popUrl) popUrl.textContent = shareUrl('wechat');
    } else {
      btnShare.style.cssText = 'margin-right:8px;';
      btnLong.style.cssText = 'margin-right:8px;';
      back.insertBefore(btnShare, back.firstChild);
      back.insertBefore(btnLong, btnShare.nextSibling);
    }
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }
})();
