"""Read one draft subject from stdin and apply the example's local style rules."""
import json
import sys

lines = sys.stdin.read().splitlines()
valid = (len(lines) == 1 and 1 <= len(lines[0].strip()) <= 72
         and not lines[0].strip().endswith('.'))
print(json.dumps({'valid': valid}))
sys.exit(0 if valid else 1)
