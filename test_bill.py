import unittest
from bill import calculate_bill, div_round_half_up


class TestHotelBilling(unittest.TestCase):
    def test_round_half_up_exact_half(self):
        # 25005 / 2 = 12502.5 -> must round UP to 12503
        self.assertEqual(div_round_half_up(25005, 2), 12503)
        # 150 / 100 = 1.5 -> must round UP to 2
        self.assertEqual(div_round_half_up(150, 100), 2)

    def test_gst_threshold_at_7500_rupees(self):
        row_5pct = {
            "booking_id": "T1",
            "property": " blr1 ",
            "guest": "Test",
            "check_in": "2026-12-01",
            "check_out": "2026-12-02",
            "rate_paise": "750000",  # Exactly Rs 7,500
            "discount_pct": "0",
            "extras_paise": "",
        }
        bill, reason, _ = calculate_bill(row_5pct, set())
        self.assertIsNone(reason)
        self.assertEqual(bill["property"], "BLR1")
        self.assertEqual(bill["room_gst_pct"], 5)

        row_18pct = dict(row_5pct, booking_id="T2", rate_paise="750001")  # Rs 7,500.01
        bill2, reason2, _ = calculate_bill(row_18pct, set())
        self.assertIsNone(reason2)
        self.assertEqual(bill2["room_gst_pct"], 18)

    def test_duplicate_booking_id_rejected(self):
        seen = set()
        row = {
            "booking_id": "DUP1",
            "property": "BLR1",
            "guest": "Guest One",
            "check_in": "2026-12-01",
            "check_out": "2026-12-03",
            "rate_paise": "500000",
            "discount_pct": "",
            "extras_paise": "",
        }
        bill1, reason1, _ = calculate_bill(row, seen)
        self.assertIsNotNone(bill1)
        self.assertIsNone(reason1)

        bill2, reason2, _ = calculate_bill(row, seen)
        self.assertIsNone(bill2)
        self.assertEqual(reason2, "duplicate booking_id")

    def test_invalid_calendar_date_rejected(self):
        row = {
            "booking_id": "BADDATE",
            "property": "BLR1",
            "guest": "Guest",
            "check_in": "2026-02-30",
            "check_out": "2026-03-02",
            "rate_paise": "500000",
            "discount_pct": "0",
            "extras_paise": "0",
        }
        bill, reason, _ = calculate_bill(row, set())
        self.assertIsNone(bill)
        self.assertIn("date", reason.lower())

    def test_checkout_not_after_checkin_rejected(self):
        row = {
            "booking_id": "SAMEDAY",
            "property": "BLR1",
            "guest": "Guest",
            "check_in": "2026-12-05",
            "check_out": "2026-12-05",
            "rate_paise": "500000",
            "discount_pct": "0",
            "extras_paise": "0",
        }
        bill, reason, _ = calculate_bill(row, set())
        self.assertIsNone(bill)
        self.assertIn("after check_in", reason)

    def test_discount_above_100_rejected(self):
        row = {
            "booking_id": "BADDISC",
            "property": "BLR1",
            "guest": "Guest",
            "check_in": "2026-12-01",
            "check_out": "2026-12-02",
            "rate_paise": "500000",
            "discount_pct": "105",
            "extras_paise": "0",
        }
        bill, reason, _ = calculate_bill(row, set())
        self.assertIsNone(bill)
        self.assertIn("above 100", reason)

    def test_negative_round_off(self):
        # 1 night, rate 100020 paise -> 5% GST = 5001 -> unrounded = 105021
        # Rounded to nearest 100 paise -> 105000 -> round_off = -21
        row = {
            "booking_id": "NEG_RO",
            "property": "BLR1",
            "guest": "Guest",
            "check_in": "2026-12-01",
            "check_out": "2026-12-02",
            "rate_paise": "100020",
            "discount_pct": "0",
            "extras_paise": "0",
        }
        bill, reason, _ = calculate_bill(row, set())
        self.assertIsNone(reason)
        self.assertEqual(bill["round_off_paise"], -21)
        self.assertEqual(bill["total_paise"], 105000)


if __name__ == "__main__":
    unittest.main()