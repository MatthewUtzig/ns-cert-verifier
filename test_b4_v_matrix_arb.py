"""Real python-flint integration tests for the B4 V-matrix proof path."""
import pytest

import verify_certificate as verifier


pytestmark = pytest.mark.skipif(
    not verifier.HAVE_FLINT, reason="python-flint is not installed"
)


def base_certificate():
    return {
        "w": "1",
        "w_star": "1",
        "omega": "1",
        "M": "1",
        "d_j": ["1", "1"],
        "S_max": "1",
        "S": {"0": "1"},
    }


def valid_proof():
    return {
        "V_matrix": [
            ["[0.99,1.01]", "[0,0.005]"],
            ["[-0.005,0.005]", "[0.99,1.01]"],
        ],
        "V_preconditioner": [["1", "0"], ["0", "1"]],
    }


def test_b4_accepts_interval_matrix_proof():
    result = verifier.b4_signs_weights(base_certificate(), valid_proof())
    assert result.passed
    assert result.verified
    assert "interval Neumann residual" in result.evidence


def test_b4_keeps_boolean_only_unverified():
    certificate = base_certificate()
    certificate["V_invertible"] = True
    result = verifier.b4_signs_weights(certificate)
    assert result.passed
    assert not result.verified


def test_b4_rejects_singular_matrix_box():
    proof = valid_proof()
    proof["V_matrix"] = [["1", "1"], ["1", "1"]]
    proof["V_preconditioner"] = [["1", "0"], ["0", "1"]]
    result = verifier.b4_signs_weights(base_certificate(), proof)
    assert not result.passed
