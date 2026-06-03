import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from app.main import app
from app.storage import store


FIXTURE = Path(__file__).resolve().parent.parent / "data" / "examples" / "cfdi_aerolinea_ejemplo.xml"


class ApiTest(unittest.TestCase):
    def setUp(self):
        store.clear()
        self.client = TestClient(app)

    def test_upload_xml_and_export_csv(self):
        response = self.client.post(
            "/api/upload",
            files={"files": ("cfdi.xml", FIXTURE.read_bytes(), "application/xml")},
        )

        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["imported"], 1)
        self.assertEqual(body["failed"], 0)

        list_response = self.client.get("/api/documents")
        self.assertEqual(list_response.status_code, 200)
        self.assertEqual(len(list_response.json()["documents"]), 1)

        csv_response = self.client.get("/api/export.csv")
        self.assertEqual(csv_response.status_code, 200)
        self.assertIn("890F036A-CE9B-596F-A073-B4C48E3B01E6", csv_response.text)


if __name__ == "__main__":
    unittest.main()

