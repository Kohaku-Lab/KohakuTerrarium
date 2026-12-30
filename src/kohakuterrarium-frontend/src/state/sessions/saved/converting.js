/**
 * The saved sessions that are being converted to the present format, for every page: those
 * this one resumes, and those that another window, another device or the server itself does.
 */

import { defineStore } from "pinia"
import { computed, ref } from "vue"

import { sessionLabel } from "@/state/sessions/names/sessionLabels"
import { sessionAPI } from "@/platform/api/api"
import { percentOf, resumeProgress } from "@/platform/api/resumeProgress"
import { watchRuntimeScope } from "@/platform/scope/runtimeScope"
import { createVisibilityInterval } from "@/platform/time/useVisibilityInterval"
import { createChangePoller } from "@/platform/ws/serverChanges/poller"

const POLL_MS = 4000
/** How often the server is asked how far it is while something is converted. */
const FOLLOW_MS = 1000

export const useConvertingStore = defineStore("converting", () => {
  /** `{name, label, percent, since}` of each, as the server told last. */
  const told = ref([])
  let stopScopeWatch = null

  /** `{name, label, percent, since}` of each; `since` in ms since 1970. */
  const rows = computed(() => {
    const own = Object.entries(resumeProgress).filter(([, one]) => one.converts)
    const names = new Set(own.map(([name]) => name))
    // What the page follows itself is newer; another window may have begun it before.
    const mine = own.map(([name, one]) => {
      const known = told.value.find((row) => row.name === name)
      return {
        name,
        label: known?.label || one.label,
        percent: Math.max(percentOf(one) || 0, known?.percent || 0),
        since: Math.min(one.since, known?.since || one.since),
      }
    })
    const others = told.value.filter((row) => !names.has(row.name) && !resumeProgress[row.name])
    return [...mine, ...others]
  })
  const of = (name) => rows.value.find((row) => row.name === name) || null

  async function refresh() {
    try {
      const now = Date.now()
      told.value = (await sessionAPI.converting()).map((row) => ({
        name: row.name,
        label: sessionLabel(row) || row.kt_name || row.name,
        percent: percentOf(row) || 0,
        since: now - row.seconds * 1000,
      }))
    } catch (err) {
      // An older server has no such list.
      if (err?.response?.status === 404 || err?.response?.status === 405) stopAsking()
      else return false
    }
    if (told.value.length) follower.start()
    else follower.stop()
    return true
  }

  const follower = createVisibilityInterval(refresh, FOLLOW_MS)
  const poller = createChangePoller("converting", refresh, POLL_MS, { immediate: true })

  function stopAsking() {
    told.value = []
    follower.stop()
    poller.stop()
  }

  /** Follow the server while the app runs, for this and every later host or login. */
  function start() {
    stopScopeWatch ??= watchRuntimeScope(
      () => {
        stopAsking()
        poller.start()
      },
      { immediate: true },
    )
  }

  function stop() {
    stopScopeWatch?.()
    stopScopeWatch = null
    stopAsking()
  }

  return { rows, of, refresh, start, stop }
})
