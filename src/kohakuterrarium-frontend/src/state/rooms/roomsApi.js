/** What the server knows of the rooms of running sessions. */

import api from "@/platform/api/api"

const of = (session, room) =>
  `/sessions/rooms/${encodeURIComponent(session)}/${encodeURIComponent(room)}`

export const roomsAPI = {
  /**
   * `{ [session]: { [room]: { last, new, first_new, decisions, decided_last, callable, called } } }`;
   * `callable` are the Gems and Symbionts to name there, `called` what became of that.
   */
  async list() {
    return (await api.get("/sessions/rooms")).data
  },
  async read(session, room, messageId = "") {
    return (await api.post(`${of(session, room)}/read`, { message_id: messageId })).data
  },
  /** `{ stopped }`: whether a member was at work. */
  async stop(session, room) {
    return (await api.post(`${of(session, room)}/stop`)).data
  },
  /** Let members, all or `creatures` by id, read now what they would later; `{ readers }`. */
  async readNow(session, room, creatures = null) {
    return (await api.post(`${of(session, room)}/read-now`, creatures ? { creatures } : {})).data
  },
  /** The messages that settled something, newest first. */
  async decisions(session, room) {
    return (await api.get(`${of(session, room)}/decisions`)).data.messages
  },
  async decide(session, room, messageId, decided) {
    const url = `${of(session, room)}/decisions/${encodeURIComponent(messageId)}`
    await (decided ? api.put(url) : api.delete(url))
  },
  /** `{ messages, more }`: the newest messages with every word of `q`. */
  async find(session, room, q, options = {}) {
    return (await api.get(`${of(session, room)}/find`, { params: { q }, ...options })).data
  },
}
