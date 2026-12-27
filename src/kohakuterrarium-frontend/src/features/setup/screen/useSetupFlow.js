/**
 * The steps of setup in a page: in the app of a phone `place` (the phone or a computer) and
 * `computer` (the way there) for somebody new, `way` (a creature or a Gems) for somebody new, `model`,
 * `approvals`, `start`, or `done` when no first session has to be begun. On the way to a
 * Gems its own setup follows the model. An attempt that runs stands over `model`.
 */

import { computed, onScopeDispose, ref, watch } from "vue"

import { useGemsStore } from "@/state/gems/gems"
import { chooseWay, kept, loadKept } from "@/features/pointing/lessons/kept"
import { openFirstSession, openTutorial, errorOf } from "@/features/setup/sessions"
import { changed, requestFor } from "@/features/setup/screen/attempt/requests"
import { useAttempt } from "@/features/setup/screen/attempt/useAttempt"
import {
  backToAsker,
  backToBefore,
  keepView,
  onwards,
  ownFolder,
  setup,
  unfinished,
} from "@/state/setup/state"
import { useAuditStore } from "@/state/audit/audit"
import { useHostsStore } from "@/platform/hosts/hosts"
import { useLocaleStore } from "@/platform/i18n/locale"
import { openSettingsSection } from "@/state/settings/settingsNav"
import { choosePhone } from "@/features/accounts/hosts/places/useAppPlace"
import { asksPlace, asksWay } from "@/features/setup/way"
import { besideServer } from "@/platform/hosts/sameComputer"
import { setupAPI } from "@/state/setup/setupApi"

const BEFORE_MODEL = ["place", "computer", "way"]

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
    if (!again) await loadKept()
    if (!again && asksPlace()) return void (stage.value = "place")
    if (!again && asksWay(view.value)) return void (stage.value = "way")
    if (BEFORE_MODEL.includes(stage.value)) stage.value = "model"
    if (guest.value) return
    if (!again && view.value.connected) afterModel()
    else await search()
  }

  /** `phone` or `computer`; empty asks again. */
  function choosePlace(place) {
    if (place !== "phone") return void (stage.value = place || "place")
    choosePhone()
    return guarded("place", open)
  }

  const toGem = computed(() => !again && kept.way === "gem")

  const choose = (way) =>
    guarded(way, async () => {
      await chooseWay(way)
      if (toGem.value && !needsModel()) await onToGem()
      else await open()
    })

  const needsModel = () => (guest.value ? view.value.needed : !view.value.connected)

  /** The setup of a Gems, which takes the place of a first session. */
  async function onToGem() {
    if (unfinished(view.value) && !guest.value) await setupAPI.dismiss()
    await onwards(() => useGemsStore().openFirst())
    keepView(await setupAPI.view())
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
    if (toGem.value) return void guarded("gem", onToGem)
    if (!view.value.approvals.answered) stage.value = "approvals"
    else if (again && backToAsker()) return
    else stage.value = asksHowToBegin() ? "start" : "done"
  }

  /** A creature that came with the connection is the one to begin with. */
  const asksHowToBegin = () => view.value.fresh && view.value.model && !creature

  const pick = (source, typed) => attempt.run(requestFor(source, { ...typed, same }))

  /** The kinds of API an own address can have. */
  const apis = computed(() => view.value.other.find((way) => way.kind === "address")?.apis)

  function act(action, value, given) {
    if (action === "other_way") return attemptOver()
    if (action === "sign_in_here") return attemptOver()
    if (action === "demo") return tutorial({ demo: true })
    if (action === "open_settings_file") return openSettingsSection("storage")
    return attempt.run(changed(attempt.request.value, action, value, given))
  }

  function attemptOver() {
    const kind = attempt.request.value?.kind
    attempt.cancel()
    attempt.request.value = null
    // Its package may be here by now, or its login gone.
    if (kind === "program") return search()
  }

  const byCode = () => attempt.run({ ...attempt.request.value, same_computer: false, way: "" })

  function sendCode(code) {
    attempt.state.error = ""
    return attempt.sendCode(code).catch((err) => (attempt.state.error = errorOf(err)))
  }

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
      if (stage.value === "way") await chooseWay("creature")
      if (!guest.value) await setupAPI.dismiss()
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

  const refresh = async () =>
    stage.value === "way" ? keepView(await setupAPI.view()) : await open()
  watch(
    () => useLocaleStore().locale,
    () =>
      ["way", "model"].includes(stage.value) && !attempt.request.value && refresh().catch(() => {}),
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
    toGem,
    choosePlace,
    choose,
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
