# AegisFlow: Testing Report

Tests run on **10 December 2026, 11:10–11:55 IST**, on the team laptop. Every number below comes from a command run
then; the raw output is in the files listed in each section. **Part C (load testing) stopped after the first k6 level
because the laptop did not have enough free memory. The team chose to skip the rest of it** (see section 4).

## 1. Environment

| Item | Value |
|---|---|
| Machine | Windows 11 Home, AMD Ryzen 7 5800H (8 cores / 16 threads), 15.4 GB RAM. About 2.4 GB was free during the tests, with VS Code, ChatGPT and other apps open. |
| Minikube | v1.39.0, Kubernetes v1.37.0, Docker driver, containerd, **2 CPUs and 3 GB RAM** (the Minikube container used 2.8 of 3 GB) |
| Cluster | namespace `resqnet`, 11 pods: api-gateway ×2, incident-service ×2, and one each of auth, responder, notification, discovery, frontend, postgres and rabbitmq |
| JDK | **Temurin 25.0.5.1** for the unit tests. The project targets Java 25 in its uncommitted `pom.xml` changes. Installed for this run from the official Adoptium MSI; SHA-256 checked against the winget manifest. JDK 17.0.21 is also installed. |
| Other tools | Maven 3.10.2, Docker 29.9.3, kubectl 1.36.1, Node 22.22.2, Newman 6.2.2, k6 v2.4.0 (official `grafana/k6` Docker image) |
| `BASE_URL` | API and end-to-end tests: `http://localhost:8080` (`kubectl port-forward svc/api-gateway 8080:8080`). k6: `http://192.168.49.2:30080`, the gateway NodePort reached from the `minikube` Docker network. That avoids the port-forward, which is weak under load. |

Evidence: `00-environment.txt`, `../criteria/00-environment.txt`

## 2. Unit tests (criterion "Testing")

Command: `mvn -B clean test` in each service folder, with `JAVA_HOME` set to JDK 25. Docker was running, because the
responder, incident and notification tests start a real PostgreSQL with Testcontainers. Counts come from
`target/surefire-reports/TEST-*.xml`.

| Service | Test classes | Run | Passed | Failed | Skipped | Time | What the tests cover |
|---|---|---|---|---|---|---|---|
| discovery-service | DiscoveryServiceApplicationTests **(new)** | 3 | 3 | 0 | 0 | 45 s | Eureka server context starts; `/eureka/apps` answers 200; `/actuator/health` is UP |
| auth-service | AuthServiceTest | 5 | 5 | 0 | 0 | 14 s | duplicate username → 409; registration always gives role USER and stores only a BCrypt hash; wrong password and unknown user give the same 401; login returns a token |
| api-gateway | JwtAuthenticationFilterTest, GatewayFrontendRouteTest, GatewayRetryTest, OpsApiTest | 30 | 30 | 0 | 0 | 33 s | bad, expired, wrong-secret, wrong-issuer and unknown-role tokens → 401; forged `X-User-*` headers replaced; UI route; `/internal` → 404; GET retry when one copy is dead, POST never retried; operations API 401/403 |
| responder-service | ResponderServiceConcurrencyTest | 4 | 4 | 0 | 0 | 32 s | 10 simultaneous assignments for 3 ambulances give exactly 3; assign and release are idempotent |
| incident-service | IncidentFlowTest | 21 | 21 | 0 | 0 | 130 s | ASSIGNED; 409 / refused / timeout / 500 → PENDING; circuit breaker opens after 3 failures; dispatch and resolve rules; USER 403; events published, broker failure never fails the request |
| notification-service | NotificationServiceTest | 9 | 9 | 0 | 0 | 173 s | templates; duplicate `eventId` → one notification, also with 8 threads at once; malformed events rejected; listing and mark-read rules |
| **Total (JUnit)** | 9 classes | **72** | **72** | **0** | **0** | | |
| frontend (Vitest) | 10 test files | 75 | 75 | 0 | 0 | 15 s | services, route guards, pages, lab-evaluation logic; `tsc -b` and `npm run build` also succeed |

**Compared with `docs/TEST_REPORT.md`:**
- The counts match for the five existing services: 5, 30, 4, 21 and 9.
- **discovery-service changed from 0 to 3.** The new file is `discovery-service/src/test/java/com/resqnet/discovery/DiscoveryServiceApplicationTests.java` (added with the team's approval, not committed).
- The frontend was not reinstalled with `npm ci`, because the network was unreliable. The tests ran on the existing `node_modules`.

Evidence: `unit-summary.txt`, `unit-<service>.txt` (full Maven output), `unit-frontend.txt`

## 3. End-to-end and API tests

| Test | Result | Notes | Evidence |
|---|---|---|---|
| `scripts/smoke-test.ps1` | **37 / 37 PASS** | The first run gave 35/37: the 2 dispatch/resolve checks failed because all 3 ambulances were held by old incidents (correct behaviour). After admin resolved incidents 34, 28 and 39, the re-run passed 37/37. | `e2e-smoke-test.txt` |
| Postman collection via Newman (folders 0–5) | **43 / 43 assertions, 24 requests, 0 failures**, average response 39 ms | Folder 6 needs responder-service scaled down by hand, so it was not part of this run. An earlier attempt where I overrode `username` made one assertion fail. That was a mistake in my command, not an app bug, and it is noted in the log. | `e2e-newman.txt` |
| Concurrency: 30 MEDICAL reports at the same moment, 3 free ambulances | **PASS** | All 30 answered 201 in 1.63 s. **3 ASSIGNED to 3 different ambulances, 27 PENDING.** `responder_db`: each ambulance holds one incident; the query for an incident held by two responders returned 0 rows. | `e2e-concurrency.txt`, `concurrency_test.py` |
| Duplicate events | **PASS** | `notifications.event_id` has a UNIQUE constraint. The service checks `existsByEventId()` first and treats a unique-constraint violation as "already done". Tests `duplicateEventIdDoesNotCreateASecondNotification` and `sameEventProcessedByManyThreadsAtOnceStillCreatesOnlyOne` prove it. Live table: 92 rows, 92 distinct event IDs. | `e2e-duplicate-events.txt` |

**Why the concurrency result is guaranteed:**
- `ResponderRepository` picks a free responder with `SELECT ... FOR UPDATE SKIP LOCKED`, so two requests can never lock the same row.
- `schema.sql` adds a UNIQUE index on `current_incident_id`, so one incident can never hold two responders.
- A CHECK constraint makes sure BUSY ⇔ has an incident.

## 4. Load testing (criterion "Handles traffic")

### 4.1 Load-balancing proof: PASS

`scripts/load-test.ps1 -BaseUrl http://localhost:8080` with 20 users × 25 rounds × 3 endpoints:

| Measure | Result |
|---|---|
| Requests | 1,500, **all HTTP 200** |
| Throughput | 62 requests/s over 24.1 s |
| Latency | avg 309 ms, p95 801 ms, max 1,698 ms |
| `/api/incidents` split (from `X-Served-By`) | **250 / 250** (50% / 50%) between `incident-service-...-2nvrf` and `...-kj2sj` |

How it works: the gateway routes `/api/incidents/**` to `lb://incident-service`
(`api-gateway/src/main/java/com/resqnet/gateway/config/GatewayRoutes.java:63-64`). For each request, Spring Cloud
LoadBalancer picks one of the instances that Eureka lists.

These numbers are lower than the 127–151 requests/s in `docs/TEST_REPORT.md`. The laptop had far less free memory during
this run (section 1).

The **3-pod split was not run.** It was approved, but Part C was stopped before it.

Evidence: `load-balance-2pods.txt`

### 4.2 k6 stress ladder: stopped at the first level

The script is `k6-load-test.js`: the reference script, reviewed for k6 v2.4.0. One change: the `textSummary` import
from `jslib.k6.io` was removed, because it needs internet during every run. k6's built-in summary and
`--summary-export` are used instead. The wrapper `run_k6_level.sh` runs k6 in Docker on the `minikube` network and
saves `kubectl get pods -w` and `kubectl top` while it runs.

| Level | Result | Requests | Error rate | p95 | Notes |
|---|---|---|---|---|---|
| Smoke 10 | **FAIL (environment)** | 17 | 94% | 14.4 s | The test never got past setup (creating 300 accounts). The cluster was unhealthy at the same moment; see below. |
| 100 → 15,000 | **NOT RUN** | – | – | – | Part C was skipped by the team after the smoke level. |

**What broke, from the evidence:**
- The Minikube container was using **2.8 of its 3 GB**, with ten JVM pods inside, and the laptop had about 2.4 GB free.
- In `kubectl get events`, every pod's readiness and liveness probes timed out, and etcd answered "request timed out".
- **PostgreSQL was restarted by its liveness probe** (`pg_isready` timed out after 1 s).
- auth-service logged `HikariPool-1 - Connection is not available, request timed out after 30000ms (total=10, active=10, idle=0, waiting=6)`.
- `metrics-server` itself stopped answering (`Metrics API not available`).
- This started while the six JUnit runs (each with a Testcontainers PostgreSQL) had just loaded the laptop.

So the 10-user level measured a starved machine, not the application. **No load level passed in this run, and no
ceiling can be claimed from it.** The last measured good result is section 4.1: 20 users, 0 errors.

Evidence: `k6-smoke10.txt`, `summary-smoke10.json`, `watch-smoke10.txt`, `top-smoke10.txt`, `pods-after-smoke10.txt`

### 4.3 Spike, soak, resilience-under-load and failover-under-load: NOT RUN

These were skipped together with the rest of Part C. Related results from the criteria check on 4 December
(`../criteria/05-resilience.txt`) are still valid:
- with responder-service scaled to 0, reports were accepted as PENDING and the other services answered 200;
- deleting one incident-service pod under traffic gave 117 of 117 requests HTTP 200 (slowest 1.08 s).

### 4.4 Charts

**Not produced.** The two charts (requests/s and p95 per level) need at least two completed k6 levels, and only one
aborted level exists. Drawing them from a single failed run would mislead.

## 5. Problems found and simple fixes

| Problem | Effect | Simplest fix |
|---|---|---|
| Minikube has 3 GB for ten JVM pods plus PostgreSQL and RabbitMQ | Health probes time out under any extra load; PostgreSQL gets restarted; load tests can't run | Close other apps before testing and give Minikube more memory (the docs say 4 GB). Changing memory needs `minikube delete` and a redeploy with `--memory=4096`, so it needs the team's approval. Lowering JVM heap sizes also helps. |
| All 9 responders were BUSY with old incidents (again) | A live report shows PENDING instead of ASSIGNED | Before a demo, resolve old incidents as admin |
| responder-service was found scaled to 0 at about 11:48 by an unknown client | Responders returned 503 until it was restored | Restored to 1. Check `kubectl -n resqnet get deploy` before a demo. |
| PostgreSQL liveness probe timeout is 1 s | A busy laptop makes Kubernetes kill a healthy database | Raise `timeoutSeconds` on the postgres probes (e.g. 5 s) in `k8s/10-postgres.yaml` (a code change; ask first) |
| Pages frontend points at an old tunnel address (from the criteria check) | The public frontend can't reach the backend | Open the app through the tunnel link itself, or update `VITE_API_BASE_URL` in Cloudflare Pages after each tunnel start |

## 6. Not verified

| Item | Why |
|---|---|
| k6 levels 100–15,000, spike, soak, resilience and failover under load | Part C skipped by the team: not enough free memory on the laptop |
| 3-pod load-balancing split | Part of the skipped Part C |
| Postman folder 6 (resilience) | Needs responder-service scaled down by hand; resilience was covered by the criteria check |
| `npm ci` clean install | Network unreliable; tests ran on the existing `node_modules` |

## 7. Test data created (nothing deleted)

- **Users:** `conc<timestamp>` (concurrency test); the smoke-test users (`smoke...`); the Newman user (`asha<random>`); possibly a few `k6user<n>` accounts (k6 setup sent 16 requests before it failed; most of them failed).
- **Incidents:** 42 onward, including 30 "Concurrency test n/30" incidents. All have "test" in their description.
- **Changed:** incidents 34, 28 and 39 were resolved by admin, to free the ambulances.
- **Cluster:** responder-service was scaled back to 1. The gateway port-forward on `localhost:8080` is still running.
