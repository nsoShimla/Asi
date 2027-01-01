import os, unittest
from run_all import run_all

PDF = "data/samples/input1.pdf"
WANT = {"D_8": 4402152.58, "D_9": 12183487, "D_10": 14338122.16,
        "D_12": 8182498.36, "D_13": 3138333.61, "D_14": 24049488.92}

@unittest.skipUnless(os.path.exists(PDF), "no sample PDF")
class Input1Doc(unittest.TestCase):
    def test_block_d_values(self):
        V = run_all([PDF])["V"]
        for code, want in WANT.items():
            # note values are rounded to whole rupees
            self.assertAlmostEqual(V[code], want, delta=1, msg=code)

if __name__ == "__main__": unittest.main()
