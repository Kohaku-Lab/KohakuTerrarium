/** Use from other devices: who this page is, and the switch for whoever runs this KT. */

import { defineStore } from "pinia"
import { computed, ref, watch } from "vue"

import { useHostsStore } from "@/platform/hosts/hosts"
import { useLocaleStore } from "@/platform/i18n/locale"
import { watchRuntimeScope } from "@/platform/scope/runtimeScope"
import { apiErrorDetail } from "@/platform/api/apiErrors"
import { translate } from "@/platform/i18n/i18n"
import { createVisibilityInterval } from "@/platform/time/useVisibilityInterval"
import { remoteAccessAPI, remoteAgentsAPI, remoteMachinesAPI } from "@/state/remote/api"
import { reasonOf } from "@/platform/api/refusals"
import { openingsOf } from "@/state/remote/openings"
import { createChangePoller } from "@/platform/ws/serverChanges/poller"

const POLL_MS = 4000
/** While somebody waits for an address to open. */
const OPENING_MS = 500
const NOBODY = { can_manage: false, can_answer: false, at_computer: false, device: null }

export const useRemoteAccessStore = defineStore("remoteAccess", () => {
  const self = ref(NOBODY)
  const status = ref(null)
  const error = ref("")
  const busy = ref(false)
  /** When `status` arrived; its remaining seconds count from here. */
  const readAt = ref(0)
  /** The id of the waiting device whose question was put off. */
  const postponed = ref(null)
  /** The id of the waiting agent the user chose to answer. */
  const answering = ref(null)
  let stopScopeWatch = null
  let asked = 0

  const relevant = computed(
    () => self.value.at_computer || self.value.can_manage || Boolean(self.value.device),
  )

  /** Whether this page may let a device or agent in; an older server tells only where it is. */
  const mayAnswer = computed(() => self.value.can_answer ?? self.value.at_computer)

  /** The way this paired device came in by; closing it cuts this page off. */
  const cameBy = computed(() => {
    if (!self.value.device || self.value.page) return ""
    const here = window.location.origin
    return openingsOf(status.value).find((one) => one.address === here)?.way || ""
  })

  function take(next) {
    status.value = next
    readAt.value = Date.now()
  }

  /** Read the switch; resolves to false when that failed. */
  async function refresh() {
    const mine = ++asked
    try {
      const next = await remoteAccessAPI.status()
      if (mine !== asked) return true
      if (!status.value) error.value = ""
      take(next)
      return true
    } catch (err) {
      if (mine === asked && !status.value && !error.value) error.value = apiErrorDetail(err)
      return false
    }
  }

  const poller = createChangePoller("remote_access", refresh, POLL_MS, { immediate: true })
  const waiting = createVisibilityInterval(async () => {
    if (!(await refresh())) waiting.stop()
  }, OPENING_MS)
  const isOpening = computed(() =>
    [status.value, status.value?.agents, status.value?.machines]
      .flatMap(openingsOf)
      .some((one) => one.state === "opening"),
  )
  watch(isOpening, (now) => (now ? waiting.start() : waiting.stop()))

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
    waiting.stop()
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

  /** Close or change the address of `way`; a device that came in by it hears no answer. */
  async function actOnAddress(way, call) {
    const cutsOff = cameBy.value === way
    let refused = ""
    const done = await act(() =>
      call().catch((err) => {
        refused = reasonOf(err)
        throw err
      }),
    )
    if (!done && cutsOff && !refused) {
      asked++
      status.value = null
      error.value = translate(useLocaleStore().locale, "remote.cutOff")
    }
    return done
  }

  return {
    self,
    status,
    error,
    busy,
    readAt,
    postponed,
    answering,
    relevant,
    mayAnswer,
    cameBy,
    start,
    stop,
    refresh,
    open: (way) => actOnAddress(way, () => remoteAccessAPI.open(way)),
    download: (way) => act(() => remoteAccessAPI.download(way)),
    logIn: (way) => act(() => remoteAccessAPI.logIn(way)),
    setUp: (way, values) => act(() => remoteAccessAPI.setUp(way, values)),
    forgetSetup: (way) => actOnAddress(way, () => remoteAccessAPI.forgetSetup(way)),
    close: (way) => actOnAddress(way, () => remoteAccessAPI.close(way)),
    newCode: () => act(() => remoteAccessAPI.newCode()),
    newPageCode: (page) =>
      act(() => remoteAccessAPI.newPageCode(page, useHostsStore().loginHost.url)),
    postpone: (id) => (postponed.value = id),
    answer: (id, allow) => act(() => remoteAccessAPI.answer(id, allow)),
    setPublic: (allow, name) => act(() => remoteAccessAPI.setPublic(allow, name)),
    removeDevice: (id) => act(() => remoteAccessAPI.removeDevice(id)),
    openForMachines: (way) => act(() => remoteMachinesAPI.open(way)),
    closeForMachines: (way) => act(() => remoteMachinesAPI.close(way)),
    newMachineCode: (account) => act(() => remoteMachinesAPI.newCode(account)),
    /** Resolves to the answer, whose `knows_code` says that it can still come in at home. */
    async removeMachine(id) {
      let answer = null
      await act(async () => (answer = await remoteMachinesAPI.remove(id)))
      return answer
    },
    openForAgents: (way) => act(() => remoteAgentsAPI.open(way)),
    closeForAgents: (way) => act(() => remoteAgentsAPI.close(way)),
    expectAgent: () => act(() => remoteAgentsAPI.expect()),
    answerAgent: (id, allow) => act(() => remoteAgentsAPI.answer(id, allow)),
    addFolder: (path) => act(() => remoteAgentsAPI.addFolder(path)),
    removeFolder: (id) => act(() => remoteAgentsAPI.removeFolder(id)),
    changeAgent: (id, values) => act(() => remoteAgentsAPI.change(id, values)),
    removeAgent: (id) => act(() => remoteAgentsAPI.remove(id)),
  }
})
