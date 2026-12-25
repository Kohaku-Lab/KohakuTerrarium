import { ElMessage } from "element-plus"
import { defineStore } from "pinia"

import { tellUpdated, tellUpdatedAll } from "@/features/catalog/newer/updateTold"
import { saidOfUpdate } from "@/features/chat/message/refused/refusedTool.js"
import { registryAPI } from "@/platform/api/api"
import { apiErrorDetail } from "@/platform/api/apiErrors"

/**
 * The packages of this KT that an update brings forward, `{name, version}` each; a git
 * repository has no version. `updating` is true while an update started here runs.
 */
export const useNewerPackagesStore = defineStore("newerPackages", {
  state: () => ({ packages: [], updating: false }),

  actions: {
    async load() {
      try {
        this.packages = (await registryAPI.newer()).packages || []
      } catch {
        this.packages = []
      }
    },

    /** Updates every package, or the one of `name`, and says what became of it. */
    async update(t, name = "") {
      if (this.updating) return
      this.updating = true
      try {
        if (name) tellUpdated(t, name, await registryAPI.update(name))
        else tellUpdatedAll(t, await registryAPI.updateAll())
      } catch (err) {
        const message = saidOfUpdate(t, apiErrorDetail(err))
        ElMessage.error({ message, customClass: "whitespace-pre-line" })
      } finally {
        this.updating = false
        await this.load()
      }
    },
  },
})
