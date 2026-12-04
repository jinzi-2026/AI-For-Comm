/* ==========================================================
   Odyssey 科研远征 — 六步流水线 + 智能体星座 + SSE 实时进度
   ========================================================== */

/* 快捷填入课题（供模板内联按钮调用） */
function fillTopic(text) {
  var t = document.getElementById('topic');
  if (!t) return;
  t.value = text;
  t.focus();
}

(function () {
  /* ── 流水线六步与智能体的真实对应关系 ── */
  var STAGES = [
    { id: 1, name: '问题拆解', agents: [] },
    { id: 2, name: '文献调研', agents: [] },
    { id: 3, name: '并行专家', agents: [] },
    { id: 4, name: '综合校验', agents: [] },
    { id: 5, name: '报告统稿', agents: [] },
    { id: 6, name: '报告渲染', agents: [] }
  ];

  /* 静态星图坐标：标签不做 3D 旋转，避免旋转后不可读或相互遮挡。 */
  var CENTER = { x: 360, y: 215 };
  var NODE_POS = {
    lit_review_agent: { x: 360, y: 64 },
    math_agent:       { x: 118, y: 120 },
    comm_agent:       { x: 602, y: 120 },
    verify_agent:     { x: 104, y: 286 },
    hw_agent:         { x: 616, y: 286 },
    report_agent:     { x: 245, y: 370 },
    sim_agent:        { x: 475, y: 370 }
  };
  var EDGES = [];
  AGENT_ORDER.forEach(function (k) { EDGES.push(['center', k]); });
  ['math_agent', 'comm_agent', 'hw_agent', 'sim_agent', 'lit_review_agent']
    .forEach(function (k) { EDGES.push([k, 'verify_agent']); });
  EDGES.push(['verify_agent', 'report_agent']);

  /* ── 运行时状态：online 表示待执行，不代表该 Agent 正在运行 ── */
  var nodeState = {};
  var stepState = [null, 'idle', 'idle', 'idle', 'idle', 'idle', 'idle'];
  var stepElapsed = [null, 0, 0, 0, 0, 0, 0];
  var activeStep = -1;
  var tickTimer = null, eventSource = null, recoveryTimer = null;
  var currentTask = null, running = false, lastSeq = 0;
  var driftX = 0, driftY = 0, disconnectNotified = false;

  var topicInput = document.getElementById('topic');
  var researchProject = document.getElementById('researchProject');
  var researchMemory = document.getElementById('researchMemory');
  var researchKnowledge = document.getElementById('researchKnowledge');
  var projectRetriever = document.getElementById('projectRetriever');
  var runBtn = document.getElementById('runBtn');
  var stepper = document.getElementById('stepper');
  var links = document.getElementById('links');
  var scene = document.getElementById('scene');
  var tooltip = document.getElementById('tooltip');
  var logBox = document.getElementById('logBox');
  var prodBox = document.getElementById('prodBox');
  var verifyBox = document.getElementById('verifyBox');
  var resultBanner = document.getElementById('resultBanner');
  var failBanner = document.getElementById('failBanner');

  /* ══════════ 智能体星座 ══════════ */
  function resetStates() {
    nodeState = { center: 'online' };
    AGENT_ORDER.forEach(function (k) { nodeState[k] = 'online'; });
  }

  function currentEdge(a, b) {
    var stage = STAGES[activeStep - 1];
    if (!stage || stepState[activeStep] !== 'active') return false;
    if (activeStep === 3 && (a === 'center' || b === 'center')) {
      var other = a === 'center' ? b : a;
      return nodeState[other] === 'working';
    }
    return (a === 'center' && stage.agents.indexOf(b) >= 0) ||
      (b === 'center' && stage.agents.indexOf(a) >= 0);
  }

  function edgeClass(a, b) {
    if (currentEdge(a, b)) return activeStep === 4 ? 'flow-warn' : 'flow';
    if (nodeState[a] === 'done' && nodeState[b] === 'done') return 'traced';
    return '';
  }

  function renderNetwork() {
    links.innerHTML = EDGES.map(function (e) {
      var p = e[0] === 'center' ? CENTER : NODE_POS[e[0]];
      var q = e[1] === 'center' ? CENTER : NODE_POS[e[1]];
      return '<line class="' + edgeClass(e[0], e[1]) + '" x1="' + p.x + '" y1="' + p.y + '" x2="' + q.x + '" y2="' + q.y + '"/>';
    }).join('');

    var html = '<button type="button" class="node ' + nodeState.center + '" data-id="center" style="left:' +
      (CENTER.x / 720 * 100) + '%;top:' + (CENTER.y / 440 * 100) + '%" aria-label="Odyssey 编排器">' +
      '<span class="ring"><span class="spin-ring"></span>⌬</span><span class="nl">Odyssey 编排器</span></button>';
    html += AGENT_ORDER.map(function (k) {
      var p = NODE_POS[k], m = AGENT_META[k];
      return '<button type="button" class="node ' + nodeState[k] + '" data-id="' + k + '" style="left:' +
        (p.x / 720 * 100) + '%;top:' + (p.y / 440 * 100) + '%" aria-label="' + esc(m.short + ' Agent') + '">' +
        '<span class="ring"><span class="spin-ring"></span>' + esc(m.icon) + '</span>' +
        '<span class="nl">' + esc(m.short) + ' Agent</span></button>';
    }).join('');
    scene.innerHTML = html;

    scene.querySelectorAll('.node').forEach(function (node) {
      node.addEventListener('mouseenter', function () { showNodeTip(node); });
      node.addEventListener('mouseleave', hideNodeTip);
      node.addEventListener('focus', function () { showNodeTip(node); });
      node.addEventListener('blur', hideNodeTip);
    });
  }

  var STATE_LABEL = {
    online: '待执行', working: '当前阶段执行中', verifying: '当前阶段校验中',
    done: '对应阶段已完成', fail: '对应阶段执行失败', offline: '离线'
  };

  function showNodeTip(node) {
    var id = node.dataset.id;
    var name = id === 'center' ? 'Odyssey 本地编排器' : AGENT_META[id].short + ' Agent';
    var desc = id === 'center' ? '任务调度 · 消息总线 · 仿真执行 · 报告渲染' : AGENT_META[id].desc;
    tooltip.innerHTML = '<b>' + esc(name) + '</b><div class="d">' + esc(desc) + '</div>' +
      '<div class="d">状态：' + esc(STATE_LABEL[nodeState[id]] || '待执行') + '</div>';
    var stage = document.getElementById('stage');
    var left = Math.max(10, Math.min(node.offsetLeft + driftX + 58, stage.clientWidth - 200));
    var top = Math.max(10, Math.min(node.offsetTop + driftY - 8, stage.clientHeight - 105));
    tooltip.style.left = left + 'px';
    tooltip.style.top = top + 'px';
    tooltip.classList.add('show');
  }
  function hideNodeTip() { tooltip.classList.remove('show'); }

  /* 仅在拖拽时更新视差，不运行自转或常驻 requestAnimationFrame。 */
  (function bindDrag() {
    var stage = document.getElementById('stage');
    var dragging = false, pointerId = null, lx = 0, ly = 0;

    function applyDrift() {
      stage.style.setProperty('--drift-x', driftX + 'px');
      stage.style.setProperty('--drift-y', driftY + 'px');
    }
    function stopDrag() {
      dragging = false;
      pointerId = null;
      stage.classList.remove('dragging');
    }
    stage.addEventListener('pointerdown', function (e) {
      if (e.button !== 0 || e.target.closest('.node')) return;
      dragging = true;
      pointerId = e.pointerId;
      lx = e.clientX;
      ly = e.clientY;
      stage.classList.add('dragging');
      hideNodeTip();
      try { stage.setPointerCapture(e.pointerId); } catch (err) { /* 不支持捕获时仍可拖拽 */ }
      e.preventDefault();
    });
    stage.addEventListener('pointermove', function (e) {
      if (!dragging || e.pointerId !== pointerId) return;
      driftX = Math.max(-18, Math.min(18, driftX + (e.clientX - lx) * 0.16));
      driftY = Math.max(-10, Math.min(10, driftY + (e.clientY - ly) * 0.12));
      lx = e.clientX;
      ly = e.clientY;
      applyDrift();
    });
    stage.addEventListener('pointerup', function (e) {
      if (e.pointerId === pointerId) stopDrag();
    });
    stage.addEventListener('pointercancel', stopDrag);
    stage.addEventListener('lostpointercapture', stopDrag);
    document.getElementById('autoBtn').addEventListener('click', function () {
      stopDrag();
      driftX = 0;
      driftY = 0;
      applyDrift();
      hideNodeTip();
    });
    document.addEventListener('keydown', function (e) {
      if (e.key === 'Escape') {
        stopDrag();
        hideNodeTip();
      }
    });
  })();

  /* ══════════ 六阶段步骤条 ══════════ */
  function renderStepper() {
    stepper.innerHTML = STAGES.map(function (s) {
      var stt = stepState[s.id];
      var cls = stt === 'done' ? 'done' : stt === 'fail' ? 'fail' : stt === 'active' ? 'active' : '';
      var meta = stt === 'done' ? '已完成 · ' + stepElapsed[s.id] + 's'
        : stt === 'fail' ? '执行失败'
        : stt === 'active' ? '执行中 · ' + stepElapsed[s.id] + 's'
        : '待执行';
      return '<div class="step ' + cls + '"><div class="circ">' + (stt === 'done' ? '✓' : s.id) + '</div>' +
        '<div class="nm">' + s.name + '</div><div class="mt">' + meta + '</div></div>';
    }).join('');
  }

  function tick() {
    if (activeStep >= 1 && stepState[activeStep] === 'active') {
      stepElapsed[activeStep]++;
      renderStepper();
    }
  }

  /* ══════════ 面板、日志与产物 ══════════ */
  document.querySelectorAll('.panel-h').forEach(function (h) {
    h.addEventListener('click', function () { h.parentElement.classList.toggle('collapsed'); });
  });

  function addLog(source, text, color) {
    if (logBox.querySelector('.log-empty')) logBox.innerHTML = '';
    var time = new Date().toLocaleTimeString('zh-CN', { hour12: false });
    var line = document.createElement('div');
    line.className = 'logline';
    line.innerHTML = '<span class="ts">' + time + '</span>' +
      '<span class="src" style="color:' + (color || 'var(--cyan)') + '">' + esc(source) + '</span>' +
      '<span>' + esc(text) + '</span>';
    logBox.appendChild(line);
    logBox.scrollTop = logBox.scrollHeight;
  }

  function addProduct(stepName, detail) {
    if (prodBox.querySelector('.log-empty')) prodBox.innerHTML = '';
    var item = document.createElement('div');
    item.className = 'produce-item';
    item.innerHTML = '<div class="ph"><span class="st st-done"><i class="d"></i>完成</span> ' + esc(stepName) + '</div>' +
      '<div style="color:var(--tx2)">' + esc(detail || '该阶段已顺利完成。') + '</div>';
    prodBox.appendChild(item);
  }

  function showVerdict(verdict, level) {
    if (!verdict) {
      verifyBox.innerHTML = '<div class="log-empty">本次任务未返回校验结论</div>';
      return;
    }
    var lv = level;
    if (!lv) {
      if (verdict.indexOf('不通过') >= 0) lv = 'fail';
      else if (verdict.indexOf('有条件通过') >= 0) lv = 'warn';
      else if (verdict.indexOf('通过') >= 0) lv = 'pass';
      else lv = 'info';
    }
    var cls = 'ok', icon = '✓', title = '校验通过';
    if (lv === 'fail') { cls = 'bad'; icon = '✕'; title = '校验不通过'; }
    else if (lv === 'warn') { cls = 'warn'; icon = '!'; title = '有条件通过'; }
    else if (lv === 'info') { cls = 'warn'; icon = '?'; title = '待评审'; }
    verifyBox.innerHTML = '<div class="verify-row"><span class="vi ' + cls + '">' + icon + '</span>' +
      '<div><div class="vt">' + title + '</div><div class="vd">' + esc(verdict) + '</div></div></div>';
  }

  /* ══════════ 真实阶段 → 对应节点状态 ══════════ */
  function clearTransientNodes() {
    Object.keys(nodeState).forEach(function (k) {
      if (nodeState[k] !== 'done' && nodeState[k] !== 'fail') nodeState[k] = 'online';
    });
  }

  function activateStage(stepId) {
    clearTransientNodes();
    var stage = STAGES[stepId - 1];
    if (!stage) return;
    nodeState.center = 'working';
    stage.agents.forEach(function (k) {
      nodeState[k] = k === 'verify_agent' ? 'verifying' : 'working';
    });
    renderNetwork();
  }

  function completeStage(stepId) {
    var stage = STAGES[stepId - 1];
    if (!stage) return;
    /* 只完成该阶段真实涉及的 Agent，不把 step done 扩散给所有节点。 */
    stage.agents.forEach(function (k) { nodeState[k] = 'done'; });
    if (stage.agents.length === 0) nodeState.center = 'done';
    renderNetwork();
  }

  function failStage(stepId) {
    var stage = STAGES[stepId - 1];
    if (!stage) return;
    nodeState.center = 'fail';
    stage.agents.forEach(function (k) { nodeState[k] = 'fail'; });
    renderNetwork();
  }

  function markAllDone() {
    nodeState.center = 'done';
    renderNetwork();
  }

  /* ══════════ 结果、产物地址与 SSE 事件 ══════════ */
  function reportFilename(path) {
    if (!path) return '';
    var parts = String(path).split(/[\\/]/);
    return parts[parts.length - 1];
  }

  function artifactUrl(relpath, download) {
    if (!relpath) return '';
    var seg = String(relpath).split(/[\\/]/).filter(Boolean).map(encodeURIComponent);
    return '/reports/artifact/' + seg.join('/') + (download ? '/download' : '');
  }

  function showResultBanner(result, reportName, pdfName) {
    var fname = reportFilename(reportName || (result && result.report_name));
    var pdf = pdfName || (result && result.pdf_name) || '';
    var experts = result && Number(result.experts_count);
    var elapsed = result && Number(result.elapsed);
    var html = '<svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="#a8d8c3" stroke-width="2"><path d="M22 11.08V12a10 10 0 1 1-5.93-9.14"/><polyline points="22 4 12 14.01 9 11.01"/></svg>' +
      '<div><b style="font-size:14px">研究报告已生成</b><div style="font-size:12px;color:var(--tx2)">' +
      (Number.isFinite(experts) ? '共 ' + experts + ' 位专家参与，' : '') +
      (Number.isFinite(elapsed) ? '总耗时 ' + Math.round(elapsed) + ' 秒。' : '') +
      '</div></div><span style="flex:1"></span>';
    if (fname) {
      html += '<a class="btn btn-primary btn-sm" target="_blank" rel="noopener" href="/reports/view/' + encodeURIComponent(fname) + '">预览报告</a>';
    }
    if (pdf) {
      html += '<a class="btn btn-ghost btn-sm" href="' + artifactUrl(pdf, true) + '">下载 PDF</a>';
    }
    html += '<a class="btn btn-ghost btn-sm" href="/reports">前往报告库</a>';
    resultBanner.innerHTML = html;
    resultBanner.classList.add('show');
  }

  function showFailBanner(message) {
    failBanner.innerHTML = '<svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="#e69b8e" stroke-width="2"><circle cx="12" cy="12" r="10"/><line x1="12" y1="8" x2="12" y2="12"/><line x1="12" y1="16" x2="12.01" y2="16"/></svg>' +
      '<div><b style="font-size:14px">远征任务执行失败</b><div style="font-size:12px">' + esc(message || '未知错误') + '</div></div>' +
      '<span style="flex:1"></span>' +
      '<button class="btn btn-danger btn-sm" type="button" onclick="document.getElementById(\'runBtn\').click()">重试任务</button>';
    failBanner.classList.add('show');
  }

  function fetchResult(taskId, reportName, pdfName) {
    fetch('/api/pipeline/result/' + encodeURIComponent(taskId)).then(function (r) { return r.json(); })
      .then(function (result) {
        if (result.status === 'done') {
          showResultBanner(result, reportName, pdfName);
          showVerdict(result.verdict, result.verdict_level);
        } else if (result.status === 'error') {
          showFailBanner(result.message);
        }
      }).catch(function () { /* 主进度恢复逻辑会继续查询 */ });
  }

  function handle(msg) {
    if (msg.event === 'progress') {
      var sid = msg.step_id;
      var stage = STAGES[sid - 1];
      if (!stage) return;
      var source = stage.agents.length
        ? agentShort(stage.agents[0]) + (stage.agents.length > 1 ? ' 等 ' + stage.agents.length + ' 位专家' : ' Agent')
        : 'Odyssey 编排器';
      if (msg.status === 'start') {
        if (activeStep >= 1 && stepState[activeStep] === 'active') {
          stepState[activeStep] = 'done';
          completeStage(activeStep);
        }
        activeStep = sid;
        stepState[sid] = 'active';
        stepElapsed[sid] = 0;
        activateStage(sid);
        renderStepper();
        addLog(source, '开始执行「' + msg.step_name + '」…' + (msg.detail ? ' — ' + msg.detail : ''), 'var(--energy)');
      } else if (msg.status === 'done') {
        stepState[sid] = 'done';
        completeStage(sid);
        renderStepper();
        addLog(source, '「' + msg.step_name + '」已完成。' + (msg.detail ? ' — ' + msg.detail : ''), 'var(--complete)');
        addProduct(msg.step_name, msg.detail);
        if (sid === 4 && msg.detail) showVerdict(msg.detail);
      } else if (msg.status === 'error') {
        stepState[sid] = 'fail';
        failStage(sid);
        renderStepper();
        addLog(source, '「' + msg.step_name + '」出错' + (msg.detail ? ' — ' + msg.detail : ''), 'var(--red)');
      } else if (msg.detail) {
        addLog(source, msg.detail);
      }
    } else if (msg.event === 'agent_progress') {
      var status = {start:'working', retrying:'working', done:'done', failed:'fail', unavailable:'fail'}[msg.status];
      if (status && Object.prototype.hasOwnProperty.call(nodeState, msg.agent)) nodeState[msg.agent] = status;
      var verb = {start:'开始', retrying:'暂时失败，正在重试', done:'完成', failed:'执行失败', unavailable:'未配置'}[msg.status] || '状态更新';
      addLog(agentShort(msg.agent) + ' Agent', verb, msg.status === 'failed' || msg.status === 'unavailable' ? 'var(--red)' : 'var(--energy)');
      renderNetwork();
    } else if (msg.event === 'complete') {
      for (var i = 1; i <= 6; i++) { if (stepState[i] !== 'fail') stepState[i] = 'done'; }
      renderStepper();
      markAllDone();
      addLog('报告主编 Agent', '研究报告已渲染并写入报告库。', 'var(--complete)');
      fetchResult(currentTask, msg.report_name, msg.pdf_name);
    } else if (msg.event === 'error') {
      if (activeStep >= 1 && stepState[activeStep] === 'active') {
        stepState[activeStep] = 'fail';
        failStage(activeStep);
      }
      renderStepper();
      showFailBanner(msg.message);
      addLog('Odyssey 编排器', '任务失败：' + (msg.message || '未知错误'), 'var(--red)');
      showToast('任务失败：' + (msg.message || '未知错误'), 'err');
    } else if (msg.event === 'end') {
      finish();
    }
  }

  function finish() {
    if (eventSource) { eventSource.close(); eventSource = null; }
    if (tickTimer) { clearInterval(tickTimer); tickTimer = null; }
    if (recoveryTimer) { clearTimeout(recoveryTimer); recoveryTimer = null; }
    running = false;
    activeStep = -1;
    sink = null;
    runBtn.disabled = false;
    runBtn.textContent = '开始远征';
  }

  var sink = null;

  function subscribe(taskId) {
    var mySink = taskId;
    sink = taskId;
    if (eventSource) eventSource.close();
    var source = new EventSource('/api/pipeline/progress/' + encodeURIComponent(taskId) + '?after=' + lastSeq);
    eventSource = source;
    source.onmessage = function (e) {
      if (sink !== mySink) return;
      disconnectNotified = false;
      var msg;
      try { msg = JSON.parse(e.data); } catch (err) { return; }
      if (!msg || !msg.event) return;
      if (e.lastEventId) {
        var seq = Number(e.lastEventId);
        if (!Number.isSafeInteger(seq)) return;
        if (seq <= lastSeq) return;
        lastSeq = seq;
      }
      handle(msg);
    };
    source.onerror = function () {
      source.close();
      if (eventSource === source) eventSource = null;
      if (sink !== mySink || !running) return;
      /* SSE 中断不等于任务结束：保持按钮锁定，用原结果契约恢复并续订。 */
      if (!disconnectNotified) {
        addLog('Odyssey 编排器', '进度信号暂时中断，正在恢复连接；后台任务状态保持不变。', 'var(--verify-energy)');
        disconnectNotified = true;
      }
      queueRecovery(taskId);
    };
  }

  function queueRecovery(taskId) {
    if (recoveryTimer || sink !== taskId || !running) return;
    recoveryTimer = setTimeout(function () {
      recoveryTimer = null;
      if (sink !== taskId || !running) return;
      fetch('/api/pipeline/result/' + encodeURIComponent(taskId))
        .then(function (r) { return r.json(); })
        .then(function (result) {
          if (sink !== taskId || !running) return;
          if (result.status === 'done') {
            for (var i = 1; i <= 6; i++) stepState[i] = 'done';
            renderStepper();
            markAllDone();
            showResultBanner(result);
            showVerdict(result.verdict, result.verdict_level);
            addLog('Odyssey 编排器', '已恢复任务状态：研究报告生成完成。', 'var(--complete)');
            finish();
          } else if (result.status === 'error') {
            if (activeStep >= 1) {
              stepState[activeStep] = 'fail';
              failStage(activeStep);
            }
            renderStepper();
            showFailBanner(result.message);
            addLog('Odyssey 编排器', '任务失败：' + (result.message || '未知错误'), 'var(--red)');
            finish();
          } else {
            subscribe(taskId);
          }
        })
        .catch(function () {
          if (sink === taskId && running) queueRecovery(taskId);
        });
    }, 1500);
  }

  function resetUI() {
    activeStep = -1;
    stepState = [null, 'idle', 'idle', 'idle', 'idle', 'idle', 'idle'];
    stepElapsed = [null, 0, 0, 0, 0, 0, 0];
    renderStepper();
    resetStates();
    renderNetwork();
    logBox.innerHTML = '<div class="log-empty">等待远征启动…<br>日志将按来源智能体实时滚动</div>';
    prodBox.innerHTML = '<div class="log-empty">暂无阶段产出</div>';
    verifyBox.innerHTML = '<div class="log-empty">校验尚未开始</div>';
    resultBanner.classList.remove('show');
    resultBanner.innerHTML = '';
    failBanner.classList.remove('show');
    failBanner.innerHTML = '';
  }

  async function start() {
    var topic = topicInput.value.trim();
    if (!topic) { showToast('请先填写研究课题', 'warn'); return; }
    if (running) return;
    running = true;
    runBtn.disabled = true;
    runBtn.textContent = '远征中…';
    resetUI();
    addLog('Odyssey 编排器', '远征任务已启动：' + topic, 'var(--energy)');
    try {
      var payload = { topic: topic };
      if (researchProject.value) {
        payload.project_id = researchProject.value;
        payload.use_project_memory = researchMemory.checked;
        payload.use_project_knowledge = researchKnowledge.checked;
        if (researchKnowledge.checked) payload.project_retriever = projectRetriever.value;
      }
      var data = await api('/api/pipeline/start', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload)
      });
      currentTask = data.task_id;
      lastSeq = 0;
      disconnectNotified = false;
      addLog('Odyssey 编排器', '任务已创建（' + data.task_id + '），开始接收实时星航信号…');
      tickTimer = setInterval(tick, 1000);
      subscribe(data.task_id);
    } catch (e) {
      showFailBanner(e.message);
      addLog('Odyssey 编排器', '启动失败：' + e.message, 'var(--red)');
      showToast(e.message, 'err');
      finish();
    }
  }

  /* ── 初始化 ── */
  resetStates();
  api('/api/workspace/projects').then(function (data) {
    (data.projects || []).forEach(function (project) {
      var option = document.createElement('option'); option.value = project.id; option.textContent = project.title; researchProject.appendChild(option);
    });
  }).catch(function () { addLog('Odyssey 编排器', '已有项目列表暂不可用，仍可新建项目。', 'var(--red)'); });
  researchProject.addEventListener('change', function () {
    var disabled = !researchProject.value; researchMemory.disabled = disabled; researchKnowledge.disabled = disabled;
    if (disabled) { researchMemory.checked = false; researchKnowledge.checked = false; }
    projectRetriever.disabled = disabled || !researchKnowledge.checked;
  });
  researchKnowledge.addEventListener('change', function () { projectRetriever.disabled = !researchProject.value || !researchKnowledge.checked; });
  renderStepper();
  renderNetwork();
  runBtn.addEventListener('click', start);
  topicInput.addEventListener('keydown', function (e) {
    if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) {
      e.preventDefault();
      start();
    }
  });
})();
