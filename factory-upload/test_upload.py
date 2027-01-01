"""Run with: python -m unittest. Needs no board."""
import contextlib
import hashlib
import io
import itertools
import struct
import tempfile
import unittest
import zipfile
import zlib
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

import secure
import upload

IDS = ["b-00000000000a", "b-00000000000b"]
SIZE = 0x6000


def make_firmware(path, name=b"smart_bulb"):
    image = bytearray(b"\xff" * 0x21000)
    image[0] = 0xE9
    for i, (label, offset, size) in enumerate(((b"factory", 0x16000, SIZE), (b"nvs_keys", 0x1C000, 0x1000),
                                                 (b"ota_0", 0x20000, 0x4000))):
        struct.pack_into("<HBBII16s", image, upload.PARTITION_TABLE + 32 * i, 0x50AA, 1, 2, offset, size, label)
    struct.pack_into("<I12x32s32s", image, 0x20020, 0xABCD5432, b"1.2.3", name)
    path.write_bytes(image)


def sign(path, *places):
    """Signs the programs at (start, end), each with its own key, in the chip's format."""
    image = bytearray(path.read_bytes().ljust(0x23000, b"\xff"))
    for start, end, key in places:
        public, program = key.public_key().public_numbers(), bytes(image[start:end])
        pss = padding.PSS(padding.MGF1(hashes.SHA256()), 32)
        block = b"\xe7\x02\0\0" + hashlib.sha256(program).digest() + public.n.to_bytes(384, "little")
        block += struct.pack("<I", public.e) + bytes(388) + key.sign(program, pss, hashes.SHA256())[::-1]
        image[end:end + 1216] = (block + struct.pack("<I", zlib.crc32(block))).ljust(1216, b"\0")
    path.write_bytes(image)


def make_identity(text):
    """One storage page with this text in its first entry, which is marked as in use."""
    return (b"H" * 32 + b"\xfe".ljust(32, b"\xff") + text.ljust(32, b"\0")).ljust(SIZE, b"\xff")


KEYS = [rsa.generate_private_key(65537, 3072) for _ in range(2)]
OFF = dict.fromkeys(("secure boot", "flash encryption", "limited upload mode", "debug port off"), False)
ON = dict.fromkeys(OFF, True)


class FakeBoard:
    def __init__(self, mac, starts_as=None, breaks=False, locked=OFF, locks_as=ON,
                 interrupted=False):
        self.mac, self.starts_as, self.breaks, self.image = mac, starts_as, breaks, None
        self.locked, self.locks_as, self.interrupted = locked, locks_as, interrupted

    def protection(self):
        return self.locked

    def inspect(self):
        return self.mac

    def write(self, image):
        if self.breaks:
            raise upload.UploadError("cable pulled out")
        self.image = image

    def started_as(self, timeout=None):
        if self.image and timeout:  # a secure upload
            self.locked = self.locks_as
        return self.starts_as or self.image[0x16000:0x16000 + 14].decode()


class UploadTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.zip = self.folder / "batch-1.zip"
        with zipfile.ZipFile(self.zip, "w") as z:
            for bulb in IDS:
                z.writestr(f"{bulb}/nvs.bin", bulb.encode().ljust(SIZE, b"\0"))
            labels = "\n".join(f"<div>ID: {b}<br>code</div>" for b in IDS)
            z.writestr("labels.html", f"<html>\n{labels}</html>")
        make_firmware(self.folder / "fw.bin")
        self.firmware = upload.Firmware(self.folder / "fw.bin")
        self.batch = upload.Batch(self.zip)

    def run_board(self, board, batch=None):
        with contextlib.redirect_stdout(io.StringIO()):
            return upload.process(batch or self.batch, self.firmware, board)

    def test_each_board_gets_its_own_identity(self):
        self.assertEqual([self.run_board(FakeBoard("m1")), self.run_board(FakeBoard("m2"))], IDS)
        self.assertIsNone(self.run_board(FakeBoard("m3")))

    def test_same_board_keeps_its_identity_after_a_restart(self):
        self.run_board(FakeBoard("m1"))
        again = upload.Batch(self.zip)
        self.assertEqual(self.run_board(FakeBoard("m1"), again), IDS[0])
        self.assertEqual(self.run_board(FakeBoard("m2"), again), IDS[1])

    def test_failed_board_never_gives_its_identity_away(self):
        with self.assertRaises(upload.UploadError):
            self.run_board(FakeBoard("m1", breaks=True))
        again = upload.Batch(self.zip)
        self.assertEqual(again.result_of[IDS[0]], "failed")
        self.assertEqual(self.run_board(FakeBoard("m2"), again), IDS[1])
        self.assertEqual(self.run_board(FakeBoard("m1"), again), IDS[0])
        self.assertEqual(again.result_of[IDS[0]], "ok")

    def test_wrong_identity_at_start_is_a_failure(self):
        with self.assertRaises(upload.UploadError):
            self.run_board(FakeBoard("m1", starts_as=IDS[1]))
        self.assertEqual(self.batch.count("ok"), 0)

    def test_image_changes_only_the_identity(self):
        image = self.firmware.with_identity(b"x" * SIZE)
        self.assertEqual(image[:0x16000] + image[0x16000 + SIZE:],
                         self.firmware.image[:0x16000] + self.firmware.image[0x16000 + SIZE:])
        self.assertEqual(image[0x16000:0x16000 + SIZE], b"x" * SIZE)
        self.assertEqual(self.firmware.version, "1.2.3")

    def secure_firmware(self, bootloader=KEYS[0], program=KEYS[0]):
        path = self.folder / "secure.bin"
        make_firmware(path)
        sign(path, *(place for place in ((0, 0x3000, bootloader), (0x20000, 0x21000, program)) if place[2]))
        return upload.Firmware(path)

    def test_signature_is_checked(self):
        self.assertIsNone(self.firmware.signer)
        self.assertTrue(self.secure_firmware().signer)
        for wrong in ((KEYS[0], KEYS[1]), (KEYS[0], None), (None, KEYS[0])):
            with self.assertRaises(SystemExit):
                self.secure_firmware(*wrong)
        changed = bytearray(self.secure_firmware().image)
        changed[0x20100] ^= 1
        self.assertIsNone(secure.signed_by(changed, 0x20000, 0x24000))

    def test_identity_is_encrypted_as_the_chip_expects(self):
        plain = make_identity(b"PRIVATE KEY")
        image = self.secure_firmware().with_identity(plain)
        stored, keys = image[0x16000:0x16000 + SIZE], image[0x1C000:0x1D000]
        self.assertNotIn(b"PRIVATE", image)
        self.assertEqual((stored[:64], stored[96:]), (plain[:64], plain[96:]))
        self.assertEqual(struct.unpack_from("<I", keys, 64)[0], zlib.crc32(keys[:64], 0xFFFFFFFF))
        xts = Cipher(algorithms.AES(keys[:64]), modes.XTS((64).to_bytes(16, "little"))).decryptor()
        self.assertEqual(xts.update(stored[64:96]), plain[64:96])
        self.assertNotEqual(image, self.secure_firmware().with_identity(plain))  # a new key every time

    def test_same_encryption_as_espressif(self):
        try:
            from esp_idf_nvs_partition_gen import nvs_partition_gen as espressif
        except ImportError:
            self.skipTest("needs esp-idf-nvs-partition-gen")
        (self.folder / "a.csv").write_text(f"key,type,encoding,value\nf,namespace,,\nkey,data,string,{'k' * 3000}\n")
        files = {"input": str(self.folder / "a.csv"), "outdir": str(self.folder), "size": hex(SIZE), "version": 2}
        with contextlib.redirect_stdout(io.StringIO()):
            espressif.generate(SimpleNamespace(output="plain.bin", **files))
            ours, keys = secure.encrypt_identity((self.folder / "plain.bin").read_bytes())
            (self.folder / "keys.bin").write_bytes(keys)
            espressif.encrypt(SimpleNamespace(
                output="theirs.bin", keygen=False, keyfile=None, inputkey=str(self.folder / "keys.bin"),
                key_protect_hmac=False, kp_hmac_keygen=False, kp_hmac_keyfile=None, kp_hmac_inputkey=None, **files))
        self.assertEqual(ours, (self.folder / "theirs.bin").read_bytes())

    def test_secure_upload_must_end_locked(self):
        self.firmware = self.secure_firmware()
        self.assertEqual(self.run_board(FakeBoard("m1", starts_as=IDS[0])), IDS[0])
        with self.assertRaisesRegex(upload.UploadError, "NOT fully protected.*debug port off"):
            self.run_board(FakeBoard("m2", starts_as=IDS[1], locks_as={**ON, "debug port off": False}))
        self.assertEqual(self.batch.result_of, {IDS[0]: "ok", IDS[1]: "failed"})

    def test_locked_board_is_checked_but_never_uploaded_again(self):
        development, self.firmware = self.firmware, self.secure_firmware()
        self.batch.save(IDS[0], "m1", "1.2.3", "started")  # the power failed while it was locking
        board = FakeBoard("unknown", starts_as=IDS[0], locked=ON, breaks=True)
        self.assertEqual(self.run_board(board), IDS[0])
        self.assertEqual((self.batch.result_of[IDS[0]], self.batch.board_of[IDS[0]]), ("ok", "m1"))
        with self.assertRaisesRegex(upload.UploadError, "not uploaded from this batch"):
            self.run_board(FakeBoard("unknown", starts_as=IDS[1], locked=ON))
        self.firmware = development
        with self.assertRaisesRegex(upload.UploadError, "locked"):
            self.run_board(board)

    def test_power_cut_while_locking(self):
        self.firmware = self.secure_firmware()
        self.batch.save(IDS[0], "m1", "1.2.3", "started")
        half = {**ON, "flash encryption": False}
        board = FakeBoard("unknown", starts_as=IDS[1], locked=half, interrupted=True)
        self.assertEqual(self.run_board(board), IDS[1])  # never an identity that another board may have
        self.assertEqual(self.batch.result_of, {IDS[0]: "started", IDS[1]: "ok"})
        again = FakeBoard("unknown", locked=half, interrupted=True)
        self.assertIsNone(self.run_board(again, upload.Batch(self.zip)))

    def test_chip_answer_is_understood(self):
        answer = ("Flags: {} (0b1)\nKey Purposes: ({})\n  BLOCK_KEY0 - X\n"
                  "SPI Boot Crypt Count (SPI_BOOT_CRYPT_CNT): {}\n")
        board = upload.Board("port", 0)
        for values, expected in ((("0x00000000", "0, 0, 0, 0, 0, 0, 12", "0x0"), OFF),
                                 (("0x000004f5", "9, 4, 0, 0, 0, 0, 12", "0x7"), ON),
                                 (("0x000004f5", "9, 4, 0, 0, 0, 0, 12", "0x1"), {**ON, "flash encryption": False})):
            board._esptool = lambda *_: answer.format(*values)
            self.assertEqual(board.protection(), expected)
            self.assertFalse(board.interrupted)
        board._esptool = lambda *_: answer.format("0x000000f5", "9, 4, 0, 0, 0, 0, 12", "0x0")
        self.assertFalse(board.protection()["flash encryption"])
        self.assertTrue(board.interrupted)
        board._esptool = lambda *_: "nothing useful"
        with self.assertRaises(upload.UploadError):
            board.protection()

    def test_secure_and_development_files_are_not_mixed_up(self):
        self.secure_firmware()
        for args in (["fw.bin", "--secure"], ["secure.bin"]):
            with mock.patch("sys.argv", ["upload.py", str(self.zip), str(self.folder / args[0]), *args[1:]]), \
                    contextlib.redirect_stdout(io.StringIO()), self.assertRaises(SystemExit):
                upload.main()
        with mock.patch("sys.argv", ["upload.py", str(self.zip), str(self.folder / "secure.bin"), "--secure"]), \
                mock.patch("builtins.input", return_value="yes"), contextlib.redirect_stdout(io.StringIO()), \
                self.assertRaisesRegex(SystemExit, "Nothing was changed"):
            upload.main()

    def test_label_shows_only_this_bulb(self):
        page = self.batch.label(IDS[1]).read_text()
        self.assertIn(IDS[1], page)
        self.assertNotIn(IDS[0], page)

    def start(self, *output):
        """Feeds this text to the real start check, as if a board had printed it."""
        link = mock.MagicMock()
        link.__enter__.return_value.read.side_effect = itertools.chain(output, itertools.repeat(b""))
        board = upload.Board("port", 0)
        board.open_and_restart = lambda: link
        with mock.patch.multiple(upload, START_TIMEOUT=0.2, WATCH_TIME=0.1):
            return board.started_as()

    def test_start_check(self):
        boot, hello = b"rst:0x1 (POWERON)\n", b"W (385) bulb: I am b-00000000000a, firmware 1.2.3\n"
        self.assertEqual(self.start(boot, hello[:30], hello[30:], b"Connected\n"), IDS[0])
        with self.assertRaisesRegex(upload.UploadError, "restarting"):
            self.start(boot, hello, b"rst:0xc (RTC_SW_CPU_RST)\n" + hello)
        with self.assertRaisesRegex(upload.UploadError, "did not start"):
            self.start(boot, b"No factory identity")

    def test_wrong_files_are_refused(self):
        make_firmware(self.folder / "other.bin", b"other")
        (self.folder / "bootloader.bin").write_bytes(b"\xe9" * 20000)
        for wrong in (lambda: upload.Firmware(self.folder / "other.bin"), lambda: upload.Firmware(self.zip),
                      lambda: upload.Firmware(self.folder / "bootloader.bin")):
            with self.assertRaises(SystemExit):
                wrong()
        with zipfile.ZipFile(self.folder / "empty.zip", "w") as z:
            z.writestr("a", "b")
        with self.assertRaises(SystemExit):
            upload.Batch(self.folder / "empty.zip")


if __name__ == "__main__":
    unittest.main()
