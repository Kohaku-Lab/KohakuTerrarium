/**
 * The canvas of a page that shows one pearl by itself, read from its saved session: what
 * `useCanvasView` and the views below it ask of `useSessionCanvas`, without a conversation.
 * Nothing here starts the session. While it runs, a page can be used, and what the user
 * changes reaches the creature at once; else it goes into the saved session.
 */

import { computed, onBeforeUnmount, onMounted, ref, shallowRef, watch } from "vue"
import { ElMessage } from "element-plus"

import { pearlIcon } from "@/features/canvas/cards/pearlText"
import { giverOfPearl } from "@/features/canvas/everywhere/giver"
import { openPearl } from "@/features/canvas/everywhere/openPearl"
import { createPageErrors } from "@/features/canvas/store/pageErrors"
import { useLonePearlStore } from "@/features/canvas/store/pearls"
import { pearlsAPI } from "@/features/canvas/store/pearlsApi"
import { OwnStates } from "@/features/chat/store/ownStates"
import { widgetTheme } from "@/features/chat/widgets/widgetTheme"
import { historyRow, knownBy } from "@/features/history/list/historyRows"
import { provideCanvas } from "@/features/session/model/canvas/canvasKey"
import { provideFileMedia } from "@/features/session/model/files/workspaceMedia"
import { tellNotResumed } from "@/features/shell/resume/notResumed"
import { useTabsStore } from "@/features/shell/tabs/store/tabs"
import { sessionAPI } from "@/platform/api/api"
import { useDensity } from "@/platform/device/useDensity"
import { useI18n } from "@/platform/i18n/i18n"
import { createChangePoller } from "@/platform/ws/serverChanges/poller"

const LOOK_MS = 4000
const STATE_DEBOUNCE_MS = 500
const reasonOf = (error) => error?.response?.data?.detail || error?.message || String(error)

/** Provide the canvas of the pearl that `tab` (`readPearlTab`) names. */
export function provideLoneCanvas(tab) {
  const { t } = useI18n()
  const { isCompact } = useDensity()
  const { id, session, pearl: pearlId } = tab
  const { store: pearls, forget } = useLonePearlStore(tab)
  // The last answer about the pearl, see `pearlsAPI.saved`.
  const found = shallowRef(null)
  // Which of "pearl" and "session" the server has no more, and why it did not answer.
  const missing = ref("")
  const trouble = ref("")

  const scope = () => ({ session, creature: found.value?.creature || tab.creature, pearl: pearlId })
  const away = computed(() => (found.value?.away ? found.value.machine : ""))
  const running = computed(() => found.value?.running || null)
  // Who gave it, when there is no session to go to.
  const giver = computed(() => giverOfPearl(found.value?.session))

  async function load() {
    const { creature } = scope()
    const isNewest = pearls.begin(creature)
    try {
      const answer = await pearlsAPI.saved(scope())
      if (isNewest()) pearls.setList(answer.creature, { ...scope(), creature: answer.creature }, { recorded: true, pearls: [answer.pearl] }) // prettier-ignore
      found.value = answer
      missing.value = trouble.value = ""
      if (unsaved) own.sendAgain()
      setHere.value = own.of("")[0]?.[1] || {}
      return true
    } catch (error) {
      if (error?.response?.status === 404) missing.value = await whatIsGone(session)
      else trouble.value = reasonOf(error)
      return !!missing.value
    }
  }

  const entries = computed(() =>
    missing.value
      ? []
      : pearls.pearls
          .filter((one) => one.pearl_id === pearlId)
          .map((pearl) => ({
            key: pearl.key,
            name: pearl.title,
            icon: pearlIcon(pearl.kind),
            pearl,
          })),
  )
  const active = computed(() => entries.value[0] || null)
  watch(
    () => active.value?.name,
    (name) => name && useTabsStore().describeTab(id, { name }),
  )
  const version = computed(
    () => active.value && pearls.versionOf(active.value.pearl, pearls.activeVersion),
  )
  function select(key, versionId = "") {
    const pearl = active.value?.pearl
    const follow = !pearl || pearls.versionOf(pearl, versionId) === pearl.latest
    pearls.select(key, follow ? "" : versionId)
  }

  // What the page sets is shown at once and laid over the answers until they have it.
  const own = new OwnStates(STATE_DEBOUNCE_MS)
  const setHere = ref({})
  const pageState = () => ({ state: { ...found.value?.state, ...setHere.value }, awaiting: false })
  function setState(patch) {
    setHere.value = { ...setHere.value, ...patch }
    own.change("", pearlId, patch, saveState)
  }
  // Whether the last state could not be written; it goes again with the next look.
  let unsaved = false
  async function saveState(state, confirm) {
    try {
      await pearlsAPI.setState(scope(), state)
      own.confirmed(confirm)
      unsaved = false
    } catch (error) {
      const status = error?.response?.status
      if (status && !unsaved) ElMessage.error(t("pearl.saveFailed", { error: why(error) }))
      unsaved = !status || status >= 500 || status === 423
      if (!unsaved) own.settle("", pearlId)
    }
  }
  const why = (error) => {
    if (error?.response?.status === 423) return t("pearl.held")
    return away.value ? t("machine.away", { machine: away.value }) : reasonOf(error)
  }

  const reporter = createPageErrors()
  const errorsOf = ({ pearl_id: page }, versionId) =>
    reporter.of(page, () => {
      const shown = versionId()
      return shown && running.value
        ? { scope: running.value, versionId: shown, document: shown }
        : null
    })

  const opening = ref(false)
  /** Go to the session of the pearl, which is resumed when it does not run. */
  async function openSession() {
    if (opening.value || !found.value) return
    opening.value = true
    try {
      const { creature, session: row } = found.value
      await openPearl({ pearl_id: pearlId, creature }, row)
    } catch (error) {
      tellNotResumed(t, error)
    } finally {
      opening.value = false
    }
  }

  const pageHost = (_pearl, { pageErrors }) => ({
    send(name, data, origin = "renderer") {
      if (!running.value) return false
      pearlsAPI
        .send(scope(), { name, data: data || {}, origin })
        .catch((error) => ElMessage.error(t("pearl.sendFailed", { error: why(error) })))
      return true
    },
    setState,
    close: () => {},
    openInCanvas: null,
    get awayAt() {
      return away.value
    },
    /** Leads to the session while it does not run and nothing can be sent. */
    get wake() {
      return running.value || away.value || giver.value ? null : openSession
    },
    /** Whether it came as a copy by itself, with no creature to send to. */
    get given() {
      return !!giver.value
    },
    theme: widgetTheme(),
    pageErrors,
  })

  const canvas = {
    ctx: null,
    pearls,
    locals: null,
    entries,
    active,
    version,
    settled: ref(false),
    select,
    phone: isCompact,
    isLive: computed(() => !!running.value && !away.value),
    canRestore: () => true,
    errorsOf,
    tabOf: () => "",
    awayFrom: () => away.value,
    pageHost,
    pageState,
    provideFiles: () => provideFileMedia(() => running.value || scope()),
    /** Where a file is saved for its creature, which runs. */
    filesScope: () => running.value,
    /** Of the page itself: what it says instead of a pearl, and the ways on from it. */
    alone: {
      /** "pearl" or "session" once that is deleted. */
      gone: computed(() => missing.value || (found.value && !active.value ? "pearl" : "")),
      trouble,
      away,
      opening,
      openSession,
      hasSession: computed(() => !giver.value),
      about: computed(() => {
        if (giver.value) return t("give.from", { name: giver.value })
        const { creature, session: row } = found.value || {}
        return found.value ? [creature, knownBy(historyRow(row))].filter(Boolean).join(" · ") : ""
      }),
      /** Go to the page of all pearls, away from one that is not there any more. */
      leave() {
        const tabs = useTabsStore()
        tabs.openTab({ kind: "pearls", id: "pearls" })
        tabs.closeTab(id)
      },
    },
  }
  provideCanvas(canvas)

  const poller = createChangePoller(id, load, LOOK_MS, { immediate: true })
  onMounted(poller.start)
  onBeforeUnmount(() => {
    poller.stop()
    reporter.flush()
    own.flush()
    forget()
  })
  return canvas
}

/** Whether only the "pearl" is gone, or its "session". */
async function whatIsGone(session) {
  try {
    await sessionAPI.describeDeletion(session)
    return "pearl"
  } catch (error) {
    return error?.response?.status === 404 ? "session" : "pearl"
  }
}
