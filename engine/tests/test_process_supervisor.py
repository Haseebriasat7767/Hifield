import unittest
from unittest.mock import Mock

from scripts.run_api_and_worker import build_commands, supervise


class SupervisorTests(unittest.TestCase):
    def test_worker_is_disabled_by_default(self):
        commands = build_commands({"PORT": "10000"})
        self.assertEqual([name for name, _ in commands], ["api"])

    def test_embedded_mode_starts_worker_before_api(self):
        commands = build_commands({
            "HIFIELD_ORCHESTRATOR_WORKER_MODE": "embedded",
            "PORT": "10000",
        })
        self.assertEqual([name for name, _ in commands], ["orchestrator-worker", "api"])
        self.assertEqual(commands[0][1][-2:], ["-m", "app.worker"])
        self.assertIn("app.main:app", commands[1][1])

    def test_embedded_render_worker_is_started(self):
        commands = build_commands({
            "HIFIELD_RENDER_WORKER_MODE": "embedded",
            "PORT": "10000",
        })
        self.assertEqual([name for name, _ in commands], ["render-worker", "api"])
        self.assertEqual(commands[0][1][-2:], ["-m", "app.render_worker"])

    def test_both_workers_start_before_api(self):
        commands = build_commands({
            "HIFIELD_ORCHESTRATOR_WORKER_MODE": "embedded",
            "HIFIELD_RENDER_WORKER_MODE": "embedded",
        })
        self.assertEqual(
            [name for name, _ in commands],
            ["orchestrator-worker", "render-worker", "api"],
        )

    def test_unknown_mode_fails_closed(self):
        with self.assertRaises(ValueError):
            build_commands({"HIFIELD_ORCHESTRATOR_WORKER_MODE": "remote-ish"})
        with self.assertRaises(ValueError):
            build_commands({"HIFIELD_RENDER_WORKER_MODE": "remote-ish"})

    def test_unexpected_child_exit_restarts_container(self):
        child = Mock()
        child.poll.return_value = 0
        child.terminate = Mock()
        child.wait = Mock()
        result = supervise(
            [("worker", ["python", "-m", "app.worker"])],
            popen=lambda _command: child,
            sleep=lambda _seconds: None,
        )
        self.assertEqual(result, 1)


if __name__ == "__main__":
    unittest.main()
