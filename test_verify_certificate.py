"""Tests for verify_certificate.py.

Layers:
  1. Structural: CheckResult and CHECKS exposed.
  2. Positive: each check passes on the dummy certificate
     and returns a non-empty evidence label.
  3. Substantive: each check fails on at least one mutation of
     the certificate -- either a mutated value, a deleted key,
     or a deleted list element. Not a rubber stamp.

Includes explicit assertions for the two checks named in the assignment:
B3 tree condition ("field present") and
B4 signs/weights ("asserted by input + inequalities verified by interval arithmetic").
"""

import copy
import importlib.util
import json
import pathlib
import subprocess
import sys

import pytest

HERE = pathlib.Path(__file__).parent
_spec = importlib.util.spec_from_file_location("v", HERE / "verify_certificate.py")
v = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(v)


@pytest.fixture(scope="module")
def good_cert():
    maker = HERE / "make_dummy_certificate.py"
    if not maker.exists():
        pytest.skip("make_dummy_certificate.py missing")
    subprocess.run([sys.executable, str(maker)], cwd=HERE,
                   check=True, capture_output=True)
    return json.loads((HERE / "dummy_certificate.json").read_text())


# ---- mutation helpers ----------------------------------------------
def _all_nodes(cert, prefix=()):
    if isinstance(cert, dict):
        for k, v_ in cert.items():
            yield prefix + (k,)
            yield from _all_nodes(v_, prefix + (k,))
    elif isinstance(cert, list):
        for i, v_ in enumerate(cert):
            yield prefix + (i,)
            yield from _all_nodes(v_, prefix + (i,))


def _get_at(cert, path):
    cur = cert
    for k in path:
        cur = cur[k]
    return cur


def _set_at(cert, path, val):
    cur = cert
    for k in path[:-1]:
        cur = cur[k]
    cur[path[-1]] = val


def _delete_at(cert, path):
    try:
        cur = cert
        for k in path[:-1]:
            cur = cur[k]
        if isinstance(cur, dict):
            del cur[path[-1]]
        elif isinstance(cur, list):
            del cur[path[-1]]
        return True
    except (KeyError, IndexError, TypeError):
        return False


def mutations(cert):
    """Yield (desc, mutated_cert) for value mutations and key deletions."""
    for path in _all_nodes(cert):
        if not path:
            continue
        try:
            cur = _get_at(cert, path)
        except (KeyError, IndexError):
            continue

        if not isinstance(cur, (dict, list)):
            if isinstance(cur, bool):
                vals = [not cur]
            elif isinstance(cur, (int, float)):
                vals = [-1 if cur >= 0 else 1, 0]
            elif isinstance(cur, str):
                vals = ["", None]
            else:
                vals = [None]
            for newval in vals:
                if newval == cur:
                    continue
                m = copy.deepcopy(cert)
                _set_at(m, path, newval)
                yield f"set:{'.'.join(map(str, path))}", m

        m = copy.deepcopy(cert)
        if _delete_at(m, path):
            yield f"del:{'.'.join(map(str, path))}", m


# ---- Layer 1: structural -------------------------------------------
def test_checkresult_exists():
    assert hasattr(v, "CheckResult")
    r = v.CheckResult(True, "x", "y")
    assert r.passed is True and r.evidence == "x" and r.detail == "y"
    assert bool(r) is True
    assert bool(v.CheckResult(False)) is False


def test_checks_registry_present():
    assert hasattr(v, "CHECKS") and len(v.CHECKS) >= 8
    for name, fn in v.CHECKS:
        assert isinstance(name, str) and name and callable(fn)


# ---- Layer 2: positive --------------------------------------------
@pytest.mark.parametrize("name,fn", v.CHECKS if hasattr(v, "CHECKS") else [])
def test_check_passes_on_dummy(good_cert, name, fn):
    r = fn(copy.deepcopy(good_cert))
    assert isinstance(r, v.CheckResult), f"{name} returned {type(r).__name__}"
    assert r.passed is True, f"{name} FAIL on dummy: {r.evidence} | {r.detail}"
    assert r.evidence, f"{name} returned empty evidence label"


# ---- Layer 3: substantive -----------------------------------------
@pytest.mark.parametrize("name,fn", v.CHECKS if hasattr(v, "CHECKS") else [])
def test_check_is_substantive(good_cert, name, fn):
    for _desc, mutated in mutations(good_cert):
        try:
            r = fn(mutated)
        except Exception:
            return  # malformed input -> fails closed, good enough
        if isinstance(r, v.CheckResult) and not r.passed:
            return
        if isinstance(r, bool) and not r:
            return
    pytest.fail(f"{name} passed every mutation -- not substantive")


# ---- Specific checks the assignment named -------------------------
def test_tree_missing_N_matrix_fails(good_cert):
    c = copy.deepcopy(good_cert)
    nodes = c["tree"]["nodes"]
    assert nodes, "dummy cert has no tree nodes"
    del nodes[0]["N_matrix"]
    r = v.b3_tree_condition(c)
    assert isinstance(r, v.CheckResult) and r.passed is False
    assert "N_matrix" in (r.detail or "")


def test_tree_evidence_label(good_cert):
    r = v.b3_tree_condition(copy.deepcopy(good_cert))
    assert r.passed is True
    assert r.evidence == "structural assertion"
    assert r.detail == "N_matrix on every node"
    assert r.verified is False


def test_signs_weights_V_false_fails(good_cert):
    c = copy.deepcopy(good_cert)
    c["V_invertible"] = False
    r = v.b4_signs_weights(c)
    assert isinstance(r, v.CheckResult) and r.passed is False


def test_signs_evidence_label(good_cert):
    r = v.b4_signs_weights(copy.deepcopy(good_cert))
    assert r.passed is True
    assert "asserted by input" in r.evidence
    assert "interval arithmetic" in r.evidence
def test_check_coverage_map(good_cert):
    """Document known uncovered fields; fail only on regression (new gaps)."""
    KNOWN_UNCOVERED = {
        "residual_norm", "residual_threshold", "decay_at_infinity", "gradient_decay",
        "layer_decomposition", "multiplier_density", "contraction_ratio", "multiplier_min",
        "fixed_point_ball", "weak_topology_closure", "symmetries", "S", "adjoint_fields",
        "tree.nodes.0.N_matrix", "d_j",
    }
    def is_known_uncovered(desc):
        if ":" not in desc:
            return False
        path = desc.split(":", 1)[1]
        return any(path == p or path.startswith(p + ".") for p in KNOWN_UNCOVERED)

    caught, missed = [], []
    for desc, mutated in mutations(good_cert):
        was_caught = False
        for _name, fn in v.CHECKS:
            try:
                r = fn(mutated)
            except Exception:
                was_caught = True
                break
            if (isinstance(r, v.CheckResult) and not r.passed) or (isinstance(r, bool) and not r):
                was_caught = True
                break
        (caught if was_caught else missed).append(desc)

    new_gaps = [d for d in missed if not is_known_uncovered(d)]
    assert not new_gaps, "New uncovered fields (extend KNOWN_UNCOVERED or add a check): " + repr(new_gaps)
    print(f"\n  Coverage: {len(caught)} caught, {len(missed)} known-uncovered")
