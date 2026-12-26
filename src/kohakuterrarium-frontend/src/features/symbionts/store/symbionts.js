/** Every Symbiont of this account, asked for again while something shows them. */

import { ElMessage } from "element-plus"
import { defineStore } from "pinia"

import { keepRemarks } from "@/features/questions/remarks"
import { symbiontsAPI } from "@/features/symbionts/api"
import { apiErrorDetail } from "@/platform/api/apiErrors"
import { createChangePoller } from "@/platform/ws/serverChanges/poller"

const LOOK_MS = 10000

let watchers = 0
let interval = null

export const useSymbiontsStore = defineStore("symbionts", {
  state: () => ({
    /** @type {object[]} rows of the list, as the server gives them */
    symbionts: [],
    /** @type {{guest_id: string, expires_at: number}[]} */
    invitations: [],
    loaded: false,
    // When the list came.
    readAt: 0,
    // Nobody can manage this KT from outside: an older server.
    missing: false,
    /** Ids whose record is deleted, or will be when the time to undo is over. */
    forgotten: [],
  }),
  getters: {
    here: (state) => state.symbionts.filter((one) => one.here),
    byId: (state) => (id) => state.symbionts.find((one) => one.id === id) || null,
  },
  actions: {
    /** Resolves to `false` when the server gave no answer. */
    async load() {
      try {
        const listed = await symbiontsAPI.list()
        Object.assign(this, { ...listed, missing: false, loaded: true, readAt: Date.now() })
      } catch (error) {
        if (![404, 409].includes(error?.response?.status)) return false
        Object.assign(this, {
          symbionts: [],
          invitations: [],
          missing: true,
          loaded: true,
          readAt: Date.now(),
        })
      }
      return true
    },
    /** Answer the version `question` of something the Symbiont `id` asks; a failure is told. */
    async answer(id, question, action, values = {}) {
      try {
        await symbiontsAPI.answer(id, question, action, values)
        keepRemarks(question, [])
      } catch (error) {
        ElMessage.error(apiErrorDetail(error))
      }
      await this.load()
    },
    /** Keep the list fresh until the returned function is called. */
    watch() {
      watchers += 1
      interval ||= createChangePoller("symbionts", () => this.load(), LOOK_MS, { immediate: true })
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
