# AegisFlow – Presentation Guide

**AegisFlow – A Scalable Microservices-Based Emergency Response and Incident Coordination Platform.**
*Coordinating Response. Protecting Lives.* (Old name: ResQNet Lite. Internal names such as the `resqnet` namespace,
`resqnet/<service>` images and `com.resqnet.*` packages still use it on purpose.)

| | |
|---|---|
| Repository | https://github.com/PrithviKiran791/Micorservice_lab |
| Frontend (public) | https://resqnet-lite.pages.dev (Cloudflare Pages) |
| Backend | Minikube on the team laptop. Public link: a Cloudflare quick tunnel started with `scripts/start-public-url.ps1` (`https://<random>.trycloudflare.com`, a new address each time). Locally: `kubectl -n resqnet port-forward svc/api-gateway 8080:8080` → http://localhost:8080 |
| Demo login | `admin` / `Admin@123` (ADMIN). Anyone who registers gets role USER. |
| Guide written | 10 December 2026 |
| Results | Criteria checked on **4 Dec 2026** (`evaluation/criteria/CRITERIA_REPORT.md`); tests run on **10 Dec 2026** (`evaluation/testing/TESTING_REPORT.md`). Both on the team laptop: Windows 11, Ryzen 7 5800H, 15.4 GB RAM; Minikube with 2 CPUs and 3 GB. |

> **Java version note.** The working copy targets **Java 25** (`<java.version>25</java.version>` in every `pom.xml`, `eclipse-temurin:25-jre` in
> every Dockerfile, `java-version: '25'` in CI). These changes are **not committed yet**; `main` on GitHub still says Java 17.
> The 72 unit tests below were run with JDK 25.

---

## 1. The app in 30 seconds

- People report emergencies (MEDICAL, FIRE, POLICE).
- The system finds a free responder of the right type (ambulance, fire truck, police unit), assigns it, and notifies the reporter.
- It is built as **six Spring Boot services** behind **one API gateway** that checks a **JWT** on every request.
- Each service has **its own database**.
- Services talk **synchronously** (REST: incident → responder) and **asynchronously** (RabbitMQ event: incident → notification).
- If the responder service is down, a new incident is **still accepted as `PENDING`** and can be dispatched later.
- Everything runs on **Kubernetes (Minikube)**.
- It is a simulation for a lab: no real emergency services are involved.

---

## 2. Architecture

**In one line:** client → API gateway (JWT check) → services, each with its own database. Plus one REST call, one RabbitMQ event, and Eureka for finding services by name.

```text
  Browser (React UI)  /  Postman  /  scripts
              |
              v
   +--------------------------+       registers / looks up       +----------------------+
   | api-gateway  :8080  (x2) | <-----------------------------> |  discovery-service   |
   | JWT check, lb:// routes, |                                  |  Eureka  :8761       |
   | GET retry, serves the UI |                                  +----------------------+
   +--------------------------+                                         ^  (all services register)
      |          |           |            \
      v          v           v             v
 auth-service  incident-service (x2)   responder-service   notification-service
   :8081          :8082                    :8083                :8084
     |              |  --- sync REST ------>  |                     ^
     |              |  POST /internal/        |                     |
     |              |  responders/assign      |                     |
     |              |                                               |
     |              +--- async event --> RabbitMQ exchange "resqnet.events" --> queue "notification.incidents"
     v              v                         v                     v
  auth_db       incident_db              responder_db        notification_db
  '------------ one PostgreSQL 16 server, 4 databases, 4 users -------------'
  ------------------------- all in Minikube namespace "resqnet" -------------------------
```

### Services

Replicas come from `k8s/` and ports from the `containerPort` values.

| Service | Port | Replicas | Database | Job |
|---|---|---|---|---|
| api-gateway | 8080 (NodePort 30080) | 2 | – | Only entry point; checks JWT; routes `/api/**` with `lb://`; retries failed GETs; serves the web UI |
| auth-service | 8081 | 1 | `auth_db` | Register, login, issues JWT (BCrypt passwords) |
| incident-service | 8082 | 2 | `incident_db` | Incidents; sync call to responder-service; publishes events; circuit breaker |
| responder-service | 8083 | 1 | `responder_db` | 9 seeded responders (3 per type); atomic assignment |
| notification-service | 8084 | 1 | `notification_db` | Consumes events; stores notifications (idempotent) |
| discovery-service | 8761 | 1 | – | Eureka registry |
| postgres | 5432 | 1 | – | One PostgreSQL 16 server holding the 4 databases |
| rabbitmq | 5672, 15672 (UI) | 1 | – | `rabbitmq:3-management` |
| frontend | 80 | 1 | – | nginx serving the React build |

### Tech stack

Versions are read from the `pom.xml` files, `frontend/package.json` and the Dockerfiles.

| Area | Technology and version |
|---|---|
| Language / build | Java **25** (working copy; see note above), Maven |
| Backend | Spring Boot **3.5.16**, Spring Cloud **2025.0.3** (Gateway Server WebFlux, Netflix Eureka client and server, LoadBalancer) |
| Data | Spring Data JPA, PostgreSQL **16** (`postgres:16`) |
| Messaging | Spring AMQP, RabbitMQ 3 (`rabbitmq:3-management`) |
| Resilience | Resilience4j (`resilience4j-spring-boot3`) circuit breaker, with timeouts on the REST client |
| Security | jjwt **0.12.6** (gateway and auth-service only), BCrypt strength 10 (`spring-security-crypto`) |
| Tests | JUnit 5, Spring Boot Test, Testcontainers (real PostgreSQL); frontend: Vitest **3.2.7** |
| Frontend | React **19.3.1**, Vite **7.3.8**, TypeScript **5.9.3**, Tailwind CSS **4.3.5**, React Router **7.18.7**, Recharts **3.11.1**, Leaflet **1.9.4** / react-leaflet **5.0.0**, axios **1.21.1** |
| Containers | `eclipse-temurin:25-jre` (6 services), `node:22-alpine` + `nginx:1.27-alpine` (frontend) |
| Platform | Docker, Kubernetes on Minikube (Docker driver, containerd), GitHub Actions CI, Cloudflare Pages + quick tunnel |

### Diagrams (`docs/diagrams/`, sources in `docs/diagrams/sources/*.mmd`)

| File | Shows |
|---|---|
| `01-system-architecture.png` | All services, databases, RabbitMQ, Eureka and the gateway |
| `02-report-incident-sequence.png` | Normal "report an incident" flow, step by step |
| `03-fallback-sequence.png` | The same flow when responder-service is down (fallback → PENDING) |
| `04-event-flow.png` | The RabbitMQ event from incident-service to notification-service |
| `05-database-er.png` | The tables of the four databases |
| `06-minikube-deployment.png` | Pods, Services and the NodePort in the `resqnet` namespace |

---

## 3. Request flows

### 3.1 Report an incident (normal)

1. The client sends `POST /api/incidents` with `Authorization: Bearer <jwt>` to the gateway.
2. The gateway's `JwtAuthenticationFilter` removes any client-sent `X-User-*` headers. It verifies the JWT (signature, issuer, expiry) and adds trusted `X-User-Id / X-User-Name / X-User-Role` headers.
3. The route `incidents` sends the request to `lb://incident-service`. LoadBalancer picks one of the 2 pods listed in Eureka.
4. incident-service **saves** the incident. That save commits at once; there is no open transaction during the remote call.
5. It calls responder-service **synchronously**: `POST /internal/responders/assign` (through `@LoadBalanced RestClient`, 1 s connect and 2 s read timeouts, circuit breaker).
6. responder-service locks one free responder row with `FOR UPDATE SKIP LOCKED`, marks it BUSY and answers.
7. incident-service saves `ASSIGNED`. Then it **publishes** `incident.assigned` to exchange `resqnet.events`.
8. notification-service's `@RabbitListener` gets the event and stores one notification (duplicates are ignored by `event_id`).
9. The client gets `201` with `status: ASSIGNED` and the responder.

### 3.2 Responder service down (fallback)

1. Steps 1–4 are the same.
2. The call to responder-service fails. Either Eureka has no instance ("Service Instance cannot be null"), or the connection is refused, or it times out after 2 s. Or the breaker is OPEN.
3. Resilience4j runs `assignFallback` → `Optional.empty()`.
4. incident-service saves `PENDING` and publishes `incident.pending`. The notification says "Waiting for a responder".
5. The client still gets `201`, with `status: PENDING`, within milliseconds.
6. `GET /api/responders` returns `503 SERVICE_UNAVAILABLE` from the gateway's error handler. Login, incidents and notifications keep working.
7. Later, an admin calls `POST /api/incidents/{id}/dispatch`, which retries the assignment → `ASSIGNED`.

---

## 4. The 8 lab criteria

Status comes from `evaluation/criteria/CRITERIA_REPORT.md` (4 Dec) and `evaluation/testing/TESTING_REPORT.md` (10 Dec).

| Criterion | What the guide asks | How AegisFlow does it | Code (file:line) | Config | Show it live | Status and evidence |
|---|---|---|---|---|---|---|
| **Deployed** | Every service on a server or cluster, reachable from a public or lab URL | 11 pods on Minikube; gateway NodePort 30080; public link through a Cloudflare quick tunnel; frontend on Cloudflare Pages | [start-public-url.ps1](scripts/start-public-url.ps1), [deploy-minikube.ps1](scripts/deploy-minikube.ps1) | [k8s/30-gateway.yaml:108](k8s/30-gateway.yaml#L108) (`type: NodePort`), all of `k8s/` | `kubectl -n resqnet get pods`; `.\scripts\start-public-url.ps1` then open `<url>/actuator/health` | **PARTIAL**: pods all Running; the tunnel gave health 200 and 34/36 smoke checks (2 failures from busy ambulances). But the Pages build points at an old, dead tunnel address. |
| **Handles traffic** | Load test by many users, showing load balancing | Gateway `lb://incident-service` over 2 pods; `X-Served-By` header shows which pod answered | [GatewayRoutes.java:63-64](api-gateway/src/main/java/com/resqnet/gateway/config/GatewayRoutes.java#L63), [ServedByFilter.java:26](auth-service/src/main/java/com/resqnet/auth/config/ServedByFilter.java#L26) | [k8s/21-incident.yaml](k8s/21-incident.yaml) (`replicas: 2`) | `.\scripts\load-test.ps1` | **PASS (load balancing)**: 1,500 requests, all 200, 250/250 split. Large-scale k6 runs **not completed** (laptop out of memory). |
| **Database** | Each service has its own database | One PostgreSQL server; 4 databases, 4 users; `REVOKE CONNECT ... FROM PUBLIC` | [db/init-databases.sh:8-19](db/init-databases.sh#L8) | [k8s/10-postgres.yaml:64](k8s/10-postgres.yaml#L64), JDBC URLs in [k8s/20-auth.yaml:35](k8s/20-auth.yaml#L35), [k8s/21-incident.yaml:37](k8s/21-incident.yaml#L37) | `kubectl -n resqnet exec deploy/postgres -- psql -U postgres -c "\l"` | **PASS**: `incident_user` → `auth_db`: "permission denied" |
| **Cross-service communication** | One sync call and one async event | Sync: incident → responder REST. Async: RabbitMQ topic exchange `resqnet.events` → queue `notification.incidents` | [ResponderClient.java:43-55](incident-service/src/main/java/com/resqnet/incident/client/ResponderClient.java#L43), [IncidentEventPublisher.java:36-43](incident-service/src/main/java/com/resqnet/incident/messaging/IncidentEventPublisher.java#L36), [IncidentEventListener.java:24-27](notification-service/src/main/java/com/resqnet/notification/messaging/IncidentEventListener.java#L24) | [notification RabbitConfig.java:36](notification-service/src/main/java/com/resqnet/notification/messaging/RabbitConfig.java#L36) (binding `incident.*`) | Report an incident, then `GET /api/notifications` | **PASS**: ASSIGNED in 52 ms; notification 14 ms after the event |
| **Resilience** | One service down while the others still answer | Circuit breaker + fallback → PENDING; client timeouts; gateway 503 for the dead service; gateway retries GETs on another copy | [ResponderClient.java:43](incident-service/src/main/java/com/resqnet/incident/client/ResponderClient.java#L43), [:58](incident-service/src/main/java/com/resqnet/incident/client/ResponderClient.java#L58), [GatewayRoutes.java:78-86](api-gateway/src/main/java/com/resqnet/gateway/config/GatewayRoutes.java#L78) | [incident application.yml:31](incident-service/src/main/resources/application.yml#L31) (`resilience4j`), [:27-28](incident-service/src/main/resources/application.yml#L27) (timeouts) | `kubectl -n resqnet scale deploy/responder-service --replicas=0`, report again | **PASS**: PENDING in 69 ms, responders 503, others 200; failover 117/117 requests OK |
| **Service discovery and gateway** | Eureka and one gateway entry point | Eureka server; all services register; only the gateway is NodePort; `/internal/**` never routed | [DiscoveryServiceApplication.java](discovery-service/src/main/java/com/resqnet/discovery/DiscoveryServiceApplication.java), [GatewayRoutes.java:61-68](api-gateway/src/main/java/com/resqnet/gateway/config/GatewayRoutes.java#L61), [RestClientConfig.java:24](incident-service/src/main/java/com/resqnet/incident/config/RestClientConfig.java#L24) | [incident application.yml:68](incident-service/src/main/resources/application.yml#L68) (`defaultZone`) | port-forward 8761, open the Eureka page | **PASS**: API-GATEWAY 2, INCIDENT-SERVICE 2, others 1; `/internal/...` → 404 |
| **Security** | Authentication checked at the gateway | Gateway `GlobalFilter` at highest priority verifies the JWT; services trust only gateway-set headers; role checks in services | [JwtAuthenticationFilter.java:78-79](api-gateway/src/main/java/com/resqnet/gateway/security/JwtAuthenticationFilter.java#L78), [:91-95](api-gateway/src/main/java/com/resqnet/gateway/security/JwtAuthenticationFilter.java#L91), [:125-132](api-gateway/src/main/java/com/resqnet/gateway/security/JwtAuthenticationFilter.java#L125), [CurrentUser.java:34](incident-service/src/main/java/com/resqnet/incident/security/CurrentUser.java#L34) | `JWT_SECRET` from `k8s/01-secrets.yaml` | `curl.exe -i http://localhost:8080/api/incidents` → 401 | **PASS**: 13/13 security checks (no token, garbage, wrong secret, expired → 401; forged role header → 403; evil CORS origin refused) |
| **Testing** | JUnit tests per service, documented | JUnit 5 in all 6 services; Testcontainers PostgreSQL; frontend Vitest; CI on every push | `*/src/test/java/...`, [DiscoveryServiceApplicationTests.java](discovery-service/src/test/java/com/resqnet/discovery/DiscoveryServiceApplicationTests.java) | [.github/workflows/ci.yml](.github/workflows/ci.yml) | `cd incident-service; mvn test` | **PASS (10 Dec)**: 72/72 JUnit + 75/75 frontend. The discovery test is new and not committed. |

---

## 5. Key code to show

### 5.1 Gateway routing by service name (`lb://`)
Each route sends `/api/<x>/**` to a service name; LoadBalancer picks a running copy from Eureka.
[GatewayRoutes.java:61-68](api-gateway/src/main/java/com/resqnet/gateway/config/GatewayRoutes.java#L61)
```java
                .route("auth", r -> r.path("/api/auth/**")
                        .filters(this::standardFilters).uri("lb://auth-service"))
                .route("incidents", r -> r.path("/api/incidents/**")
                        .filters(this::standardFilters).uri("lb://incident-service"))
                .route("responders", r -> r.path("/api/responders/**")
                        .filters(this::standardFilters).uri("lb://responder-service"))
                .route("notifications", r -> r.path("/api/notifications/**")
                        .filters(this::standardFilters).uri("lb://notification-service"))
```

### 5.2 JWT check at the gateway
Forged identity headers are removed first; then the token's signature, issuer and expiry are verified.
[JwtAuthenticationFilter.java:91-95](api-gateway/src/main/java/com/resqnet/gateway/security/JwtAuthenticationFilter.java#L91) and [:125-132](api-gateway/src/main/java/com/resqnet/gateway/security/JwtAuthenticationFilter.java#L125)
```java
        ServerHttpRequest cleaned = request.mutate().headers(headers -> {
            headers.remove(HEADER_ID);
            headers.remove(HEADER_NAME);
            headers.remove(HEADER_ROLE);
        }).build();
```
```java
            claims = Jwts.parser()
                    .verifyWith(key)
                    .requireIssuer(issuer)
                    .build()
                    .parseSignedClaims(
                            authorization.substring(7).trim()
                    )
                    .getPayload();
```

### 5.3 Circuit breaker and fallback
A failing or missing responder-service gives "no responder now" instead of an error. A 409 ("none free") is a normal answer, not a failure.
[ResponderClient.java:43-61](incident-service/src/main/java/com/resqnet/incident/client/ResponderClient.java#L43)
```java
    @CircuitBreaker(name = "responderService", fallbackMethod = "assignFallback")
    public Optional<AssignedResponder> assign(AssignRequest request) {
        try {
            return Optional.ofNullable(restClient.post()
                    .uri("/internal/responders/assign")
                    .body(request)
                    .retrieve()
                    .body(AssignedResponder.class));
        } catch (HttpClientErrorException.Conflict e) {
            log.info("incidentId={} responder-service has no free responder (409)", request.incidentId());
            return Optional.empty();
        }
    }
```
Breaker settings: [application.yml:31-46](incident-service/src/main/resources/application.yml#L31). It judges the last 5 calls (minimum 3), opens at ≥ 50% failures, stays open 10 s, and counts only refused, timeout and 5xx as failures.

### 5.4 Atomic responder assignment
Two simultaneous requests can never get the same responder; nobody waits.
[ResponderRepository.java:34-41](responder-service/src/main/java/com/resqnet/responder/repository/ResponderRepository.java#L34)
```java
    @Query(value = """
            SELECT * FROM responders
            WHERE responder_type = :type AND status = 'AVAILABLE'
            ORDER BY id
            LIMIT 1
            FOR UPDATE SKIP LOCKED
            """, nativeQuery = true)
    Optional<Responder> lockFirstAvailable(@Param("type") String type);
```
Backed by a UNIQUE index on `current_incident_id` ([schema.sql:11](responder-service/src/main/resources/schema.sql#L11)) and called inside `@Transactional assign(...)` ([ResponderService.java:66-67](responder-service/src/main/java/com/resqnet/responder/service/ResponderService.java#L66)).

### 5.5 No remote call inside a database transaction
incident-service saves, commits, calls responder-service, then saves the result, so a slow responder can't hold a database connection.
[IncidentService.java:51-65](incident-service/src/main/java/com/resqnet/incident/service/IncidentService.java#L51)
```java
    public IncidentResponse create(CurrentUser user, CreateIncidentRequest request) {
        Incident incident = repository.save(new Incident(request.type(), request.severity(),
                request.description(), request.locationText(), request.latitude(), request.longitude(),
                user.id(), user.username()));
        log.info("incidentId={} created by userId={} type={} severity={}",
                incident.getId(), user.id(), incident.getType(), incident.getSeverity());
        incident = tryAssign(incident);
        // The incident is saved and committed; now tell notification-service asynchronously (RabbitMQ).
        if (incident.getStatus() == IncidentStatus.ASSIGNED) {
            eventPublisher.publishAssigned(incident);
        } else {
            eventPublisher.publishPending(incident);
        }
        return IncidentResponse.from(incident);
    }
```

### 5.6 RabbitMQ publish and listen
A broker failure is logged, never thrown, so reporting an incident never fails because of RabbitMQ.
[IncidentEventPublisher.java:36-43](incident-service/src/main/java/com/resqnet/incident/messaging/IncidentEventPublisher.java#L36) and [IncidentEventListener.java:24-27](notification-service/src/main/java/com/resqnet/notification/messaging/IncidentEventListener.java#L24)
```java
    private void publish(String routingKey, IncidentEvent event) {
        try {
            rabbitTemplate.convertAndSend(RabbitConfig.EXCHANGE, routingKey, event);
            log.info("incidentId={} published {} eventId={}", event.incidentId(), routingKey, event.eventId());
        } catch (Exception e) {
            log.error("incidentId={} could NOT publish {}: {}", event.incidentId(), routingKey, e.toString());
        }
    }
```
```java
    @RabbitListener(queues = RabbitConfig.QUEUE)
    public void onIncidentEvent(IncidentEvent event) {
        notificationService.recordEvent(event);
    }
```

### 5.7 Idempotent consumer (duplicate events)
RabbitMQ delivers at least once; a repeated `eventId` never creates a second notification.
[NotificationService.java:41-55](notification-service/src/main/java/com/resqnet/notification/service/NotificationService.java#L41)
```java
    public void recordEvent(IncidentEvent event) {
        Notification notification = toNotification(event);

        if (repository.existsByEventId(notification.getEventId())) {
            log.info("incidentId={} duplicate eventId={} ignored", event.incidentId(), event.eventId());
            return;
        }
        try {
            repository.saveAndFlush(notification);
            log.info("incidentId={} notification created for userId={} type={}",
                    event.incidentId(), event.userId(), notification.getType());
        } catch (DataIntegrityViolationException e) {
            log.info("incidentId={} duplicate eventId={} ignored (unique constraint)", event.incidentId(), event.eventId());
        }
    }
```

### 5.8 Database per service
Four users and four databases; only the owner may connect.
[db/init-databases.sh:8-19](db/init-databases.sh#L8)
```bash
    CREATE USER auth_user         WITH PASSWORD '${AUTH_DB_PASSWORD}';
    CREATE USER incident_user     WITH PASSWORD '${INCIDENT_DB_PASSWORD}';
    CREATE USER responder_user    WITH PASSWORD '${RESPONDER_DB_PASSWORD}';
    CREATE USER notification_user WITH PASSWORD '${NOTIFICATION_DB_PASSWORD}';

    CREATE DATABASE auth_db         OWNER auth_user;
    CREATE DATABASE incident_db     OWNER incident_user;
    CREATE DATABASE responder_db    OWNER responder_user;
    CREATE DATABASE notification_db OWNER notification_user;

    -- Only the owner can connect: one service = one database = one user.
    REVOKE CONNECT ON DATABASE auth_db, incident_db, responder_db, notification_db FROM PUBLIC;
```

### 5.9 GET retry at the gateway
If one copy dies mid-request, a GET is tried again and usually lands on the healthy copy. POSTs are never retried.
[GatewayRoutes.java:78-86](api-gateway/src/main/java/com/resqnet/gateway/config/GatewayRoutes.java#L78)
```java
    private GatewayFilterSpec retryGets(GatewayFilterSpec f) {
        return f
                .retry(retry -> retry
                        .setRetries(2)                                        // 1 original try + up to 2 retries
                        .setMethods(HttpMethod.GET)                           // idempotent requests only
                        .setSeries()                                          // do not retry on arbitrary 5xx answers ...
                        .setStatuses(HttpStatus.BAD_GATEWAY, HttpStatus.SERVICE_UNAVAILABLE, HttpStatus.GATEWAY_TIMEOUT) // ... only on these
                        .setExceptions(IOException.class, TimeoutException.class)  // refused / reset / timed out
                        .setBackoff(Duration.ofMillis(50), Duration.ofMillis(500), 2, false)); // wait 50 ms, then 100 ms
```

---

## 6. How to run it

All commands are **Windows PowerShell** unless marked. Use `curl.exe`, not `curl`, which is a PowerShell alias.

**Prerequisites:**
- Docker Desktop running;
- Minikube, kubectl;
- JDK 25 and Maven, for building and unit tests;
- Node 22, for the frontend.

**Deploy on Minikube**
```powershell
minikube start --driver=docker --cpus=4 --memory=4096     # the existing laptop cluster runs with 2 CPUs / 3 GB (see section 10)
.\scripts\deploy-minikube.ps1                            # builds jars + images, minikube image load, kubectl apply, waits
.\scripts\deploy-minikube.ps1 -SkipBuild -SkipImages     # re-apply only
kubectl -n resqnet get pods                              # expect 11 pods 1/1 Running
```

**Port-forwards** (each in its own terminal)
```powershell
kubectl -n resqnet port-forward svc/api-gateway 8080:8080            # app + API: http://localhost:8080
kubectl -n resqnet port-forward svc/discovery-service 8761:8761      # Eureka: http://localhost:8761
kubectl -n resqnet port-forward svc/rabbitmq 15672:15672             # RabbitMQ UI: http://localhost:15672 (resqnet / rabbit-demo)
```

**Databases**
```powershell
kubectl -n resqnet exec deploy/postgres -- psql -U postgres -c "\l"
```

**Public link**
```powershell
.\scripts\start-public-url.ps1               # prints https://<random>.trycloudflare.com ; Ctrl+C closes it
.\scripts\start-public-url.ps1 -Check        # also runs the smoke test through the public link, then closes it
.\scripts\start-public-url.ps1 -Minutes 30   # closes itself after 30 minutes
```
Open the printed address itself in a browser. The gateway serves the full web UI there.

**Run locally without Kubernetes**
```powershell
docker compose up -d                                       # Postgres (4 databases) + RabbitMQ
cd auth-service; mvn spring-boot:run "-Dspring-boot.run.profiles=local"    # repeat per service
```

**Tests**
```powershell
.\scripts\run-unit-tests.ps1          # mvn -B clean test in all 6 services with JDK 25 (overwrites docs/evidence/unit-tests-*.txt)
cd frontend; npm test; npm run build  # Vitest + production build
.\scripts\smoke-test.ps1 -BaseUrl http://localhost:8080          # 37 end-to-end checks
.\scripts\load-test.ps1 -BaseUrl http://localhost:8080 -Users 20 -Rounds 25   # load-balancing proof
.\scripts\demo-resilience.ps1         # the resilience story with PASS/FAIL lines
.\scripts\demo-failover.ps1 -Seconds 30   # delete one incident pod under traffic
newman run postman/ResQNet-Lite.postman_collection.json --env-var baseUrl=http://localhost:8080 --folder "0 - Health" --folder "1 - Security" --folder "2 - Auth" --folder "3 - Incidents" --folder "4 - Notifications" --folder "5 - Responders"
```

**k6** (Git Bash; k6 runs in Docker on the `minikube` network and targets the NodePort)
```bash
bash evaluation/testing/run_k6_level.sh smoke10 -e VUS=10 -e HOLD=1m
bash evaluation/testing/run_k6_level.sh 100 -e VUS=100
```

---

## 7. 5-minute live demo

**Before you start (10 minutes earlier):**
- Close heavy apps (VS Code, browsers with many tabs, other chat apps). The cluster has only 3 GB.
- Check `kubectl -n resqnet get deploy`: responder-service must show `1/1`. It was found at 0 on 10 Dec.
- **Log in as admin and resolve a few old incidents**, so at least one ambulance is AVAILABLE. Otherwise the first report shows PENDING instead of ASSIGNED.
- Paste the `Call` helper from `docs/demo/DEMO_SCRIPT.md` into Terminal 2.

| Time | Show | Command | Expected | Say |
|---|---|---|---|---|
| 0:00 | Cluster | `kubectl -n resqnet get pods` | 11 pods `1/1 Running`, 2 gateways, 2 incident pods | "Six Spring Boot services, Postgres and RabbitMQ run as pods on Minikube." |
| 0:30 | Security | `Call GET /api/incidents` | `HTTP 401` | "The gateway rejects requests without a valid token; the services never see them." |
| 0:50 | Login | `$t = (Call POST /api/auth/login @{username="admin";password="Admin@123"}).token` | token stored | "auth-service checks the BCrypt hash and signs a JWT." |
| 1:10 | Sync call | `Call POST /api/incidents @{type="MEDICAL";severity="CRITICAL";description="Person collapsed";locationText="Library"} $t` | `201`, `status ASSIGNED`, an ambulance | "incident-service called responder-service synchronously; a row lock makes sure no ambulance is given twice." |
| 1:40 | Async event | `Call GET /api/notifications $null $t` | a new notification for that incident | "That came through RabbitMQ: incident-service published, notification-service consumed." |
| 2:00 | Load balancing (30 s) | `.\scripts\load-test.ps1 -Users 10 -Rounds 10` | `/api/incidents` split about 50/50 over 2 pod names | "The gateway asks Eureka and shares requests between the two incident pods." |
| 2:40 | Break a service | `kubectl -n resqnet scale deploy/responder-service --replicas=0` | pod terminates | "I simulate the responder service crashing." |
| 3:00 | Fallback | same `POST /api/incidents` | `201`, `status PENDING`, fast | "Circuit breaker fallback: the incident is accepted instead of failing." |
| 3:20 | Others still answer | `Call GET /api/notifications $null $t`; `Call GET /api/responders $null $t` | notifications 200; responders `HTTP 503` | "Only the dead service's own endpoint fails." |
| 3:40 | Recover | `kubectl -n resqnet scale deploy/responder-service --replicas=1`, then `kubectl -n resqnet get pods -w` until `1/1` | new pod Ready in about 20 s | "Kubernetes brings it back." |
| 4:10 | Dispatch | `Call POST /api/incidents/<pending id>/dispatch $null $t` (wait 10–30 s and repeat if still PENDING) | `ASSIGNED` | "The admin retries and the waiting incident gets a responder." |
| 4:30 | Database per service | `kubectl -n resqnet exec deploy/postgres -- psql -U postgres -c "\l"` | `auth_db`, `incident_db`, `responder_db`, `notification_db` | "Four databases, four users; a service can't connect to another's database." |
| 4:50 | Close | – | – | "Deployment, traffic, database per service, sync + async, resilience, discovery, gateway security and tests." |

**Backup plan if something fails live:**

| Problem | Do this |
|---|---|
| Report comes back PENDING at 1:10 | All responders of that type are busy. Say so (it's correct behaviour), resolve one old incident as admin, and repeat. |
| Dispatch stays PENDING at 4:10 | No free vehicle of that type, or the caches haven't refreshed yet. Wait 15 s, or resolve an old incident first. |
| `Unable to connect` | The port-forward died. Restart `kubectl -n resqnet port-forward svc/api-gateway 8080:8080`. |
| Anything else in the resilience part | `.\scripts\demo-resilience.ps1` runs the whole story with PASS/FAIL lines. |
| Pods `0/1` for a while | Memory is short. Wait 30–60 s; close other apps. |

---

## 8. Testing

Unit tests were run on 10 Dec with JDK 25 (`evaluation/testing/unit-summary.txt`).

| Service | Test classes | Tests | Result | Covers |
|---|---|---|---|---|
| discovery-service | DiscoveryServiceApplicationTests (new) | 3 | PASS | context starts, `/eureka/apps` 200, health UP |
| auth-service | AuthServiceTest | 5 | PASS | duplicate username 409, always role USER, BCrypt only, same 401 for wrong password / unknown user |
| api-gateway | JwtAuthenticationFilterTest, GatewayFrontendRouteTest, GatewayRetryTest, OpsApiTest | 30 | PASS | every bad-token case → 401, forged headers replaced, UI route, `/internal` 404, GET retry, ops API 401/403 |
| responder-service | ResponderServiceConcurrencyTest (Testcontainers) | 4 | PASS | 10 parallel assignments for 3 ambulances → exactly 3; idempotent assign / release |
| incident-service | IncidentFlowTest (Testcontainers, real breaker) | 21 | PASS | ASSIGNED / PENDING paths, breaker opens after 3 failures, admin rules, events |
| notification-service | NotificationServiceTest (Testcontainers) | 9 | PASS | templates, duplicate `eventId` → one notification (also 8 threads), malformed events rejected |
| **Total** | | **72** | **72 passed** | |
| frontend | 10 Vitest files | 75 | PASS | services, route guards, pages, lab-evaluation logic |

**End-to-end:**
- smoke test 37/37;
- Newman 43/43 assertions;
- 30 simultaneous reports → exactly 3 ASSIGNED to 3 different ambulances, 27 PENDING, no double assignment in `responder_db`.

**CI:** `.github/workflows/ci.yml` builds and tests each service (matrix) and the frontend on every push. The working copy uses `java-version: '25'`; the committed file still says `'17'`.

---

## 9. Load and resilience results

**Most important line:** load balancing is proven at 20 users. The big k6 ladder (up to 15,000 users) was **not completed**, because the laptop ran out of memory.

| Test | Result | Source |
|---|---|---|
| Load-balancing proof, 20 users × 25 rounds × 3 endpoints | **1,500 requests, all 200**, 62 req/s, avg 309 ms, p95 801 ms; `/api/incidents` **250 / 250** over 2 pods | `evaluation/testing/load-balance-2pods.txt` |
| k6 smoke, 10 VUs | **FAIL, environment**: Minikube at 2.8 of 3 GB; probes timed out; PostgreSQL restarted by its liveness probe; HikariCP connection timeouts. Not an app result. | `evaluation/testing/k6-smoke10.txt`, `pods-after-smoke10.txt` |
| k6 100 → 15,000 VUs, spike, soak, resilience/failover under load | **NOT RUN**: the team chose to skip them | `TESTING_REPORT.md` section 4 |
| Highest passing k6 level | **None in this run.** The last good measured result is the 20-user test above. | |
| Bottleneck | Memory: ten JVM pods plus PostgreSQL and RabbitMQ in a 3 GB Minikube, on a laptop with about 2.4 GB free | `TESTING_REPORT.md` section 4.2 |
| Responder down (4 Dec) | report → 201 PENDING in 69 ms; `/api/responders` 503; login / incidents / notifications 200 | `evaluation/criteria/05-resilience.txt` |
| Failover (4 Dec) | one incident pod deleted under traffic: **117 / 117 requests 200**, slowest 1.08 s, pod replaced | `evaluation/criteria/05-resilience.txt` |

**Charts:** none. They need at least two completed k6 levels, and none were completed.

---

## 10. Repository map

```text
Micorservice_lab/
  README.md                     project overview, rubric status, how to run
  AGENTS.md                     rules for AI agents and humans working in the repo
  PRESENTATION_GUIDE.md         this guide
  api-gateway/                  Spring Cloud Gateway: routes, JWT filter, CORS, retry, ops API, serves the UI
  auth-service/                 register / login, BCrypt, JWT issuing (auth_db)
  incident-service/             incidents, REST client + circuit breaker, RabbitMQ publisher (incident_db)
  responder-service/            responders, FOR UPDATE SKIP LOCKED assignment, seeder (responder_db)
  notification-service/         RabbitMQ listener, idempotent notifications (notification_db)
  discovery-service/            Eureka server
  frontend/                     React 19 + Vite + TypeScript web UI (nginx image)
  db/init-databases.sh          creates the 4 databases and 4 users
  k8s/                          manifests, applied in file-name order (namespace, secrets, config, postgres, rabbitmq,
                                discovery, 4 services, gateway + RBAC, frontend)
  scripts/                      deploy-minikube, smoke-test, load-test, demo-resilience, demo-failover,
                                run-unit-tests, start-public-url, lib.ps1 (shared helpers)
  postman/                      ResQNet-Lite.postman_collection.json (28 requests with tests)
  docker-compose.yml            local Postgres + RabbitMQ
  .github/workflows/ci.yml      build and test every service and the frontend on push
  docs/                         API_CONTRACT, schema, AUTHENTICATION, Architecture, rules, PRD, ui, tracker,
                                TEST_REPORT, demo/DEMO_SCRIPT, viva/, diagrams/, evidence/
  evaluation/                   criteria/ (CRITERIA_REPORT + evidence), testing/ (TESTING_REPORT + logs, k6 script)
```

---

## 11. Viva questions

1. **Why microservices here?** Each part (auth, incidents, responders, notifications) can fail, scale and change on its own. Resilience: responder down → incidents still accepted (`ResponderClient.java:58`).
2. **Where is authentication checked?** Only at the gateway, in a `GlobalFilter` with highest priority (`JwtAuthenticationFilter.java:78-79`). The services read the trusted `X-User-*` headers.
3. **Can a client fake `X-User-Role: ADMIN`?** No. The gateway removes those headers from every request (`JwtAuthenticationFilter.java:91-95`) and sets them from the verified token. Tested: still 403.
4. **What's inside the JWT?** `sub` = user id, `username`, `role`, issuer `resqnet-auth`, expiry; signed HS256 (`JwtService.java:47-48`).
5. **Which call is synchronous, which asynchronous?** Sync: incident → responder `POST /internal/responders/assign` (`ResponderClient.java:46-50`). Async: `incident.assigned` / `incident.pending` events via RabbitMQ (`IncidentEventPublisher.java:38`).
6. **Why RabbitMQ for notifications?** Reporting shouldn't wait for, or fail because of, notifications. A broker error is only logged (`IncidentEventPublisher.java:40-41`).
7. **What if the same event arrives twice?** `event_id` is UNIQUE; the service checks first and ignores duplicates (`NotificationService.java:44-54`).
8. **How do two reports not get the same ambulance?** `SELECT ... FOR UPDATE SKIP LOCKED` in one transaction (`ResponderRepository.java:34-41`), plus a unique index (`schema.sql:11`). Tested: 30 at once → 3 distinct.
9. **What does the circuit breaker do?** After ≥ 50% failures in the last 5 calls (minimum 3), it opens for 10 s and calls fail fast to the fallback (`application.yml:31-46`).
10. **Why did the breaker stay CLOSED when you scaled the responder to 0?** Eureka removed the instance, and "no instance" isn't a recorded exception. The fallback still ran every time. OPEN is proven in `IncidentFlowTest`.
11. **Why no remote call inside a transaction?** A slow responder would hold a DB connection. incident-service saves, commits, then calls (`IncidentService.java:26-29, 51-65`).
12. **How does service discovery work?** Services register with Eureka (`application.yml:68`). The gateway uses `lb://name`; incident-service uses a `@LoadBalanced RestClient` (`RestClientConfig.java:24`).
13. **How is load balancing shown?** Each response carries `X-Served-By: <pod>` (`ServedByFilter.java:26`). 1,500 requests split 250/250.
14. **Is it really database-per-service with one Postgres?** One server, four databases, four users, `REVOKE CONNECT ... FROM PUBLIC` (`init-databases.sh:19`). Tested: permission denied across databases.
15. **Why is `/internal/**` safe?** The gateway has no route for it (`GatewayRoutes.java:58, 61-68`). It's reachable only inside the cluster. Tested: 404 through the gateway.
16. **What happens when a gateway or incident pod dies?** Kubernetes replaces it, and the gateway retries GETs on another copy (`GatewayRoutes.java:78-86`). Failover test: 117/117 requests OK.
17. **How are passwords stored?** BCrypt strength 10 (`PasswordConfig.java:17`); registration always gives role USER (`AuthService.java:45`).
18. **How do you test with a real database?** Testcontainers starts a throw-away PostgreSQL for responder, incident and notification tests.
19. **Is it hosted in the cloud?** No. Minikube on a laptop; a Cloudflare quick tunnel gives a temporary public link; the frontend is on Cloudflare Pages.
20. **How many users can it handle?** Proven: 20 concurrent users, 0 errors. The design scales by adding replicas and nodes, but on a 3 GB Minikube, memory is the limit (section 9).

---

## 12. Honest limits and next steps

| Limit | Fix |
|---|---|
| The quick tunnel address changes every start; the Pages frontend is built with an old address, so it can't reach the backend now | Demo through the tunnel link itself; or update `VITE_API_BASE_URL` in Cloudflare Pages after each start; long term, a named Cloudflare tunnel with a fixed hostname |
| One laptop, Minikube with 2 CPUs / 3 GB; probes time out and PostgreSQL restarts under load | Give Minikube 4+ GB (needs `minikube delete` and a redeploy), lower JVM heaps, or use a real server or cloud Kubernetes |
| Large load tests (100 → 15,000 users) not completed | Re-run the k6 ladder after freeing memory, or from a bigger machine |
| PostgreSQL liveness probe times out after 1 s | Raise `timeoutSeconds` in `k8s/10-postgres.yaml` |
| One PostgreSQL server for all four databases (single point of failure) | Separate servers or a managed database per service |
| Demo secrets in `k8s/01-secrets.yaml`; the admin password is known; anyone with the tunnel link can use the app | Real secret management; close the tunnel after the demo; change the admin password |
| Old incidents keep all 9 responders busy | Resolve old incidents before demos; add an auto-release or a larger seed |
| Java 25 changes and the new discovery test are not committed | Commit them so GitHub and CI match what was tested |
