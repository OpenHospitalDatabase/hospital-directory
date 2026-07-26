import json
import unittest
from pathlib import Path

import yaml
from openapi_spec_validator import validate


ROOT = Path(__file__).resolve().parents[1]
OPENAPI_PATH = ROOT / "openapi" / "openapi.yaml"
JSON_SCHEMA_PATH = ROOT / "schema" / "json" / "hospital.schema.json"


def parameter_names(operation):
    names = set()
    for parameter in operation.get("parameters", []):
        reference = parameter.get("$ref")
        if reference:
            names.add(reference.rsplit("/", 1)[-1])
        else:
            names.add(parameter["name"])
    return names


class OpenApiContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.spec = yaml.safe_load(OPENAPI_PATH.read_text(encoding="utf-8"))
        cls.json_schema = json.loads(
            JSON_SCHEMA_PATH.read_text(encoding="utf-8")
        )

    def test_openapi_document_is_valid(self):
        validate(self.spec)

    def test_public_endpoints_are_read_only_and_require_service_key(self):
        public_paths = {
            path: value
            for path, value in self.spec["paths"].items()
            if not path.startswith("/admin/")
        }
        self.assertTrue(public_paths)
        for path, path_item in public_paths.items():
            self.assertEqual(
                {method for method in path_item if method in {"get", "post", "patch", "delete"}},
                {"get"},
                path,
            )
            self.assertEqual(
                path_item["get"].get("security"),
                [{"ServiceApiKey": []}],
                path,
            )

    def test_admin_endpoints_require_authentication(self):
        admin_paths = {
            path: value
            for path, value in self.spec["paths"].items()
            if path.startswith("/admin/")
        }
        self.assertTrue(admin_paths)
        for path, path_item in admin_paths.items():
            for method, operation in path_item.items():
                if method not in {"get", "post", "patch", "delete"}:
                    continue
                self.assertEqual(
                    operation.get("security"),
                    [{"AdminApiKey": []}],
                    f"{method.upper()} {path}",
                )

    def test_mutations_require_safety_headers(self):
        create = self.spec["paths"]["/admin/hospitals"]["post"]
        patch = self.spec["paths"]["/admin/hospitals/{hospitalId}"]["patch"]
        delete = self.spec["paths"]["/admin/hospitals/{hospitalId}"]["delete"]

        self.assertEqual(
            parameter_names(create),
            {"IdempotencyKey", "ChangeReason"},
        )
        for operation in (patch, delete):
            names = parameter_names(operation)
            self.assertIn("HospitalId", names)
            self.assertIn("IfMatch", names)
            self.assertIn("ChangeReason", names)
            self.assertIn("412", operation["responses"])
            self.assertIn("428", operation["responses"])

    def test_mutation_schemas_require_pending_provenance(self):
        schemas = self.spec["components"]["schemas"]
        self.assertIn("provenance", schemas["HospitalCreate"]["required"])
        self.assertIn("provenance", schemas["HospitalPatch"]["required"])
        self.assertGreaterEqual(schemas["HospitalPatch"]["minProperties"], 2)
        self.assertEqual(
            schemas["MutationProvenance"]["properties"]["reviewStatus"]["const"],
            "pending",
        )
        self.assertIn(
            "collectedAt",
            schemas["SourceEvidenceWrite"]["required"],
        )

    def test_core_enums_match_exchange_schema(self):
        schemas = self.spec["components"]["schemas"]
        definitions = self.json_schema["$defs"]
        self.assertEqual(
            schemas["Hospital"]["properties"]["status"]["enum"],
            self.json_schema["properties"]["status"]["enum"],
        )
        self.assertEqual(
            schemas["Alias"]["properties"]["type"]["enum"],
            definitions["alias"]["properties"]["type"]["enum"],
        )
        self.assertEqual(
            schemas["Channel"]["properties"]["type"]["enum"],
            definitions["channel"]["properties"]["type"]["enum"],
        )
        self.assertEqual(
            schemas["Provenance"]["properties"]["reviewStatus"]["enum"],
            definitions["provenance"]["properties"]["reviewStatus"]["enum"],
        )


if __name__ == "__main__":
    unittest.main()
