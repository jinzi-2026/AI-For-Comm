"""管理设置离线回归；不构造真实 ConfigManager，不读写真实配置，禁用网络。"""
from copy import deepcopy
from html.parser import HTMLParser
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from flask import Flask
from web.routes import admin


def sample_config():
    return {
        "platform": {"baseUrl": "https://platform.example.test/api", "appKey": "fake-platform-secret",
                     "requestTimeout": 300, "sseReadTimeout": 300},
        "llm": {"baseUrl": "https://models.example.test/v1", "model": "global-model",
                "apiKey": "fake-global-secret"},
        "agents": {
            "math_agent": {"agentCode": "math", "agentVersion": "v1", "kbIds": ["kb-one"],
                           "description": '<img src=x onerror="attack()">', "systemPrompt": "keep me"},
            "comm_agent": {"provider": "openai", "model": "override-model", "apiKey": "fake-agent-secret",
                           "maxTokens": 1024, "extraBody": {"seed": 7}},
            "custom_agent": {"provider": "anthropic", "model": "custom-model"},
        },
    }


class FakeConfigManager:
    def __init__(self):
        self._config = sample_config()
        self.saved = []
        self.fail_save = False

    def to_dict(self):
        return deepcopy(self._config)

    @property
    def agents(self):
        return self._config["agents"]

    def save(self):
        if self.fail_save:
            raise OSError("must not echo fake-global-secret")
        self.saved.append(self.to_dict())


class AdminSettingsTests(unittest.TestCase):
    def setUp(self):
        self.manager = FakeConfigManager()
        patches = [
            patch("socket.socket", side_effect=AssertionError("Network is forbidden")),
            patch("socket.getaddrinfo", side_effect=AssertionError("DNS is forbidden")),
            patch("core.config_manager.ConfigManager.__init__", side_effect=AssertionError("Real config is forbidden")),
            patch.dict("os.environ", {}, clear=True),
            patch.object(admin, "ConfigManager", return_value=self.manager),
            patch.object(admin, "_invalidate_agent_cache"),
        ]
        for item in patches:
            result = item.start()
            self.addCleanup(item.stop)
        self.reset_cache = result
        app = Flask(__name__)
        app.config["TESTING"] = True
        app.register_blueprint(admin.admin_bp)
        self.client = app.test_client()

    def put(self, data, endpoint="config", headers=None):
        return self.client.put("/api/admin/" + endpoint, data=json.dumps(data), content_type="application/json",
                               headers=headers if headers is not None else {"X-Admin-Request": "1"})

    def assert_rejected(self, data, endpoint="config", expected=400, headers=None):
        before = self.manager.to_dict()
        reference = self.manager._config
        saved = len(self.manager.saved)
        calls = self.reset_cache.call_count
        response = self.put(data, endpoint, headers)
        self.assertEqual(response.status_code, expected, response.get_data(as_text=True))
        self.assertIs(self.manager._config, reference)
        self.assertEqual(self.manager.to_dict(), before)
        self.assertEqual(len(self.manager.saved), saved)
        self.assertEqual(self.reset_cache.call_count, calls)
        self.assertIsInstance(response.json["errors"], list)
        return response

    def test_get_masks_all_secrets_and_does_not_mutate(self):
        original = self.manager.to_dict()
        for endpoint in ("config", "agents"):
            response = self.client.get("/api/admin/" + endpoint)
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.headers["Cache-Control"], "no-store")
            for secret in ("fake-platform-secret", "fake-global-secret", "fake-agent-secret"):
                self.assertNotIn(secret, response.get_data(as_text=True))
        self.assertEqual(self.manager.to_dict(), original)
        cfg = self.client.get("/api/admin/config").json
        self.assertEqual(cfg["llm"]["apiKey"], admin.APP_KEY_MASK)
        self.assertEqual(cfg["agents"]["comm_agent"]["apiKey"], admin.APP_KEY_MASK)
        self.assertEqual(self.put(cfg).status_code, 200)
        self.assertEqual(self.manager.to_dict(), original)

    def test_global_defaults_persist_without_switching_any_agent(self):
        agents = deepcopy(self.manager.agents)
        response = self.put({"llm": {"baseUrl": "http://localhost:8000/v1", "model": "new-model",
                                     "apiKey": "fake-new-secret"}})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json, {"success": True})
        self.assertEqual(self.manager.saved[-1]["llm"]["apiKey"], "fake-new-secret")
        self.assertEqual(self.manager.agents, agents)
        self.reset_cache.assert_called_once()
        self.assertNotIn("fake-new-secret", self.client.get("/api/admin/config").get_data(as_text=True))

    def test_explicit_batch_and_individual_overrides_preserve_extensions(self):
        agents = {name: {"provider": "openai"} for name in self.manager.agents}
        agents["comm_agent"].update(provider="anthropic", baseUrl="https://anthropic.example.test",
                                    model="different", apiKey=admin.APP_KEY_MASK)
        self.assertEqual(self.put({"agents": agents}).status_code, 200)
        self.assertEqual(self.manager.agents["math_agent"]["provider"], "openai")
        self.assertEqual(self.manager.agents["math_agent"]["systemPrompt"], "keep me")
        comm = self.manager.agents["comm_agent"]
        self.assertEqual(comm["provider"], "anthropic")
        self.assertEqual(comm["apiKey"], "fake-agent-secret")
        self.assertEqual(comm["extraBody"], {"seed": 7})
        self.assertEqual(comm["baseUrl"], "https://anthropic.example.test")

    def test_mask_omission_and_clear_semantics_on_both_endpoints(self):
        self.assertEqual(self.put({"llm": {"apiKey": admin.APP_KEY_MASK},
                                   "platform": {"appKey": ""}}).status_code, 200)
        self.assertEqual(self.manager._config["llm"]["apiKey"], "fake-global-secret")
        self.assertEqual(self.manager._config["platform"]["appKey"], "fake-platform-secret")
        for endpoint in ("config", "agents"):
            patch_agents = {"comm_agent": {"apiKey": "", "model": "", "baseUrl": ""},
                            "custom_agent": {"apiKey": admin.APP_KEY_MASK}}
            data = {"agents": patch_agents} if endpoint == "config" else patch_agents
            self.assertEqual(self.put(data, endpoint).status_code, 200)
            self.assertEqual(self.manager.agents["comm_agent"]["apiKey"], "")
            self.assertNotIn("apiKey", self.manager.agents["custom_agent"])
            self.assertIn("math_agent", self.manager.agents)
        with patch.dict("os.environ", {"LLM_API_KEY": "fake-env", "ANTHROPIC_API_KEY": "fake-env"}):
            self.assertEqual(self.put({"llm": {"apiKey": ""}}).status_code, 200)
            self.assertEqual(self.manager._config["llm"]["apiKey"], "")

    def test_defaults_and_platform_can_be_configured_for_direct_only(self):
        self.manager._config = {"platform": {}, "agents": {"math_agent": {}}}
        self.assertEqual(self.put({"llm": {"model": "offline-model", "apiKey": "fake-key"},
                                   "agents": {"math_agent": {"provider": "openai"}}}).status_code, 200)
        self.assertEqual(self.manager._config["platform"], {})
        self.assert_rejected({"agents": {"math_agent": {"provider": "opentrek"}}})
        self.assert_rejected({"llm": {"model": ""}})
        self.assert_rejected({"llm": {"apiKey": ""}})

    def test_invalid_types_and_late_errors_never_partially_update(self):
        invalid = [None, [], "config", 1, True,
                   {"platform": None}, {"llm": []}, {"agents": []},
                   {"agents": {"math_agent": None}}, {"agents": {"bad.name": {}}},
                   {"agents": {"__proto__": {}}}, {"agents": {"": {}}},
                   {"llm": {"provider": "openai"}}, {"unknown": {}},
                   {"llm": {"apiKey": 123}}, {"llm": {"apiKey": None}},
                   {"llm": {"apiKey": "secret\r\ninjected"}}, {"llm": {"model": {}}},
                   {"llm": {"model": " bad "}}, {"llm": {"apiKey": " "}},
                   {"platform": {"baseUrl": "https://valid.example.test", "requestTimeout": "bad"}},
                   {"platform": {"requestTimeout": True}}, {"platform": {"requestTimeout": 1.5}},
                   {"platform": {"requestTimeout": 0}}, {"platform": {"sseReadTimeout": 86401}},
                   {"agents": {"math_agent": {"provider": "unsupported"}}},
                   {"agents": {"math_agent": {"provider": None}}},
                   {"agents": {"math_agent": {"provider": []}}},
                   {"agents": {"math_agent": {"agentCode": ""}}},
                   {"agents": {"math_agent": {"kbIds": "one,two"}}},
                   {"agents": {"math_agent": {"kbIds": [1]}}},
                   {"agents": {"math_agent": {"kbIds": [""]}}},
                   {"agents": {"math_agent": {"kbIds": ["x"] * 101}}},
                   {"llm": {"model": "good-new"}, "agents": {"math_agent": {"provider": "openai"},
                                                                  "comm_agent": {"apiKey": []}}}]
        for data in invalid:
            with self.subTest(data=data):
                self.assert_rejected(data)
        for data in (None, [], {"bad.name": {}}, {"math_agent": {"model": 3}},
                     {"math_agent": {"provider": "openai"}, "comm_agent": {"provider": False}}):
            with self.subTest(agents=data):
                self.assert_rejected(data, "agents")

    def test_urls_are_http_only_and_never_echo_input(self):
        bad_urls = ["file:///tmp/x", "javascript:attack()", "//example.test", "https://",
                    "https://user:fake-url-secret@example.test/v1", "https://x.test/?apiKey=fake-url-secret",
                    "https://x.test/#fake-url-secret", "https://x.test:bad", "http://x.test:0",
                    "http://x.test:65536", "https://x.test:", "https://x.test\\@evil.test",
                    "https://x.test/\npath", "https://%xx", 'https://bad"host', "https://[invalid]"]
        for url in bad_urls:
            for data in ({"llm": {"baseUrl": url}}, {"platform": {"baseUrl": url}},
                         {"agents": {"comm_agent": {"baseUrl": url}}}):
                with self.subTest(url=url, section=next(iter(data))):
                    response = self.assert_rejected(data)
                    self.assertNotIn("fake-url-secret", response.get_data(as_text=True))
        for url in ("http://localhost:8000/v1", "http://127.0.0.1:1234/v1", "http://[::1]:8000/v1",
                    "https://models.example.test/v1", "https://模型.example.test/v1", ""):
            with self.subTest(valid=url):
                self.assertEqual(self.put({"llm": {"baseUrl": url}}).status_code, 200)

    def test_json_and_cross_origin_guards_cover_both_write_routes(self):
        for endpoint in ("config", "agents"):
            for headers in ({}, {"X-Admin-Request": "wrong"},
                            {"X-Admin-Request": "1", "Origin": "https://evil.test"},
                            {"X-Admin-Request": "1", "Origin": "null"},
                            {"X-Admin-Request": "1", "Origin": "http://localhost:81"},
                            {"X-Admin-Request": "1", "Origin": "https://localhost"},
                            {"X-Admin-Request": "1", "Origin": "http://localhost.evil.test"},
                            {"X-Admin-Request": "1", "Referer": "http://evil.test/settings"},
                            {"X-Admin-Request": "1", "Sec-Fetch-Site": "cross-site"},
                            {"X-Admin-Request": "1", "Sec-Fetch-Site": "same-site"}):
                with self.subTest(endpoint=endpoint, headers=headers):
                    self.assert_rejected({}, endpoint, expected=403, headers=headers)
            url = "/api/admin/" + endpoint
            for body, content_type, code in (("{", "application/json", 400),
                                               ("null", "application/json", 400),
                                               ("{}", "text/plain", 415)):
                before = self.manager.to_dict()
                response = self.client.put(url, data=body, content_type=content_type,
                                           headers={"X-Admin-Request": "1"})
                self.assertEqual(response.status_code, code)
                self.assertEqual(before, self.manager.to_dict())
            for headers in ({"X-Admin-Request": "1"},
                            {"X-Admin-Request": "1", "Origin": "http://LOCALHOST:80", "Sec-Fetch-Site": "same-origin"},
                            {"X-Admin-Request": "1", "Referer": "http://localhost/settings?tab=api"}):
                self.assertEqual(self.put({}, endpoint, headers=headers).status_code, 200)

    def test_save_failure_restores_memory_and_hides_exception(self):
        self.manager.fail_save = True
        response = self.assert_rejected({"llm": {"model": "new"}}, expected=500)
        self.assertNotIn("fake-global-secret", response.get_data(as_text=True))


class InputParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.controls = []

    def handle_starttag(self, tag, attrs):
        values = dict(attrs)
        if values.get("id"):
            self.controls.append((tag, values))


# 最小 DOM 执行真实 admin.js：无浏览器依赖，禁止 innerHTML 和本地存储。
FRONTEND_HARNESS = r"""
const assert = require('node:assert/strict');
const vm = require('node:vm');
class Node {
  constructor(tag) { this.tagName = tag; this.attrs = {}; this.children = []; this.value = ''; this.listeners = {}; this.textContent = ''; }
  set innerHTML(value) { throw Error('Unsafe innerHTML'); }
  get id() { return this.attrs.id; }
  set id(value) { this.attrs.id = value; }
  setAttribute(key, value) { this.attrs[key] = String(value); }
  getAttribute(key) { return this.attrs[key] ?? null; }
  appendChild(node) { this.children.push(node); return node; }
  replaceChildren() { this.children = []; }
  addEventListener(name, callback) { this.listeners[name] = callback; }
  querySelectorAll(selector) {
    const match = (node, part) => {
      const m = part.trim().match(/^([a-z]+)?(?:\[([^=\]]+)(?:="([^"]*)")?\])?$/);
      if (!m) throw Error('Unsupported test selector: ' + part);
      const attr = m[2] === 'type' ? node.type : node.getAttribute(m[2]);
      return (!m[1] || node.tagName === m[1]) && (!m[2] || (attr != null && (m[3] === undefined || attr === m[3])));
    };
    const found = [];
    const walk = node => { for (const child of node.children) { if (selector.split(',').some(s => match(child, s))) found.push(child); walk(child); } };
    walk(this); return found;
  }
}
const form = new Node('form'); form.id = 'settingsForm';
for (const [tag, attrs] of input.controls) {
  if (attrs.id === 'settingsForm') continue;
  const node = new Node(tag); node.attrs = attrs; node.type = attrs.type;
  form.appendChild(node);
}
const byId = id => {
  let result;
  const walk = node => { if (node.id === id) result = node; node.children.forEach(walk); };
  walk(form); return result;
};
const doc = {
  getElementById: byId,
  createElement: tag => new Node(tag),
  querySelectorAll: selector => {
    if (selector.startsWith('#agentList ')) return byId('agentList').querySelectorAll(selector.slice(11));
    return form.querySelectorAll(selector);
  }
};
let cfg = input.config, calls = [], failGet = false;
const clone = value => JSON.parse(JSON.stringify(value));
const api = async (url, opts = {}) => {
  if (opts.method === 'PUT') {
    calls.push(clone(opts));
    const body = JSON.parse(opts.body);
    for (const section of ['llm', 'platform']) if (body[section]) Object.assign(cfg[section], body[section]);
    for (const [name, values] of Object.entries(body.agents || {})) Object.assign(cfg.agents[name], values);
    // 模拟服务器回显掩码，绝不把用户新输入的密钥交还 UI。
    for (const [values, key] of [[cfg.llm, 'apiKey'], [cfg.platform, 'appKey'], ...Object.values(cfg.agents).map(a => [a, 'apiKey'])]) {
      if (values[key]) values[key] = '********';
    }
    return {success: true};
  }
  assert.equal(opts.cache, 'no-store');
  if (failGet) throw Error('offline load failed');
  return clone(cfg);
};
const sandbox = {document: doc, api, showToast: () => {}, AGENT_ORDER: ['math_agent', 'comm_agent'], AGENT_META: {}};
Object.defineProperty(sandbox, 'localStorage', {get() { throw Error('Local storage forbidden'); }});
vm.runInNewContext(input.source, sandbox);
const settle = () => new Promise(resolve => setImmediate(resolve));
const save = () => form.listeners.submit({preventDefault() {}});
const field = (name, key) => byId('agentList').querySelectorAll('[data-k]').find(n => n.getAttribute('data-agent') === name && n.getAttribute('data-k') === key);
const lastBody = () => JSON.parse(calls.at(-1).body);
(async () => {
  await settle();
  assert.equal(byId('saveBtn').disabled, false);
  assert.equal(field('math_agent', 'provider').value, 'opentrek');
  assert.equal(field('comm_agent', 'provider').value, 'openai');
  assert.ok(field('custom_agent', 'provider'));
  assert.equal(byId('agentList').querySelectorAll('img').length, 0);
  assert.equal(field('comm_agent', 'apiKey').type, 'password');
  await save(); assert.equal(calls.length, 0);
  byId('f-llm-model').value = 'changed-model';
  byId('batch-provider').value = 'anthropic'; // 只选择但未点击应用，不得批量修改。
  await save();
  assert.deepEqual(lastBody(), {llm: {model: 'changed-model'}});
  assert.equal(calls.at(-1).headers['X-Admin-Request'], '1');
  assert.equal(byId('batch-provider').value, '');
  byId('batch-provider').value = 'anthropic';
  byId('applyProviderBtn').listeners.click();
  field('comm_agent', 'provider').value = 'openai'; // 批量应用后单独调整。
  await save();
  assert.deepEqual(lastBody(), {agents: {math_agent: {provider: 'anthropic'}}});
  field('comm_agent', 'apiKey').value = 'fake-new-key';
  field('comm_agent', 'model').value = 'per-agent-model';
  field('comm_agent', 'baseUrl').value = 'http://localhost:9000/v1';
  await save();
  assert.deepEqual(lastBody(), {agents: {comm_agent: {model: 'per-agent-model', baseUrl: 'http://localhost:9000/v1', apiKey: 'fake-new-key'}}});
  assert.equal(field('comm_agent', 'apiKey').value, '********');
  field('comm_agent', 'apiKey').value = '';
  await save(); assert.equal(lastBody().agents.comm_agent.apiKey, '');
  byId('f-timeout').value = '1.5';
  const count = calls.length;
  await save(); assert.equal(calls.length, count);
  byId('f-timeout').value = '300';
  failGet = true;
  byId('reloadBtn').listeners.click(); await settle();
  assert.equal(byId('saveBtn').disabled, true);
  assert.equal(byId('reloadBtn').disabled, false);
  await save(); assert.equal(calls.length, count);
  failGet = false;
  byId('reloadBtn').listeners.click(); await settle();
  assert.equal(byId('saveBtn').disabled, false);
  console.log('admin.js offline DOM tests passed');
})().catch(e => { console.error(e); process.exitCode = 1; });
"""


class AdminFrontendTests(unittest.TestCase):
    def test_template_and_frontend_offline(self):
        template = (ROOT / "web/templates/admin.html").read_text(encoding="utf-8")
        source = (ROOT / "web/static/js/admin.js").read_text(encoding="utf-8")
        parser = InputParser()
        parser.feed(template)
        self.assertIn("API设置", template)
        self.assertLess(template.index("API设置"), template.index("高级：OpenTrek"))
        for tag, attrs in parser.controls:
            if attrs.get("data-k") in {"apiKey", "appKey"}:
                self.assertEqual(attrs["type"], "password")
        self.assertNotIn("localStorage", source)
        self.assertNotIn("innerHTML", source)
        node = shutil.which("node")
        if not node:
            self.skipTest("Node.js is required for the offline DOM regression")
        payload = {"source": source, "controls": parser.controls,
                   "config": admin._mask_config(sample_config())}
        result = subprocess.run([node, "-"],
                                input="const input = " + json.dumps(payload) + ";\n" + FRONTEND_HARNESS,
                                capture_output=True, text=True, encoding="utf-8", timeout=30,
                                env={"NODE_OPTIONS": "--no-warnings",
                                     "SystemRoot": os.environ.get("SystemRoot", r"C:\Windows")})
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("offline DOM tests passed", result.stdout)


if __name__ == "__main__":
    unittest.main()
