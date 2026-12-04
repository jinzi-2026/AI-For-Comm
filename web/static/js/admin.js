/* 设置页：只提交用户实际修改的字段，不隐式切换专家后端。 */
(function () {
  'use strict';
  fetch('/api/vivado/config').then(function (r) { return r.json(); }).then(function (data) {
    document.getElementById('vivado-path').value = data.path || '';
  }).catch(function () {});
  document.getElementById('vivado-save').addEventListener('click', async function () {
    var status = document.getElementById('vivado-status');
    this.disabled = true;
    try {
      var response = await fetch('/api/vivado/config', {method: 'POST', headers: {'Content-Type': 'application/json', 'X-Admin-Request': '1'}, body: JSON.stringify({path: document.getElementById('vivado-path').value.trim()})});
      var result = await response.json();
      status.textContent = result.ok ? (result.path ? '已保存 Vivado 路径：' + result.path : '已清除保存的路径，将使用自动发现。') : ('保存失败：' + (result.error || '未知错误'));
    } catch (error) { status.textContent = '保存失败：' + error.message; }
    finally { this.disabled = false; }
  });
  document.getElementById('vivado-check').addEventListener('click', async function () {
    var status = document.getElementById('vivado-status');
    status.textContent = '正在启动 Vivado 检查，请稍候…';
    this.disabled = true;
    try {
      var response = await fetch('/api/vivado/check', {method: 'POST', headers: {'Content-Type': 'application/json', 'X-Admin-Request': '1'}, body: JSON.stringify({path: document.getElementById('vivado-path').value.trim()})});
      var result = await response.json();
      status.textContent = (result.ok ? '连接成功' : '检查未通过') + '\n' + (result.path || '') + '\n' + (result.output || result.error || '');
    } catch (error) { status.textContent = '检查失败：' + error.message; }
    finally { this.disabled = false; }
  });
  var form = document.getElementById('settingsForm');
  var loaded = false;
  var busy = false;
  var providers = [
    ['opentrek', 'OpenTrek 平台'],
    ['openai', 'OpenAI 兼容（DeepSeek / 通义等）'],
    ['anthropic', 'Anthropic Messages']
  ];

  function status(message) {
    document.getElementById('settingsStatus').textContent = message;
  }

  function setBusy(value) {
    busy = value;
    form.querySelectorAll('input, select, button').forEach(function (control) {
      control.disabled = value || (!loaded && control.id !== 'reloadBtn');
    });
  }

  function setInitial(control, value) {
    control.value = value == null ? '' : String(value);
    control._adminInitial = control.value;
  }

  function element(tag, className, text) {
    var node = document.createElement(tag);
    if (className) node.className = className;
    if (text != null) node.textContent = text;
    return node;
  }

  function agentField(parent, index, name, key, label, value, options) {
    options = options || {};
    var field = element('div', 'field');
    var control = element(options.provider ? 'select' : 'input');
    control.id = 'agent-' + index + '-' + key;
    control.setAttribute('data-agent', name);
    control.setAttribute('data-k', key);
    if (options.provider) {
      providers.forEach(function (item) {
        var option = element('option', '', item[1]);
        option.value = item[0];
        control.appendChild(option);
      });
      if (!providers.some(function (item) { return item[0] === value; })) {
        var unknown = element('option', '', '当前未支持的后端：' + value);
        unknown.value = value;
        control.appendChild(unknown);
      }
    } else {
      control.type = key === 'apiKey' ? 'password' : (key === 'baseUrl' ? 'url' : 'text');
      control.autocomplete = key === 'apiKey' ? 'new-password' : 'off';
      control.spellcheck = false;
      control.placeholder = options.placeholder || '';
    }
    var title = element('label', '', label);
    title.htmlFor = control.id;
    setInitial(control, value);
    field.appendChild(title);
    field.appendChild(control);
    parent.appendChild(field);
  }

  function renderAgents(agents) {
    var box = document.getElementById('agentList');
    box.replaceChildren();
    var order = typeof AGENT_ORDER === 'undefined' ? [] : AGENT_ORDER;
    var names = Object.keys(agents).sort(function (a, b) {
      var ai = order.indexOf(a), bi = order.indexOf(b);
      return (ai < 0 ? order.length : ai) - (bi < 0 ? order.length : bi);
    });
    if (!names.length) box.appendChild(element('div', 'log-empty', '暂无已注册专家。'));
    names.forEach(function (name, index) {
      var a = agents[name] || {};
      var meta = typeof AGENT_META !== 'undefined' && Object.prototype.hasOwnProperty.call(AGENT_META, name)
        ? AGENT_META[name] : { short: name };
      var block = element('div', 'agent-block');
      var heading = element('div', 'agent-head');
      heading.appendChild(element('b', '', meta.short));
      heading.appendChild(element('span', '', name + (a.description ? ' · ' + a.description : '')));
      block.appendChild(heading);
      var grid = element('div', 'form-grid');
      agentField(grid, index, name, 'provider', '执行后端 provider',
        a.provider == null ? 'opentrek' : a.provider, { provider: true });
      agentField(grid, index, name, 'model', '模型覆盖（可选）', a.model, { placeholder: '留空继承全局模型' });
      agentField(grid, index, name, 'baseUrl', 'API 地址覆盖（可选）', a.baseUrl, { placeholder: '留空继承全局地址' });
      agentField(grid, index, name, 'apiKey', '密钥覆盖（可选）', a.apiKey, { placeholder: '留空继承；星号不变则保留已存覆盖' });
      block.appendChild(grid);
      var advanced = element('details');
      advanced.appendChild(element('summary', '', '高级：平台编码、版本与知识库'));
      var platform = element('div', 'form-grid');
      agentField(platform, index, name, 'agentCode', '智能体编码 agentCode', a.agentCode);
      agentField(platform, index, name, 'agentVersion', '版本 agentVersion', a.agentVersion);
      agentField(platform, index, name, 'kbIds', '知识库 kbIds（英文逗号分隔）', (a.kbIds || []).join(','));
      advanced.appendChild(platform);
      block.appendChild(advanced);
      box.appendChild(block);
    });
  }

  async function load() {
    loaded = false;
    setBusy(true);
    status('正在加载配置…');
    try {
      var cfg = await api('/api/admin/config', { cache: 'no-store', credentials: 'same-origin' });
      form.querySelectorAll('[data-section]').forEach(function (control) {
        var section = cfg[control.getAttribute('data-section')] || {};
        setInitial(control, section[control.getAttribute('data-k')]);
      });
      renderAgents(cfg.agents || {});
      document.getElementById('batch-provider').value = '';
      loaded = true;
      status('已加载。各专家后端保持原配置，修改后请保存。');
    } catch (e) {
      status('配置加载失败；请重新加载，当前不可保存。');
      showToast('加载配置失败：' + e.message, 'err');
    } finally {
      setBusy(false);
    }
  }

  function collect() {
    var data = Object.create(null);
    form.querySelectorAll('[data-k]').forEach(function (control) {
      if (control.value === control._adminInitial) return;
      var key = control.getAttribute('data-k');
      var section = control.getAttribute('data-section');
      var target;
      if (section) {
        if (!data[section]) data[section] = Object.create(null);
        target = data[section];
      } else {
        var name = control.getAttribute('data-agent');
        if (!data.agents) data.agents = Object.create(null);
        if (!data.agents[name]) data.agents[name] = Object.create(null);
        target = data.agents[name];
      }
      if (key === 'kbIds') {
        target[key] = control.value.split(',').map(function (s) { return s.trim(); }).filter(Boolean);
      } else if (key === 'requestTimeout' || key === 'sseReadTimeout') {
        var number = Number(control.value);
        if (!control.value.trim() || !Number.isInteger(number) || number < 1 || number > 86400) {
          throw new Error('超时必须是 1–86400 的整数（秒）');
        }
        target[key] = number;
      } else {
        target[key] = key === 'apiKey' || key === 'appKey' ? control.value : control.value.trim();
      }
    });
    return data;
  }

  async function save(event) {
    event.preventDefault();
    if (!loaded || busy) return;
    setBusy(true);
    try {
      var data = collect();
      if (!Object.keys(data).length) {
        showToast('没有需要保存的修改；批量后端选择需先点击“应用”', 'warn');
        return;
      }
      await api('/api/admin/config', {
        method: 'PUT',
        credentials: 'same-origin',
        headers: { 'Content-Type': 'application/json', 'X-Admin-Request': '1' },
        body: JSON.stringify(data)
      });
      form.querySelectorAll('input[type="password"]').forEach(function (control) { control.value = ''; });
      showToast('配置已保存，对后续请求生效', 'ok');
      await load();
    } catch (e) {
      status('保存失败，修改尚未生效。');
      showToast('保存失败：' + e.message, 'err');
    } finally {
      setBusy(false);
    }
  }

  document.getElementById('applyProviderBtn').addEventListener('click', function () {
    if (!loaded || busy) return;
    var provider = document.getElementById('batch-provider').value;
    if (!provider) {
      status('未批量修改，保留各专家当前选择。');
      return;
    }
    document.querySelectorAll('#agentList select[data-k="provider"]').forEach(function (control) {
      control.value = provider;
    });
    status('后端已应用到下方所有专家；尚未保存。专家覆盖参数保持不变，请核对后保存。');
    document.getElementById('batch-provider').value = '';
  });
  form.addEventListener('submit', save);
  document.getElementById('reloadBtn').addEventListener('click', function () { if (!busy) load(); });
  load();
})();
