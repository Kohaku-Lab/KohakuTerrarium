<template>
  <div v-if="isCompact" class="kt-v2 kt-v2-canvas h-full min-h-0 flex flex-col overflow-hidden">
    <p v-if="loading && !shown" class="flex-1 m-0 flex items-center justify-center kt-text-body text-warm-600 dark:text-warm-400">{{ t("sessionViewer.conv.loading") }}</p>
    <div v-else-if="error && !shown" class="flex-1 flex flex-col items-center justify-center gap-2 px-6 text-center" role="alert">
      <span class="kt-text-emphasis text-warm-800 dark:text-warm-100">{{ t("sessionViewer.conv.failed") }}</span>
      <span class="kt-text-body text-warm-600 dark:text-warm-400 [overflow-wrap:anywhere]">{{ error }}</span>
      <button type="button" class="min-h-11 px-4 border-0 bg-transparent kt-text-emphasis font-medium text-iolite dark:text-iolite-light" @click="loadSession">{{ t("common.retry") }}</button>
    </div>
    <template v-else>
      <button v-if="activeReasoningEntries.length" type="button" class="kt-v2-line shrink-0 min-h-11 px-4 border-0 border-b bg-transparent flex items-center gap-2 text-left kt-text-body text-iolite dark:text-iolite-light" :aria-expanded="showReasoning" @click="showReasoning = !showReasoning"><span class="i-carbon-chevron-down shrink-0 transition-transform" :class="{ 'rotate-180': showReasoning }" />{{ t(showReasoning ? "sessionViewer.conv.hideReasoning" : "sessionViewer.conv.showReasoning", { n: activeReasoningEntries.length }) }}</button>
      <div v-if="showReasoning && activeReasoningEntries.length" class="kt-v2-line shrink-0 max-h-[50%] overflow-y-auto border-b">
        <details v-for="(entry, i) in activeReasoningEntries" :key="i" class="px-4">
          <summary class="py-3 kt-text-body select-none">[{{ t("sessionViewer.conv.message", { n: entry.messageIndex }) }}] {{ entry.label }}</summary>
          <pre class="m-0 pb-3 kt-text-code whitespace-pre-wrap break-words font-mono">{{ entry.text }}</pre>
        </details>
      </div>
      <SavedConversation :key="scope" :scope="scope" :label-of="detail.labelOf" :folder-of="folderOf" :look-of="lookOf" :works="works" :reads="reads" class="flex-1" />
    </template>
  </div>
  <div v-else class="h-full min-h-0 flex flex-col overflow-hidden">
    <div class="flex-1 min-h-0 overflow-hidden px-3 py-3">
      <div class="h-full min-h-0 flex flex-col gap-3 lg:gap-4">
        <div v-if="activeReasoningEntries.length" class="shrink-0 card p-3">
          <button class="flex items-center gap-2 kt-text-body font-medium text-iolite dark:text-iolite-light" @click="showReasoning = !showReasoning">
            <span class="i-carbon-chevron-down transition-transform" :class="{ 'rotate-180': showReasoning }" />
            {{ t(showReasoning ? "sessionViewer.conv.hideReasoning" : "sessionViewer.conv.showReasoning", { n: activeReasoningEntries.length }) }}
          </button>
          <div v-if="showReasoning" class="mt-2 max-h-80 overflow-y-auto flex flex-col gap-2">
            <details v-for="(entry, i) in activeReasoningEntries" :key="i" class="rounded-lg border border-warm-200 dark:border-warm-700 p-2">
              <summary class="kt-text-caption cursor-pointer select-none">[{{ t("sessionViewer.conv.message", { n: entry.messageIndex }) }}] {{ entry.label }}</summary>
              <pre class="mt-2 kt-text-code whitespace-pre-wrap font-mono">{{ entry.text }}</pre>
            </details>
          </div>
        </div>

        <div class="flex-1 min-h-0 overflow-hidden">
          <div v-if="loading && !shown" class="card h-full flex items-center justify-center text-secondary">{{ t("sessionViewer.conv.loading") }}</div>
          <div v-else-if="error && !shown" class="card h-full flex flex-col items-center justify-center text-center p-6">
            <div class="i-carbon-warning-alt text-2xl text-coral mb-3" />
            <div class="text-warm-700 dark:text-warm-300 mb-2">{{ t("sessionViewer.conv.failed") }}</div>
            <div class="text-secondary kt-text-caption mb-4">{{ error }}</div>
            <button class="btn-secondary" @click="loadSession">{{ t("common.retry") }}</button>
          </div>
          <div v-else class="h-full min-h-0 overflow-hidden">
            <SavedConversation :key="scope" :scope="scope" :label-of="detail.labelOf" :folder-of="folderOf" :look-of="lookOf" :home-of="homeOf" :works="works" :reads="reads" />
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { provideScreenLink } from "@/features/chat/tools/screen/screenLink"
import SavedConversation from "@/features/history/viewer/SavedConversation.vue"
import { useChatStore } from "@/features/chat/store/chat"
import { provideQuestionHost } from "@/state/waiting/questionHost"
import { useClusterStore } from "@/state/machines/cluster"
import { provideContinueApart } from "@/features/history/viewer/useContinueApart"
import { LIVE_WORK } from "@/features/history/viewer/liveWork"
import { useFollowed } from "@/state/sessions/saved/followed"
import { useKept } from "@/state/sessions/saved/kept"
import { useSessionDetailStore } from "@/state/sessions/saved/sessionDetail"
import { useConversationsStore } from "@/state/sessions/conversations"
import { useGemsStore } from "@/state/gems/gems"
import { useStickerMarks } from "@/features/stickers/useStickerMarks"
import { CREATURE_NAMES_KEY } from "@/features/chat/message/row/senderScope"
import { sessionAPI } from "@/platform/api/api"
import { apiErrorDetail } from "@/platform/api/apiErrors"
import { useDensity } from "@/platform/device/useDensity"
import { useI18n } from "@/platform/i18n/i18n"
import { openImageLightbox } from "@/platform/links/imageLightbox"

const { t } = useI18n()
const { isCompact } = useDensity()
const detail = useSessionDetailStore()
provideQuestionHost({ reading: true })
provide(
  CREATURE_NAMES_KEY,
  computed(() => new Map(Object.entries(detail.names))),
)

const sessionName = computed(() => detail.name)
/** The chat store the saved messages are loaded into. */
const scope = computed(() => `session:${sessionName.value}`)

const conversations = useConversationsStore()
/** The machine of each creature, as far as it is known. */
const homes = computed(() => Object.fromEntries(detail.parts.flatMap((part) => part.agents.map((agent) => [agent, part.node_id]))))
const listed = computed(() => conversations.rows.find((row) => row.saved_name === sessionName.value))
const home = computed(() => listed.value?.node_id || "")
const cluster = useClusterStore()
// A copy goes on where the first is.
provideContinueApart(() => {
  const nodes = [detail.origin || home.value, ...detail.parts.map((part) => part.node_id)]
  return nodes.every(cluster.isThere) ? sessionName.value : ""
})
const gems = useGemsStore()
useStickerMarks(() => {
  const keeper = listed.value?.kept_by
  return keeper?.kind === "gem" ? gems.gems.find((gem) => gem.id === keeper.id) || {} : null
})

const _chatStoreRef = shallowRef(null)
const chat = new Proxy(
  {},
  {
    get(_target, key) {
      const inner = _chatStoreRef.value
      if (!inner) return undefined
      return inner[key]
    },
    set(_target, key, value) {
      const inner = _chatStoreRef.value
      if (!inner) return false
      inner[key] = value
      return true
    },
  },
)
watch(
  sessionName,
  (name) => {
    if (!name) return
    _chatStoreRef.value = useChatStore(scope.value)
  },
  { immediate: true },
)
// Nothing runs here: a card shows what was kept of the screen, large.
provideScreenLink({ open: (_, kept) => kept && openImageLightbox(kept), pathOf: () => "", named: (place) => place })
/** Tells who works in a running session; null for a saved one, where nobody does. */
const works = inject(LIVE_WORK, null)
/** Whose conversation was read when the page was left. */
const readLast = ref("")
useKept(detail, "conv", { readLast })
const loading = ref(false)
const error = ref("")
/** Whether the conversation that is open has something on the screen, which stays whatever is read. */
const shown = computed(() => Boolean(chat.messagesByTab?.[chat.activeTab]?.length))
/** Whose conversation is read while nothing of it is shown. */
const readsTab = ref("")
const reads = computed(() => !shown.value && readsTab.value === chat.activeTab)
const viewerMeta = ref(null)
const historyTargets = ref([])
const showReasoning = ref(false)
const activeReasoningEntries = computed(() => (chat.messagesByTab?.[chat.activeTab] || []).flatMap((message, messageIndex) => (message._fallbackReasoning || []).map((entry) => ({ messageIndex, ...entry }))))

/** A creature as the session was saved with it. */
function savedOne(creature) {
  const saved = viewerMeta.value?.live_graph_manifest?.creatures || []
  return saved.find((entry) => [entry.name, entry.creature_id, entry.display_name].includes(creature))
}
/** The folder it worked in. */
const folderOf = (creature) => savedOne(creature)?.pwd || viewerMeta.value?.pwd || ""
const lookOf = (creature) => savedOne(creature)?.look || ""
const homeOf = (creature) => ((viewerMeta.value?.agents || []).includes(creature) ? homes.value[creature] || home.value : "")

function resetViewer() {
  showReasoning.value = false
  chat._cleanup()
  chat._instanceId = scope.value
  chat._instanceType = viewerMeta.value?.config_type === "terrarium" ? "terrarium" : "creature"
  chat.tabs = []
  chat.messagesByTab = {}
  chat.tokenUsage = {}
  chat.runningJobs = {}
  chat.unreadCounts = {}
  chat.queuedMessagesByTab = {}
  chat.processingByTab = {}
  chat.sessionInfo = {
    sessionId: viewerMeta.value?.session_id || "",
    model: "",
    agentName: "",
    compactThreshold: 0,
    maxContext: 0,
  }
}

function ensureTabs(tabs) {
  chat.tabs = tabs
  // Nothing runs here that could answer again.
  chat.capabilitiesByTab = Object.fromEntries(tabs.map((tab) => [tab, { history_edit: false }]))
  chat.messagesByTab = Object.fromEntries(tabs.map((tab) => [tab, chat.messagesByTab[tab] || []]))
  const wanted = [chat.landing?.tab, chat.activeTab, readLast.value, tabs[0]]
  chat.activeTab = wanted.find((tab) => tabs.includes(tab)) || null
}

/** Read the conversation of `tab`, or on in it. One that was changed, by a compaction or an edit, begins anew. */
function readConversation(tab) {
  const whose = `${scope.value}\n${tab}`
  if (!underWay.has(whose))
    underWay.set(
      whose,
      readNow(tab).finally(() => underWay.delete(whose)),
    )
  return underWay.get(whose)
}
const underWay = new Map()

async function readNow(tab) {
  const store = _chatStoreRef.value
  const name = sessionName.value
  const here = () => store === _chatStoreRef.value && name === sessionName.value
  const anew = () => store.initHistoryPage(tab, { kind: "saved", sessionName: name })
  readsTab.value = tab
  try {
    let result = store.historyPageByTab[tab]?.historyId ? await store.refreshHistoryHead(tab) : await anew()
    if (result.resetRequired && here()) result = await anew()
    return !here() || result.applied || (!result.resetRequired && Boolean(store.messagesByTab[tab]?.length))
  } finally {
    if (readsTab.value === tab) readsTab.value = ""
  }
}

async function loadTarget(tab) {
  if (tab && !(await readConversation(tab))) throw new Error(t(detail.live ? "sessionViewer.behind" : "sessionViewer.conv.changed"))
}

/** Say that it could not be read; a running session is read again by itself. */
function failed(err) {
  error.value = apiErrorDetail(err)
  if (detail.live) detail.missed()
}

let loadSequence = 0
async function loadSession() {
  const sequence = ++loadSequence
  const name = sessionName.value
  loading.value = true
  error.value = ""
  try {
    const index = await sessionAPI.getHistoryIndex(name)
    if (sequence !== loadSequence || name !== sessionName.value) return
    viewerMeta.value = index.meta || {}
    historyTargets.value = index.targets || []
    resetViewer()
    ensureTabs(historyTargets.value)
    if (chat.activeTab) {
      await loadTarget(chat.activeTab)
    }
  } catch (err) {
    if (sequence === loadSequence && name === sessionName.value) failed(err)
  } finally {
    if (sequence === loadSequence) loading.value = false
  }
}

// The tabs of the conversation choose whose is read.
watch(
  () => chat.activeTab,
  async (tab) => {
    if (tab) readLast.value = tab
    if (loading.value || !tab) return
    error.value = ""
    if (chat.messagesByTab[tab]?.length) return void (detail.live && follow().catch(() => detail.missed()))
    try {
      await loadTarget(tab)
    } catch (err) {
      if (chat.activeTab === tab) failed(err)
    }
  },
)

watch(
  sessionName,
  (name) => {
    if (!name) return
    chat.activeTab = null
    loadSession()
  },
  { immediate: true },
)

// Find names the creature whose conversation is read while this one is kept.
watch(
  () => chat.landing?.tab,
  (tab) => tab && !loading.value && chat.tabs.includes(tab) && (chat.activeTab = tab),
)
let left = false
onDeactivated(() => {
  left = true
  // Who left before it was there has it read once they come back.
  loadSequence += 1
})
onActivated(() => {
  if (!left) return
  left = false
  if (loading.value || (error.value && !shown.value)) return void loadSession()
  // What was said since is added at the end.
  if (chat.historyPageByTab?.[chat.activeTab]?.historyId) chat.refreshHistoryHead(chat.activeTab).catch(() => {})
})

/** Read on in the conversation of a running session: who joined, and what was said since. */
async function follow() {
  if (loading.value) return
  if (error.value && !chat.tabs?.length) {
    await loadSession()
    if (error.value) throw new Error(error.value)
    return
  }
  viewerMeta.value = detail.meta || viewerMeta.value
  const come = detail.targets.filter((tab) => !chat.tabs.includes(tab))
  const before = chat.activeTab
  if (come.length) ensureTabs([...detail.targets, ...chat.tabs.filter((tab) => !detail.targets.includes(tab))])
  const tab = chat.activeTab
  // Another one is read because it is open now.
  if (!tab || tab !== before) return
  await loadTarget(tab)
  if (chat.activeTab === tab) error.value = ""
}
useFollowed(detail, follow)

// The viewer borrows the live chat store as its render surface (it
// writes saved-session events into ``messagesByTab`` / ``tabs`` and
// flips ``_instanceId`` to ``session:<name>``). Wipe everything on
// unmount so navigating to a running instance afterwards doesn't show
// the previous session's frozen history while ``initForInstance`` is
// still awaiting its ``fetchOne`` round-trip.
onUnmounted(() => {
  loadSequence += 1
  chat.resetForRouteSwitch()
})
</script>
