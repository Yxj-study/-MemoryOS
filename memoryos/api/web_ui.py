from __future__ import annotations

WEB_UI_HTML = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>拾忆 · MemoryOS — 个人数字记忆空间</title>
<style>
  :root {
    --bg: #0f1115;
    --bg-elev: #171a21;
    --bg-card: #1d212b;
    --border: rgba(255, 255, 255, 0.08);
    --text: #eceef2;
    --muted: #98a0b3;
    --warm: #e5a96c;
    --warm-soft: rgba(229, 169, 108, 0.14);
    --accent: #7da6ff;
    --ok: #6cd4a0;
    --danger: #f07b7b;
    --radius: 14px;
  }
  * { box-sizing: border-box; margin: 0; padding: 0; }
  body {
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "PingFang SC", "Microsoft YaHei", sans-serif;
    background: radial-gradient(circle at 18% 12%, rgba(229,169,108,0.08), transparent 45%),
                radial-gradient(circle at 82% 88%, rgba(125,166,255,0.08), transparent 45%),
                var(--bg);
    color: var(--text);
    min-height: 100vh;
    display: flex;
  }
  aside {
    width: 236px;
    background: rgba(23, 26, 33, 0.88);
    backdrop-filter: blur(12px);
    border-right: 1px solid var(--border);
    padding: 24px 14px;
    display: flex;
    flex-direction: column;
    gap: 6px;
  }
  .brand { padding: 4px 12px 18px; }
  .brand h1 { font-size: 20px; letter-spacing: 0.5px; color: var(--warm); font-weight: 600; }
  .brand p { font-size: 12px; color: var(--muted); margin-top: 4px; }
  .nav-btn {
    border: none;
    background: transparent;
    color: var(--muted);
    text-align: left;
    padding: 10px 12px;
    border-radius: 10px;
    cursor: pointer;
    font-size: 14px;
    transition: all 0.16s ease;
  }
  .nav-btn:hover { background: rgba(255,255,255,0.05); color: var(--text); }
  .nav-btn.active { background: var(--warm-soft); color: var(--warm); font-weight: 500; }
  main { flex: 1; padding: 28px 34px; max-width: 1120px; margin: 0 auto; width: 100%; }
  .panel { display: none; animation: fadeIn 0.2s ease; }
  .panel.active { display: block; }
  @keyframes fadeIn { from { opacity: 0; transform: translateY(4px); } to { opacity: 1; transform: translateY(0); } }
  h2 { font-size: 22px; font-weight: 600; margin-bottom: 6px; }
  .subtitle { color: var(--muted); font-size: 13px; margin-bottom: 20px; }
  .grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(210px, 1fr)); gap: 14px; margin-bottom: 20px; }
  .card {
    background: var(--bg-card);
    border: 1px solid var(--border);
    border-radius: var(--radius);
    padding: 18px;
  }
  .stat-val { font-size: 28px; font-weight: 600; color: var(--warm); margin-top: 6px; }
  .stat-lbl { font-size: 12px; color: var(--muted); }
  .input-row { display: flex; gap: 10px; margin-top: 12px; flex-wrap: wrap; }
  input, textarea, select {
    background: var(--bg-elev);
    border: 1px solid var(--border);
    color: var(--text);
    border-radius: 10px;
    padding: 10px 12px;
    font-size: 14px;
    outline: none;
  }
  input:focus, textarea:focus, select:focus { border-color: var(--warm); }
  textarea { width: 100%; min-height: 76px; resize: vertical; }
  button.primary {
    background: var(--warm);
    color: #161412;
    border: none;
    border-radius: 10px;
    padding: 10px 18px;
    font-weight: 600;
    cursor: pointer;
  }
  button.ghost {
    background: transparent;
    color: var(--text);
    border: 1px solid var(--border);
    border-radius: 10px;
    padding: 8px 14px;
    cursor: pointer;
  }
  .chat-box {
    background: var(--bg-elev);
    border: 1px solid var(--border);
    border-radius: var(--radius);
    padding: 16px;
    min-height: 280px;
    max-height: 440px;
    overflow-y: auto;
    display: flex;
    flex-direction: column;
    gap: 12px;
  }
  .bubble { padding: 12px 14px; border-radius: 12px; max-width: 82%; line-height: 1.6; font-size: 14px; }
  .bubble.user { align-self: flex-end; background: var(--warm-soft); border: 1px solid rgba(229,169,108,0.28); }
  .bubble.ai { align-self: flex-start; background: var(--bg-card); border: 1px solid var(--border); }
  .meta { font-size: 11px; color: var(--muted); margin-top: 6px; }
  .pill { display: inline-block; font-size: 11px; padding: 2px 8px; border-radius: 999px; background: rgba(125,166,255,0.14); color: var(--accent); margin-right: 6px; }
  .pill.warm { background: var(--warm-soft); color: var(--warm); }
  .list-item { padding: 14px; border-bottom: 1px solid var(--border); }
  .list-item:last-child { border-bottom: none; }
  #starfield { width: 100%; height: 320px; background: #0c0e13; border-radius: var(--radius); border: 1px solid var(--border); }
</style>
</head>
<body>
  <aside>
    <div class="brand">
      <h1>拾忆 · MemoryOS</h1>
      <p>面向数十年的个人数字记忆空间</p>
    </div>
    <button class="nav-btn active" onclick="showTab('home', this)">首页概览</button>
    <button class="nav-btn" onclick="showTab('chat', this)">AI 对话</button>
    <button class="nav-btn" onclick="showTab('memories', this)">我的记忆</button>
    <button class="nav-btn" onclick="showTab('timeline', this)">人生时间轴</button>
    <button class="nav-btn" onclick="showTab('pastself', this)">往日的我</button>
    <button class="nav-btn" onclick="showTab('identity', this)">共同记忆 · AI档案</button>
    <button class="nav-btn" onclick="showTab('relations', this)">人物关系</button>
    <button class="nav-btn" onclick="showTab('starmap', this)">记忆星图</button>
    <button class="nav-btn" onclick="showTab('data', this)">数据管理与迁移</button>
    <button class="nav-btn" onclick="showTab('settings', this)">模型与隐私设置</button>
  </aside>

  <main>
    <section id="tab-home" class="panel active">
      <h2>欢迎回到你的数字记忆空间</h2>
      <p class="subtitle">开放 JSONL 账本优先 · 本地隐私红线保护 · 跨设备跨模型长期可迁移</p>
      <div class="grid" id="stats-grid"></div>
      <div class="card">
        <h3 style="margin-bottom:8px;">快速记录一条记忆</h3>
        <textarea id="quick-mem-content" placeholder="写下今天发生的事、一个愿望或一次想法变化..."></textarea>
        <div class="input-row">
          <select id="quick-mem-type">
            <option value="episodic">情景记忆</option>
            <option value="goal">目标与愿望</option>
            <option value="emotional">情感记忆</option>
            <option value="semantic">语义与偏好</option>
            <option value="growth">成长与认知变化</option>
            <option value="relationship">人物关系</option>
          </select>
          <select id="quick-mem-privacy">
            <option value="private">私人（默认仅本地）</option>
            <option value="public">公开</option>
            <option value="highly_sensitive">高度敏感（严禁出网）</option>
          </select>
          <button class="primary" onclick="addQuickMemory()">存入账本</button>
        </div>
      </div>
    </section>

    <section id="tab-chat" class="panel">
      <h2>与「拾忆」对话</h2>
      <p class="subtitle">基于混合检索（FAISS + BM25 + RRF）与记忆溯源作答，不编造未记录事实。</p>
      <div class="chat-box" id="chat-log"></div>
      <div class="input-row">
        <input id="chat-input" style="flex:1;" placeholder="问问过去的自己，或者聊聊今天..." />
        <select id="chat-privacy">
          <option value="private">私人</option>
          <option value="public">公开</option>
          <option value="highly_sensitive">高度敏感</option>
        </select>
        <button class="primary" onclick="sendChat()">发送</button>
      </div>
    </section>

    <section id="tab-memories" class="panel">
      <h2>我的记忆</h2>
      <p class="subtitle">支持混合检索、置顶豁免衰减、版本修正与永久删除。</p>
      <div class="input-row" style="margin-bottom:16px;">
        <input id="mem-search-q" style="flex:1;" placeholder="搜索记忆内容、年份、人物或愿望..." />
        <button class="primary" onclick="searchMemories()">混合检索</button>
        <button class="ghost" onclick="loadMemories()">显示全部</button>
      </div>
      <div class="card" id="memories-list"></div>
    </section>

    <section id="tab-timeline" class="panel">
      <h2>人生时间轴</h2>
      <p class="subtitle">按年月回看经历、目标与成长轨迹。</p>
      <div id="timeline-box"></div>
    </section>

    <section id="tab-pastself" class="panel">
      <h2>往日的我</h2>
      <p class="subtitle">严格时间防火墙：只可见截至指定时间点当时已知的真实记录，杜绝事后视角泄漏。</p>
      <div class="card" style="margin-bottom:16px;">
        <div class="input-row">
          <input id="past-cutoff" type="datetime-local" value="2026-12-31T23:59" />
          <input id="past-label" placeholder="时代标签（如：2026年的我）" value="2026年的我" />
          <button class="ghost" onclick="createSnapshot()">生成时代快照</button>
        </div>
        <div class="input-row">
          <input id="past-question" style="flex:1;" placeholder="例如：你现在最大的愿望是什么？" />
          <button class="primary" onclick="askPastSelf()">跨时空对话</button>
        </div>
      </div>
      <div class="chat-box" id="past-chat-log"></div>
    </section>

    <section id="tab-identity" class="panel">
      <h2>共同记忆与独立 AI 身份档案</h2>
      <p class="subtitle">人格档案与模型权重彻底解耦，更换模型后延续交流风格与演进记录。</p>
      <div class="card" id="identity-box"></div>
    </section>

    <section id="tab-relations" class="panel">
      <h2>人物关系</h2>
      <p class="subtitle">记录家人、导师、朋友与同事的时间有效关系。</p>
      <div class="card" id="relations-box"></div>
    </section>

    <section id="tab-starmap" class="panel">
      <h2>记忆星图</h2>
      <p class="subtitle">按记忆类型与重要度呈现的轻量级个人星图视图。</p>
      <canvas id="starfield" width="960" height="320"></canvas>
    </section>

    <section id="tab-data" class="panel">
      <h2>数据管理与跨设备迁移</h2>
      <p class="subtitle">SHA-256 完整性校验、开放 JSONL 账本、加密数字记忆包一键备份与索引重建。</p>
      <div class="card">
        <div class="input-row">
          <button class="primary" onclick="verifyIntegrity()">校验账本完整性</button>
          <button class="ghost" onclick="rebuildIndex()">重建 FAISS 向量索引</button>
        </div>
        <pre id="data-ops-out" style="margin-top:14px;font-size:12px;color:var(--muted);white-space:pre-wrap;"></pre>
      </div>
    </section>

    <section id="tab-settings" class="panel">
      <h2>模型与隐私设置</h2>
      <p class="subtitle">云端 OpenAI Compatible API（GLM / DeepSeek / Qwen）与本地 Ollama 随时热切换；私密数据默认仅本地处理且禁止静默降级至云端。</p>
      <div class="card" id="models-box"></div>
    </section>
  </main>

<script>
async function api(path, opts = {}) {
  const res = await fetch(path, { headers: { 'Content-Type': 'application/json' }, ...opts });
  const data = await res.json();
  if (!res.ok) throw new Error(data.detail || JSON.stringify(data));
  return data;
}
function showTab(name, btn) {
  document.querySelectorAll('.panel').forEach(p => p.classList.remove('active'));
  document.querySelectorAll('.nav-btn').forEach(b => b.classList.remove('active'));
  document.getElementById('tab-' + name).classList.add('active');
  if (btn) btn.classList.add('active');
  if (name === 'home') loadStats();
  if (name === 'memories') loadMemories();
  if (name === 'timeline') loadTimeline();
  if (name === 'identity') loadIdentity();
  if (name === 'relations') loadRelations();
  if (name === 'starmap') drawStarMap();
  if (name === 'settings') loadModels();
}
async function loadStats() {
  const s = await api('/api/v1/stats');
  document.getElementById('stats-grid').innerHTML = [
    ['活跃记忆', s.memories_active],
    ['历史对话', s.conversations],
    ['人物关系', s.relations],
    ['时代快照', s.snapshots],
    ['AI 档案版本', 'v' + s.identity_version],
    ['向量索引条数', s.vector_count],
  ].map(([k,v]) => `<div class="card"><div class="stat-lbl">${k}</div><div class="stat-val">${v}</div></div>`).join('');
}
async function addQuickMemory() {
  const content = document.getElementById('quick-mem-content').value.trim();
  if (!content) return;
  await api('/api/v1/memories', {
    method: 'POST',
    body: JSON.stringify({
      content,
      memory_type: document.getElementById('quick-mem-type').value,
      privacy_level: document.getElementById('quick-mem-privacy').value,
    })
  });
  document.getElementById('quick-mem-content').value = '';
  loadStats();
  alert('已写入开放账本并同步向量索引');
}
async function sendChat() {
  const inp = document.getElementById('chat-input');
  const text = inp.value.trim();
  if (!text) return;
  inp.value = '';
  const log = document.getElementById('chat-log');
  log.innerHTML += `<div class="bubble user">${text}</div>`;
  try {
    const res = await api('/api/v1/chat', {
      method: 'POST',
      body: JSON.stringify({ message: text, privacy_level: document.getElementById('chat-privacy').value })
    });
    log.innerHTML += `<div class="bubble ai">${res.reply}<div class="meta">模型: ${res.provider}/${res.model} · 召回 ${res.retrieved_memories.length} 条记忆</div></div>`;
  } catch (e) {
    log.innerHTML += `<div class="bubble ai" style="border-color:var(--danger);">已阻止或失败：${e.message}</div>`;
  }
  log.scrollTop = log.scrollHeight;
}
async function loadMemories() {
  const list = await api('/api/v1/memories');
  renderMemories(list);
}
async function searchMemories() {
  const q = document.getElementById('mem-search-q').value.trim();
  if (!q) return loadMemories();
  const res = await api('/api/v1/memories/search', { method: 'POST', body: JSON.stringify({ query: q, top_k: 10 }) });
  renderMemories(res.results.map(r => r.memory));
}
function renderMemories(items) {
  document.getElementById('memories-list').innerHTML = items.length ? items.map(m => `
    <div class="list-item">
      <span class="pill warm">${m.memory_type}</span>
      <span class="pill">${m.privacy_level}</span>
      ${m.pinned ? '<span class="pill warm">已置顶</span>' : ''}
      <span style="font-size:12px;color:var(--muted);">${m.event_time.slice(0,10)} · ${m.memory_id}</span>
      <div style="margin-top:6px;">${m.content}</div>
    </div>
  `).join('') : '<p style="color:var(--muted);">暂无记忆记录</p>';
}
async function loadTimeline() {
  const tl = await api('/api/v1/timeline');
  const keys = Object.keys(tl);
  document.getElementById('timeline-box').innerHTML = keys.length ? keys.map(ym => `
    <div class="card" style="margin-bottom:14px;">
      <h3 style="color:var(--warm);margin-bottom:8px;">${ym}</h3>
      ${tl[ym].map(m => `<div class="list-item"><span class="pill">${m.memory_type}</span> ${m.content}</div>`).join('')}
    </div>
  `).join('') : '<div class="card" style="color:var(--muted);">时间轴尚无记录</div>';
}
async function createSnapshot() {
  const cutoff = new Date(document.getElementById('past-cutoff').value).toISOString();
  const label = document.getElementById('past-label').value || '历史快照';
  const snap = await api('/api/v1/past-self/snapshot', { method: 'POST', body: JSON.stringify({ cutoff_time: cutoff, label }) });
  document.getElementById('past-chat-log').innerHTML += `<div class="bubble ai">已封存快照「${snap.label}」：${snap.summary}</div>`;
}
async function askPastSelf() {
  const cutoff = new Date(document.getElementById('past-cutoff').value).toISOString();
  const label = document.getElementById('past-label').value || '历史快照';
  const question = document.getElementById('past-question').value.trim();
  if (!question) return;
  const log = document.getElementById('past-chat-log');
  log.innerHTML += `<div class="bubble user">${question}</div>`;
  try {
    const res = await api('/api/v1/past-self/chat', { method: 'POST', body: JSON.stringify({ question, cutoff_time: cutoff, label }) });
    log.innerHTML += `<div class="bubble ai">${res.reply}<div class="meta">时间防火墙截止 ${cutoff.slice(0,10)} · 溯源记忆 ${res.retrieved_memories.length} 条</div></div>`;
  } catch (e) {
    log.innerHTML += `<div class="bubble ai" style="border-color:var(--danger);">${e.message}</div>`;
  }
}
async function loadIdentity() {
  const id = await api('/api/v1/identity');
  document.getElementById('identity-box').innerHTML = `
    <h3 style="color:var(--warm);">${id.ai_name} · 档案版本 v${id.version}</h3>
    <p style="margin-top:8px;line-height:1.7;">${id.persona_description}</p>
    <p class="meta" style="margin-top:10px;">语言风格：${id.language_style} | 称呼：${id.user_address}</p>
    <p class="meta">边界声明：${id.consciousness_disclaimer}</p>
  `;
}
async function loadRelations() {
  const rels = await api('/api/v1/relations');
  document.getElementById('relations-box').innerHTML = rels.length
    ? rels.map(r => `<div class="list-item">${r.subject} — <span class="pill warm">${r.predicate}</span> — ${r.obj}</div>`).join('')
    : '<p style="color:var(--muted);">暂无人物关系记录</p>';
}
async function drawStarMap() {
  const mems = await api('/api/v1/memories');
  const canvas = document.getElementById('starfield');
  const ctx = canvas.getContext('2d');
  ctx.clearRect(0, 0, canvas.width, canvas.height);
  const colors = { goal: '#e5a96c', growth: '#6cd4a0', emotional: '#f07b7b', semantic: '#7da6ff', episodic: '#c9d1e0', relationship: '#c792ea' };
  mems.forEach((m, i) => {
    const x = 60 + ((i * 137) % (canvas.width - 120));
    const y = 40 + ((i * 89) % (canvas.height - 80));
    const r = 3 + m.importance * 6;
    ctx.beginPath();
    ctx.arc(x, y, r, 0, Math.PI * 2);
    ctx.fillStyle = colors[m.memory_type] || '#98a0b3';
    ctx.fill();
  });
}
async function verifyIntegrity() {
  const res = await api('/api/v1/migration/verify', { method: 'POST' });
  document.getElementById('data-ops-out').textContent = JSON.stringify(res, null, 2);
}
async function rebuildIndex() {
  const res = await api('/api/v1/migration/rebuild-index', { method: 'POST' });
  document.getElementById('data-ops-out').textContent = JSON.stringify(res, null, 2);
}
async function loadModels() {
  const m = await api('/api/v1/models');
  document.getElementById('models-box').innerHTML = `<pre style="font-size:13px;color:var(--muted);">${JSON.stringify(m, null, 2)}</pre>`;
}
loadStats();
</script>
</body>
</html>
"""
