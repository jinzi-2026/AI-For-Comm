(function () {
  'use strict';
  var $ = function (id) { return document.getElementById(id); };
  var TERMINAL = ['done', 'error', 'cancelled', 'interrupted'];
  var STATUS = { queued: '等待执行', running: '正在运行', waiting_approval: '等待你的决定', paused: '已暂停', pause_requested: '正在暂停', cancelling: '正在取消', done: '已完成', error: '执行失败', cancelled: '已取消', interrupted: '已中断' };
  var EVENT = { status: '运行状态更新', progress: '研究阶段更新', checkpoint: '检查点已保存', evidence: '新证据已记录', approval: '等待人工审批', decision: '人工决定已记录', skill_started: '技能开始执行', warning: '运行提醒', complete: '任务执行完成', error: '任务执行失败', cancelled: '任务已取消', resumed: '任务已恢复', end: '事件流结束' };
  var MODE = { agent: { title: '问道', session: '专家讨论', icon: 'counsel' }, assistant: { title: '自由探索', session: '自由探索', icon: 'studio' } };
  var state = { mode: document.body.dataset.page, capabilities: null, projects: [], sessions: [], runs: [], messages: [], project: null, session: null, currentRun: null, events: [], evidence: [], agent: 'comm_agent', skill: null, inspector: 'trace', sources: new Set(), stream: null, reconnect: null, runToken: 0, loadToken: 0, loading: true, submitting: false, modalAction: null, approvalDrafts: {}, drafts: { agent: { question: '', use_web: true, max_model_calls: 80 }, assistant: { question: '', use_web: false, max_model_calls: 80 } } };

  function el(tag, className, text) { var item = document.createElement(tag); if (className) item.className = className; if (text !== undefined && text !== null) item.textContent = String(text); return item; }
  function icon(name) { var svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg'); var use = document.createElementNS('http://www.w3.org/2000/svg', 'use'); use.setAttribute('href', '#i-' + name); svg.appendChild(use); return svg; }
  function button(text, className, action) { var item = el('button', className || 'button secondary'); item.type = 'button'; if (action) item.dataset.action = action; item.textContent = text; return item; }
  function saved(key, value) { try { if (value === undefined) return localStorage.getItem('comm.' + key); localStorage.setItem('comm.' + key, value); } catch (e) { return null; } return null; }
  function fmtTime(value) { if (!value) return '—'; var date = new Date(typeof value === 'number' ? value * 1000 : value); return isNaN(date.getTime()) ? '—' : date.toLocaleString('zh-CN', { month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit' }); }
  function shortId(id) { return id ? id.slice(0, 8).toUpperCase() : '—'; }
  function skillName(id) { var skill = ((state.capabilities || {}).skills || []).find(function (s) { return s.id === id; }); return skill ? skill.name : (id || '科研助手'); }
  function currentSkill() { return ((state.capabilities || {}).skills || []).find(function (s) { return s.id === state.skill; }); }
  function runById(id) { return state.runs.find(function (r) { return r.id === id; }); }
  function sessionBusy() { return !!state.session && state.runs.some(function (r) { return r.session_id === state.session.id && TERMINAL.indexOf(r.status) < 0; }); }
  function showError(error) { showToast(error && error.message ? error.message : '操作失败，请检查本地服务。', 'err'); }
  function textarea(value, placeholder, className) { var input = el('textarea', className || ''); input.value = value || ''; input.placeholder = placeholder || ''; input.maxLength = 20000; return input; }
  function field(labelText, control, hint) { var label = el('label', 'form-field'); var head = el('span', '', labelText); if (hint) head.appendChild(el('small', '', hint)); label.append(head, control); return label; }
  async function entries(url, key) { var result = [], after = 0; while (true) { var data = await api(url + (url.indexOf('?') >= 0 ? '&' : '?') + 'limit=1000&after=' + after); var batch = data[key]; result = result.concat(batch); if (batch.length < 1000) return result; after = batch[batch.length - 1].seq; } }

  function renderMode() {
    var panel = $('modePanel'); if (!panel) return;
    panel.replaceChildren(); renderExperts();
    var draft = state.drafts[state.mode];
    var form = el('form', 'chat-composer');
    var chips = el('div', 'selected-tools');
    var input = textarea(draft.question, state.mode === 'assistant' ? '写下你的想法，或点击加号选择一项 Skill…' : '向所选专家提问…', 'chat-input');
    input.maxLength = 2000; input.required = true; input.setAttribute('aria-label', '对话输入');
    input.addEventListener('input', function () { draft.question = input.value; input.style.height = 'auto'; input.style.height = Math.min(180, input.scrollHeight) + 'px'; });
    input.addEventListener('keydown', function (event) { if (event.key === 'Enter' && !event.shiftKey && !event.isComposing) { event.preventDefault(); if (form.requestSubmit) form.requestSubmit(); else submitRun(); } });
    var tools = el('div', 'composer-tools');
    var plus = button('', 'composer-plus'); plus.appendChild(icon('plus')); plus.setAttribute('aria-label', state.mode === 'assistant' ? '选择 Skill 和本次设置' : '本次对话设置'); plus.setAttribute('aria-expanded', 'false');
    var menu = buildToolMenu(input);
    plus.addEventListener('click', function () { var open = menu.hidden; menu.hidden = !open; plus.setAttribute('aria-expanded', String(open)); if (open) renderSources(menu); });
    tools.appendChild(plus);
    tools.appendChild(el('span', 'composer-hint', state.mode === 'assistant' ? '自由选择能力 · Enter 发送' : '当前专家连续对话 · Enter 发送'));
    var send = button('', 'send-button'); send.type = 'submit'; send.dataset.action = 'submit-run'; send.appendChild(icon('arrow')); send.setAttribute('aria-label', '发送'); send.disabled = state.loading || state.submitting || sessionBusy() || !state.capabilities;
    tools.appendChild(send); form.append(chips, input, tools, menu);
    form.addEventListener('submit', function (event) { event.preventDefault(); submitRun(); });
    panel.appendChild(form); renderChips();
  }

  function buildToolMenu(input) {
    var menu = el('div', 'skill-menu'); menu.hidden = true; menu.setAttribute('aria-label', '对话工具');
    if (state.mode === 'assistant') {
      menu.appendChild(el('h3', '', '本次调用一项 Skill'));
      ((state.capabilities || {}).skills || []).forEach(function (skill) {
        var item = button('', 'skill-menu-item' + (state.skill === skill.id ? ' active' : '')); item.dataset.skill = skill.id;
        item.append(icon('layers'), el('span', '', skill.name));
        item.querySelector('span').appendChild(el('small', '', skill.description));
        item.title = skill.availability.reason;
        item.addEventListener('click', function () { state.skill = state.skill === skill.id ? null : skill.id; menu.hidden = true; input.focus(); renderMode(); showToast(state.skill ? '已选择“' + skill.name + '”，仅用于下一次发送。' : '已取消技能选择，继续普通对话。', 'ok'); });
        menu.appendChild(item);
      });
      menu.appendChild(el('div', 'menu-separator'));
      menu.appendChild(el('h3', '', '本次材料与偏好'));
      var sources = el('div', 'skill-sources'); menu.appendChild(sources);
    }
    var prefs = el('div', 'menu-preferences'), draft = state.drafts[state.mode];
    var webLabel = el('label', 'check-option'), web = el('input'); web.type = 'checkbox'; web.checked = draft.use_web; web.id = 'useWeb';
    web.addEventListener('change', function () { draft.use_web = web.checked; }); webLabel.append(web, document.createTextNode('允许公网文献检索'));
    var budgetLabel = el('label', 'budget-option'); budgetLabel.appendChild(document.createTextNode('模型调用预算'));
    var budget = el('input'); budget.type = 'number'; budget.id = 'modelBudget'; budget.min = 1; budget.max = 500; budget.step = 1; budget.value = draft.max_model_calls;
    budget.addEventListener('input', function () { draft.max_model_calls = Number(budget.value); }); budgetLabel.append(budget, document.createTextNode('次'));
    prefs.append(webLabel, budgetLabel); menu.appendChild(prefs);
    return menu;
  }

  function renderSources(menu) {
    if (!menu) return;
    var box = menu.querySelector('.skill-sources'); if (!box) return; box.replaceChildren();
    if (!state.skill) { box.appendChild(el('div', 'menu-empty', '选择 Skill 后，可在此显式引用已有结果。')); return; }
    var completed = state.runs.filter(function (run) { return run.status === 'done'; });
    if (!completed.length) { box.appendChild(el('div', 'menu-empty', '本项目还没有可引用的已完成结果。')); return; }
    var list = el('div', 'source-list');
    completed.forEach(function (run) {
      var label = el('label', 'source-item'), check = el('input'); check.type = 'checkbox'; check.checked = state.sources.has(run.id); check.disabled = !check.checked && state.sources.size >= 5;
      check.addEventListener('change', function () { if (check.checked) state.sources.add(run.id); else state.sources.delete(run.id); renderSources(menu); renderChips(); });
      var copy = el('span', '', run.question); copy.appendChild(el('small', '', skillName(run.skill_id) + ' · ' + shortId(run.id))); label.append(check, copy); list.appendChild(label);
    });
    box.appendChild(list);
  }

  function renderChips() {
    var box = document.querySelector('.selected-tools'); if (!box) return; box.replaceChildren();
    var skill = currentSkill();
    if (skill) { var chip = el('span', 'tool-chip'); chip.append(icon('layers'), document.createTextNode(skill.name)); var remove = button(''); remove.appendChild(icon('close')); remove.setAttribute('aria-label', '取消本次技能'); remove.addEventListener('click', function () { state.skill = null; renderMode(); }); chip.appendChild(remove); box.appendChild(chip); }
    state.sources.forEach(function (id) { var run = runById(id); if (!run) return; var source = el('span', 'tool-chip source-chip'); source.append(icon('link'), el('span', '', run.question)); var remove = button(''); remove.appendChild(icon('close')); remove.setAttribute('aria-label', '移除此来源'); remove.addEventListener('click', function () { state.sources.delete(id); renderMode(); }); source.appendChild(remove); box.appendChild(source); });
  }

  function renderExperts() {
    var box = $('expertPicker'); box.replaceChildren();
    var showPicker = state.mode === 'agent' && !!state.capabilities;
    box.classList.toggle('expert-picker', showPicker);
    if (!showPicker) return;
    box.appendChild(el('span', '', '当前专家'));
    var select = el('select'); select.setAttribute('aria-label', '选择对话专家'); select.disabled = state.loading || sessionBusy();
    state.capabilities.agents.forEach(function (agent) { var option = el('option', '', agent.name); option.value = agent.id; option.selected = agent.id === state.agent; select.appendChild(option); });
    select.addEventListener('change', function () { selectAgent(select.value); });
    box.append(select, el('small', '', sessionBusy() ? '任务结束后可更换专家' : '不会在对话中自动切换'));
  }

  function renderProjects() {
    var list = $('projectList'); list.replaceChildren();
    if (!state.projects.length) { list.appendChild(el('div', 'sidebar-loading', '首次发送时创建项目')); return; }
    state.projects.forEach(function (project) { var item = button('', 'project-item' + (state.project && project.id === state.project.id ? ' active' : '')); item.append(icon('folder'), el('span', '', project.title)); item.addEventListener('click', function () { loadProject(project.id); }); list.appendChild(item); });
  }

  function renderSessions() {
    var list = $('sessionList'); list.replaceChildren(); if (!state.project) return;
    var sessions = state.sessions.filter(function (s) { return s.mode === state.mode; });
    if (!sessions.length) { list.appendChild(el('div', 'sidebar-loading', '一段新的探索即将开始')); return; }
    sessions.forEach(function (session) { var item = button('', 'session-item' + (state.session && session.id === state.session.id ? ' active' : '')); item.title = MODE[session.mode].title; item.append(icon(MODE[session.mode].icon), el('span', '', session.title), el('small', '', session.mode === 'agent' ? '问道' : '探索')); item.addEventListener('click', function () { selectSession(session.id); }); list.appendChild(item); });
  }

  function renderMessages() {
    var area = $('conversation'); area.replaceChildren();
    $('chatWelcome').hidden = !!state.messages.length || sessionBusy();
    state.messages.forEach(function (message) {
      var card = el('article', 'message-card ' + (message.role === 'user' ? 'user' : 'assistant'));
      var head = el('div', 'message-head');
      var label = message.role === 'user' ? '你的输入' : (message.skill_id ? skillName(message.skill_id) : (state.mode === 'agent' && state.session ? agentShort(state.session.agent) : '科研助手'));
      head.append(el('span', 'message-role', label), el('span', '', message.skill_id ? (message.role === 'user' ? '本次技能调用' : '显式技能结果') : '连续对话'), el('span', 'mono', fmtTime(message.created_at)));
      var body = el('div', 'message-body'); renderRichText(body, message.content || ''); card.append(head, body);
      if (message.role !== 'user' && message.run_id) {
        var run = runById(message.run_id), actions = el('div', 'message-actions');
        var evidence = button('查看本次证据', 'text-button'); evidence.prepend(icon('layers')); evidence.addEventListener('click', function () { state.inspector = 'evidence'; openInspector(); openRun(message.run_id); }); actions.appendChild(evidence);
        if (run && run.status === 'done' && state.mode === 'assistant') {
          var cite = button('引用此结果', 'text-button'); cite.prepend(icon('link')); cite.addEventListener('click', function () { if (state.sources.size >= 5 && !state.sources.has(run.id)) { showToast('最多引用五个结果，请先移除一个来源。', 'warn'); return; } state.sources.add(run.id); renderMode(); showToast('已加入来源；请从加号选择本次要用的 Skill。', 'ok'); }); actions.appendChild(cite);
        }
        card.appendChild(actions);
        if (message.skill_id) card.appendChild(el('div', 'evaluation-note', '技能完成不代表科学结论通过，请结合证据核对来源与适用条件。'));
      }
      area.appendChild(card);
    });
    if (sessionBusy()) { var pending = el('div', 'pending-message'); pending.append(el('i'), el('span', '', '正在思考与执行，过程与证据可随时查看…')); area.appendChild(pending); }
  }

  function renderRichText(container, text) {
    var lines = String(text).replace(/\r\n?/g, '\n').split('\n'), paragraph = [], list = null, code = null;
    function flushParagraph() { if (paragraph.length) { container.appendChild(el('p', '', paragraph.join('\n'))); paragraph = []; } }
    function flushList() { if (list) { container.appendChild(list); list = null; } }
    lines.forEach(function (line) {
      if (line.indexOf('```') === 0) { flushParagraph(); flushList(); if (code) { container.appendChild(code); code = null; } else { code = el('pre'); code.dataset.language = line.slice(3).trim(); } return; }
      if (code) { code.appendChild(document.createTextNode((code.textContent ? '\n' : '') + line)); return; }
      var heading = line.match(/^(#{1,3})\s+(.+)$/), bullet = line.match(/^\s*[-*+]\s+(.+)$/), ordered = line.match(/^\s*\d+[.、)]\s+(.+)$/);
      if (heading) { flushParagraph(); flushList(); container.appendChild(el('h' + Math.min(3, heading[1].length + 1), '', heading[2])); }
      else if (bullet || ordered) { flushParagraph(); var type = ordered ? 'ol' : 'ul'; if (!list || list.tagName.toLowerCase() !== type) { flushList(); list = el(type); } list.appendChild(el('li', '', (bullet || ordered)[1])); }
      else if (!line.trim()) { flushParagraph(); flushList(); } else { flushList(); paragraph.push(line); }
    });
    flushParagraph(); flushList(); if (code) container.appendChild(code);
  }

  function renderInspector() {
    document.querySelectorAll('[data-inspector]').forEach(function (tab) { var active = tab.dataset.inspector === state.inspector; tab.classList.toggle('active', active); tab.setAttribute('aria-selected', active ? 'true' : 'false'); });
    $('evidenceCount').textContent = state.evidence.length ? String(state.evidence.length) : ''; $('runCount').textContent = state.runs.length ? String(state.runs.length) : '';
    var run = state.currentRun; $('inspectorStatus').textContent = run ? (STATUS[run.status] || run.status) : '待命'; $('runIndicator').classList.toggle('busy', sessionBusy());
    var body = $('inspectorBody'); body.replaceChildren();
    if (state.inspector === 'evidence') renderEvidence(body); else if (state.inspector === 'runs') renderRuns(body); else renderTrace(body);
    if (run && (run.approvals || []).some(function (a) { return a.status === 'pending'; }) && TERMINAL.indexOf(run.status) < 0 && run.control !== 'cancel') openInspector();
  }
  function openInspector() { $('inspector').hidden = false; $('toggleInspector').setAttribute('aria-expanded', 'true'); }
  function closeInspector() { $('inspector').hidden = true; $('toggleInspector').setAttribute('aria-expanded', 'false'); }
  function renderTrace(body) {
    var run = state.currentRun;
    if (!run) { var empty = el('div', 'empty-state-small', '发起任务后，这里会显示真实运行事件、人工审批与产物。'); empty.prepend(icon('activity')); body.appendChild(empty); return; }
    var overview = el('div', 'run-overview'); overview.append(el('div', 'status-chip ' + run.status, STATUS[run.status] || run.status), el('div', 'run-title', run.input.question), el('div', 'run-id', 'RUN / ' + run.id));
    var tokens = (run.usage || []).reduce(function (sum, item) { return sum + (item.tokens && item.tokens.total_tokens ? item.tokens.total_tokens : 0); }, 0);
    var metrics = el('div', 'run-metrics'); metrics.append(el('span', '', 'MODEL ' + run.model_calls), el('span', '', 'TOKENS ' + (tokens || '—')), el('span', '', 'STAGE ' + (run.checkpoint_stage || 0))); overview.appendChild(metrics);
    if (run.error) overview.appendChild(el('p', 'skill-footnote', run.error));
    var controls = el('div', 'run-controls');
    if (TERMINAL.indexOf(run.status) < 0) { if (run.status !== 'paused' && run.status !== 'pause_requested') controls.appendChild(button('暂停', 'button secondary small', 'pause')); if (run.status === 'paused' || run.status === 'pause_requested') controls.appendChild(button('继续', 'button primary small', 'resume')); controls.appendChild(button('取消', 'button danger small', 'cancel')); }
    else if (run.status === 'error' || run.status === 'interrupted') controls.appendChild(button('从检查点恢复', 'button primary small', 'resume'));
    if (controls.children.length) overview.appendChild(controls); body.appendChild(overview);
    var pending = TERMINAL.indexOf(run.status) < 0 && run.control !== 'cancel' ? (run.approvals || []).filter(function (item) { return item.status === 'pending'; }) : [];
    if (pending.length) { body.appendChild(el('div', 'section-label', 'WAITING FOR HUMAN')); pending.forEach(function (approval) { body.appendChild(approvalCard(approval)); }); }
    var artifacts = ((run.result || {}).artifacts || []);
    if (artifacts.length) { body.appendChild(el('div', 'section-label', 'ARTIFACTS')); var list = el('div', 'artifact-list'); artifacts.forEach(function (artifact) { var link = el('a', 'artifact-link', artifact.name); link.href = artifact.download_url; link.prepend(icon('file')); list.appendChild(link); }); body.appendChild(list); }
    body.appendChild(el('div', 'section-label', 'EVENT TIMELINE'));
    if (!state.events.length) { body.appendChild(el('div', 'empty-inline', '尚未记录运行事件。')); return; }
    var timeline = el('div', 'timeline'); state.events.slice(-40).reverse().forEach(function (event, index) { var item = el('div', 'timeline-item' + (index === 0 ? ' latest' : '')); item.append(el('b', '', event.step_name || EVENT[event.event] || event.event), el('p', '', event.detail || event.message || event.status || event.kind || ''), el('time', '', String(event.seq).padStart(3, '0') + ' · ' + fmtTime(event.created_at))); timeline.appendChild(item); }); body.appendChild(timeline);
  }
  function approvalCard(approval) {
    var draft = state.approvalDrafts[approval.id] || { note: '', topic: approval.payload.topic || '', angles: (approval.payload.angles || []).map(function (angle) { return Object.assign({}, angle); }) }; state.approvalDrafts[approval.id] = draft;
    var card = el('div', 'approval-card'); card.dataset.approval = approval.id; card.append(el('h3', '', approval.kind === 'plan' ? '确认研究规划' : approval.kind === 'compute' ? '确认代码执行' : '需要你的决定'), el('p', '', approval.payload.message || '请核对以下内容，再决定是否继续。'));
    if (approval.kind !== 'plan') card.appendChild(el('pre', '', JSON.stringify(approval.payload, null, 2)));
    if (approval.kind === 'plan') {
      var topic = el('input'); topic.value = draft.topic; topic.dataset.planTopic = approval.id; topic.maxLength = 2000; topic.addEventListener('input', function () { draft.topic = topic.value; }); card.appendChild(field('研究主题', topic));
      draft.angles.forEach(function (angle) { var row = el('div', 'plan-angle'); row.dataset.planAngle = approval.id; var select = el('select'); ['math', 'comm', 'hw', 'sim'].forEach(function (name) { var option = el('option', '', name); option.value = name; option.selected = name === angle.expert; select.appendChild(option); }); var question = textarea(angle.question, ''); question.maxLength = 2000; select.addEventListener('change', function () { angle.expert = select.value; }); question.addEventListener('input', function () { angle.question = question.value; }); row.append(select, question); card.appendChild(row); });
    }
    var note = textarea(draft.note, '可选：写明人工要求或拒绝原因。', 'approval-note'); note.maxLength = 5000; note.dataset.note = approval.id; note.addEventListener('input', function () { draft.note = note.value; }); card.appendChild(note);
    var actions = el('div', 'approval-actions'), approve = button('批准并继续', 'button primary small'), reject = button('拒绝并停止', 'button danger small'); approve.dataset.decide = 'approve'; approve.dataset.approvalId = approval.id; reject.dataset.decide = 'reject'; reject.dataset.approvalId = approval.id; actions.append(approve, reject); card.appendChild(actions); return card;
  }
  function renderEvidence(body) { if (!state.currentRun) { body.appendChild(el('div', 'empty-state-small', '尚未选择任务。')); return; } if (!state.evidence.length) { body.appendChild(el('div', 'empty-state-small', '该任务尚未记录证据。')); return; } state.evidence.slice().reverse().forEach(function (entry) { var detail = el('details', 'evidence-item'), summary = el('summary'); summary.append(el('span', 'evidence-kind', entry.kind), el('time', '', '#' + entry.seq)); var data = el('div', 'evidence-data'); data.appendChild(el('pre', '', JSON.stringify(entry.data, null, 2))); detail.append(summary, data); body.appendChild(detail); }); }
  function renderRuns(body) { var runs = state.runs.filter(function (r) { return !state.session || r.session_id === state.session.id; }); if (!runs.length) { body.appendChild(el('div', 'empty-state-small', '本会话还没有运行记录。')); return; } runs.forEach(function (run) { var card = el('div', 'run-item' + (state.currentRun && run.id === state.currentRun.id ? ' active' : '')), open = button('', 'run-item-button'), top = el('div', 'run-item-top'); top.append(el('span', 'status-chip ' + run.status, STATUS[run.status] || run.status), el('span', 'run-id', shortId(run.id))); open.append(top, el('span', 'run-item-title', run.question), el('time', '', skillName(run.skill_id) + ' · ' + fmtTime(run.created_at))); open.addEventListener('click', function () { state.inspector = 'trace'; openRun(run.id); }); card.appendChild(open); body.appendChild(card); }); }

  async function loadProject(id) {
    var token = ++state.loadToken; closeStream(); state.loading = true; renderMode();
    try {
      var results = await Promise.all([api('/api/workspace/projects/' + id), api('/api/workspace/projects/' + id + '/sessions'), api('/api/workspace/runs?project_id=' + id)]);
      if (token !== state.loadToken) return;
      if (!state.project || state.project.id !== id) state.sources.clear();
      state.project = results[0]; state.sessions = results[1].sessions; state.runs = results[2].runs; saved('project', id);
      var wanted = saved('session'), session = state.sessions.find(function (s) { return s.id === wanted && s.mode === state.mode; }) || state.sessions.find(function (s) { return s.mode === state.mode; });
      state.session = session || null; state.agent = session && session.agent ? session.agent : state.agent;
      if (session) saved('session', session.id);
      state.skill = null; state.currentRun = null; state.events = []; state.evidence = [];
      await refreshMessages(); renderProjects(); renderSessions(); renderMode();
      var latest = session && state.runs.find(function (r) { return r.session_id === session.id; }); if (latest) await openRun(latest.id); else renderInspector();
    } catch (error) { showError(error); }
    finally { if (token === state.loadToken) { state.loading = false; renderMode(); } }
  }
  async function createSession(title) {
    var session = await api('/api/workspace/projects/' + state.project.id + '/sessions', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ title: title || MODE[state.mode].session + ' · ' + new Date().toLocaleDateString('zh-CN'), mode: state.mode, agent: state.mode === 'agent' ? state.agent : null }) });
    state.sessions.unshift(session); return session;
  }
  async function ensureSession() {
    if (state.session) return state.session;
    if (!state.project) { var project = await api('/api/workspace/projects', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ title: '我的研究空间', description: '从自由提问开始的通信研究。' }) }); state.projects.unshift(project); state.project = project; saved('project', project.id); }
    state.session = await createSession(); saved('session', state.session.id); renderProjects(); renderSessions(); return state.session;
  }
  async function selectSession(id) { var session = state.sessions.find(function (s) { return s.id === id && s.mode === state.mode; }); if (!session) return; closeStream(); state.session = session; state.agent = session.agent || state.agent; state.skill = null; state.sources.clear(); saved('session', id); await refreshMessages(); renderSessions(); renderMode(); var latest = state.runs.find(function (r) { return r.session_id === id; }); state.currentRun = null; state.events = []; state.evidence = []; if (latest) await openRun(latest.id); else renderInspector(); }
  async function selectAgent(agent) { if (sessionBusy()) { showToast('当前会话有未结束任务，不能更换专家。', 'warn'); renderExperts(); return; } var previous = state.agent; state.agent = agent; renderExperts(); if (!state.session) return; try { state.session = await api('/api/workspace/sessions/' + state.session.id, { method: 'PATCH', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ agent: agent }) }); var index = state.sessions.findIndex(function (s) { return s.id === state.session.id; }); if (index >= 0) state.sessions[index] = state.session; renderExperts(); } catch (error) { state.agent = previous; renderExperts(); showError(error); } }
  async function refreshMessages() { if (!state.session) { state.messages = []; renderMessages(); return; } var id = state.session.id, messages = await entries('/api/workspace/sessions/' + id + '/messages', 'messages'); if (!state.session || state.session.id !== id) return; state.messages = messages; renderMessages(); }
  async function refreshRuns() { if (!state.project) return; var id = state.project.id, data = await api('/api/workspace/runs?project_id=' + id); if (!state.project || state.project.id !== id) return; state.runs = data.runs; renderInspector(); var submit = document.querySelector('[data-action="submit-run"]'); if (submit) submit.disabled = state.loading || state.submitting || sessionBusy(); renderExperts(); renderMessages(); }

  async function submitRun() {
    if (state.loading || state.submitting || sessionBusy()) return;
    var draft = state.drafts[state.mode], question = draft.question.trim(), budget = Number(draft.max_model_calls);
    if (!question) { showToast('先写下你想探索的问题。', 'warn'); return; }
    if (!Number.isInteger(budget) || budget < 1 || budget > 500) { showToast('模型调用预算需为 1 到 500 的整数。', 'warn'); return; }
    var skill = state.skill;
    var payload = { operation: skill ? 'skill' : 'chat', question: question, use_web: !!draft.use_web, max_model_calls: budget };
    if (skill) { payload.skill_id = skill; payload.inputs = { objective: question, material: '', source_run_ids: Array.from(state.sources) }; delete payload.question; }
    state.submitting = true; renderMode();
    try {
      await ensureSession();
      var run = await api('/api/workspace/sessions/' + state.session.id + '/runs', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload) });
      draft.question = ''; state.skill = null; state.sources.clear(); state.currentRun = run; state.events = []; state.evidence = []; state.inspector = 'trace';
      await Promise.all([refreshMessages(), refreshRuns()]); renderMode(); renderInspector(); connectStream(run.id);
      showToast(skill ? '本次技能已发起，对话仍保持自由。' : '消息已发送。', 'ok');
      $('chatScroll').scrollTop = $('chatScroll').scrollHeight;
    } catch (error) { showError(error); }
    finally { state.submitting = false; renderMode(); }
  }
  async function openRun(id) { var token = ++state.runToken; closeStream(); try { var results = await Promise.all([api('/api/workspace/runs/' + id), entries('/api/workspace/runs/' + id + '/evidence', 'evidence'), entries('/api/workspace/runs/' + id + '/events?stream=false', 'events')]); if (token !== state.runToken) return; state.currentRun = results[0]; state.evidence = results[1]; state.events = results[2]; renderInspector(); if (TERMINAL.indexOf(state.currentRun.status) < 0) connectStream(id); } catch (error) { showError(error); } }
  async function refreshRun(id, terminal) { try { var token = state.runToken, results = await Promise.all([api('/api/workspace/runs/' + id), entries('/api/workspace/runs/' + id + '/evidence', 'evidence')]); if (token !== state.runToken || !state.currentRun || state.currentRun.id !== id || state.currentRun.updated_at > results[0].updated_at) return; state.currentRun = results[0]; state.evidence = results[1]; terminal = terminal || TERMINAL.indexOf(state.currentRun.status) >= 0; if (terminal) { closeStream(); var events = await entries('/api/workspace/runs/' + id + '/events?stream=false', 'events'); if (token !== state.runToken || !state.currentRun || state.currentRun.id !== id) return; state.events = events; await Promise.all([refreshMessages(), refreshRuns()]); } renderInspector(); } catch (error) { showError(error); } }
  function closeStream() { if (state.stream) { state.stream.close(); state.stream = null; } if (state.reconnect) { clearTimeout(state.reconnect); state.reconnect = null; } }
  function connectStream(id) {
    closeStream(); var last = state.events.length ? state.events[state.events.length - 1].seq : 0, stream = new EventSource('/api/workspace/runs/' + id + '/events?after=' + last); state.stream = stream;
    stream.onmessage = function (message) { if (state.stream !== stream) return; var event; try { event = JSON.parse(message.data); } catch (e) { return; } event.seq = Number(message.lastEventId || event.seq || last + 1); if (!state.events.some(function (item) { return item.seq === event.seq; })) state.events.push(event); state.events.sort(function (a, b) { return a.seq - b.seq; }); var terminal = ['complete', 'error', 'cancelled'].indexOf(event.event) >= 0; renderInspector(); if (event.event === 'end') { stream.close(); if (state.stream === stream) state.stream = null; refreshRun(id, true); } else if (terminal || ['status', 'approval', 'decision', 'checkpoint', 'evidence'].indexOf(event.event) >= 0) refreshRun(id, terminal); };
    stream.onerror = function () { if (state.stream !== stream) return; stream.close(); state.stream = null; $('inspectorStatus').textContent = '正在恢复连接'; refreshRun(id, false).then(function () { if (!state.currentRun || state.currentRun.id !== id || TERMINAL.indexOf(state.currentRun.status) >= 0) return; state.reconnect = setTimeout(function () { connectStream(id); }, 1500); }); };
  }
  async function controlRun(action) { if (!state.currentRun) return; var id = state.currentRun.id; try { var run = await api('/api/workspace/runs/' + id + '/' + action, { method: 'POST' }); if (!state.currentRun || state.currentRun.id !== id) return; if (run.updated_at >= state.currentRun.updated_at) state.currentRun = run; renderInspector(); if (action === 'resume' && TERMINAL.indexOf(state.currentRun.status) < 0) connectStream(id); await refreshRuns(); } catch (error) { showError(error); } }
  async function decideApproval(id, action, target) { var note = document.querySelector('[data-note="' + id + '"]'), payload = { action: action, note: note ? note.value : '' }, approval = (state.currentRun.approvals || []).find(function (a) { return a.id === id; }); if (approval && approval.kind === 'plan' && action === 'approve') { var topic = document.querySelector('[data-plan-topic="' + id + '"]'), angles = Array.from(document.querySelectorAll('[data-plan-angle="' + id + '"]')).map(function (row) { return { expert: row.querySelector('select').value, question: row.querySelector('textarea').value }; }); payload.plan = { topic: topic.value, angles: angles }; } target.disabled = true; var runId = state.currentRun.id; try { var run = await api('/api/workspace/runs/' + runId + '/approvals/' + id, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload) }); if (!state.currentRun || state.currentRun.id !== runId) return; if (run.updated_at >= state.currentRun.updated_at) state.currentRun = run; renderInspector(); showToast(action === 'approve' ? '已记录批准决定。' : '已记录拒绝决定，任务将停止。', 'ok'); } catch (error) { target.disabled = false; showError(error); } }

  function openProjectModal() { var body = $('modalBody'); body.replaceChildren(); var title = el('input'); title.maxLength = 120; title.required = true; title.placeholder = '例如：大规模 MIMO 信道研究'; var description = textarea('', '可选：记录研究边界、数据背景与长期目标。'); description.maxLength = 10000; body.append(el('label', '', '项目名称'), title, el('label', '', '项目说明'), description); $('modalTitle').textContent = '新建研究项目'; $('modalConfirm').textContent = '创建项目'; state.modalAction = async function () { if (!title.value.trim()) { showToast('请填写项目名称。', 'warn'); return false; } var project = await api('/api/workspace/projects', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ title: title.value, description: description.value }) }); state.projects.unshift(project); await loadProject(project.id); return true; }; $('modal').showModal(); title.focus(); }
  function openSessionModal() { if (!state.project) { state.drafts[state.mode].question = ''; renderMode(); showToast('发送第一条消息后，将自动创建研究项目与对话。', 'ok'); return; } closeStream(); state.session = null; state.messages = []; state.currentRun = null; state.events = []; state.evidence = []; state.skill = null; state.sources.clear(); state.drafts[state.mode].question = ''; saved('session', ''); renderSessions(); renderMode(); renderMessages(); renderInspector(); }

  if (!MODE[state.mode]) { if (location.hash === '#agent') location.replace('/experts'); else if (location.hash === '#assistant') location.replace('/studio'); return; }
  document.querySelector('.inspector-tabs').addEventListener('click', function (event) { var tab = event.target.closest('[data-inspector]'); if (tab) { state.inspector = tab.dataset.inspector; renderInspector(); } });
  $('inspectorBody').addEventListener('click', function (event) { var control = event.target.closest('[data-action]'), decision = event.target.closest('[data-decide]'); if (decision) decideApproval(decision.dataset.approvalId, decision.dataset.decide, decision); else if (control) controlRun(control.dataset.action); });
  $('toggleInspector').addEventListener('click', function () { if ($('inspector').hidden) openInspector(); else closeInspector(); }); $('closeInspector').addEventListener('click', closeInspector);
  $('toggleHistory').addEventListener('click', function () { var shell = $('chatShell'); if (window.innerWidth <= 760) shell.classList.toggle('history-open'); else shell.classList.toggle('history-closed'); $('toggleHistory').setAttribute('aria-expanded', String(window.innerWidth <= 760 ? shell.classList.contains('history-open') : !shell.classList.contains('history-closed'))); });
  $('newProject').addEventListener('click', openProjectModal); $('newSession').addEventListener('click', openSessionModal);
  $('modalConfirm').addEventListener('click', async function (event) { event.preventDefault(); if (!state.modalAction) return; var confirm = $('modalConfirm'); confirm.disabled = true; try { if (await state.modalAction()) $('modal').close(); } catch (error) { showError(error); } finally { confirm.disabled = false; } });
  document.addEventListener('keydown', function (event) {
    if (event.key !== 'Escape') return;
    closeInspector();
    $('chatShell').classList.remove('history-open');
    if (window.innerWidth <= 760) $('toggleHistory').setAttribute('aria-expanded', 'false');
  });
  async function init() {
    renderMode(); renderInspector();
    try {
      state.capabilities = await api('/api/workspace/capabilities');
      state.projects = (await api('/api/workspace/projects')).projects;
      renderProjects(); renderMode();
      var preferred = saved('project'), project = state.projects.find(function (p) { return p.id === preferred; }) || state.projects[0];
      if (project) await loadProject(project.id);
      else { state.loading = false; renderMode(); }
    } catch (error) {
      state.loading = false;
      $('modePanel').replaceChildren(el('div', 'connection-error', '无法读取本地工作空间：' + error.message));
      showError(error);
    }
  }
  init();
}());
