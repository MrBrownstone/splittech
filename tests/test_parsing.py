from pathlib import Path
import tempfile
import unittest

from splittech.cli import parse_segments_file, parse_timestamp, safe_filename


class ParseTimestampTests(unittest.TestCase):
    def test_seconds_only(self) -> None:
        self.assertEqual(parse_timestamp("84"), 84.0)

    def test_mm_ss(self) -> None:
        self.assertEqual(parse_timestamp("1:24"), 84.0)

    def test_hh_mm_ss(self) -> None:
        self.assertEqual(parse_timestamp("01:02:03.5"), 3723.5)

    def test_invalid(self) -> None:
        with self.assertRaises(ValueError):
            parse_timestamp("1m24s")


class SegmentParsingTests(unittest.TestCase):
    def test_text_arrow_format(self) -> None:
        content = """
        # comment
        1:24 -> 3:45 -> crucifix choke
        3:52 -> 4:24 -> canto choke
        """.strip()
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "segments.txt"
            path.write_text(content, encoding="utf-8")
            segments = parse_segments_file(path)
        self.assertEqual(len(segments), 2)
        self.assertEqual(segments[0].name, "crucifix choke")
        self.assertEqual(segments[0].start, 84.0)
        self.assertEqual(segments[0].end, 225.0)

    def test_csv_name_start_end(self) -> None:
        content = "name,start,end\ncrucifix choke,1:24,3:45\n"
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "segments.csv"
            path.write_text(content, encoding="utf-8")
            segments = parse_segments_file(path)
        self.assertEqual(len(segments), 1)
        self.assertEqual(segments[0].name, "crucifix choke")
        self.assertEqual(segments[0].start, 84.0)
        self.assertEqual(segments[0].end, 225.0)


class FilenameTests(unittest.TestCase):
    def test_sanitize(self) -> None:
        self.assertEqual(safe_filename("Crucifix / choke!", index=1), "Crucifix_choke")

    def test_fallback(self) -> None:
        self.assertEqual(safe_filename("!!!", index=3), "clip_03")


if __name__ == "__main__":
    unittest.main()

