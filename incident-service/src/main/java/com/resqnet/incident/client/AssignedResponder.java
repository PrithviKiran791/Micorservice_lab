package com.resqnet.incident.client;

/**
 * The responder that responder-service gave us. (Our own copy of the DTO: services share no classes.)
 * userId = the RESPONDER account behind the unit; null for the seeded units.
 */
public record AssignedResponder(Long responderId, String name, String type, Long userId) {
}
