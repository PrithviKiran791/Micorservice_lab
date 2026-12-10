// k6 load test for AegisFlow / ResQNet Lite (Microservices Lab, criterion "Handles traffic").
//
// Reviewed for k6 v2.4.0 (grafana/k6 Docker image). One change from the reference script:
//   the textSummary helper was imported from https://jslib.k6.io at run time. That needs internet during every run,
//   and the network here was unreliable, so handleSummary() and that import were removed. k6's built-in end-of-test
//   summary is printed instead, and the JSON summary is written with the CLI flag  --summary-export=<file>
//   (the run wrapper evaluation/testing/run_k6_level.sh passes it; it replaces the OUT variable).
//
// What one virtual user (VU) does, again and again, like a real user of the app:
//   1. GET  /api/incidents       (its own incidents)
//   2. GET  /api/responders      (responder list)
//   3. GET  /api/notifications   (its own notifications)
//   4. sometimes POST /api/incidents (reports an emergency; default 3% of loops)
//   5. waits 2-5 seconds ("think time"), then repeats
//
// Logging in is slow on purpose (BCrypt), so we do NOT log in 15,000 times. setup() creates a pool of
// USERS accounts once and every VU borrows one token. This tests the services, not the password hashing.
//
// Env vars:
//   BASE_URL    gateway address, no trailing slash (here http://192.168.49.2:30080 from the "minikube" Docker network)
//   VUS         peak virtual users for this run (default 100)
//   RAMP        ramp-up time (default 1m)      HOLD   time at peak (default 3m)
//   USERS       size of the account pool (default 300)
//   POST_RATIO  share of loops that also report an incident, 0..1 (default 0.03)
//   MODE        "load" (default) or "resilience" (accepts 503 from /api/responders while that service is scaled to 0)

import http from 'k6/http';
import { check, sleep } from 'k6';
import { Counter, Rate } from 'k6/metrics';

const BASE_URL = (__ENV.BASE_URL || 'http://localhost:8080').replace(/\/$/, '');
const VUS = parseInt(__ENV.VUS || '100', 10);
const RAMP = __ENV.RAMP || '1m';
const HOLD = __ENV.HOLD || '3m';
const USERS = parseInt(__ENV.USERS || '300', 10);
const POST_RATIO = parseFloat(__ENV.POST_RATIO || '0.03');
const MODE = __ENV.MODE || 'load';

// Custom metrics so the report can say exactly what happened.
const incidentsAssigned = new Counter('incidents_assigned');   // POST answered ASSIGNED (a responder was free)
const incidentsPending = new Counter('incidents_pending');     // POST answered PENDING (no responder free, or responder-service down)
const businessOk = new Rate('business_ok');                    // every check that passed / failed

export const options = {
  discardResponseBodies: true,     // saves memory with many VUs; bodies are kept only where we need them
  setupTimeout: '10m',             // creating the account pool takes time (BCrypt)
  summaryTrendStats: ['avg', 'min', 'med', 'p(90)', 'p(95)', 'p(99)', 'max'],
  scenarios: {
    users: {
      executor: 'ramping-vus',
      startVUs: 0,
      stages: [
        { duration: RAMP, target: VUS },   // ramp up
        { duration: HOLD, target: VUS },   // hold at peak
        { duration: '30s', target: 0 },    // ramp down
      ],
      gracefulRampDown: '30s',
    },
  },
  thresholds: {
    // Pass/fail rule for one level. abortOnFail stops early so a crashing cluster is not hammered for minutes.
    http_req_failed: [{ threshold: 'rate<0.05', abortOnFail: true, delayAbortEval: '30s' }],
    http_req_duration: [{ threshold: 'p(95)<2000', abortOnFail: true, delayAbortEval: '30s' }],
    // Per-endpoint numbers appear in the summary because each has its own threshold.
    'http_req_duration{name:list_incidents}': ['p(95)<2000'],
    'http_req_duration{name:list_responders}': ['p(95)<2000'],
    'http_req_duration{name:list_notifications}': ['p(95)<2000'],
    'http_req_duration{name:report_incident}': ['p(95)<3000'],
    business_ok: ['rate>0.95'],
  },
};

const JSON_HEADERS = { 'Content-Type': 'application/json' };

// Runs once before the test: make sure USERS accounts exist and collect one token per account.
export function setup() {
  const health = http.get(`${BASE_URL}/actuator/health`, { responseType: 'text' });
  if (health.status !== 200) {
    throw new Error(`Gateway not healthy at ${BASE_URL}/actuator/health (status ${health.status}). Stop and fix BASE_URL.`);
  }

  const tokens = [];
  const chunk = 20;   // 20 parallel requests at a time, gentle on auth-service
  for (let start = 1; start <= USERS; start += chunk) {
    const ids = [];
    for (let i = start; i < start + chunk && i <= USERS; i++) ids.push(i);

    // Register (409 = already exists from an earlier run, which is fine).
    http.batch(ids.map((i) => ({
      method: 'POST',
      url: `${BASE_URL}/api/auth/register`,
      body: JSON.stringify({ username: `k6user${i}`, password: 'Pass@1234' }),
      params: { headers: JSON_HEADERS, tags: { name: 'setup_register' },
                responseCallback: http.expectedStatuses(201, 409) },
    })));

    const logins = http.batch(ids.map((i) => ({
      method: 'POST',
      url: `${BASE_URL}/api/auth/login`,
      body: JSON.stringify({ username: `k6user${i}`, password: 'Pass@1234' }),
      params: { headers: JSON_HEADERS, tags: { name: 'setup_login' }, responseType: 'text' },
    })));
    logins.forEach((r) => {
      if (r.status === 200) tokens.push(r.json('token'));
    });
  }
  if (tokens.length < USERS * 0.9) {
    throw new Error(`Only ${tokens.length}/${USERS} logins worked. auth-service is not healthy; stop here.`);
  }
  console.log(`setup: ${tokens.length} tokens ready, target ${VUS} VUs, mode=${MODE}`);
  return { tokens };
}

const TYPES = ['MEDICAL', 'FIRE', 'POLICE'];
const SEVERITIES = ['LOW', 'MEDIUM', 'CRITICAL'];

export default function (data) {
  const token = data.tokens[(__VU - 1) % data.tokens.length];
  const auth = { headers: { Authorization: `Bearer ${token}` } };

  const r1 = http.get(`${BASE_URL}/api/incidents`, { ...auth, tags: { name: 'list_incidents' } });
  businessOk.add(check(r1, { 'incidents 200': (r) => r.status === 200 }));

  // In resilience mode responder-service is scaled to 0, so 503 here is the correct, expected answer.
  const respParams = { ...auth, tags: { name: 'list_responders' } };
  if (MODE === 'resilience') respParams.responseCallback = http.expectedStatuses(200, 503);
  const r2 = http.get(`${BASE_URL}/api/responders`, respParams);
  businessOk.add(check(r2, { 'responders 200 (or 503 in resilience mode)':
    (r) => r.status === 200 || (MODE === 'resilience' && r.status === 503) }));

  const r3 = http.get(`${BASE_URL}/api/notifications`, { ...auth, tags: { name: 'list_notifications' } });
  businessOk.add(check(r3, { 'notifications 200': (r) => r.status === 200 }));

  if (Math.random() < POST_RATIO) {
    const body = JSON.stringify({
      type: TYPES[Math.floor(Math.random() * TYPES.length)],
      severity: SEVERITIES[Math.floor(Math.random() * SEVERITIES.length)],
      description: `k6 load test incident (VU ${__VU}, iteration ${__ITER})`,
      locationText: 'Load test - not a real emergency',
    });
    const r4 = http.post(`${BASE_URL}/api/incidents`, body, {
      headers: { ...auth.headers, ...JSON_HEADERS },
      tags: { name: 'report_incident' },
      responseType: 'text',   // we need the body to read the status
    });
    const ok = check(r4, { 'report 201': (r) => r.status === 201 });
    businessOk.add(ok);
    if (ok) {
      const status = r4.json('status');
      if (status === 'ASSIGNED') incidentsAssigned.add(1);
      else if (status === 'PENDING') incidentsPending.add(1);
    }
  }

  sleep(2 + Math.random() * 3);   // think time 2-5 s, like a person reading the screen
}
