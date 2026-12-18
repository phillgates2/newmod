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

    # Overzealous, Arena.ai, 2026-12-06: private files live directly in the
    # mod folder, the folder the module was loaded from. These tests load a
    # copy of qagame from a temporary "ozmod" folder so that lookup is real.
    @classmethod
    def private_module(cls):
        if not hasattr(cls, "_priv"):
            import shutil
            cls._privroot = tempfile.mkdtemp(prefix="oz-private-test-")
            cls.moddir = Path(cls._privroot) / "ozmod"
            cls.moddir.mkdir()
            cls.moddir.chmod(0o755)
            copy = cls.moddir / f"qagame.mp.{ARCH}.so"
            shutil.copy2(MODDIR / f"qagame.mp.{ARCH}.so", copy)
            lib = ctypes.CDLL(str(copy))
            lib.OZ_PrivateDataFile.argtypes = [ctypes.c_char_p, ctypes.c_void_p, ctypes.c_size_t, ctypes.c_int]
            lib.OZ_PrivateKey.argtypes = [ctypes.c_char_p, ctypes.c_void_p, ctypes.c_int]
            lib.OZ_PrivateError.restype = ctypes.c_char_p
            lib.OZ_PrivateDir.argtypes = [ctypes.c_void_p, ctypes.c_size_t]
            lib.OZ_TakePrivateNotice.argtypes = [ctypes.c_void_p, ctypes.c_size_t]
            lib.OZ_IsModuleFolder.argtypes = [ctypes.c_char_p]
            cls._priv = lib
        return cls._priv

    @classmethod
    def tearDownClass(cls):
        if hasattr(cls, "_privroot"):
            import shutil
            shutil.rmtree(cls._privroot, ignore_errors=True)

    def setUp(self):
        lib = self.private_module()
        self.moddir.chmod(0o755)
        for f in self.moddir.iterdir():
            if not f.name.startswith("qagame."):
                f.unlink()
        lib.OZ_TakePrivateNotice(ctypes.create_string_buffer(1024), 1024)

    def why(self):
        return self._priv.OZ_PrivateError().decode()

    def test_private_files_are_in_the_mod_folder(self):
        lib = self._priv
        with tempfile.TemporaryDirectory() as home, patch.dict(os.environ, HOME=home):
            os.environ.pop("OZ_SECURITY_PROFILE", None)
            out = ctypes.create_string_buffer(2304)
            self.assertEqual(lib.OZ_PrivateDir(out, len(out)), 1)
            self.assertEqual(Path(out.value.decode()), self.moddir.resolve())
            key = ctypes.create_string_buffer(32)
            self.assertEqual(lib.OZ_PrivateKey(b"server-scope", key, 1), 1)
            self.assertEqual(lib.OZ_PrivateDataFile(b"players", out, len(out), 0), 1)
            self.assertEqual(Path(out.value.decode()), self.moddir.resolve() / "players.sqlite3")
            self.assertTrue((self.moddir / "server-scope.key").is_file())
            # nothing is created anywhere else
            self.assertEqual(list(Path(home).iterdir()), [])
            self.assertEqual(lib.OZ_IsModuleFolder(str(self.moddir).encode()), 1)
            self.assertEqual(lib.OZ_IsModuleFolder(str(self.moddir) .encode() + b"/"), 1)
            self.assertEqual(lib.OZ_IsModuleFolder(home.encode()), 0)
            self.assertEqual(lib.OZ_IsModuleFolder(b"/no/such/folder"), -1)
            # a symlinked path to the mod folder is the same folder
            alias = Path(home) / "alias"
            alias.symlink_to(self.moddir)
            self.assertEqual(lib.OZ_IsModuleFolder(str(alias).encode()), 1)

    def test_private_database_file_rejects_links_and_unsafe_modes(self):
        lib = self._priv
        with tempfile.TemporaryDirectory() as home, patch.dict(os.environ, HOME=home):
            with patch.dict(os.environ, OZ_SECURITY_PROFILE="db-path-fixture"):
                out = ctypes.create_string_buffer(2304)
                path_for = lib.OZ_PrivateDataFile
                self.assertEqual(path_for(b"players", out, len(out), 1), 1)
                path = Path(out.value.decode())
                self.assertEqual(path, self.moddir.resolve() / "db-path-fixture.players.sqlite3")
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
                link = path.with_name("db-path-fixture.alias.sqlite3")
                link.symlink_to(path)
                self.assertEqual(path_for(b"alias", out, len(out), 0), 0)
                link.unlink()
                os.link(path, link)
                self.assertEqual(path_for(b"players", out, len(out), 0), 0)
                link.unlink()
                self.assertEqual(path_for(b"players", out, len(out), 0), 1)

    def test_key_store_exclusive_private_and_no_traversal(self):
        lib = self._priv
        with tempfile.TemporaryDirectory() as home, patch.dict(os.environ, HOME=home):
            os.environ.pop("OZ_SECURITY_PROFILE", None)
            key = ctypes.create_string_buffer(32)
            self.assertEqual(lib.OZ_PrivateKey(b"fixture", key, 0), 0)
            self.assertEqual(lib.OZ_PrivateKey(b"fixture", key, 2), 1)
            first = key.raw
            self.assertNotEqual(first, bytes(32))
            self.assertEqual(lib.OZ_PrivateKey(b"fixture", key, 2), 0)
            self.assertEqual(key.raw, bytes(32))
            self.assertEqual(lib.OZ_PrivateKey(b"fixture", key, 1), 1)
            self.assertEqual(key.raw, first)
            path = self.moddir / "fixture.key"
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            self.assertEqual(self.moddir.stat().st_mode & 0o777, 0o755)   # folder left alone
            for name in (b"../escape", b"a/b", b"", b"x.key", b"UPPER"):
                self.assertEqual(lib.OZ_PrivateKey(name, key, 1), 0)
            path.chmod(0o644)
            self.assertEqual(lib.OZ_PrivateKey(b"fixture", key, 1), 0)
            path.chmod(0o600)
            path.write_bytes(b"short")
            self.assertEqual(lib.OZ_PrivateKey(b"fixture", key, 1), 0)
            self.assertEqual(path.read_bytes(), b"short")
            path.unlink()
            path.symlink_to(self.moddir / "other.key")
            self.assertEqual(lib.OZ_PrivateKey(b"fixture", key, 1), 0)
            path.unlink()
            os.environ["OZ_SECURITY_PROFILE"] = "second-server"
            self.assertEqual(lib.OZ_PrivateKey(b"fixture", key, 0), 0)
            self.assertEqual(lib.OZ_PrivateKey(b"fixture", key, 2), 1)
            self.assertTrue((self.moddir / "second-server.fixture.key").is_file())
            os.environ["OZ_SECURITY_PROFILE"] = "../escape"
            self.assertEqual(lib.OZ_PrivateKey(b"fixture", key, 1), 0)
            del os.environ["OZ_SECURITY_PROFILE"]
            self.moddir.chmod(0o775)                                       # group-writable is fine
            self.assertEqual(lib.OZ_PrivateKey(b"fixture", key, 1), 1)
            self.assertEqual(self.moddir.stat().st_mode & 0o777, 0o775)    # and left alone
            self.moddir.chmod(0o1777)                                      # sticky (like /tmp) is accepted as is
            self.assertEqual(lib.OZ_PrivateKey(b"fixture", key, 1), 1)
            self.assertEqual(self.moddir.stat().st_mode & 0o7777, 0o1777)
            self.moddir.chmod(0o755)

    def test_private_storage_failures_explain_why(self):
        # Overzealous, Arena.ai, 2026-12-04: every refusal names the path and
        # the exact problem (still refusing; nothing is repaired).
        lib = self._priv
        key = ctypes.create_string_buffer(32)
        out = ctypes.create_string_buffer(2304)
        with tempfile.TemporaryDirectory() as home, patch.dict(os.environ, HOME=home):
            os.environ.pop("OZ_SECURITY_PROFILE", None)
            # Overzealous, Arena.ai, 2026-12-05: a world-writable mod folder
            # owned by the server user is tightened (777 -> 775), not refused,
            # and the startup notice says what changed.
            note = ctypes.create_string_buffer(1024)
            lib.OZ_TakePrivateNotice(note, len(note))                      # drain older notices
            self.moddir.chmod(0o777)
            self.assertEqual(lib.OZ_PrivateDataFile(b"players", out, len(out), 0), 1)
            self.assertEqual(self.moddir.stat().st_mode & 0o777, 0o775)
            self.assertEqual(lib.OZ_TakePrivateNotice(note, len(note)), 1)
            self.assertIn(b"was writable by everyone (mode 777)", note.value)
            self.assertIn(b"(now 775)", note.value)
            self.assertEqual(lib.OZ_TakePrivateNotice(note, len(note)), 0)  # reported once
            (self.moddir / "players.sqlite3").unlink()
            self.moddir.chmod(0o757)
            self.assertEqual(lib.OZ_PrivateKey(b"server-scope", key, 1), 1)
            self.assertEqual(self.moddir.stat().st_mode & 0o777, 0o755)
            path = self.moddir / "server-scope.key"
            path.unlink()
            self.moddir.chmod(0o755)
            self.assertEqual(lib.OZ_PrivateKey(b"server-scope", key, 1), 1)
            path = self.moddir / "server-scope.key"
            path.chmod(0o644)
            self.assertEqual(lib.OZ_PrivateKey(b"server-scope", key, 1), 0)
            self.assertIn("server-scope.key has mode 644", self.why())
            self.assertIn("never overwritten", self.why())
            path.chmod(0o600)
            path.write_bytes(b"0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef")
            self.assertEqual(lib.OZ_PrivateKey(b"server-scope", key, 1), 0)
            self.assertIn("64 bytes", self.why())
            self.assertIn("32 raw bytes", self.why())
            path.unlink()
            self.assertEqual(lib.OZ_PrivateDataFile(b"players", out, len(out), 0), 1)
            db = self.moddir / "players.sqlite3"
            db.chmod(0o640)
            self.assertEqual(lib.OZ_PrivateDataFile(b"players", out, len(out), 0), 0)
            self.assertIn("players.sqlite3 has mode 640", self.why())
            db.chmod(0o600)
            os.environ["OZ_SECURITY_PROFILE"] = "oz_dev"
            self.assertEqual(lib.OZ_PrivateKey(b"server-scope", key, 1), 0)
            self.assertIn("OZ_SECURITY_PROFILE 'oz_dev' is invalid", self.why())
            del os.environ["OZ_SECURITY_PROFILE"]

    def test_old_private_folder_is_moved_into_the_mod_folder(self):
        lib = self._priv
        key = ctypes.create_string_buffer(32)
        out = ctypes.create_string_buffer(2304)
        note = ctypes.create_string_buffer(1024)
        with tempfile.TemporaryDirectory() as home, patch.dict(os.environ, HOME=home):
            os.environ.pop("OZ_SECURITY_PROFILE", None)
            old = Path(home) / ".overzealous-private"
            old.mkdir(mode=0o700)
            secret = os.urandom(32)
            for name, data in (("server-scope.key", secret), ("admin-" + "a" * 32 + ".key", os.urandom(32)),
                               ("players.sqlite3", b"db"), ("players.sqlite3-journal", b"j")):
                (old / name).write_bytes(data)
                (old / name).chmod(0o600)
            (old / "notes.txt").write_text("not ours")       # unrelated files stay
            self.assertEqual(lib.OZ_PrivateKey(b"server-scope", key, 1), 1)
            self.assertEqual(key.raw, secret)                  # same key: admins keep working
            for name in ("server-scope.key", "players.sqlite3", "players.sqlite3-journal", "admin-" + "a" * 32 + ".key"):
                self.assertTrue((self.moddir / name).is_file(), name)
                self.assertEqual((self.moddir / name).stat().st_mode & 0o777, 0o600)
            self.assertEqual(sorted(p.name for p in old.iterdir()), ["notes.txt"])
            self.assertEqual(lib.OZ_TakePrivateNotice(note, len(note)), 1)
            self.assertIn("moved 4 private file(s)", note.value.decode())
            self.assertEqual(lib.OZ_TakePrivateNotice(note, len(note)), 0)
            (old / "notes.txt").unlink()
            # a file already in the mod folder is never overwritten
            (old / "players.sqlite3").write_bytes(b"older copy")
            (old / "players.sqlite3").chmod(0o600)
            self.assertEqual(lib.OZ_PrivateDataFile(b"players", out, len(out), 0), 1)
            self.assertEqual((self.moddir / "players.sqlite3").read_bytes(), b"db")
            self.assertEqual((old / "players.sqlite3").read_bytes(), b"older copy")
            self.assertEqual(lib.OZ_TakePrivateNotice(note, len(note)), 1)
            self.assertIn("1 left in", note.value.decode())
            (old / "players.sqlite3").unlink()
            # an empty old folder is removed
            self.assertEqual(lib.OZ_PrivateKey(b"server-scope", key, 0), 1)
            self.assertFalse(old.exists())
            # profile folders map to <profile>.<name>
            os.environ["OZ_SECURITY_PROFILE"] = "second"
            oldp = Path(home) / ".overzealous-private-second"
            oldp.mkdir(mode=0o700)
            (oldp / "server-scope.key").write_bytes(secret)
            (oldp / "server-scope.key").chmod(0o600)
            self.assertEqual(lib.OZ_PrivateKey(b"server-scope", key, 0), 1)
            self.assertTrue((self.moddir / "second.server-scope.key").is_file())
            self.assertFalse(oldp.exists())
            del os.environ["OZ_SECURITY_PROFILE"]

    def test_linux_builds_use_large_file_stat(self):
        # 32-bit lstat()/fstat() return EOVERFLOW for inode numbers > 2^32
        # (XFS/btrfs/large ext4); that failed the private-directory check on
        # an i386 LinuxGSM server despite correct permissions.
        # Probe the explicit bot-enabled object paths regardless of which
        # WITH_OMNIBOT variant is running the surrounding test suite.
        env = dict(os.environ, MAKEFLAGS="", MFLAGS="", WITH_OMNIBOT="1")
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
