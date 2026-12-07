"""Stdlib regression tests for the verifier's interval wrapper.

The fake backend is an exact Fraction interval model.  It tests the wrapper
contract without pretending to replace the required python-flint integration
run against a released certificate.
"""
from fractions import Fraction
import hashlib
import io
import json
from contextlib import redirect_stdout
from tempfile import TemporaryDirectory
from importlib.util import module_from_spec, spec_from_file_location
from math import isqrt
from pathlib import Path
from types import ModuleType, SimpleNamespace
import sys
import unittest
from unittest.mock import patch


class FakeArb:
    """Small exact interval backend matching the Arb methods used by Iv."""

    def __init__(self, value, rad=None):
        if isinstance(value, FakeArb) and rad is None:
            self.lo, self.hi = value.lo, value.hi
        elif rad is not None:
            mid, radius = Fraction(value), Fraction(rad)
            self.lo, self.hi = mid - radius, mid + radius
        elif isinstance(value, (int, Fraction, str)):
            if isinstance(value, str) and ("+/-" in value or "±" in value):
                sep = "+/-" if "+/-" in value else "±"
                mid_text, radius_text = value.split(sep, 1)
                mid, radius = Fraction(mid_text.strip()), Fraction(radius_text.strip())
                self.lo, self.hi = mid - radius, mid + radius
            else:
                q = Fraction(value)
                self.lo = self.hi = q
        else:
            raise TypeError(f"unsupported FakeArb input: {type(value).__name__}")

    @classmethod
    def from_bounds(cls, lo, hi):
        obj = cls.__new__(cls)
        obj.lo, obj.hi = Fraction(lo), Fraction(hi)
        return obj

    def lower(self):
        return self.from_bounds(self.lo, self.lo)

    def upper(self):
        return self.from_bounds(self.hi, self.hi)

    def union(self, other):
        other = FakeArb(other)
        return self.from_bounds(min(self.lo, other.lo), max(self.hi, other.hi))

    def __add__(self, other):
        other = FakeArb(other)
        return self.from_bounds(self.lo + other.lo, self.hi + other.hi)

    def __sub__(self, other):
        other = FakeArb(other)
        return self.from_bounds(self.lo - other.hi, self.hi - other.lo)

    def __rsub__(self, other):
        return FakeArb(other).__sub__(self)

    def __abs__(self):
        if self.lo <= 0 <= self.hi:
            return self.from_bounds(Fraction(0), max(abs(self.lo), abs(self.hi)))
        values = (abs(self.lo), abs(self.hi))
        return self.from_bounds(min(values), max(values))

    def abs_upper(self):
        bound = max(abs(self.lo), abs(self.hi))
        return self.from_bounds(bound, bound)

    def __mul__(self, other):
        other = FakeArb(other)
        products = (
            self.lo * other.lo, self.lo * other.hi,
            self.hi * other.lo, self.hi * other.hi,
        )
        return self.from_bounds(min(products), max(products))

    def sqrt(self):
        if self.lo < 0:
            raise ValueError("sqrt interval is not nonnegative")

        def bounds(q):
            scale = 1 << 128
            n = isqrt((q.numerator * scale * scale) // q.denominator)
            low = Fraction(n, scale)
            high = low if low * low == q else Fraction(n + 1, scale)
            return low, high

        low, _ = bounds(self.lo)
        _, high = bounds(self.hi)
        return self.from_bounds(low, high)

    def is_finite(self):
        return True

    def __lt__(self, other):
        other = FakeArb(other)
        return self.hi < other.lo

    def __le__(self, other):
        other = FakeArb(other)
        return self.hi <= other.lo

    def __gt__(self, other):
        other = FakeArb(other)
        return self.lo > other.hi

    def __ge__(self, other):
        other = FakeArb(other)
        return self.lo >= other.hi

    def __eq__(self, other):
        if not isinstance(other, FakeArb):
            try:
                other = FakeArb(other)
            except Exception:
                return False
        return self.lo == other.lo and self.hi == other.hi

    def __ne__(self, other):
        return not self.__eq__(other)

    def is_exact(self):
        return self.lo == self.hi

    def __float__(self):
        return float((self.lo + self.hi) / 2)

    def __str__(self):
        if self.lo == self.hi:
            return str(self.lo)
        return f"[{self.lo}, {self.hi}]"

    __repr__ = __str__


fake_flint = ModuleType("flint")
fake_flint.arb = FakeArb
fake_flint.ctx = SimpleNamespace(prec=128)

HERE = Path(__file__).resolve().parent
SPEC = spec_from_file_location("verifier_under_test", HERE / "verify_certificate.py")
VERIFIER = module_from_spec(SPEC)
sys.modules[SPEC.name] = VERIFIER
with patch.dict(sys.modules, {"flint": fake_flint}):
    SPEC.loader.exec_module(VERIFIER)


class IntervalSemanticsTests(unittest.TestCase):
    def test_exact_decimal_interval_equality_uses_rationals(self):
        a = VERIFIER.Iv("[0.78, 0.78]")
        b = VERIFIER.Iv("[0.780, 0.780]")
        self.assertTrue(a == b)
        self.assertTrue(VERIFIER.Iv("[0.78, 0.79]") == VERIFIER.Iv("[0.780, 0.790]"))
        self.assertFalse(VERIFIER.Iv("[0.78, 0.79]").same_exact_point(
            VERIFIER.Iv("[0.78, 0.79]")
        ))

    def test_interval_equality_is_reflexive_and_compares_enclosures(self):
        a = VERIFIER.Iv(FakeArb(Fraction("1"), Fraction("0.1")))
        b = VERIFIER.Iv(FakeArb(Fraction("1"), Fraction("0.1")))
        narrower = VERIFIER.Iv("[0.95, 1.05]")
        self.assertEqual(a, a)
        self.assertEqual(a, b)
        self.assertFalse(a != b)
        self.assertNotEqual(a, narrower)
        self.assertFalse(a.same_exact_point(b))
        self.assertFalse(a.provably_disjoint(1))

    def test_distinct_high_precision_points_do_not_collapse_to_float(self):
        a = VERIFIER.Iv("1")
        b = VERIFIER.Iv("1.000000000000000000000000000001")
        self.assertEqual(float(a.lo), float(b.lo))
        self.assertFalse(a == b)
        self.assertTrue(a != b)

    def test_inequality_operator_is_complement_and_disjointness_is_explicit(self):
        overlaps_one = VERIFIER.Iv("[1 +/- 0.1, 1 +/- 0.1]")
        lies_above_one = VERIFIER.Iv("[2 +/- 0.1, 2 +/- 0.1]")
        self.assertTrue(overlaps_one != 1)
        self.assertFalse(overlaps_one == 1)
        self.assertFalse(overlaps_one.provably_disjoint(1))
        self.assertTrue(lies_above_one != 1)
        self.assertTrue(lies_above_one.provably_disjoint(1))

    def test_explicit_comparison_predicates(self):
        point = VERIFIER.Iv("1")
        same_point = VERIFIER.Iv("1.0")
        overlap = VERIFIER.Iv("[0.9, 1.1]")
        separated = VERIFIER.Iv("[1.9, 2.1]")
        self.assertTrue(point.same_exact_point(same_point))
        self.assertFalse(overlap.same_exact_point(1))
        self.assertFalse(overlap.provably_disjoint(1))
        self.assertTrue(separated.provably_disjoint(1))

    def test_b4_nonzero_condition_uses_explicit_disjointness(self):
        cert = {
            "w": "1",
            "w_star": "1.0",
            "omega": "1",
            "M": "1",
            "d_j": ["1"],
            "V_invertible": True,
            "S_max": "1",
            "S": {"mode-a": "0.5"},
        }
        result = VERIFIER.b4_signs_weights(cert)
        self.assertTrue(result.passed, result.detail)

    def test_b4_rejects_dj_enclosure_that_contains_zero(self):
        cert = {
            "w": "1",
            "w_star": "1",
            "omega": "1",
            "M": "1",
            "d_j": ["0 +/- 1"],
            "V_invertible": True,
            "S_max": "1",
            "S": {"mode-a": "0.5"},
        }
        result = VERIFIER.b4_signs_weights(cert)
        self.assertFalse(result.passed)

    def test_multiplication_uses_a_hull_not_undecidable_min_max(self):
        a = VERIFIER.Iv(FakeArb(0, 1), FakeArb(2, 1))  # enclosure [-1, 3]
        product = a * a
        self.assertLessEqual(product.lo, FakeArb(-3))
        self.assertGreaterEqual(product.hi, FakeArb(9))

    def test_addition_encloses_uncertain_endpoint_values(self):
        a = VERIFIER.Iv(FakeArb(0, 1), FakeArb(2, 1))
        result = a + a
        self.assertLessEqual(result.lo, FakeArb(-2))
        self.assertGreaterEqual(result.hi, FakeArb(6))

    def test_sqrt_preserves_outward_enclosure(self):
        result = VERIFIER.Iv("[4, 9]").sqrt()
        self.assertLessEqual(result.lo, FakeArb(2))
        self.assertGreaterEqual(result.hi, FakeArb(3))

    def test_reversed_interval_is_rejected(self):
        with self.assertRaises(ValueError):
            VERIFIER.Iv("[2, 1]")

    def test_binary_float_input_is_rejected(self):
        with self.assertRaises(TypeError):
            VERIFIER.Iv(0.1)

    def test_signs_weights_accepts_exact_decimal_point_identity(self):
        cert = {
            "w": "[0.78, 0.78]",
            "w_star": "[0.780, 0.780]",
            "omega": "[1.0, 2.0]",
            "M": "[1.0, 2.0]",
            "d_j": ["[1.0, 2.0]"],
            "V_invertible": True,
            "S_max": "[1.0, 2.0]",
            "S": {"0": "[0.35, 0.37]"},
        }
        self.assertTrue(VERIFIER.b4_signs_weights(cert).passed)

    def test_signs_weights_rejects_dj_enclosure_containing_zero(self):
        cert = {
            "w": "[0.78, 0.78]",
            "w_star": "[0.78, 0.78]",
            "omega": "[1.0, 2.0]",
            "M": "[1.0, 2.0]",
            "d_j": ["[-0.1, 0.1]"],
            "V_invertible": True,
            "S_max": "[1.0, 2.0]",
            "S": {"0": "[0.35, 0.37]"},
        }
        self.assertFalse(VERIFIER.b4_signs_weights(cert).passed)

    def test_signs_weights_does_not_accept_identical_nonpoint_enclosures_as_equality(self):
        cert = {
            "w": "[0.78, 0.79]",
            "w_star": "[0.78, 0.79]",
            "omega": "[1.0, 2.0]",
            "M": "[1.0, 2.0]",
            "d_j": ["[1.0, 2.0]"],
            "V_invertible": True,
            "S_max": "[1.0, 2.0]",
            "S": {"0": "[0.35, 0.37]"},
        }
        self.assertFalse(VERIFIER.b4_signs_weights(cert).passed)


    def test_check_result_defaults_to_proof_bearing(self):
        result = VERIFIER.CheckResult(True, "interval arithmetic", "test")
        self.assertTrue(result.passed)
        self.assertTrue(result.verified)

    def test_b4_norm_bounds_are_proof_bearing(self):
        cert = {
            "c_w": "1", "w_star": "1",
            "n_inf_0": "0", "n_2_0": "0", "n_inf_1": "0",
            "n_3_1": "0", "n_3_r": "0", "s_minus": "0",
            "c_r": "1", "c_prime_3": "1", "c_dprime_3": "1",
        }
        result = VERIFIER.b4_norm_bounds(cert)
        self.assertTrue(result.passed, result.detail)
        self.assertTrue(result.verified)

    def test_adjoint_bounds_accept_only_documented_norm_labels(self):
        cert = {
            "w_star": "1",
            "c_w": "1",
            "adjoint_fields": [
                {"n_psi": "1", "a_tilde_j": "4", "norm": "L3"},
                {"n_psi": "1", "a_tilde_j": "2", "norm": "L2"},
            ],
        }
        result = VERIFIER.b4_adjoint_bounds(cert)
        self.assertTrue(result.passed, result.detail)
        self.assertTrue(result.verified)

    def test_signs_weights_input_invertibility_is_unverified(self):
        cert = {
            "w": "1", "w_star": "1", "omega": "1", "M": "1",
            "d_j": ["1"], "V_invertible": True, "S_max": "1",
            "S": {"0": "1"},
        }
        result = VERIFIER.b4_signs_weights(cert)
        self.assertTrue(result.passed, result.detail)
        self.assertFalse(result.verified)

    def test_adjoint_bounds_reject_unknown_norm_label(self):
        cert = {
            "w_star": "1",
            "c_w": "1",
            "adjoint_fields": [{"n_psi": "0", "a_tilde_j": "1", "norm": "L4"}],
        }
        result = VERIFIER.b4_adjoint_bounds(cert)
        self.assertFalse(result.passed)
        self.assertEqual(result.evidence, "invalid norm label")



class IntervalMatrixInvertibilityTests(unittest.TestCase):
    def test_identity_matrix_has_exact_neumann_certificate(self):
        result = VERIFIER.check_interval_matrix_invertibility(
            [["1", "0"], ["0", "1"]],
            [["1", "0"], ["0", "1"]],
        )
        self.assertTrue(result.passed)
        self.assertTrue(result.verified)

    def test_diagonal_matrix_with_rational_preconditioner(self):
        result = VERIFIER.check_interval_matrix_invertibility(
            [["2", "0"], ["0", "3"]],
            [["1/2", "0"], ["0", "1/3"]],
        )
        self.assertTrue(result.passed)
        self.assertTrue(result.verified)

    def test_small_interval_perturbation_is_certified(self):
        result = VERIFIER.check_interval_matrix_invertibility(
            [["[0.99,1.01]", "[0,0.005]"],
             ["[-0.005,0.005]", "[0.99,1.01]"]],
            [["1", "0"], ["0", "1"]],
        )
        self.assertTrue(result.passed)

    def test_singular_matrix_fails_strict_neumann_bound(self):
        result = VERIFIER.check_interval_matrix_invertibility(
            [["1", "1"], ["1", "1"]],
            [["1", "0"], ["0", "1"]],
        )
        self.assertFalse(result.passed)

    def test_preconditioner_must_be_exact(self):
        result = VERIFIER.check_interval_matrix_invertibility(
            [["1"]],
            [["[0.9,1.1]"]],
        )
        self.assertFalse(result.passed)

    def test_matrix_shapes_must_match_and_be_square(self):
        result = VERIFIER.check_interval_matrix_invertibility(
            [["1", "0"]],
            [["1", "0"]],
        )
        self.assertFalse(result.passed)


    def test_neumann_strict_boundary_requires_norm_strictly_below_one(self):
        equal_to_one = VERIFIER.check_interval_matrix_invertibility(
            [["2"]], [["1"]]
        )
        below_one = VERIFIER.check_interval_matrix_invertibility(
            [["1.999"]], [["1"]]
        )
        above_one = VERIFIER.check_interval_matrix_invertibility(
            [["2.001"]], [["1"]]
        )
        self.assertFalse(equal_to_one.passed)
        self.assertTrue(below_one.passed)
        self.assertTrue(below_one.verified)
        self.assertFalse(above_one.passed)

    def test_neumann_interval_crossing_strict_boundary_is_rejected(self):
        result = VERIFIER.check_interval_matrix_invertibility(
            [["[1.999, 2.001]"]], [["1"]]
        )
        self.assertFalse(result.passed)


class VMatrixCompanionProofTests(unittest.TestCase):
    def _certificate(self):
        return {
            "w": "1",
            "w_star": "1",
            "omega": "1",
            "M": "1",
            "d_j": ["1", "1"],
            "S_max": "1",
            "S": {"0": "1"},
        }

    def _proof(self):
        return {
            "schema_version": "appendix-b-v-matrix-proof.v1",
            "source_certificate_sha256": "0" * 64,
            "V_matrix": [
                ["[0.99,1.01]", "[0,0.005]"],
                ["[-0.005,0.005]", "[0.99,1.01]"],
            ],
            "V_preconditioner": [["1", "0"], ["0", "1"]],
        }

    def test_b4_uses_matrix_proof_without_legacy_boolean(self):
        result = VERIFIER.b4_signs_weights(self._certificate(), self._proof())
        self.assertTrue(result.passed, result.detail)
        self.assertTrue(result.verified)
        self.assertIn("interval Neumann residual", result.evidence)

    def test_b4_rejects_conflicting_legacy_false_flag(self):
        cert = self._certificate()
        cert["V_invertible"] = False
        result = VERIFIER.b4_signs_weights(cert, self._proof())
        self.assertFalse(result.passed)
        self.assertFalse(result.verified)

    def test_b4_rejects_partial_embedded_matrix_proof(self):
        cert = self._certificate()
        cert["V_matrix"] = [["1", "0"], ["0", "1"]]
        cert["V_invertible"] = True
        result = VERIFIER.b4_signs_weights(cert)
        self.assertFalse(result.passed)

    def test_b4_requires_dj_length_to_match_matrix_order(self):
        cert = self._certificate()
        cert["d_j"] = ["1"]
        result = VERIFIER.b4_signs_weights(cert, self._proof())
        self.assertFalse(result.passed)

    def test_b4_rejects_singular_matrix_proof(self):
        cert = self._certificate()
        proof = self._proof()
        proof["V_matrix"] = [["1", "1"], ["1", "1"]]
        proof["V_preconditioner"] = [["1", "0"], ["0", "1"]]
        result = VERIFIER.b4_signs_weights(cert, proof)
        self.assertFalse(result.passed)

    def test_companion_proof_checks_source_certificate_hash(self):
        with TemporaryDirectory() as directory:
            certificate_path = Path(directory) / "certificate.json"
            proof_path = Path(directory) / "v-matrix-proof.json"
            source = b'{"d_j":["1","1"]}\n'
            certificate_path.write_bytes(source)
            proof = self._proof()
            proof["source_certificate_sha256"] = hashlib.sha256(source).hexdigest()
            proof_path.write_text(json.dumps(proof), encoding="utf-8")
            loaded = VERIFIER.load_v_matrix_proof(
                proof_path, hashlib.sha256(source).hexdigest()
            )
            self.assertEqual(loaded["V_matrix"], proof["V_matrix"])
            proof["source_certificate_sha256"] = "0" * 64
            proof_path.write_text(json.dumps(proof), encoding="utf-8")
            with self.assertRaises(ValueError):
                VERIFIER.load_v_matrix_proof(
                    proof_path, hashlib.sha256(source).hexdigest()
                )

    def test_run_consumes_sha_bound_companion_proof(self):
        with TemporaryDirectory() as directory:
            certificate_path = Path(directory) / "certificate.json"
            proof_path = Path(directory) / "v-matrix-proof.json"
            certificate = self._certificate()
            source = json.dumps(certificate, sort_keys=True).encode("utf-8")
            certificate_path.write_bytes(source)
            proof = self._proof()
            proof["source_certificate_sha256"] = hashlib.sha256(source).hexdigest()
            proof_path.write_text(json.dumps(proof), encoding="utf-8")
            checks = [("B4 signs weights", VERIFIER.b4_signs_weights)]
            with patch.object(VERIFIER, "CHECKS", checks):
                with redirect_stdout(io.StringIO()):
                    passed = VERIFIER.run(
                        str(certificate_path),
                        "full",
                        True,
                        str(proof_path),
                    )
            self.assertTrue(passed)


if __name__ == "__main__":
    unittest.main(verbosity=2)
