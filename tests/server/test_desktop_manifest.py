"""Exercise the desktop update endpoints in-process, without app startup or real downloads."""
import hashlib
import json
import os
import runpy
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from fastapi import FastAPI
from fastapi.testclient import TestClient


class DesktopManifestTests(unittest.TestCase):
    MANIFEST = "/api/workshop/desktop_manifest"
    INFO = "/api/workshop/desktop_info"

    @classmethod
    def setUpClass(cls):
        # Load the real router in isolation: importing server.main would also load
        # settings, authentication, the database and background jobs.
        services = {
            f"server.{name}": Mock(name=name)
            for name in ("ai_budget", "atlas", "auth", "billing", "chat_service", "database",
                         "model_display", "models", "poe_ninja", "scope_guard", "workshop")
        }
        services["server.models"].User = object
        services["server.auth"].get_optional_user = lambda: None
        services["server.database"].get_db = lambda: None
        services["engine.agent"] = SimpleNamespace(DEFAULT_RUNTIME_SETTINGS={})
        source = Path(__file__).resolve().parents[2] / "server/routers/workshop_routes.py"
        with patch.dict(sys.modules, services):
            router = runpy.run_path(str(source))["router"]
        app = FastAPI()
        app.include_router(router)
        cls.client = cls.enterClassContext(TestClient(app))

    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.dict(sys.modules, {"engine.agent": SimpleNamespace(ROOT=root)}))
        self.enterContext(patch.object(os, "environ", {}))
        self.downloads = root / "downloads"
        self.downloads.mkdir()
        self.setup = self.downloads / "PoE2Lab_Overlay_Setup.exe"
        self.portable = self.downloads / "PoE2Lab_Overlay_Win64.zip"
        self.manifest = self.downloads / "desktop_manifest.json"

    def publish(self, version="3.1.0", **changes):
        payload = self.setup.read_bytes()
        data = {
            "core_version": version,
            "hotfix_version": version,
            "min_core_for_hotfix": version,
            "setup_url": f"/downloads/{self.setup.name}",
            "setup_sha256": hashlib.sha256(payload).hexdigest(),
            "setup_size_bytes": len(payload),
            **changes,
        }
        staged = self.manifest.with_suffix(".new")
        staged.write_text(json.dumps(data), encoding="utf-8-sig")
        staged.replace(self.manifest)
        return data

    def assert_idle(self, etag=None):
        headers = {"If-None-Match": etag} if etag else {}
        response = self.client.get(self.MANIFEST, headers=headers)
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertIs(data["available"], False)
        # Old clients compare the version strings without checking `available`.
        for field in ("core_version", "hotfix_version", "setup_url", "core_exe_url",
                      "core_zip_url", "hotfix_url", "setup_sha256"):
            self.assertEqual(data[field], "", field)
        return response.headers["etag"]

    def test_no_package_or_unversioned_manual_downloads(self):
        self.assert_idle()
        info = self.client.get(self.INFO).json()
        self.assertFalse(info["available"])
        self.assertFalse(info["version"] or info["setup_url"] or info["zip_url"] or info["download_url"])
        self.portable.write_bytes(b"portable")
        self.assert_idle()
        info = self.client.get(self.INFO).json()
        self.assertTrue(info["zip_available"])
        self.assertFalse(info["setup_url"] or info["version"])
        self.setup.write_bytes(b"unknown version")
        self.assert_idle()
        info = self.client.get(self.INFO).json()
        self.assertTrue(info["setup_available"])
        self.assertFalse(info["version"])
        self.assertEqual(info["sha256_short"], hashlib.sha256(self.setup.read_bytes()).hexdigest()[:16].upper())

    def test_corrupt_incomplete_and_disabled_releases_are_not_updates(self):
        self.setup.write_bytes(b"fixture")
        self.manifest.write_text("{", encoding="utf-8")
        self.assert_idle()
        for changes in ({"core_version": ""}, {"setup_sha256": ""}, {"setup_sha256": "bad"},
                        {"setup_sha256": "f" * 64}, {"setup_size_bytes": 0}, {"setup_size_bytes": 8},
                        {"setup_url": "/downloads/missing.exe"}, {"available": False}):
            with self.subTest(changes=changes):
                self.publish(**changes)
                self.assert_idle()
                self.assertEqual(self.client.get(self.INFO).json()["version"], "")

    def test_release_transition_invalidates_etag_and_checks_same_size_replacement(self):
        self.setup.write_bytes(b"old")
        old = self.publish("3.0.6")
        response = self.client.get(self.MANIFEST)
        self.assertEqual(response.json(), old)
        self.assertEqual(self.client.get(self.INFO).json()["version"], "3.0.6")
        headers = {"If-None-Match": response.headers["etag"]}
        unchanged = self.client.get(self.MANIFEST, headers=headers)
        self.assertEqual((unchanged.status_code, unchanged.content), (304, b""))

        staged = self.setup.with_suffix(".new")
        staged.write_bytes(b"new")
        staged.replace(self.setup)
        idle_tag = self.assert_idle(headers["If-None-Match"])
        current = self.publish()
        response = self.client.get(self.MANIFEST, headers={"If-None-Match": idle_tag})
        self.assertEqual(response.json(), current)
        self.assertNotEqual(response.headers["etag"], headers["If-None-Match"])
        self.assertEqual(self.client.get(self.INFO).json()["version"], "3.1.0")
        self.setup.rename(self.downloads / "removed.exe")
        self.assert_idle(response.headers["etag"])

    def test_legacy_exe_fields_are_not_shadowed_by_empty_setup_keys(self):
        self.setup.write_bytes(b"legacy")
        self.publish("2.0.0", setup_url="", setup_sha256="", setup_size_bytes=0,
                     core_exe_url=f"/downloads/{self.setup.name}",
                     core_exe_sha256=hashlib.sha256(self.setup.read_bytes()).hexdigest())
        result = self.client.get(self.MANIFEST).json()
        self.assertEqual(result["core_version"], "2.0.0")
        self.assertEqual(result["core_exe_url"], f"/downloads/{self.setup.name}")
        for key in ("setup_url", "setup_sha256", "setup_size_bytes"):
            self.assertNotIn(key, result)

    def test_mirror_override_changes_only_the_served_manifest(self):
        self.setup.write_bytes(b"release")
        original = self.publish()
        baseline = self.client.get(self.MANIFEST)
        with patch.object(os, "environ", {"DESKTOP_MIRROR_BASE_URL": "https://mirror.invalid/"}):
            mirrored = self.client.get(self.MANIFEST, headers={"If-None-Match": baseline.headers["etag"]})
            self.assertEqual(mirrored.json()["mirror_base_url"], "https://mirror.invalid")
            self.assertNotEqual(baseline.headers["etag"], mirrored.headers["etag"])
        self.assertEqual(self.client.get(self.MANIFEST).json(), original)
