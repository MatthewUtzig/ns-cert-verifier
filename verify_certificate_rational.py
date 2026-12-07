#!/usr/bin/env python3
"""Run the existing partial certificate checks with exact rational intervals.

This is an independent standard-library arithmetic backend for the operations
currently used by verify_certificate.py. It does not make the partial verifier
a complete proof-certificate verifier and does not replace the missing data.
"""
import rational_interval
import verify_certificate as verifier


verifier.arb = rational_interval.arb
verifier.ctx = rational_interval.ctx
verifier.HAVE_FLINT = True


if __name__ == "__main__":
    print("Interval backend: exact rational endpoints with outward dyadic sqrt")
    verifier.main()
