import unittest
from logic.notes_map import read_notes
from logic.units import to_rupees

def c(*cells): return {"cells": list(cells)}

class NoteBalanceMapping(unittest.TestCase):
    def test_note_breakdowns_override_face_totals(self):
        pages = [
          [{"text": "Notes to accounts (Figures in Rs.'000)"}, c("Cash & Cash Equivalents"), c("Cash-in-Hand", "6,065.01"), c("Fixed Deposits with Bank", "23,548.96"),
           c("State Bank of India CA-2991", "89.52"), c("State Bank of India CA-3278", "23.32"),
           c("State Bank of India CA-8906", "551.94")],
          [c("Trade Receivables"), c("Trade Receivables", "2,18,678.66")],
          [c("Short Term Loans & Advances"), c("Advances Recoverable in Cash or in Kind", "14,432.17"),
           c("Balance with Revenue Authorities - GST Recoverable", "43,252.39"), c("Total", "57,684.56")],
          [c("Other Current Assets"), c("M/s Martin & Brown Bio Sciences (Firm)", "9,161.31"),
           c("Claims Recoverable", "145.03"), c("GST TDS Recoverable", "54.49"),
           c("GST Penalty Recoverable", "267.63"), c("Other Securities", "16,112.43"),
           c("Prepaid Bank Charges", "177.64"), c("Prepaid Expense", "460.03"),
           c("Retention Money, Govt. Dept.", "617.33"), c("TDS/TCS Recoverable", "169.82"),
           c("Total", "27,165.70")],
          [c("Trade Payables"), c("Trade Payables", "2,64,141.34")],
          [c("Other Current Liabilities"), c("Advances from Customers", "3,729.28"),
           c("Expenses Payable", "18,447.61"), c("Statutory Liabilities", "5,784.65"),
           c("Loan Instalments due within 1 year", "14,130.31"), c("Claim Receivable", "10.00")],
          [c("Short Term Borrowing"), c("From Bank", "95,501.86")],
          [c("Short Term Provisions"), c("Provision for Income Tax Less Advance Tax/TDS", "4,376.14")],
        ]
        vals = read_notes(to_rupees(pages))
        self.assertEqual(vals["D_8"], 30278750) # source figures round to 30,278,750 in this fixture
        self.assertEqual(vals["D_9"], 218678660)
        self.assertEqual(vals["D_10"], 84850260)
        self.assertEqual(vals["D_12"], 267870620)
        self.assertEqual(vals["D_13"], 95501860)
        self.assertEqual(vals["D_14"], 42748710)

    def test_no_current_liability_from_noncurrent(self):
        pages = [
          [c("Property, Plant and Equipment"), c("Total", "1,33,77,647.27")],
          [c("Deferred Tax Assets (net)"), c("Total", "2,24,25,296.81")],
          [c("Long-term loans and advances"), c("Total", "12,27,140.50")],
        ]
        self.assertNotIn("D_14", read_notes(to_rupees(pages)))

if __name__ == "__main__": unittest.main()
