/**
 * The steps of setup in a page: in the app of a phone `place` (the phone or a computer) and
 * `computer` (the way there) for somebody new, `way` (a creature or a Gems) for somebody new, `model`,
 * `rest` while something else that was asked for is not connected, `approvals`, and `done`. In
 * place of the lab they are over after that. On the way to a
 * Gems its own setup follows the model. An attempt that runs stands over `model`, also after the
 * page was loaded again.
 */

import { computed, onScopeDispose, ref, watch } from "vue"

import { useGemsStore } from "@/state/gems/gems"
import { chooseWay, kept, loadKept } from "@/features/pointing/lessons/kept"
import { openTutorial, errorOf } from "@/features/setup/sessions"
import { changed, leadsTo, requestFor } from "@/features/setup/screen/attempt/requests"
import { useAttempt } from "@/features/setup/screen/attempt/useAttempt"
import {
  backToAsker,
  backToBefore,
  justConnected,
  loadSetup,
  keepView,
  onwards,
  setup,
  stepsOpen,
  unfinished,
} from "@/state/setup/state"
import { useAuditStore } from "@/state/audit/audit"
import { useHostsStore } from "@/platform/hosts/hosts"
import { useLocaleStore } from "@/platform/i18n/locale"
import { openSettingsSection } from "@/state/settings/settingsNav"
import { choosePhone } from "@/features/accounts/hosts/places/useAppPlace"
import { asksPlace, asksWay } from "@/features/setup/way"
import { useInstalls } from "@/state/setup/installs"
import { besideServer } from "@/platform/hosts/sameComputer"
import { keptAPI } from "@/state/connect/keptApi"
import { setupAPI } from "@/state/setup/setupApi"

const BEFORE_MODEL = ["place", "computer", "way"]

/**
 * `again` begins with the model although one is connected; `reads` is waited for after an attempt
 * that connected one, before the ways can be seen again.
 */
export function useSetupFlow({ again = false, reads = () => {} } = {}) {
  const view = computed(() => setup.view)
  const guest = computed(() => view.value?.audience === "guest")
  const stage = ref("model")
  const connected = ref("")
  const busy = ref("")
  const error = ref("")
  const searching = ref(false)
  const attempt = useAttempt(onConnected, refreshAfterLoss)
  const { rows: installs } = useInstalls()
  // The program whose login is asked for, here on the phone: `{id, name}`.
  const signing = ref(null)
  let gone = false
  onScopeDispose(() => {
    gone = true
    if (!again) stepsOpen.value = false
  })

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
    if (view.value.attempt && !attempt.request.value) void attempt.attach(view.value.attempt)
    if (!again && view.value.connected) afterModel()
    else await search()
  }

  /** The host has no attempt any more: it ended while this page was away. */
  async function refreshAfterLoss() {
    attempt.request.value = null
    keepView(await setupAPI.view())
    await open()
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
    if (attempt.request.value?.kind === "program")
      void useAuditStore().accept("packages.full_access")
    // What comes next is asked here, whatever the lab would show by now.
    if (!again) stepsOpen.value = true
    // A search from before this knows nothing of it.
    searches++
    searching.value = false
    const [next] = await Promise.all([setupAPI.view(), reads()])
    // The other sources stay as they were found; the attempt keeps the page until here.
    keepView({ ...next, found: unused(view.value.found), other: unused(view.value.other) })
    attempt.request.value = null
    afterModel()
  }

  /** `sources` without the one that is connected now; a page with `again` knows that itself. */
  const unused = (sources) =>
    again ? sources : sources.filter((source) => !leadsTo(source, attempt.request.value))

  function afterModel() {
    if (toGem.value) return void guarded("gem", onToGem)
    // Settings shows what is not finished among its providers.
    if (connected.value && installs.value.length && !again) stage.value = "rest"
    else afterRest()
  }

  /** Nothing else is connected now; what is being installed goes on. */
  function afterRest() {
    if (!view.value.approvals.answered) stage.value = "approvals"
    else if (again) backToAsker() || (stage.value = "done")
    else leaveSteps()
  }

  /** The first steps are over, and the lab is there. */
  function leaveSteps() {
    // A step of its own has said it already.
    justConnected.value = stage.value === "model" ? connected.value : ""
    stepsOpen.value = false
    void loadSetup()
  }

  /** Back to every way, from what is left. */
  const otherWays = () => {
    stage.value = "model"
    if (!view.value.searched) void search()
  }

  const pick = (source, typed) => attempt.run(requestFor(source, { ...typed, same }))

  /** The kinds of API an own address can have. */
  const apis = computed(() => view.value.other.find((way) => way.kind === "address")?.apis)

  /** Connect the program `id`, which is installed. */
  const connectProgram = (id) => attempt.run({ kind: "program", provider: id, same_computer: same })

  function act(action, value, given) {
    if (action === "other_way") return attemptOver()
    if (action === "sign_in_here") {
      const id = attempt.request.value.provider
      return void (signing.value = { id, name: attempt.state.problem.title.values.program })
    }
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

  /** The program ended its login well: the question it was left at comes again. */
  function signedIn() {
    signing.value = null
    return attempt.run(attempt.request.value)
  }

  function endSignIn() {
    const { id } = signing.value
    signing.value = null
    return keptAPI.endSignIn(id).catch(() => {})
  }

  const byCode = () => attempt.run({ ...attempt.request.value, same_computer: false, way: "" })

  function sendCode(code) {
    attempt.state.error = ""
    return attempt.sendCode(code).catch((err) => (attempt.state.error = errorOf(err)))
  }

  const answer = (choice) =>
    guarded(choice, async () => {
      const approvals = await setupAPI.approvals(choice)
      keepView({ ...view.value, approvals, fresh: false })
      afterRest()
      if (choice === "free") void useAuditStore().accept("approvals.off")
    })

  const tutorial = (options) => guarded("tutorial", () => onwards(() => openTutorial(options)))

  const later = () =>
    guarded("later", async () => {
      if (stage.value === "approvals") return void (await answerLater())
      if (stage.value === "way") await chooseWay("creature")
      if (!guest.value) await setupAPI.dismiss()
      keepView(await setupAPI.view())
      if (again) backToBefore()
    })

  async function answerLater() {
    keepView({ ...view.value, approvals: await setupAPI.approvals("later") })
    keepView(await setupAPI.view())
    afterRest()
  }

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
    afterRest,
    otherWays,
    connectProgram,
    signing,
    signedIn,
    endSignIn,
    tutorial,
    later,
  }
}
