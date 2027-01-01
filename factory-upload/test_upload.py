"""Run with: python -m unittest. Needs no board."""
import contextlib
import io
import itertools
import struct
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

import upload

IDS = ["b-00000000000a", "b-00000000000b"]
SIZE = 0x6000


def make_firmware(path, name=b"smart_bulb"):
    image = bytearray(b"\xff" * 0x21000)
    image[0] = 0xE9
    for i, (label, offset, size) in enumerate(((b"factory", 0x16000, SIZE), (b"ota_0", 0x20000, 0x1000))):
        struct.pack_into("<HBBII16s", image, upload.PARTITION_TABLE + 32 * i, 0x50AA, 1, 2, offset, size, label)
    struct.pack_into("<I12x32s32s", image, 0x20020, 0xABCD5432, b"1.2.3", name)
    path.write_bytes(image)


class FakeBoard:
    def __init__(self, mac, starts_as=None, breaks=False):
        self.mac, self.starts_as, self.breaks, self.image = mac, starts_as, breaks, None

    def inspect(self):
        return self.mac

    def write(self, image):
        if self.breaks:
            raise upload.UploadError("cable pulled out")
        self.image = image

    def started_as(self):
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
