import asyncio
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from cue.agent import AgentError, CueAgent
from cue.config import Config, ConfigError, ConfigStore
from cue.demo import initial_state, run_demo_task
from cue.parser import ActionFormatError, describe_action, normalize_action
from cue.safety import assess, sensitive_text


class ParserTests(unittest.TestCase):
    def test_fenced_nested_open_app(self):
        action = normalize_action('```json\n{"name":"open_app","arguments":{"name":"Notes"}}\n```')
        self.assertEqual(action["action"], "open_app")
        self.assertEqual(action["name"], "Notes")

    def test_coordinates_aliases_and_hotkeys(self):
        action = normalize_action('{"action":"left_click","x":"500","y":420,"label":"Save"}')
        self.assertEqual(action["action"], "click")
        self.assertEqual((action["x"], action["y"]), (500, 420))
        shortcut = normalize_action({"action": "shortcut", "keys": "mod+l"})
        self.assertEqual(shortcut["keys"], ["mod", "l"])
        typed = normalize_action({"action": "typewrite", "text": "hello\nworld"})
        self.assertEqual(typed["text"], "hello\nworld")

    def test_one_object_in_noisy_text(self):
        action = normalize_action('Here is my plan: {"action":"wait","seconds":1} thanks!')
        self.assertEqual(action["action"], "wait")
        self.assertEqual(action["seconds"], 1.0)

    def test_rejects_bad_values(self):
        with self.assertRaises(ActionFormatError):
            normalize_action({"action": "click", "x": 1200, "y": 20})
        with self.assertRaises(ActionFormatError):
            normalize_action({"action": "open_url", "url": "file:///etc/passwd"})
        with self.assertRaises(ActionFormatError):
            normalize_action({"action": "dance"})
        with self.assertRaises(ActionFormatError):
            normalize_action("no json here")

    def test_description(self):
        title, _ = describe_action({"action": "click", "x": 1, "y": 2, "label": "Send"})
        self.assertIn("Send", title)


class SafetyTests(unittest.TestCase):
    def test_default_is_friendly_for_safe_clicks(self):
        self.assertFalse(assess({"action": "click", "label": "Save note"}, "risky").required)
        self.assertFalse(assess({"action": "type", "text": "Groceries"}, "risky").required)
        self.assertFalse(assess({"action": "done", "summary": "ok"}, "risky").required)

    def test_risky_labels_and_intents_pause(self):
        self.assertTrue(assess({"action": "click", "label": "Send message"}, "risky").required)
        self.assertTrue(assess({"action": "click", "label": "Delete note"}, "risky").required)
        self.assertTrue(assess({"action": "click", "label": "Anything", "risk": "pay"}, "risky").required)
        self.assertTrue(assess({"action": "open_app", "name": "Terminal"}, "risky").required)

    def test_auto_run_skips_normal_risks_but_not_secrets(self):
        self.assertFalse(assess({"action": "click", "label": "Delete note"}, "auto").required)
        self.assertTrue(assess({"action": "type", "text": "4111 1111 1111 1111"}, "auto").required)
        self.assertTrue(assess({"action": "type", "text": "sk-abcdefghijklmnopqrstuvwxyz"}, "auto").required)
        self.assertTrue(assess({"action": "type", "text": "hunter2", "risk": "password"}, "auto").required)
        self.assertTrue(sensitive_text("my card 4111111111111111") != "")
        self.assertEqual(sensitive_text("Milk and eggs"), "")

    def test_every_mode_pauses_for_actions(self):
        self.assertTrue(assess({"action": "click", "label": "Save note"}, "every").required)
        self.assertFalse(assess({"action": "wait", "seconds": 1}, "every").required)


class ConfigTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.store = ConfigStore(Path(self.temp.name))
        self.env = patch.dict(
            os.environ,
            {"CUE_API_KEY": "", "OPENAI_API_KEY": "", "OPENROUTER_API_KEY": "", "CUE_PROVIDER": "demo"},
        )
        self.env.start()

    def tearDown(self):
        self.env.stop()
        self.temp.cleanup()

    def test_key_is_private_and_saved_locally(self):
        cfg = self.store.update(
            {
                "provider": "openai",
                "model": "gpt-4.1-mini",
                "base_url": "https://api.openai.com/v1",
                "api_key": "sk-test-secret-1234567890",
                "safety": "risky",
                "custom_instruction": "Prefer Safari.",
            }
        )
        self.assertEqual(self.store.load().api_key, "sk-test-secret-1234567890")
        public = self.store.public(cfg)
        self.assertNotIn("api_key", public)
        self.assertTrue(public["has_key"])
        self.assertNotIn("sk-test", str(public))

    def test_key_is_cleared_when_server_changes(self):
        self.store.update(
            {
                "provider": "openai",
                "model": "gpt-4.1-mini",
                "base_url": "https://api.openai.com/v1",
                "api_key": "sk-test-secret-1234567890",
            }
        )
        cfg = self.store.update(
            {
                "provider": "openai",
                "model": "qwen/qwen3-vl-8b-instruct",
                "base_url": "https://openrouter.ai/api/v1",
                "api_key": "",
            }
        )
        self.assertEqual(cfg.api_key, "")

    def test_validation(self):
        with self.assertRaises(ConfigError):
            self.store.update(
                {
                    "provider": "openai",
                    "model": "gpt-4.1-mini",
                    "base_url": "http://example.com/v1",
                    "api_key": "sk-test-1234567890",
                }
            )
        with self.assertRaises(ConfigError):
            self.store.update({"provider": "ollama", "model": "qwen3-vl:8b", "base_url": "ftp://localhost"})
        with self.assertRaises(ConfigError):
            self.store.update({"provider": "demo", "safety": "whatever"})

    def test_ollama_strips_v1_and_demo_hides_model(self):
        cfg = self.store.update(
            {"provider": "ollama", "model": "qwen3-vl:8b", "base_url": "http://localhost:11434/v1/"}
        )
        self.assertEqual(cfg.base_url, "http://localhost:11434")
        demo = self.store.update({"provider": "demo"})
        self.assertEqual(demo.model, "")
        self.assertEqual(self.store.public(demo)["model"], "Practice desktop")


class DemoFlowTests(unittest.TestCase):
    def _run(self, task, mode="act", safety="risky", approve=True):
        events = []

        async def emit(event):
            events.append(event)

        async def wait_for_approval(approval_id):
            return approve

        asyncio.run(run_demo_task(task, mode, safety, emit, wait_for_approval, asyncio.Event()))
        return events

    def test_notes_flow_saves_a_note(self):
        events = self._run("Write a note with my grocery list")
        states = [e["state"] for e in events if e["type"] == "state"]
        done = [e for e in events if e["type"] == "done"][-1]
        self.assertEqual(done["status"], "completed")
        self.assertTrue(done["ok"])
        self.assertIn("Groceries", states[-1]["existing_notes"])
        self.assertEqual(states[-1]["view_title"], "Groceries")
        self.assertEqual(states[-1]["note_flash"], "Saved to Notes")
        self.assertEqual(states[-1]["draft_body"], "Milk, eggs, bread, coffee")
        active = [e for e in events if e["type"] == "step" and e["status"] == "active"]
        self.assertEqual(len(active), 5)
        self.assertTrue(any(e.get("typing") for e in active))

    def test_delete_requires_approval_and_deny_changes_nothing(self):
        events = self._run("Delete the Weekend ideas note", approve=False)
        done = [e for e in events if e["type"] == "done"][-1]
        states = [e["state"] for e in events if e["type"] == "state"]
        self.assertEqual(done["status"], "stopped")
        self.assertFalse(done["ok"])
        self.assertTrue(any(e["type"] == "approval" for e in events))
        self.assertIn("Weekend ideas", states[-1]["existing_notes"])
        self.assertEqual(states[-1]["note_flash"], "")

    def test_delete_after_approval_removes_note(self):
        events = self._run("Delete the Weekend ideas note", approve=True)
        done = [e for e in events if e["type"] == "done"][-1]
        states = [e["state"] for e in events if e["type"] == "state"]
        self.assertEqual(done["status"], "completed")
        self.assertEqual(states[-1]["existing_notes"], ["Groceries"])
        self.assertEqual(states[-1]["note_flash"], "Moved to Trash")

    def test_calculator_flow(self):
        events = self._run("Calculate 48 × 7 in the calculator")
        states = [e["state"] for e in events if e["type"] == "state"]
        self.assertEqual(states[-1]["calc_display"], "336")
        self.assertEqual(states[-1]["calc_expression"], "48 × 7 =")

    def test_show_me_points_and_never_opens_a_window(self):
        events = self._run("Show me where to change the theme", mode="show")
        pointer = [e for e in events if e["type"] == "pointer"][-1]
        states = [e["state"] for e in events if e["type"] == "state"]
        done = [e for e in events if e["type"] == "done"][-1]
        self.assertEqual(pointer["selector"], "[data-cue='settings-icon']")
        self.assertFalse(states[-1]["note_open"])
        self.assertFalse(states[-1]["calc_open"])
        self.assertEqual(done["status"], "completed")

    def test_unknown_demo_task_is_explained(self):
        events = self._run("Book a flight to Tokyo")
        done = [e for e in events if e["type"] == "done"][-1]
        self.assertEqual(done["status"], "unsupported")
        self.assertFalse(done["ok"])
        self.assertTrue(any("Demo mode" in e.get("text", "") for e in events if e["type"] == "message"))


class FakeDesktop:
    def __init__(self):
        self.actions = []

    def screenshot(self):
        return "YWJj", 1000, 1000

    def execute(self, action):
        self.actions.append(action)
        return "ok"


class FakeProvider:
    def __init__(self, replies):
        self.replies = list(replies)
        self.calls = 0

    async def decide(self, *args, **kwargs):
        self.calls += 1
        item = self.replies.pop(0) if len(self.replies) > 1 else self.replies[0]
        return item


class AgentLoopTests(unittest.TestCase):
    def _cfg(self, safety="risky"):
        return Config(
            provider="ollama",
            model="fake-vision",
            base_url="http://localhost:11434",
            safety=safety,
        )

    def _run(self, replies, approve=True, safety="risky"):
        events = []
        desktop = FakeDesktop()
        provider = FakeProvider(replies)

        async def emit(event):
            events.append(event)

        async def wait_for_approval(approval_id):
            return approve

        agent = CueAgent(
            self._cfg(safety),
            emit=emit,
            wait_for_approval=wait_for_approval,
            stop_event=asyncio.Event(),
            desktop_factory=lambda: desktop,
            provider_factory=lambda cfg: provider,
        )
        asyncio.run(agent.run("Do the task", "act"))
        return events, desktop, provider

    def test_click_then_done(self):
        events, desktop, provider = self._run(
            [
                {"_raw": '{"action":"click","x":500,"y":500,"label":"Notes","risk":"none"}'},
                {"_raw": '{"action":"done","summary":"I opened Notes."}'},
            ]
        )
        self.assertEqual(provider.calls, 2)
        self.assertEqual(len(desktop.actions), 1)
        self.assertEqual(desktop.actions[0]["action"], "click")
        types = [e["type"] for e in events]
        self.assertEqual(types[0], "session")
        self.assertGreaterEqual(types.count("screen"), 2)
        done = [e for e in events if e["type"] == "done"][-1]
        self.assertEqual(done["status"], "completed")
        self.assertTrue(done["ok"])
        self.assertEqual(done["summary"], "I opened Notes.")

    def test_risky_click_denied_never_executes(self):
        events, desktop, provider = self._run(
            [{"_raw": '{"action":"click","x":500,"y":500,"label":"Send","risk":"send"}'}],
            approve=False,
        )
        self.assertEqual(desktop.actions, [])
        self.assertEqual(provider.calls, 1)
        approval = [e for e in events if e["type"] == "approval"][-1]
        self.assertIn("sends", approval["reason"])
        done = [e for e in events if e["type"] == "done"][-1]
        self.assertEqual(done["status"], "stopped")
        self.assertFalse(done["ok"])

    def test_risky_click_approved_executes(self):
        events, desktop, provider = self._run(
            [
                {"_raw": '{"action":"click","x":500,"y":500,"label":"Send","risk":"send"}'},
                {"_raw": '{"action":"done","summary":"Sent."}'},
            ],
            approve=True,
        )
        self.assertEqual(len(desktop.actions), 1)
        done = [e for e in events if e["type"] == "done"][-1]
        self.assertEqual(done["status"], "completed")

    def test_bad_reply_gets_one_retry(self):
        events, desktop, provider = self._run(
            [
                {"_raw": "not json"},
                {"_raw": '{"action":"done","summary":"Recovered."}'},
            ]
        )
        self.assertEqual(provider.calls, 2)
        self.assertEqual(desktop.actions, [])
        done = [e for e in events if e["type"] == "done"][-1]
        self.assertEqual(done["summary"], "Recovered.")

    def test_two_bad_replies_raise_agent_error(self):
        with self.assertRaises(AgentError):
            self._run([{"_raw": "not json"}])

    def test_show_mode_points_without_executing(self):
        events = []
        desktop = FakeDesktop()
        provider = FakeProvider(
            [{"_raw": '{"action":"point","x":250,"y":600,"label":"Appearance","say":"Choose Appearance here."}'}]
        )

        async def emit(event):
            events.append(event)

        async def wait_for_approval(approval_id):
            return True

        agent = CueAgent(
            self._cfg(),
            emit=emit,
            wait_for_approval=wait_for_approval,
            stop_event=asyncio.Event(),
            desktop_factory=lambda: desktop,
            provider_factory=lambda cfg: provider,
        )
        asyncio.run(agent.run("Where is the theme setting?", "show"))
        self.assertEqual(desktop.actions, [])
        pointer = [e for e in events if e["type"] == "pointer"][-1]
        self.assertEqual((pointer["x"], pointer["y"]), (250, 600))
        done = [e for e in events if e["type"] == "done"][-1]
        self.assertEqual(done["status"], "completed")


if __name__ == "__main__":
    unittest.main()
