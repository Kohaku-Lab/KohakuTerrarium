/**
 * Whether the signed-in account is limited on the active host. A limited account
 * has its folders, but no commands, terminal, creature's screen, logs or
 * environment.
 */

import { defineStore } from "pinia"

import { useAuthStore } from "@/platform/hosts/auth"
import api from "@/platform/api/api"

/** What a limited account is without, by the id its tabs and tools have. */
const CLOSED_PARTS = new Set(["logs", "env", "terminal", "screen"])

export const useAccessStore = defineStore("access", {
  state: () => ({
    limited: false,
    asked: 0,
  }),

  getters: {
    isOpen: (state) => (part) => !(state.limited && CLOSED_PARTS.has(part)),
  },

  actions: {
    /** Ask the host again, after a login or a change of host. */
    async load() {
      const mine = (this.asked += 1)
      const auth = useAuthStore()
      this.limited = false
      if (!auth.multiUserEnabled || !auth.currentUser || auth.isAdmin) return
      try {
        const { data } = await api.get("/auth/access")
        if (mine === this.asked) this.limited = data.limited === true
      } catch {
        // The host refuses what the account cannot use, whether or not the page knows.
      }
    },
  },
})
