"""Exact-rational checks for the B4 V-matrix companion proof."""

import contextlib
import io
import json
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

import rational_interval as ri
import verify_certificate as verifier


NEAR_IDENTITY = [
    ["[0.99,1.01]", "[0,0.005]"],
    ["[-0.005,0.005]", "[0.99,1.01]"],
]
IDENTITY_PRECONDITIONER = [[1, 0], [0, 1]]


class RationalAbsoluteValueTests(unittest.TestCase):
    def test_abs_upper_encloses_negative_mixed_and_positive_intervals(self):
        self.assertEqual(ri.arb("[-2,1]").abs_upper(), ri.RationalBall(0, 2))
        self.assertEqual(ri.arb("[2,3]").abs_upper(), ri.RationalBall(0, 3))
        self.assertEqual(ri.arb("[-3,-2]").abs_upper(), ri.RationalBall(0, 3))


class RationalVMatrixTests(unittest.TestCase):
    def test_neumann_residual_certifies_near_identity_interval_matrix(self):
        with patch.object(verifier, "arb", ri.arb):
            result = verifier.check_interval_matrix_invertibility(
                NEAR_IDENTITY, IDENTITY_PRECONDITIONER, expected_order=2
            )
        self.assertTrue(result.passed)
        self.assertTrue(result.verified)
        self.assertIn("Neumann", result.evidence)

    def test_neumann_residual_does_not_certify_singular_matrix(self):
        singular = [["1", "1"], ["1", "1"]]
        with patch.object(verifier, "arb", ri.arb):
            result = verifier.check_interval_matrix_invertibility(
                singular, IDENTITY_PRECONDITIONER, expected_order=2
            )
        self.assertFalse(result.passed)

    def test_b4_uses_exact_rational_backend_with_sha_bound_companion(self):
        certificate_json = (
            '{"w":1.0,"w_star":1.0,"omega":0.5,"M":1.0,'
            '"d_j":[0.25,0.5],"S_max":1.0,"S":{"mode-a":0.5}}'
        )
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            certificate_path = root / "certificate.json"
            proof_path = root / "v-matrix-proof.json"
            certificate_path.write_text(certificate_json, encoding="utf-8")
            certificate = verifier.load_certificate_json(certificate_path)
            self.assertIsInstance(certificate["w"], Decimal)
            proof = {
                "schema_version": "ns-cert-verifier-v-matrix-proof-v1",
                "source_certificate_sha256": verifier.sha256_file(certificate_path),
                "V_matrix": NEAR_IDENTITY,
                "V_preconditioner": IDENTITY_PRECONDITIONER,
            }
            proof_path.write_text(json.dumps(proof), encoding="utf-8")
            companion = verifier.load_v_matrix_proof(
                proof_path, verifier.sha256_file(certificate_path)
            )
            with patch.object(verifier, "arb", ri.arb):
                result = verifier.b4_signs_weights(certificate, companion)
        self.assertTrue(result.passed)
        self.assertTrue(result.verified)

    def test_full_run_uses_rational_backend_for_b4_matrix_proof(self):
        certificate_json = (
            '{"w":1.0,"w_star":1.0,"omega":0.5,"M":1.0,'
            '"d_j":[0.25,0.5],"S_max":1.0,"S":{"mode-a":0.5}}'
        )
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            certificate_path = root / "certificate.json"
            proof_path = root / "v-matrix-proof.json"
            certificate_path.write_text(certificate_json, encoding="utf-8")
            proof = {
                "schema_version": "ns-cert-verifier-v-matrix-proof-v1",
                "source_certificate_sha256": verifier.sha256_file(certificate_path),
                "V_matrix": NEAR_IDENTITY,
                "V_preconditioner": IDENTITY_PRECONDITIONER,
            }
            proof_path.write_text(json.dumps(proof), encoding="utf-8")
            with (
                patch.object(verifier, "arb", ri.arb),
                patch.object(verifier, "ctx", ri.ctx, create=True),
                patch.object(verifier, "HAVE_FLINT", True),
                patch.object(verifier, "CHECKS", [("B4", verifier.b4_signs_weights)]),
                contextlib.redirect_stdout(io.StringIO()),
            ):
                self.assertTrue(
                    verifier.run(
                        certificate_path,
                        mode="full",
                        skip_hash=True,
                        v_matrix_proof_path=proof_path,
                    )
                )

    def test_companion_loader_rejects_duplicate_keys(self):
        with tempfile.TemporaryDirectory() as directory:
            proof_path = Path(directory) / "duplicate.json"
            proof_path.write_text(
                '{"schema_version":"ns-cert-verifier-v-matrix-proof-v1",'
                '"schema_version":"ns-cert-verifier-v-matrix-proof-v1"}',
                encoding="utf-8",
            )
            with self.assertRaisesRegex(ValueError, "duplicate JSON object key"):
                verifier.load_v_matrix_proof(proof_path, "0" * 64)

    def test_certificate_loader_rejects_non_finite_json_numbers(self):
        with tempfile.TemporaryDirectory() as directory:
            certificate_path = Path(directory) / "non-finite.json"
            certificate_path.write_text('{"w":NaN}', encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "non-finite JSON constant"):
                verifier.load_certificate_json(certificate_path)


if __name__ == "__main__":
    unittest.main()
