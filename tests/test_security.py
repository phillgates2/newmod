"""Security primitive and OS key-store tests; no live hardware reads."""
import ctypes
import hashlib
import hmac
import os
from pathlib import Path
import shlex
import subprocess
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
MODDIR = Path(os.environ.get("OVERZEALOUS_TEST_MODDIR", ROOT / "build/overzealous"))
ARCH = os.environ.get("ARCH", "x86_64")


class SecurityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lib = ctypes.CDLL(str(MODDIR / f"qagame.mp.{ARCH}.so"))
        cls.lib.OZ_SHA256.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_void_p]
        cls.lib.OZ_HMAC256.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t, ctypes.c_void_p]
        cls.lib.OZ_PrivateDataFile.argtypes = [ctypes.c_char_p, ctypes.c_void_p, ctypes.c_size_t, ctypes.c_int]
        cls.lib.OZ_PrivateKey.argtypes = [ctypes.c_char_p, ctypes.c_void_p, ctypes.c_int]
        cls.lib.OZ_PrivateError.restype = ctypes.c_char_p

    def test_sha256_known_answers_and_boundaries(self):
        out = ctypes.create_string_buffer(32)
        for n in (0, 1, 3, 55, 56, 63, 64, 65, 119, 120, 127, 128, 1000, 1000000):
            data = b"a" * n
            self.lib.OZ_SHA256(data, len(data), out)
            self.assertEqual(out.raw, hashlib.sha256(data).digest(), n)
        self.lib.OZ_SHA256(b"abc", 3, out)
        self.assertEqual(out.raw.hex(), "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad")

    def test_hmac_and_fingerprint_domain_separation(self):
        out = ctypes.create_string_buffer(32)
        for key in (bytes(32), bytes(range(32)), b"\x0b" * 32):
            for data in (b"", b"Hi There", b"x" * 200, b"x" * 10000):
                self.lib.OZ_HMAC256(key, data, len(data), out)
                self.assertEqual(out.raw, hmac.digest(key, data, "sha256"))
        fp = ctypes.create_string_buffer(65)
        key, scope, mac = bytes(range(32)), b"a" * 32, bytes.fromhex("001122334455")
        self.lib.OZ_MakeFingerprint(scope, key, mac, fp)
        message = b"overzealous-device-v1\x00" + scope + mac
        self.assertEqual(fp.value.decode(), hmac.digest(key, message, "sha256").hex())
        first = fp.value
        self.lib.OZ_MakeFingerprint(b"b" * 32, key, mac, fp)
        self.assertNotEqual(fp.value, first)
        self.lib.OZ_MakeFingerprint(scope, bytes(32), mac, fp)
        self.assertNotEqual(fp.value, first)

    def test_private_database_file_rejects_links_and_unsafe_modes(self):
        with tempfile.TemporaryDirectory() as home, patch.dict(os.environ, HOME=home):
            with patch.dict(os.environ, OZ_SECURITY_PROFILE="db-path-fixture"):
                out = ctypes.create_string_buffer(2304)
                path_for = self.lib.OZ_PrivateDataFile
                self.assertEqual(path_for(b"players", out, len(out), 1), 1)
                path = Path(out.value.decode())
                self.assertEqual(path.stat().st_mode & 0o777, 0o600)
                path.write_bytes(b"existing data must survive")
                self.assertEqual(path_for(b"players", out, len(out), 1), 0)
                self.assertEqual(path_for(b"players", out, len(out), 0), 1)
                self.assertEqual(path.read_bytes(), b"existing data must survive")
                for name in (b"../escape", b"UPPER", b"players.sqlite3", b"", b"a/b"):
                    self.assertEqual(path_for(name, out, len(out), 0), 0)
                path.chmod(0o644)
                self.assertEqual(path_for(b"players", out, len(out), 0), 0)
                path.chmod(0o600)
                link = path.with_name("alias.sqlite3")
                link.symlink_to(path)
                self.assertEqual(path_for(b"alias", out, len(out), 0), 0)
                link.unlink()
                os.link(path, link)
                self.assertEqual(path_for(b"players", out, len(out), 0), 0)
                link.unlink()
                self.assertEqual(path_for(b"players", out, len(out), 0), 1)

    def test_key_store_exclusive_private_and_no_traversal(self):
        with tempfile.TemporaryDirectory() as home, patch.dict(os.environ, HOME=home):
            os.environ.pop("OZ_SECURITY_PROFILE", None)
            key = ctypes.create_string_buffer(32)
            self.assertEqual(self.lib.OZ_PrivateKey(b"fixture", key, 0), 0)
            self.assertEqual(self.lib.OZ_PrivateKey(b"fixture", key, 2), 1)
            first = key.raw
            self.assertNotEqual(first, bytes(32))
            self.assertEqual(self.lib.OZ_PrivateKey(b"fixture", key, 2), 0)
            self.assertEqual(key.raw, bytes(32))
            self.assertEqual(self.lib.OZ_PrivateKey(b"fixture", key, 1), 1)
            self.assertEqual(key.raw, first)
            folder = Path(home) / ".overzealous-private"
            path = folder / "fixture.key"
            self.assertEqual(folder.stat().st_mode & 0o777, 0o700)
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            for name in (b"../escape", b"a/b", b"", b"x.key", b"UPPER"):
                self.assertEqual(self.lib.OZ_PrivateKey(name, key, 1), 0)
            path.chmod(0o644)
            self.assertEqual(self.lib.OZ_PrivateKey(b"fixture", key, 1), 0)
            path.chmod(0o600)
            path.write_bytes(b"short")
            self.assertEqual(self.lib.OZ_PrivateKey(b"fixture", key, 1), 0)
            self.assertEqual(path.read_bytes(), b"short")
            path.unlink()
            path.symlink_to(folder / "other.key")
            self.assertEqual(self.lib.OZ_PrivateKey(b"fixture", key, 1), 0)
            path.unlink()
            os.environ["OZ_SECURITY_PROFILE"] = "second-server"
            self.assertEqual(self.lib.OZ_PrivateKey(b"fixture", key, 0), 0)
            self.assertEqual(self.lib.OZ_PrivateKey(b"fixture", key, 2), 1)
            os.environ["OZ_SECURITY_PROFILE"] = "../escape"
            self.assertEqual(self.lib.OZ_PrivateKey(b"fixture", key, 1), 0)
            del os.environ["OZ_SECURITY_PROFILE"]
            folder.chmod(0o755)
            self.assertEqual(self.lib.OZ_PrivateKey(b"fixture", key, 1), 0)

    def why(self):
        return self.lib.OZ_PrivateError().decode()

    def test_private_storage_failures_explain_why(self):
        # Overzealous, Arena.ai, 2026-12-04: a live i386 server logged only
        # "private scope key unavailable" / "PlayerDB: operation failed" with
        # no way to tell which check failed. Each refusal now names the path
        # and the exact problem (still refusing; nothing is repaired).
        key = ctypes.create_string_buffer(32)
        out = ctypes.create_string_buffer(2304)
        with tempfile.TemporaryDirectory() as home, patch.dict(os.environ, HOME=home):
            os.environ.pop("OZ_SECURITY_PROFILE", None)
            folder = Path(home) / ".overzealous-private"
            folder.mkdir(mode=0o755)
            folder.chmod(0o755)
            self.assertEqual(self.lib.OZ_PrivateKey(b"server-scope", key, 1), 0)
            self.assertIn("mode 755", self.why())
            self.assertIn("chmod 700", self.why())
            self.assertEqual(self.lib.OZ_PrivateDataFile(b"players", out, len(out), 0), 0)
            self.assertIn("mode 755", self.why())
            folder.chmod(0o700)
            self.assertEqual(self.lib.OZ_PrivateKey(b"server-scope", key, 1), 1)
            path = folder / "server-scope.key"
            path.chmod(0o644)
            self.assertEqual(self.lib.OZ_PrivateKey(b"server-scope", key, 1), 0)
            self.assertIn("server-scope.key has mode 644", self.why())
            self.assertIn("never overwritten", self.why())
            path.chmod(0o600)
            path.write_bytes(b"0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef")
            self.assertEqual(self.lib.OZ_PrivateKey(b"server-scope", key, 1), 0)
            self.assertIn("64 bytes", self.why())
            self.assertIn("32 raw bytes", self.why())
            path.unlink()
            self.assertEqual(self.lib.OZ_PrivateDataFile(b"players", out, len(out), 0), 1)
            db = folder / "players.sqlite3"
            db.chmod(0o640)
            self.assertEqual(self.lib.OZ_PrivateDataFile(b"players", out, len(out), 0), 0)
            self.assertIn("players.sqlite3 has mode 640", self.why())
            db.chmod(0o600)
            os.environ["OZ_SECURITY_PROFILE"] = "oz_dev"
            self.assertEqual(self.lib.OZ_PrivateKey(b"server-scope", key, 1), 0)
            self.assertIn("OZ_SECURITY_PROFILE 'oz_dev' is invalid", self.why())
            del os.environ["OZ_SECURITY_PROFILE"]
            folder.rename(folder.with_name("real-private"))
            folder.symlink_to(folder.with_name("real-private"))
            self.assertEqual(self.lib.OZ_PrivateKey(b"server-scope", key, 1), 0)
            self.assertIn("is a symlink", self.why())
        with patch.dict(os.environ, HOME="relative/home"):
            self.assertEqual(self.lib.OZ_PrivateKey(b"server-scope", key, 1), 0)
            self.assertIn("HOME is not absolute", self.why())

    def test_linux_builds_use_large_file_stat(self):
        # 32-bit lstat()/fstat() return EOVERFLOW for inode numbers > 2^32
        # (XFS/btrfs/large ext4); that failed the private-directory check on
        # an i386 LinuxGSM server despite correct permissions.
        env = dict(os.environ, MAKEFLAGS="", MFLAGS="")
        for arch in ("i386", "x86_64"):
            with self.subTest(arch=arch):
                result = subprocess.run(
                    ["make", "--no-print-directory", "-n", "-B", "PLATFORM=linux", f"ARCH={arch}",
                     f"build/obj-linux-{arch}-lua1-bot1-uid0/game/src/security/oz_platform.o"],
                    cwd=ROOT, env=env, text=True, capture_output=True, timeout=30)
                self.assertEqual(result.returncode, 0, result.stderr)
                compile_line = [l for l in result.stdout.splitlines() if "oz_platform.cpp" in l]
                self.assertTrue(compile_line, result.stdout)
                self.assertIn("-D_FILE_OFFSET_BITS=64", compile_line[-1])
        self.assertIn("#define _FILE_OFFSET_BITS 64", (ROOT / "src/security/oz_platform.cpp").read_text())

    def test_client_consent_and_challenge_state_machine(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = str(Path(tmp) / "cgame_security")
            compiler = shlex.split(os.environ.get("CXX", "c++"))
            subprocess.run(compiler + ["-std=gnu++11", "-fpermissive", "-Wno-write-strings", "-I", str(ROOT),
                                      "tests/cgame_security.cpp", "src/security/oz_crypto.cpp", "-o", output],
                           cwd=ROOT, check=True)
            subprocess.run([output], check=True, timeout=20)
