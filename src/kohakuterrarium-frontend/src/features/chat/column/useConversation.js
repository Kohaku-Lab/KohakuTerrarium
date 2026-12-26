/**
 * One conversation as something to draw: which of its messages are mounted,
 * loading earlier ones, the way to the newest, and what failed. `ChatTranscript`
 * draws it, for an open session, a saved one, or a conversation looked at from beside.
 *
 * `chat` is the scoped chat store, `tabKey` and `instanceId` computed refs,
 * `positions`, `roomBelow` and `fewRows` as `useTranscriptViewport` takes them. The messages of
 * an open session are read by themselves, those of a `saved` one by who opened it.
 * `gone` tells whether nobody can give the rest any more, `folder` where the
 * creature works.
 */

import { computed, ref, watch } from "vue"

import { chatViewState } from "@/features/chat/transcript/chatRenderWindow"
import { useTranscriptViewport } from "@/features/chat/transcript/useTranscriptViewport"
import { useV2T } from "@/platform/i18n/sessionTexts"
import { apiErrorDetail } from "@/platform/api/apiErrors"
import { useI18n } from "@/platform/i18n/i18n"

const HAS_MORE_TO_SAY = ["loading", "failed", "away", "gone"]

export function useConversation({
  chat,
  tabKey,
  instanceId,
  positions = chatViewState(chat).scrollPositions,
  roomBelow,
  fewRows = false,
  saved = false,
  gone = () => false,
  folder = () => "",
}) {
  const { t: it } = useI18n()
  const t = useV2T()
  const viewport = useTranscriptViewport({
    chat,
    tabKey,
    instanceId,
    positions,
    roomBelow,
    fewRows,
  })
  const page = computed(() => (tabKey.value ? chat.historyPageByTab?.[tabKey.value] : null))

  if (!saved)
    watch(
      () => [tabKey.value, chat._instanceGeneration, chat.wsStatus, chat._historyLoaded],
      () => void chat.ensureVisibleHistory(tabKey.value),
      { immediate: true },
    )

  const earlierState = computed(() => {
    const state = viewport.earlierState.value
    return state === "failed" && gone() ? "gone" : state
  })
  const earlierStatus = computed(() => {
    const state = earlierState.value
    if (state === "away") {
      const machine = chat.machineAwayAt(tabKey.value)
      if (chat.isUnreadAt?.(tabKey.value)) return it("machine.keptUnread", { name: machine })
      return it("machine.keptThere", { machine })
    }
    const first = !page.value?.initialized
    if (state === "loading") return t(first ? "transcript.loading" : "transcript.earlierLoading")
    const reason = first && page.value?.loadError
    if (state === "failed" && reason) return t("transcript.historyFailed", { error: reason })
    if (state === "failed") return t(first ? "transcript.loadFailed" : "transcript.earlierFailed")
    if (state !== "start") return ""
    const place = folder()
    return place ? t("transcript.startIn", { folder: place }) : t("transcript.start")
  })
  const canLoadEarlier = computed(
    () =>
      viewport.windowStart.value > 0 ||
      (viewport.hasOlderHistory.value && earlierState.value !== "gone"),
  )
  const loaded = () => (saved ? page.value?.initialized : chat._historyLoaded)
  const empty = computed(
    () =>
      !!loaded() &&
      !viewport.messages.value.length &&
      !viewport.processing.value &&
      !page.value?.hasOlder &&
      !HAS_MORE_TO_SAY.includes(earlierState.value),
  )

  const error = ref("")
  watch(tabKey, () => (error.value = ""))
  /** Do `work`; what goes wrong is told as long as its conversation is the one shown. */
  async function attempt(work) {
    const tab = tabKey.value
    error.value = ""
    try {
      return await work(tab)
    } catch (err) {
      if (tabKey.value === tab)
        error.value = t("transcript.historyFailed", { error: apiErrorDetail(err) })
      return null
    }
  }

  // The tab whose history could not be read anew, which its page does not say any more.
  const notRead = ref(null)
  const resetRequired = computed(
    () => !!page.value?.resetRequired || (!!tabKey.value && notRead.value === tabKey.value),
  )
  const reload = () =>
    attempt(async (tab) => {
      notRead.value = tab
      await viewport.reloadHistory()
      if (notRead.value === tab) notRead.value = null
    })

  /** Go to the newest message, fetching it first when the loaded page of history ends before it. */
  async function jumpToLatest() {
    await attempt((tab) => page.value?.hasNewer && chat.refreshHistoryHead(tab))
    viewport.followAfterSend()
  }

  const detailPending = ref(null)
  /** Read a message whole that the history gave only a part of. */
  async function loadDetail(key) {
    if (detailPending.value !== null) return
    detailPending.value = key
    const tab = tabKey.value
    const result = await attempt(() => chat.loadHistoryRecord(tab, key))
    if (result && !result.applied && tabKey.value === tab) error.value = t("transcript.reset")
    detailPending.value = null
  }

  return {
    chat,
    tabKey,
    viewport,
    page,
    empty,
    earlierState,
    earlierStatus,
    canLoadEarlier,
    resetRequired,
    error,
    closeError: () => (error.value = ""),
    reload,
    jumpToLatest,
    loadDetail,
    detailPending,
  }
}
