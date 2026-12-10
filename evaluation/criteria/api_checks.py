"""API checks for lab criteria 2 (load-balancing proof), 4 (sync + async), 6 (gateway /internal) and 7 (security).

Usage:  python evaluation/criteria/api_checks.py [BASE_URL]
Writes 02-handles-traffic.txt, 04-communication-http.txt, 06-discovery-gateway-http.txt, 07-security.txt next to this file.
The JWT secret is read from the Kubernetes secret only to sign test tokens; it is never printed or saved.
"""
import base64, collections, datetime as dt, hashlib, hmac, json, os, subprocess, sys, time, urllib.error, urllib.request

BASE = (sys.argv[1] if len(sys.argv) > 1 else 'http://localhost:8080').rstrip('/')
HERE = os.path.dirname(os.path.abspath(__file__))
RUN = dt.datetime.now().strftime('%H%M%S')
PAGES = 'https://resqnet-lite.pages.dev'


def call(method, path, body=None, token=None, headers=None):
    h = dict(headers or {})
    if token:
        h['Authorization'] = f'Bearer {token}'
    data = None
    if body is not None:
        data = json.dumps(body).encode()
        h['Content-Type'] = 'application/json'
    req = urllib.request.Request(BASE + path, data=data, method=method, headers=h)
    t0 = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            status, rh, raw = r.status, dict(r.headers), r.read()
    except urllib.error.HTTPError as e:
        status, rh, raw = e.code, dict(e.headers), e.read()
    ms = (time.perf_counter() - t0) * 1000
    try:
        js = json.loads(raw) if raw else None
    except ValueError:
        js = None
    return status, rh, js, ms


def b64(b):
    return base64.urlsafe_b64encode(b).rstrip(b'=').decode()


def make_jwt(secret, claims):
    head = b64(json.dumps({'alg': 'HS256', 'typ': 'JWT'}).encode())
    body = b64(json.dumps(claims).encode())
    sig = hmac.new(secret.encode(), f'{head}.{body}'.encode(), hashlib.sha256).digest()
    return f'{head}.{body}.{b64(sig)}'


def k8s_secret(key):
    out = subprocess.run(['kubectl', '-n', 'resqnet', 'get', 'secret', 'resqnet-secrets', '-o', f'jsonpath={{.data.{key}}}'],
                         capture_output=True, text=True, check=True).stdout
    return base64.b64decode(out).decode()


def writer(name):
    path = os.path.join(HERE, name)
    f = open(path, 'w', encoding='utf-8')
    def w(line=''):
        print(line)
        f.write(line + '\n')
    return w, f


# ---------- shared setup: a test user and the admin ----------
user = f'evaluser{RUN}'
pw = 'Pass@1234'
reg = call('POST', '/api/auth/register', {'username': user, 'password': pw})
login = call('POST', '/api/auth/login', {'username': user, 'password': pw})
tok = login[2]['token']
admin = call('POST', '/api/auth/login', {'username': 'admin', 'password': 'Admin@123'})
atok = admin[2]['token'] if admin[0] == 200 else None

# ---------- 02 Handles traffic (quick proof) ----------
w, f = writer('02-handles-traffic.txt')
w(f'===== 02 Handles traffic (quick proof): {dt.datetime.now().isoformat(timespec="seconds")}  BASE_URL={BASE} =====')
w('40 authenticated GET /api/incidents, counting the X-Served-By response header:')
pods, codes, times = collections.Counter(), collections.Counter(), []
for _ in range(40):
    s, h, _, ms = call('GET', '/api/incidents', token=tok)
    codes[s] += 1
    pods[h.get('X-Served-By', '(missing)')] += 1
    times.append(ms)
w(f'  status codes: {dict(codes)}')
for p, n in pods.most_common():
    w(f'  {p}: {n} ({n * 100 // 40}%)')
w(f'  avg {sum(times) / len(times):.0f} ms, max {max(times):.0f} ms')
f.close()

# ---------- 04 Cross-service communication (HTTP part) ----------
w, f = writer('04-communication-http.txt')
w(f'===== 04 Cross-service communication: {dt.datetime.now().isoformat(timespec="seconds")} =====')
w(f'register {user}: HTTP {reg[0]};  login: HTTP {login[0]} (token received: {bool(tok)})')
body = {'type': 'MEDICAL', 'severity': 'CRITICAL', 'description': 'Lab evaluation: person collapsed (criteria check)',
        'locationText': 'Main Library, Gate 2'}
s, h, js, ms = call('POST', '/api/incidents', body, tok)
inc_id = js.get('id') if js else None
w(f'POST /api/incidents -> HTTP {s} in {ms:.0f} ms, served by {h.get("X-Served-By")}')
w('  response: ' + json.dumps(js))
w('Waiting 3 s for the RabbitMQ event to be consumed...')
time.sleep(3)
s2, h2, js2, ms2 = call('GET', '/api/notifications', token=tok)
mine = [n for n in (js2 or []) if isinstance(n, dict) and n.get('incidentId') == inc_id] if isinstance(js2, list) else js2
w(f'GET /api/notifications -> HTTP {s2} in {ms2:.0f} ms, served by {h2.get("X-Served-By")}')
w('  notifications for incident %s: %s' % (inc_id, json.dumps(mine)))
f.close()

# ---------- 06 gateway: /internal must not be routed ----------
w, f = writer('06-discovery-gateway-http.txt')
w(f'===== 06 Gateway (HTTP part): {dt.datetime.now().isoformat(timespec="seconds")} =====')
for m, p in [('GET', '/internal/responders'), ('POST', '/internal/responders/assign')]:
    s, *_ = call(m, p, {} if m == 'POST' else None, tok)
    w(f'{m} {p} (with a valid token) -> HTTP {s}')
f.close()

# ---------- 07 Security ----------
w, f = writer('07-security.txt')
w(f'===== 07 Security (authentication at the gateway): {dt.datetime.now().isoformat(timespec="seconds")} =====')
secret = k8s_secret('JWT_SECRET')   # used only to sign the expired-token test; never printed
now = int(time.time())
claims = {'iss': 'resqnet-auth', 'sub': '1', 'username': user, 'role': 'USER', 'iat': now - 600}
wrong_secret = make_jwt('this-is-a-completely-different-secret-0123456789', {**claims, 'exp': now + 600})
expired = make_jwt(secret, {**claims, 'exp': now - 60})
admin_forged = make_jwt('this-is-a-completely-different-secret-0123456789', {**claims, 'role': 'ADMIN', 'exp': now + 600})
del secret

target = inc_id or 1
rows = []
def test(name, expected, fn):
    got = fn()
    ok = got == expected if isinstance(expected, int) else expected(got)
    rows.append((name, expected if isinstance(expected, int) else 'see note', got, 'PASS' if ok else 'FAIL'))

test('GET /api/incidents, no token', 401, lambda: call('GET', '/api/incidents')[0])
test('GET /api/incidents, "Bearer garbage"', 401, lambda: call('GET', '/api/incidents', token='garbage')[0])
test('GET /api/incidents, token signed with a different secret', 401, lambda: call('GET', '/api/incidents', token=wrong_secret)[0])
test('GET /api/incidents, ADMIN token signed with a different secret', 401, lambda: call('GET', '/api/incidents', token=admin_forged)[0])
test('GET /api/incidents, expired token (real secret, exp in the past)', 401, lambda: call('GET', '/api/incidents', token=expired)[0])
test('POST /api/auth/login, wrong password', 401, lambda: call('POST', '/api/auth/login', {'username': user, 'password': 'WrongPass@1'})[0])
test('GET /api/incidents, valid USER token (control)', 200, lambda: call('GET', '/api/incidents', token=tok)[0])
test(f'POST /api/incidents/{target}/dispatch, USER token', 403, lambda: call('POST', f'/api/incidents/{target}/dispatch', token=tok)[0])
test(f'POST /api/incidents/{target}/dispatch, USER token + forged X-User-Role: ADMIN', 403,
     lambda: call('POST', f'/api/incidents/{target}/dispatch', token=tok, headers={'X-User-Role': 'ADMIN', 'X-User-Id': '1'})[0])
test('POST /internal/responders/assign through the gateway', 404, lambda: call('POST', '/internal/responders/assign', {}, tok)[0])
test('GET /actuator/health, no token (public)', 200, lambda: call('GET', '/actuator/health')[0])

def preflight(origin):
    s, h, *_ = call('OPTIONS', '/api/incidents', headers={'Origin': origin, 'Access-Control-Request-Method': 'GET'})
    return s, h.get('Access-Control-Allow-Origin')
pf_ok = preflight(PAGES)
pf_bad = preflight('https://evil.example')
rows.append((f'OPTIONS preflight, Origin {PAGES}', 'ACAO = that origin', f'HTTP {pf_ok[0]}, ACAO={pf_ok[1]}', 'PASS' if pf_ok[1] == PAGES else 'FAIL'))
rows.append(('OPTIONS preflight, Origin https://evil.example', 'not allowed', f'HTTP {pf_bad[0]}, ACAO={pf_bad[1]}', 'PASS' if not pf_bad[1] else 'FAIL'))

w(f'{"Test":<78} {"Expected":<20} {"Got":<34} Result')
for r in rows:
    w(f'{r[0]:<78} {str(r[1]):<20} {str(r[2]):<34} {r[3]}')
w(f'\n{sum(r[3] == "PASS" for r in rows)} of {len(rows)} passed')
f.close()
print(f'\nTest user created: {user}; incident id: {inc_id}')
