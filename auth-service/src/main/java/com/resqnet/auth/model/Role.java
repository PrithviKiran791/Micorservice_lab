package com.resqnet.auth.model;

/**
 * The roles in the system. Stored as text in the database (EnumType.STRING).
 * USER reports incidents, RESPONDER handles the incident it is assigned, ADMIN manages everything.
 * Public registration can create USER or RESPONDER, never ADMIN.
 */
public enum Role {
    USER,
    ADMIN,
    RESPONDER
}
