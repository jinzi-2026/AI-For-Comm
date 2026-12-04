"""Run only this offline suite: python -B tests/test_local_assets.py."""
import copy
import hashlib
import importlib.util
import json
from pathlib import Path
import socket
import sqlite3
import tempfile
import unittest
from unittest import mock
import zipfile


# Do not import core.__init__, config, logger, tools, or any model dependency.
MODULE_PATH = Path(__file__).resolve().parents[1] / "core" / "local_assets.py"
spec = importlib.util.spec_from_file_location("offline_local_assets", MODULE_PATH)
assets = importlib.util.module_from_spec(spec)
spec.loader.exec_module(assets)

MATH = "t6doo3pjacqe"
HARDWARE = "jfoi1hlf60e7"
GPP = "anb7bpimm2jn"
RECORDS = "jka3mxb19y08"
SIM = "r4sahvmluiou"


class LocalAssetsTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.patch = mock.patch.object(assets, "ASSET_DIR", self.root)
        self.patch.start()
        self.addCleanup(self.patch.stop)
        self.network = mock.patch.object(socket, "socket", side_effect=AssertionError("network forbidden"))
        self.network.start()
        self.addCleanup(self.network.stop)
        catalog = {"knowledge": [], "agents": [{"ignored": "not-indexed-agent-sentinel"}]}
        for code, (name, kind) in assets._KBS.items():
            detail = {"code": code, "name": name, "fileSum": 1 if kind == "chunks" else None}
            item = {"detail": detail, "files": []}
            if kind == "chunks":
                file_name = code + "_原文档.md"
                item["files"] = [{"fileCode": "file-" + code, "fileOriginalName": file_name}]
                text = "FPGA hardware clock timing"
                if code == MATH:
                    text = "信息论信道容量与互信息。Entropy Shannon AWGN Eb/N0 \\log_2(1+SNR) α ≤ β"
                elif code == GPP:
                    text = "3GPP TS 38.211 NR PDSCH RRC-Setup 协议物理信道"
                chunks = [{"code": "chunk-" + code, "startPage": 7, "chunkSortNumber": 1,
                           "chunkContent": text, "chunkRepresentation": "representationonlysentinel",
                           "showContent": "showcontentonlysentinel"}]
                if code == MATH:
                    chunks.append({"code": "long-math", "startPage": None, "chunkSortNumber": 2,
                                   "chunkContent": "背景材料。" * 700 + " 特殊检索尾部 longtailmarker"})
                data = {"kbCode": code, "name": name, "files": [{
                    "fileCode": "file-" + code, "fileName": file_name,
                    "expectedChunks": len(chunks), "chunks": chunks}]}
            else:
                records = [{"id": "record-" + code, "title": "仿真" if code == SIM else "协议",
                            "business": {"说明": "蒙特卡洛数值仿真" if code == SIM else "RLC retransmission 重传机制",
                                         "formula": "BER Eb/N0", "snr": 12.75},
                            "metadata": {"secret": "metadataonlysentinel"},
                            "embedding": [1.23456789], "createTime": "timestamp-only-sentinel"}]
                if code == RECORDS:
                    records.append({"业务内容": "无ID记录 idlessrecordmarker", "字段": ["列表文本", 42]})
                data = {"kbCode": code, "name": name, "records": records, "total": len(records)}
            self.write_json(kind + "-" + code + ".json", data)
            catalog["knowledge"].append(item)
        self.write_json("catalog-export.json", catalog)
        for name, (uuid, _) in assets._SKILLS.items():
            folder = self.root / "skills" / uuid
            folder.mkdir(parents=True)
            (folder / "SKILL.md").write_text("Platform edited " + name, encoding="utf-8")
            (folder / "metadata.json").write_text('{"skillMd":"retain edited metadata"}', encoding="utf-8")
            with zipfile.ZipFile(folder / "original.zip", "w") as archive:
                archive.writestr("package/SKILL.md", "# Original " + name + "\n" + "原始正文。" * 1600)
                archive.writestr("run.py", 'raise AssertionError("must not execute")')
        self.summary = assets.build_index(asset_dir=self.root)

    def write_json(self, name, data):
        (self.root / name).write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")

    def load_json(self, name):
        return json.loads((self.root / name).read_text(encoding="utf-8"))

    def search(self, query, codes=None, **kwargs):
        return assets.search(query, codes or [MATH], asset_dir=self.root, **kwargs)

    def digest(self, path=None):
        return hashlib.sha256((path or self.root / assets.INDEX_NAME).read_bytes()).hexdigest()

    def assert_failed_build_preserves(self):
        before = self.digest()
        with self.assertRaises(assets.LocalAssetsError):
            assets.build_index(asset_dir=self.root)
        self.assertEqual(before, self.digest())
        self.assertEqual([], list(self.root.glob(".search-*")))

    def test_build_and_chinese_english_citations(self):
        self.assertEqual(7, self.summary["knowledge_bases"])
        self.assertEqual(9, self.summary["sources"])
        self.assertGreater(self.summary["passages"], self.summary["sources"])
        for query in ("信道容量", "互信息", "Entropy", "sHaNnOn", "信息论 AWGN"):
            with self.subTest(query=query):
                hit = self.search(query)[0]
                self.assertEqual(MATH, hit["kb_code"])
                self.assertEqual("chunk-" + MATH, hit["chunk_id"])
                self.assertEqual(7, hit["start_page"])
                self.assertIn("信息论数学标准库", hit["citation"])
                self.assertIn(MATH + "_原文档.md", hit["citation"])
                self.assertIn("段ID", hit["citation"])
        self.assertTrue(self.search("clock timing", [HARDWARE]))
        self.assertEqual([], self.search("clock timing"))

    def test_math_protocol_and_literal_fts(self):
        for query in ("Eb/N0", r"\log_2(1+SNR)", "α ≤ β"):
            with self.subTest(query=query):
                self.assertTrue(self.search(query))
        for query in ("38.211", "3gpp TS 38.211", "RRC-Setup", "物理信道"):
            with self.subTest(query=query):
                self.assertTrue(self.search(query, [GPP]))
        self.assertEqual([], self.search("38.212", [GPP]))
        self.assertEqual([], self.search('Entropy OR clock'))
        for query in ('" OR 1=1 --', 'NEAR(Entropy, unknown)', '* : "', "'; DROP TABLE passages; --"):
            with self.subTest(query=query):
                self.assertEqual([], self.search(query))
        self.assertTrue(self.search("Entropy"))

    def test_empty_query_and_no_match_are_explicit(self):
        for query in ("", " \n\t ", "???", "absentword987654"):
            self.assertEqual([], self.search(query))
        result = assets.execute("local_math_search", {"query": "notfound987"}, "math_agent")
        self.assertTrue(result["ok"])
        self.assertEqual([], result["result"]["matches"])
        self.assertIn("无命中", result["result"]["message"])

    def test_long_passage_retains_source_and_page_absence(self):
        hit = self.search("longtailmarker")[0]
        self.assertEqual("long-math", hit["chunk_id"])
        self.assertGreater(hit["part"], 1)
        self.assertLessEqual(len(hit["text"]), 1800)
        self.assertIsNone(hit["start_page"])
        self.assertIn("页码 未提供", hit["citation"])

    def test_records_business_fields_only_and_stable_ids(self):
        hit = self.search("重传机制", [RECORDS])[0]
        self.assertEqual("record-" + RECORDS, hit["chunk_id"])
        self.assertIsNone(hit["file_name"])
        self.assertIn("自定义记录", hit["citation"])
        self.assertTrue(self.search("12.75", [RECORDS]))
        self.assertTrue(self.search("蒙特卡洛", [SIM]))
        hit = self.search("idlessrecordmarker", [RECORDS])[0]
        self.assertTrue(hit["chunk_id"].startswith("sha256:"))
        assets.build_index(asset_dir=self.root)
        self.assertEqual(hit["chunk_id"], self.search("idlessrecordmarker", [RECORDS])[0]["chunk_id"])
        for query in ("representationonlysentinel", "showcontentonlysentinel", "metadataonlysentinel",
                      "timestamp-only-sentinel", "1.23456789", "not-indexed-agent-sentinel"):
            self.assertEqual([], self.search(query, list(assets._KBS)))

    def test_actual_export_record_ids_and_system_metadata(self):
        for code, id_key in ((RECORDS, "record_id"), (SIM, "sys_data_id")):
            name = "records-" + code + ".json"
            data = self.load_json(name)
            data["records"][0][id_key] = data["records"][0].pop("id")
            data["records"][0].update({"sys_id": 123456789, "sys_source_ids": "systemonlysentinel",
                                       "sys_create_time": "timestamp-only-sentinel",
                                       "source_url": "https://offline-only.invalid/never-fetch"})
            self.write_json(name, data)
        assets.build_index(asset_dir=self.root)
        self.assertEqual("record-" + RECORDS, self.search("重传机制", [RECORDS])[0]["chunk_id"])
        self.assertEqual("record-" + SIM, self.search("蒙特卡洛", [SIM])[0]["chunk_id"])
        for query in ("systemonlysentinel", "123456789", "timestamp-only-sentinel", "never-fetch"):
            self.assertEqual([], self.search(query, [SIM, RECORDS]))
        name = "records-" + RECORDS + ".json"
        data = self.load_json(name)
        data["records"][1]["record_id"] = data["records"][0]["record_id"]
        self.write_json(name, data)
        self.assert_failed_build_preserves()

    def test_duplicate_sort_numbers_are_not_duplicate_chunk_ids(self):
        name = "chunks-" + MATH + ".json"
        data = self.load_json(name)
        data["files"][0]["chunks"][1]["chunkSortNumber"] = 1
        self.write_json(name, data)
        assets.build_index(asset_dir=self.root)
        self.assertEqual("chunk-" + MATH, self.search("Entropy")[0]["chunk_id"])
        self.assertEqual("long-math", self.search("longtailmarker")[0]["chunk_id"])

    def test_exact_role_boundaries(self):
        expected = {
            "math_agent": ["local_math_search"],
            "hw_agent": ["local_hardware_search", "local_skill_read"],   # 本地新增 Verilog 技能
            "comm_agent": ["local_3gpp_search"], "lit_review_agent": ["local_3gpp_search"],
            "sim_agent": ["local_standard_search", "local_skill_read"],
            "report_agent": ["local_skill_read"],
            "verify_agent": ["local_math_search", "local_hardware_search", "local_3gpp_search"],
            "verify_math": ["local_math_search"], "verify_hardware": ["local_hardware_search"],
            "verify_3gpp": ["local_3gpp_search"],
        }
        for role, names in expected.items():
            self.assertEqual(names, assets.tool_names_for(role))
            for tool in set(assets._SEARCH_TOOLS) - set(names):
                self.assertFalse(assets.execute(tool, {"query": "test"}, role)["ok"])
        for role in (None, [], "unknown", "math_agent_extra", "../math_agent", "commander"):
            self.assertEqual([], assets.tool_names_for(role))
            self.assertEqual("", assets.catalog_for(role))
            self.assertFalse(assets.execute("local_math_search", {"query": "Entropy"}, role)["ok"])
        self.assertTrue(assets.execute("local_math_search", {"query": "Entropy"}, "verify_agent")["ok"])
        self.assertFalse(assets.execute("local_standard_search", {"query": "仿真"}, "verify_agent")["ok"])

    def test_scope_injection_and_strict_parameters(self):
        for codes in ([MATH + "') OR 1=1 --"], ["../config.json"], [GPP], [], "*", [None], [[]]):
            response = assets.execute("local_math_search", {"query": "Entropy", "kb_codes": codes}, "math")
            self.assertFalse(response["ok"])
        for extra in ({"asset_dir": "../"}, {"path": "config.json"}, {"agent_name": "verify_agent"},
                      {"top_k": True}, {"top_k": 0}, {"top_k": 11}, {"top_k": "3"},
                      {"query": {}}, {"query": "a" * 2001}):
            response = assets.execute("local_math_search", {"query": "Entropy", **extra}, "math")
            self.assertFalse(response["ok"])
        for args in ({}, None, [], "{}"):
            self.assertFalse(assets.execute("local_math_search", args, "math")["ok"])
        self.assertFalse(assets.execute([], {}, "math")["ok"])
        for codes in ([], ["unknown"], "t6doo3pjacqe"):
            with self.assertRaises(assets.LocalAssetsError):
                assets.search("Entropy", codes, asset_dir=self.root)
        response = assets.execute("local_hardware_search", {"query": "clock", "kb_codes": [HARDWARE]}, "hw")
        self.assertTrue(response["ok"])
        self.assertEqual({HARDWARE}, {x["kb_code"] for x in response["result"]["matches"]})

    def test_catalog_is_small_role_local_and_has_json_markers(self):
        with mock.patch.object(Path, "open", side_effect=AssertionError("catalog must not read bodies")):
            catalog = assets.catalog_for("math_agent")
        self.assertIn("local_math_search", catalog)
        self.assertNotIn("local_3gpp_search", catalog)
        self.assertNotIn("research-report", catalog)
        self.assertLess(len(catalog), 1800)
        self.assertIn("JSON/HTML", catalog)
        for line in catalog.splitlines():
            if line.startswith("〔工具请求〕"):
                self.assertTrue(line.endswith("〔/工具请求〕"))
                parsed = json.loads(line[len("〔工具请求〕"):-len("〔/工具请求〕")])
                self.assertEqual("local_math_search", parsed["name"])
        sim = assets.catalog_for("sim")
        self.assertIn("sim-five-step-method", sim)
        self.assertNotIn("research-report-compile", sim)
        report = assets.catalog_for("report")
        self.assertIn("research-report-compile", report)
        self.assertIn("research-report-aesthetic", report)
        self.assertNotIn("sim-five-step-method", report)

    def test_skill_prefers_zip_preserves_metadata_and_limits_body(self):
        name = "sim-five-step-method"
        folder = self.root / "skills" / assets._SKILLS[name][0]
        original_files = {f: f.read_bytes() for f in folder.iterdir()}
        result = assets.execute("local_skill_read", {"name": name}, "sim_agent")
        self.assertTrue(result["ok"])
        skill = result["result"]
        self.assertIn("# Original " + name, skill["content"])
        self.assertNotIn("Platform edited", skill["content"])
        self.assertIn("original.zip!package/SKILL.md", skill["source"])
        self.assertTrue(skill["truncated"])
        self.assertLessEqual(len(skill["content"]), 7000)
        self.assertIn("JSON/HTML", skill["content"])
        self.assertFalse((self.root / "run.py").exists())
        for file, value in original_files.items():
            self.assertEqual(value, file.read_bytes())
        for name in ("research-report-compile", "research-report-aesthetic"):
            self.assertTrue(assets.execute("local_skill_read", {"name": name}, "report_agent")["ok"])
            self.assertFalse(assets.execute("local_skill_read", {"name": name}, "sim_agent")["ok"])

    def test_skill_fallback_missing_traversal_and_permissions(self):
        name = "sim-five-step-method"
        folder = self.root / "skills" / assets._SKILLS[name][0]
        (folder / "original.zip").unlink()
        result = assets.execute("local_skill_read", {"name": name}, "sim")
        self.assertTrue(result["ok"])
        self.assertIn("Platform edited", result["result"]["content"])
        self.assertFalse(result["result"]["truncated"])
        for bad in ("../config.json", "/etc/passwd", "C:\\config.json", "https://example.com", None, {}, "missing"):
            self.assertFalse(assets.execute("local_skill_read", {"name": bad}, "sim")["ok"])
        self.assertFalse(assets.execute("local_skill_read", {"name": name, "path": "../"}, "sim")["ok"])
        self.assertFalse(assets.execute("local_skill_read", {"name": name}, "report")["ok"])
        (folder / "SKILL.md").unlink()
        result = assets.execute("local_skill_read", {"name": name}, "sim")
        self.assertFalse(result["ok"])
        self.assertIn("缺失", result["result"])

    def test_malicious_or_corrupt_zip_is_not_extracted_or_silently_replaced(self):
        name = "sim-five-step-method"
        archive_path = self.root / "skills" / assets._SKILLS[name][0] / "original.zip"
        for entry in ("../SKILL.md", "/SKILL.md", "C:/SKILL.md", "..\\SKILL.md"):
            with self.subTest(entry=entry):
                with zipfile.ZipFile(archive_path, "w") as archive:
                    archive.writestr(entry, "unsafe")
                self.assertFalse(assets.execute("local_skill_read", {"name": name}, "sim")["ok"])
        with zipfile.ZipFile(archive_path, "w") as archive:
            archive.writestr("a/SKILL.md", "first")
            archive.writestr("b/SKILL.md", "second")
        self.assertFalse(assets.execute("local_skill_read", {"name": name}, "sim")["ok"])
        archive_path.write_bytes(b"not a zip")
        self.assertFalse(assets.execute("local_skill_read", {"name": name}, "sim")["ok"])

    def test_count_and_uniqueness_validation_preserves_previous_index(self):
        file_name = "chunks-" + MATH + ".json"
        original = self.load_json(file_name)
        variants = []
        data = copy.deepcopy(original)
        data["files"][0]["expectedChunks"] += 1
        variants.append(data)
        data = copy.deepcopy(original)
        data["files"][0]["chunks"][1]["code"] = data["files"][0]["chunks"][0]["code"]
        variants.append(data)
        data = copy.deepcopy(original)
        data["files"][0]["chunks"][1]["chunkSortNumber"] = -1
        variants.append(data)
        data = copy.deepcopy(original)
        data["files"].append(copy.deepcopy(data["files"][0]))
        variants.append(data)
        data = copy.deepcopy(original)
        data["files"][0]["chunks"][0].pop("chunkContent")
        variants.append(data)
        data = copy.deepcopy(original)
        data["kbCode"] = GPP
        variants.append(data)
        for number, data in enumerate(variants):
            with self.subTest(number=number):
                self.write_json(file_name, data)
                self.assert_failed_build_preserves()

    def test_record_count_duplicate_id_and_duplicate_object_validation(self):
        name = "records-" + RECORDS + ".json"
        original = self.load_json(name)
        data = copy.deepcopy(original)
        data["total"] += 1
        self.write_json(name, data)
        self.assert_failed_build_preserves()
        for same_identity in (True, False):
            data = copy.deepcopy(original)
            if same_identity:
                data["records"][1]["id"] = data["records"][0]["id"]
            else:
                data["records"][1] = copy.deepcopy(data["records"][0])
            self.write_json(name, data)
            self.assert_failed_build_preserves()

    def test_catalog_completeness_file_counts_and_original_names(self):
        name = "catalog-export.json"
        original = self.load_json(name)
        for change in ("missing", "duplicate", "count", "name"):
            data = copy.deepcopy(original)
            if change == "missing":
                data["knowledge"].pop()
            elif change == "duplicate":
                data["knowledge"].append(copy.deepcopy(data["knowledge"][0]))
            elif change == "count":
                data["knowledge"][0]["detail"]["fileSum"] += 1
            else:
                data["knowledge"][0]["files"][0]["fileOriginalName"] = "wrong.md"
            self.write_json(name, data)
            self.assert_failed_build_preserves()

    def test_missing_stale_index_and_incomplete_json_are_errors(self):
        path = self.root / ("chunks-" + MATH + ".json")
        path.write_text("{", encoding="utf-8")
        self.assert_failed_build_preserves()
        self.assertFalse(assets.execute("local_math_search", {"query": "Entropy"}, "math")["ok"])
        path.unlink()
        self.assert_failed_build_preserves()
        result = assets.execute("local_math_search", {"query": ""}, "math")
        self.assertFalse(result["ok"])
        self.assertIn("缺失", result["result"])
        (self.root / assets.INDEX_NAME).unlink()
        with self.assertRaisesRegex(assets.LocalAssetsError, "索引缺失"):
            self.search("Entropy")
        self.assertFalse((self.root / assets.INDEX_NAME).exists())

    def test_atomic_replace_failure_and_read_only_queries(self):
        before = self.digest()
        raw = {p: self.digest(p) for p in self.root.glob("*.json")}
        with mock.patch.object(assets.os, "replace", side_effect=PermissionError("locked")):
            self.assert_failed_build_preserves()
        for _ in range(3):
            self.assertTrue(self.search("Entropy"))
        self.assertEqual(before, self.digest())
        self.assertFalse((self.root / (assets.INDEX_NAME + "-wal")).exists())
        with assets._readonly(self.root / assets.INDEX_NAME) as connection:
            with self.assertRaises(sqlite3.OperationalError):
                connection.execute("DELETE FROM passages")
        connection.close()
        assets.build_index(asset_dir=self.root)
        self.assertEqual(1, len(self.search("Entropy")))
        for path, digest in raw.items():
            self.assertEqual(digest, self.digest(path))

    def test_unrelated_database_is_not_overwritten(self):
        path = self.root / assets.INDEX_NAME
        path.unlink()
        with sqlite3.connect(path) as connection:
            connection.execute("CREATE TABLE valuable(data TEXT)")
            connection.execute("INSERT INTO valuable VALUES('keep')")
        connection.close()
        self.assert_failed_build_preserves()
        with self.assertRaises(assets.LocalAssetsError):
            self.search("Entropy")

    def test_empty_business_export_cannot_replace_nonempty_index(self):
        for code, (_, kind) in assets._KBS.items():
            name = kind + "-" + code + ".json"
            data = self.load_json(name)
            if kind == "chunks":
                for file in data["files"]:
                    for chunk in file["chunks"]:
                        chunk["chunkContent"] = ""
            else:
                data["records"] = []
                data["total"] = 0
            self.write_json(name, data)
        self.assert_failed_build_preserves()

    def test_failed_first_build_does_not_create_index(self):
        (self.root / assets.INDEX_NAME).unlink()
        (self.root / ("records-" + SIM + ".json")).unlink()
        with self.assertRaises(assets.LocalAssetsError):
            assets.build_index(asset_dir=self.root)
        self.assertFalse((self.root / assets.INDEX_NAME).exists())
        self.assertEqual([], list(self.root.glob(".search-*")))


if __name__ == "__main__":
    unittest.main(verbosity=2)
