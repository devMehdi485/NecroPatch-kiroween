import json
import sys

def allocate(total, units):
    if units <= 0:
        return {"error": "invalid units"}
    return {"share": total / units}

data = json.load(sys.stdin)
print json.dumps(allocate(data["total"], data["units"]))
