import unittest, manual

def unit():
    return {"items": [{"code": "H_11", "name": "", "value": 1000, "source": "Raw material consumed",
                       "lines": [{"name": "Raw material consumed", "amount": 1000}]}], "problems": []}

def values(r): return {i["code"]: i["value"] for i in r["items"]}

class Split(unittest.TestCase):
    lines = [{"code": "H_1", "amount": 600, "name": "Steel"}, {"code": "H_25", "amount": 300},
             {"code": "I_1", "amount": 100}]

    def test_split_save_again_and_remove(self):
        r = manual.split(unit(), "H_11", self.lines)
        self.assertEqual(values(r), {"H_11": 0, "H_1": 600, "H_25": 300, "I_1": 100})
        self.assertEqual(values(manual.apply(r)), values(r))
        self.assertEqual(values(manual.split(r, "H_11", self.lines)), values(r))
        self.assertEqual(values(manual.split(r, "H_11", [])), {"H_11": 1000})

    def test_must_add_up(self):
        with self.assertRaises(ValueError): manual.split(unit(), "H_11", self.lines[:2])

    def test_changed_total_is_flagged(self):
        r = manual.strip(manual.split(unit(), "H_11", self.lines))
        r["items"][0]["value"] = 1200
        r = manual.apply(r)
        self.assertEqual(values(r), {"H_11": 1200})
        self.assertIn("since it was split", r["problems"][-1]["why"])
