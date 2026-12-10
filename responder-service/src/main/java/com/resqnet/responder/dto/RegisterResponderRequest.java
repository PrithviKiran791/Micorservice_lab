package com.resqnet.responder.dto;

import com.resqnet.responder.model.ResponderType;
import jakarta.validation.constraints.NotNull;
import jakarta.validation.constraints.Size;

/** Body of POST /responders/me: a RESPONDER account sets up its own unit. name and zone are optional. */
public record RegisterResponderRequest(
        @NotNull ResponderType type,
        @Size(max = 100) String name,
        @Size(max = 50) String zone) {
}
