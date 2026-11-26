# ============================================================
# Smart Parking Management System - Comprehensive Test Suite
# ============================================================

import os
import unittest
from app import app
import models
import database

class SmartParkingTestCase(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        app.config["TESTING"] = True
        cls.client = app.test_client()

    def test_01_database_and_slots(self):
        """Test database connection and slot availability"""
        slots = models.get_all_slots()
        self.assertGreater(len(slots), 0, "Slots should be populated")
        avail = models.get_available_slots()
        self.assertIsInstance(avail, list)
        print(f"✓ Slot check passed: {len(slots)} total slots, {len(avail)} available.")

    def test_02_user_auth(self):
        """Test authentication for default admin user"""
        user = models.login_user("admin@gmail.com", "admin123")
        self.assertIsNotNone(user, "Default admin should log in successfully")
        self.assertEqual(user["email"], "admin@gmail.com")
        print(f"✓ User auth passed: Logged in as {user['username']}")

    def test_03_booking_and_payment_flow(self):
        """Test end-to-end booking, payment, and QR pass generation"""
        avail = models.get_available_slots()
        self.assertGreater(len(avail), 0, "Need available slot for booking")
        slot = avail[0]

        # 1. Create booking
        booking_id = models.create_booking(
            user_id=1,
            slot_id=slot["slot_id"],
            vehicle_number="TEST9999",
            amount=60.0
        )
        self.assertIsNotNone(booking_id)

        # 2. Check slot status updated to Reserved
        updated_slot = models.get_slot_by_id(slot["slot_id"])
        self.assertEqual(updated_slot["status"], "Reserved")

        # 3. Make payment
        pay_id = models.make_payment(booking_id, 60.0, "UPI", "Success")
        self.assertIsNotNone(pay_id)

        # 4. Generate QR pass
        qr_dir = os.path.join(app.root_path, "static", "qr_codes")
        qr_info = models.generate_qr(booking_id, qr_dir)
        self.assertIsNotNone(qr_info)
        self.assertIn("qr_path", qr_info)

        # 5. Simulate Vehicle Entry at barrier gate
        entry_res = models.vehicle_entry(booking_id)
        self.assertTrue(entry_res)
        slot_after_entry = models.get_slot_by_id(slot["slot_id"])
        self.assertEqual(slot_after_entry["status"], "Occupied")

        # 6. Simulate Vehicle Exit at barrier gate
        exit_res = models.vehicle_exit(booking_id)
        self.assertTrue(exit_res)
        slot_after_exit = models.get_slot_by_id(slot["slot_id"])
        self.assertEqual(slot_after_exit["status"], "Available")
        print("✓ End-to-end booking -> payment -> QR -> gate entry -> exit passed.")

    def test_04_ai_customer_care(self):
        """Test AI Customer Care API with questions"""
        res = self.client.post("/api/chat", json={"message": "What is the parking charge per hour?"})
        data = res.get_json()
        self.assertEqual(res.status_code, 200)
        self.assertIn("₹", data["reply"])

        res2 = self.client.post("/api/chat", json={"message": "Are any slots available right now?"})
        data2 = res2.get_json()
        self.assertEqual(res2.status_code, 200)
        self.assertIn("available", data2["reply"].lower())
        print("✓ AI Customer Care conversational engine verified.")

    def test_05_web_routes(self):
        """Test rendering of all major HTML pages"""
        routes = ["/", "/login", "/home", "/dashboard", "/slotbooking", "/parking", "/payment", "/qr", "/history", "/reports", "/customer-care", "/settings", "/logout"]
        for r in routes:
            res = self.client.get(r)
            self.assertEqual(res.status_code, 200, f"Route {r} failed with status {res.status_code}")
        print(f"✓ All {len(routes)} web routes returned HTTP 200 OK.")

if __name__ == "__main__":
    unittest.main()
