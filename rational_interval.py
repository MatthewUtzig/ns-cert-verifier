"""Exact rational interval arithmetic for the Navier--Stokes certificate checks.

The backend is deliberately small: the current verifier needs exact decimal
parsing, addition, multiplication, square roots, and proof-oriented comparisons.
All endpoints are Fractions; square roots are enclosed by outward dyadic bounds.
"""
from decimal import Decimal
from fractions import Fraction
from math import isqrt
import re


class RationalContext:
    """Compatibility subset of flint.ctx used by verify_certificate.py."""

    def __init__(self, prec=128):
        self.prec = prec

    @property
    def prec(self):
        return self._prec

    @prec.setter
    def prec(self, value):
        if isinstance(value, bool) or not isinstance(value, int):
            raise TypeError("precision must be an integer")
        if value < 16 or value > 4096:
            raise ValueError("precision must be between 16 and 4096 bits")
        self._prec = value


ctx = RationalContext()


def _fraction(value):
    if isinstance(value, bool):
        raise TypeError("Boolean values are not valid exact numeric endpoints")
    if isinstance(value, float):
        raise TypeError("binary floats are not valid exact numeric endpoints")
    if isinstance(value, Fraction):
        return value
    if isinstance(value, int):
        return Fraction(value, 1)
    if isinstance(value, Decimal):
        if not value.is_finite():
            raise ValueError("non-finite interval endpoint")
        parts = value.as_tuple()
        if len(parts.digits) > 4096 or abs(parts.exponent) > 4096:
            raise ValueError("decimal endpoint exceeds safety limit")
        return Fraction(value)
    if isinstance(value, str):
        text = value.strip()
        if not text or len(text) > 4096:
            raise ValueError("empty or oversized rational endpoint")
        exponent = re.search(r"[eE]([+-]?\d+)$", text)
        if exponent and abs(int(exponent.group(1))) > 4096:
            raise ValueError("decimal exponent exceeds safety limit")
        return Fraction(text)
    raise TypeError("unsupported rational endpoint: " + type(value).__name__)


class RationalBall:
    """Closed rational interval with conservative comparison semantics."""

    __slots__ = ("lo", "hi")
    __hash__ = None

    def __init__(self, lo, hi=None):
        self.lo = _fraction(lo)
        self.hi = _fraction(self.lo if hi is None else hi)
        if self.lo > self.hi:
            raise ValueError("reversed interval endpoints")

    def lower(self):
        return RationalBall(self.lo)

    def upper(self):
        return RationalBall(self.hi)

    def union(self, other):
        other = arb(other)
        return RationalBall(min(self.lo, other.lo), max(self.hi, other.hi))

    def is_exact(self):
        return self.lo == self.hi

    def same_exact_point(self, other):
        """Prove that both intervals are the same exact singleton."""
        other = arb(other)
        return self.is_exact() and other.is_exact() and self.lo == other.lo

    def provably_same_point(self, other):
        """Compatibility alias used by the Appendix B verifier."""
        return self.same_exact_point(other)

    def provably_disjoint(self, other):
        """Prove strict separation of two closed intervals."""
        other = arb(other)
        return self.hi < other.lo or other.hi < self.lo

    def abs_upper(self):
        """Return [0, M] with M >= sup_{x in self} |x|."""
        return RationalBall(Fraction(0), max(abs(self.lo), abs(self.hi)))

    def is_finite(self):
        return True

    def is_zero(self):
        return self.lo == 0 and self.hi == 0

    def contains_zero(self):
        return self.lo <= 0 <= self.hi

    def __add__(self, other):
        other = arb(other)
        return RationalBall(self.lo + other.lo, self.hi + other.hi)

    __radd__ = __add__

    def __neg__(self):
        return RationalBall(-self.hi, -self.lo)

    def __sub__(self, other):
        return self + (-arb(other))

    def __rsub__(self, other):
        return arb(other) - self

    def __mul__(self, other):
        other = arb(other)
        products = (
            self.lo * other.lo,
            self.lo * other.hi,
            self.hi * other.lo,
            self.hi * other.hi,
        )
        return RationalBall(min(products), max(products))

    __rmul__ = __mul__

    def reciprocal(self):
        if self.contains_zero():
            raise ZeroDivisionError("cannot invert an interval containing zero")
        return RationalBall(Fraction(1, 1) / self.hi,
                            Fraction(1, 1) / self.lo)

    def __truediv__(self, other):
        return self * arb(other).reciprocal()

    def __rtruediv__(self, other):
        return arb(other) * self.reciprocal()

    def __pow__(self, exponent):
        if isinstance(exponent, bool) or not isinstance(exponent, int):
            raise TypeError("only integer interval powers are supported")
        if exponent < 0:
            return (self.reciprocal()) ** (-exponent)
        if exponent == 0:
            return RationalBall(1)
        endpoints = (self.lo ** exponent, self.hi ** exponent)
        low = Fraction(0) if exponent % 2 == 0 and self.contains_zero() else min(endpoints)
        return RationalBall(low, max(endpoints))

    @staticmethod
    def _sqrt_bounds(value, bits):
        if value < 0:
            raise ValueError("square root of a negative interval endpoint")
        scale = 1 << bits
        scaled_numerator = value.numerator << (2 * bits)
        quotient = scaled_numerator // value.denominator
        root = isqrt(quotient)
        lower = Fraction(root, scale)
        if root * root * value.denominator == scaled_numerator:
            upper = lower
        else:
            upper = Fraction(root + 1, scale)
        return lower, upper

    def sqrt(self):
        if self.lo < 0:
            raise ValueError("square root interval crosses the negative axis")
        lower, _ = self._sqrt_bounds(self.lo, ctx.prec)
        _, upper = self._sqrt_bounds(self.hi, ctx.prec)
        return RationalBall(lower, upper)

    def __lt__(self, other):
        other = arb(other)
        return self.hi < other.lo

    def __le__(self, other):
        other = arb(other)
        return self.hi <= other.lo

    def __gt__(self, other):
        other = arb(other)
        return self.lo > other.hi

    def __ge__(self, other):
        other = arb(other)
        return self.lo >= other.hi

    def __eq__(self, other):
        try:
            other = arb(other)
        except (TypeError, ValueError):
            return False
        return self.lo == other.lo and self.hi == other.hi

    def __repr__(self):
        if self.is_exact():
            return "RationalBall(" + str(self.lo) + ")"
        return "RationalBall([" + str(self.lo) + ", " + str(self.hi) + "])"

    __str__ = __repr__


def arb(value):
    """Construct a rational interval from exact scalars or interval text."""
    if isinstance(value, RationalBall):
        return value
    if isinstance(value, (tuple, list)) and len(value) == 2:
        return RationalBall(_fraction(value[0]), _fraction(value[1]))
    if isinstance(value, str):
        text = value.strip()
        if text.startswith("[") and text.endswith("]"):
            endpoints = text[1:-1].split(",", 1)
            if len(endpoints) != 2:
                raise ValueError("interval text must contain two endpoints")
            return RationalBall(_fraction(endpoints[0]), _fraction(endpoints[1]))
        separator = "+/-" if "+/-" in text else ("±" if "±" in text else None)
        if separator is not None:
            center_text, radius_text = text.split(separator, 1)
            center = _fraction(center_text)
            radius = _fraction(radius_text)
            if radius < 0:
                raise ValueError("interval radius must be nonnegative")
            return RationalBall(center - radius, center + radius)
    return RationalBall(_fraction(value))


__all__ = ["RationalBall", "RationalContext", "arb", "ctx"]
