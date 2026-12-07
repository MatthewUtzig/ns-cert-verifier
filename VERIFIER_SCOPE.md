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
| B4 signs/weights | Exact point equality for w = w_star; positivity; interval exclusion of zero for d_j; supplied S-bounds; optional Neumann residual proof for V invertibility | Completeness of the S index set, matrix derivation/coupling to the tree, and all remaining B4 clauses |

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
- Addition, subtraction and square root round outward; multiplication takes
  an Arb hull of all four endpoint products.
- Python floats and booleans are rejected as proof-critical numeric inputs.
- The full runner hashes and parses the same byte snapshot, avoiding a
  hash/parse time-of-check-to-time-of-use gap.
- Full mode fails closed if the Appendix B check registry is empty.

This deliberately prefers a false negative to accepting an unproved equality
or nonzero condition.

## Outstanding work before a full certificate run

1. Obtain the certificate bytes, exact hash algorithm/serialization, and
   complete file manifest.
2. Load and enforce the JSON schema, including nested types and rejection of
   unknown or missing fields.
3. Verify all matrix and tree inequalities numerically rather than checking
   key presence. The Neumann residual helper now proves nonsingularity for a
   supplied interval matrix/preconditioner pair, but not the matrix's derivation
   or tree aggregation.
4. Verify all symmetry actions on all relevant fields.
5. Check every cell, residual, decay, closure, contraction, multiplier, and
   adjoint condition required by Appendix B.
6. Map every verifier predicate to the exact paper equation and Lean
   declaration, including interface-join requirements.
7. Add field-specific negative tests for every mathematical condition.
8. Run the python-flint integration suite at a pinned version and precision.
9. Have an independent reviewer reconcile the full certificate-to-profile
   chain.

## Scientific interpretation

Even a complete certificate checker would verify only the numerical
hypotheses it is designed to check. The analytic theorem, paper-to-Lean
correspondence, and implication from the certified profile to the stated
Navier–Stokes breakdown theorem require separate verification.

No conclusion that the unforced blow-up claim is true or false follows from
this partial verifier audit.


## Local validation snapshot — 2026-12-07

- `python3 -B -m unittest -v test_iv_semantics_stdlib test_verification_status`: 29 tests passed, including strict Neumann-threshold boundary and interval-crossing cases.
- `git diff --check`: passed.
- Full `unittest discover` is blocked because `pytest` is unavailable for `test_iv.py` and `test_verify_certificate.py`; `python-flint` is also unavailable. No dependencies were installed.
- The passing standard-library tests use an exact-rational fake Arb backend. They are not an Arb/python-flint integration run, and no actual Appendix B certificate bytes were available.
