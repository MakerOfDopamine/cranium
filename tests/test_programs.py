"""Whole programs: "Hi" and the examples, in the simulator and in QEMU."""
import importlib.util
import os
import shutil
import tempfile
import unittest

from tests.helpers import ROOT, Sim

import build
import qemu

HAVE_QEMU = bool(shutil.which(qemu.QEMU) and shutil.which("nasm"))


def load(path):
    spec = importlib.util.spec_from_file_location(os.path.basename(path)[:-3], os.path.join(ROOT, path))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def sim(prog, **kw):
    r = Sim(prog.code(), meta=prog.sim_meta(), **kw).run()
    assert r["failures"] == [], r["failures"]
    assert r["stop"] == "halt", r["stop"]
    return r


def screen_row(mem, row):
    return bytes(mem[row * 160:(row + 1) * 160:2]).decode("cp437").rstrip()


class Hi(unittest.TestCase):
    def setUp(self):
        self.prog = load("os/hi.py").build()

    def test_in_the_simulator(self):
        r = sim(self.prog, peek=[(0xB8000, 4000), (0x17E00, 0x9FC00 - 0x17E00)])
        self.assertEqual(screen_row(r["peek"][0], 9), "Hi")
        self.assertFalse(any(r["peek"][1]), "the walk must leave RAM as it found it")
        self.assertLess(r["x86"], 7_000_000)
        self.assertLess(len(self.prog.code()), 2400)

    @unittest.skipUnless(HAVE_QEMU, "needs QEMU and nasm")
    def test_in_qemu_and_in_the_simulator_started_from_qemus_memory(self):
        with tempfile.TemporaryDirectory(prefix="cranium-hi-") as tmp:
            # What memory really looks like when the interpreter starts: boot a program that
            # halts at once and dump memory.
            blank = qemu.boot(build.build_image(b"", "blank", outdir=tmp))
            self.assertTrue(blank.halted)
            dump = os.path.join(tmp, "start.mem")
            with open(dump, "wb") as f:
                f.write(blank.mem)
            r = sim(self.prog, mem=dump, peek=[(0xB8000, 4000)])
            self.assertEqual(screen_row(r["peek"][0], 9), "Hi")

            q = qemu.boot(build.build_image(self.prog.code(), "hi", outdir=tmp))
            self.assertTrue(q.halted)
            self.assertEqual(q.screen_text()[9], "Hi")
            self.assertEqual(q.mem[0xB8000 + 9 * 160:0xB8000 + 9 * 160 + 4], b"H\x07i\x07")
            # the simulator, started from QEMU's memory, predicts QEMU's screen exactly
            self.assertEqual(bytes(r["peek"][0]), q.mem[0xB8000:0xB8000 + 4000])
            self.assertTrue(q.screen_text()[0].startswith("SeaBIOS"), "the BIOS text is left alone")

    def test_side_files_belong_to_their_program(self):
        import hashlib
        import json
        with tempfile.TemporaryDirectory() as tmp:
            build.build_image(self.prog.code(), "x", outdir=tmp, listing=self.prog.listing())
            build.write_profile(self.prog, os.path.join(tmp, "x.prof.json"))
            sha = hashlib.sha1(self.prog.code()).hexdigest()
            for ext in (".lst.json", ".prof.json"):
                with open(os.path.join(tmp, "x" + ext)) as f:
                    self.assertEqual(json.load(f)["program_sha1"], sha)
            with open(os.path.join(tmp, "x.prof.json")) as f:
                prof = json.load(f)
            self.assertEqual(sum(c for _, _, c, _ in prof["profile"]), prof["x86"])
            self.assertEqual(sum(s for _, _, _, s in prof["profile"]), prof["x86_scan"])
            build.build_image(b"+", "x", outdir=tmp)          # a raw program under the same name
            self.assertFalse(os.path.exists(os.path.join(tmp, "x.lst.json")))
            self.assertFalse(os.path.exists(os.path.join(tmp, "x.prof.json")))

class Examples(unittest.TestCase):
    def test_hello_port(self):
        mod = load("examples/hello_port.py")
        r = sim(mod.build())
        self.assertEqual(bytes(v for _, v in r["out"]).decode(), mod.TEXT)
        self.assertTrue(all(port == 0xE9 for port, _ in r["out"]))
        self.assertEqual(r["x86_scan"], 0, "no loops: nothing to scan")
        self.assertLess(r["x86"], 7000)

    def test_counter(self):
        mod = load("examples/counter.py")
        r = sim(mod.build(lines=120))
        text = bytes(v for _, v in r["out"]).decode()
        self.assertEqual(text, "".join(f"{i:03}\n" for i in range(120)))
        self.assertLess(r["x86"] / 120, 2600, "x86 instructions per line printed")

    def test_counter_carries_through_every_digit(self):
        mod = load("examples/counter.py")
        r = sim(mod.build(lines=255))
        text = bytes(v for _, v in r["out"]).decode()
        self.assertEqual(text, "".join(f"{i:03}\n" for i in range(255)))

    @unittest.skipUnless(HAVE_QEMU, "needs QEMU and nasm")
    def test_examples_in_qemu(self):
        with tempfile.TemporaryDirectory(prefix="cranium-ex-") as tmp:
            hello = load("examples/hello_port.py")
            q = qemu.boot(build.build_image(hello.build().code(), "hello", outdir=tmp))
            self.assertEqual(q.debug_out.decode(), hello.TEXT)
            counter = load("examples/counter.py")
            q = qemu.boot(build.build_image(counter.build(lines=120).code(), "counter", outdir=tmp))
            self.assertEqual(q.debug_out.decode(), "".join(f"{i:03}\n" for i in range(120)))


class BuildTool(unittest.TestCase):
    def test_rejects_a_zero_byte(self):
        with self.assertRaises(build.BuildError):
            build.check_program(b"+\0+")

    def test_rejects_a_program_with_no_room_for_the_halting_zero(self):
        build.check_program(b"+" * 0xFFFF)
        with self.assertRaises(build.BuildError):
            build.check_program(b"+" * 0x10000)

    @unittest.skipUnless(HAVE_QEMU, "needs QEMU and nasm")
    def test_image_layout_and_viewer_files(self):
        with tempfile.TemporaryDirectory(prefix="cranium-img-") as tmp:
            img = build.build_image(b"+-", "x", outdir=tmp, listing={"spans": []})
            data = open(img, "rb").read()
            self.assertEqual(len(data), 512 + 0x10000)
            self.assertEqual(data[510:512], b"\x55\xaa")
            self.assertEqual(data[512:516], b"+-\0\0")
            for ext in (".map", ".bf.json", ".lst.json", ".b"):
                self.assertTrue(os.path.isfile(os.path.join(tmp, "x" + ext)), ext)
            self.assertIn("bf_fetch", open(os.path.join(tmp, "x.map")).read())

    @unittest.skipUnless(HAVE_QEMU, "needs QEMU and nasm")
    def test_disk_tail(self):
        """Sectors after the 64 KiB program (ISSUES 1.1.2.3): appended as given; the program part
        and the boot sector are as without them; a tail that is not whole sectors is refused."""
        with tempfile.TemporaryDirectory(prefix="cranium-img-") as tmp:
            plain = open(build.build_image(b"+-", "x", outdir=tmp), "rb").read()
            tail = bytes(range(256)) * 4
            data = open(build.build_image(b"+-", "y", outdir=tmp, tail=tail), "rb").read()
            self.assertEqual(data, plain + tail)
            self.assertEqual(len(data), 131 * 512)
            with self.assertRaises(build.BuildError):
                build.build_image(b"+-", "z", outdir=tmp, tail=b"\1" * 100)


if __name__ == "__main__":
    unittest.main()
