import unittest
from app.platform_services import _hash_password, _verify_password, choose_route, estimate_cost
class PlatformFoundationTests(unittest.TestCase):
    def test_password_hash_is_salted_and_verifiable(self):
        a=_hash_password("correct horse battery staple"); b=_hash_password("correct horse battery staple")
        self.assertNotEqual(a,b); self.assertTrue(_verify_password("correct horse battery staple",a)); self.assertFalse(_verify_password("wrong password",a))
    def test_password_minimum_length(self):
        with self.assertRaises(ValueError): _hash_password("short")
    def test_pricing_defaults_to_zero_without_rate(self):
        cost,rate=estimate_cost("test","missing-model",12,"tokens"); self.assertEqual((cost,rate),(0,0))
    def test_route_shape_is_provider_independent(self):
        route=choose_route("unit-test-task"); self.assertIn("primary",route); self.assertIn("fallbacks",route)
if __name__=="__main__": unittest.main()
