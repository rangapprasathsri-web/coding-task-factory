#!/usr/bin/env bash
set -uo pipefail

mkdir -p /logs/verifier
cd /app

cp /tests/test_feature_completion_candidate_ranking.py /app/tests/test_feature_completion_candidate_ranking.py

python3 - <<'PY'
import json
import subprocess
import sys
from pathlib import Path

reward_path = Path('/logs/verifier/reward.txt')
pass_to_pass = json.loads(Path('/tests/pass_to_pass.json').read_text())
fail_to_pass = json.loads(Path('/tests/fail_to_pass.json').read_text())

if pass_to_pass:
    p2p = subprocess.run(['pytest', '-q', *pass_to_pass], cwd='/app')
    if p2p.returncode != 0:
        print('Regression test failed; reward=0.0')
        reward_path.write_text('0.0\n')
        sys.exit(0)

total = len(fail_to_pass)
if total == 0:
    reward_path.write_text('0.0\n')
    sys.exit(0)

passed = 0
for node_id in fail_to_pass:
    res = subprocess.run(['pytest', '-q', node_id], cwd='/app')
    if res.returncode == 0:
        passed += 1

if passed == total:
    reward = '1.0'
elif passed == 0:
    reward = '0.0'
else:
    reward = f'{passed / total:.4f}'

print(f'fail_to_pass: {passed}/{total} -> reward={reward}')
reward_path.write_text(f'{reward}\n')
PY
