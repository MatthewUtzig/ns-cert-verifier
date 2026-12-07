"""Direct python-flint integration tests for Iv interval semantics."""
import importlib.util
import pathlib
import sys

import pytest

HERE = pathlib.Path(__file__).parent
_spec = importlib.util.spec_from_file_location("v", HERE / "verify_certificate.py")
v = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = v
_spec.loader.exec_module(v)

try:
    from flint import arb, ctx
except ImportError:
    pytest.skip("python-flint not installed", allow_module_level=True)


def test_constructor_preserves_distinct_endpoints():
    a = v.Iv(arb(1), arb(2))
    assert not (a.lo == a.hi), f"constructor collapsed to [{a.lo},{a.hi}]"
    assert a.lo <= arb(1)
    assert a.hi >= arb(2)


def test_constructor_point_interval():
    a = v.Iv(arb(5))
    assert a.lo == a.hi


def test_addition_nonpoint():
    a = v.Iv(arb(1), arb(2))
    b = v.Iv(arb(3), arb(4))
    c = a + b
    assert not (c.lo == c.hi), f"addition collapsed to [{c.lo},{c.hi}]"
    assert c.lo <= arb(4)
    assert c.hi >= arb(6)


def test_multiplication_nonpoint():
    a = v.Iv(arb(2), arb(3))
    b = v.Iv(arb(4), arb(5))
    c = a * b
    assert not (c.lo == c.hi), f"multiplication collapsed to [{c.lo},{c.hi}]"
    assert c.lo <= arb(8)
    assert c.hi >= arb(15)


def test_sqrt_nonpoint():
    a = v.Iv(arb(4), arb(9))
    c = a.sqrt()
    assert not (c.lo == c.hi), f"sqrt collapsed to [{c.lo},{c.hi}]"
    assert c.lo <= arb(2)
    assert c.hi >= arb(3)


def test_exact_decimal_interval_equality_uses_rational_inputs():
    assert v.Iv("[0.78, 0.78]") == v.Iv("[0.780, 0.780]")
    assert v.Iv("[0.78, 0.79]") == v.Iv("[0.780, 0.790]")
    assert not v.Iv("[0.78, 0.79]").same_exact_point(v.Iv("[0.78, 0.79]"))


def test_interval_equality_is_reflexive_and_compares_enclosures():
    a = v.Iv(arb("1 +/- 0.1"))
    b = v.Iv(arb("1 +/- 0.1"))
    narrower = v.Iv("[0.95, 1.05]")
    assert a == a
    assert a == b
    assert a != narrower
    assert not a.same_exact_point(b)
    assert not a.provably_disjoint(1)


def test_distinct_high_precision_points_do_not_collapse_to_float():
    ctx.prec = 256
    a = v.Iv("1")
    b = v.Iv("1.000000000000000000000000000001")
    assert not (a == b)
    assert a != b


def test_string_interval_inequality_uses_complement_and_explicit_disjointness():
    overlapping = v.Iv("[0.9, 1.1]")
    assert not (overlapping == 1)
    assert overlapping != 1
    assert not overlapping.provably_disjoint(1)

    separated = v.Iv("[1.9, 2.1]")
    assert separated != 1
    assert separated.provably_disjoint(1)


def test_multiplication_hulls_all_endpoint_products():
    a = v.Iv(arb("0 +/- 1"), arb("2 +/- 1"))
    c = a * a
    assert c.lo <= arb(-3)
    assert c.hi >= arb(9)


def test_reversed_interval_is_rejected():
    with pytest.raises(ValueError):
        v.Iv("[2, 1]")


def test_binary_float_input_is_rejected():
    with pytest.raises(TypeError):
        v.Iv(0.1)


def test_high_precision_ball_equality_is_not_float_equality():
    a = v.Iv(arb("1 +/- 1e-30"))
    b = v.Iv(arb("1 +/- 2e-30"))
    assert float(a.lo) == float(b.lo)
    assert a != b
    assert not a.provably_disjoint(b)


def test_multiplication_hulls_overlapping_arb_endpoint_balls():
    a = v.Iv(arb("1 +/- 0.1"), arb("1.1 +/- 0.1"))
    product = a * a
    assert not product.provably_disjoint(arb("0.81"))
    assert not product.provably_disjoint(arb("1.44"))


def test_inequality_operator_is_complement_and_disjointness_is_explicit():
    overlapping = v.arb("1 +/- 0.1")
    assert not (overlapping == 1)
    assert overlapping != 1
    assert not overlapping.provably_disjoint(1)

    separated = v.arb("[2,3]")
    assert separated != 1
    assert separated.provably_disjoint(1)



def test_interval_abs_upper_encloses_both_endpoints():
    x = v.Iv("[-2, 1]")
    bound = x.abs_upper()
    assert bound.lo <= 0
    assert bound.hi >= 2
    # Keep proof-critical input exact; Iv intentionally rejects binary floats.
    assert bound < "2.1"


def test_interval_matrix_neumann_certificate_with_arb():
    result = v.check_interval_matrix_invertibility(
        [["[0.99,1.01]", "[0,0.005]"],
         ["[-0.005,0.005]", "[0.99,1.01]"]],
        [["1", "0"], ["0", "1"]],
    )
    assert result.passed
    assert result.verified


def test_interval_matrix_neumann_rejects_singular_matrix_with_arb():
    result = v.check_interval_matrix_invertibility(
        [["1", "1"], ["1", "1"]],
        [["1", "0"], ["0", "1"]],
    )
    assert not result.passed
