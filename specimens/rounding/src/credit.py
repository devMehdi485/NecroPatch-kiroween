import json
import sys

def settlement(amount):
    """A reversal of a credit must produce the exact opposite adjustment."""
    return int(round(amount))

request = json.load(sys.stdin)
print(json.dumps({"credit": settlement(request["amount"])}))
