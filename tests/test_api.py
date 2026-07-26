import unittest

from ohdb_hospital_directory.api.main import (
    create_app,
    hash_service_api_key,
)
from ohdb_hospital_directory.api.repository import etag_for, parse_etag


class ApiImplementationTests(unittest.TestCase):
    def test_routes_cover_public_reads_and_admin_crud(self) -> None:
        app = create_app(
            database_url="postgresql://example.invalid/ohdb",
            admin_api_key="development-only",
            api_key_pepper="test-pepper",
        )
        operations = {
            (method, route.path)
            for route in app.routes
            for method in getattr(route, "methods", set())
        }
        self.assertIn(("GET", "/v1/hospitals"), operations)
        self.assertIn(("GET", "/v1/hospitals/{hospital_id}"), operations)
        self.assertIn(("GET", "/v1/admin/hospitals"), operations)
        self.assertIn(("POST", "/v1/admin/hospitals"), operations)
        self.assertIn(("PATCH", "/v1/admin/hospitals/{hospital_id}"), operations)
        self.assertIn(("DELETE", "/v1/admin/hospitals/{hospital_id}"), operations)
        self.assertIn(("GET", "/v1/admin/api-keys"), operations)
        self.assertIn(("POST", "/v1/admin/api-keys"), operations)
        self.assertIn(("DELETE", "/v1/admin/api-keys/{key_id}"), operations)

    def test_etag_round_trip_and_hospital_binding(self) -> None:
        hospital_id = "54fc797a-f519-5d32-99b4-6378ff70d168"
        value = etag_for(hospital_id, 7)
        self.assertEqual(parse_etag(value, hospital_id), 7)
        with self.assertRaises(ValueError):
            parse_etag(value, "7a6174de-b81a-58ac-bab4-19b3b04cb0e0")

    def test_service_api_key_hash_is_peppered(self) -> None:
        first = hash_service_api_key("ohdb_sk_example", "pepper-one")
        second = hash_service_api_key("ohdb_sk_example", "pepper-two")
        self.assertEqual(len(first), 64)
        self.assertNotEqual(first, second)


if __name__ == "__main__":
    unittest.main()
