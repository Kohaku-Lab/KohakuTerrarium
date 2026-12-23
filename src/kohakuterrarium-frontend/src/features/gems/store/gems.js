/** Every Gem of this account, asked for again while something shows them. */

import { defineStore } from "pinia"

import { createVisibilityInterval } from "@/platform/time/visibilityInterval"
import { gemsAPI } from "@/features/gems/api"

const LOOK_MS = 15000

let watchers = 0
let interval = null

export const useGemsStore = defineStore("gems", {
  state: () => ({
    /** @type {object[]} rows of the list, as the server gives them */
    gems: [],
    loaded: false,
    // This server has no Gems: a laboratory host, or an older KT.
    missing: false,
    // The Gem whose page opens at connecting a chat app.
    beginChat: "",
  }),
  getters: {
    byId: (state) => (id) => state.gems.find((gem) => gem.id === id) || null,
  },
  actions: {
    async load() {
      try {
        this.gems = await gemsAPI.list()
        this.missing = false
        this.loaded = true
      } catch (error) {
        const status = error?.response?.status
        if ([404, 409].includes(status)) Object.assign(this, { missing: true, gems: [] })
      }
    },
    /** Put in what an answer said about one Gem. */
    put(gem) {
      const at = this.gems.findIndex((one) => one.id === gem.id)
      if (at < 0) this.gems.push(gem)
      else this.gems[at] = { ...this.gems[at], ...gem }
    },
    drop(id) {
      this.gems = this.gems.filter((gem) => gem.id !== id)
    },
    /** Keep the list fresh until the returned function is called. */
    watch() {
      watchers += 1
      interval ||= createVisibilityInterval(() => this.load(), LOOK_MS, { immediate: true })
      interval.start()
      return () => {
        watchers -= 1
        if (watchers > 0) return
        interval.stop()
        interval = null
      }
    },
  },
})
