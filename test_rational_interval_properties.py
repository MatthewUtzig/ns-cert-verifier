"""Deterministic exhaustive enclosure checks for rational interval primitives.

These test the arithmetic backend only; they do not evaluate a PDE certificate.
"""
from fractions import Fraction as F
import unittest

from rational_interval import RationalBall as I, arb


class RationalIntervalPropertyTests(unittest.TestCase):
    def test_all_small_integer_interval_products_enclose_corner_products(self):
        intervals = [I(a, b) for a in range(-3, 4) for b in range(a, 4)]
        for x in intervals:
            for y in intervals:
                z = x * y
                for a in (x.lo, x.hi):
                    for b in (y.lo, y.hi):
                        product = a * b
                        self.assertLessEqual(z.lo, product, (x, y, z))
                        self.assertGreaterEqual(z.hi, product, (x, y, z))

    def test_reciprocal_encloses_exact_values_on_both_sign_components(self):
        intervals = [I(F(1, 3), F(5, 2)), I(F(-7, 3), F(-1, 5))]
        for x in intervals:
            inv = x.reciprocal()
            for endpoint in (x.lo, x.hi):
                value = 1 / endpoint
                self.assertLessEqual(inv.lo, value)
                self.assertGreaterEqual(inv.hi, value)

    def test_reciprocal_rejects_zero_and_intervals_touching_zero(self):
        for x in (I(-1, 0), I(0, 1), I(-1, 1), I(0)):
            with self.assertRaises(ZeroDivisionError):
                x.reciprocal()

    def test_division_encloses_corner_quotients(self):
        numerators = (I(-3, 2), I(F(1, 7), F(9, 4)))
        denominators = (I(F(1, 3), F(5, 2)), I(F(-7, 3), F(-1, 5)))
        for x in numerators:
            for y in denominators:
                quotient = x / y
                for a in (x.lo, x.hi):
                    for b in (y.lo, y.hi):
                        value = a / b
                        self.assertLessEqual(quotient.lo, value)
                        self.assertGreaterEqual(quotient.hi, value)

    def test_even_and_odd_powers_enclose_samples(self):
        intervals = (I(-3, 2), I(F(-5, 4), F(7, 3)), I(0, 3))
        for x in intervals:
            for exponent in range(0, 8):
                powered = x ** exponent
                for sample in (x.lo, (x.lo + x.hi) / 2, x.hi):
                    value = sample ** exponent
                    self.assertLessEqual(powered.lo, value)
                    self.assertGreaterEqual(powered.hi, value)

    def test_square_root_bounds_enclose_rational_samples(self):
        intervals = (I(0, 2), I(F(1, 7), F(11, 3)), I(4, 9))
        for x in intervals:
            root = x.sqrt()
            for sample in (x.lo, (x.lo + x.hi) / 2, x.hi):
                self.assertLessEqual(root.lo * root.lo, sample)
                self.assertGreaterEqual(root.hi * root.hi, sample)

    def test_parser_does_not_coerce_boolean_or_binary_float(self):
        for value in (True, False, 0.1, -0.0):
            with self.assertRaises(TypeError):
                arb(value)


if __name__ == "__main__":
    unittest.main()
