import subprocess
import sys
from pathlib import Path

SRC = Path(__file__).resolve().parent

STEPS = [
    "create_database.py",
    "generate_customers.py",
    "generate_subscriptions.py",
    "generate_billing.py",
    "apply_involuntary_churn.py",
    "generate_usage.py",
    "generate_tickets.py",
    "validate_data.py",
]

for step in STEPS:
    print(f"\n{'=' * 60}\nRunning {step}\n{'=' * 60}")
    result = subprocess.run([sys.executable, str(SRC / step)])
    if result.returncode != 0:
        print(f"\nStopped: {step} failed. Fix the error above and run again.")
        sys.exit(1)

print("\nAll steps finished.")
