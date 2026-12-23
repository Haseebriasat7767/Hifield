import unittest
from unittest.mock import patch
from app.orchestrator import build_shot_job_payloads, build_orchestration_plan

class OrchestratorTests(unittest.TestCase):
    def test_shot_jobs_keep_scene_prompt_and_pending_state(self):
        plan={"scenes":[{"scene_id":"S1","shots":[{"shot_id":"S1-SH01","generation_prompt":"A slow push-in."}]}]}
        jobs=build_shot_job_payloads(plan,"project-1","plan-1")
        self.assertEqual(len(jobs),1)
        self.assertEqual(jobs[0]["kind"],"orchestrator_shot")
        self.assertEqual(jobs[0]["payload"]["shot"]["generation_prompt"],"A slow push-in.")
        self.assertEqual(jobs[0]["payload"]["status"],"awaiting_worker_execution")

    @patch("app.orchestrator.get_provider")
    def test_plan_normalizes_shots_and_rebuilds_valid_assembly(self, provider_factory):
        provider_factory.return_value.generate_json.return_value = {
            "scenes": [{"scene_id": "S1", "shots": [
                {"shot_id": "S1-A", "generation_prompt": "A wide shot.", "duration_seconds": 45},
                {"shot_id": "S1-B", "generation_prompt": "A close-up.", "duration_seconds": 3}
            ]}],
            "assembly": {"sequence": [{"shot_id": "invented-id", "order": 1}]}
        }
        plan = build_orchestration_plan({
            "scenes": [{"scene_id": "S1", "scene_text": "A sufficiently detailed scene description."}]
        })
        self.assertEqual(plan["summary"]["shot_count"], 2)
        self.assertEqual(plan["summary"]["planned_duration_seconds"], 33.0)
        self.assertEqual([x["shot_id"] for x in plan["assembly"]["sequence"]], ["S1-A", "S1-B"])

    def test_empty_plan_creates_no_shot_jobs(self):
        self.assertEqual(build_shot_job_payloads({"scenes":[]},"p","plan"),[])

if __name__ == "__main__":
    unittest.main()
