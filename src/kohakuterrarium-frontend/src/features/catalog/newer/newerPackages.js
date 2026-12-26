import { ElMessage } from "element-plus"
import { defineStore } from "pinia"

import { registryAPI } from "@/platform/api/api"
import { loadPart } from "@/platform/pageVersion/lazyView"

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
        const told = await loadPart(() => import("@/features/catalog/newer/updateTold")).catch(
          () => null,
        )
        if (!told) return ElMessage.error(t("update.partFailed"))
        try {
          if (name) told.tellUpdated(t, name, await registryAPI.update(name))
          else told.tellUpdatedAll(t, await registryAPI.updateAll())
        } catch (err) {
          told.tellFailed(t, err)
        }
      } finally {
        this.updating = false
        await this.load()
      }
    },
  },
})
