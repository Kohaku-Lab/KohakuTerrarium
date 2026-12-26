/** The process that runs the creatures of this account, when they have one of their own. */

import { defineStore } from "pinia"
import { computed, ref } from "vue"

import { watchRuntimeScope } from "@/platform/scope/runtimeScope"
import { ownNodeAPI } from "@/platform/api/api"
import { clockTime } from "@/platform/time/clockTime"
import { createChangePoller } from "@/platform/ws/serverChanges/poller"

const POLL_MS = 4000
const IN_SERVER = { separate: false, state: "ready" }
/** The states in which a page says something, besides `stopped`. */
const HOLDS_UP = new Set(["restarting", "busy"])

export const useNodeProcessStore = defineStore("nodeProcess", () => {
  /**
   * `{separate, state, since, crashes, exit_code, next_try, left_out, hangs, disk_full,
   * replaced}`, and `old_code`: `{packages, losses, at_next_start}` while updated packages are
   * not in use yet.
   */
  const status = ref(IN_SERVER)
  const asking = ref(false)
  let stopScopeWatch = null

  const isSeparate = computed(() => status.value.separate)
  const isStopped = computed(() => isSeparate.value && status.value.state === "stopped")
  /** Whether it has not answered for so long that a restart is offered. */
  const hangs = computed(() => isSeparate.value && status.value.hangs === true)
  const isDiskFull = computed(() => status.value.disk_full === true)
  /** `{version, harmed, restarts}` of the KT that was installed in the place of the one
   * that runs, without a version when that was removed; null while neither happened. */
  const replaced = computed(() => status.value.replaced || null)
  /** The time of day at which a stopped one is started again, else "". */
  const nextTry = computed(() =>
    isStopped.value && status.value.next_try ? clockTime(status.value.next_try) : "",
  )
  /** "restarting" or "busy" while messages wait for the process, else "". */
  const holdUp = computed(() =>
    isSeparate.value && HOLDS_UP.has(status.value.state) ? status.value.state : "",
  )

  async function refresh() {
    try {
      const next = await ownNodeAPI.get()
      status.value = typeof next?.separate === "boolean" ? next : IN_SERVER
      return true
    } catch (err) {
      // An older server has no such page.
      if (err?.response?.status !== 404) return false
      status.value = IN_SERVER
      poller.stop()
      return true
    }
  }

  const poller = createChangePoller("node", refresh, POLL_MS, { immediate: true })

  /** Follow the process while the app runs, for this and every later host or login. */
  function start() {
    if (stopScopeWatch) return
    stopScopeWatch = watchRuntimeScope(
      () => {
        poller.stop()
        status.value = IN_SERVER
        poller.start()
      },
      { immediate: true },
    )
  }

  function stop() {
    stopScopeWatch?.()
    stopScopeWatch = null
    poller.stop()
  }

  async function act(call) {
    asking.value = true
    try {
      status.value = await call()
    } finally {
      asking.value = false
    }
  }

  /** The updated packages that the creatures do not use yet, else null. */
  const oldCode = computed(() => status.value.old_code || null)

  return {
    status,
    oldCode,
    asking,
    isSeparate,
    isStopped,
    hangs,
    isDiskFull,
    replaced,
    nextTry,
    holdUp,
    refresh,
    start,
    stop,
    startAgain: () => act(ownNodeAPI.start),
    restart: () => act(ownNodeAPI.restart),
    losses: () => ownNodeAPI.losses(),
  }
})
