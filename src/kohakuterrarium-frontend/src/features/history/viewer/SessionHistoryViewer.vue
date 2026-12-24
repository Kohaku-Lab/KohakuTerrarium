<template>
  <div v-if="isCompact" class="kt-v2 kt-v2-canvas h-full min-h-0 flex flex-col overflow-hidden">
    <p v-if="loading" class="flex-1 m-0 flex items-center justify-center kt-text-body text-warm-600 dark:text-warm-400">{{ t("sessionViewer.conv.loading") }}</p>
    <div v-else-if="error" class="flex-1 flex flex-col items-center justify-center gap-2 px-6 text-center" role="alert">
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
      <ReadingChat :key="viewerInstance.id" :scope="viewerInstance.id" class="flex-1" />
    </template>
  </div>
  <div v-else class="h-full min-h-0 flex flex-col overflow-hidden">
    <div class="flex-1 min-h-0 overflow-hidden px-3 py-3">
      <div class="h-full min-h-0 flex flex-col gap-3 lg:gap-4">
        <div class="flex items-center gap-3 shrink-0">
          <div class="min-w-0">
            <div class="font-medium text-warm-800 dark:text-warm-200 truncate">{{ title || sessionName }}</div>
            <div class="text-secondary kt-text-caption">{{ t("sessionViewer.conv.title") }}</div>
          </div>
        </div>

        <div class="shrink-0 card p-2.5 lg:p-3">
          <div class="kt-text-micro uppercase tracking-wider text-warm-400 mb-2 px-1">{{ t("sessionViewer.conv.targets") }}</div>
          <div class="flex gap-2 overflow-x-auto lg:grid lg:grid-cols-1 lg:gap-1 lg:overflow-visible">
            <button v-for="tab in chat.tabs" :key="tab" class="text-left px-3 py-2 rounded-lg border transition-colors whitespace-nowrap lg:w-full" :class="chat.activeTab === tab ? 'border-iolite bg-iolite/10 dark:bg-iolite/15' : 'border-warm-200 dark:border-warm-700 hover:border-iolite hover:bg-warm-50 dark:hover:bg-warm-800'" @click="selectTab(tab)">
              <span class="font-medium text-warm-800 dark:text-warm-200">{{ tabLabel(tab) }}</span>
            </button>
          </div>
        </div>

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
          <div v-if="loading" class="card h-full flex items-center justify-center text-secondary">{{ t("sessionViewer.conv.loading") }}</div>
          <div v-else-if="error" class="card h-full flex flex-col items-center justify-center text-center p-6">
            <div class="i-carbon-warning-alt text-2xl text-coral mb-3" />
            <div class="text-warm-700 dark:text-warm-300 mb-2">{{ t("sessionViewer.conv.failed") }}</div>
            <div class="text-secondary kt-text-caption mb-4">{{ error }}</div>
            <button class="btn-secondary" @click="loadSession">{{ t("common.retry") }}</button>
          </div>
          <div v-else class="h-full min-h-0 overflow-hidden">
            <ChatPanel :instance="viewerInstance" :empty-title="t('sessionViewer.conv.empty')" :empty-subtitle="t('sessionViewer.conv.emptyHint')" />
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { provideScreenLink } from "@/features/chat/tools/screen/screenLink"
import ChatPanel from "@/features/chat/panel/ChatPanel.vue"
import { useChatStore } from "@/features/chat/store/chat"
import ReadingChat from "@/features/history/viewer/touch/ReadingChat.vue"
import { provideQuestionHost } from "@/features/questions/questionHost"
import { provideContinueApart } from "@/features/history/apart/useContinueApart"
import { useSessionDetailStore } from "@/features/history/store/sessionDetail"
import { SAVED_SESSION_TITLE } from "@/features/shell/store/useSavedSessionTitle"
import { useConversationsStore } from "@/features/shell/store/conversations"
import { useGemsStore } from "@/features/gems/store/gems"
import { useStickerMarks } from "@/features/stickers/useStickerMarks"
import { sessionAPI } from "@/platform/api/api"
import { apiErrorDetail } from "@/platform/api/apiErrors"
import { useDensity } from "@/platform/device/useDensity"
import { useI18n } from "@/platform/i18n/i18n"
import { openImageLightbox } from "@/platform/links/imageLightbox"

const { t } = useI18n()
const { isCompact } = useDensity()
const detail = useSessionDetailStore()
provideQuestionHost({ reading: true })

const sessionName = computed(() => detail.name)
const title = inject(SAVED_SESSION_TITLE, "")

const conversations = useConversationsStore()
/** The machine of each creature, as far as it is known. */
const homes = computed(() => Object.fromEntries(detail.parts.flatMap((part) => part.agents.map((agent) => [agent, part.node_id]))))
const listed = computed(() => conversations.rows.find((row) => row.saved_name === sessionName.value))
const home = computed(() => listed.value?.node_id || "")
const HERE = ["", "_host"]
// What another machine keeps goes on there; the copy of it here cannot.
provideContinueApart(() => {
  if (listed.value?.kept_by) return ""
  const nodes = [detail.origin, home.value, ...detail.parts.map((part) => part.node_id)]
  return nodes.every((node) => HERE.includes(node || "")) ? sessionName.value : ""
})
const gems = useGemsStore()
useStickerMarks(() => {
  const keeper = listed.value?.kept_by
  return keeper?.kind === "gem" ? gems.gems.find((gem) => gem.id === keeper.id) || {} : null
})

// ChatPanel scopes its store by ``props.instance.id`` (see
// ``useChatStore`` factory). The viewer renders ``<ChatPanel
// :instance="viewerInstance">`` with ``id = "session:<name>"``, so the
// viewer's own writes (``loadTarget`` → ``messagesByTab[tab]``) MUST go
// into that SAME scope or ChatPanel's reads come up empty and the
// transcript renders blank.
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
    _chatStoreRef.value = useChatStore(`session:${name}`)
  },
  { immediate: true },
)
// Nothing runs here: a card shows what was kept of the screen, large.
provideScreenLink({ open: (_, kept) => kept && openImageLightbox(kept), pathOf: () => "", named: (place) => place })
const loading = ref(false)
const error = ref("")
const viewerMeta = ref(null)
const historyTargets = ref([])
const showReasoning = ref(false)
const activeReasoningEntries = computed(() => (chat.messagesByTab?.[chat.activeTab] || []).flatMap((message, messageIndex) => (message._fallbackReasoning || []).map((entry) => ({ messageIndex, ...entry }))))

const viewerInstance = computed(() => {
  const meta = viewerMeta.value || {}
  const configType = meta.config_type === "terrarium" ? "terrarium" : "creature"
  return {
    id: `session:${sessionName.value}`,
    type: configType,
    config_name: meta.terrarium_name || sessionName.value,
    creatures: (meta.agents || []).filter((name) => name !== "root").map((name) => ({ name, status: "idle", home_node: homes.value[name] || home.value })),
    channels: historyTargets.value.filter((target) => target.startsWith("ch:")).map((target) => ({ name: target.slice(3), type: "broadcast" })),
  }
})

function resetViewer() {
  showReasoning.value = false
  chat._cleanup()
  chat._instanceId = `session:${sessionName.value}`
  chat._instanceType = viewerInstance.value.type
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
  if (!chat.activeTab || !tabs.includes(chat.activeTab)) chat.activeTab = tabs[0] || null
}

async function loadTarget(tab) {
  if (!tab) return
  const store = _chatStoreRef.value
  const name = sessionName.value
  const result = store.historyPageByTab[tab]?.historyId ? await store.refreshHistoryHead(tab) : await store.initHistoryPage(tab, { kind: "saved", sessionName: name })
  if (store !== _chatStoreRef.value || name !== sessionName.value) return
  if (!result.applied) error.value = t("sessionViewer.conv.changed")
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
    if (sequence === loadSequence && name === sessionName.value) error.value = err?.response?.data?.detail || err?.message || String(err)
  } finally {
    if (sequence === loadSequence) loading.value = false
  }
}

function selectTab(tab) {
  chat.activeTab = tab
}

// The tabs of the conversation itself choose a target too.
watch(
  () => chat.activeTab,
  async (tab) => {
    if (loading.value || !tab || chat.messagesByTab[tab]?.length) return
    try {
      await loadTarget(tab)
    } catch (err) {
      error.value = apiErrorDetail(err)
    }
  },
)

function tabLabel(tab) {
  if (tab === "root") return t("common.rootAgent")
  if (tab.startsWith("ch:")) return `# ${tab.slice(3)}`
  return tab
}

watch(
  sessionName,
  (name) => {
    if (!name) return
    chat.activeTab = null
    loadSession()
  },
  { immediate: true },
)

// Live-session refresh signal (UXI-01): repull the active target's
// history so new conversation appears without a full reset. Only bumps
// for a live inspector; a saved session never fires this.
watch(
  () => detail.reloadKey,
  () => {
    if (chat.activeTab) loadTarget(chat.activeTab).catch(() => {})
  },
)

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
