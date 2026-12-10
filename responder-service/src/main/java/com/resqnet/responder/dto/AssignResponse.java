package com.resqnet.responder.dto;

/**
 * 200 response of assign: which responder was given to the incident.
 * userId = the RESPONDER account behind the unit (null for seeded units), so incident-service
 * can let that responder see and resolve its own incident.
 */
public record AssignResponse(Long responderId, String name, String type, Long userId) {
}
