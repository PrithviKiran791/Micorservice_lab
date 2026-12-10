import type { RegisterResponderRequest, Responder, ResponderStatus, ResponderType } from '../types/api'
import { http } from './http'

// /api/responders: anyone signed in can read; a RESPONDER account can set up and read its own unit (/responders/me).
// It answers 503 while responder-service is down; the pages show that as an unavailable section, not a crash.
export const responderService = {
  async list(filter?: { status?: ResponderStatus; type?: ResponderType }, signal?: AbortSignal): Promise<Responder[]> {
    const { data } = await http.get<Responder[]>('/responders', { params: filter, signal })
    return data
  },

  /** RESPONDER only: the caller's own unit. 404 NOT_FOUND until the unit has been set up. */
  async mine(signal?: AbortSignal): Promise<Responder> {
    const { data } = await http.get<Responder>('/responders/me', { signal })
    return data
  },

  /** RESPONDER only: creates the caller's own unit (AVAILABLE at once). Calling it again returns the same unit. */
  async registerMine(request: RegisterResponderRequest): Promise<Responder> {
    const { data } = await http.post<Responder>('/responders/me', request)
    return data
  },

  async get(id: number, signal?: AbortSignal): Promise<Responder> {
    const { data } = await http.get<Responder>(`/responders/${id}`, { signal })
    return data
  },
}
