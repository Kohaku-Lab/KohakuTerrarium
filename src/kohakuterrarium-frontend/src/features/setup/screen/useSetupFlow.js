/**
 * The steps of setup in a page: `model`, `approvals`, `start`, or `done` when
 * no first session has to be begun. An attempt that runs stands over `model`.
 */

import { computed, onScopeDispose, ref, watch } from "vue"

import { openFirstSession, openTutorial, errorOf } from "@/features/setup/sessions"
import { changed, requestFor } from "@/features/setup/screen/requests"
import { useAttempt } from "@/features/setup/screen/useAttempt"
import {
  backToAsker,
  backToBefore,
  keepView,
  onwards,
  ownFolder,
  setup,
} from "@/features/setup/state"
import { useAuditStore } from "@/features/settings/audit/audit"
import { useHostsStore } from "@/platform/hosts/hosts"
import { useLocaleStore } from "@/platform/i18n/locale"
import { openSettingsSection } from "@/features/settings/store/settingsNav"
import { besideServer } from "@/platform/hosts/sameComputer"
import { setupAPI } from "@/features/setup/setupApi"

/** `again` begins with the model although one is connected. */
export function useSetupFlow({ again = false } = {}) {
  const view = computed(() => setup.view)
  const guest = computed(() => view.value?.audience === "guest")
  const stage = ref("model")
  const connected = ref("")
  const busy = ref("")
  const error = ref("")
  const searching = ref(false)
  const attempt = useAttempt(onConnected)
  let creature = ""
  let gone = false
  onScopeDispose(() => (gone = true))

  const same = besideServer(useHostsStore().activeHost)
  const remote = computed(() => !same)

  async function guarded(name, work) {
    if (busy.value) return
    busy.value = name
    error.value = ""
    try {
      await work()
    } catch (err) {
      error.value = errorOf(err)
    } finally {
      busy.value = ""
    }
  }

  let searches = 0
  /** Of two searches, such as before and after a change of language, the later one counts. */
  async function search() {
    const mine = ++searches
    const counts = () => !gone && mine === searches
    searching.value = true
    error.value = ""
    try {
      const found = await setupAPI.detect()
      if (counts()) keepView(found)
    } catch (err) {
      if (counts()) error.value = errorOf(err)
    } finally {
      if (counts()) searching.value = false
    }
  }

  async function open() {
    if (!view.value) keepView(await setupAPI.view())
    if (guest.value) return
    if (!again && view.value.connected) afterModel()
    else await search()
  }

  async function onConnected(event) {
    connected.value = event.text.text
    creature = event.creature
    const next = await setupAPI.view()
    // The sources stay as they were found; the attempt keeps the page until here.
    keepView({ ...next, found: view.value.found, other: view.value.other })
    attempt.request.value = null
    afterModel()
  }

  function afterModel() {
    if (!view.value.approvals.answered) stage.value = "approvals"
    else if (again && backToAsker()) return
    else stage.value = asksHowToBegin() ? "start" : "done"
  }

  /** A creature that came with the connection is the one to begin with. */
  const asksHowToBegin = () => view.value.fresh && view.value.model && !creature

  const pick = (source, typed) => attempt.run(requestFor(source, { ...typed, same }))

  /** The kinds of API an own address can have. */
  const apis = computed(() => view.value.other.find((way) => way.kind === "address")?.apis)

  function act(action, value) {
    if (action === "other_way") return attemptOver()
    if (action === "demo") return tutorial({ demo: true })
    if (action === "open_settings_file") return openSettingsSection("storage")
    return attempt.run(changed(attempt.request.value, action, value))
  }

  function attemptOver() {
    attempt.cancel()
    attempt.request.value = null
  }

  const byCode = () => attempt.run({ ...attempt.request.value, same_computer: false })

  const sendCode = (code) =>
    attempt.sendCode(code).catch((err) => (attempt.state.error = errorOf(err)))

  const answer = (choice) =>
    guarded(choice, async () => {
      const approvals = await setupAPI.approvals(choice)
      keepView({ ...view.value, approvals })
      afterModel()
      if (choice === "free") void useAuditStore().accept("approvals.off")
    })

  // Whether the user chooses the folder now, and how the session begins after it.
  const choosing = ref(false)
  let chosen = ""

  function start(choice) {
    if (choice === "tutorial") return tutorial()
    chosen = choice
    if (ownFolder.value) choosing.value = true
    else return inFolder("")
  }

  const inFolder = (folder) => guarded(chosen || "start", () => begin(chosen, folder))

  async function begin(choice, folder) {
    await onwards(() => openFirstSession(choice, folder))
    // The package it brings is the one KT recommends.
    if (choice === "ready") void useAuditStore().accept("packages.full_access")
  }

  const tutorial = (options) => guarded("tutorial", () => onwards(() => openTutorial(options)))

  const later = () =>
    guarded("later", async () => {
      await setupAPI.dismiss()
      keepView(await setupAPI.view())
      if (again) backToBefore()
    })

  /** The question how to begin, with the tutorial as a third answer for who has not been through it. */
  const beginning = computed(() => {
    const { start: question, texts, lessons_over: over } = view.value
    if (over) return question
    const lessons = { id: "tutorial", title: texts.tutorial_title, detail: texts.tutorial }
    return { ...question, options: [...question.options, lessons] }
  })

  watch(
    () => useLocaleStore().locale,
    () => stage.value === "model" && !attempt.request.value && open().catch(() => {}),
  )
  open().catch((err) => (error.value = errorOf(err)))

  return {
    view,
    guest,
    stage,
    connected,
    busy,
    error,
    searching,
    remote,
    attempt,
    beginning,
    open,
    search,
    pick,
    apis,
    act,
    attemptOver,
    byCode,
    sendCode,
    answer,
    start,
    choosing,
    inFolder,
    tutorial,
    later,
  }
}
