#!/bin/bash
set -eu
export PYTHONPATH=backend/src:backend/tests
A=doc/audits/wp1-verification/wp1.5-R-independent
echo "$1 -B $A/check.py"
date -u
"$1" -B "$A/check.py"
date -u
