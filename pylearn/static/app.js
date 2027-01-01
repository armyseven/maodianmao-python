// 锚点猫 前端交互。原生 ES Module，禁止 npm / bundler / CDN。
// 禁止用 innerHTML 拼接学员输入 —— 一律 textContent。

const $ = (sel, root = document) => root.querySelector(sel);
const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));

/* ---------- 页面起始位置 ---------- */
/* WebView 会恢复上次的滚动位置。首页被恢复到几十 px 时，顶栏下面第一行
   大标题正好卡在视口边缘，看起来像「字被切掉一半」。App 是页面式导航，
   每次打开都应从顶部开始。带锚点的链接（如 /me#update）不干预。 */
if ('scrollRestoration' in history) history.scrollRestoration = 'manual';
function initScrollTop() {
  if (location.hash) return;
  /* ⚠️ 必须**同步**归零，不能只放在 rAF 里。
     WebView 恢复上次滚动位置发生在首帧绘制之前，而 rAF 回调在首帧之后 ——
     只靠 rAF 的话，用户会先看到「滚到中间、标题被顶栏压住」的一帧，
     再被拉回顶部，表现就是「闪一下」。
     同步 scrollTo 在脚本执行阶段就完成，早于首帧绘制。 */
  window.scrollTo(0, 0);
  // 图片/字体布局完成后再归一次零（异步），避免二次布局把页面顶下去。
  // 这次是兜底，正常情况下首帧已经是对的。
  requestAnimationFrame(() => { if (!location.hash) window.scrollTo(0, 0); });
}

/* ---------- 主题：五套液态玻璃配色，一键替换 ---------- */
const THEMES = [
  { key: 'dark',     name: '暮紫暖橙' },
  { key: 'light',    name: '宣纸暖白' },
  { key: 'celadon',  name: '青瓷墨绿' },
  { key: 'indigo',   name: '星夜靛蓝' },
  { key: 'graphite', name: '石墨玻璃' },
];

function applyTheme(theme, announce = false) {
  const valid = THEMES.some(t => t.key === theme) ? theme : 'dark';
  document.documentElement.dataset.theme = valid;
  try {
    localStorage.setItem('pylearn.theme', valid);
    // 独立教程页读不到 app.js，靠同源 Cookie 同步主题（web_routes.py）
    document.cookie = `pylearn.theme=${valid}; path=/; max-age=31536000`;
  } catch (_) {}
  $$('[data-theme-value]').forEach(b =>
    b.classList.toggle('is-active', b.dataset.themeValue === valid));
  const meta = THEMES.find(t => t.key === valid);
  const toggle = $('#theme-toggle');
  if (toggle && meta) {
    toggle.title = `当前：${meta.name}，点击切换下一套`;
    toggle.setAttribute('aria-label', `当前主题：${meta.name}，点击切换下一套`);
  }
  if (announce && meta) showToast(`已切换：${meta.name}`);
}

function saveTheme(theme) {
  fetch('/api/settings', {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ theme }),
  }).catch(() => {});
}

function initTheme() {
  /* ⚠️ 首帧主题已由服务端渲染（base.html 的 data-theme="{{ theme }}"，
     值来自 Cookie），这里**不要**再用 localStorage 覆盖它。
     原因：两个来源可能不一致（Cookie 是换主题时写的，localStorage 是
     另写的），而 JS 一定比首帧晚 —— 一旦覆盖，用户看到的还是
     「先按旧主题渲染、再跳一下」的闪烁。
     只在 SSR 值与本地值**不同**时才纠正一次（正常不会发生）。 */
  let theme = document.documentElement.dataset.theme || 'dark';
  try {
    const local = localStorage.getItem('pylearn.theme');
    if (local && local !== theme) theme = local;
  } catch (_) {}
  applyTheme(theme);

  $$('[data-theme-value]').forEach(btn => {
    btn.addEventListener('click', () => {
      applyTheme(btn.dataset.themeValue, true);
      saveTheme(btn.dataset.themeValue);
    });
  });

  /* 顶栏「主题」一键轮换：暮紫 → 宣纸 → 青瓷 → 星夜 → 石墨 → 暮紫 */
  const toggle = $('#theme-toggle');
  if (toggle) {
    toggle.addEventListener('click', () => {
      const idx = THEMES.findIndex(t => t.key === document.documentElement.dataset.theme);
      const next = THEMES[(idx + 1) % THEMES.length];
      applyTheme(next.key, true);
      saveTheme(next.key);
    });
  }
}

/* ---------- 控制台 ---------- */
function stamp() {
  const d = new Date();
  const p = (n) => String(n).padStart(2, '0');
  return `${p(d.getHours())}:${p(d.getMinutes())}:${p(d.getSeconds())}`;
}

function appendConsole(kind, text, block = false, target = null) {
  const line = document.createElement(block ? 'div' : 'span');
  line.className = kind === 'err' ? 'c-err' : kind === 'dim' ? 'c-dim' : '';
  line.textContent = text;

  // 输出同时写进右栏和就地落点：桌面端看右栏，手机端 .run-output 才可见
  const el = $('#console');
  if (el) {
    el.appendChild(line.cloneNode(true));
    if (!text.endsWith('\n')) el.appendChild(document.createTextNode('\n'));
    el.scrollTop = el.scrollHeight;
    syncPanelEmpty();
  }

  if (target) target.appendChild(line);
}

function clearTarget(target) {
  // 就地落点和右栏一起清：否则右栏会残留「运行中…」
  if (target) target.textContent = '';
  const el = $('#console');
  if (el) el.textContent = '';
  syncPanelEmpty();
}

function clearConsole() {
  const el = $('#console');
  if (el) el.textContent = '';
  document.querySelectorAll('.run-output').forEach(el => { el.textContent = ''; });
  syncPanelEmpty();
}

/* 有输出时隐藏右栏空态提示 */
function syncPanelEmpty() {
  const empty = $('#panel-empty');
  const el = $('#console');
  if (!empty || !el) return;
  empty.hidden = el.textContent.trim().length > 0;
}

function printResult(data, target = null) {
  if (data.blocked) {
    appendConsole('err', `已拦截：${data.blocked}`, true, target);
    return;
  }
  if (data.stdout) appendConsole('out', data.stdout.replace(/\n$/, ''), false, target);
  if (data.stderr) appendConsole('err', data.stderr.replace(/\n$/, ''), false, target);
  if (data.timed_out) appendConsole('dim', '执行超时，已中止', true, target);
  if (data.truncated) appendConsole('dim', '输出过长，已截断', true, target);
  if (data.ok && !data.stdout && !data.stderr) appendConsole('dim', '（没有输出）', true, target);
  // 状态行单独一块：就地输出区是块级布局，混在 stdout 后面会黏在同一行。
  // 在 #console（pre）里也用 div —— pre 里的 div 默认就是块级。
  appendConsole('time', `[${stamp()}] ${data.duration_ms} ms · ${data.backend}`, true, target);
}

async function postJSON(url, payload) {
  const res = await fetch(url, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  return res.json();
}

/* ---------- 运行 ---------- */
async function runCode(code, stdin = '', target = null) {
  if (!code.trim()) {
    appendConsole('dim', '代码为空', true, target);
    return null;
  }
  clearTarget(target);
  appendConsole('dim', '运行中…', true, target);
  try {
    const data = await postJSON('/api/run', { code, stdin });
    clearTarget(target);
    printResult(data, target);
    return data;
  } catch (err) {
    clearTarget(target);
    appendConsole('err', `请求失败：${err.message}`, true, target);
    return null;
  }
}

function codeFromBlock(block) {
  const code = block.querySelector('code');
  return code ? code.textContent : '';
}

/* ---------- 练习判分 ---------- */
function showVerdict(container, ok, message) {
  const el = container.querySelector('[data-verdict]');
  if (!el) return;
  el.hidden = false;
  el.className = `verdict ${ok ? 'is-ok' : 'is-err'}`;
  el.textContent = message;
}

async function submitExercise(container) {
  const exerciseId = container.dataset.exerciseId;
  const input = container.querySelector('[data-answer]');
  let answer = '';
  if (input) {
    if (input.tagName === 'TEXTAREA' || input.classList.contains('input')) {
      answer = input.value;
    }
  } else {
    const checked = container.querySelector('input[type=radio]:checked');
    answer = checked ? checked.value : '';
  }

  const btn = container.querySelector('[data-action="submit"]');
  if (btn) { btn.classList.add('is-loading'); btn.disabled = true; }
  try {
    const data = await postJSON('/api/submit', { exercise_id: exerciseId, answer });
    if (data.stderr) {
      showVerdict(container, false, `${data.message}\n${data.stderr}`);
    } else {
      showVerdict(container, data.ok, data.message + (data.explain ? `\n${data.explain}` : ''));
    }
    if (data.ok) {
      // 记录进度（不阻塞 UI）
      const lessonId = exerciseId.split(':')[0];
      fetch('/api/progress', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ lesson_id: lessonId, status: 'doing', score: data.score || 0 }),
      }).catch(() => {});
    }
  } catch (err) {
    showVerdict(container, false, `请求失败：${err.message}`);
  } finally {
    if (btn) { btn.classList.remove('is-loading'); btn.disabled = false; }
  }
}

function toggleHint(container) {
  const box = container.querySelector('[data-hint]');
  if (!box) return;
  if (!box.dataset.loaded) {
    // 提示文本由服务端在提交时返回；这里先展示「再想一步」的通用提示
    box.textContent = '先自己写一遍，卡住再看提示。检查缩进、冒号、引号是否配对。';
    box.dataset.loaded = '1';
  }
  box.hidden = !box.hidden;
}

/* ---------- 初始化 ---------- */
function initSidebar() {
  const toggle = $('#nav-toggle');
  const sidebar = $('#sidebar');
  if (!toggle || !sidebar) return;

  /* ⚠️ 两个坑，一起修：

     ① 「点一下没反应 / 开了又关」：
        原来 toggle 上挂 click 切 is-open，同时 document 上也挂了 click
        做「点外部关闭」。toggle 的 click 会冒泡到 document，
        而 `e.target !== toggle` 只排除了 target 恰好是 button 本身的情况 ——
        如果点的是按钮里的 svg/line，`e.target` 是 svg，判断失效，
        sidebar 刚被打开就立刻被关掉。
        改成在 document 监听里用 `toggle.contains(e.target)` 判断。

     ② 「点开反应太慢 + 文字乱码」：
        sidebar 带 backdrop-filter（毛玻璃），动画时每帧都要重算模糊，
        且模糊层与文字层不同步 → 文字重影。
        加 `is-animating` 类在动画期间摘掉 backdrop-filter（见 app.css），
        动画结束再恢复。 */
  const openSidebar = () => {
    sidebar.classList.add('is-animating');
    sidebar.classList.add('is-open');
    clearTimeout(sidebar._animTimer);
    sidebar._animTimer = setTimeout(() => {
      sidebar.classList.remove('is-animating');
    }, 240);
  };
  const closeSidebar = () => {
    sidebar.classList.add('is-animating');
    sidebar.classList.remove('is-open');
    clearTimeout(sidebar._animTimer);
    sidebar._animTimer = setTimeout(() => {
      sidebar.classList.remove('is-animating');
    }, 240);
  };

  toggle.addEventListener('click', (e) => {
    e.stopPropagation();          // 别让这次点击冒泡到 document 的「点外部关闭」
    if (sidebar.classList.contains('is-open')) closeSidebar();
    else openSidebar();
  });

  document.addEventListener('click', (e) => {
    if (window.innerWidth >= 1024) return;
    if (!sidebar.classList.contains('is-open')) return;
    // 用 contains 判断，覆盖点到按钮内 svg 的情况
    if (sidebar.contains(e.target) || toggle.contains(e.target)) return;
    closeSidebar();
  });

  // 课程树里点了一节课后自动收起（否则抽屉一直挡着内容）
  sidebar.addEventListener('click', (e) => {
    if (e.target.closest('a')) closeSidebar();
  });
}

function initCopy() {
  document.addEventListener('click', async (e) => {
    const btn = e.target.closest('[data-copy]');
    if (!btn) return;
    const block = btn.closest('.codeblock');
    const code = block ? codeFromBlock(block) : '';
    try {
      await navigator.clipboard.writeText(code);
      btn.textContent = '已复制';
    } catch (_) {
      const ta = document.createElement('textarea');
      ta.value = code;
      document.body.appendChild(ta);
      ta.select();
      try { document.execCommand('copy'); btn.textContent = '已复制'; } catch (err) {}
      document.body.removeChild(ta);
    }
    setTimeout(() => { btn.textContent = '复制'; }, 1200);
  });
}

function initLesson() {
  const article = $('.lesson');
  if (!article) return;
  const lessonId = article.dataset.lessonId;

  const demoBtn = article.querySelector('[data-action="run-demo"]');
  if (demoBtn) {
    // 每个区块有自己的输出落点：桌面端隐藏（输出走右栏），手机端就地显示
    const block = demoBtn.closest('.block');
    let out = block.querySelector('.run-output');
    if (!out) {
      out = document.createElement('div');
      out.className = 'run-output';
      block.appendChild(out);
    }
    demoBtn.addEventListener('click', () => {
      const codeBlock = block.querySelector('.codeblock');
      runCode(codeFromBlock(codeBlock), demoBtn.dataset.stdin || '', out);
    });
  }

  $$('.exercise', article).forEach(container => {
    const runBtn = container.querySelector('[data-action="run-mine"]');
    if (runBtn) {
      let out = container.querySelector('.run-output');
      if (!out) {
        out = document.createElement('div');
        out.className = 'run-output';
        container.appendChild(out);
      }
      runBtn.addEventListener('click', () => {
        const ta = container.querySelector('textarea[data-answer]');
        const codeBlock = container.querySelector('.codeblock');
        runCode(ta && ta.value ? ta.value : codeFromBlock(codeBlock), '', out);
      });
    }
    const submitBtn = container.querySelector('[data-action="submit"]');
    if (submitBtn) submitBtn.addEventListener('click', () => submitExercise(container));
    const hintBtn = container.querySelector('[data-action="hint"]');
    if (hintBtn) hintBtn.addEventListener('click', () => toggleHint(container));
  });

  $$('[data-action="submit-quiz"]', article).forEach(btn => {
    btn.addEventListener('click', () => {
      const container = btn.closest('.exercise');
      const checked = container.querySelector('input[type=radio]:checked');
      const want = Number(btn.dataset.answerIndex);
      if (!checked) { showVerdict(container, false, '先选一个答案'); return; }
      const ok = Number(checked.value) === want;
      showVerdict(container, ok, ok ? '正确' : '不对，再想想');
    });
  });

  // 保存「上次学到哪」
  try { localStorage.setItem('pylearn.lastLesson', lessonId); } catch (_) {}
}

function initConsolePage() {
  const btn = $('[data-action="run-console"]');
  const area = $('#console-code');
  if (!btn || !area) return;
  btn.addEventListener('click', () => runCode(area.value));
}

function initClearConsole() {
  document.addEventListener('click', (e) => {
    if (e.target.closest('[data-action="clear-console"]')) clearConsole();
  });
}

/* 字号设置：改 html 的 font-size，全站 rem 跟着缩放。

   两个存储位置都要写：
   - localStorage —— 页面渲染后立刻生效，不闪一下
   - 服务端 settings —— 换设备/清缓存后还在，且服务端渲染时能直接给出正确基准

   为什么不只靠服务端：SSR 出来的 HTML 里没有这个内联样式，等 CSS 生效时
   会先用 16px 渲染一遍再跳变大 —— 手机上这个跳变很明显。
   所以在 <head> 里由 base.html 内联写入一次（见 applyStoredFontSize）。
*/
function applyFontSize(px) {
  const size = Math.min(24, Math.max(13, Number(px) || 16));
  document.documentElement.style.fontSize = `${size}px`;
  return size;
}

function initFontSize() {
  // 先应用本地保存的（无论页面上有没有字号按钮 —— 每页都要生效）
  try {
    const saved = localStorage.getItem('pylearn.fontSize');
    if (saved) applyFontSize(saved);
  } catch (_) {}

  $$('[data-font-size]').forEach(btn => {
    btn.addEventListener('click', () => {
      const size = applyFontSize(btn.dataset.fontSize);
      try { localStorage.setItem('pylearn.fontSize', String(size)); } catch (_) {}
      $$('[data-font-size]').forEach(b => b.classList.toggle('is-active', b === btn));
      // 同步到服务端，换设备也认
      fetch('/api/settings', {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ font_size: size }),
      }).catch(() => {});
    });
  });
}

/* ---------- 题库刷题 ---------- */
function initDrill() {
  $$('[data-bank-id]').forEach(container => {
    const id = container.dataset.bankId;

    const answerOf = () => {
      const input = container.querySelector('[data-answer]');
      if (input) return input.value;
      const checked = container.querySelector('input[type=radio]:checked');
      return checked ? checked.value : '';
    };

    const submitBtn = container.querySelector('[data-action="bank-submit"]');
    if (submitBtn) {
      submitBtn.addEventListener('click', async () => {
        const answer = answerOf();
        if (!answer.trim()) { showVerdict(container, false, '先填一个答案'); return; }
        submitBtn.disabled = true;
        submitBtn.classList.add('is-loading');
        try {
          const data = await postJSON('/api/bank/submit', { id, answer });
          const detail = [data.message, data.expected ? `预期：${data.expected}` : '',
                          data.actual ? `实际：${data.actual}` : '']
            .filter(Boolean).join('\n');
          showVerdict(container, data.ok, detail || (data.ok ? '通过' : '不对'));
          const explain = container.querySelector('[data-explain]');
          if (explain && data.ok && explain.textContent.trim()) explain.hidden = false;
        } catch (err) {
          showVerdict(container, false, `请求失败：${err.message}`);
        } finally {
          submitBtn.disabled = false;
          submitBtn.classList.remove('is-loading');
        }
      });
    }

    const runBtn = container.querySelector('[data-action="bank-run"]');
    if (runBtn) {
      let out = container.querySelector('.run-output');
      if (!out) {
        out = document.createElement('div');
        out.className = 'run-output';
        container.appendChild(out);
      }
      runBtn.addEventListener('click', () => {
        const ta = container.querySelector('textarea[data-answer]');
        const codeBlock = container.querySelector('.codeblock');
        const code = ta && ta.value ? ta.value : codeFromBlock(codeBlock);
        runCode(code, '', out);
      });
    }

    const hintBtn = container.querySelector('[data-action="bank-hint"]');
    if (hintBtn) {
      const box = container.querySelector('[data-hint]');
      const store = container.querySelector('[data-hint-store]');
      let shown = 0;
      let hints = [];
      try { hints = JSON.parse(store ? store.textContent : '[]'); } catch (_) {}
      hintBtn.addEventListener('click', () => {
        if (!box) return;
        if (shown >= hints.length) {
          box.textContent = '提示已经全部用完，换个思路再想想。';
          box.hidden = false;
          return;
        }
        const text = hints[shown++];
        box.textContent = `提示 ${shown}/${hints.length}：${text}`;
        box.hidden = false;
      });
    }
  });
}

/* ---------- 笔记 ---------- */
function showToast(text) {
  const el = $('#save-toast');
  if (!el) return;
  el.textContent = text;
  el.hidden = false;
  clearTimeout(showToast._t);
  showToast._t = setTimeout(() => { el.hidden = true; }, 1800);
}

/* 本地 Markdown 渲染：与后端 md_to_html 保持同一套规则。
   服务端已经渲染了一份（首屏 SSR），这里只在编辑时更新。 */
function renderMd(md) {
  const esc = (s) => s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
  const inline = (s) => esc(s)
    .replace(/!\[([^\]]*)\]\(([^)]+)\)/g, '<img alt="$1" src="$2">')
    .replace(/\[([^\]]+)\]\(([^)]+)\)/g, '<a href="$2" target="_blank">$1</a>')
    .replace(/`([^`]+)`/g, '<code>$1</code>')
    .replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>');

  const out = [];
  let inCode = false, codeBuf = [], inUl = false, inOl = false;
  const flush = () => {
    if (inUl) { out.push('</ul>'); inUl = false; }
    if (inOl) { out.push('</ol>'); inOl = false; }
  };
  for (const raw of md.split('\n')) {
    const line = raw.replace(/\s+$/, '');
    if (line.startsWith('```')) {
      if (inCode) {
        out.push('<pre><code>' + esc(codeBuf.join('\n')) + '</code></pre>');
        codeBuf = []; inCode = false;
      } else { flush(); inCode = true; }
      continue;
    }
    if (inCode) { codeBuf.push(raw); continue; }
    if (!line.trim()) { flush(); continue; }
    let m = line.match(/^(#{1,6})\s+(.*)$/);
    if (m) { flush(); const lv = m[1].length; out.push(`<h${lv}>${inline(m[2])}</h${lv}>`); continue; }
    if (line.startsWith('>')) { flush(); out.push(`<blockquote>${inline(line.slice(1).trim())}</blockquote>`); continue; }
    m = line.match(/^\s*[-*+]\s+(.*)$/);
    if (m) { if (inOl) { out.push('</ol>'); inOl = false; } if (!inUl) { out.push('<ul>'); inUl = true; } out.push(`<li>${inline(m[1])}</li>`); continue; }
    m = line.match(/^\s*\d+[.)]\s+(.*)$/);
    if (m) { if (inUl) { out.push('</ul>'); inUl = false; } if (!inOl) { out.push('<ol>'); inOl = true; } out.push(`<li>${inline(m[1])}</li>`); continue; }
    flush();
    out.push(`<p>${inline(line)}</p>`);
  }
  if (inCode) out.push('<pre><code>' + esc(codeBuf.join('\n')) + '</code></pre>');
  flush();
  return out.join('\n');
}

function initNotes() {
  /* ---- 列表页：新建 / 导入 ---- */
  const newBtn = $('[data-action="note-new"]');
  if (newBtn) {
    const modal = $('#new-modal');
    newBtn.addEventListener('click', () => { modal.hidden = false; $('#new-title').focus(); });
    $('[data-action="new-confirm"]').addEventListener('click', async () => {
      const title = $('#new-title').value.trim() || '未命名笔记';
      const tags = $('#new-tags').value.trim();
      const data = await postJSON('/api/notes', { title, tags });
      if (data.ok) { location.href = `/notes/${data.id}`; }
      else { alert(data.error || '创建失败'); }
    });
  }
  const importBtn = $('[data-action="note-import"]');
  if (importBtn) {
    const modal = $('#import-modal');
    importBtn.addEventListener('click', () => { modal.hidden = false; });
    $('[data-action="import-confirm"]').addEventListener('click', async () => {
      const file = $('#import-file').files[0];
      if (!file) { alert('请先选择文件'); return; }
      const buf = await file.arrayBuffer();
      const b64 = btoa(String.fromCharCode(...new Uint8Array(buf)));
      const fmt = file.name.toLowerCase().endsWith('.zip') ? 'zip' : 'md';
      const data = await postJSON('/api/notes/import',
        { format: fmt, content_base64: b64, filename: file.name });
      if (data.ok) { location.href = `/notes/${data.id}`; }
      else { alert(data.error || '导入失败'); }
    });
  }
  $$('[data-action="modal-close"]').forEach(b => {
    b.addEventListener('click', () => b.closest('.modal').hidden = true);
  });

  /* ---- 编辑页 ---- */
  const bodyEl = $('#note-body');
  if (bodyEl) {
    const preview = $('#note-preview');
    const nid = $('[data-action="note-save"]')?.dataset.id;
    const wordsEl = $('#note-words');
    const savedEl = $('#note-saved');
    const editorEl = $('.note-editor');
    let timer = null;
    let dirty = false;

    /* 保存状态：saved（绿）/ dirty（黄）/ saving（灰）/ error（红）。
       四态都要有文字，不能只靠颜色 —— 色盲用户分不出绿黄。 */
    const setSaved = (state, text) => {
      if (!savedEl) return;
      savedEl.dataset.state = state;
      savedEl.textContent = text;
    };
    const countWords = () => {
      if (!wordsEl) return;
      // 中文按字算、英文按词算，混合文本这样最接近直觉
      const t = bodyEl.value;
      const cjk = (t.match(/[\u4e00-\u9fff]/g) || []).length;
      const words = (t.replace(/[\u4e00-\u9fff]/g, ' ').match(/\S+/g) || []).length;
      wordsEl.textContent = `${cjk + words} 字`;
    };

    const onEdit = () => {
      dirty = true;
      setSaved('dirty', '有未保存的修改');
      countWords();
      clearTimeout(timer);
      timer = setTimeout(() => { if (preview) preview.innerHTML = renderMd(bodyEl.value); }, 120);
    };
    bodyEl.addEventListener('input', onEdit);
    countWords();

    /* Markdown 工具栏：在光标处插入/包裹语法。
       有选中文本就包住，没有就插占位符并把光标放进去。 */
    const MD_ACTIONS = [
      { wrap: ['# ', ''],        block: true },             // H1
      { wrap: ['## ', ''],       block: true },             // H2
      { wrap: ['**', '**'],      placeholder: '粗体' },
      { wrap: ['*', '*'],        placeholder: '斜体' },
      { wrap: ['`', '`'],        placeholder: '代码' },
      { wrap: ['- ', ''],        block: true },             // 列表
      { wrap: ['> ', ''],        block: true },             // 引用
      { wrap: ['[', '](https://)'], placeholder: '链接文字' },
    ];

    const insertMd = (idx) => {
      const action = MD_ACTIONS[idx];
      if (!action) return;
      const start = bodyEl.selectionStart;
      const end = bodyEl.selectionEnd;
      const selected = bodyEl.value.slice(start, end);
      const text = selected || action.placeholder || '';

      let before = action.wrap[0];
      // 块级语法（标题/列表/引用）要插在行首，不是在光标处
      if (action.block) {
        const lineStart = bodyEl.value.lastIndexOf('\n', start - 1) + 1;
        before = bodyEl.value.slice(lineStart, start).trim()
          ? '\n' + action.wrap[0] : action.wrap[0];
      }

      bodyEl.value = bodyEl.value.slice(0, start) + before + text + action.wrap[1]
                   + bodyEl.value.slice(end);
      // 选中文字被包裹后，把光标放到包裹内容的末尾
      const caret = start + before.length + text.length + action.wrap[1].length;
      bodyEl.focus();
      bodyEl.setSelectionRange(caret, caret);
      onEdit();
    };

    $$('.md-btn[data-md]').forEach(btn => {
      btn.addEventListener('click', () => insertMd(Number(btn.dataset.md)));
    });

    /* Ctrl/⌘ + S 保存 */
    document.addEventListener('keydown', (e) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 's') {
        e.preventDefault();
        doSave();
      }
    });

    const doSave = async () => {
      setSaved('saving', '保存中…');
      try {
        const data = await fetch('/api/notes', {
          method: 'PUT',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            id: nid,
            title: $('#note-title').value,
            body: bodyEl.value,
            tags: $('#note-tags').value,
          }),
        }).then(r => r.json());
        if (data.ok) {
          dirty = false;
          setSaved('saved', '已保存');
          showToast('已保存');
        } else {
          setSaved('error', data.error || '保存失败');
          showToast(data.error || '保存失败');
        }
      } catch (err) {
        setSaved('error', '保存失败');
        showToast(`保存失败：${err.message}`);
      }
    };

    $('[data-action="note-save"]').addEventListener('click', doSave);

    $('[data-action="note-delete"]').addEventListener('click', async () => {
      if (!confirm('删除这条笔记？附件会一起删掉，不可恢复。')) return;
      const data = await fetch('/api/notes', {
        method: 'DELETE',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ id: nid }),
      }).then(r => r.json());
      if (data.ok) location.href = '/notes';
      else alert(data.error || '删除失败');
    });

    /* 预览开关：切整个右面板（不是给 preview 加 class），
       收起时编辑器占满宽度 —— 手机上单栏时这个尤其有用。 */
    const previewToggle = $('[data-action="note-preview-toggle"]');
    if (previewToggle && editorEl) {
      previewToggle.addEventListener('click', () => {
        const hidden = editorEl.classList.toggle('is-preview-hidden');
        previewToggle.textContent = hidden ? '展开预览' : '收起';
      });
    }

    /* ---- 导出 ----
       ⚠️ Android WebView 的下载管线**完全走不通**，三条路都试过（0.1.6 真机）：

       ❌ 直接导航到导出 URL
          → WebView 把响应读进内存，给原生层一个 `blob:` URL。
            原生层抓不到渲染进程的内存，urllib 只得到 0 字节文件。
            日志：`下载 blob:http://127.0.0.1:8770/<uuid> → <uuid>.pdf`

       ❌ fetch + URL.createObjectURL + <a download>
          → blob URL 走 WebView 内部数据通道，根本不触发 DownloadListener。

       ❌ fetch + FileReader 转 data URL + <a download>
          → WebView 又把 data URL 转成 blob URL，回到第一种情况。

       ✅ **fetch + base64 + POST /api/notes/save**：让 Python 直接写文件。
          完全绕开 WebView 的下载管线 —— 这条路是唯一通的。
       */
    $$('a[href*="notes/export"]').forEach(link => {
      link.addEventListener('click', async (e) => {
        e.preventDefault();
        const url = link.getAttribute('href');
        const label = link.textContent.trim();
        showToast(`正在生成 ${label}…`);
        try {
          const resp = await fetch(url);
          if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
          const blob = await resp.blob();
          const disp = resp.headers.get('Content-Disposition') || '';
          const name = exportFilename(disp, label);

          // Blob → base64（用 FileReader 转 data URL 再切掉前缀，最省事）
          const b64 = await new Promise((resolve, reject) => {
            const fr = new FileReader();
            fr.onload = () => {
              const s = String(fr.result || '');
              resolve(s.includes(',') ? s.slice(s.indexOf(',') + 1) : s);
            };
            fr.onerror = () => reject(fr.error || new Error('读取失败'));
            fr.readAsDataURL(blob);
          });

          const saved = await postJSON('/api/notes/save',
            { filename: name, data_base64: b64 });
          if (!saved.ok) throw new Error(saved.error || '写入失败');
          showToast(`${label} 已保存：${saved.name}`);
        } catch (err) {
          showToast(`${label} 导出失败：${err.message}`);
        }
      });
    });

    /* 上传附件 */
    const fileInput = $('#attach-file');
    const attachBtn = $('[data-action="note-attach"]');
    if (attachBtn) {
      attachBtn.addEventListener('click', () => {
        // 移动端 WebView 里 .click() 有时不弹选择器：先确保 input 在 DOM 里且可见，
        // 再点。直接点击隐藏的 input 在部分 Android 版本上会被吞掉。
        if (!fileInput) { showToast('当前环境不支持选择文件'); return; }
        fileInput.value = '';        // 清掉上次的值，否则选同一个文件不触发 change
        fileInput.click();
      });
    }
    // 兜底：input 本身就可见可点（若按钮被遮挡，用户还能直接点它）
    if (fileInput) {
      fileInput.addEventListener('cancel', () => showToast('已取消选择'));
    }
    fileInput.addEventListener('change', async () => {
      const file = fileInput.files[0];
      if (!file) return;
      showToast(`正在上传 ${file.name}…`);
      // ⚠️ **不能**用 `btoa(String.fromCharCode(...new Uint8Array(buf)))`。
      //    展开运算符把整个数组当参数传，1MB 图片 = 100 万个参数，
      //    直接抛 `RangeError: Maximum call stack size exceeded`。
      //    表现极具迷惑性：原生层日志一切正常（onReceiveValue 已调用），
      //    页面毫无反应，控制台只有一条不相关的报错。
      //    正确做法：用 FileReader 转 data URL，再切掉前缀。
      const b64 = await new Promise((resolve, reject) => {
        const fr = new FileReader();
        fr.onload = () => {
          const s = String(fr.result || '');
          resolve(s.includes(',') ? s.slice(s.indexOf(',') + 1) : s);
        };
        fr.onerror = () => reject(fr.error || new Error('读取文件失败'));
        fr.readAsDataURL(file);
      });
      const data = await postJSON('/api/notes/attachment',
        { id: nid, name: file.name, data_base64: b64 });
      if (!data.ok) { alert(data.error || '上传失败'); return; }
      // 直接把 Markdown 语法插到光标处
      const isImg = /\.(png|jpe?g|gif|webp|svg)$/i.test(file.name);
      const snippet = isImg ? `![${file.name}](/${data.path})` : `[${file.name}](/${data.path})`;
      const start = bodyEl.selectionStart;
      bodyEl.value = bodyEl.value.slice(0, start) + snippet + bodyEl.value.slice(bodyEl.selectionEnd);
      bodyEl.dispatchEvent(new Event('input'));
      showToast('已插入');

      // 原来这里 location.reload() —— 会把刚插进 textarea 的内容冲掉，用户
      // 看到的是「插入了又没了」。改成只重渲染附件列表，正文保持不动。
      renderAttachmentList(data.attachments || []);
      fileInput.value = '';
    });

    /* 已上传附件：点击插入到光标处 */
    $$('[data-action="insert-attach"]').forEach(btn => {
      btn.addEventListener('click', () => {
        const p = btn.dataset.path;
        const isImg = /\.(png|jpe?g|gif|webp|svg)$/i.test(p);
        const name = p.split('/').pop();
        const snippet = isImg ? `![${name}](/${p})` : `[${name}](/${p})`;
        const start = bodyEl.selectionStart;
        bodyEl.value = bodyEl.value.slice(0, start) + snippet + bodyEl.value.slice(bodyEl.selectionEnd);
        bodyEl.dispatchEvent(new Event('input'));
      });
    });
  }
}

/* ---------- 搜索 ---------- */
function initSearch() {
  const input = $('#search-input');
  const go = $('[data-action="search-go"]');
  if (!input || !go) return;

  const submit = () => {
    const q = input.value.trim();
    if (!q) return;
    const subj = new URLSearchParams(location.search).get('subject');
    const params = new URLSearchParams({ q });
    if (subj) params.set('subject', subj);
    location.href = `/search?${params.toString()}`;
  };

  go.addEventListener('click', submit);
  input.addEventListener('keydown', (e) => { if (e.key === 'Enter') submit(); });

  $$('[data-action="search-hint"]').forEach(btn => {
    btn.addEventListener('click', () => { input.value = btn.dataset.q; submit(); });
  });

  // 输入时给点反馈：>1 字符就启用按钮（空搜索没有意义）
  const sync = () => { go.disabled = !input.value.trim(); };
  input.addEventListener('input', sync);
  sync();
  input.focus();
}

/* ---------- 版本更新：检查 → 下载 → 安装 ---------- */
/* 页面只跟本地服务打交道，GitHub 请求全在后端；下载是后台线程，
   这里按 600ms 轮询进度，避免 30MB 包把请求线程/超时掐住。 */
function initUpdate() {
  const block = $('#update-block');
  if (!block) return;
  const btnCheck = $('#update-check');
  const btnDownload = $('#update-download');
  const hint = $('#update-hint');
  const badge = $('#update-badge');
  const notes = $('#update-notes');
  const progress = $('#update-progress');
  const bar = $('#update-progress-bar');
  const release = $('#update-release');
  let timer = null;
  let apkUrl = '';

  const say = (text, isError = false) => {
    hint.textContent = text;
    hint.classList.toggle('is-error', !!isError);
  };
  const unlock = () => { btnCheck.disabled = false; btnDownload.disabled = false; };
  const showProgress = (pct) => {
    progress.hidden = false;
    bar.style.width = `${Math.max(0, Math.min(100, pct))}%`;
  };
  const stopPolling = () => { if (timer) { clearInterval(timer); timer = null; } };

  /* Android 8+ 的「安装未知应用」开关默认关闭。不开的话系统只弹一个
     只有 Settings 的提示框，用户以为「点了安装没反应」。
     这里给一个能点的引导：直接跳本 App 的那一页设置（少一次点击）。 */
  function askInstallPermission(message) {
    say(message || '需要先允许「安装未知应用」', true);
    btnDownload.hidden = false;
    btnDownload.textContent = '去设置开启安装权限';
    btnDownload.onclick = async () => {
      btnDownload.disabled = true;
      try {
        const r = await post('/api/update/open-settings');
        if (!r.ok) say(r.error || '无法打开设置页', true);
        else say('已在设置页，打开「允许来自此来源」后返回，再点一次安装');
      } catch (_) {
        say('无法打开设置页，请手动到 设置 → 应用 → 锚点猫 → 安装未知应用 开启', true);
      } finally {
        btnDownload.disabled = false;
        /* 用户从设置页回来还得能再点一次「安装」，所以这里不恢复原文案，
           保持「去设置」；再次安装成功后会走 normal 分支改回提示。 */
        btnDownload.hidden = false;
      }
    };
  }
  const post = async (path, payload = {}) => {
    const resp = await fetch(path, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    return resp.json();
  };

  async function doCheck() {
    btnCheck.disabled = true;
    btnDownload.hidden = true;
    say('正在检查更新…');
    try {
      const info = await (await fetch('/api/update/check?force=1')).json();
      apkUrl = info.apk_url || '';
      notes.hidden = true;
      badge.hidden = true;
      if (info.release_url && release) release.href = info.release_url;
      if (!info.ok) { say(info.error || '检查失败，请稍后重试', true); return; }
      if (info.notes) {
        /* ⚠️ Release 的 notes 是 Markdown，直接 textContent 会露出标记符号：
           `---` 显示成 `--`、`**粗体**` 显示成星号、`# 标题` 显示成井号。
           实测「面板底部孤立地显示一个 --」就是这个。
           这里做**极轻量**的清理（不引入 Markdown 解析器）：
           去掉分隔线、标题井号、强调星号、行内代码反引号，
           把列表符号换成更易读的圆点。 */
        const md = String(info.notes)
          .replace(/^#{1,6}\s+/gm, '')            // 标题井号
          .replace(/^\s*(?:-{3,}|\*{3,}|_{3,})\s*$/gm, '')  // 分隔线 --- / *** / ___
          .replace(/\*{1,2}([^*]+)\*{1,2}/g, '$1')          // **粗体** / *斜体*
          .replace(/`([^`]+)`/g, '$1')                       // `代码`
          .replace(/^\s*[-*]\s+/gm, '· ')                    // 列表项
          .replace(/\n{3,}/g, '\n\n')                        // 多余空行
          .trim();
        notes.textContent = md;
        notes.hidden = !md;
      }
      if (info.has_update) {
        badge.textContent = `新版 ${info.latest}`;
        badge.hidden = false;
        const size = info.apk_size ? ` · ${(info.apk_size / 1024 / 1024).toFixed(1)} MB` : '';
        say(info.apk_url
          ? `发现新版本 ${info.latest}${size}，点「下载并安装」升级。`
          : `发现新版本 ${info.latest}，这次发布没有 APK 包，可去发布页查看。`);
        btnDownload.hidden = !info.apk_url;
      } else {
        say(`已是最新版本 ${info.current}，无需升级。`);
      }
    } catch (_) {
      say('检查更新失败，请检查网络后再试', true);
    } finally {
      btnCheck.disabled = false;
    }
  }

  function pollStatus() {
    stopPolling();
    timer = setInterval(async () => {
      try {
        const st = await (await fetch('/api/update/status')).json();
        showProgress(st.progress || 0);
        if (st.phase === 'ready') {
          stopPolling();
          unlock();
          say('下载完成，正在调起安装器…');
          const r = await post('/api/update/install');
          if (r.ok) say('已调起系统安装器，按弹窗提示完成安装即可。');
          else if (r.need_permission) { askInstallPermission(r.error); }
          else { say(r.error || '安装器没能打开，可去发布页手动下载', true); btnDownload.hidden = false; }
        } else if (st.phase === 'error') {
          stopPolling();
          unlock();
          progress.hidden = true;
          btnDownload.hidden = false;
          say(st.error || '下载失败，请重试', true);
        }
      } catch (_) {
        stopPolling();
        unlock();
        say('下载状态获取失败，请重试', true);
      }
    }, 600);
  }

  btnCheck.addEventListener('click', doCheck);
  btnDownload.addEventListener('click', async () => {
    btnDownload.disabled = true;
    btnCheck.disabled = true;
    showProgress(0);
    say('正在下载安装包…');
    try {
      const r = await post('/api/update/download', apkUrl ? { url: apkUrl } : {});
      if (!r.ok) {
        unlock();
        progress.hidden = true;
        say(r.error || '无法开始下载', true);
        return;
      }
      pollStatus();
    } catch (_) {
      unlock();
      progress.hidden = true;
      say('无法开始下载，请检查网络', true);
    }
  });

  // 首页入口 /me#update-block：跳进来就自动检查一次，不用再点一遍
  if (location.hash === '#update-block' || location.hash === '#update') doCheck();
}

document.addEventListener('DOMContentLoaded', () => {
  /* ⚠️ 分两批：首屏必需的先跑，其余等主线程空下来。
     切 Tab 是整页跳转，这批 init 每次都要重跑；全挤在 DOMContentLoaded
     里会拖慢首屏（用户感知「切换标签很卡」）。
     initScrollTop / initTheme 必须同步 —— 前者决定首屏不停在半截字，
     后者决定首帧主题（虽然 SSR 已渲染，这里只做兜底纠正）。 */
  initViewportHeight();
  initScrollTop();
  initTheme();
  initSidebar();
  initFontSize();
  initDrill();
  initCheckin();
  initFirstRunWelcome();

  /* 首次启动引导：未登录 + 从没见过引导 → 拉去 /login?welcome=1。
     用户点「先逛逛」或登录成功后都会写 localStorage.welcome_seen，
     之后就不再打扰（重装 App 会重置，等于重新引导一次，符合预期）。
     只在首页跑，避免在每个页面都跳一次。 */
  function initFirstRunWelcome() {
    try {
      if (location.pathname !== '/') return;
      if (localStorage.getItem('welcome_seen')) return;
      /* 已登录的人不需要引导。异步查，命中才跳 —— 未登录时首页会先闪一下，
         这是可接受的（引导本来就该是少数情况）。 */
      fetch('/api/auth/status')
        .then(function (r) { return r.json(); })
        .then(function (j) {
          var d = j && j.data ? j.data : {};
          if (d.logged_in) {
            localStorage.setItem('welcome_seen', '1');
            return;
          }
          localStorage.setItem('welcome_seen', '1');   // 只引导一次，跳过去就标记
          location.replace('/login?welcome=1');
        })
        .catch(function () { /* 接口挂了不阻塞使用 */ });
    } catch (_) { /* localStorage 不可用时静默跳过 */ }
  }

  const idle = (fn) => {
    if ('requestIdleCallback' in window) {
      requestIdleCallback(fn, { timeout: 1200 });
    } else {
      setTimeout(fn, 60);
    }
  };
  idle(() => {
    initCopy();
    initLesson();
    initConsolePage();
    initClearConsole();
    initNotes();
    initSearch();
    initUpdate();
  });
});

/* ---------- 签到 / 打卡 ----------
   三个交互：
   1) 签到按钮 → POST /api/checkin/start → 整页刷新（页面是 SSR 的，刷新最省事）
   2) 签退按钮 → POST /api/checkin/end → 整页刷新
   3) 学习中的秒表：本地每秒 +1，但**以服务端返回的时刻为基准**重算，
      不用「页面打开后累加」—— 否则中途锁屏/切后台，秒表就停在原地了。
*/
function initCheckin() {
  const card = $('#checkin-card');
  if (!card) return;

  /* ---- 选中的 chip（科目 / 学习情况）---- */
  $$('.chip-row[data-field]', card).forEach(row => {
    row.addEventListener('click', (e) => {
      const btn = e.target.closest('.chip');
      if (!btn) return;
      Array.from(row.children).forEach(c => c.classList.toggle('is-active', c === btn));
    });
  });

  const pickedOf = (field) => {
    const el = card.querySelector(`.chip-row[data-field="${field}"] .chip.is-active`);
    return el ? { value: el.dataset.value || '', name: el.dataset.name || '' } : { value: '', name: '' };
  };

  /* ---- 签到 ---- */
  const startBtn = card.querySelector('[data-action="checkin-start"]');
  if (startBtn) {
    startBtn.addEventListener('click', async () => {
      const err = $('#checkin-error');
      const subject = pickedOf('subject');
      const mastery = pickedOf('mastery');
      const content = ($('#checkin-content')?.value || '').trim();

      startBtn.disabled = true;
      startBtn.classList.add('is-loading');
      try {
        const data = await postJSON('/api/checkin/start', {
          subject: subject.value,
          subject_name: subject.name,
          content,
          mastery: mastery.value,
        });
        if (!data.ok) { showCheckinError(err, data.error || '签到失败'); return; }
        location.reload();
      } catch (e) {
        showCheckinError(err, `请求失败：${e.message}`);
      } finally {
        startBtn.disabled = false;
        startBtn.classList.remove('is-loading');
      }
    });
  }

  /* ---- 签退 ---- */
  const endBtn = card.querySelector('[data-action="checkin-end"]');
  if (endBtn) {
    endBtn.addEventListener('click', async () => {
      const subject = pickedOf('subject');
      const mastery = pickedOf('mastery-end');
      const content = ($('#checkin-content-end')?.value || '').trim();

      endBtn.disabled = true;
      endBtn.classList.add('is-loading');
      try {
        const data = await postJSON('/api/checkin/end', {
          subject: subject.value,
          subject_name: subject.name,
          content,
          mastery: mastery.value,
        });
        if (!data.ok) { alert(data.error || '签退失败'); return; }
        location.reload();
      } catch (e) {
        alert(`请求失败：${e.message}`);
      } finally {
        endBtn.disabled = false;
        endBtn.classList.remove('is-loading');
      }
    });
  }

  /* ---- 秒表：以服务端时刻为基准 ----
     做法：签到时刻当 epoch 基准，用「本地单调计时」推进。
     页面隐藏再回来（visibilitychange）时重新对时，避免手机挂起后偏差累积。 */
  const elapsedEl = $('#checkin-elapsed');
  if (elapsedEl && card.dataset.running === '1') {
    const startedAt = new Date(card.dataset.startedAt);
    if (!isNaN(startedAt.getTime())) {
      let offset = 0;   // 页面隐藏期间丢掉的秒数，回来时补
      let lastTick = Date.now();

      const tick = () => {
        const nowMs = Date.now();
        // 系统休眠会让 Date.now() 直接跳很大一截，这里不修正 —— 跳了就跳了，
        // 反而是「真实过去的时间」，正是我们要的。
        const total = Math.max(0, Math.floor((nowMs - startedAt.getTime()) / 1000) + offset);
        elapsedEl.textContent = fmtHMS(total);
        lastTick = nowMs;
      };
      tick();
      setInterval(tick, 1000);

      document.addEventListener('visibilitychange', () => {
        if (document.visibilityState === 'visible') tick();
      });

      // 和服务器对一次时：防止用户改本机时间导致秒表跑飞
      fetch('/api/checkin').then(r => r.json()).then(d => {
        if (!d.ok || !d.open || !d.server_now) return;
        const serverNow = new Date(d.server_now).getTime();
        if (Math.abs(serverNow - Date.now()) > 60000) {
          // 偏差超过 1 分钟：以服务端时刻为锚，重算 startedAt
          const delta = serverNow - Date.now();
          const adjusted = new Date(startedAt.getTime() + delta);
          const total = Math.max(0, Math.floor((serverNow - adjusted.getTime()) / 1000));
          offset = 0;
          elapsedEl.textContent = fmtHMS(total);
        }
      }).catch(() => {});
    }
  }

  /* ---- 热力图：点方块看当天记录 ---- */
  const grid = $('#heat-grid');
  const info = $('#heat-dayinfo');
  if (grid && info) {
    grid.addEventListener('click', (e) => {
      const cell = e.target.closest('.heat-cell');
      if (!cell) return;
      $$('.heat-cell.is-picked', grid).forEach(c => c.classList.remove('is-picked'));
      cell.classList.add('is-picked');
      const iso = cell.dataset.iso;
      const minutes = Number(cell.dataset.minutes || 0);
      const [, m, d] = iso.split('-');
      const weekday = '日一二三四五六'[new Date(`${iso}T12:00:00`).getDay()];
      info.textContent = minutes > 0
        ? `${Number(m)} 月 ${Number(d)} 日 周${weekday} · ${minutes} 分钟`
        : `${Number(m)} 月 ${Number(d)} 日 周${weekday} · 无记录`;
    });
  }
}

/* 重渲染附件列表（上传后调用，避免整页刷新丢掉正文） */
function renderAttachmentList(items) {
  const list = $('.attach-list') || $('.attach-empty');
  const box = list ? list.parentElement : null;
  if (!box) return;

  box.querySelectorAll('.attach-list, .attach-empty').forEach(n => n.remove());
  if (!items.length) {
    const p = document.createElement('p');
    p.className = 'prose dim attach-empty';
    p.textContent = '还没有附件。点上面「插入图片/文件」上传。';
    box.appendChild(p);
    return;
  }

  const ul = document.createElement('ul');
  ul.className = 'attach-list';
  const IMG = /\.(png|jpe?g|gif|webp|svg)$/i;
  items.forEach(a => {
    const li = document.createElement('li');
    li.className = 'attach-item';

    const name = document.createElement('span');
    name.className = 'attach-name';
    name.textContent = a.name;

    const size = document.createElement('span');
    size.className = 'muted attach-size';
    size.textContent = `${(a.size / 1024).toFixed(1)} KB`;

    const btn = document.createElement('button');
    btn.className = 'btn btn-ghost';
    btn.textContent = IMG.test(a.name) ? '插入图片' : '插入链接';
    btn.addEventListener('click', () => {
      const bodyEl = $('#note-body');
      if (!bodyEl) return;
      const snippet = IMG.test(a.path) ? `![${a.name}](/${a.path})` : `[${a.name}](/${a.path})`;
      const start = bodyEl.selectionStart;
      bodyEl.value = bodyEl.value.slice(0, start) + snippet + bodyEl.value.slice(bodyEl.selectionEnd);
      bodyEl.dispatchEvent(new Event('input'));
    });

    li.append(name, size, btn);
    ul.appendChild(li);
  });
  box.appendChild(ul);
}

/* 从 Content-Disposition 里取文件名（优先 RFC 5987 的 filename*=UTF-8''） */
function exportFilename(disposition, fallbackLabel) {
  const m = /filename\*\s*=\s*UTF-8''([^;]+)/i.exec(disposition);
  if (m) { try { return decodeURIComponent(m[1].replace(/"/g, '')); } catch (_) {} }
  const m2 = /filename\s*=\s*"?([^";]+)"?/i.exec(disposition);
  if (m2) return m2[1].trim();
  const ext = { Markdown: 'md', HTML: 'html', PDF: 'pdf', ZIP: 'zip' };
  const key = Object.keys(ext).find(k => fallbackLabel.includes(k));
  return `笔记.${key ? ext[key] : 'txt'}`;
}

/* 触发下载。`href` 是 **data URL**（不是 Blob URL）。

   为什么不用 URL.createObjectURL：Android WebView 里 blob URL 走内部数据通道，
   不经过下载管理器，DownloadListener 收不到回调 —— 表现就是「点了没反应」。
   data URL 是纯字符串，WebView 会正常交给 DownloadListener，原生层再 base64 解码。
*/
function downloadBlob(href, filename) {
  const a = document.createElement('a');
  a.href = href;
  a.download = filename;
  a.rel = 'noopener';
  document.body.appendChild(a);
  a.click();
  setTimeout(() => a.remove(), 5000);
}

function showCheckinError(el, text) {
  if (!el) { alert(text); return; }
  el.textContent = text;
  el.hidden = false;
  el.classList.add('is-error');
}

function fmtHMS(total) {
  const h = Math.floor(total / 3600);
  const m = Math.floor((total % 3600) / 60);
  const s = total % 60;
  const p = (n) => String(n).padStart(2, '0');
  return `${p(h)}:${p(m)}:${p(s)}`;
}


/* ---- 软键盘 / 可视区高度适配 --------------------------------------------
   ⚠️ 为什么不用 window.innerHeight：
     键盘弹起时它有时变、有时不变（取决于 WebView 的 adjustResize 设置），
     而 visualViewport.height 是**真实可见区域**，跨 WebView 一致。
   ⚠️ 为什么加 .kb-open：
     Android WebView 弹起键盘后，position:fixed 的悬浮 Tab 栏会浮到键盘上方，
     既挡住输入区又难看（实测：Tab 跑到屏幕中部、下方留一圈被裁切的残影）。
     键盘期间直接隐藏它 —— 用户正在答题，不需要导航。
   ------------------------------------------------------------------------- */
function initViewportHeight() {
  const root = document.documentElement;
  const vv = window.visualViewport;
  let base = 0;       // 键盘未弹出时的可视高度基线
  let frame = 0;
  let editing = false;

  const apply = () => {
    frame = 0;
    const h = vv ? vv.height : window.innerHeight;
    if (!h) return;

    root.style.setProperty('--app-h', h + 'px');

    /* 基线只在「非编辑态」且更高时更新。
       ⚠️ 不能无脑取 max：地址栏收起时 h 会变大，那是正常现象；
          但不能在编辑态更新，否则键盘压小视口后基线跟着变小，
          差值永远算不出来 —— 键盘检测就永久失效。 */
    if (!editing) {
      if (!base || h > base - 20) base = h;
    }

    /* 判定键盘：正在编辑，且当前可视高度比基线小得多。
       120px 阈值既能抓住键盘（通常 250~400px），又能忽略地址栏（~50px）。 */
    const kbOpen = editing && base > 0 && (base - h > 120);
    root.classList.toggle('kb-open', kbOpen);
  };

  const schedule = () => {
    if (frame) return;
    frame = requestAnimationFrame(apply);
  };

  /* 用 focusin/focusout 跟踪「是否正在编辑」，比读 activeElement 可靠 ——
     某些 WebView 在键盘弹起瞬间会先 blur 再 focus。 */
  document.addEventListener('focusin', (e) => {
    const el = e.target;
    if (el && el.matches && el.matches('input, textarea, [contenteditable]')) {
      editing = true;
      // 等键盘动画结束再校准
      setTimeout(() => {
        schedule();
        try { el.scrollIntoView({ block: 'center', behavior: 'smooth' }); }
        catch (_) {}
      }, 320);
    }
  }, true);

  document.addEventListener('focusout', () => {
    // 延时：连点两个输入框时，focusout→focusin 之间不该判定为「结束编辑」
    setTimeout(() => {
      const a = document.activeElement;
      if (!a || !a.matches || !a.matches('input, textarea, [contenteditable]')) {
        editing = false;
        schedule();
      }
    }, 150);
  }, true);

  if (vv) {
    vv.addEventListener('resize', schedule);
    vv.addEventListener('scroll', schedule);
  }
  window.addEventListener('resize', schedule);
  window.addEventListener('orientationchange', schedule);
  window.addEventListener('pageshow', schedule);

  apply();
}
