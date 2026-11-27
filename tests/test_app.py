import os
import shutil
import tempfile
import unittest


class RainWiseApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp_dir = tempfile.mkdtemp(prefix="rainwise-tests-")
        os.environ["RAINWISE_DATABASE"] = os.path.join(cls.temp_dir, "test.db")
        os.environ["SENSOR_API_TOKEN"] = "test-device-token"
        os.environ.pop("WEATHER_API_URL", None)
        os.environ.pop("WEATHER_API_KEY", None)
        from app import app

        cls.app = app
        cls.app.config.update(TESTING=True, SECRET_KEY="test-secret")

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.temp_dir, ignore_errors=True)
        os.environ.pop("RAINWISE_DATABASE", None)
        os.environ.pop("SENSOR_API_TOKEN", None)

    def setUp(self):
        with self.app.app_context():
            from app import get_db

            db = get_db()
            for table in ("buildings", "sensor_readings", "contact_messages", "users"):
                db.execute(f"DELETE FROM {table}")
            db.commit()
        self.client = self.app.test_client()

    def test_calculator_uses_litres_and_rejects_invalid_coefficients(self):
        response = self.client.post("/api/calculator", json={
            "roof_area": 100,
            "rainfall": 500,
            "coefficient": 0.8,
            "tank_capacity": 10000,
        })
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json["result"]["harvestable_liters"], 40000)
        self.assertEqual(response.json["result"]["stored_liters"], 10000)
        self.assertEqual(response.json["result"]["overflow_liters"], 30000)
        self.assertEqual(response.json["result"]["recharge_liters"], 30000)

        invalid = self.client.post("/api/calculator", json={
            "roof_area": 100,
            "rainfall": 500,
            "coefficient": 1.2,
            "tank_capacity": 10000,
        })
        self.assertEqual(invalid.status_code, 400)

    def test_registration_login_and_profile_update(self):
        created = self.client.post("/api/auth/register", json={
            "name": "Avery Green",
            "email": "avery@example.com",
            "password": "rainwise-password",
        })
        self.assertEqual(created.status_code, 201)
        self.assertEqual(created.json["user"]["name"], "Avery Green")
        duplicate = self.client.post("/api/auth/register", json={
            "name": "Avery Green",
            "email": "avery@example.com",
            "password": "rainwise-password",
        })
        self.assertEqual(duplicate.status_code, 409)

        self.client.post("/api/auth/logout")
        wrong_password = self.client.post("/api/auth/login", json={
            "email": "avery@example.com",
            "password": "incorrect-password",
        })
        self.assertEqual(wrong_password.status_code, 401)
        signed_in = self.client.post("/api/auth/login", json={
            "email": "avery@example.com",
            "password": "rainwise-password",
        })
        self.assertEqual(signed_in.status_code, 200)

        profile = self.client.patch("/api/auth/profile", json={"name": "Avery R."})
        self.assertEqual(profile.status_code, 200)
        self.assertEqual(profile.json["user"]["name"], "Avery R.")

    def test_sensor_demo_switches_to_hardware_and_dashboard_updates(self):
        self.assertEqual(self.client.get("/api/sensor/latest").json["mode"], "demo")
        denied = self.client.post("/api/sensor/readings", json={
            "level_cm": 80, "tank_height_cm": 180, "tank_capacity_liters": 1000,
        })
        self.assertEqual(denied.status_code, 401)

        posted = self.client.post("/api/sensor/readings", headers={
            "X-Device-Token": "test-device-token",
        }, json={
            "level_cm": 90,
            "tank_height_cm": 180,
            "tank_capacity_liters": 1000,
            "device_id": "test-tank",
        })
        self.assertEqual(posted.status_code, 201)
        latest = self.client.get("/api/sensor/latest")
        self.assertEqual(latest.json["mode"], "hardware")
        self.assertEqual(latest.json["reading"]["level_cm"], 90)

        building = self.client.post("/api/buildings", json={
            "name": "Test School",
            "building_type": "School",
            "roof_area": 100,
            "annual_rainfall": 600,
            "coefficient": 0.9,
        })
        self.assertEqual(building.status_code, 201)
        self.assertEqual(building.json["building"]["contribution_liters"], 54000)
        dashboard = self.client.get("/api/dashboard").json
        self.assertEqual(dashboard["registered_buildings"], 4)
        self.assertEqual(dashboard["monitored_tanks"], 19)
        self.assertEqual(dashboard["estimated_collected_liters"], 462300)
        self.assertTrue(self.client.get("/api/weather").json["mode"] == "demo")


if __name__ == "__main__":
    unittest.main()
