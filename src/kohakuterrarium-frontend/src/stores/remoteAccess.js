/** Use from other devices: who this page is, and the switch for whoever runs this KT. */

import { defineStore } from "pinia"
import { computed, ref } from "vue"

import { watchRuntimeScope } from "@/stores/runtimeScope"
import { apiErrorDetail } from "@/utils/apiErrors"
import { remoteAccessAPI } from "@/utils/remote/api"
import { reasonOf } from "@/utils/remote/refusals"
import { createChangePoller } from "@/utils/serverChanges/poller"

const POLL_MS = 4000
const NOBODY = { can_manage: false, at_computer: false, device: null }

export const useRemoteAccessStore = defineStore("remoteAccess", () => {
  const self = ref(NOBODY)
  const status = ref(null)
  const error = ref("")
  const busy = ref(false)
  /** When `status` arrived; its remaining seconds count from here. */
  const readAt = ref(0)
  let stopScopeWatch = null
  let asked = 0

  const relevant = computed(
    () => self.value.at_computer || self.value.can_manage || Boolean(self.value.device),
  )

  function take(next) {
    status.value = next
    readAt.value = Date.now()
  }

  /** Read the switch; resolves to false when that failed. */
  async function refresh() {
    const mine = ++asked
    try {
      const next = await remoteAccessAPI.status()
      if (mine === asked) take(next)
      return true
    } catch (err) {
      if (mine === asked && !status.value) error.value = apiErrorDetail(err)
      return false
    }
  }

  const poller = createChangePoller("remote_access", refresh, POLL_MS, { immediate: true })

  async function identify() {
    poller.stop()
    asked++
    status.value = null
    const mine = asked
    const answer = await remoteAccessAPI.self().catch(() => NOBODY)
    // An older server knows no such page and answers with something else.
    if (mine !== asked) return
    self.value = typeof answer?.at_computer === "boolean" ? answer : NOBODY
    if (self.value.can_manage) poller.start()
  }

  /** Follow the switch while the app runs, for this and every later host or login. */
  function start() {
    if (stopScopeWatch) return
    stopScopeWatch = watchRuntimeScope(identify, { immediate: true })
  }

  function stop() {
    stopScopeWatch?.()
    stopScopeWatch = null
    poller.stop()
  }

  async function act(call) {
    busy.value = true
    error.value = ""
    try {
      const next = await call()
      asked++
      take(next)
      return true
    } catch (err) {
      error.value = reasonOf(err) || apiErrorDetail(err)
      refresh()
      return false
    } finally {
      busy.value = false
    }
  }

  return {
    self,
    status,
    error,
    busy,
    readAt,
    relevant,
    start,
    stop,
    refresh,
    open: (way) => act(() => remoteAccessAPI.open(way)),
    download: (way) => act(() => remoteAccessAPI.download(way)),
    logIn: (way) => act(() => remoteAccessAPI.logIn(way)),
    setUp: (way, values) => act(() => remoteAccessAPI.setUp(way, values)),
    forgetSetup: (way) => act(() => remoteAccessAPI.forgetSetup(way)),
    close: () => act(() => remoteAccessAPI.close()),
    newCode: () => act(() => remoteAccessAPI.newCode()),
    answer: (id, allow) => act(() => remoteAccessAPI.answer(id, allow)),
    setPublic: (allow) => act(() => remoteAccessAPI.setPublic(allow)),
    removeDevice: (id) => act(() => remoteAccessAPI.removeDevice(id)),
  }
})
