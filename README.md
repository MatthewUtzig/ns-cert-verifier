# ns-cert-verifier

Independent Arb/FLINT verifier work for the numerical certificate described in
Appendix B of Alpöge–Buckmaster, *Finite-time blow-up for the Navier–Stokes
equations* (20 November 2026).

The paper publishes this SHA-256 certificate hash:

    3f7a335b84b6c7631742cacc5343dfcd11cf72f5221ff79b2b9268790b4b22c5

## Important scope warning

**This is a partial verifier, not a complete proof-certificate verifier.** The
current implementation has eight check groups, but some are structural or
presence-only checks and some conditions are still supplied as assertions by
the input. A PASS means only that the implemented checks passed. It does not
certify every Appendix B hypothesis, establish the profile-to-solution
argument, or prove the Navier–Stokes theorem.

See VERIFIER_SCOPE.md for the current check-by-check coverage and outstanding
obligations. The actual certificate bytes and a complete manifest are not
included in this repository.

## Interval arithmetic contract

Iv uses outward-rounded Arb endpoints. It does not convert proof-critical
values to Python floats. `__eq__` compares the represented closed enclosures
and is reflexive, including for non-point intervals. `same_exact_point`
separately proves that both enclosures are the same exact singleton;
`provably_disjoint` separately proves separation. `!=` is the logical
complement of `==`, not a disjointness test. Multiplication encloses all four
endpoint products using Arb union, rather than Python min/max on possibly
overlapping balls. Binary-float and boolean inputs are rejected.

The standard-library regression test test_iv_semantics_stdlib.py uses an exact
Fraction interval model to test the wrapper contract without optional
dependencies. It is not a replacement for running the python-flint
integration tests.

## Quick start

Install the pinned arithmetic dependency and test runner in an isolated
environment, then run:

    python -m pip install pytest python-flint==0.9.0
    python make_dummy_certificate.py
    python verify_certificate.py dummy_certificate.json --full --skip-hash
    python failure_probe.py dummy_certificate.json
    python verify_certificate.py corrupted.json --full --skip-hash
    pytest -q

The dummy certificate tests code paths only. It is not the paper's certificate
and provides no evidence for the claimed blow-up construction.

## When the real certificate is released

Before any definitive certificate assessment:

1. Obtain the exact certificate bytes and complete file manifest.
2. Verify the published hash and serialization convention.
3. Complete the missing mathematical checks listed in VERIFIER_SCOPE.md.
4. Pin python-flint/FLINT versions and reproduce all outward-rounded checks.
5. Independently reconcile the verifier checks with the paper and Lean
   hypotheses.

A successful run of the current partial checker must not be described as
verification of the theorem.

## Manuscript

ns_cert_verifier.tex is the accompanying module paper.

## License

MIT


## Interval soundness contract

The verifier's `Iv` type represents a closed interval with outward-rounded Arb endpoints. Decimal and rational string inputs retain exact `Fraction` metadata where possible; binary floating-point inputs are rejected rather than silently treated as exact data.

- `Iv.__eq__` compares the represented interval enclosures and is reflexive, including for non-point intervals.
- `Iv.same_exact_point(other)` proves exact equality of singleton values and is used for the Appendix B `w = w_star` condition.
- `Iv.__ne__` follows Python's complement-of-equality semantics. It is **not** a proof that two interval enclosures are disjoint.
- Use `Iv.provably_disjoint(other)` when a proof of separation is required, including checks that a denominator or coefficient is nonzero.
- Multiplication encloses all four endpoint products with Arb's outward-rounded hull operation; it never orders overlapping Arb balls with Python `min()` or `max()`.
- Exact rational metadata is propagated through addition and multiplication when both operands have exact rational bounds.

These safeguards address interval arithmetic semantics only. They do not substitute for the missing full numerical certificate or establish that the paper's complete certificate has been independently reproduced.


## Full-verification status

A numerical check can pass while still depending on a fact asserted by the
certificate input rather than proved by interval arithmetic. Such a result is
reported as `UNVERIFIED`, not `PASS`. Full verification returns a nonzero
status if any check remains input-asserted. In the current schema,
`V_invertible` is such an assertion: the associated sign and weight
inequalities are interval-checked, but the verifier does not yet prove matrix
invertibility. The overall result must therefore be treated as incomplete.
Structural mode checks schema shape only and is not a mathematical proof.


## Proof-bearing interval-matrix invertibility

For a future certificate, B4 may supply `V_matrix` (a square interval matrix)
and `V_preconditioner` (a square exact-rational matrix). The verifier computes
an outward enclosure of

```
E = I - R V
```

and checks the induced infinity-norm bound using interval absolute-value
upper bounds:

```
max_i sum_j sup |E[i,j]| < 1.
```

This is a rigorous Neumann-series certificate: `R V = I - E` is invertible,
so the square matrix `V` is invertible. The criterion is sufficient, not
necessary; failure can mean only that the supplied preconditioner is not
strong enough. The current schema retains the legacy `V_invertible` boolean
as a required compatibility field; when both matrix fields are present, the
interval-matrix proof supersedes that boolean. With only the boolean, B4
remains `UNVERIFIED` and full verification exits nonzero.


## B4 V-matrix companion proof

The B4 matrix-invertibility helper can now be consumed by the full verifier.
Supply a companion JSON file with `--v-matrix-proof PATH`. Its schema is
`v_matrix_proof.schema.json`; it must contain `V_matrix`, an exact-rational
`V_preconditioner`, and `source_certificate_sha256` matching the exact bytes
of the original certificate. The published certificate is not rewritten.

When the companion is valid, B4 recomputes the interval Neumann residual and
marks the matrix obligation verified. Without a companion (or embedded
proof-bearing matrix fields), the legacy `V_invertible` Boolean remains
UNVERIFIED and cannot make a full verification pass. A mismatched source hash,
partial matrix data, singular midpoint, or residual bound >= 1 fails closed.


## Exact-rational backend and B4 matrix proof

A standard-library-only arithmetic backend is available:

```bash
python3 verify_certificate_rational.py certificate.json --full --skip-hash \
  --v-matrix-proof v-matrix-proof.json
```

It uses exact `fractions.Fraction` arithmetic and parses JSON decimal tokens as
`decimal.Decimal`; it does not depend on python-flint. Square roots are
enclosed by outward-rounded dyadic rational bounds. The B4 V-matrix companion
check is also supported: for an interval `X = [a,b]`, `abs_upper()` returns
the conservative enclosure `[0, max(|a|, |b|)]`. The row-sum test therefore
bounds the induced infinity norm of `I - R V` using exact rational arithmetic.

If the computed upper bound is strictly below one, the Neumann-series
criterion proves that every matrix in the supplied interval box is
nonsingular. Since `R` is a square exact-point preconditioner, nonsingularity
of `R V` implies nonsingularity of `V`.

**Scope limitation:** this proves invertibility of the supplied interval
matrix box. It does not prove that the box encloses the mathematical V matrix
defined by the Alpöge–Buckmaster certificate. That enclosure and its derivation
remain separate proof obligations. The SHA-256 field binds the companion file
to the exact certificate bytes; it does not authenticate the correctness of
the interval data.

Certificate and companion JSON are parsed strictly: duplicate object keys and
non-finite constants are rejected, and decimal tokens are preserved as
`Decimal` rather than silently converted to binary floats.
