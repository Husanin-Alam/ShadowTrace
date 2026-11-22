#!/bin/bash
# ShadowTrace one-command demo.
# Starts the practice target, scans it, shows the report, then cleans up.
cd "$(dirname "$0")"
source .venv/bin/activate

echo "=================================================="
echo " ShadowTrace demo"
echo " Step 1/3: starting the test application..."
echo "=================================================="
python test_app/app.py &>/tmp/shadowtrace_testapp.log &
APP_PID=$!
sleep 2

echo
echo "=================================================="
echo " Step 2/3: scanning it with ShadowTrace..."
echo "=================================================="
shadowtrace http://127.0.0.1:5001 --local \
    --ground-truth test_app/ground_truth.json --delay 0.1

echo
echo "=================================================="
echo " Step 3/3: done!"
echo " Full report:  reports/report.md"
echo " Try:          cat reports/report.md"
echo "=================================================="
echo "Press ENTER to stop the test application and exit."
read -r
kill $APP_PID 2>/dev/null
echo "Test application stopped. Demo finished."
