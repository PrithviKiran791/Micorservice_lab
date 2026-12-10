# AegisFlow: Lab Criteria Report

Checked on **4 December 2026, 11:10–11:30 IST**, on the team laptop. Every result below comes from a command that was
run then; the commands and their full output are in the evidence files next to this report.

## 1. Environment

| Item | Value |
|---|---|
| Machine | Windows 11 Home, AMD Ryzen 7 5800H (8 cores / 16 threads), 15.4 GB RAM (about 6 GB free) |
| Minikube | v1.39.0, Kubernetes v1.37.0, Docker driver, containerd runtime, **2 CPUs and 3 GB RAM** |
| Tools | Java 17.0.21 (Temurin), Maven 3.10.2, Docker 29.9.3, kubectl 1.36.1, Node 22.22.2; k6 not installed |
| Cluster | namespace `resqnet`: 9 deployments, 11 pods, all `1/1 Running` |
| `BASE_URL` | `http://localhost:8080` through `kubectl -n resqnet port-forward svc/api-gateway 8080:8080`. The Minikube IP and NodePort (`192.168.49.2:30080`) are not reachable from Windows with the Docker driver. |
| Backend URL used by the Pages frontend | `https://collection-nature-meal-interference.trycloudflare.com/api`, compiled into `https://resqnet-lite.pages.dev/assets/index-LZPq4a59.js`. **This tunnel is dead (HTTP 530, Cloudflare error 1033).** |

Evidence: `00-environment.txt`

## 2. Results

| # | Criterion | Status | Evidence in one line | Code that implements it | Evidence file |
|---|---|---|---|---|---|
| 1 | Deployed | **PARTIAL** | 11 pods `1/1 Running` on Minikube. A new public quick tunnel answered `/actuator/health` 200, and 34 of 36 smoke checks passed through it (the 2 failures were caused by no free ambulance, not by a bug). But the Pages frontend calls an old tunnel address that no longer exists, and the phone test was not done. | `k8s/*.yaml`, `scripts/deploy-minikube.ps1`, `scripts/start-public-url.ps1` | `01-deployed.txt` |
| 2 | Handles traffic | **PASS** (quick proof) | 40 authenticated `GET /api/incidents`: all 200, exactly 20 / 20 between the two incident-service pods (from `X-Served-By`). The full load tests are in Prompt 2. | `api-gateway/.../config/GatewayRoutes.java:63-64` (`lb://incident-service`), `k8s/21-incident.yaml` (`replicas: 2`) | `02-handles-traffic.txt` |
| 3 | Database per service | **PASS** | `auth_db`, `incident_db`, `responder_db`, `notification_db`, each owned by its own user. `incident_user` → `auth_db`: `FATAL: permission denied for database "auth_db"`. Each `k8s/2x-*.yaml` points only at its own database. | `k8s/10-postgres.yaml`, `db/init-databases.sh`, `k8s/20-23-*.yaml` (JDBC URL and user) | `03-database.txt` |
| 4 | Cross-service communication | **PASS** | **Sync:** `POST /api/incidents` → 201 `ASSIGNED` to Ambulance Bravo in 52 ms; incident-service and responder-service logs show the call. **Async:** event `incident.assigned` published, notification created 14 ms later; queue `notification.incidents` (0 messages, 1 consumer) bound to `resqnet.events` with key `incident.*`. | `incident-service/.../client/ResponderClient.java`, `.../messaging/IncidentEventPublisher.java`, `notification-service/.../messaging/IncidentEventListener.java` | `04-communication-http.txt` |
| 5 | Resilience | **PASS** | responder-service scaled to 0: report → 201 `PENDING` in 69 ms, `/api/responders` → 503 in 14 ms, login / incidents / notifications → 200. Scaled back: Ready in 16 s; admin dispatch → `ASSIGNED` (after freeing a fire truck). Failover: one incident pod deleted under traffic, **117 of 117 requests 200**, slowest 1.08 s, pod replaced (7/7 PASS). | `ResponderClient.java:43` (`@CircuitBreaker`), `:58` (`assignFallback`), `incident-service/src/main/resources/application.yml` (`resilience4j`), `GatewayRoutes.java:77-78` (GET retry) | `05-resilience.txt` |
| 6 | Service discovery and gateway | **PASS** | Eureka: API-GATEWAY 2, INCIDENT-SERVICE 2, AUTH, RESPONDER, NOTIFICATION 1 each, all UP. Only `api-gateway` is NodePort; the other 8 Services are ClusterIP. `GET` / `POST /internal/responders...` through the gateway → 404. | `discovery-service/`, `GatewayRoutes.java:61-68`, `k8s/30-gateway.yaml` | `06-discovery-gateway.txt` |
| 7 | Security | **PASS** | **13 of 13** checks: no token, garbage, wrong-secret, forged-ADMIN and expired tokens → 401; wrong password → 401; USER dispatch → 403, also with forged `X-User-Role: ADMIN`; `/internal` → 404; CORS allows only `https://resqnet-lite.pages.dev` (`https://evil.example` → 403, no header). jjwt is used only in api-gateway (3 files) and auth-service (1); the other services have none. | `api-gateway/.../security/JwtAuthenticationFilter.java`, `JwtVerifier.java`, `config/GatewayCorsConfig.java` | `07-security.txt` |
| 8 | Testing | **PARTIAL** | JUnit tests exist in 5 of 6 services: api-gateway 30, auth 5, incident 21, responder 4, notification 9 (= 69). The counts match `docs/TEST_REPORT.md`. **discovery-service has 0 tests.** The runs themselves are in Prompt 2. | `*/src/test/java/...`, `scripts/run-unit-tests.ps1`, `.github/workflows/ci.yml` | `08-testing.txt` |

Scripts used: `api_checks.py` (criteria 2, 4, 6, 7) and `resilience_calls.py` (criterion 5), both in this folder.

## 3. What is missing, and the simplest fix

**1. Deployed: PARTIAL.**
- **Problem:** the Pages frontend (`resqnet-lite.pages.dev`) is built with a fixed tunnel address. A quick tunnel gets a new address every time it starts, so the public frontend can't log in or load data right now.
- **Simplest fix for the demo:** start the tunnel and open the tunnel link itself (`https://<random>.trycloudflare.com/`). The gateway also serves the web UI (route `frontend` in `GatewayRoutes.java`), so the whole app works from that one address.
- **Fix for Pages:** set `VITE_API_BASE_URL` in the Cloudflare Pages build settings to the new tunnel address (ending in `/api`) and redeploy, every time the tunnel restarts. A permanent fix is a **named** Cloudflare tunnel with a fixed hostname (needs a Cloudflare account and domain).
- Also: the phone (mobile data) test was not done.

**8. Testing: PARTIAL.**
- discovery-service has no test. Simplest fix: a `@SpringBootTest` `contextLoads()` test (planned in Prompt 2, Part A, if you approve it).

**Demo risk found (not a criterion failure).**
- Every responder is BUSY with old incidents. Before the checks, all 9 were busy, so a new report came back `PENDING` instead of `ASSIGNED`. That's correct behaviour, but it hides the synchronous assignment in a live demo.
- During the checks I resolved incidents 24 and 22 to free a vehicle. They were then used for test incidents 39 and 40, so all 9 are busy again now.
- **Before the demo**, log in as admin and resolve a few old incidents (at least one ambulance) so the first live report shows `ASSIGNED`.

## 4. Not verified

| Item | Why |
|---|---|
| Pages frontend working from a phone on mobile data | Needs a person with a phone. It would fail today anyway, because the frontend's tunnel address is dead (see section 3). |
| Circuit breaker reaching OPEN in the cluster | With responder-service scaled to 0, Eureka removes it. The client then fails with "Service Instance cannot be null", which is not a recorded exception, so the breaker stayed **CLOSED** (failed=0) while the fallback still ran every time. This matches the known behaviour. OPEN is covered by the incident-service unit tests (Prompt 2). |
| Running the unit tests | Prompt 2, Part A. |

## 5. Clean-up and test data

- All replica counts are back to the starting values: api-gateway 2, incident-service 2, the rest 1 (`kubectl -n resqnet get deploy`, end of `05-resilience.txt`).
- The incident-service pod `...-5rfr4` was replaced by `...-2nvrf` (failover test).
- The tunnel is closed, and no `cloudflared` process is running.
- The gateway port-forward on `localhost:8080` is still running for Prompt 2.
- **Data created, not deleted:**
  - users `evaluser111720` and `smoke7306648`, plus the second user the smoke test registers;
  - incidents 38 (PENDING), 39 (ASSIGNED), 40 (ASSIGNED) and 41 (PENDING), with their notifications.
- **Data changed:** old incidents **24** and **22** were resolved by admin, to free a responder.
