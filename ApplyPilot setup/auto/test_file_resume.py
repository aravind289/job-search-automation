"""Filing a tailored resume after submission (auto/file_resume.py): moved out of ready/, named with the company."""
import tempfile
import unittest
from pathlib import Path

import file_resume as fr


class FileResume(unittest.TestCase):
    def test_moves_a_waiting_tailored_resume(self):
        with tempfile.TemporaryDirectory() as d:
            ready = Path(d) / "ready"
            ready.mkdir()
            (ready / "x.pdf").write_text("pdf")
            (ready / "x.txt").write_text("txt")
            new = Path(fr.file_resume(str(ready / "x.pdf"), "Acme, Inc.", "Backend Engineer", "2026-12-07", ready))
            self.assertEqual(new.parent, Path(d).resolve())
            self.assertTrue(new.name.endswith("_Acme-Inc_Backend-Engineer_2026-12-07.pdf"), new.name)
            self.assertTrue(new.exists() and new.with_suffix(".txt").exists())
            self.assertFalse((ready / "x.pdf").exists())

    def test_same_company_and_title_twice(self):
        with tempfile.TemporaryDirectory() as d:
            ready = Path(d) / "ready"
            ready.mkdir()
            (ready / "a.pdf").write_text("1")
            (ready / "b.pdf").write_text("2")
            one = fr.file_resume(str(ready / "a.pdf"), "Acme", "SWE", "2026-12-07", ready)
            two = fr.file_resume(str(ready / "b.pdf"), "Acme", "SWE", "2026-12-07", ready)
            self.assertNotEqual(one, two)
            self.assertTrue(two.endswith("_2.pdf"))

    def test_base_resume_is_left_alone(self):
        with tempfile.TemporaryDirectory() as d:
            ready = Path(d) / "ready"
            ready.mkdir()
            base = Path(d) / "resume.pdf"
            base.write_text("pdf")
            self.assertEqual(fr.file_resume(str(base), "Acme", "SWE", "2026-12-07", ready), str(base))
            self.assertTrue(base.exists())
            self.assertEqual(fr.file_resume("", "Acme", "SWE", "2026-12-07", ready), "")


if __name__ == "__main__":
    unittest.main()
