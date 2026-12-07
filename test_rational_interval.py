"""Standard-library tests for the exact rational interval backend."""
from fractions import Fraction
import unittest

from rational_interval import RationalBall, RationalContext, arb, ctx


class RationalIntervalTests(unittest.TestCase):
    def setUp(self):
        ctx.prec = 128

    def test_exact_decimal_and_scientific_parsing(self):
        self.assertEqual(arb("0.1"), RationalBall(Fraction(1, 10)))
        self.assertEqual(arb("1.25e-3"), RationalBall(Fraction(1, 800)))
        self.assertEqual(arb("3/7"), RationalBall(Fraction(3, 7)))

    def test_closed_interval_and_radius_parsing(self):
        self.assertEqual(arb("[1/3, 2/3]"),
                         RationalBall(Fraction(1, 3), Fraction(2, 3)))
        self.assertEqual(arb("1.25 +/- 0.25"),
                         RationalBall(Fraction(1), Fraction(3, 2)))
        self.assertEqual(arb("2 ± 1/4"),
                         RationalBall(Fraction(7, 4), Fraction(9, 4)))

    def test_addition_and_multiplication_enclose(self):
        a = arb("[1/3, 1/2]")
        b = arb("[2, 3]")
        self.assertEqual(a + b, RationalBall(Fraction(7, 3), Fraction(7, 2)))
        self.assertEqual(a * b, RationalBall(Fraction(2, 3), Fraction(3, 2)))

    def test_multiplication_with_negative_endpoints(self):
        a = arb("[-2, 3]")
        b = arb("[-4, 5]")
        self.assertEqual(a * b, RationalBall(Fraction(-12), Fraction(15)))

    def test_union_is_the_smallest_hull(self):
        self.assertEqual(arb("[0, 1]").union(arb("[2, 3]")),
                         RationalBall(Fraction(0), Fraction(3)))

    def test_sqrt_is_outward_rounded(self):
        root = arb("2").sqrt()
        two = Fraction(2)
        self.assertLessEqual(root.lo * root.lo, two)
        self.assertGreaterEqual(root.hi * root.hi, two)
        self.assertLessEqual(root.hi - root.lo, Fraction(1, 1 << 128))

    def test_sqrt_of_exact_square_is_exact(self):
        self.assertEqual(arb("4").sqrt(), RationalBall(Fraction(2)))

    def test_sqrt_of_interval_encloses_both_endpoints(self):
        root = arb("[2, 3]").sqrt()
        self.assertLessEqual(root.lo * root.lo, Fraction(2))
        self.assertGreaterEqual(root.hi * root.hi, Fraction(3))

    def test_comparisons_are_proof_predicates(self):
        self.assertTrue(arb("[0, 1]") < arb("[2, 3]"))
        self.assertFalse(arb("[0, 2]") < arb("[1, 3]"))
        self.assertTrue(arb("[0, 1]") <= arb("[1, 2]"))
        self.assertFalse(arb("[0, 2]") <= arb("[1, 3]"))
        self.assertTrue(arb("[3, 4]") > arb("[1, 2]"))

    def test_division_rejects_zero_crossing(self):
        with self.assertRaises(ZeroDivisionError):
            arb("1") / arb("[-1, 1]")

    def test_negative_square_root_fails_closed(self):
        with self.assertRaises(ValueError):
            arb("[-1, 2]").sqrt()

    def test_integer_powers(self):
        self.assertEqual(arb("[-2, 3]") ** 2,
                         RationalBall(Fraction(0), Fraction(9)))
        self.assertEqual(arb("[-2, -1]") ** 3,
                         RationalBall(Fraction(-8), Fraction(-1)))

    def test_precision_bounds(self):
        context = RationalContext()
        context.prec = 256
        self.assertEqual(context.prec, 256)
        with self.assertRaises(ValueError):
            context.prec = 8

    def test_oversized_endpoint_fails_closed(self):
        with self.assertRaises(ValueError):
            arb("1" * 5000)

    def test_boolean_endpoints_are_rejected(self):
        with self.assertRaises(TypeError):
            arb(True)
        with self.assertRaises(TypeError):
            RationalBall(0, False)

    def test_binary_float_endpoints_are_rejected(self):
        with self.assertRaises(TypeError):
            arb(0.1)
        with self.assertRaises(TypeError):
            RationalBall(0, 0.1)

    def test_verifier_proof_predicates(self):
        self.assertTrue(arb("1").same_exact_point("1"))
        self.assertTrue(arb("1").provably_same_point(1))
        self.assertFalse(arb("[1, 2]").provably_same_point("[1, 2]"))
        self.assertTrue(arb("[2, 3]").provably_disjoint(1))