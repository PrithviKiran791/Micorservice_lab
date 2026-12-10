
package com.resqnet.gateway.security;

import io.jsonwebtoken.Claims;
import io.jsonwebtoken.JwtException;
import io.jsonwebtoken.Jwts;
import io.jsonwebtoken.security.Keys;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.cloud.gateway.filter.GatewayFilterChain;
import com.resqnet.gateway.config.GatewayRoutes;
import org.springframework.cloud.gateway.filter.GlobalFilter;
import org.springframework.cloud.gateway.route.Route;
import org.springframework.cloud.gateway.support.ServerWebExchangeUtils;
import org.springframework.core.Ordered;
import org.springframework.core.io.buffer.DataBuffer;
import org.springframework.http.HttpHeaders;
import org.springframework.http.HttpMethod;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.http.server.reactive.ServerHttpRequest;
import org.springframework.stereotype.Component;
import org.springframework.web.server.ServerWebExchange;
import reactor.core.publisher.Mono;

import javax.crypto.SecretKey;
import java.nio.charset.StandardCharsets;
import java.time.Instant;
import java.time.temporal.ChronoUnit;
import java.util.Set;

/**
 * THE security control of the whole system
 * (authentication checked at the gateway).
 *
 * A GlobalFilter runs for every request that the gateway routes.
 *
 * 1. Removes client-supplied X-User-* headers.
 * 2. Allows CORS preflight requests.
 * 3. Allows public routes (register, login and frontend static files).
 * 4. Requires and validates JWT for all other requests.
 * 5. Adds trusted identity headers for downstream services.
 * 6. Returns HTTP 401 when authentication fails.
 */
@Component
public class JwtAuthenticationFilter implements GlobalFilter, Ordered {

    private static final Logger log =
            LoggerFactory.getLogger(JwtAuthenticationFilter.class);

    static final String HEADER_ID = "X-User-Id";
    static final String HEADER_NAME = "X-User-Name";
    static final String HEADER_ROLE = "X-User-Role";

    private static final Set<String> ROLES = Set.of("USER", "ADMIN", "RESPONDER");

    private final SecretKey key;
    private final String issuer;

    public JwtAuthenticationFilter(
            @Value("${jwt.secret}") String secret,
            @Value("${jwt.issuer}") String issuer) {

        byte[] bytes = secret.getBytes(StandardCharsets.UTF_8);

        if (bytes.length < 32) {
            throw new IllegalStateException(
                    "JWT_SECRET must be at least 32 characters"
            );
        }

        this.key = Keys.hmacShaKeyFor(bytes);
        this.issuer = issuer;
    }

    @Override
    public int getOrder() {
        return Ordered.HIGHEST_PRECEDENCE;
    }

    @Override
    public Mono<Void> filter(
            ServerWebExchange exchange,
            GatewayFilterChain chain) {

        ServerHttpRequest request = exchange.getRequest();

        // Step 1: Remove client-supplied identity headers.
        // These headers must never be trusted from external clients.
        ServerHttpRequest cleaned = request.mutate().headers(headers -> {
            headers.remove(HEADER_ID);
            headers.remove(HEADER_NAME);
            headers.remove(HEADER_ROLE);
        }).build();

        // Step 2: Allow CORS preflight requests without JWT authentication.
        if (HttpMethod.OPTIONS.equals(request.getMethod())) {
            return chain.filter(
                    exchange.mutate().request(cleaned).build()
            );
        }

        // Step 3: Public routes do not require authentication.
        if (isPublic(exchange)) {
            return chain.filter(
                    exchange.mutate().request(cleaned).build()
            );
        }

        // Step 4: A Bearer token is required for protected routes.
        String authorization = request.getHeaders()
                .getFirst(HttpHeaders.AUTHORIZATION);

        if (authorization == null ||
                !authorization.startsWith("Bearer ")) {

            return unauthorized(exchange, "no bearer token");
        }

        Claims claims;

        try {
            // Verify JWT signature, issuer and expiration.
            claims = Jwts.parser()
                    .verifyWith(key)
                    .requireIssuer(issuer)
                    .build()
                    .parseSignedClaims(
                            authorization.substring(7).trim()
                    )
                    .getPayload();

        } catch (JwtException | IllegalArgumentException e) {

            return unauthorized(
                    exchange,
                    "token rejected: " + e.getClass().getSimpleName()
            );
        }

        // Step 5: Extract and validate user claims.
        String userId = claims.getSubject();
        String username = claims.get("username", String.class);
        String role = claims.get("role", String.class);

        if (userId == null ||
                username == null ||
                role == null ||
                !ROLES.contains(role)) {

            return unauthorized(exchange, "required claims missing");
        }

        // Step 6: Forward verified identity to downstream services.
        ServerHttpRequest authenticated = cleaned.mutate()
                .header(HEADER_ID, userId)
                .header(HEADER_NAME, username)
                .header(HEADER_ROLE, role)
                .build();

        return chain.filter(
                exchange.mutate().request(authenticated).build()
        );
    }

    /**
     * Only registration, login and the frontend route are public.
     */
    private boolean isPublic(ServerWebExchange exchange) {

        // Allow frontend static files.
        Route route = exchange.getAttribute(
                ServerWebExchangeUtils.GATEWAY_ROUTE_ATTR
        );

        if (route != null &&
                GatewayRoutes.FRONTEND_ROUTE_ID.equals(route.getId())) {

            return true;
        }

        ServerHttpRequest request = exchange.getRequest();

        String path = request.getPath().value();

        // Allow registration and login endpoints.
        return HttpMethod.POST.equals(request.getMethod())
                && (
                "/api/auth/register".equals(path) ||
                        "/api/auth/login".equals(path)
        );
    }

    /**
     * Writes the HTTP 401 JSON response directly.
     * Internal failure details are logged, not exposed to clients.
     */
    private Mono<Void> unauthorized(
            ServerWebExchange exchange,
            String reason) {

        String path = exchange.getRequest().getPath().value();

        log.warn(
                "401 for {} {}: {}",
                exchange.getRequest().getMethod(),
                path,
                reason
        );

        String body = "{\"timestamp\":\""
                + Instant.now().truncatedTo(ChronoUnit.SECONDS)
                + "\","
                + "\"status\":401,"
                + "\"error\":\"Unauthorized\","
                + "\"code\":\"UNAUTHORIZED\","
                + "\"message\":\"Missing or invalid token\","
                + "\"path\":\""
                + path.replace("\"", "")
                + "\"}";

        exchange.getResponse().setStatusCode(HttpStatus.UNAUTHORIZED);

        exchange.getResponse()
                .getHeaders()
                .setContentType(MediaType.APPLICATION_JSON);

        DataBuffer buffer = exchange.getResponse()
                .bufferFactory()
                .wrap(body.getBytes(StandardCharsets.UTF_8));

        return exchange.getResponse().writeWith(Mono.just(buffer));
    }
}
