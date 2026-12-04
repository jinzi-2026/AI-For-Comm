/* ==========================================================
   对话问答页 — 专家卡片 + 快问快答（自动路由，真实接口）
   ========================================================== */

/* 快捷填入问题（供模板内联按钮调用） */
function fillChat(text) {
  var input = document.getElementById('chatInput');
  if (!input) return;
  input.value = text;
  input.focus();
}

(function () {
  var stream = document.getElementById('chatStream');
  var input = document.getElementById('chatInput');
  var sendBtn = document.getElementById('chatSend');
  var busy = false;

  /* 每位专家的示例问题 */
  var SAMPLES = {
    math_agent: '请推导香农信道容量公式，并解释各参数含义',
    comm_agent: '5G 随机接入流程的信令是怎样的？',
    hw_agent: '用 Verilog 设计一个 BPSK 调制模块',
    sim_agent: '写一段 BPSK 在 AWGN 信道下的蒙特卡洛仿真代码',
    lit_review_agent: '帮我调研 MIMO-OFDM 信道容量研究的代表性文献',
    verify_agent: '如何校验一份通信仿真研究报告的正确性？',
    report_agent: '把前面几位专家的结论整理成一份结构化研究报告的提纲'
  };

  /* 渲染专家能力卡片。
     名单取自 app.js 的 AGENT_ORDER，不在这里另写一份数组：原先此处硬编码了
     6 个键，与 AGENT_ORDER / AGENT_META 的 7 个不一致，页头写着"七位专家"
     却只渲染出 6 张卡片，report_agent 永远没有入口。 */
  function renderExperts() {
    var grid = document.getElementById('expertGrid');
    if (!grid) return;
    grid.innerHTML = AGENT_ORDER.filter(function (k) { return AGENT_META[k]; })
      .map(function (k) {
        var m = AGENT_META[k];
        return '<button class="glass card expert-card" type="button" data-key="' + k + '">' +
          '<div class="ic">' + m.icon + '</div>' +
          '<h4>' + m.short + ' Agent</h4>' +
          '<p>' + esc(m.desc) + '</p>' +
          '<div class="eg">点击开始提问 →</div></button>';
      }).join('');
    grid.querySelectorAll('.expert-card').forEach(function (card) {
      card.addEventListener('click', function () {
        fillChat(SAMPLES[card.dataset.key] || '');
      });
    });
  }

  function addMsg(role, bubbleHtml) {
    var row = document.createElement('div');
    row.className = 'msg ' + role;
    row.innerHTML = '<div class="av">' + (role === 'user' ? '研' : 'AI') + '</div>' +
      '<div class="bubble">' + bubbleHtml + '</div>';
    stream.appendChild(row);
    row.scrollIntoView({ behavior: 'smooth', block: 'end' });
    return row;
  }

  async function send() {
    var q = input.value.trim();
    if (!q) { showToast('请先输入问题', 'warn'); return; }
    if (busy) { showToast('上一个问题还在回答中', 'warn'); return; }
    busy = true;
    sendBtn.disabled = true;
    input.value = '';

    addMsg('user', esc(q));
    var row = addMsg('sys',
      '<div class="route-badge">⌁ 自动路由 · 正在分析…</div>' +
      '<span class="typing"><i></i><i></i><i></i> 专家思考中，请稍候…</span>');
    var bubble = row.querySelector('.bubble');

    try {
      var data = await api('/api/chat', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ question: q })
      });
      var name = agentShort(data.agent) + ' Agent';
      /* 两类工具分开显示：
         - 本地工具：跑在本机（sympy / 仿真 / 协议库），由 tool_driver 回环执行；
         - 平台工具：Agent 在 OpenTrek 侧自己调的知识库检索 / Skill，
           本地代码不参与，靠 /run 的 trace 事件才看得见。
         混在一起会让人误以为平台知识库是本地跑的。 */
      bubble.innerHTML = '<div class="route-badge">⌁ 自动路由 · ' + esc(name) + '</div>' +
        (data.tools_text ? '<span class="tool-tag">本地工具：' + esc(data.tools_text) + '</span>' : '') +
        (data.platform_tools_text ? '<span class="tool-tag tool-tag-platform">平台工具：' + esc(data.platform_tools_text) + '</span>' : '') +
        '<div class="md"></div>';
      renderMarkdown(bubble.querySelector('.md'), data.answer);
      row.scrollIntoView({ behavior: 'smooth', block: 'end' });
    } catch (e) {
      bubble.innerHTML = '<div class="route-badge" style="color:var(--red);background:rgba(248,113,113,.1);border-color:rgba(248,113,113,.4)">✕ 调用失败</div>' +
        '<div class="md">' + esc(e.message) + '</div>';
      showToast(e.message, 'err');
    } finally {
      busy = false;
      sendBtn.disabled = false;
      input.focus();
    }
  }

  renderExperts();
  sendBtn.addEventListener('click', send);
  input.addEventListener('keydown', function (e) {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      send();
    }
  });
})();
