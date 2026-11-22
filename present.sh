#!/bin/bash
# ShadowTrace presentation script — optimized for screen recording.
# Runs everything with clear banners and "press Enter" pauses so you can
# narrate while recording. Usage: ./present.sh
cd "$(dirname "$0")"
source .venv/bin/activate
BASE="http://127.0.0.1:5001"

step() {
    echo
    echo "=============================================================="
    echo " $1"
    echo "=============================================================="
    read -r -p ">> press ENTER to continue..."
}

cleanup() { kill "$APP_PID" 2>/dev/null; }
trap cleanup EXIT

echo "############################################################"
echo "#  ShadowTrace — discovering hidden & undocumented APIs     #"
echo "#  Final Year Project demo                                  #"
echo "############################################################"

step "STEP 1: start the practice target (our own vulnerable-by-design site)"
python test_app/app.py &>/tmp/shadowtrace_testapp.log &
APP_PID=$!
sleep 2
echo "Target running at $BASE"

step "STEP 2: what the official documentation admits to"
echo "--- the public OpenAPI spec lists ONLY these paths:"
curl -s "$BASE/openapi.json" | .venv/bin/python -c \
  "import sys, json; [print('  ', p) for p in json.load(sys.stdin)['paths']]"
echo
echo "--- the site looks like a normal portal:"
curl -s "$BASE/" | grep -o "<h1>.*</h1>"

step "STEP 3: the trap — this path does NOT exist, yet the server says 200"
curl -s -o /dev/null -w "GET /api/v3/secret   -> HTTP %{http_code}\n" "$BASE/api/v3/secret"
echo "A naive scanner reports it as REAL. ShadowTrace must see through this."

step "STEP 4: the hidden risk — the OLD API leaks more data than the new one"
echo "--- documented v2 response (clean):"
curl -s "$BASE/api/v2/users"; echo
echo "--- hidden v1 response (note the extra fields):"
curl -s "$BASE/api/v1/users"; echo
echo "Nobody documented v1. Nobody is supposed to know it is still online."

step "STEP 5: run ShadowTrace (read-only, same-origin, rate-limited)"
shadowtrace "$BASE" --local --ground-truth test_app/ground_truth.json --delay 0.2

step "STEP 6: the report — findings first"
sed -n '/## Findings/,/## Rejected/p' reports/report.md | head -60

step "STEP 7: rejected candidates — the baseline killed every decoy"
grep -A14 "## Rejected" reports/report.md | head -16

step "STEP 8: proof of quality — the automated test suite"
pytest | tail -3

echo
echo "############################################################"
echo "#  Demo finished. Thank you for watching!                   #"
echo "############################################################"
