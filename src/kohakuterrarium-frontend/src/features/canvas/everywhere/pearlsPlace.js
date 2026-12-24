import { defineStore } from "pinia"
import { shallowRef } from "vue"

import { getRuntimeScope } from "@/platform/scope/runtimeScope"

/**
 * Where the user was on the page of the pearls when they left it: what was
 * searched, chosen and read, how many there are, and how far it was scrolled
 * (`{query, kind, project, everything, found, top}`).
 * Coming back on the same server goes on there.
 */
export const usePearlsPlaceStore = defineStore("pearlsPlace", () => {
  const kept = shallowRef(null)

  function leave(place) {
    kept.value = { scope: getRuntimeScope(), place }
  }

  function returnTo() {
    const { scope, place } = kept.value || {}
    return place && scope === getRuntimeScope() ? place : null
  }

  return { kept, leave, returnTo }
})
