#!/usr/bin/env python3
import argparse, hashlib, json, sys
EXPECTED_HASH = "3f7a335b84b6c7631742cacc5343dfcd11cf72f5221ff79b2b9268790b4b22c5"
try:
    from flint import arb as _arb_raw, ctx
    HAVE_FLINT = True
except ImportError:
    _arb_raw = None
    HAVE_FLINT = False

if HAVE_FLINT:
    from fractions import Fraction
    from math import isqrt

    class Iv:
        """Closed interval with outward-rounded Arb endpoints.

        Equality proves equality of exact point values. Python's != is the
        logical complement of == and does not prove disjointness. Proofs of
        separation must call provably_disjoint. Overlapping enclosures can be
        neither provably equal nor provably disjoint, even though != is true
        when equality is unproved.
        """
        __slots__ = ("lo", "hi", "_exact_bounds")

        @staticmethod
        def _exact_rational(value):
            if isinstance(value, bool) or isinstance(value, float):
                return None
            if isinstance(value, int):
                return Fraction(value)
            if isinstance(value, str):
                s = value.strip()
                if "+/-" in s or "±" in s:
                    return None
                try:
                    return Fraction(s)
                except (ValueError, ZeroDivisionError):
                    return None
            return None

        @staticmethod
        def _ball(value):
            if isinstance(value, _arb_raw):
                return value
            if isinstance(value, (bool, float)):
                raise TypeError("use an exact integer or decimal/rational string, not bool/float")
            return _arb_raw(str(value))

        @staticmethod
        def _sqrt_exact(value):
            if value < 0:
                return None
            n = isqrt(value.numerator)
            d = isqrt(value.denominator)
            if n * n == value.numerator and d * d == value.denominator:
                return Fraction(n, d)
            return None

        def __init__(self, lo, hi=None):
            if isinstance(lo, Iv):
                if hi is not None:
                    raise TypeError("an Iv copy cannot take a second endpoint")
                self.lo = lo.lo
                self.hi = lo.hi
                self._exact_bounds = lo._exact_bounds
                return

            exact_bounds = None
            if hi is None and isinstance(lo, str) and lo.strip().startswith("[") and lo.strip().endswith("]"):
                parts = lo.strip()[1:-1].split(",", 1)
                if len(parts) != 2:
                    raise ValueError("interval text must contain exactly two endpoints")
                low_text, high_text = (part.strip() for part in parts)
                low_ball = self._ball(low_text)
                high_ball = self._ball(high_text)
                self.lo = low_ball.lower()
                self.hi = high_ball.upper()
                qlo = self._exact_rational(low_text)
                qhi = self._exact_rational(high_text)
                if qlo is not None and qhi is not None and qlo <= qhi:
                    exact_bounds = (qlo, qhi)
            elif hi is None:
                ball = self._ball(lo)
                self.lo = ball.lower()
                self.hi = ball.upper()
                q = self._exact_rational(lo)
                if q is not None:
                    exact_bounds = (q, q)
            else:
                low_ball = self._ball(lo)
                high_ball = self._ball(hi)
                self.lo = low_ball.lower()
                self.hi = high_ball.upper()
                qlo = self._exact_rational(lo)
                qhi = self._exact_rational(hi)
                if qlo is not None and qhi is not None and qlo <= qhi:
                    exact_bounds = (qlo, qhi)

            if not self.lo.is_finite() or not self.hi.is_finite():
                raise ValueError("interval endpoints must be finite")
            if not (self.lo <= self.hi):
                raise ValueError("interval endpoints are reversed or cannot be ordered")
            self._exact_bounds = exact_bounds

        def __lt__(self, o):
            o = iv(o)
            return self.hi < o.lo

        def __le__(self, o):
            o = iv(o)
            return self.hi <= o.lo

        def __gt__(self, o):
            o = iv(o)
            return self.lo > o.hi

        def __ge__(self, o):
            o = iv(o)
            return self.lo >= o.hi

        def same_exact_point(self, o):
            """Prove that both enclosures are the same exact singleton."""
            o = iv(o)
            if self._exact_bounds is not None and o._exact_bounds is not None:
                a, b = self._exact_bounds
                c, d = o._exact_bounds
                return a == b and c == d and a == c

            # Fail closed unless both endpoint balls are exact points.
            return (
                self.lo.is_exact()
                and self.hi.is_exact()
                and o.lo.is_exact()
                and o.hi.is_exact()
                and self.lo == self.hi
                and o.lo == o.hi
                and self.lo == o.lo
            )

        def provably_same_point(self, o):
            """Backward-compatible alias for same_exact_point."""
            return self.same_exact_point(o)

        def provably_disjoint(self, o):
            """Return True only when the two closed enclosures are disjoint."""
            o = iv(o)
            return self.hi < o.lo or o.hi < self.lo

        def __eq__(self, o):
            """Compare represented closed enclosures, not point-equality proofs."""
            try:
                o = iv(o)
            except Exception:
                return False

            if self._exact_bounds is not None and o._exact_bounds is not None:
                return self._exact_bounds == o._exact_bounds

            # Arb equality compares the represented endpoint balls. This is
            # reflexive for non-point enclosures and does not confuse overlap
            # with equality.
            return self.lo == o.lo and self.hi == o.hi

        def __ne__(self, o):
            return not self.__eq__(o)

        def __add__(self, o):
            o = iv(o)
            result = Iv((self.lo + o.lo).lower(), (self.hi + o.hi).upper())
            if self._exact_bounds is not None and o._exact_bounds is not None:
                a, b = self._exact_bounds
                c, d = o._exact_bounds
                result._exact_bounds = (a + c, b + d)
            return result

        def __radd__(self, o):
            return self.__add__(o)

        def __sub__(self, o):
            o = iv(o)
            result = Iv((self.lo - o.hi).lower(), (self.hi - o.lo).upper())
            if self._exact_bounds is not None and o._exact_bounds is not None:
                a, b = self._exact_bounds
                c, d = o._exact_bounds
                result._exact_bounds = (a - d, b - c)
            return result

        def __rsub__(self, o):
            return iv(o).__sub__(self)

        def __mul__(self, o):
            o = iv(o)
            products = [self.lo * o.lo, self.lo * o.hi, self.hi * o.lo, self.hi * o.hi]
            hull = products[0]
            for product in products[1:]:
                hull = hull.union(product)
            result = Iv(hull.lower(), hull.upper())
            if self._exact_bounds is not None and o._exact_bounds is not None:
                a, b = self._exact_bounds
                c, d = o._exact_bounds
                values = (a * c, a * d, b * c, b * d)
                result._exact_bounds = (min(values), max(values))
            return result

        def __rmul__(self, o):
            return self.__mul__(o)

        def abs_upper(self):
            """Return [0, M] with M >= sup_{x in self} |x|."""
            left = abs(self.lo)
            right = abs(self.hi)
            upper = left.union(right).upper()
            return Iv(0, upper)

        def sqrt(self):
            result = Iv(self.lo.sqrt().lower(), self.hi.sqrt().upper())
            if self._exact_bounds is not None:
                lo = self._sqrt_exact(self._exact_bounds[0])
                hi = self._sqrt_exact(self._exact_bounds[1])
                if lo is not None and hi is not None:
                    result._exact_bounds = (lo, hi)
            return result

        def __repr__(self):
            return "[%s, %s]" % (self.lo, self.hi)
    def arb(x):
        return x if isinstance(x, Iv) else Iv(x)
    def iv(x):
        return x if isinstance(x, Iv) else Iv(x)
else:
    def arb(x): raise RuntimeError("python-flint not installed")
    def iv(x): raise RuntimeError("python-flint not installed")

from dataclasses import dataclass

@dataclass
class CheckResult:
    passed: bool
    evidence: str = ""
    detail: str = ""
    verified: bool = True
    def __bool__(self):
        return self.passed


def read_certificate_bytes(p):
    """Read once so the bytes hashed are exactly the bytes later parsed."""
    with open(p, "rb") as f:
        return f.read()


def check_hash_bytes(data, skip=False):
    if not isinstance(data, (bytes, bytearray)):
        print("FAIL: certificate payload must be bytes")
        return False
    if skip:
        print("WARN: hash check skipped (test mode)")
        return True
    actual = hashlib.sha256(data).hexdigest()
    if actual != EXPECTED_HASH:
        print(f"FAIL: hash mismatch\n  expected {EXPECTED_HASH}\n  actual {actual}")
        return False
    print("PASS: hash matches published value")
    return True


def sha256_file(p):
    return hashlib.sha256(read_certificate_bytes(p)).hexdigest()


def check_hash(p, skip=False):
    """Compatibility wrapper; run() binds hash and parse to one byte snapshot."""
    try:
        data = read_certificate_bytes(p)
    except Exception as exc:
        print(f"FAIL: could not read certificate: {exc}")
        return False
    return check_hash_bytes(data, skip)
def setup_precision():
    if HAVE_FLINT: ctx.prec = 128
def b1_symmetry(cert):
    kappa = cert.get("kappa")
    if not isinstance(kappa, int) or kappa < 3:
        print(f"    FAIL: kappa={kappa} not integer>=3"); return False
    types = [g.get("type") for g in cert.get("Gamma", [])]
    if "R_pi_over_kappa" not in types or "R_star" not in types:
        print(f"    FAIL: Gamma={types} missing generators"); return False
    return CheckResult(True, "structural assertion", "Gamma generators present", verified=False)
def b1_field_form(cert):
    req = ["W_a_alpha","W_r","F_a_alpha","xi","e","psi","b"]
    missing = [n for n in req if n not in cert.get("fields", {})]
    if missing:
        print(f"    FAIL: missing fields {missing}"); return False
    return CheckResult(True, "structural assertion", "required fields present", verified=False)
def b2_multiplier(cert):
    M = arb(cert.get("M", "0"))
    if not (M > 0):
        print(f"    FAIL: M={M} <= 0"); return False
    if "multiplier_min" in cert:
        Mv = arb(cert["multiplier_min"])
        if not (Mv > 0):
            print(f"    FAIL: multiplier_min={Mv} <= 0"); return False
    return CheckResult(True, "input bounds present", "multiplier bounds", verified=False)
def b3_cell_bounds(cert):
    cells = cert.get("cells", [])
    if not cells:
        print("    FAIL: no cells"); return False
    for i, c in enumerate(cells):
        lo, val, hi = arb(c["lower"]), arb(c["value"]), arb(c["upper"])
        if not (lo <= val <= hi):
            print(f"    FAIL: cell {i}: {lo}<={val}<={hi}"); return False
    return CheckResult(True, "interval enclosure only", "all cells; model relation not verified", verified=False)
def b3_tree_condition(cert):
    t = cert.get("tree", {})

    if not t or not t.get("nodes"):
        print("    FAIL: tree missing or empty")
        return CheckResult(False, "missing structure", "tree.nodes")

    for i, n in enumerate(t["nodes"]):
        if "N_matrix" not in n:
            print(f"    FAIL: node {i} missing N_matrix")
            return CheckResult(False, "missing required field", f"node[{i}].N_matrix")

    return CheckResult(True, "structural assertion", "N_matrix on every node", verified=False)
def b4_norm_bounds(cert):
    cw = arb(cert["c_w"]); ws = arb(cert["w_star"])
    sws = ws.sqrt(); s2ws = (arb(2)*ws).sqrt()
    n0 = arb(cert["n_inf_0"]); n20 = arb(cert["n_2_0"])
    n1 = arb(cert["n_inf_1"]); n31 = arb(cert["n_3_1"])
    n3r = arb(cert["n_3_r"]); sm = arb(cert["s_minus"])
    cr = arb(cert["c_r"]); cp = arb(cert["c_prime_3"]); cpp = arb(cert["c_dprime_3"])
    two3 = arb(2)*arb(3).sqrt()
    l1 = cw*n20 + n0*sws + two3*n31*sws + n1*sws
    if not (l1 <= cr):
        print(f"    FAIL: (B.48a) {l1} > {cr}"); return CheckResult(False,"inequality verified by interval arithmetic","B.48a")
    l2 = sm*ws + two3*n3r*s2ws
    if not (l2 <= cp):
        print(f"    FAIL: (B.48b) {l2} > {cp}"); return CheckResult(False,"inequality verified by interval arithmetic","B.48b")
    l3 = cw*n20 + n0*s2ws + two3*n31*s2ws + n1*s2ws
    if not (l3 <= cpp):
        print(f"    FAIL: (B.48c) {l3} > {cpp}"); return CheckResult(False,"inequality verified by interval arithmetic","B.48c")
    return CheckResult(True, "inequality verified by interval arithmetic", "B.48a-B.48c", verified=True)
def b4_adjoint_bounds(cert):
    ws = arb(cert["w_star"]); cw = arb(cert["c_w"])
    sws = ws.sqrt(); two3 = arb(2)*arb(3).sqrt()
    for j, d in enumerate(cert.get("adjoint_fields", [])):
        np = arb(d["n_psi"]); at = arb(d["a_tilde_j"])
        norm = d.get("norm", "L3")
        if norm not in ("L3", "L2"):
            print(f"    FAIL: adjoint j={j}: unsupported norm label {norm!r}")
            return CheckResult(False, "invalid norm label", f"adjoint {j}: {norm!r}")
        lhs = two3*ws*np if norm == "L3" else cw*sws*np
        if not (lhs <= at):
            print(f"    FAIL: adjoint j={j} ({norm}): {lhs} > {at}"); return CheckResult(False,"inequality verified by interval arithmetic",f"adjoint {j}")
    return CheckResult(True, "inequality verified by interval arithmetic", "adjoint bounds", verified=True)
def check_interval_matrix_invertibility(matrix_data, preconditioner_data):
    """Prove an interval matrix is nonsingular using a Neumann residual.

    For every matrix V enclosed by matrix_data, compute an outward enclosure
    of E = I - R V, where R is an exact rational preconditioner. If the
    induced infinity-norm bound ||E||_infinity is strictly below one, then
    R V is invertible by the Neumann series, hence V is invertible.

    This criterion is sufficient, not necessary; failure means only that this
    particular preconditioner did not certify nonsingularity.
    """
    if not isinstance(matrix_data, list) or not isinstance(preconditioner_data, list):
        return CheckResult(False, "interval matrix", "V_matrix and V_preconditioner must be arrays")
    n = len(matrix_data)
    if n == 0 or len(preconditioner_data) != n:
        return CheckResult(False, "interval matrix", "matrix and preconditioner must be nonempty and square with equal size")
    if any(not isinstance(row, list) or len(row) != n for row in matrix_data):
        return CheckResult(False, "interval matrix", "V_matrix must be square")
    if any(not isinstance(row, list) or len(row) != n for row in preconditioner_data):
        return CheckResult(False, "interval matrix", "V_preconditioner must be square")

    try:
        V = [[arb(value) for value in row] for row in matrix_data]
        R = [[arb(value) for value in row] for row in preconditioner_data]
        for i in range(n):
            for j in range(n):
                if not R[i][j].same_exact_point(R[i][j]):
                    return CheckResult(
                        False,
                        "interval matrix",
                        f"preconditioner entry ({i},{j}) must be an exact rational point",
                    )

        row_bounds = []
        for i in range(n):
            row_sum = arb(0)
            for j in range(n):
                product = arb(0)
                for k in range(n):
                    product = product + R[i][k] * V[k][j]
                residual = arb(1 if i == j else 0) - product
                row_sum = row_sum + residual.abs_upper()
            row_bounds.append(row_sum)

        for i, row_sum in enumerate(row_bounds):
            if not (row_sum < 1):
                return CheckResult(
                    False,
                    "interval Neumann residual",
                    f"row {i} residual sum is not proved < 1: {row_sum}",
                )
    except Exception as exc:
        return CheckResult(False, "interval matrix", f"could not certify matrix residual: {exc}")

    return CheckResult(
        True,
        "interval Neumann residual",
        f"proved ||I - R V||_infinity < 1 for a {n}x{n} interval matrix; V is nonsingular",
        verified=True,
    )


def b4_signs_weights(cert, v_matrix_proof=None):
    w = arb(cert["w"])
    ws = arb(cert["w_star"])

    if not w.same_exact_point(ws):
        print(f"    FAIL: w={w} is not provably the same exact point as w*={ws}")
        return CheckResult(False,
                          "inequality verified by interval arithmetic",
                          "w == w_star")

    if not (arb(cert["omega"]) > 0):
        print("    FAIL: omega <= 0")
        return CheckResult(False,
                          "inequality verified by interval arithmetic",
                          "omega > 0")

    if not (arb(cert["M"]) > 0):
        print("    FAIL: M <= 0")
        return CheckResult(False,
                          "inequality verified by interval arithmetic",
                          "M > 0")

    for j, dj in enumerate(cert["d_j"]):
        if not arb(dj).provably_disjoint(0):
            print(f"    FAIL: d_{j}=0")
            return CheckResult(False,
                              "inequality verified by interval arithmetic",
                              f"d_{j} != 0")

    legacy_flag = cert.get("V_invertible")
    if "V_invertible" in cert and not isinstance(legacy_flag, bool):
        return CheckResult(False, "invalid input assertion", "V_invertible must be Boolean", verified=False)

    proof = v_matrix_proof
    if proof is None and ("V_matrix" in cert or "V_preconditioner" in cert):
        if "V_matrix" not in cert or "V_preconditioner" not in cert:
            return CheckResult(False, "interval matrix", "both V_matrix and V_preconditioner are required", verified=False)
        proof = cert

    if proof is not None:
        if not isinstance(proof, dict):
            return CheckResult(False, "interval matrix", "V-matrix proof must be an object", verified=False)
        if legacy_flag is False:
            return CheckResult(False, "conflicting input assertion", "V_invertible=false conflicts with the matrix proof", verified=False)
        matrix = proof.get("V_matrix")
        preconditioner = proof.get("V_preconditioner")
        if matrix is None or preconditioner is None:
            return CheckResult(False, "interval matrix", "proof must contain V_matrix and V_preconditioner", verified=False)
        if not isinstance(matrix, list) or len(cert["d_j"]) != len(matrix):
            return CheckResult(False, "interval matrix", "V_matrix order must equal the number of d_j coefficients", verified=False)
        matrix_result = check_interval_matrix_invertibility(matrix, preconditioner)
        if not matrix_result.passed or not matrix_result.verified:
            return CheckResult(False, matrix_result.evidence, matrix_result.detail, verified=False)
        v_evidence = "interval Neumann residual"
        v_detail = matrix_result.detail
        v_verified = True
    else:
        if legacy_flag is not True:
            print("    FAIL: V has neither a matrix proof nor a positive legacy declaration")
            return CheckResult(False, "asserted by input", "V_invertible missing or false", verified=False)
        v_evidence = "asserted by input"
        v_detail = "V_invertible"
        v_verified = False

    Smax = arb(cert["S_max"])

    for a, S in cert.get("S", {}).items():
        Sa = arb(S)

        if not (Sa > 0 and Sa <= Smax):
            print(f"    FAIL: S({a})={Sa} not in (0,{Smax}]")
            return CheckResult(False,
                              "inequality verified by interval arithmetic",
                              f"S({a})")

    return CheckResult(
        True,
        f"{v_evidence} + inequalities verified by interval arithmetic",
        f"{v_detail} + S bounds",
        verified=v_verified,
    )
CHECKS = [
    ("B1 symmetry", b1_symmetry),
    ("B1 field form", b1_field_form),
    ("B2 multiplier", b2_multiplier),
    ("B3 cell bounds", b3_cell_bounds),
    ("B3 tree condition", b3_tree_condition),
    ("B4 norm bounds", b4_norm_bounds),
    ("B4 adjoint bounds", b4_adjoint_bounds),
    ("B4 signs weights", b4_signs_weights),
]
REQUIRED_KEYS = ["residual_norm","residual_threshold","decay_at_infinity","gradient_decay",
                 "cells","layer_decomposition","multiplier_density","contraction_ratio",
                 "fixed_point_ball","weak_topology_closure","symmetries"]
def structural(cert):
    ok = True
    for k in REQUIRED_KEYS:
        p = k in cert
        print(f"  {'PASS' if p else 'FAIL'}: key '{k}'"); ok = ok and p
    return ok
def load_certificate(source):
    """Parse the already-hashed byte snapshot, or load a path for compatibility."""
    if isinstance(source, (bytes, bytearray)):
        return json.loads(bytes(source).decode("utf-8"))
    with open(source, encoding="utf-8") as f:
        return json.load(f)


def load_v_matrix_proof(path, source_certificate_sha256):
    """Load a companion proof and bind it to the exact certificate bytes."""
    with open(path, encoding="utf-8") as f:
        proof = json.load(f)
    if not isinstance(proof, dict):
        raise ValueError("V-matrix proof root must be a JSON object")
    if proof.get("schema_version") != "appendix-b-v-matrix-proof.v1":
        raise ValueError("unsupported V-matrix proof schema_version")
    if proof.get("source_certificate_sha256") != source_certificate_sha256:
        raise ValueError("V-matrix proof is bound to a different certificate SHA-256")
    if not isinstance(proof.get("V_matrix"), list):
        raise ValueError("V-matrix proof is missing its V_matrix array")
    if not isinstance(proof.get("V_preconditioner"), list):
        raise ValueError("V-matrix proof is missing its V_preconditioner array")
    return proof


def run(path, mode="full", skip_hash=False, v_matrix_proof_path=None):
    try:
        payload = read_certificate_bytes(path)
    except Exception as exc:
        print(f"FAIL: could not read certificate: {exc}")
        return False
    source_certificate_sha256 = hashlib.sha256(payload).hexdigest()
    if not check_hash_bytes(payload, skip_hash):
        return False
    try:
        # Parse the exact immutable byte string whose digest was just checked.
        cert = load_certificate(payload)
    except Exception as exc:
        print(f"FAIL: could not load certificate: {exc}")
        return False

    setup_precision()
    if mode == "structural":
        print("\nStructural checks:"); return structural(cert)
    if mode != "full":
        raise ValueError(f"unknown verification mode: {mode}")
    if not CHECKS:
        print("FAIL: no Appendix B verification checks are registered")
        return False

    v_matrix_proof = None
    if v_matrix_proof_path is not None:
        try:
            v_matrix_proof = load_v_matrix_proof(
                v_matrix_proof_path, source_certificate_sha256
            )
        except Exception as e:
            print(f"FAIL: V-matrix proof companion: {e}")
            return False

    print("\nAppendix B checks:")
    allp = True
    all_verified = True

    for name, fn in CHECKS:
        try:
            result = fn(cert, v_matrix_proof) if fn is b4_signs_weights else fn(cert)

            if not isinstance(result, CheckResult):
                result = CheckResult(bool(result),
                                     "legacy Boolean",
                                     "",
                                     verified=False)

        except Exception as e:
            print(f"  FAIL: {name}: {e}")
            allp = False
            continue

        status = ("FAIL" if not result.passed else
                  ("PASS" if result.verified else "UNVERIFIED"))
        evidence = f" [{result.evidence}]" if result.evidence else ""
        detail = f" ({result.detail})" if result.detail else ""

        print(f"  {status}: {name}{evidence}{detail}")

        allp = allp and result.passed
        all_verified = all_verified and result.verified

    if allp and not all_verified:
        print("INCOMPLETE: one or more checks rely on input assertions rather than proof-bearing evidence.")
        return False
    return allp
def main():
    p = argparse.ArgumentParser()
    p.add_argument("certificate")
    p.add_argument("--structural", action="store_true")
    p.add_argument("--full", action="store_true")
    p.add_argument("--skip-hash", action="store_true")
    p.add_argument(
        "--v-matrix-proof",
        help="SHA-256-bound companion JSON with V_matrix and V_preconditioner",
    )
    a = p.parse_args()
    if not (a.structural or a.full): p.error("choose --structural or --full")
    sys.exit(0 if run(
        a.certificate,
        "structural" if a.structural else "full",
        a.skip_hash,
        a.v_matrix_proof,
    ) else 1)
if __name__ == "__main__":
    main()









