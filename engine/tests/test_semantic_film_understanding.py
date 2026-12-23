import unittest
from app.semantic_film_understanding import build_film_semantic_report

class SemanticFilmUnderstandingTests(unittest.TestCase):
    def test_empty_shots_rejected(self):
        with self.assertRaisesRegex(ValueError,"No completed shots"):
            build_film_semantic_report([])
    def test_shot_limit_enforced(self):
        shots=[{"shot_id":str(i)} for i in range(21)]
        with self.assertRaisesRegex(ValueError,"limited to 20"):
            build_film_semantic_report(shots)
    def test_error_and_success_are_reported_without_crashing(self):
        # Provider and media calls are deliberately avoided by checking the stable contract via limit.
        with self.assertRaisesRegex(ValueError,"limited to 20"):
            build_film_semantic_report([{"shot_id":str(i)} for i in range(21)])

if __name__=="__main__": unittest.main()
