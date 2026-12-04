(function () {
  'use strict';
  var $ = function (id) { return document.getElementById(id); };
  var TERMINAL = ['done', 'error', 'cancelled', 'interrupted'];
  var STATUS = { queued: '等待执行', running: '正在运行', waiting_approval: '等待你的决定', paused: '已暂停', pause_requested: '正在暂停', cancelling: '正在取消', done: '已完成', error: '执行失败', cancelled: '已取消', interrupted: '已中断' };
  var EVENT = { status: '运行状态更新', progress: '研究阶段更新', checkpoint: '检查点已保存', evidence: '新证据已记录', approval: '等待人工审批', decision: '人工决定已记录', skill_started: '技能开始执行', warning: '运行提醒', complete: '任务执行完成', error: '任务执行失败', cancelled: '任务已取消', resumed: '任务已恢复', end: '事件流结束' };
  var MODE = { agent: { title: '问道', session: '专家讨论', icon: 'counsel' }, assistant: { title: '自由探索', session: '自由探索', icon: 'studio' } };
  var state = { mode: document.body.dataset.page, capabilities: null, projects: [], sessions: [], runs: [], memories: [], documents: [], messages: [], project: null, session: null, currentRun: null, events: [], evidence: [], agent: 'comm_agent', skill: null, researchOptions: {}, inspector: 'trace', showAllRuns: false, sources: new Set(), stream: null, reconnect: null, runToken: 0, loadToken: 0, loading: true, submitting: false, modalAction: null, approvalDrafts: {}, drafts: { agent: { question: '', use_web: true, use_project_memory: false, use_project_knowledge: false, max_model_calls: 80 }, assistant: { question: '', material: '', use_web: false, use_project_memory: false, use_project_knowledge: false, max_model_calls: 80 } } };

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
    if (state.mode === 'assistant') { var browse = button('浏览全部 Skill', 'browse-skills'); browse.addEventListener('click', function () { plus.click(); }); tools.appendChild(browse); }
    tools.appendChild(el('span', 'composer-hint', state.mode === 'assistant' ? '主 Agent 对话 · 按需选择技能' : '当前专家连续对话 · Enter 发送'));
    var send = button('', 'send-button'); send.type = 'submit'; send.dataset.action = 'submit-run'; send.appendChild(icon('arrow')); send.setAttribute('aria-label', '发送'); send.disabled = state.loading || state.submitting || sessionBusy() || !state.capabilities;
    tools.appendChild(send); form.append(chips, input, tools, menu);
    form.addEventListener('submit', function (event) { event.preventDefault(); submitRun(); });
    panel.appendChild(form); renderChips();
  }

  function buildToolMenu(input) {
    var menu = el('div', 'skill-menu'); menu.hidden = true; menu.setAttribute('aria-label', '对话工具');
    if (state.mode === 'assistant') {
      menu.appendChild(el('h3', '', '选择本次使用的 Skill'));
      if (state.skill) { menu.appendChild(el('h3', '', '本次技能材料（可选）')); var material = textarea(state.drafts.assistant.material, '粘贴数据、代码或待分析材料', 'skill-material'); material.setAttribute('aria-label', '本次技能材料'); material.addEventListener('input', function () { state.drafts.assistant.material = material.value; }); menu.appendChild(material); }
      var selected = currentSkill();
      if (selected && selected.research_options) {
        menu.appendChild(el('h3', '', '研究条件（可暂不确定）'));
        Object.keys(selected.research_options).forEach(function (key) {
          var definition = selected.research_options[key], label = el('label', 'research-option', definition.title), select = el('select');
          select.setAttribute('aria-label', definition.title);
          Object.keys(definition.choices).forEach(function (value) { var option = el('option', '', definition.choices[value]); option.value = value; select.appendChild(option); });
          select.value = state.researchOptions[key] || 'unknown'; select.addEventListener('change', function () { state.researchOptions[key] = select.value; }); label.appendChild(select); menu.appendChild(label);
        });
        menu.appendChild(el('div', 'menu-empty', '自定义方法或模型请在问题或材料中说明。已有 MIMO LS/LMMSE 工具须具备对应输入；选择模型不表示完整仿真已接入。'));
      }
      var catalog = el('div', 'research-catalog');
      ((state.capabilities || {}).research_catalog || []).forEach(function (group) {
        var section = el('details', 'research-group'); section.appendChild(el('summary', '', group.name));
        group.tasks.forEach(function (task) {
          var row = el('div', 'research-task'), title = el('strong', '', task.name), note = el('small', '', (task.support === 'partial' ? '部分可执行 · ' : '辅助设计 · ') + task.boundary); row.append(title, note);
          if (task.skill_id) { var choose = button('选择任务', 'text-button'); choose.addEventListener('click', function () { state.skill = task.skill_id; state.researchOptions = {}; renderMode(); var plus = document.querySelector('.composer-plus'); if (plus) plus.click(); }); row.appendChild(choose); }
          section.appendChild(row);
        }); catalog.appendChild(section);
      });
      menu.appendChild(catalog);
      var search = el('input', 'skill-search'); search.type = 'search'; search.placeholder = '搜索信道估计、雨量、Verilog…'; search.setAttribute('aria-label', '搜索 Skill'); menu.appendChild(search);
      var listing = el('div', 'skill-catalog'); menu.appendChild(listing);
      function renderCatalog() {
        listing.replaceChildren(); var query = search.value.trim().toLowerCase(), groups = {};
        ((state.capabilities || {}).skills || []).forEach(function (skill) {
          if (query && [skill.name, skill.id, skill.category || '', skill.description].join(' ').toLowerCase().indexOf(query) < 0) return;
          var category = skill.category || ({literature_review:'知识',math_derivation:'数学',protocol_analysis:'通信',hardware_design:'硬件',simulation:'实验',verification:'实验',report_writing:'报告'}[skill.id]) || '其他';
          if (!groups[category]) groups[category] = []; groups[category].push(skill);
        });
        Object.keys(groups).forEach(function (category) {
          listing.appendChild(el('h3', 'skill-group-title', category));
          groups[category].forEach(function (skill) {
            var item = button('', 'skill-menu-item' + (state.skill === skill.id ? ' active' : '')); item.dataset.skill = skill.id;
            item.append(icon('layers'), el('span', '', skill.name)); item.querySelector('span').appendChild(el('small', '', skill.description));
            item.title = skill.availability.reason;
            item.addEventListener('click', function () { state.skill = state.skill === skill.id ? null : skill.id; state.researchOptions = {}; menu.hidden = true; renderMode(); var active = document.querySelector('.chat-input'); if (active) active.focus(); showToast(state.skill ? '已选择“' + skill.name + '”，由主 Agent 在下一次发送时使用。' : '已取消技能选择，继续普通对话。', 'ok'); });
            listing.appendChild(item);
          });
        });
        if (!listing.children.length) listing.appendChild(el('div', 'menu-empty', '没有找到匹配的 Skill，请尝试其他关键词。'));
      }
      search.addEventListener('input', renderCatalog); renderCatalog();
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
    var memoryLabel = el('label', 'check-option'), memory = el('input'); memory.type = 'checkbox'; memory.checked = !!draft.use_project_memory; memory.id = 'useProjectMemory';
    memory.addEventListener('change', function () { draft.use_project_memory = memory.checked; });
    memoryLabel.append(memory, document.createTextNode('本次使用项目记忆（将相关内容发给当前模型）'));
    var docLabel = el('label', 'check-option'), doc = el('input'); doc.type = 'checkbox'; doc.checked = !!draft.use_project_knowledge; doc.id = 'useProjectKnowledge';
    doc.addEventListener('change', function () { draft.use_project_knowledge = doc.checked; }); docLabel.append(doc, document.createTextNode('本次检索项目资料（相关内容将发给当前模型；比较时可能包含短篇全文）'));
    prefs.append(webLabel, memoryLabel, docLabel, budgetLabel); menu.appendChild(prefs);
    prefs.appendChild(el('small', 'memory-hint', '关闭记忆或资料检索不会清除当前对话中已有的内容；提交成功或切换项目时会重置这些选项。'));
    var manageMemory = button('管理项目记忆', 'text-button'), manageDocs = button('管理项目资料', 'text-button');
    function openManager(name) { menu.hidden = true; var toggle = document.querySelector('.composer-plus'); if (toggle) toggle.setAttribute('aria-expanded', 'false'); state.inspector = name; openInspector(); renderInspector(); }
    manageMemory.addEventListener('click', function () { openManager('memory'); });
    manageDocs.addEventListener('click', function () { openManager('documents'); });
    prefs.append(manageMemory, manageDocs);
    return menu;
  }

  function renderSources(menu) {
    if (!menu) return;
    var box = menu.querySelector('.skill-sources'); if (!box) return; box.replaceChildren();
    if (!state.skill) { box.appendChild(el('div', 'menu-empty', '选择 Skill 后，可在此显式引用已有结果。')); return; }
    var completed = state.runs.filter(function (run) { return run.status === 'done'; });
    if (!completed.length) { box.appendChild(el('div', 'menu-empty', '本项目还没有可引用的已完成结果。')); return; }
    box.appendChild(el('div', 'menu-empty', '引用后，将把结果文本、工具记录摘录及该结果使用的项目资料片段发给当前模型。'));
    var list = el('div', 'source-list');
    completed.forEach(function (run) {
      var label = el('label', 'source-item'), check = el('input'); check.type = 'checkbox'; check.checked = state.sources.has(run.id); check.disabled = !check.checked && state.sources.size >= 5;
      check.addEventListener('change', function () { if (check.checked) state.sources.add(run.id); else state.sources.delete(run.id); renderSources(menu); renderChips(); });
      var copy = el('span', '', run.question); copy.appendChild(el('small', '', skillName(run.skill_id) + ' · ' + shortId(run.id) + ' · 已结束，不代表结论已验证')); label.append(check, copy); list.appendChild(label);
    });
    box.appendChild(list);
  }

  function renderChips() {
    var box = document.querySelector('.selected-tools'); if (!box) return; box.replaceChildren();
    var skill = currentSkill();
    if (skill) { var chip = el('span', 'tool-chip'); chip.append(icon('layers'), document.createTextNode(skill.name)); var remove = button(''); remove.appendChild(icon('close')); remove.setAttribute('aria-label', '取消本次技能'); remove.addEventListener('click', function () { state.skill = null; renderMode(); }); chip.appendChild(remove); box.appendChild(chip); var addMaterial = button(state.drafts.assistant.material ? '编辑材料' : '添加材料', 'browse-skills'); addMaterial.addEventListener('click', function () { var plus = document.querySelector('.composer-plus'); if (plus) plus.click(); }); box.appendChild(addMaterial); }
    state.sources.forEach(function (id) { var run = runById(id); if (!run) return; var source = el('span', 'tool-chip source-chip'); source.append(icon('link'), el('span', '', run.question)); var remove = button(''); remove.appendChild(icon('close')); remove.setAttribute('aria-label', '移除此来源'); remove.addEventListener('click', function () { state.sources.delete(id); renderMode(); }); source.appendChild(remove); box.appendChild(source); });
    if (state.sources.size) box.appendChild(el('small', 'memory-hint', '引用结果、工具摘录及其项目资料片段将发送给当前模型。'));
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
      var label = message.role === 'user' ? '你的输入' : (state.mode === 'agent' && state.session ? agentShort(state.session.agent) : '科研主 Agent');
      head.append(el('span', 'message-role', label), el('span', '', message.skill_id ? 'Skill · ' + skillName(message.skill_id) : '连续对话'), el('span', 'mono', fmtTime(message.created_at)));
      var body = el('div', 'message-body'); renderRichText(body, message.content || ''); card.append(head, body);
      if (message.role !== 'user' && message.run_id) {
        var run = runById(message.run_id), actions = el('div', 'message-actions');
        var evidence = button('查看本次证据', 'text-button'); evidence.prepend(icon('layers')); evidence.addEventListener('click', function () { state.inspector = 'evidence'; openInspector(); openRun(message.run_id); }); actions.appendChild(evidence);
        if (run && run.status === 'done' && state.mode === 'assistant') {
          var cite = button('引用此结果', 'text-button'); cite.prepend(icon('link')); cite.addEventListener('click', function () { if (state.sources.size >= 5 && !state.sources.has(run.id)) { showToast('最多引用五个结果，请先移除一个来源。', 'warn'); return; } state.sources.add(run.id); renderMode(); showToast('已加入来源；请从加号选择本次要用的 Skill。', 'ok'); }); actions.appendChild(cite);
          var verify = button('交叉校验此结果', 'text-button'); verify.addEventListener('click', function () { if (state.sources.size >= 5 && !state.sources.has(run.id)) { showToast('最多引用五个结果，请先移除一个来源。', 'warn'); return; } state.sources.add(run.id); state.skill = 'verification'; renderMode(); showToast('已选择交叉校验 Skill 并引用此结果；请写下要核查的问题后发送。', 'ok'); var input = document.querySelector('.chat-input'); if (input) input.focus(); }); actions.appendChild(verify);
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
    function inline(target, content) {
      var parts = String(content).split(/(\*\*[^*\n]+\*\*|`[^`\n]+`)/g);
      parts.forEach(function (part) { if (part.startsWith('**') && part.endsWith('**')) target.appendChild(el('strong', '', part.slice(2, -2))); else if (part.startsWith('`') && part.endsWith('`')) target.appendChild(el('code', '', part.slice(1, -1))); else target.appendChild(document.createTextNode(part)); });
      return target;
    }
    function cells(line) { return line.trim().replace(/^\||\|$/g, '').split('|').map(function (s) { return s.trim(); }); }
    function isSeparator(line) { return /^\s*\|?\s*:?-{3,}:?\s*(?:\|\s*:?-{3,}:?\s*)+\|?\s*$/.test(line || ''); }
    function flushParagraph() { if (paragraph.length) { container.appendChild(inline(el('p'), paragraph.join('\n'))); paragraph = []; } }
    function flushList() { if (list) { container.appendChild(list); list = null; } }
    for (var idx = 0; idx < lines.length; idx++) {
      var line = lines[idx];
      if (line.indexOf('```') === 0) { flushParagraph(); flushList(); if (code) { container.appendChild(code); code = null; } else { code = el('pre'); code.dataset.language = line.slice(3).trim(); } continue; }
      if (code) { code.appendChild(document.createTextNode((code.textContent ? '\n' : '') + line)); continue; }
      if (line.indexOf('|') >= 0 && isSeparator(lines[idx + 1])) {
        flushParagraph(); flushList();
        var wrapper = el('div', 'message-table-wrap'), table = el('table'), head = el('thead'), headRow = el('tr');
        cells(line).forEach(function (cell) { headRow.appendChild(inline(el('th'), cell)); }); head.appendChild(headRow); table.appendChild(head);
        var tbody = el('tbody'); idx += 2;
        while (idx < lines.length && lines[idx].indexOf('|') >= 0 && lines[idx].trim()) {
          var row = el('tr'); cells(lines[idx]).forEach(function (cell) { row.appendChild(inline(el('td'), cell)); }); tbody.appendChild(row); idx++;
        }
        idx--; table.appendChild(tbody); wrapper.appendChild(table); container.appendChild(wrapper); continue;
      }
      var heading = line.match(/^(#{1,3})\s+(.+)$/), bullet = line.match(/^\s*[-*+]\s+(.+)$/), ordered = line.match(/^\s*\d+[.、)]\s+(.+)$/);
      if (heading) { flushParagraph(); flushList(); container.appendChild(inline(el('h' + Math.min(3, heading[1].length + 1)), heading[2])); }
      else if (bullet || ordered) { flushParagraph(); var type = ordered ? 'ol' : 'ul'; if (!list || list.tagName.toLowerCase() !== type) { flushList(); list = el(type); } list.appendChild(inline(el('li'), (bullet || ordered)[1])); }
      else if (!line.trim()) { flushParagraph(); flushList(); } else { flushList(); paragraph.push(line); }
    }
    flushParagraph(); flushList(); if (code) container.appendChild(code);
  }

  function renderInspector() {
    document.querySelectorAll('[data-inspector]').forEach(function (tab) { var active = tab.dataset.inspector === state.inspector; tab.classList.toggle('active', active); tab.setAttribute('aria-selected', active ? 'true' : 'false'); });
    $('evidenceCount').textContent = state.evidence.length ? String(state.evidence.length) : ''; $('runCount').textContent = state.runs.length ? String(state.runs.length) : '';
    var run = state.currentRun; $('inspectorStatus').textContent = run ? (STATUS[run.status] || run.status) : '待命'; $('runIndicator').classList.toggle('busy', sessionBusy());
    var body = $('inspectorBody'); body.replaceChildren();
    if (state.inspector === 'evidence') renderEvidence(body); else if (state.inspector === 'runs') renderRuns(body); else if (state.inspector === 'memory') renderMemory(body); else if (state.inspector === 'documents') renderDocuments(body); else renderTrace(body);
    if (run && (run.approvals || []).some(function (a) { return a.status === 'pending'; }) && TERMINAL.indexOf(run.status) < 0 && run.control !== 'cancel') openInspector();
  }
  function openInspector() { $('inspector').hidden = false; $('toggleInspector').setAttribute('aria-expanded', 'true'); }
  function closeInspector() { $('inspector').hidden = true; $('toggleInspector').setAttribute('aria-expanded', 'false'); }
  function renderTrace(body) {
    var run = state.currentRun;
    if (state.knowledge && state.knowledge.scopes) {
      var labels = {hardware: '硬件', simulation: '仿真', math: '数学', specialists: '专业技能'};
      var knowledge = el('div', 'run-overview');
      knowledge.appendChild(el('div', 'section-label', '知识检索状态'));
      state.knowledge.scopes.forEach(function (item) { knowledge.appendChild(el('div', 'skill-footnote', (labels[item.scope] || item.scope) + '：' + (item.state === 'ready' ? '关键词检索，向量索引已就绪' : '关键词检索（向量索引' + (item.state === 'stale' ? '需重建' : '不可用') + '）'))); });
      body.appendChild(knowledge);
    }
    if (!run) { var empty = el('div', 'empty-state-small', '发起任务后，这里会显示真实运行事件、人工审批与产物。'); empty.prepend(icon('activity')); body.appendChild(empty); return; }
    var overview = el('div', 'run-overview'); overview.append(el('div', 'status-chip ' + run.status, STATUS[run.status] || run.status), el('div', 'run-title', run.input.question), el('div', 'run-id', 'RUN / ' + run.id));
    if (run.input.use_project_memory) overview.appendChild(el('p', 'skill-footnote', '本次使用项目记忆：检索到 ' + (((run.metadata || {}).project_memory || []).length) + ' 条；详情见证据。'));
    if (run.input.use_project_knowledge) overview.appendChild(el('p', 'skill-footnote', '本次检索项目资料：找到 ' + (((run.metadata || {}).project_knowledge || []).length) + ' 个片段；详情见证据。'));
    var tokens = (run.usage || []).reduce(function (sum, item) { return sum + (item.tokens && item.tokens.total_tokens ? item.tokens.total_tokens : 0); }, 0);
    var metrics = el('div', 'run-metrics'); metrics.append(el('span', '', 'MODEL ' + run.model_calls), el('span', '', 'TOKENS ' + (tokens || '—')), el('span', '', 'STAGE ' + (run.checkpoint_stage || 0))); overview.appendChild(metrics);
    if (run.error) overview.appendChild(el('p', 'skill-footnote', run.error));
    var controls = el('div', 'run-controls');
    if (TERMINAL.indexOf(run.status) < 0) { if (run.status !== 'paused' && run.status !== 'pause_requested') controls.appendChild(button('暂停', 'button secondary small', 'pause')); if (run.status === 'paused' || run.status === 'pause_requested') controls.appendChild(button('继续', 'button primary small', 'resume')); controls.appendChild(button('取消', 'button danger small', 'cancel')); }
    else if (run.status === 'error' || run.status === 'interrupted') {
      if (run.error_code === 'model_budget_exhausted') {
        var budgetLabel = el('label', 'budget-option'); budgetLabel.appendChild(document.createTextNode('追加模型调用次数'));
        var resumeBudget = el('input'); resumeBudget.type = 'number'; resumeBudget.id = 'resumeBudget'; resumeBudget.min = 1; resumeBudget.max = 500; resumeBudget.value = 20; resumeBudget.step = 1;
        budgetLabel.appendChild(resumeBudget); controls.appendChild(budgetLabel);
        controls.appendChild(button('追加预算并恢复', 'button primary small', 'resume'));
      } else controls.appendChild(button('从检查点恢复', 'button primary small', 'resume'));
    }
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
      draft.angles.forEach(function (angle) { var row = el('div', 'plan-angle'); row.dataset.planAngle = approval.id; var select = el('select'); ['math', 'comm', 'hw', 'sim', 'data', 'instrument', 'model', 'lean'].forEach(function (name) { var option = el('option', '', name); option.value = name; option.selected = name === angle.expert; select.appendChild(option); }); var question = textarea(angle.question, ''); question.maxLength = 2000; select.addEventListener('change', function () { angle.expert = select.value; }); question.addEventListener('input', function () { angle.question = question.value; }); row.append(select, question); card.appendChild(row); });
    }
    var note = textarea(draft.note, '可选：写明人工要求或拒绝原因。', 'approval-note'); note.maxLength = 5000; note.dataset.note = approval.id; note.addEventListener('input', function () { draft.note = note.value; }); card.appendChild(note);
    var actions = el('div', 'approval-actions'), approve = button('批准并继续', 'button primary small'), reject = button('拒绝并停止', 'button danger small'); approve.dataset.decide = 'approve'; approve.dataset.approvalId = approval.id; reject.dataset.decide = 'reject'; reject.dataset.approvalId = approval.id; actions.append(approve, reject); card.appendChild(actions); return card;
  }
  function renderEvidence(body) { if (!state.currentRun) { body.appendChild(el('div', 'empty-state-small', '尚未选择任务。')); return; } if (!state.evidence.length) { body.appendChild(el('div', 'empty-state-small', '该任务尚未记录证据。')); return; } state.evidence.slice().reverse().forEach(function (entry) { var detail = el('details', 'evidence-item'), summary = el('summary'); summary.append(el('span', 'evidence-kind', entry.kind), el('time', '', '#' + entry.seq)); var data = el('div', 'evidence-data'); data.appendChild(el('pre', '', JSON.stringify(entry.data, null, 2))); detail.append(summary, data); body.appendChild(detail); }); }
  function renderRuns(body) { var toggle = button(state.showAllRuns ? '仅看当前对话' : '查看项目全部任务', 'button secondary small'); toggle.addEventListener('click', function () { state.showAllRuns = !state.showAllRuns; renderInspector(); }); body.appendChild(toggle); var runs = state.runs.filter(function (r) { return state.showAllRuns || !state.session || r.session_id === state.session.id; }); if (!runs.length) { body.appendChild(el('div', 'empty-state-small', state.showAllRuns ? '项目还没有运行记录。' : '本会话还没有运行记录。')); return; } runs.forEach(function (run) { var card = el('div', 'run-item' + (state.currentRun && run.id === state.currentRun.id ? ' active' : '')), open = button('', 'run-item-button'), top = el('div', 'run-item-top'); top.append(el('span', 'status-chip ' + run.status, STATUS[run.status] || run.status), el('span', 'run-id', shortId(run.id))); open.append(top, el('span', 'run-item-title', run.question), el('time', '', (run.mode === 'auto' ? '科研远征' : skillName(run.skill_id)) + ' · ' + fmtTime(run.created_at))); open.addEventListener('click', function () { state.inspector = 'trace'; openRun(run.id); }); card.appendChild(open); body.appendChild(card); }); }

  function renderMemory(body) {
    if (!state.project) { body.appendChild(el('div', 'empty-state-small', '请先创建或选择一个项目，再管理项目记忆。')); return; }
    var projectId = state.project.id, editing = null;
    body.appendChild(el('div', 'section-label', '项目记忆'));
    body.appendChild(el('p', 'skill-footnote', '只保存你主动填写的记录，默认不会发送给模型；在本次设置中勾选后，系统会按问题检索本项目相关记忆。关联来源不自动证明内容正确。归档和删除不会清除历史任务中已保存的快照。'));
    var kind = el('select'); kind.setAttribute('aria-label', '记忆类型');
    [['finding','研究发现'],['decision','研究决定'],['assumption','实验假设'],['failure','失败与教训'],['preference','工作偏好']].forEach(function (entry) { var option = el('option', '', entry[1]); option.value = entry[0]; kind.appendChild(option); });
    var content = textarea('', '例如：MIMO 实验使用训练集估计协方差。', 'memory-input'); content.maxLength = 1500; content.setAttribute('aria-label', '记忆内容');
    var source = el('select'); source.setAttribute('aria-label', '关联来源任务');
    function updateMemorySources(selected) {
      source.replaceChildren(); var none = el('option', '', '不关联任务'); none.value = ''; source.appendChild(none);
      state.runs.filter(function (r) { return r.status === 'done' || (kind.value === 'failure' && TERMINAL.indexOf(r.status) >= 0); }).forEach(function (r) { var opt = el('option', '', (r.question || '').slice(0, 45) + ' · ' + (STATUS[r.status] || r.status) + ' · ' + shortId(r.id)); opt.value = r.id; source.appendChild(opt); });
      source.value = selected || '';
    }
    kind.addEventListener('change', function () { updateMemorySources(source.value); }); updateMemorySources('');
    var save = button('保存记忆', 'button primary small');
    var cancel = button('取消修改', 'button secondary small'); cancel.hidden = true;
    cancel.addEventListener('click', function () { editing = null; content.value = ''; kind.value = 'finding'; source.value = ''; save.textContent = '保存记忆'; cancel.hidden = true; });
    save.addEventListener('click', async function () {
      if (!content.value.trim()) { showToast('请填写记忆内容。', 'warn'); return; }
      save.disabled = true;
      try {
        var payload = {content: content.value, kind: kind.value}; if (source.value) payload.source_run_id = source.value; if (editing) payload.supersedes = editing;
        await api('/api/workspace/projects/' + projectId + '/memories', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(payload)});
        if (!state.project || state.project.id !== projectId) return;
        state.memories = (await api('/api/workspace/projects/' + projectId + '/memories' + (state.memoryHistory ? '?history=1' : ''))).memories; renderInspector(); showToast('项目记忆已保存。', 'ok');
      } catch (error) { showError(error); } finally { save.disabled = false; }
    });
    body.append(field('类型', kind), field('内容', content), field('来源（可选）', source)); var actions = el('div', 'run-controls'); actions.append(save, cancel);
    if (state.currentRun && TERMINAL.indexOf(state.currentRun.status) >= 0) {
      var draftMemory = button('从当前任务草拟', 'button secondary small');
      draftMemory.addEventListener('click', async function () {
        var runId = state.currentRun.id;
        try { var candidate = await api('/api/workspace/projects/' + projectId + '/memory-candidate/' + runId); if (!state.project || state.project.id !== projectId || !state.currentRun || state.currentRun.id !== runId) return; editing = null; kind.value = candidate.kind; content.value = candidate.content; updateMemorySources(candidate.source_run_id); save.textContent = '保存记忆'; cancel.hidden = true; showToast('已填入待核验草稿，请检查后自行保存。', 'ok'); } catch (error) { showError(error); }
      }); actions.appendChild(draftMemory);
    }
    body.appendChild(actions);
    body.appendChild(el('div', 'section-label', '已保存的记忆'));
    var historyLabel = el('label', 'check-option'), history = el('input'); history.type = 'checkbox'; history.checked = !!state.memoryHistory; history.setAttribute('aria-label', '显示历史记忆');
    history.addEventListener('change', async function () { try { state.memoryHistory = history.checked; var rows = await api('/api/workspace/projects/' + projectId + '/memories' + (state.memoryHistory ? '?history=1' : '')); if (!state.project || state.project.id !== projectId) return; state.memories = rows.memories; renderInspector(); } catch (error) { showError(error); } });
    historyLabel.append(history, document.createTextNode('显示已归档和旧版本')); body.appendChild(historyLabel);
    if (!state.memories.length) { body.appendChild(el('div', 'empty-state-small', '还没有项目记忆。')); return; }
    state.memories.forEach(function (item) {
      var card = el('div', 'evidence-item'), label = {finding:'研究发现', decision:'研究决定', assumption:'实验假设', failure:'失败与教训', preference:'工作偏好'}[item.kind] || item.kind;
      card.append(el('strong', '', label + (item.status === 'archived' ? ' · 已归档' : item.status === 'superseded' ? ' · 旧版本' : '')), el('p', '', item.content), el('small', '', '用户记录 · ' + fmtTime(item.created_at) + (item.source_run_id ? ' · 来源 ' + shortId(item.source_run_id) : ' · 未关联来源')));
      var controls = el('div', 'run-controls'), edit = button('修改', 'button secondary small'), remove = button('归档', 'button secondary small');
      var showHistory = button('查看变更记录', 'button secondary small'), historyState = el('div', 'skill-footnote');
      showHistory.addEventListener('click', async function () {
        showHistory.disabled = true;
        try {
          var result = await api('/api/workspace/projects/' + projectId + '/memories/' + item.id + '/history');
          if (!state.project || state.project.id !== projectId) return;
          historyState.replaceChildren();
          historyState.appendChild(el('p', '', result.complete_since_creation ? '以下为系统记录的变更时间。' : '旧记忆的早期变更未记录，以下仅显示可查事件。'));
          var list = el('ul'), labels = {created:'创建', superseded:'被新版本替换', archived:'归档', restored:'恢复'};
          result.events.forEach(function (event) {
            var related = event.related_memory_id ? ' · 关联版本 ' + shortId(event.related_memory_id) : '';
            list.appendChild(el('li', '', (labels[event.event] || event.event) + ' · ' + fmtTime(event.recorded_at) + related));
          });
          if (!result.events.length) historyState.appendChild(el('p', '', '没有可查的变更记录。')); else historyState.appendChild(list);
          if (result.truncated) historyState.appendChild(el('p', '', '事件过多，仅展示前 500 条。'));
          historyState.appendChild(el('p', '', '这是系统记录时间，不代表现实中事实的生效时间。'));
        } catch (error) { showError(error); } finally { showHistory.disabled = false; }
      });
      controls.appendChild(showHistory); card.appendChild(historyState);
      if (item.source_run_id) { var verifySource = button('核对来源状态', 'button secondary small'), sourceState = el('p', 'skill-footnote'); verifySource.addEventListener('click', async function () { verifySource.disabled = true; try { var check = await api('/api/workspace/projects/' + projectId + '/memories/' + item.id + '/source-check'); if (!state.project || state.project.id !== projectId) return; var labels = {matches_snapshot:'与保存时的任务记录一致，不能证明结论正确', changed:'来源任务与保存时不同，请重新核查', unavailable:'来源任务不可用', not_linked:'未关联来源'}; sourceState.textContent = (labels[check.source_integrity] || '状态未知') + (check.snapshot_scope === 'legacy_result_error' ? ' · 旧快照未覆盖任务输入' : check.snapshot_scope === 'legacy_result_only' ? ' · 旧快照仅覆盖结果，未覆盖输入和错误文本' : check.snapshot_scope === 'input_result_error' ? ' · 已核对任务输入、输出与错误状态' : '') + ' · 核对时间 ' + fmtTime(check.checked_at); } catch (error) { showError(error); } finally { verifySource.disabled = false; } }); controls.appendChild(verifySource); card.appendChild(sourceState); }
      edit.addEventListener('click', function () { editing = item.id; content.value = item.content; kind.value = item.kind; updateMemorySources(item.source_run_id); save.textContent = '保存新版本'; cancel.hidden = false; content.focus(); });
      remove.textContent = item.status === 'archived' ? '恢复' : '归档';
      remove.addEventListener('click', async function () { remove.disabled = true; try { var action = item.status === 'archived' ? 'restore' : 'archive'; await api('/api/workspace/projects/' + projectId + '/memories/' + item.id, {method:'PATCH', headers:{'Content-Type':'application/json'}, body:JSON.stringify({action:action})}); if (!state.project || state.project.id !== projectId) return; state.memories = (await api('/api/workspace/projects/' + projectId + '/memories' + (state.memoryHistory ? '?history=1' : ''))).memories; renderInspector(); showToast(action === 'archive' ? '记忆已归档，不再参与新任务。' : '记忆已恢复。', 'ok'); } catch (error) { remove.disabled = false; showError(error); } });
      if (item.status === 'active') controls.append(edit, remove); else if (item.status === 'archived') controls.append(remove);
      if (item.status !== 'active') { var purge = button('永久删除', 'button danger small'); purge.addEventListener('click', async function () { if (!window.confirm('永久删除这条记忆？历史任务中已保存的记忆快照仍会保留。')) return; purge.disabled = true; try { await api('/api/workspace/projects/' + projectId + '/memories/' + item.id, {method:'DELETE'}); var rows = await api('/api/workspace/projects/' + projectId + '/memories?history=1'); if (!state.project || state.project.id !== projectId) return; state.memories = rows.memories; renderInspector(); showToast('记忆记录已删除，历史任务快照仍保留。', 'ok'); } catch (error) { purge.disabled = false; showError(error); } }); controls.appendChild(purge); }
      if (item.source_run_id) { var view = button('查看来源任务', 'button secondary small'); view.addEventListener('click', function () { state.inspector = 'evidence'; openRun(item.source_run_id); }); controls.appendChild(view); }
      card.appendChild(controls); body.appendChild(card);
    });
  }

  function renderDocuments(body) {
    if (!state.project) { body.appendChild(el('div', 'empty-state-small', '请先创建或选择一个项目，再添加资料。')); return; }
    var projectId = state.project.id;
    function addInspection(result, skill) {
      var previous = state.drafts.assistant.material.trim(), item = JSON.stringify(result, null, 2);
      var combined = previous ? previous + '\n\n---\n\n' + item : item;
      if (combined.length > 20000) { showToast('材料超过 20000 字，请先精简已有材料。', 'warn'); return; }
      state.skill = skill; state.drafts.assistant.material = combined; renderMode();
      showToast('摘要已追加到技能材料，请填写问题后发送。', 'ok');
    }
    body.appendChild(el('div', 'section-label', '项目资料'));
    body.appendChild(el('p', 'skill-footnote', '粘贴可供检索的文本，例如实验说明或论文摘录。资料保存在本项目中；仅勾选本次检索后，相关片段才会发送给模型。当前不支持直接解析 PDF 或表格。归档和删除不会清除历史任务中已保存的快照。'));
    body.appendChild(el('div', 'section-label', 'CSI 单帧质检'));
    body.appendChild(el('p', 'skill-footnote', '选择 MATLAB v5/v7 格式的单帧复数矩阵，最多 4 MB。文件仅发往本机服务进行统计，不作为项目资料长期保存，也不自动发给模型；暂不支持 v7.3 或批量处理。'));
    var matFile = el('input'); matFile.type = 'file'; matFile.accept = '.mat'; matFile.setAttribute('aria-label', '选择 CSI MAT 文件');
    var matVar = el('input'); matVar.value = 'h_matrix'; matVar.maxLength = 80; matVar.setAttribute('aria-label', 'CSI 变量名');
    var inspect = button('检查 CSI 文件', 'button secondary small');
    var output = el('div');
    inspect.addEventListener('click', async function () {
      if (!matFile.files.length) { showToast('请先选择 MAT 文件。', 'warn'); return; }
      if (matFile.files[0].size > 4000000) { showToast('单帧文件不能超过 4 MB。', 'warn'); return; }
      var form = new FormData(); form.append('file', matFile.files[0]); form.append('variable', matVar.value);
      inspect.disabled = true; output.replaceChildren();
      try {
        var result = await api('/api/workspace/projects/' + projectId + '/csi-inspect', {method:'POST', body:form});
        if (!state.project || state.project.id !== projectId) return;
        var antennas = (result.summary || {}).antennas || [], maxPower = Math.max.apply(null, antennas.map(function (a) { return a.mean_power_linear || 0; }).concat([0]));
        var chart = el('div', 'csi-chart'); chart.setAttribute('role', 'img'); chart.setAttribute('aria-label', '各接收天线的平均线性功率，未校准');
        chart.appendChild(el('strong', '', '各天线平均线性功率（未校准）'));
        antennas.forEach(function (a) { var row = el('div', 'csi-bar-row'); var value = a.mean_power_linear; var bar = el('span', 'csi-bar'); bar.style.width = (value !== null && maxPower > 0 ? 100 * value / maxPower : 0) + '%'; var track = el('span', 'csi-track'); track.appendChild(bar); row.append(el('span', '', '天线 ' + (a.antenna_index + 1)), track, el('span', '', value === null ? '无有效值' : Number(value).toPrecision(4))); chart.appendChild(row); });
        output.appendChild(chart);
        output.appendChild(el('pre', 'csi-result', JSON.stringify(result, null, 2)));
        if (state.mode === 'assistant') {
          var use = button('将摘要加入数据分析 Skill', 'button primary small');
          use.addEventListener('click', function () { addInspection(result, 'data_analysis'); });
          output.appendChild(use);
          var useIsac = button('将摘要加入 ISAC 降雨分析', 'button secondary small'); useIsac.addEventListener('click', function () { addInspection(result, 'isac_rainfall'); }); output.appendChild(useIsac);
        }
      } catch (error) { showError(error); } finally { inspect.disabled = false; }
    });
    body.append(field('CSI 文件', matFile), field('变量名（子载波 × 接收天线）', matVar), inspect, output);
    body.appendChild(el('div', 'section-label', '雨量 MAT 数据质检'));
    body.appendChild(el('p', 'skill-footnote', '支持包含 rain_mm_h 字段的单个 v5/v7 结构体，例如 OTT 或 Radar；最多 4 MB。仅统计数值，不解析时间、不计算累计雨量，原文件不作为项目资料长期保存。'));
    var rainFile = el('input'); rainFile.type = 'file'; rainFile.accept = '.mat'; rainFile.setAttribute('aria-label', '选择雨量 MAT 文件');
    var rainVar = el('input'); rainVar.value = 'OTT'; rainVar.maxLength = 80; rainVar.setAttribute('aria-label', '雨量结构体变量名');
    var inspectRain = button('检查雨量文件', 'button secondary small'), rainOutput = el('div');
    inspectRain.addEventListener('click', async function () {
      if (!rainFile.files.length) { showToast('请先选择雨量 MAT 文件。', 'warn'); return; }
      if (rainFile.files[0].size > 4000000) { showToast('MAT 文件不能超过 4 MB。', 'warn'); return; }
      var form = new FormData(); form.append('file', rainFile.files[0]); form.append('variable', rainVar.value);
      inspectRain.disabled = true; rainOutput.replaceChildren();
      try {
        var result = await api('/api/workspace/projects/' + projectId + '/rain-mat-inspect', {method:'POST', body:form});
        if (!state.project || state.project.id !== projectId) return;
        rainOutput.appendChild(el('pre', 'csi-result', JSON.stringify(result, null, 2)));
        if (state.mode === 'assistant') { var use = button('将摘要加入数据分析 Skill', 'button primary small'); use.addEventListener('click', function () { addInspection(result, 'data_analysis'); }); rainOutput.appendChild(use); var useIsac = button('将摘要加入 ISAC 降雨分析', 'button secondary small'); useIsac.addEventListener('click', function () { addInspection(result, 'isac_rainfall'); }); rainOutput.appendChild(useIsac); }
      } catch (error) { showError(error); } finally { inspectRain.disabled = false; }
    });
    body.append(field('雨量 MAT 文件', rainFile), field('结构体变量名', rainVar), inspectRain, rainOutput);
    body.appendChild(el('div', 'section-label', '添加文本资料'));
    var title = el('input'); title.maxLength = 120; title.placeholder = '例如：导频实验说明'; title.setAttribute('aria-label', '资料标题');
    var content = textarea('', '粘贴文本资料…', 'memory-input'); content.maxLength = 100000; content.setAttribute('aria-label', '资料正文');
    var save = button('保存资料', 'button primary small');
    async function refresh() { var rows = await api('/api/workspace/projects/' + projectId + '/knowledge' + (state.documentHistory ? '?history=1' : '')); if (state.project && state.project.id === projectId) { state.documents = rows.documents; renderInspector(); } }
    save.addEventListener('click', async function () { if (!title.value.trim() || !content.value.trim()) { showToast('请填写资料标题与正文。', 'warn'); return; } save.disabled = true; try { await api('/api/workspace/projects/' + projectId + '/knowledge', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({title:title.value, content:content.value})}); await refresh(); showToast('项目资料已保存。', 'ok'); } catch (error) { showError(error); } finally { save.disabled = false; } });
    body.append(field('标题', title), field('文本正文', content), save, el('div', 'section-label', '已保存的资料'));
    var historyLabel = el('label', 'check-option'), history = el('input'); history.type = 'checkbox'; history.checked = !!state.documentHistory; history.setAttribute('aria-label', '显示已归档资料'); history.addEventListener('change', async function () { state.documentHistory = history.checked; try { await refresh(); } catch (error) { showError(error); } }); historyLabel.append(history, document.createTextNode('显示已归档资料')); body.appendChild(historyLabel);
    if (!state.documents.length) { body.appendChild(el('div', 'empty-state-small', '还没有项目资料。')); return; }
    state.documents.forEach(function (item) {
      var card = el('div', 'evidence-item'); card.append(el('strong', '', item.title + (item.status === 'archived' ? ' · 已归档' : '')), el('p', '', item.characters + ' 字 · ' + fmtTime(item.created_at)), el('small', '', 'SHA-256 ' + item.sha256));
      var controls = el('div', 'run-controls'), view = button('查看正文', 'button secondary small'), toggle = button(item.status === 'active' ? '归档' : '恢复', 'button secondary small');
      view.addEventListener('click', async function () { try { var doc = await api('/api/workspace/projects/' + projectId + '/knowledge/' + item.id); var detail = el('details'); detail.open = true; detail.append(el('summary', '', '资料正文'), el('pre', '', doc.content)); card.appendChild(detail); view.disabled = true; } catch (error) { showError(error); } });
      toggle.addEventListener('click', async function () { toggle.disabled = true; try { var action = item.status === 'active' ? 'archive' : 'restore'; await api('/api/workspace/projects/' + projectId + '/knowledge/' + item.id, {method:'PATCH', headers:{'Content-Type':'application/json'}, body:JSON.stringify({action:action})}); await refresh(); showToast(action === 'archive' ? '资料已归档，不再用于新任务。' : '资料已恢复。', 'ok'); } catch (error) { showError(error); toggle.disabled = false; } });
      controls.append(view, toggle); if (item.status === 'archived') { var purge = button('永久删除', 'button danger small'); purge.addEventListener('click', async function () { if (!window.confirm('永久删除这份资料？历史任务中已保存的资料片段仍会保留。')) return; purge.disabled = true; try { await api('/api/workspace/projects/' + projectId + '/knowledge/' + item.id, {method:'DELETE'}); await refresh(); showToast('资料记录已删除，历史任务快照仍保留。', 'ok'); } catch (error) { purge.disabled = false; showError(error); } }); controls.appendChild(purge); } card.appendChild(controls); body.appendChild(card);
    });
  }

  async function loadProject(id) {
    var token = ++state.loadToken; closeStream(); state.loading = true; renderMode();
    try {
      var results = await Promise.all([api('/api/workspace/projects/' + id), api('/api/workspace/projects/' + id + '/sessions'), api('/api/workspace/runs?project_id=' + id), api('/api/workspace/projects/' + id + '/memories'), api('/api/workspace/projects/' + id + '/knowledge')]);
      if (token !== state.loadToken) return;
      if (!state.project || state.project.id !== id) { state.sources.clear(); state.memoryHistory = false; state.documentHistory = false; ['agent', 'assistant'].forEach(function (mode) { state.drafts[mode].use_project_memory = false; state.drafts[mode].use_project_knowledge = false; }); }
      state.project = results[0]; state.sessions = results[1].sessions; state.runs = results[2].runs; state.memories = results[3].memories; state.documents = results[4].documents; saved('project', id);
      var wanted = saved('session'), session = state.sessions.find(function (s) { return s.id === wanted && s.mode === state.mode; }) || state.sessions.find(function (s) { return s.mode === state.mode; });
      state.session = session || null; state.agent = session && session.agent ? session.agent : state.agent;
      if (session) saved('session', session.id);
      state.skill = null; state.researchOptions = {}; state.currentRun = null; state.events = []; state.evidence = [];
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
  async function selectSession(id) { var session = state.sessions.find(function (s) { return s.id === id && s.mode === state.mode; }); if (!session) return; closeStream(); state.session = session; state.agent = session.agent || state.agent; state.skill = null; state.researchOptions = {}; state.drafts.assistant.material = ''; state.sources.clear(); saved('session', id); await refreshMessages(); renderSessions(); renderMode(); var latest = state.runs.find(function (r) { return r.session_id === id; }); state.currentRun = null; state.events = []; state.evidence = []; if (latest) await openRun(latest.id); else renderInspector(); }
  async function selectAgent(agent) { if (sessionBusy()) { showToast('当前会话有未结束任务，不能更换专家。', 'warn'); renderExperts(); return; } var previous = state.agent; state.agent = agent; renderExperts(); if (!state.session) return; try { state.session = await api('/api/workspace/sessions/' + state.session.id, { method: 'PATCH', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ agent: agent }) }); var index = state.sessions.findIndex(function (s) { return s.id === state.session.id; }); if (index >= 0) state.sessions[index] = state.session; renderExperts(); } catch (error) { state.agent = previous; renderExperts(); showError(error); } }
  async function refreshMessages() { if (!state.session) { state.messages = []; renderMessages(); return; } var id = state.session.id, messages = await entries('/api/workspace/sessions/' + id + '/messages', 'messages'); if (!state.session || state.session.id !== id) return; state.messages = messages; renderMessages(); }
  async function refreshRuns() { if (!state.project) return; var id = state.project.id, data = await api('/api/workspace/runs?project_id=' + id); if (!state.project || state.project.id !== id) return; state.runs = data.runs; renderInspector(); var submit = document.querySelector('[data-action="submit-run"]'); if (submit) submit.disabled = state.loading || state.submitting || sessionBusy(); renderExperts(); renderMessages(); }

  async function submitRun() {
    if (state.loading || state.submitting || sessionBusy()) return;
    var draft = state.drafts[state.mode], question = draft.question.trim(), budget = Number(draft.max_model_calls);
    if (!question) { showToast('先写下你想探索的问题。', 'warn'); return; }
    if (!Number.isInteger(budget) || budget < 1 || budget > 500) { showToast('模型调用预算需为 1 到 500 的整数。', 'warn'); return; }
    var skill = state.skill;
    var payload = { operation: skill ? 'skill' : 'chat', question: question, use_web: !!draft.use_web, use_project_memory: !!draft.use_project_memory, use_project_knowledge: !!draft.use_project_knowledge, max_model_calls: budget };
    if (skill) { payload.skill_id = skill; payload.inputs = { objective: question, material: draft.material || '', source_run_ids: Array.from(state.sources) }; if (skill === 'channel_estimation') payload.inputs.research_options = Object.assign({channel_model:'unknown', method:'unknown', study_type:'unknown'}, state.researchOptions); delete payload.question; }
    state.submitting = true; renderMode();
    try {
      await ensureSession();
      var run = await api('/api/workspace/sessions/' + state.session.id + '/runs', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload) });
      draft.question = ''; draft.use_project_memory = false; draft.use_project_knowledge = false; if (skill) draft.material = ''; state.skill = null; state.researchOptions = {}; state.sources.clear(); state.currentRun = run; state.events = []; state.evidence = []; state.inspector = 'trace';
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
  async function controlRun(action) { if (!state.currentRun) return; var id = state.currentRun.id, opts = { method: 'POST' }; var budget = $('resumeBudget'); if (action === 'resume' && budget) { var amount = Number(budget.value); if (!Number.isInteger(amount) || amount < 1 || amount > 500) { showToast('追加预算需为 1 到 500 的整数。', 'warn'); return; } opts.headers = { 'Content-Type': 'application/json' }; opts.body = JSON.stringify({ additional_model_calls: amount }); } try { var run = await api('/api/workspace/runs/' + id + '/' + action, opts); if (!state.currentRun || state.currentRun.id !== id) return; if (run.updated_at >= state.currentRun.updated_at) state.currentRun = run; renderInspector(); if (action === 'resume' && TERMINAL.indexOf(state.currentRun.status) < 0) connectStream(id); await refreshRuns(); } catch (error) { showError(error); } }
  async function decideApproval(id, action, target) { var note = document.querySelector('[data-note="' + id + '"]'), payload = { action: action, note: note ? note.value : '' }, approval = (state.currentRun.approvals || []).find(function (a) { return a.id === id; }); if (approval && approval.kind === 'plan' && action === 'approve') { var topic = document.querySelector('[data-plan-topic="' + id + '"]'), angles = Array.from(document.querySelectorAll('[data-plan-angle="' + id + '"]')).map(function (row) { return { expert: row.querySelector('select').value, question: row.querySelector('textarea').value }; }); payload.plan = { topic: topic.value, angles: angles }; } target.disabled = true; var runId = state.currentRun.id; try { var run = await api('/api/workspace/runs/' + runId + '/approvals/' + id, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload) }); if (!state.currentRun || state.currentRun.id !== runId) return; if (run.updated_at >= state.currentRun.updated_at) state.currentRun = run; renderInspector(); showToast(action === 'approve' ? '已记录批准决定。' : '已记录拒绝决定，任务将停止。', 'ok'); } catch (error) { target.disabled = false; showError(error); } }

  function openProjectModal() { var body = $('modalBody'); body.replaceChildren(); var title = el('input'); title.maxLength = 120; title.required = true; title.placeholder = '例如：大规模 MIMO 信道研究'; var description = textarea('', '可选：记录研究边界、数据背景与长期目标。'); description.maxLength = 10000; body.append(el('label', '', '项目名称'), title, el('label', '', '项目说明'), description); $('modalTitle').textContent = '新建研究项目'; $('modalConfirm').textContent = '创建项目'; state.modalAction = async function () { if (!title.value.trim()) { showToast('请填写项目名称。', 'warn'); return false; } var project = await api('/api/workspace/projects', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ title: title.value, description: description.value }) }); state.projects.unshift(project); await loadProject(project.id); return true; }; $('modal').showModal(); title.focus(); }
  function openSessionModal() { if (!state.project) { state.drafts[state.mode].question = ''; renderMode(); showToast('发送第一条消息后，将自动创建研究项目与对话。', 'ok'); return; } closeStream(); state.session = null; state.messages = []; state.currentRun = null; state.events = []; state.evidence = []; state.skill = null; state.researchOptions = {}; state.sources.clear(); state.drafts[state.mode].question = ''; saved('session', ''); renderSessions(); renderMode(); renderMessages(); renderInspector(); }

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
    api('/api/workspace/knowledge/status').then(function (data) { state.knowledge = data; renderInspector(); }).catch(function () { state.knowledge = null; });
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
