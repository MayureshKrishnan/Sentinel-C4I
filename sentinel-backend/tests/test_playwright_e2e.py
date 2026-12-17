"""
Headless Chromium Playwright E2E Verification for Sentinel V3.6
Tests real browser workflow: Login (JWT) -> Dashboard DOM -> Mobile Responder View.
In CI (.github/workflows/ci.yml), `playwright install chromium` runs automatically.
"""
import os
import socket
import subprocess
import sys
import tempfile
import time
import unittest

try:
    from playwright.sync_api import sync_playwright
    HAS_PLAYWRIGHT = True
except Exception:
    HAS_PLAYWRIGHT = False


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@unittest.skipUnless(HAS_PLAYWRIGHT, "playwright package not installed in this environment")
class SentinelPlaywrightE2ETests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
        cls.backend_dir = os.path.join(cls.root_dir, "sentinel-backend")
        cls.port = _free_port()
        cls.base_url = f"http://127.0.0.1:{cls.port}"
        cls.tmp_dir = tempfile.TemporaryDirectory()
        env = os.environ.copy()
        env["SENTINEL_OFFLINE_DEM"] = "1"
        env["JWT_SECRET"] = "ci-playwright-test-secret"
        cls.proc = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", str(cls.port)],
            cwd=cls.backend_dir,
            env=env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        # Wait up to 15s for server readiness
        for _ in range(30):
            try:
                with socket.create_connection(("127.0.0.1", cls.port), timeout=0.5):
                    break
            except OSError:
                time.sleep(0.5)

    @classmethod
    def tearDownClass(cls):
        if getattr(cls, "proc", None):
            cls.proc.terminate()
            try:
                cls.proc.wait(timeout=5)
            except Exception:
                cls.proc.kill()
        if getattr(cls, "tmp_dir", None):
            cls.tmp_dir.cleanup()

    def test_login_dashboard_and_mobile_e2e(self):
        page_errors = []
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            context = browser.new_context()
            page = context.new_page()
            page.on("pageerror", lambda err: page_errors.append(str(err)))

            # 1. Authenticate through login.html -> redirects to dashboard.html
            page.goto(f"{self.base_url}/login.html", wait_until="domcontentloaded")
            page.fill("#login-id", "ADMIN-MASTER")
            page.fill("#login-pass", os.environ.get("SEED_ADMIN_PASSWORD", "Sentinel-Alpha-2026"))
            page.click("button[type='submit']")
            page.wait_for_url("**/dashboard.html", timeout=10000)

            # 2. Verify Confusion Matrix & Active Case loaded in UI
            page.wait_for_selector("#cmPrecision", timeout=10000)
            token = page.evaluate("localStorage.getItem('sentinel_token')")
            self.assertIsNotNone(token)
            self.assertEqual(token.count("."), 2)

            # 3. Verify Mobile Responder Terminal loads & renders assignment section
            page.goto(f"{self.base_url}/volunteer_mobile.html", wait_until="domcontentloaded")
            page.wait_for_selector("#unit-id", timeout=5000)

            # 4. Verify Pipeline page has no stale DeepFace/LoRa strings
            page.goto(f"{self.base_url}/pipeline.html", wait_until="domcontentloaded")
            content = page.content()
            self.assertIn("YuNet + SFace", content)
            self.assertNotIn("LoRa MESH", content)

            browser.close()
        self.assertEqual(page_errors, [], f"Browser uncaught errors: {page_errors}")


if __name__ == "__main__":
    unittest.main(verbosity=2)
