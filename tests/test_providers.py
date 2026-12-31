import asyncio
import json
import os
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest.mock import patch

from cue.config import Config
from cue.providers import ModelProvider, ProviderError, provider_status, test_provider


class MockProviderHandler(BaseHTTPRequestHandler):
    def log_message(self, *args):  # keep test output clean
        return

    def _json(self, status, payload):
        data = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        self.server.calls.append({"method": "GET", "path": self.path})
        if self.path == "/api/tags":
            self._json(200, {"models": [{"name": "qwen3-vl:8b"}, {"name": "qwen3-vl:4b"}]})
            return
        self._json(404, {"error": "not found"})

    def do_POST(self):
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length)
        try:
            body = json.loads(raw or b"{}")
        except ValueError:
            body = {}
        self.server.calls.append(
            {
                "method": "POST",
                "path": self.path,
                "headers": dict(self.headers),
                "body": body,
            }
        )

        if self.path == "/api/chat":
            if body.get("model") == "missing:7b":
                self._json(404, {"error": "model 'missing:7b' not found, try pulling it first"})
                return
            self._json(200, {"message": {"role": "assistant", "content": '{"action":"done","summary":"ok"}'}})
            return

        if self.path == "/v1/chat/completions":
            model = body.get("model")
            if model == "auth-fail":
                self._json(401, {"error": {"message": "Incorrect API key provided: sk-test-secret-1234567890"}})
                return
            if model == "strict-model" and ("temperature" in body or "response_format" in body):
                self._json(
                    400,
                    {"error": {"message": "temperature and response_format are not supported with this model"}},
                )
                return
            self._json(
                200,
                {"choices": [{"message": {"role": "assistant", "content": '{"action":"done","summary":"ok"}'}}]},
            )
            return

        self._json(404, {"error": "not found"})


class ProviderTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), MockProviderHandler)
        cls.server.calls = []
        cls.base = f"http://127.0.0.1:{cls.server.server_address[1]}"
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def setUp(self):
        self.server.calls.clear()
        env = patch.dict(
            os.environ,
            {"CUE_API_KEY": "", "OPENAI_API_KEY": "", "OPENROUTER_API_KEY": ""},
        )
        env.start()
        self.addCleanup(env.stop)

    def ollama_cfg(self, model="qwen3-vl:8b"):
        return Config(provider="ollama", model=model, base_url=self.base + "/v1/")

    def cloud_cfg(self, model="strict-model", key="sk-test-secret-1234567890"):
        return Config(
            provider="openai",
            model=model,
            base_url=self.base + "/v1",
            api_key=key,
            safety="risky",
        )

    def test_ollama_status_ready_and_missing_model(self):
        status = asyncio.run(provider_status(self.ollama_cfg()))
        self.assertTrue(status["ready"])
        self.assertIn("qwen3-vl:8b", status["detail"])

        missing = asyncio.run(provider_status(self.ollama_cfg("missing:7b")))
        self.assertFalse(missing["ready"])
        self.assertIn("not installed", missing["detail"])
        self.assertIn("ollama pull missing:7b", missing["hint"])

        tested = asyncio.run(test_provider(self.ollama_cfg("missing:7b")))
        self.assertFalse(tested["ok"])
        self.assertIn("ollama pull", tested["hint"])

    def test_ollama_decide_sends_image_and_gets_json(self):
        cfg = self.ollama_cfg()
        provider = ModelProvider(cfg)
        raw = asyncio.run(provider.decide("act", "Open Notes", "YWJj", [], "Be brief.", 1, 20))
        self.assertIn('"action":"done"', raw["_raw"])
        chat = [c for c in self.server.calls if c.get("path") == "/api/chat"][-1]
        self.assertEqual(chat["body"]["model"], "qwen3-vl:8b")
        self.assertFalse(chat["body"]["stream"])
        self.assertEqual(chat["body"]["format"], "json")
        user = chat["body"]["messages"][1]
        self.assertEqual(user["images"], ["YWJj"])
        self.assertIn("Open Notes", user["content"])
        self.assertIn("Be brief.", chat["body"]["messages"][0]["content"])
        self.assertNotIn("sk-test-secret", json.dumps(chat["body"]))

    def test_openai_compat_retries_unsupported_parameters_and_sends_image(self):
        cfg = self.cloud_cfg("strict-model")
        provider = ModelProvider(cfg)
        raw = asyncio.run(provider.decide("act", "Open Notes", "YWJj", [], "", 1, 20))
        self.assertIn('"action":"done"', raw["_raw"])

        posts = [c for c in self.server.calls if c.get("path") == "/v1/chat/completions"]
        self.assertEqual(len(posts), 2)
        first, second = posts[0]["body"], posts[1]["body"]
        self.assertIn("temperature", first)
        self.assertIn("response_format", first)
        self.assertNotIn("temperature", second)
        self.assertNotIn("response_format", second)

        self.assertEqual(second["model"], "strict-model")
        self.assertEqual(posts[1]["headers"].get("Authorization"), "Bearer sk-test-secret-1234567890")
        system, user = second["messages"]
        self.assertIn("computer", system["content"].lower())
        self.assertEqual(user["content"][1]["type"], "image_url")
        self.assertTrue(user["content"][1]["image_url"]["url"].startswith("data:image/jpeg;base64,YWJj"))

    def test_cloud_status_test_and_auth_error_do_not_leak_key(self):
        cfg = self.cloud_cfg("strict-model")
        status = asyncio.run(provider_status(cfg))
        self.assertTrue(status["ready"])
        self.assertNotIn("sk-test-secret", json.dumps(status))

        tested = asyncio.run(test_provider(cfg))
        self.assertTrue(tested["ok"])

        bad = self.cloud_cfg("auth-fail")
        result = asyncio.run(test_provider(bad))
        self.assertFalse(result["ok"])
        self.assertIn("rejected the API key", result["detail"])
        self.assertNotIn("sk-test-secret", result["detail"] + result["hint"])

        with self.assertRaises(ProviderError) as ctx:
            asyncio.run(ModelProvider(bad).decide("act", "Open Notes", "YWJj", [], "", 1, 20))
        self.assertIn("rejected the API key", ctx.exception.message)
        self.assertNotIn("sk-test-secret", ctx.exception.message + ctx.exception.hint)

    def test_cloud_without_key_is_not_ready(self):
        cfg = self.cloud_cfg(key="")
        status = asyncio.run(provider_status(cfg))
        self.assertFalse(status["ready"])
        self.assertIn("API key", status["detail"])
        tested = asyncio.run(test_provider(cfg))
        self.assertFalse(tested["ok"])


if __name__ == "__main__":
    unittest.main()
