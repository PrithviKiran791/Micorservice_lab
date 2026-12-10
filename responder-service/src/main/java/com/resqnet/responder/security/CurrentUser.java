package com.resqnet.responder.security;

import com.resqnet.responder.exception.ApiException;
import jakarta.servlet.http.HttpServletRequest;
import org.springframework.http.HttpStatus;

/**
 * Who is calling? Read ONLY from the X-User-* headers that the gateway set after verifying the JWT.
 * Used only by the /responders/me endpoints; the read endpoints stay open to any authenticated caller.
 */
public record CurrentUser(Long id, String username, String role) {

    public static CurrentUser from(HttpServletRequest request) {
        String id = request.getHeader("X-User-Id");
        String username = request.getHeader("X-User-Name");
        String role = request.getHeader("X-User-Role");
        if (id == null || username == null || role == null) {
            throw new ApiException(HttpStatus.UNAUTHORIZED, "UNAUTHORIZED", "Missing or invalid identity");
        }
        try {
            return new CurrentUser(Long.valueOf(id), username, role);
        } catch (NumberFormatException e) {
            throw new ApiException(HttpStatus.UNAUTHORIZED, "UNAUTHORIZED", "Missing or invalid identity");
        }
    }

    /** Only RESPONDER accounts own a unit: USER and ADMIN get 403. */
    public void requireResponder() {
        if (!"RESPONDER".equals(role)) {
            throw new ApiException(HttpStatus.FORBIDDEN, "FORBIDDEN", "Only responder accounts can do this");
        }
    }
}
