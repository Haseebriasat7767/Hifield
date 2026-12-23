import unittest
from app.facial_rig_calibration import calibrate_facial_rig

class FacialRigCalibrationTests(unittest.TestCase):
 def test_maps_arkit_targets_and_side_gains(self):
  report=calibrate_facial_rig(["jawOpen","mouthSmileLeft","mouthSmileRight","eyeBlinkLeft","eyeBlinkRight","browInnerUp"],{"left_gain":0.8,"right_gain":1.1})
  self.assertEqual(report["mappings"]["jaw_open"]["targets"],["jawOpen"])
  self.assertEqual(report["mappings"]["smile"]["targets"],["mouthSmileLeft","mouthSmileRight"])
  self.assertEqual(report["mappings"]["blink.L"]["gain"],0.8)
  self.assertEqual(report["mappings"]["blink.R"]["gain"],1.1)
 def test_missing_and_ambiguous_are_reported(self):
  report=calibrate_facial_rig(["mouthSmileLeft","mouthSmileRight","smile"])
  self.assertIn("jaw_open",report["missing_channels"])
  self.assertIn("smile",[x["channel"] for x in report["ambiguous_mappings"]])
 def test_rejects_invalid_gain_and_large_input(self):
  with self.assertRaises(ValueError): calibrate_facial_rig(["jawOpen"],{"expression_gain":3})
  with self.assertRaises(ValueError): calibrate_facial_rig(["x"]*4097)
 def test_empty_morph_list_is_partial_not_false_pass(self):
  report=calibrate_facial_rig([])
  self.assertEqual(report["status"],"partial")
  self.assertEqual(report["coverage_percent"],0)
if __name__=="__main__": unittest.main()
