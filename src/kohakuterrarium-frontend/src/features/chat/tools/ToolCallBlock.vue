<template>
  <div class="rounded-lg overflow-hidden min-w-0" :data-calls="tc.id" :class="tc.kind === 'subagent' ? 'border border-taaffeite/25 dark:border-taaffeite/30' : 'border border-sapphire/20 dark:border-sapphire/25'">
    <!-- Header -->
    <div class="kt-tap relative flex items-center gap-2 kt-text-caption px-3 py-1 min-h-8 [@media(pointer:coarse)]:min-h-11 cursor-pointer select-none min-w-0" :class="tc.kind === 'subagent' ? 'bg-taaffeite/8 dark:bg-taaffeite/12' : 'bg-sapphire/8 dark:bg-sapphire/12'" @click="press">
      <RowButton :aria-expanded="expanded" :aria-label="heardAs" data-testid="tool-toggle" />
      <span :class="statusIcon.class" aria-hidden="true">{{ statusIcon.icon }}</span>
      <span class="font-semibold font-mono truncate min-w-0" aria-hidden="true" :class="tc.kind === 'subagent' ? 'text-taaffeite dark:text-taaffeite-light' : 'text-iolite dark:text-iolite-light'">
        {{ tc.kind === "subagent" ? `[${t("chat.call.sub")}] ${name}` : name }}
      </span>
      <span class="text-warm-400 dark:text-warm-500 truncate flex-1 font-mono min-w-0 [@media(pointer:coarse)]:py-3 [@media(pointer:coarse)]:-my-3">
        <template v-for="(piece, i) in argPieces" :key="i"
          ><span v-if="piece.file && openFile" role="link" tabindex="0" class="[@media(pointer:coarse)]:py-3 hover:text-iolite dark:hover:text-iolite-light underline decoration-dotted underline-offset-2" :title="signsShown(piece.file.path)" data-testid="tool-file-link" @click.stop="openFile(piece.file)" @keydown.enter.stop="openFile(piece.file)">{{ signsShown(piece.text) }}</span
          ><template v-else>{{ signsShown(piece.text) }}</template></template
        >
        <span v-if="tc.kind === 'subagent' && (tc.llm_name || tc.model)"> · {{ t("chat.call.model", { name: nameOfModel(tc.llm_name || tc.model) }) }}</span>
      </span>
      <span v-if="failure" class="kt-text-caption text-warm-500 shrink-0 max-w-[45%] truncate" :title="failure" aria-hidden="true" data-testid="tool-failure">{{ failure }}</span>
      <span v-else-if="decision" class="kt-text-caption text-warm-500 shrink-0 max-w-[45%] truncate" :title="decision" aria-hidden="true" data-testid="tool-decision">{{ decision }}</span>
      <span v-if="tc.notStarted" class="kt-text-caption text-warm-500 shrink-0" data-testid="tool-not-started">{{ t("chat.call.notStarted") }}</span>
      <span v-if="away" class="kt-text-micro text-warm-500 shrink-0">{{ t("machine.awayShort") }}</span>
      <span v-else-if="elapsed" class="kt-text-micro text-warm-400 font-mono shrink-0">{{ elapsed }}</span>
      <span v-if="showScreen || canPromote" class="contents [@media(pointer:coarse)]:flex [@media(pointer:coarse)]:items-center [@media(pointer:coarse)]:gap-7 [@media(pointer:coarse)]:mx-3">
        <button v-if="showScreen" type="button" class="i-carbon-screen kt-text-body shrink-0 text-iolite hover:opacity-70" :title="t('chat.call.screen')" :aria-label="t('chat.call.screen')" data-testid="tool-screen" @click.stop="showIt" />
        <button v-if="canPromote" type="button" class="i-carbon-send-to-back kt-text-body shrink-0 text-iolite hover:opacity-70" :title="t('chat.call.promote')" :aria-label="t('chat.call.promoteLabel')" data-testid="tool-promote" @click.stop="chat.promoteTask(tc.jobId || tc.id)" />
      </span>
      <span v-if="tc.result || tc.tools_used?.length || tc.children?.length || tc.status === 'running'" class="i-carbon-chevron-down text-warm-400 transition-transform kt-text-micro shrink-0" :class="{ 'rotate-180': expanded }" />
    </div>

    <WaitingLine v-if="running" :job-id="String(tc.jobId || tc.id || '')" class="px-3 pb-1.5" :class="tc.kind === 'subagent' ? 'bg-taaffeite/8 dark:bg-taaffeite/12' : 'bg-sapphire/8 dark:bg-sapphire/12'" />
    <p v-if="held" class="m-0 px-3 pb-1.5 kt-text-caption text-amber-shadow dark:text-amber-light bg-sapphire/8 dark:bg-sapphire/12" data-testid="tool-held">{{ held }}</p>
    <WorkWindowLine v-if="running && atWork" :title="atWork.title" :users="atWork.users" :job-id="String(tc.jobId || tc.id || '')" class="px-3 pb-1.5 bg-sapphire/8 dark:bg-sapphire/12" />

    <!-- Pinned media (the tool's product) stays visible while details are collapsed;
         the tool's media policy decides, so a file the creature merely looked at folds away. -->
    <div v-if="tc.kind !== 'subagent' && pinnedMediaParts.length" class="flex flex-col gap-2 p-2 border-t border-sapphire/15 dark:border-sapphire/20 bg-sapphire/4 dark:bg-sapphire/6" data-testid="tool-media-pinned">
      <template v-for="(part, i) in pinnedMediaParts" :key="i">
        <MediaImage v-if="part.type === 'image_url'" :src="part.image_url.url" image-class="tool-inline-image kt-see-through" @dragstart="dragToolImageOut($event, part.image_url.url)" />
        <GivenFile v-else :file="part.file" />
      </template>
    </div>

    <!-- Expanded content -->
    <div v-if="expanded" class="border-t min-w-0" :class="tc.kind === 'subagent' ? 'border-taaffeite/15 dark:border-taaffeite/20' : 'border-sapphire/15 dark:border-sapphire/20'">
      <p v-if="said" class="m-0 px-3 pt-2 kt-text-caption break-words text-warm-700 dark:text-warm-200 bg-sapphire/4 dark:bg-sapphire/6" data-testid="tool-said">{{ said }}</p>
      <template v-if="tc.kind === 'subagent'">
        <!-- Sub-agent nested tool calls (warm recessed bg — sapphire tool items pop against it) -->
        <div v-if="tc.children?.length" ref="childrenEl" class="px-2 py-1.5 space-y-1 bg-warm-100 dark:bg-warm-800/80 border-b border-taaffeite/15 dark:border-taaffeite/20 max-h-48 overflow-y-auto overflow-x-hidden min-w-0" @scroll="onChildrenScroll">
          <ToolCallBlock v-for="(child, i) in tc.children" :key="i" :tc="child" :expanded="childExpanded[i]" :depth="depth + 1" @toggle="toggleChild(i)" />
        </div>
        <!-- Sub-agent result (taaffeite tinted) -->
        <div v-if="tc.result && tc.status !== 'interrupted'" class="relative">
          <div ref="resultEl" class="px-3 py-2 bg-taaffeite/8 dark:bg-taaffeite/12 kt-text-caption max-h-48 overflow-y-auto scroll-smooth sa-result" @scroll="onResultScroll">
            <template v-if="tc.resultParts?.length">
              <div class="flex flex-col gap-2">
                <template v-for="(part, i) in tc.resultParts" :key="i">
                  <MarkdownRenderer v-if="part.type === 'text'" :content="part.text || ''" :origin="markdownOrigin" />
                  <MediaImage v-else-if="part.type === 'image_url'" :src="part.image_url?.url" image-class="tool-inline-image kt-see-through" @dragstart="dragToolImageOut($event, part.image_url?.url)" />
                  <GivenFile v-else-if="part.type === 'file'" :file="part.file" />
                </template>
              </div>
            </template>
            <MarkdownRenderer v-else :content="refusedChild || ended || tc.result" :origin="markdownOrigin" />
          </div>
        </div>
        <div v-else-if="tc.status === 'interrupted'" class="px-3 py-2 kt-text-caption text-amber dark:text-amber-light bg-amber/6 dark:bg-amber/10">{{ t("chat.call.interrupted") }}</div>
        <div v-else-if="tc.status === 'running'" class="px-3 py-2 kt-text-caption text-warm-400 bg-taaffeite/4 dark:bg-taaffeite/6">{{ away ? t("machine.callAway", { machine: awayAt }) : t("chat.call.running") }}</div>
        <!-- Sub-agent stats bar (solid dark strip) -->
        <div v-if="tc.turns || tc.total_tokens || tc.duration || tc.status === 'running'" class="px-3 py-1 kt-text-micro text-taaffeite-shadow dark:text-taaffeite-light font-mono border-t border-taaffeite/20 dark:border-taaffeite/25 bg-taaffeite/15 dark:bg-taaffeite/20 flex flex-wrap gap-x-3">
          <span v-if="tc.status !== 'running' && tc.turns">{{ t("chat.call.turns", { count: tc.turns }) }}</span>
          <span v-if="tc.status === 'running' && tc.children?.length">{{ t("chat.call.toolCalls", { count: tc.children.length }) }}</span>
          <span v-if="tc.total_tokens">{{ t("chat.call.tokens", { count: tc.total_tokens.toLocaleString() }) }}</span>
          <SubagentUsage :call="tc" />
          <span v-if="elapsed">{{ elapsed }}</span>
        </div>

        <!-- Sub-agent inner conversation (read) + send to a live run -->
        <div class="border-t border-taaffeite/15 dark:border-taaffeite/20">
          <button class="w-full flex items-center gap-2 px-3 py-1.5 kt-text-caption text-taaffeite-shadow dark:text-taaffeite-light bg-taaffeite/6 dark:bg-taaffeite/8 hover:bg-taaffeite/10 dark:hover:bg-taaffeite/14 min-w-0" @click.stop="toggleConversation">
            <span class="i-carbon-chat kt-text-caption shrink-0" />
            <span>{{ t("chat.subagent.conversation") }}</span>
            <span class="flex-1" />
            <span class="i-carbon-chevron-down kt-text-micro transition-transform shrink-0" :class="{ 'rotate-180': convOpen }" />
          </button>
          <SubagentConversationPanel v-if="convOpen" class="m-2" :session-id="conversationSessionId" :parent="messageTab || chat.activeTab || ''" :speaker="toldBy() || tabLabel(messageTab || chat.activeTab, chat._rootSourceName)" :job-id="tc.jobId || ''" :name="tc.name" :run="tc.run" :status="away ? 'away' : tc.status" :away="awayAt" :depth="depth" :live="conversationLive" />
        </div>
      </template>
      <RefusedRow v-else-if="refusedCall" :message="refusedCall" :tool="tc.name" class="bg-sapphire/4 dark:bg-sapphire/6 text-warm-600 dark:text-warm-300" />
      <!-- A UI extension owning this tool renders its body. -->
      <component :is="toolRenderer.component" v-else-if="toolRenderer" :call="tc" />
      <template v-else>
        <!-- Collapsible media: shown only while the block is expanded. -->
        <div v-if="collapsibleMediaParts.length" class="flex flex-col gap-2 p-2 border-b border-sapphire/15 dark:border-sapphire/20 bg-sapphire/4 dark:bg-sapphire/6" data-testid="tool-media-collapsible">
          <template v-for="(part, i) in collapsibleMediaParts" :key="i">
            <MediaImage v-if="part.type === 'image_url'" :src="part.image_url.url" image-class="tool-inline-image kt-see-through" @dragstart="dragToolImageOut($event, part.image_url.url)" />
            <GivenFile v-else :file="part.file" />
          </template>
        </div>
        <!-- Tool raw output, scrollable accordion -->
        <div v-if="detailParts.length || !tc.resultParts?.length" ref="resultEl" class="kt-text-caption font-mono px-3 py-2 text-warm-500 whitespace-pre-wrap max-h-64 overflow-y-auto overflow-x-hidden bg-sapphire/4 dark:bg-sapphire/6 min-w-0 break-all" @scroll="onResultScroll">
          <template v-if="detailParts.length">
            <div class="flex flex-col gap-2">
              <template v-for="(part, i) in detailParts" :key="i">
                <MarkdownRenderer v-if="part.type === 'text'" :content="part.text || ''" :origin="markdownOrigin" />
                <GivenFile v-else-if="part.type === 'file'" :file="part.file" />
              </template>
            </div>
          </template>
          <template v-else>
            {{ ended || tc.result || (away ? t("machine.callAway", { machine: awayAt }) : t("chat.call.noOutput")) }}
          </template>
        </div>
        <div v-if="tc.resultMeta?.truncated" class="px-3 py-1 kt-text-micro border-t border-sapphire/15 dark:border-sapphire/20 bg-sapphire/8 dark:bg-sapphire/10 text-amber-shadow dark:text-amber-light font-mono">
          {{ t("chat.call.truncated") }}<span v-if="tc.resultMeta.omitted_text_bytes"> · {{ t("chat.call.omitted", { count: tc.resultMeta.omitted_text_bytes.toLocaleString() }) }}</span>
        </div>
        <div v-if="artifactLinks.length" class="px-3 py-1.5 kt-text-micro border-t border-sapphire/15 dark:border-sapphire/20 bg-sapphire/8 dark:bg-sapphire/10 font-mono">
          <div class="text-warm-400 mb-0.5">{{ t("chat.tool.savedArtifacts") }}</div>
          <a v-for="artifact in artifactLinks" :key="artifact.relative_path" :href="artifact.url" target="_blank" rel="noopener noreferrer" class="block text-iolite hover:underline truncate" :title="signsShown(artifact.relative_path)">
            {{ signsShown(artifact.relative_path) }}
          </a>
        </div>
      </template>
    </div>
  </div>
</template>

<script setup>
import { signsShown } from "@/design/format/signs"
import { computed, inject, unref } from "vue"

import RowButton from "@/design/RowButton.vue"
import { usePearlHost } from "@/features/canvas/cards/pearlHost"
import { toolRenderers } from "@/ext/kinds/chat/renderers"
import { useChatStore } from "@/features/chat/store/chat"
import { provideToldBy, useToldBy } from "@/features/chat/subagent/toldBy"
import { useDecision } from "@/features/chat/tools/decisions"
import { useModelNames } from "@/features/models/inventory/useModelNames"
import { tabLabel } from "@/state/sessions/members/creatureKeys"

import MarkdownRenderer from "@/features/markdown/MarkdownRenderer.vue"
import { useFileLinks } from "@/features/markdown/fileLinks.js"
import { safeArtifactUrl } from "@/features/markdown/media/mediaRefs.js"
import { useMediaParts } from "@/features/markdown/media/mediaResolver.js"
import { pageOrigin } from "@/platform/hosts/pageOrigin"
import { useI18n } from "@/platform/i18n/i18n"
import { holdsTurn } from "@/features/questions/open"
import { SubagentConversationPanel } from "@/features/chat/subagent/lazyPanel"
import SubagentUsage from "./SubagentUsage.vue"
import { builtinToolBody } from "./bodies/builtinToolBodies.js"
import { isMediaPinned } from "./pinnedMedia.js"
import { toolName } from "./chatToolGrouping.js"
import { exitCode, heldFor, plainEnd, waitsForTeam } from "./callEnd.js"
import RefusedRow from "@/features/chat/message/refused/RefusedRow.vue"
import { refusalInResult, refusalTitle, saidInResult } from "@/features/chat/message/refused/refusal.js"
import { saidError } from "./saidErrors.js"
import { toolArgPieces } from "./toolArgs.js"
import { dragToolImageOut } from "./toolImageDrag.js"
import { MediaImage } from "@/features/markdown/media/MediaPreview.js"
import GivenFile from "@/features/chat/message/given/GivenFile.vue"
import WaitingLine from "./WaitingLine.vue"
import WorkWindowLine from "./WorkWindowLine.vue"
import { placeOf, useScreenLink, worksAtScreen } from "./screen/screenLink.js"

/** As much of its arguments as is said with the name of a call. */
const SAID_ARGS = 120

const nameOfModel = useModelNames()
const props = defineProps({
  tc: { type: Object, required: true },
  expanded: { type: Boolean, default: false },
  depth: { type: Number, default: 0 },
})

const emit = defineEmits(["toggle"])
const chat = inject("chatStore", null) || useChatStore()
// The conversation this call belongs to; the active one where no message row says.
const messageTab = inject("messageTab", null)
const toldBy = useToldBy()
provideToldBy(() => props.tc.name)
const name = computed(() => toolName(props.tc.name))
const toolRenderer = computed(() => toolRenderers.get(props.tc.name) || builtinToolBody(props.tc))
const { t } = useI18n()
const decision = useDecision(() => props.tc.jobId, t)
const openFile = useFileLinks()
const screenLink = useScreenLink()
const showScreen = computed(() => worksAtScreen(props.tc) && Boolean(screenLink?.pathOf(placeOf(props.tc))))
const showIt = () => screenLink.open(placeOf(props.tc))
const shownMedia = useMediaParts()
const pearlHost = usePearlHost()
const argPieces = computed(() => toolArgPieces(props.tc, { carded: Boolean(pearlHost) }))
const markdownOrigin = pageOrigin()
const mediaParts = computed(() => shownMedia(props.tc.resultParts))
const mediaPinned = computed(() => isMediaPinned(props.tc, Boolean(pearlHost)))
const pinnedMediaParts = computed(() => (mediaPinned.value ? mediaParts.value : []))
const collapsibleMediaParts = computed(() => (mediaPinned.value ? [] : mediaParts.value))
const detailParts = computed(() => (Array.isArray(props.tc.resultParts) ? props.tc.resultParts : []).filter((part) => part?.type !== "image_url" && !shownMedia([part]).length))
const artifactLinks = computed(() =>
  (Array.isArray(props.tc.resultMeta?.artifacts) ? props.tc.resultMeta.artifacts : [])
    .map((artifact) => ({
      ...artifact,
      url: safeArtifactUrl(artifact?.url),
    }))
    .filter((artifact) => artifact.url && typeof artifact.relative_path === "string"),
)

const convOpen = ref(false)
const conversationLive = computed(() => !String(chat._instanceId || "").startsWith("session:"))
const conversationSessionId = computed(() => (conversationLive.value ? chat._instanceGraphId || "" : String(chat._instanceId || "").slice("session:".length)))
function toggleConversation() {
  convOpen.value = !convOpen.value
}

// Track expanded state for child tool blocks
const childExpanded = reactive({})

function toggleChild(index) {
  childExpanded[index] = !childExpanded[index]
}

// ── Follow-mode auto-scroll for the two internal scroll containers. ──
// Logic mirrors the transcript's own scroller: we auto-stick to the bottom
// while the user hasn't manually scrolled up. Once they do, we stop
// following until they scroll back within ~32 px of the bottom.
const NEAR_BOTTOM_PX = 32
const childrenEl = ref(null)
const resultEl = ref(null)
const childrenFollow = ref(true)
const resultFollow = ref(true)

function _isNearBottom(el) {
  if (!el) return true
  return el.scrollHeight - el.scrollTop - el.clientHeight < NEAR_BOTTOM_PX
}

function onChildrenScroll() {
  childrenFollow.value = _isNearBottom(childrenEl.value)
}
function onResultScroll() {
  resultFollow.value = _isNearBottom(resultEl.value)
}

function _stickToBottom(el, follow) {
  if (!el || !follow) return
  // Next tick so the DOM has the new child/content height.
  nextTick(() => {
    if (!el || !follow.value) return
    el.scrollTop = el.scrollHeight
  })
}

// Follow new sub-agent child tool calls.
watch(
  () => props.tc.children?.length,
  () => _stickToBottom(childrenEl.value, childrenFollow),
)

// Follow streaming tool / sub-agent result growth. The result string
// grows character by character during streaming, and resultParts
// length changes when new parts arrive.
watch(
  () => [typeof props.tc.result === "string" ? props.tc.result.length : 0, props.tc.resultParts?.length || 0],
  () => _stickToBottom(resultEl.value, resultFollow),
)

// The machine of a running call went away: how the call goes on is not known here.
const awayAt = computed(() => chat.machineAwayAt(messageTab?.value || chat.activeTab))
const away = computed(() => props.tc.status === "running" && !!awayAt.value)
const running = computed(() => props.tc.status === "running" && !away.value)
/** The window of the user's desktop this call works in, unless it waits for the user now. */
const atWork = computed(() => {
  const job = chat.runningJobs?.[props.tc.jobId || props.tc.id]
  if (!job || !worksAtScreen(props.tc)) return null
  return job.waitingFor?.id === "user" ? null : job.worksIn
})

// Elapsed time — chat.getJobElapsed reads _jobTick internally so this
// recomputes every second while a job is running.
const elapsed = computed(() => {
  if (running.value) return chat.getJobElapsed(props.tc)
  if (props.tc.duration) return `${props.tc.duration.toFixed(1)}s`
  return ""
})

// A press this soon after the row was drawn open by itself was meant to open it.
const MEANT_MS = 1000
let decided = false
let openedAt = -Infinity

function press() {
  decided = true
  const isMet = props.expanded && performance.now() - openedAt < MEANT_MS
  openedAt = -Infinity
  if (!isMet) emit("toggle")
}

// A running sub-agent opens once by itself, with its first call, unless the user has pressed its row.
watch(
  () => props.tc.children?.length,
  (len) => {
    if (!len || decided || props.tc.kind !== "subagent" || props.tc.status !== "running" || props.expanded) return
    decided = true
    openedAt = Infinity
    emit("toggle")
    requestAnimationFrame(() => openedAt === Infinity && (openedAt = performance.now()))
  },
)

// The call stands still until the user answers what it asks.
const asks = computed(() => (chat.messagesByTab?.[unref(messageTab) || chat.activeTab] || []).some((message) => holdsTurn(message) && (message.payload?.tool || "ask") === name.value))

// Offer the background to running direct tasks after 1 second. We
// re-read elapsed.value so this computed is invalidated whenever the
// store's job tick advances.
const canPromote = computed(() => {
  if (!running.value) return false
  const jobId = props.tc.jobId || props.tc.id
  const job = chat.runningJobs[jobId]
  if (!job || !job.promotable || asks.value) return false
  void elapsed.value
  return Date.now() - (props.tc.startedAt || 0) > 1000
})

const ended = computed(() => {
  const plain = props.tc.status === "error" || props.tc.status === "interrupted" ? plainEnd(props.tc.result, props.tc.writtenBy) : null
  return plain ? t(plain.key, plain.values) : ""
})

const refusedChild = computed(() => (props.tc.kind === "subagent" && props.tc.status === "error" ? saidInResult(t, props.tc.result) : ""))

/** A tool call that a service or a server refused: `{refusal, rest}`. */
const refusedCall = computed(() => (props.tc.kind !== "subagent" && props.tc.status === "error" ? refusalInResult(props.tc.result) : null))

/** What KT itself says of a failed call, in the words of the page. */
const said = computed(() => {
  if (props.tc.kind === "subagent" || props.tc.status !== "error" || ended.value || refusedCall.value) return ""
  const known = saidError(props.tc.result, props.tc.name)
  return known ? t(known.key, known.values) : ""
})

/** Why the call failed, in one line; the opened row says it whole. */
const failure = computed(() => {
  if (refusedChild.value || props.tc.status !== "error" || ended.value || props.expanded || typeof props.tc.result !== "string") return ""
  if (refusedCall.value) return refusalTitle(t, refusedCall.value.refusal)
  if (said.value) return said.value
  const code = exitCode(props.tc.result)
  if (code !== null) return t("chat.call.exited", { code })
  return props.tc.result
    .trim()
    .replace(/^(?:ERROR|Error): /, "")
    .split("\n", 1)[0]
})

/** Why the message this call sent has not arrived yet. */
const held = computed(() => {
  const machines = heldFor(props.tc)
  if (machines) return t("machine.sentWhileAway", { machines })
  return waitsForTeam(props.tc) ? t("machine.teamComes") : ""
})

/** The row in words: what was called with what, and how it stands. */
const heardAs = computed(() => {
  const call = `${t(props.tc.kind === "subagent" ? "chat.call.subagent" : "chat.call.tool")} ${name.value}`
  const given = signsShown(argPieces.value.map((piece) => piece.text).join("")).slice(0, SAID_ARGS)
  return [call, stateWords.value, failure.value || decision.value || held.value, given].filter(Boolean).join(", ")
})
const stateWords = computed(() => {
  if (away.value) return t("machine.awayShort")
  if (props.tc.notStarted) return t("chat.call.notStarted")
  if (ended.value) return ended.value
  const known = { running: "running", error: "error", interrupted: "stopped" }
  return t(`common.status.${known[props.tc.status] || "done"}`)
})
const statusIcon = computed(() => {
  if (away.value) return { icon: "\u25cb", class: "text-warm-500" }
  if (props.tc.status === "running") return { icon: "\u2699", class: "text-amber kohaku-pulse" }
  if (props.tc.notStarted || ended.value) return { icon: "\u25cb", class: "text-warm-500" }
  if (props.tc.status === "error") return { icon: "\u2717", class: "text-coral" }
  if (props.tc.status === "interrupted") return { icon: "\u25cb", class: "text-amber" }
  return { icon: "\u2713", class: "text-sage" }
})
</script>

<style scoped>
.tool-inline-image {
  display: block;
  align-self: flex-start;
  max-width: min(65%, 42vw);
  max-height: 35vh;
  width: auto;
  height: auto;
  object-fit: contain;
  border-radius: 0.5rem;
  border: 1px solid rgb(231 223 211 / 1);
}

@supports (max-width: 65cqw) {
  .tool-inline-image {
    max-width: min(100%, 65cqw);
    max-height: 50cqh;
  }
}

.dark .tool-inline-image {
  border-color: rgb(89 75 61 / 1);
}

/* Fade hint at bottom when content is scrollable */
.sa-result {
  mask-image: linear-gradient(to bottom, black calc(100% - 24px), transparent 100%);
  -webkit-mask-image: linear-gradient(to bottom, black calc(100% - 24px), transparent 100%);
}
.sa-result:hover {
  mask-image: none;
  -webkit-mask-image: none;
}
</style>
