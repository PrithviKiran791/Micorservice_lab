"""Timed calls for criterion 5 while responder-service is down. Usage: python resilience_calls.py <phase> [incident_id]
phase 'down': report an incident, list responders/incidents/notifications, login. Prints the PENDING incident id last.
phase 'dispatch': as admin, dispatch <incident_id> (retries up to 6 times, 10 s apart, while it stays PENDING)."""
import json, sys, time, urllib.error, urllib.request

B = 'http://localhost:8080'


def call(method, path, body=None, token=None):
    h = {'Content-Type': 'application/json'}
    if token:
        h['Authorization'] = f'Bearer {token}'
    req = urllib.request.Request(B + path, data=json.dumps(body).encode() if body is not None else None, method=method, headers=h)
    t0 = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            s, raw, hd = r.status, r.read(), r.headers
    except urllib.error.HTTPError as e:
        s, raw, hd = e.code, e.read(), e.headers
    ms = (time.perf_counter() - t0) * 1000
    try:
        js = json.loads(raw)
    except ValueError:
        js = raw.decode(errors='replace')[:200]
    return s, js, ms, hd.get('X-Served-By')


def login(u, p):
    s, js, ms, _ = call('POST', '/api/auth/login', {'username': u, 'password': p})
    return s, (js or {}).get('token') if isinstance(js, dict) else None, ms


phase = sys.argv[1]
if phase == 'down':
    s, tok, ms = login('evaluser111720', 'Pass@1234')
    print(f'POST /api/auth/login (user)                 -> HTTP {s} in {ms:.0f} ms')
    s, js, ms, by = call('POST', '/api/incidents', {'type': 'FIRE', 'severity': 'MEDIUM',
                         'description': 'Lab evaluation: report while responder-service is down', 'locationText': 'Block C'}, tok)
    inc = js.get('id') if isinstance(js, dict) else None
    print(f'POST /api/incidents                         -> HTTP {s} in {ms:.0f} ms, status={js.get("status") if isinstance(js, dict) else js}, id={inc}, by {by}')
    for p in ['/api/responders', '/api/incidents', '/api/notifications']:
        s, js, ms, by = call('GET', p, token=tok)
        extra = f' body={js}' if s >= 400 else f', {len(js)} items' if isinstance(js, list) else ''
        print(f'GET {p:<40} -> HTTP {s} in {ms:.0f} ms{extra}')
    print(f'PENDING_ID={inc}')
else:
    inc = sys.argv[2]
    s, atok, ms = login('admin', 'Admin@123')
    print(f'POST /api/auth/login (admin) -> HTTP {s} in {ms:.0f} ms')
    for attempt in range(1, 7):
        s, js, ms, by = call('POST', f'/api/incidents/{inc}/dispatch', token=atok)
        st = js.get('status') if isinstance(js, dict) else js
        resp = (js.get('assignedResponder') or {}).get('name') if isinstance(js, dict) else None
        print(f'attempt {attempt}: POST /api/incidents/{inc}/dispatch -> HTTP {s} in {ms:.0f} ms, status={st}, responder={resp}')
        if st == 'ASSIGNED':
            break
        time.sleep(10)
