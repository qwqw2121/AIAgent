#!/usr/bin/env bash
set -e
cd "$(dirname "$0")/../.."
mkdir -p eval/results
DEEPEVAL_RESULTS_FOLDER=./eval/results/deepeval PYTHONPATH=. \
  deepeval test run eval/deep_eval/test_agent.py "$@"