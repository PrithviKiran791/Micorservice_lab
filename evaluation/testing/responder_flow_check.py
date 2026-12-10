"""
End-to-end check of responder accounts through the gateway (http://localhost:8080 by default).

1. Register a RESPONDER account (POLICE unit) and a reporter account; log both in.
2. The responder sets up its unit; GET /api/responders/me returns it.
3. The reporter reports POLICE incidents until one lands on the responder's unit
   (the seeded police units with lower ids are used first).
4. The responder sees only that incident, cannot report or dispatch, and resolves it.
5. Clean-up: an admin resolves the filler incidents, so the seeded units are free again.

Usage:  python evaluation/testing/responder_flow_check.py [BASE_URL]
"""
import json
import sys
import time
import urllib.error
import urllib.request

BASE = (sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8080").rstrip("/")
results = []


def call(method, path, body=None, token=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(BASE + path, data=data, method=method)
    req.add_header("Content-Type", "application/json")
    if token:
        req.add_header("Authorization", "Bearer " + token)
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            raw = r.read()
            return r.status, (json.loads(raw) if raw else None)
    except urllib.error.HTTPError as e:
        raw = e.read()
        try:
            return e.code, json.loads(raw)
        except ValueError:
            return e.code, raw.decode(errors="replace")


def check(name, ok, detail=""):
    results.append(ok)
    print(("PASS " if ok else "FAIL ") + name + (f"  [{detail}]" if detail else ""))


def login(username, password):
    status, body = call("POST", "/api/auth/login", {"username": username, "password": password})
    return body["token"] if status == 200 else None


stamp = time.strftime("%m%d%H%M%S")
resp_user, rep_user, pw = f"test.responder.{stamp}", f"test.reporter.{stamp}", "Pass@1234"

s, b = call("POST", "/api/auth/register", {"username": resp_user, "password": pw, "accountType": "RESPONDER"})
check("register RESPONDER account -> 201 role RESPONDER", s == 201 and b.get("role") == "RESPONDER", f"{s} {b}")
s, b = call("POST", "/api/auth/register", {"username": rep_user, "password": pw})
check("register reporter (no accountType) -> 201 role USER", s == 201 and b.get("role") == "USER", f"{s}")
s, b = call("POST", "/api/auth/register", {"username": f"x.{stamp}", "password": pw, "accountType": "ADMIN"})
check("register with accountType ADMIN -> 400", s == 400, f"{s}")

rt, ut, at = login(resp_user, pw), login(rep_user, pw), login("admin", "Admin@123")
check("all three log in", bool(rt and ut and at))

s, b = call("GET", "/api/responders/me", token=rt)
check("GET /responders/me before setup -> 404", s == 404, f"{s}")
s, unit = call("POST", "/api/responders/me", {"type": "POLICE", "zone": "Test"}, token=rt)
check("POST /responders/me -> 201 AVAILABLE POLICE unit", s == 201 and unit.get("status") == "AVAILABLE" and unit.get("type") == "POLICE", f"{s} {unit}")
s, again = call("POST", "/api/responders/me", {"type": "AMBULANCE"}, token=rt)
check("second POST returns the same unit (one per account)", s == 201 and again.get("id") == unit.get("id"), f"{s} {again.get('id') if isinstance(again, dict) else again}")
s, b = call("GET", "/api/responders/me", token=ut)
check("USER on /responders/me -> 403", s == 403, f"{s}")

fillers, mine = [], None
for i in range(6):
    s, inc = call("POST", "/api/incidents", {"type": "POLICE", "severity": "LOW",
                                             "description": f"Responder flow check {stamp} #{i}", "locationText": "Test"}, token=ut)
    if s != 201:
        check("report POLICE incident", False, f"{s} {inc}")
        break
    who = (inc.get("assignedResponder") or {})
    if who.get("id") == unit.get("id"):
        mine = inc
        break
    fillers.append(inc)
check("an incident lands on the responder's own unit", mine is not None and mine["assignedResponder"].get("userId") is not None,
      f"after {len(fillers)} filler(s)")

if mine:
    s, lst = call("GET", "/api/incidents", token=rt)
    check("responder lists only its own incident", s == 200 and [i["id"] for i in lst] == [mine["id"]], f"{s} {[i['id'] for i in lst] if s == 200 else lst}")
    if fillers:
        s, b = call("GET", f"/api/incidents/{fillers[0]['id']}", token=rt)
        check("responder cannot read someone else's incident -> 403", s == 403, f"{s}")
    s, b = call("POST", "/api/incidents", {"type": "FIRE", "severity": "LOW", "description": "x", "locationText": "x"}, token=rt)
    check("responder cannot report -> 403", s == 403, f"{s}")
    s, b = call("POST", f"/api/incidents/{mine['id']}/dispatch", token=rt)
    check("responder cannot dispatch -> 403", s == 403, f"{s}")
    s, b = call("POST", f"/api/incidents/{mine['id']}/resolve", token=ut)
    check("reporter cannot resolve -> 403", s == 403, f"{s}")
    s, b = call("POST", f"/api/incidents/{mine['id']}/resolve", token=rt)
    check("responder resolves its own incident -> 200 RESOLVED", s == 200 and b.get("status") == "RESOLVED", f"{s}")
    s, b = call("GET", "/api/responders/me", token=rt)
    check("unit is AVAILABLE again", s == 200 and b.get("status") == "AVAILABLE", f"{s} {b.get('status') if isinstance(b, dict) else b}")

for inc in fillers:
    if inc.get("status") == "ASSIGNED":
        call("POST", f"/api/incidents/{inc['id']}/resolve", token=at)
print(f"clean-up: admin resolved {len(fillers)} filler incident(s); test accounts {resp_user}, {rep_user} remain")
print(f"RESULT {sum(results)}/{len(results)} passed")
sys.exit(0 if all(results) else 1)
