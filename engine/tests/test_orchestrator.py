import unittest
from app.orchestrator import build_shot_job_payloads

class OrchestratorTests(unittest.TestCase):
    def test_shot_jobs_keep_scene_prompt_and_pending_state(self):
        plan={"scenes":[{"scene_id":"S1","shots":[{"shot_id":"S1-SH01","generation_prompt":"A slow push-in."}]}]}
        jobs=build_shot_job_payloads(plan,"project-1","plan-1")
        self.assertEqual(len(jobs),1)
        self.assertEqual(jobs[0]["kind"],"orchestrator_shot")
        self.assertEqual(jobs[0]["payload"]["shot"]["generation_prompt"],"A slow push-in.")
        self.assertEqual(jobs[0]["payload"]["status"],"awaiting_worker_execution")

    def test_empty_plan_creates_no_shot_jobs(self):
        self.assertEqual(build_shot_job_payloads({"scenes":[]},"p","plan"),[])

if __name__ == "__main__":
    unittest.main()
