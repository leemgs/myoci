"""Regression tests for script/*.sh using fake `oci`/`mail` commands.

The scripts are copied into a temporary directory and the hard-coded PATH /
environment-file lines are pointed at the fakes, so no real OCI request or
e-mail is ever made. Run with: python3 -m pytest -q tests
"""
import json
import os
import re
import shutil
import stat
import subprocess
import tempfile
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT_SRC = os.path.join(REPO, "script")


def _write_exec(path, body):
    with open(path, "w", encoding="utf-8") as f:
        f.write(body)
    os.chmod(path, os.stat(path).st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)


class ScriptTestCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp)
        self.script_dir = os.path.join(self.tmp, "script")
        self.docs_dir = os.path.join(self.tmp, "docs")
        self.bin_dir = os.path.join(self.tmp, "bin")
        for d in (self.script_dir, self.docs_dir, self.bin_dir):
            os.makedirs(d)
        # A `mail` that must never be reached in these tests.
        _write_exec(os.path.join(self.bin_dir, "mail"), "#!/bin/sh\necho called >\"$0.called\"\nexit 1\n")

    def copy_script(self, name, replacements):
        with open(os.path.join(SCRIPT_SRC, name), encoding="utf-8") as f:
            text = f.read()
        for pattern, repl in replacements:
            text, n = re.subn(pattern, lambda _m: repl, text, count=1, flags=re.M)
            self.assertEqual(n, 1, pattern)
        dst = os.path.join(self.script_dir, name)
        _write_exec(dst, text)
        return dst

    def fake_path_line(self):
        return 'export PATH="%s:/usr/bin:/bin"' % self.bin_dir


class AddArmInstanceBackoffTest(ScriptTestCase):
    def test_429_publishes_new_backoff_level_and_retry_time(self):
        _write_exec(
            os.path.join(self.bin_dir, "oci"),
            "#!/bin/sh\necho 'ServiceError: {\"status\": 429, \"code\": \"TooManyRequests\"}'\n",
        )
        script = self.copy_script(
            "add-arm-instance.sh", [(r'^export PATH=.*$', self.fake_path_line())]
        )
        proc = subprocess.run(["bash", script], capture_output=True, text=True, timeout=60)
        self.assertEqual(proc.returncode, 0, proc.stderr)

        with open(os.path.join(self.docs_dir, "arm-launch-status.json"), encoding="utf-8") as f:
            status = json.load(f)
        self.assertEqual(status["status"], "THROTTLED")
        self.assertEqual(status["backoffLevel"], 1)
        self.assertIsNotNone(status["nextRetryAt"])

        with open(os.path.join(self.script_dir, "data", "add-arm-instance.state"), encoding="utf-8") as f:
            self.assertIn("BACKOFF_LEVEL=1", f.read())
        self.assertFalse(os.path.exists(os.path.join(self.bin_dir, "mail.called")))

    def test_capacity_shortage_after_backoff_clears_retry_time(self):
        _write_exec(
            os.path.join(self.bin_dir, "oci"),
            "#!/bin/sh\necho 'ServiceError: Out of host capacity.'\n",
        )
        script = self.copy_script(
            "add-arm-instance.sh",
            [
                (r'^export PATH=.*$', self.fake_path_line()),
                (r'^FAULT_DOMAINS=.*$', 'FAULT_DOMAINS=("FAULT-DOMAIN-1")'),
            ],
        )
        data_dir = os.path.join(self.script_dir, "data")
        os.makedirs(data_dir)
        # An expired backoff window left over from an earlier 429.
        with open(os.path.join(data_dir, "add-arm-instance.state"), "w", encoding="utf-8") as f:
            f.write("BACKOFF_LEVEL=2\nBACKOFF_UNTIL=1\n")
        proc = subprocess.run(["bash", script], capture_output=True, text=True, timeout=60)
        self.assertEqual(proc.returncode, 0, proc.stderr)

        with open(os.path.join(self.docs_dir, "arm-launch-status.json"), encoding="utf-8") as f:
            status = json.load(f)
        self.assertEqual(status["status"], "CAPACITY_SHORTAGE")
        self.assertEqual(status["backoffLevel"], 0)
        self.assertIsNone(status["nextRetryAt"])


class UpdateInstanceInfoTest(ScriptTestCase):
    def run_update(self, oci_output):
        oci = os.path.join(self.bin_dir, "oci")
        _write_exec(oci, "#!/bin/sh\nprintf '%s' '" + oci_output + "'\n")
        out_file = os.path.join(self.docs_dir, "instance-info.json")
        env_file = os.path.join(self.tmp, "environment")
        with open(env_file, "w", encoding="utf-8") as f:
            f.write(
                'OCI_CLI_BIN="%s"\nOCI_REGION="test-region-1"\nOCI_COMPARTMENT_ID="test"\n'
                'OCI_INSTANCE_INFO_FILE="%s"\n' % (oci, out_file)
            )
        script = self.copy_script(
            "update-instance-info.sh", [(r'^ENV_FILE=.*$', 'ENV_FILE="%s"' % env_file)]
        )
        proc = subprocess.run(["bash", script], capture_output=True, text=True, timeout=60)
        return proc, out_file

    def test_valid_listing_is_written(self):
        listing = '{"data": [{"display-name": "a", "lifecycle-state": "RUNNING"}, {"lifecycle-state": "TERMINATED"}]}'
        proc, out_file = self.run_update(listing)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        with open(out_file, encoding="utf-8") as f:
            payload = json.load(f)
        self.assertEqual([i["displayName"] for i in payload["instances"]], ["a"])

    def test_unparsable_listing_fails_instead_of_reporting_success(self):
        proc, out_file = self.run_update("not json")
        self.assertNotEqual(proc.returncode, 0)
        self.assertNotIn("갱신 완료", proc.stdout)
        self.assertFalse(os.path.exists(out_file))


if __name__ == "__main__":
    unittest.main()
