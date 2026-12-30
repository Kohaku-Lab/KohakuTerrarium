/** Every Gem of this account, asked for again while something shows them. */

import { defineStore } from "pinia"

import { gemsAPI } from "@/state/gems/api"
import { giveSessionHomes } from "@/state/tabs/sessionHome"
import { useTabsStore } from "@/state/tabs/tabs"
import { createChangePoller } from "@/platform/ws/serverChanges/poller"

const LOOK_MS = 15000

/** In `beginChat`: the setup of a new Gem begins with a chat app chosen. */
export const NEW_GEM = "new"

/** The conversation with a Gems stands on its page; that with another creature of its session does not. */
giveSessionHomes((target, conversation) => {
  const gem = useGemsStore().gems.find((one) => one.session_id && one.session_id === target)
  if (!gem || (conversation && !["root", gem.name].includes(conversation))) return null
  return { kind: "gem", id: `gem:${gem.id}`, name: gem.name }
})

let watchers = 0
let interval = null
let reading = null

/** A tab opened by its address, or before the Gem had another name, says the name too. */
function nameTab({ id, name }) {
  if (name) useTabsStore().describeTab(`gem:${id}`, { name })
}

export const useGemsStore = defineStore("gems", {
  state: () => ({
    /** @type {object[]} rows of the list, as the server gives them */
    gems: [],
    loaded: false,
    // This server has no Gems: a laboratory host, or an older KT.
    missing: false,
    // The Gem whose page opens at connecting a chat app, or `NEW_GEM`.
    beginChat: "",
    // The Gem that was just opened to talk to, until its page shows the conversation.
    called: "",
    // What is filled in for a new Gem, until it starts: `{ host, step, draft, … }`.
    begun: null,
    // What is changed in the settings of a Gems and not saved, by its host and id.
    unsaved: {},
  }),
  getters: {
    byId: (state) => (id) => state.gems.find((gem) => gem.id === id) || null,
  },
  actions: {
    /** Read the list; with `join` an answer that is on its way will do. */
    load({ join = false } = {}) {
      if (join && reading) return reading
      const mine = this._read().finally(() => {
        if (reading === mine) reading = null
      })
      reading = mine
      return mine
    },
    /** Resolves to `false` when the server gave no answer. */
    async _read() {
      try {
        const rows = await gemsAPI.list()
        if (!Array.isArray(rows)) return false
        this.gems = rows
        this.gems.forEach(nameTab)
        this.missing = false
        this.loaded = true
      } catch (error) {
        const status = error?.response?.status
        if (![404, 409].includes(status)) return false
        Object.assign(this, { missing: true, gems: [] })
      }
      return true
    },
    /** Put in what an answer said about one Gem. */
    put(gem) {
      const at = this.gems.findIndex((one) => one.id === gem.id)
      if (at < 0) this.gems.push(gem)
      else this.gems[at] = { ...this.gems[at], ...gem }
      nameTab(gem)
    },
    /** Open the first Gem, or the setup of one; `chat` begins at connecting a chat app. */
    async openFirst({ chat = false } = {}) {
      // Of a page that has just begun nobody knows yet whether there is a Gem.
      if (!this.loaded) await this.load()
      const [gem] = this.gems
      if (chat) this.beginChat = gem ? gem.id : NEW_GEM
      if (gem) this.open(gem)
      else useTabsStore().openTab({ kind: "gem", id: "gem" })
    },
    /** Open the page of a Gem at its conversation, also when the page is open at something else. */
    open({ id, name }) {
      this.called = id
      useTabsStore().openTab({ kind: "gem", id: `gem:${id}`, name })
    },
    drop(id) {
      this.gems = this.gems.filter((gem) => gem.id !== id)
    },
    /** Keep the list fresh until the returned function is called. */
    watch() {
      watchers += 1
      const look = () => this.load({ join: true })
      interval ||= createChangePoller("gems", look, LOOK_MS, { immediate: true })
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
