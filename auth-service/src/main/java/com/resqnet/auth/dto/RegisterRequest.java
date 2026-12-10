package com.resqnet.auth.dto;

import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.Pattern;
import jakarta.validation.constraints.Size;

/**
 * Body of POST /auth/register.
 * "accountType" is optional: USER (default) or RESPONDER. There is deliberately no way to ask for ADMIN;
 * any other value is rejected by the pattern, and unknown JSON fields (such as "role") are ignored.
 */
public record RegisterRequest(
        @NotBlank
        @Size(min = 3, max = 50)
        @Pattern(regexp = "[A-Za-z0-9_.-]*", message = "may contain only letters, digits, '_', '.', '-'")
        String username,

        @NotBlank
        @Size(min = 8, max = 72)   // 72 = BCrypt's maximum input length
        String password,

        @Pattern(regexp = "USER|RESPONDER", message = "must be USER or RESPONDER")
        String accountType) {

    /** A normal citizen account (accountType USER). */
    public RegisterRequest(String username, String password) {
        this(username, password, null);
    }
}
