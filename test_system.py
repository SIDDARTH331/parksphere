"""Regression tests: temporary databases only; no camera, GPIO or network."""
import os
import secrets
import tempfile
import unittest
from unittest.mock import patch
import re
from pathlib import Path
from datetime import datetime, timedelta

# Force isolated paths before importing the Flask app.
TEMP = tempfile.TemporaryDirectory()
os.environ.update(DATABASE_PATH=str(Path(TEMP.name)/"test.db"),
                  QR_FOLDER=str(Path(TEMP.name)/"qr"), SIMULATION_MODE="true",
                  HARDWARE_API_KEY=secrets.token_hex(32), SECRET_KEY=secrets.token_hex(32))
import app as web
import config
import database
import models
from raspberry_pi.rpi_full_system import SensorFilter
from werkzeug.security import generate_password_hash

config.BACKUP_FOLDER=Path(TEMP.name)/"backups"
PASSWORD="Example-test-password-24"
KEY={"X-Hardware-Key":config.HARDWARE_API_KEY}


class ParkSphereTests(unittest.TestCase):
    def setUp(self):
        config.SIMULATION_MODE=True
        config.SENSOR_SOURCE="SIMULATION"
        self.client=web.app.test_client()
        self.admin=web.app.test_client()
        self.other=web.app.test_client()
        self.hw=web.app.test_client()
        name=secrets.token_hex(6)
        self.user=models.create_user("Test User", name+"@example.invalid","9876543210",PASSWORD)
        another=models.create_user("Other User", "other"+name+"@example.invalid","9876543211",PASSWORD)
        with database.transaction() as conn:
            admin_id=conn.execute("INSERT INTO users(username,email,phone,password,role) VALUES(?,?,?,?, 'Admin')",("Test Admin","admin"+name+"@example.invalid","9876543212",generate_password_hash(PASSWORD))).lastrowid
            conn.execute("INSERT INTO account_security(user_id) VALUES(?)",(admin_id,))
        for client,email,role in [(self.client,self.user["email"],"User"),(self.other,another["email"],"User"),(self.admin,"admin"+name+"@example.invalid","Admin")]:
            self.assertEqual(client.post("/api/login",json={"email":email,"password":PASSWORD,"role":role}).status_code,200)
        self.readings()
        # clear any previous test bookings; separate admin and user sessions remain active.
        r=self.admin.post("/api/admin/clear-test-data",json={"confirmation":"CLEAR TEST DATA"})
        self.assertEqual(r.status_code,200,r.get_json())
        self.readings()

    def readings(self, a1=20):
        data={slot:{"distance_cm":a1 if slot=="A1" else 20,
                    "status":"Available"} for slot in config.MONITORED_SLOTS}
        if a1 is None: data["A1"]={"distance_cm":None,"status":"Unknown"}
        elif a1<=5: data["A1"]["status"]="Occupied"
        r=self.hw.post("/api/sensors/update",headers=KEY,json={"source":config.SENSOR_SOURCE,"slots":data,"camera_online":True})
        self.assertEqual(r.status_code,200,r.get_json())
        self.assertTrue(r.get_json()["success"])

    def book(self):
        slot=models.get_slot_by_number("A1")
        r=self.client.post("/api/book-slot",json={"slot_id":slot["slot_id"],"vehicle_number":"TEST1234","duration_hours":1})
        self.assertEqual(r.status_code,200,r.get_json())
        return r.get_json()["booking_id"]

    def scan(self,bid,kind):
        token=models.get_booking_pass(bid,kind)["qr_token"]
        return self.hw.post("/api/rpi/camera-scan",headers=KEY,json={"qr_data":f"SMART-PARK:TYPE={kind}:ID={bid}:TOKEN={token}"})

    def test_live_counts_and_timeout(self):
        self.assertEqual(len(models.get_available_slots()),4)
        self.readings(4)
        self.assertEqual(models.get_slot_by_number("A1")["status"],"Occupied")
        self.readings(None)
        self.assertEqual(models.get_slot_by_number("A1")["status"],"Unknown")
        self.readings()
        with database.transaction() as conn:
            conn.execute("UPDATE slot_sensor_state SET last_update='2000-01-01 00:00:00'")
        self.assertEqual(len(models.get_available_slots()),0)

    def test_wallet_download_cancel_and_privacy(self):
        bid=self.book()
        self.assertEqual(models.get_user(self.user["id"])["wallet_balance"],470)
        self.assertEqual(models.get_dashboard_stats()["total_revenue"],30)
        self.assertEqual(models.get_slot_by_number("A1")["status"],"Reserved")
        r=self.client.get(f"/api/qr/download/{bid}/ENTRY")
        self.assertEqual(r.status_code,200)
        self.assertTrue(r.data.startswith(b"\x89PNG"))
        self.assertEqual(self.other.get(f"/api/qr/download/{bid}/ENTRY").status_code,403)
        self.assertEqual(self.other.post(f"/api/bookings/{bid}/cancel",json={}).status_code,409)
        self.assertEqual(self.client.post(f"/api/bookings/{bid}/cancel",json={}).status_code,200)
        self.assertEqual(models.get_user(self.user["id"])["wallet_balance"],500)
        self.assertEqual(models.get_dashboard_stats()["total_revenue"],0)
        self.assertEqual(models.get_slot_by_number("A1")["status"],"Available")
        self.assertEqual(self.scan(bid,"ENTRY").status_code,409)

    def lifecycle(self, physical=False):
        if physical:
            config.SIMULATION_MODE=False
            config.SENSOR_SOURCE="RASPBERRY_PI"
            self.readings()
        bid=self.book()
        self.readings(4)
        self.assertEqual(self.scan(bid,"ENTRY").status_code,409)
        self.readings()
        result=self.scan(bid,"ENTRY")
        self.assertEqual(result.status_code,200,result.get_json())
        self.assertEqual(result.get_json()["test_mode"],not physical)
        self.assertEqual(self.scan(bid,"ENTRY").status_code,409)
        if physical:
            r=self.hw.post("/api/rpi/gate-result",headers=KEY,json={"cycle_id":result.get_json()["cycle_id"],"completed":True})
            self.assertEqual(r.status_code,200,r.get_json())
        self.readings(4)
        self.assertTrue(models.get_booking_lifecycle(bid)["parked_at"])
        self.readings()
        self.assertTrue(models.get_booking_lifecycle(bid)["vacated_at"])
        r=self.client.post("/api/gate/exit-payment",json={"booking_id":bid})
        self.assertEqual(r.status_code,200,r.get_json())
        r=self.scan(bid,"EXIT")
        self.assertEqual(r.status_code,200,r.get_json())
        if physical:
            self.assertEqual(models.get_booking(bid)["booking_status"],"Active")
            self.assertEqual(self.admin.post("/api/admin/clear-test-data",json={"confirmation":"CLEAR TEST DATA"}).status_code,409)
            r=self.hw.post("/api/rpi/gate-result",headers=KEY,json={"cycle_id":r.get_json()["cycle_id"],"completed":True})
            self.assertEqual(r.status_code,200,r.get_json())
        self.assertEqual(models.get_booking(bid)["booking_status"],"Completed")
        self.assertEqual(models.get_slot_by_number("A1")["status"],"Available")
        self.assertEqual(self.scan(bid,"EXIT").status_code,409)

    def test_simulated_lifecycle(self):
        self.lifecycle()

    def test_physical_api_lifecycle_without_gpio(self):
        self.lifecycle(physical=True)
        self.readings(4)
        self.assertEqual(self.admin.post("/api/admin/clear-test-data",json={"confirmation":"CLEAR TEST DATA"}).status_code,409)
        self.readings()
        self.assertEqual(self.admin.post("/api/admin/clear-test-data",json={"confirmation":"CLEAR TEST DATA"}).status_code,200)

    def test_failed_physical_gate_and_wrong_source(self):
        config.SIMULATION_MODE=False
        config.SENSOR_SOURCE="RASPBERRY_PI"
        self.readings()
        bid=self.book()
        result=self.scan(bid,"ENTRY")
        self.assertEqual(result.status_code,200)
        cycle=result.get_json()["cycle_id"]
        self.assertEqual(self.client.post("/api/rpi/gate-result",json={"cycle_id":cycle,"completed":True}).status_code,403)
        ack=self.hw.post("/api/rpi/gate-result",headers=KEY,json={"cycle_id":cycle,"completed":False})
        self.assertEqual(ack.status_code,200)
        self.assertEqual(self.scan(bid,"ENTRY").status_code,409)
        self.assertEqual(models.get_slot_by_number("A1")["status"],"Reserved")
        # The booking cannot silently become cancelled or reusable after uncertain movement.
        self.assertEqual(self.client.post(f"/api/bookings/{bid}/cancel",json={}).status_code,409)

    def test_auth_and_pages(self):
        self.assertEqual(web.app.test_client().get("/api/slots").status_code,401)
        self.assertEqual(self.client.get("/reports").status_code,403)
        self.assertEqual(self.client.get("/api/admin/scanner-status").status_code,403)
        self.assertTrue(self.admin.get("/api/admin/scanner-status").get_json()["camera_online"])
        self.assertEqual(self.client.post("/api/sensors/update",json={}).status_code,403)
        self.assertEqual(self.hw.post("/api/sensors/update",headers=KEY,json={"source":"RASPBERRY_PI","slots":{}}).status_code,409)
        for path in ("/home","/dashboard","/parking","/slotbooking","/history","/settings","/customer-care","/find-parking","/qr","/payment","/exit"):
            self.assertEqual(self.client.get(path).status_code,200,path)
        for path in ("/home","/dashboard","/reports","/scan","/settings"):
            self.assertEqual(self.admin.get(path).status_code,200,path)

    def test_live_snapshot_and_local_health(self):
        result=self.client.get("/api/slots").get_json()
        self.assertEqual(result["mode"],"SIMULATION")
        self.assertTrue(result["controller_online"])
        self.assertEqual(result["fresh_sensors"],4)
        self.assertTrue(all(s["sensor_fresh"] for s in result["slots"]))
        self.assertEqual(self.client.get("/api/dashboard-stats").get_json()["wallet_balance"],500)
        self.assertEqual(self.admin.get("/api/dashboard-stats").status_code,200)
        self.assertNotIn("total_revenue",self.client.get("/api/dashboard-stats").get_json())
        health=self.hw.get("/healthz").get_json()
        self.assertTrue(health["controller_online"])
        self.assertNotIn("slots",health)
        self.assertEqual(self.hw.get("/healthz",environ_overrides={"REMOTE_ADDR":"192.168.1.40"}).status_code,403)
        self.readings(None)
        result=self.client.get("/api/slots").get_json()
        slot=next(s for s in result["slots"] if s["slot_number"]=="A1")
        self.assertFalse(slot["sensor_fresh"])
        self.assertIsNone(slot["distance_cm"])
        self.assertEqual(slot["status"],"Unknown")
        self.assertEqual(result["fresh_sensors"],3)
        config.SIMULATION_MODE=False
        config.SENSOR_SOURCE="RASPBERRY_PI"
        self.readings()
        self.assertEqual(self.client.get("/api/slots").get_json()["mode"],"HARDWARE")

    def test_camera_url(self):
        from configure_camera import normalize_camera_url
        self.assertEqual(normalize_camera_url("http://192.168.1.20:8080"),"http://192.168.1.20:8080/video")
        self.assertEqual(normalize_camera_url("https://camera.local/video"),"https://camera.local/video")
        for invalid in ("0","file:///dev/video0","http://","http://camera.local/path with spaces"):
            with self.assertRaises(ValueError):
                normalize_camera_url(invalid)

    def test_public_registration_and_logout(self):
        anonymous=web.app.test_client()
        for path in ("/","/register","/login","/forgot-password"):
            self.assertEqual(anonymous.get(path).status_code,200,path)
        email=secrets.token_hex(6)+"@example.invalid"
        registration={"username":"New driver","email":email,
                      "phone":"9876543210","password":PASSWORD,"role":"Admin"}
        self.assertEqual(anonymous.post("/api/register",json=registration).status_code,200)
        self.assertEqual(anonymous.post("/api/register",json=registration).status_code,409)
        self.assertEqual(anonymous.post("/api/login",json={"email":email,"password":PASSWORD,"role":"Admin"}).status_code,401)
        login=anonymous.post("/api/login",json={"email":email,"password":PASSWORD,"role":"User"})
        self.assertEqual(login.status_code,200)
        self.assertEqual(anonymous.get("/api/dashboard-stats").get_json()["wallet_balance"],500)
        self.assertEqual(anonymous.post("/api/logout",json={}).status_code,200)
        self.assertEqual(anonymous.get("/api/slots").status_code,401)

    def test_site_requests_and_support(self):
        proposal={"request_type":"LAND_LEASE","consent":True,
                  "property_name":"Test parcel","owner_name":"Demo Owner",
                  "contact_number":"9876543210","address":"Demonstration address",
                  "city":"Bengaluru","state":"Karnataka","pincode":"560001",
                  "latitude":12.97,"longitude":77.59,"lease_years":1,
                  "land_area_sqft":1000,"proposed_annual_rent":12000}
        r=self.client.post("/api/site-requests",json=proposal)
        self.assertEqual(r.status_code,200,r.get_json())
        rid=r.get_json()["request_id"]
        self.assertEqual(self.client.get("/my-requests").status_code,200)
        self.assertEqual(self.other.get("/admin/requests").status_code,403)
        self.assertEqual(self.other.post(f"/api/admin/site-requests/{rid}/review",json={"status":"APPROVED"}).status_code,403)
        self.assertNotIn(b"Test parcel",self.other.get("/my-requests").data)
        self.assertEqual(self.admin.post(f"/api/admin/site-requests/{rid}/review",json={"status":"APPROVED"}).status_code,200)
        own_rows=models.get_site_requests(self.user["id"])
        self.assertEqual(next(r["status"] for r in own_rows if r["request_id"]==rid),"APPROVED")
        self.assertNotIn(rid,[r["request_id"] for r in models.get_approved_stations()])
        self.assertEqual(self.client.get("/find-parking").status_code,200)
        self.assertIn("Applications: 1",self.client.post("/api/chat",json={"message":"My lease requests"}).get_json()["reply"])
        self.assertNotIn("revenue",self.client.post("/api/chat",json={"message":"Revenue"}).get_json()["reply"].lower())
        self.assertIn("demo revenue",self.admin.post("/api/chat",json={"message":"Revenue"}).get_json()["reply"].lower())

    def test_email_password_recovery_mocked(self):
        anonymous=web.app.test_client()
        with patch.dict(os.environ,{"SMTP_HOST":"","SMTP_FROM":""}):
            self.assertEqual(anonymous.post("/api/reset-request",json={"email":self.user["email"]}).status_code,503)
        with patch.dict(os.environ,{"SMTP_HOST":"smtp.example.invalid","SMTP_FROM":"parking@example.invalid","SMTP_USER":""}), patch("smtplib.SMTP") as smtp:
            self.assertEqual(anonymous.post("/api/reset-request",json={"email":self.user["email"]}).status_code,200)
            msg=smtp.return_value.__enter__.return_value.send_message.call_args.args[0]
            code=re.search(r"\b[0-9]{6}\b",msg.get_content()).group()
        new_password="New-test-password-456"
        reply=anonymous.post("/api/reset-password",json={"email":self.user["email"],"code":code,"password":new_password})
        self.assertEqual(reply.status_code,200,reply.get_json())
        self.assertEqual(self.client.get("/api/slots").status_code,401)
        self.assertEqual(anonymous.post("/api/reset-password",json={"email":self.user["email"],"code":code,"password":new_password}).status_code,400)
        self.assertEqual(anonymous.post("/api/login",json={"email":self.user["email"],"password":new_password}).status_code,200)

    def test_filter(self):
        sensor=SensorFilter()
        for _ in range(2):
            self.assertEqual(sensor.update({"A1":4})["A1"]["status"],"Unknown")
        self.assertEqual(sensor.update({"A1":4})["A1"]["status"],"Occupied")
        self.assertEqual(sensor.update({"A1":None})["A1"]["status"],"Unknown")
        for _ in range(2):
            self.assertEqual(sensor.update({"A1":20})["A1"]["status"],"Unknown")
        self.assertEqual(sensor.update({"A1":20})["A1"]["status"],"Available")


if __name__=="__main__":
    try:
        program = unittest.main(exit=False)
        raise SystemExit(0 if program.result.wasSuccessful() else 1)
    finally:
        TEMP.cleanup()
