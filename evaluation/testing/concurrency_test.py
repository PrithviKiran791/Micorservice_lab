"""Part B3: 30 MEDICAL incidents reported at the same moment while only the 3 ambulances can take them.
Checks: no responder holds two open incidents, ASSIGNED count == free ambulances before the burst, the rest PENDING.
Usage: python evaluation/testing/concurrency_test.py [BASE_URL]
"""
import json, subprocess, sys, threading, time, urllib.error, urllib.request

B = (sys.argv[1] if len(sys.argv) > 1 else 'http://localhost:8080').rstrip('/')
N = 30


def call(method, path, body=None, token=None):
    h = {'Content-Type': 'application/json'}
    if token:
        h['Authorization'] = f'Bearer {token}'
    req = urllib.request.Request(B + path, data=json.dumps(body).encode() if body is not None else None, method=method, headers=h)
    t0 = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            s, raw = r.status, r.read()
    except urllib.error.HTTPError as e:
        s, raw = e.code, e.read()
    try:
        js = json.loads(raw)
    except ValueError:
        js = None
    return s, js, (time.perf_counter() - t0) * 1000


def psql(sql):
    return subprocess.run(['kubectl', '-n', 'resqnet', 'exec', 'deploy/postgres', '-c', 'postgres', '--',
                           'psql', '-U', 'postgres', '-d', 'responder_db', '-c', sql], capture_output=True, text=True).stdout


admin = call('POST', '/api/auth/login', {'username': 'admin', 'password': 'Admin@123'})[1]['token']
user = f'conc{int(time.time())}'
call('POST', '/api/auth/register', {'username': user, 'password': 'Pass@1234'})
tok = call('POST', '/api/auth/login', {'username': user, 'password': 'Pass@1234'})[1]['token']

# Free every ambulance first so the expected number of ASSIGNED answers is known (3).
for r in call('GET', '/api/responders', token=admin)[1]:
    if r['type'] == 'AMBULANCE' and r['status'] == 'BUSY' and r.get('currentIncidentId'):
        s, *_ = call('POST', f"/api/incidents/{r['currentIncidentId']}/resolve", token=admin)
        print(f"freed {r['name']}: resolved incident {r['currentIncidentId']} -> HTTP {s}")
free = [r['name'] for r in call('GET', '/api/responders', token=admin)[1] if r['type'] == 'AMBULANCE' and r['status'] == 'AVAILABLE']
print(f'free ambulances before the burst: {len(free)} {free}')

results = [None] * N
gate = threading.Barrier(N)


def worker(i):
    gate.wait()   # all 30 threads send at the same moment
    results[i] = call('POST', '/api/incidents', {'type': 'MEDICAL', 'severity': 'CRITICAL',
                      'description': f'Concurrency test {i + 1}/{N}', 'locationText': 'Concurrency test - not real'}, tok)


threads = [threading.Thread(target=worker, args=(i,)) for i in range(N)]
t0 = time.perf_counter()
for t in threads:
    t.start()
for t in threads:
    t.join()
wall = time.perf_counter() - t0

codes = {}
assigned, pending = [], []
for s, js, ms in results:
    codes[s] = codes.get(s, 0) + 1
    if js and js.get('status') == 'ASSIGNED':
        assigned.append((js['id'], js['assignedResponder']['name']))
    elif js and js.get('status') == 'PENDING':
        pending.append(js['id'])
times = sorted(r[2] for r in results)
print(f'\n{N} simultaneous POST /api/incidents finished in {wall:.2f} s: status codes {codes}')
print(f'  latency: median {times[N // 2]:.0f} ms, max {times[-1]:.0f} ms')
print(f'  ASSIGNED: {len(assigned)} -> {assigned}')
print(f'  PENDING : {len(pending)}')
names = [a[1] for a in assigned]
print(f'  distinct responders among ASSIGNED: {len(set(names))}')

print('\nresponder_db, ambulances now:')
print(psql("select id, name, status, current_incident_id from responders where responder_type='AMBULANCE' order by id;"))
print('responder_db, any incident id held by more than one responder (must be 0 rows):')
print(psql('select current_incident_id, count(*) from responders where current_incident_id is not null group by 1 having count(*) > 1;'))

ok = codes == {201: N} and len(assigned) == len(free) and len(set(names)) == len(names) and len(pending) == N - len(free)
print('RESULT:', 'PASS' if ok else 'FAIL',
      f'(expected {len(free)} ASSIGNED to {len(free)} different ambulances and {N - len(free)} PENDING, all 201)')
