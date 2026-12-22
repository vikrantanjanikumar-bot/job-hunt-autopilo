import errno
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tools import alert_import


class AlertImportSafeSaveTests(unittest.TestCase):
    def test_write_json_retries_permission_error(self):
        with tempfile.TemporaryDirectory() as d:
            target = Path(d) / "alerts.json"
            calls = {"n": 0}
            real_replace = Path.replace

            def flaky_replace(self, dst):
                calls["n"] += 1
                if calls["n"] < 3:
                    raise PermissionError(errno.EACCES, "locked by sync")
                return real_replace(self, dst)

            with patch.object(Path, "replace", flaky_replace), patch.object(alert_import.time, "sleep"):
                alert_import.write_json(target, [{"title": "PM"}])
            self.assertEqual(json.loads(target.read_text(encoding="utf-8")), [{"title": "PM"}])
            self.assertEqual(calls["n"], 3)

    def test_write_json_handles_cross_device_link(self):
        with tempfile.TemporaryDirectory() as d:
            target = Path(d) / "alerts.json"

            def exdev_replace(self, dst):
                raise OSError(errno.EXDEV, "cross-device link")

            with patch.object(Path, "replace", exdev_replace):
                alert_import.write_json(target, [{"title": "PM"}])
            self.assertEqual(json.loads(target.read_text(encoding="utf-8")), [{"title": "PM"}])
