# Verifier scope and outstanding proof obligations

**Status:** partial implementation; no actual Appendix B certificate has been
run through this checker.

## Implemented groups

| Group | Current check | Not yet established |
|---|---|---|
| B1 symmetry | Integer kappa >= 3; presence of two named generators | Full group action on every field and all symmetry identities |
| B1 field form | Presence of seven named field keys | Field equations, regularity, divergence, decay, and compatibility |
| B2 multiplier | M > 0; optional multiplier_min > 0 | Full multiplier construction and all linked bounds |
| B3 cell bounds | Each supplied lower/value/upper triple is ordered | Complete cell coverage, correct indexing, and every Appendix B cell inequality |
| B3 tree condition | Nonempty nodes and an N_matrix key on each | Matrix dimensions, entries, symmetry, positivity/order, and tree aggregation inequalities |
| B4 norm bounds | Three scalar inequalities (B.48a–c) | Provenance and completeness of all constants and norm estimates |
| B4 adjoint bounds | Supplied scalar inequalities for listed adjoint fields | Completeness of the adjoint list and its coupling to the formal hypotheses |
| B4 signs/weights | Exact point equality for w = w_star; positivity; interval exclusion of zero for d_j; supplied S-bounds | V_invertible is still an input assertion; full matrix and coupling checks are absent |

The structural mode checks only the presence of eleven top-level keys. The
JSON schema is not currently loaded by verify_certificate.py, so schema
validity is not itself a completed verification layer.

## Interval semantics

The Iv wrapper separates Python equality semantics from proof predicates:

- x == y is true only when exact rational point inputs (or exact Arb point
  endpoints) prove the same singleton value.
- x != y is Python's logical complement of x == y. A true result means only
  that equality was not proved; it is not a proof that the enclosures are
  disjoint.
- provably_disjoint(x, y) is true only when the two closed enclosures are
  disjoint. Overlapping or undecidable enclosures return false for both
  provably_same_point and provably_disjoint.
- All input Arb balls are converted to outward lower/upper endpoints.
- Addition and square root round outward; multiplication takes an Arb hull of
  all four endpoint products.
- Python floats and booleans are rejected as proof-critical numeric inputs.

This deliberately prefers a false negative to accepting an unproved equality
or nonzero condition.

## Outstanding work before a full certificate run

1. Obtain the certificate bytes, exact hash algorithm/serialization, and
   complete file manifest.
2. Load and enforce the JSON schema, including nested types and rejection of
   unknown or missing fields.
3. Verify all matrix and tree inequalities numerically rather than checking
   key presence.
4. Compute invertibility from the supplied matrix using a rigorous interval
   determinant or singular-value lower bound; do not trust a boolean field.
5. Verify all symmetry actions on all relevant fields.
6. Check every cell, residual, decay, closure, contraction, multiplier, and
   adjoint condition required by Appendix B.
7. Map every verifier predicate to the exact paper equation and Lean
   declaration, including interface-join requirements.
8. Add field-specific negative tests for every mathematical condition.
9. Run the python-flint integration suite at a pinned version and precision.
10. Have an independent reviewer reconcile the full certificate-to-profile
    chain.

## Scientific interpretation

Even a complete certificate checker would verify only the numerical
hypotheses it is designed to check. The analytic theorem, paper-to-Lean
correspondence, and implication from the certified profile to the stated
Navier–Stokes breakdown theorem require separate verification.

No conclusion that the unforced blow-up claim is true or false follows from
this partial verifier audit.


## Proof-status contract

Each `CheckResult` distinguishes `passed` from `verified`. `passed` records whether the implemented predicate holds; `verified` records whether the predicate was established by an actual interval/exact-arithmetic check rather than by schema presence or a certificate-supplied assertion. Structural checks, legacy Boolean checks, and the `V_invertible` input assertion remain unverified. Full verification succeeds only when every required check passes and every result is proof-bearing. The adjoint norm tag is restricted to the documented `L3` and `L2` cases; unknown labels fail closed.


## B4 V-matrix companion status (2026-12-05)

- A SHA-256-bound companion proof is accepted through `--v-matrix-proof`.
- The companion must carry `V_matrix` and exact-point `V_preconditioner` data.
- B4 invokes `check_interval_matrix_invertibility` and requires its verified
  Neumann residual result before accepting the invertibility hypothesis.
- The companion's `source_certificate_sha256` must match the exact original
  certificate bytes; the published certificate is not modified.
- If no proof-bearing matrix data are supplied, `V_invertible: true` remains
  an input assertion and the full verifier returns INCOMPLETE.
- This proves only the V-invertibility sub-obligation. It does not certify that
  the interval entries enclose the defining integrals, nor any other Appendix B
  condition. The actual certificate data remain required.


## Exact-rational B4 companion verification

The `verify_certificate_rational.py` entry point replaces the optional Arb
backend with exact rational intervals. Its B4 V-matrix path uses
`RationalBall.abs_upper()`, returning `[0, max(|lo|, |hi|)]`; this is a
conservative upper enclosure suitable for the interval row-sum bound.

For an exact-point square preconditioner R and an interval matrix V, the
verifier encloses every entry of `I - R V`. If the upper bound on every row
sum of absolute values is strictly below one, then
`||I - R V||_infinity < 1`. The Neumann series makes `R V` invertible, and
therefore V is invertible. The rational backend evaluates this criterion with
exact Fraction endpoints; no floating-point rounding is involved.

The strict JSON loader rejects duplicate keys and NaN/Infinity, and parses
decimal JSON tokens as Decimal. The SHA-256 binding is over the exact source
certificate bytes.

This is still only a verifier for the supplied interval enclosure. It does
**not** establish that the enclosure contains the actual certificate-defined
V matrix, nor does it verify the external derivation of that enclosure. A
successful B4 result must not be reported as verification of the full
Alpöge–Buckmaster certificate or the blow-up theorem.
