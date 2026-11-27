#!/usr/bin/env bash
set -e
cd "$(dirname "$0")"
python3 -m unittest tests.test_mock -v 2>&1 | tail -4
node tests/test_js.js
