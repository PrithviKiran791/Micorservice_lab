package com.resqnet.responder.controller;

import com.resqnet.responder.dto.RegisterResponderRequest;
import com.resqnet.responder.dto.ResponderResponse;
import com.resqnet.responder.model.ResponderStatus;
import com.resqnet.responder.model.ResponderType;
import com.resqnet.responder.security.CurrentUser;
import com.resqnet.responder.service.ResponderService;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.validation.Valid;
import org.springframework.http.HttpStatus;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.ResponseStatus;
import org.springframework.web.bind.annotation.RestController;

import java.util.List;

/**
 * Endpoints reached through the gateway as /api/responders/**.
 * Any authenticated user may read; the gateway already rejected anonymous callers.
 * /responders/me lets a RESPONDER account set up and see its own unit.
 */
@RestController
@RequestMapping("/responders")
public class ResponderController {

    private final ResponderService service;

    public ResponderController(ResponderService service) {
        this.service = service;
    }

    /** The caller's own unit (RESPONDER accounts). */
    @GetMapping("/me")
    public ResponderResponse mine(HttpServletRequest http) {
        CurrentUser user = CurrentUser.from(http);
        user.requireResponder();
        return service.mine(user.id());
    }

    /** A RESPONDER account sets up its own unit (AVAILABLE at once). Repeating the call returns the same unit. */
    @PostMapping("/me")
    @ResponseStatus(HttpStatus.CREATED)
    public ResponderResponse registerMine(HttpServletRequest http, @Valid @RequestBody RegisterResponderRequest body) {
        CurrentUser user = CurrentUser.from(http);
        user.requireResponder();
        return service.registerMine(user.id(), user.username(), body);
    }

    /** Optional filters, e.g. GET /responders?status=AVAILABLE&type=AMBULANCE. */
    @GetMapping
    public List<ResponderResponse> list(@RequestParam(required = false) ResponderStatus status,
                                        @RequestParam(required = false) ResponderType type) {
        return service.list(status, type);
    }

    @GetMapping("/{id}")
    public ResponderResponse get(@PathVariable Long id) {
        return service.get(id);
    }
}
