/**
 * The rooms of all running sessions: the last message of each, what is new to
 * the user there, and what was decided. Asked for again while something shows it.
 */

import { defineStore } from "pinia"

import { roomsAPI } from "@/state/rooms/roomsApi"
import { createChangePoller } from "@/platform/ws/serverChanges/poller"

const LOOK_MS = 5000

let watchers = 0
let poller = null

const keyOf = (session, room) => `${session}\n${room}`

export const useRoomsStore = defineStore("rooms", {
  state: () => ({
    /** `{ [session]: { [room]: state } }`, as the server gives it. */
    sessions: {},
    loaded: false,
    /** The decisions of the rooms that were looked at, by session and room. */
    decided: {},
  }),
  getters: {
    stateOf: (state) => (session, room) => state.sessions[session]?.[room] || null,
    /** Whom the user can call from outside a team into its rooms, the same in all: `{ id, name, look }`. */
    outside: (state) => Object.values(state.sessions).flatMap(Object.values)[0]?.callable || [],
    decisionsOf: (state) => (session, room) => state.decided[keyOf(session, room)] || [],
    /** How many messages in all rooms of a session the user has not seen. */
    newIn: (state) => (session) =>
      Object.values(state.sessions[session] || {}).reduce((sum, room) => sum + room.new, 0),
    /** The unread mark of a room with `count` new messages: with an `@` before the number
     * of those that speak to the user, when there are any. */
    newMark: (state) => (session, room, count) => {
      const toYou = state.sessions[session]?.[room]?.to_you
      return count && toYou ? `@${toYou}` : count
    },
    /** The room of a session where something was said last, one with news before the others, as
     * `{ name, ...state }`, or null. */
    newestOf: (state) => (session) =>
      Object.entries(state.sessions[session] || {})
        .filter(([, room]) => room.last)
        .map(([name, room]) => ({ name, ...room }))
        .sort((a, b) => !!b.new - !!a.new || b.last.ts - a.last.ts)[0] || null,
  },
  actions: {
    /** Resolves to `false` when the server gave no answer. */
    async load() {
      try {
        this.sessions = (await roomsAPI.list()) || {}
      } catch (error) {
        // An older server has no rooms to tell of.
        if (error?.response?.status !== 404) return false
        this.sessions = {}
      }
      this.loaded = true
      return true
    },
    /** The user has read a room up to a message. */
    async read(session, room, messageId) {
      const known = this.sessions[session]?.[room]
      if (known) Object.assign(known, { new: 0, first_new: "", to_you: 0 })
      try {
        await roomsAPI.read(session, room, messageId)
      } catch {
        /* it stays new, and the next look says so */
      }
    },
    async loadDecisions(session, room) {
      try {
        this.decided[keyOf(session, room)] = await roomsAPI.decisions(session, room)
      } catch {
        /* those known so far stay */
      }
    },
    async decide(session, room, messageId, decided) {
      await roomsAPI.decide(session, room, messageId, decided)
      await this.loadDecisions(session, room)
    },
    /** Stop all members at once; they stay quiet until something new wakes them. */
    async stopTeam(session, room) {
      await roomsAPI.stop(session, room)
    },
    /** Keep the rooms fresh until the returned function is called. */
    watch() {
      watchers += 1
      poller ||= createChangePoller("rooms", () => this.load(), LOOK_MS, { immediate: true })
      poller.start()
      return () => {
        watchers -= 1
        if (watchers > 0) return
        poller.stop()
        poller = null
      }
    },
  },
})
