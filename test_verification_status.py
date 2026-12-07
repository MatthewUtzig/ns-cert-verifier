"""Fail-closed reporting for checks that depend on input assertions."""

import contextlib
import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import verify_certificate as verifier


class VerificationStatusTests(unittest.TestCase):
    def _run_with(self, result):
        output = io.StringIO()
        fake_check = lambda cert: result
        with tempfile.TemporaryDirectory() as directory:
            certificate = Path(directory) / "certificate.json"
            certificate.write_text("{}", encoding="utf-8")
            with patch.object(verifier, "load_certificate", return_value={}):
                with patch.object(verifier, "CHECKS", [("synthetic check", fake_check)]):
                    with contextlib.redirect_stdout(output):
                        ok = verifier.run(certificate, skip_hash=True)
        return ok, output.getvalue()

    def test_verified_checks_return_success(self):
        result = verifier.CheckResult(True, "interval arithmetic", "all bounds")
        ok, output = self._run_with(result)
        self.assertTrue(ok)
        self.assertIn("PASS", output)

    def test_input_assertion_is_unverified_and_fails_full_run(self):
        result = verifier.CheckResult(
            True,
            "input assertion",
            "V_invertible is supplied by the certificate",
            verified=False,
        )
        ok, output = self._run_with(result)
        self.assertFalse(ok)
        self.assertIn("UNVERIFIED", output)
        self.assertIn("INCOMPLETE", output)

    def test_failed_check_remains_failure(self):
        result = verifier.CheckResult(False, "interval arithmetic", "bound not proved")
        ok, output = self._run_with(result)
        self.assertFalse(ok)
        self.assertIn("FAIL", output)


if __name__ == "__main__":
    unittest.main()
