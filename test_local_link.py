import hashlib
import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient
import main


class LocalLinkTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.original = main.SHARED_DIR, main.INCOMING_DIR
        main.SHARED_DIR = Path(self.tmp.name)
        main.INCOMING_DIR = main.SHARED_DIR / ".incoming"
        main.INCOMING_DIR.mkdir()
        self.client = TestClient(main.app, base_url="http://localhost")

    def tearDown(self):
        self.client.close()
        main.SHARED_DIR, main.INCOMING_DIR = self.original
        self.tmp.cleanup()

    def pair(self):
        response = self.client.post("/pair", json={"code": main.PAIR_CODE})
        self.assertEqual(response.status_code, 200)

    def test_public_pages_and_auth(self):
        self.assertEqual(self.client.get("/").status_code, 200)
        self.assertEqual(self.client.get("/health").json()["status"], "online")
        qr = self.client.get("/qr")
        self.assertEqual(qr.status_code, 200)
        self.assertIn(b"<svg", qr.content)
        self.assertEqual(self.client.get("/files").status_code, 401)
        self.assertEqual(self.client.post("/upload", files={"file": ("a.txt", b"test")}).status_code, 401)
        self.assertEqual(self.client.post("/pair", json={"code": "wrong"}).status_code, 401)
        self.assertEqual(self.client.post("/pair", json={"code": "💡"}).status_code, 401)
        self.pair()
        self.assertTrue(self.client.get("/session").json()["paired"])
        self.assertEqual(self.client.get("/files").json()["total_files"], 0)
        self.client.post("/disconnect")
        self.assertEqual(self.client.get("/files").status_code, 401)

    def test_transfer_and_integrity(self):
        self.pair()
        payload = bytes(range(256))
        response = self.client.post("/upload", files={"file": ("hello world.bin", payload)})
        self.assertEqual(response.status_code, 201, response.text)
        listed = self.client.get("/files").json()
        self.assertEqual(listed["total_files"], 1)
        self.assertEqual(listed["files"][0]["size_bytes"], 256)
        self.assertEqual(self.client.get("/download/hello%20world.bin").content, payload)
        self.assertEqual(self.client.get("/checksum/hello%20world.bin").json()["sha256"], hashlib.sha256(payload).hexdigest())
        self.assertEqual(self.client.post("/upload", files={"file": ("hello world.bin", b"overwrite")}).status_code, 409)
        self.assertEqual(self.client.get("/download/hello%20world.bin").content, payload)
        self.assertEqual(self.client.get("/download/missing.txt").status_code, 404)
        self.assertEqual(self.client.get("/download/main.py").status_code, 404)

    def test_invalid_names_and_oversize(self):
        self.pair()
        # Test filename validator directly; multipart clients may sanitize filenames.
        for name in ["../escape.txt", "dir/file.txt", "CON.txt", "evil:stream", "trailing.", ""]:
            with self.assertRaises(main.HTTPException):
                main.validate_name(name)
        original = main.MAX_UPLOAD
        try:
            main.MAX_UPLOAD = 4
            self.assertEqual(self.client.post("/upload", files={"file": ("big.txt", b"12345")}).status_code, 413)
            self.assertFalse((main.SHARED_DIR / "big.txt").exists())
            self.assertEqual(list(main.INCOMING_DIR.iterdir()), [])
        finally:
            main.MAX_UPLOAD = original

    def test_cross_origin_and_host(self):
        self.pair()
        self.assertEqual(self.client.post("/disconnect", headers={"Origin": "http://evil.test"}).status_code, 403)
        self.assertEqual(self.client.get("/health", headers={"Host": "evil.test"}).status_code, 400)


if __name__ == "__main__":
    unittest.main()
