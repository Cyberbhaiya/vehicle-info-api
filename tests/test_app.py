import unittest
from types import SimpleNamespace
from unittest.mock import patch

import app


class VehicleRecordValidationTests(unittest.TestCase):
    def test_record_must_match_requested_registration(self):
        fields = {
            "Registration Number": "DL 8C X 1234",
            "Model Name": "Example Model",
        }
        self.assertTrue(app.is_verified_vehicle_record(fields, "DL8CX1234"))
        self.assertFalse(app.is_verified_vehicle_record(fields, "MH12AB1234"))

    def test_record_requires_registration_and_another_vehicle_field(self):
        self.assertFalse(app.is_verified_vehicle_record(
            {"Owner Name": "Someone"}, "DL8CX1234"
        ))
        self.assertFalse(app.is_verified_vehicle_record(
            {"Registration Number": "DL8CX1234"}, "DL8CX1234"
        ))

    @patch("app.requests.get")
    def test_generic_help_page_is_not_reported_as_vehicle_record(self, mock_get):
        mock_get.return_value = SimpleNamespace(
            status_code=200,
            text=(
                "<html><body>"
                "<div><span>Owner Name</span><p>First owner or later, and the financier</p></div>"
                "<div><span>RTO Code</span><p>The RTO that registered it</p></div>"
                "<div><span>Status</span><p>What it means</p></div>"
                "</body></html>"
            ),
        )
        fields, source = app.fetch_vahanx("DL8CX1234")
        self.assertIsNone(fields)
        self.assertIn("no verified vehicle record", source)

    def test_invalid_rc_is_rejected_by_api_pipeline(self):
        result = app.get_vehicle_details("abc")
        self.assertEqual(result["status"], "Failed")
        self.assertEqual(result["message"], "Invalid RC number.")


if __name__ == "__main__":
    unittest.main()
