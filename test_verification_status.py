"""Fail-closed reporting for checks that depend on input assertions."""

import contextlib
import hashlib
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


class CertificateByteBindingTests(unittest.TestCase):
    def test_run_hashes_and_parses_same_bytes_from_single_read(self):
        payload = b'{"marker":"hashed bytes"}'
        expected = hashlib.sha256(payload).hexdigest()

        def check(cert):
            self.assertEqual(cert, {"marker": "hashed bytes"})
            return verifier.CheckResult(True, "byte snapshot", "parsed payload matches digest")

        with patch.object(verifier, "EXPECTED_HASH", expected):
            with patch.object(verifier, "read_certificate_bytes", return_value=payload) as reader:
                with patch.object(verifier, "CHECKS", [("byte binding", check)]):
                    with contextlib.redirect_stdout(io.StringIO()):
                        ok = verifier.run(Path("unused-certificate.json"))

        self.assertTrue(ok)
        reader.assert_called_once_with(Path("unused-certificate.json"))

    def test_hash_mismatch_stops_before_parsing(self):
        payload = b'{"marker":"untrusted"}'
        with patch.object(verifier, "EXPECTED_HASH", "0" * 64):
            with patch.object(verifier, "read_certificate_bytes", return_value=payload):
                with patch.object(verifier, "load_certificate", side_effect=AssertionError("must not parse")) as loader:
                    with contextlib.redirect_stdout(io.StringIO()):
                        ok = verifier.run(Path("unused-certificate.json"))

        self.assertFalse(ok)
        loader.assert_not_called()

    def test_full_run_fails_closed_when_no_checks_are_registered(self):
        with patch.object(verifier, "read_certificate_bytes", return_value=b"{}"):
            with patch.object(verifier, "load_certificate", return_value={}):
                with patch.object(verifier, "CHECKS", []):
                    output = io.StringIO()
                    with contextlib.redirect_stdout(output):
                        ok = verifier.run(Path("unused-certificate.json"), skip_hash=True)

        self.assertFalse(ok)
        self.assertIn("no Appendix B verification checks are registered", output.getvalue())


if __name__ == "__main__":
    unittest.main()
