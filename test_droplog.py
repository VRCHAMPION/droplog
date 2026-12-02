import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import droplog


class CaptureTests(unittest.TestCase):
    header = {
        "schema": "droplog.v1", "started": "2026-12-02T00:00:00.000Z",
        "interval": 2, "host": "example.com",
    }
    row = {
        "timestamp": "2026-12-02T00:00:02.000Z", "elapsed": 2,
        "wifi": "up", "gateway": "up", "https": "down", "http": None,
    }

    def test_truncated_final_sample_preserves_the_rest(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "capture.ndjson"
            with path.open("w", encoding="utf-8") as stream:
                droplog.write_row(stream, self.header)
                droplog.write_row(stream, self.row)
                stream.write('{"timestamp":')
            capture = droplog.load_capture(path)
            self.assertEqual(capture["samples"], [self.row])
            self.assertTrue(droplog.create_report(path).is_file())

    def test_report_embeds_capture_as_data(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "capture.ndjson"
            altered = {**self.header, "host": "</script><script>alert(1)</script>"}
            with path.open("w", encoding="utf-8") as stream:
                droplog.write_row(stream, altered)
            html = droplog.create_report(path).read_text(encoding="utf-8")
            content = html.split('<script id="capture" type="application/json">', 1)[1].split("</script>", 1)[0]
            self.assertEqual(json.loads(content)["meta"], altered)
            self.assertNotIn("</script>", content)


if __name__ == "__main__":
    unittest.main()
