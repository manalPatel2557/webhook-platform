"""NFR-COMP-01: verify the fixtures with the official Python library (`standardwebhooks`)."""

import json
import sys
from pathlib import Path

from standardwebhooks.webhooks import Webhook, WebhookVerificationError

cases = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
failed = 0
for case in cases:
    try:
        Webhook(case["secret"]).verify(case["body"].encode(), case["headers"])
        ok = True
    except WebhookVerificationError:
        ok = False
    passed = ok == case["valid"]
    failed += not passed
    print(f"{'PASS' if passed else 'FAIL'} python: {case['name']} (verified={ok})")
sys.exit(1 if failed or not cases else 0)
