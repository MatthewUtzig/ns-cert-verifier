# Rational interval backend: independent regression receipt

Date: 2026-12-07 UTC
Branch: `feat/stdlib-rational-interval-backend-20261205`

## Scope

The standard-library backend represents interval endpoints as exact `Fraction` values. Square roots are enclosed by outward dyadic rational bounds. This validation concerns arithmetic primitives only; it does not evaluate the absent Alpoge--Buckmaster certificate and does not establish completeness of the external verifier.

## Added property checks

`test_rational_interval_properties.py` adds deterministic finite-domain checks for:

- Multiplication hulls over every pair of closed integer intervals with endpoints in `[-3,3]`, checking all four endpoint products.
- Reciprocal enclosures on both positive and negative intervals, and rejection whenever zero belongs to the denominator interval.
- Division enclosures for positive and negative denominator components.
- Even and odd integer-power enclosures, including intervals crossing zero.
- Outward square-root bounds on rational samples.
- Rejection of booleans and binary floating-point endpoints.

## Validation receipt

Command:

```sh
for mode in '' '-O' '-OO'; do
  python3 $mode -B -W error -m unittest -v \
    test_rational_interval test_rational_interval_properties
done
```

Result: **24/24 tests passed in each of normal, `-O`, and `-OO` modes** (72 successful test executions). The finite multiplication fixture covers all endpoint combinations in its stated bounded domain; this is not a universal formal proof of the implementation.

## Limitations and next gates

- No certificate payload is present in this checkout.
- No author-published digest serialization or per-file manifest has been verified.
- The wrapper's monkey-patched partial verifier must not be described as a complete Appendix B checker.
- The arithmetic backend still requires independent code review and comparison with a trusted interval implementation before proof-critical use.
- The paper/Lean/verifier predicate correspondence and full certificate schema remain separate obligations.

Classification: arithmetic regression improvement only; no claim about the truth or falsity of the announced PDE theorem.
