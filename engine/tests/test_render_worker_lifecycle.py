import threading
import unittest
from unittest.mock import patch

from app import render


class RenderWorkerLifecycleTests(unittest.TestCase):
    def test_worker_respects_pre_signaled_stop_event(self):
        stop = threading.Event()
        stop.set()
        with patch.object(render, "initialize_queue") as initialize, \
             patch.object(render, "claim_next_job") as claim:
            render.run_render_worker(stop)
        initialize.assert_called_once()
        claim.assert_not_called()

    def test_worker_waits_on_stop_event_when_queue_is_empty(self):
        stop = threading.Event()
        calls = []
        def claim():
            calls.append("claim")
            stop.set()
            return None
        with patch.object(render, "initialize_queue"), \
             patch.object(render, "claim_next_job", side_effect=claim):
            render.run_render_worker(stop)
        self.assertEqual(calls, ["claim"])
