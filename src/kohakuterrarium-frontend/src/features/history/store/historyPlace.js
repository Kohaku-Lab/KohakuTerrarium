import { defineStore } from "pinia"
import { shallowRef } from "vue"

import { getRuntimeScope } from "@/platform/scope/runtimeScope"

/**
 * Where the user was in the History list of the touch screens when they left
 * it: what was read, searched and chosen, and how far it was scrolled. Coming
 * back to the same server and project goes on there.
 */
export const useHistoryPlaceStore = defineStore("historyPlace", () => {
  const kept = shallowRef(null)

  function leave(project, place) {
    kept.value = { scope: getRuntimeScope(), project, place }
  }

  function returnTo(project) {
    const { scope, project: left, place } = kept.value || {}
    return place && scope === getRuntimeScope() && left === project ? place : null
  }

  return { kept, leave, returnTo }
})
