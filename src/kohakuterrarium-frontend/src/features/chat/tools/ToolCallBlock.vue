<template>
  <div class="overflow-hidden min-w-0" :data-calls="tc.id" :class="bare ? '' : tc.kind === 'subagent' ? 'rounded-lg border border-taaffeite/25 dark:border-taaffeite/30' : 'rounded-lg border border-sapphire/20 dark:border-sapphire/25'">
    <template v-if="!bare">
      <LineHead :kind="tc.kind" :expanded="expanded" :heard="heardAs" :opens="Boolean(tc.result || tc.tools_used?.length || tc.children?.length || tc.status === 'running' || hasArgs)" @press="press">
        <CallWords :tc="tc" :expanded="expanded" />
      </LineHead>
      <CallNotes :tc="tc" />
    </template>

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
      <CallArguments v-if="showsGiven" v-model:typed="typed" :rows="rows" :class="tc.kind === 'subagent' ? 'border-b border-taaffeite/15 dark:border-taaffeite/20 bg-taaffeite/4 dark:bg-taaffeite/6' : 'border-b border-sapphire/15 dark:border-sapphire/20 bg-sapphire/4 dark:bg-sapphire/6'" />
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
        <p v-if="isLost" class="m-0 px-3 py-1 kt-text-caption text-warm-500" data-test="call-lost">{{ t("chat.whole.only") }}</p>
        <WholeButton v-if="isCut" class="px-3 bg-taaffeite/8 dark:bg-taaffeite/12 w-full" @open="openWhole" />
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
            {{ ended || resultShown.text || (away ? t("machine.callAway", { machine: awayAt }) : t("chat.call.noOutput")) }}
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
      <p v-if="isLost && tc.kind !== 'subagent'" class="m-0 px-3 py-1 kt-text-caption text-warm-500 bg-sapphire/4 dark:bg-sapphire/6" data-test="call-lost">{{ t("chat.whole.only") }}</p>
      <WholeButton v-if="isCut && tc.kind !== 'subagent'" class="px-3 w-full border-t border-sapphire/15 dark:border-sapphire/20 bg-sapphire/4 dark:bg-sapphire/6" @open="openWhole" />
    </div>
  </div>
</template>

<script setup>
import { computed, inject, unref } from "vue"

import { signsShown } from "@/design/format/signs"

import { usePearlHost } from "@/features/canvas/cards/pearlHost"
import { toolRenderers } from "@/ext/kinds/chat/renderers"
import { useChatStore } from "@/features/chat/store/chat"
import { provideToldBy, useToldBy } from "@/features/chat/subagent/toldBy"
import { tabLabel } from "@/state/sessions/members/creatureKeys"

import MarkdownRenderer from "@/features/markdown/MarkdownRenderer.vue"
import { safeArtifactUrl } from "@/features/markdown/media/mediaRefs.js"
import { useMediaParts } from "@/features/markdown/media/mediaResolver.js"
import { pageOrigin } from "@/platform/hosts/pageOrigin"
import { useI18n } from "@/platform/i18n/i18n"
import { SubagentConversationPanel } from "@/features/chat/subagent/lazyPanel"
import SubagentUsage from "./SubagentUsage.vue"
import { builtinToolBody } from "./bodies/builtinToolBodies.js"
import CallArguments from "./given/CallArguments.vue"
import { placeInChat, provideCallsOf, useWholeCall } from "./useWholeCall.js"
import { useOverflows } from "@/design/dom/useOverflows"
import { beginningOf } from "@/features/chat/whole/beginning"
import { useWhole } from "@/features/chat/whole/useWhole"
import WholeButton from "@/features/chat/whole/WholeButton.vue"
import { isMediaPinned } from "./pinnedMedia.js"
import RefusedRow from "@/features/chat/message/refused/RefusedRow.vue"
import { dragToolImageOut } from "./toolImageDrag.js"
import { MediaImage } from "@/features/markdown/media/MediaPreview.js"
import GivenFile from "@/features/chat/message/given/GivenFile.vue"
import { extractTextContent } from "./callResult.js"
import { useCallState } from "./line/callState.js"
import CallNotes from "./line/CallNotes.vue"
import CallWords from "./line/CallWords.vue"
import LineHead from "./line/LineHead.vue"

/** A call: its line, and what opens under it. `bare` draws only what opens, for a head that is the line of the call. */
const props = defineProps({
  tc: { type: Object, required: true },
  expanded: { type: Boolean, default: false },
  bare: { type: Boolean, default: false },
  depth: { type: Number, default: 0 },
})

const emit = defineEmits(["toggle"])
const chat = inject("chatStore", null) || useChatStore()
// The conversation this call belongs to; the active one where no message row says.
const messageTab = inject("messageTab", null)
const toldBy = useToldBy()
provideToldBy(() => props.tc.name)
const toolRenderer = computed(() => toolRenderers.get(props.tc.name) || builtinToolBody(props.tc))
const { t } = useI18n()
const { awayAt, away, elapsed, ended, refusedChild, refusedCall, said, heardAs } = useCallState(() => props.tc)
const shownMedia = useMediaParts()
const pearlHost = usePearlHost()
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
const ownPlace = computed(() => placeInChat(chat, unref(messageTab)))
const conversationLive = computed(() => ownPlace.value.live)
const conversationSessionId = computed(() => ownPlace.value.session)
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

// ── What the call was given, and the way to all of it ──
// The most of a result that is drawn in the row, which scrolls in its box.
const RESULT = { lines: 300, chars: 20000 }
const whole = useWholeCall(() => props.tc)
const openWindow = useWhole()
provideCallsOf(() => ({ ...ownPlace.value, job: props.tc.jobId, calls: props.tc.children }))
const typed = ref(false)
const hasArgs = computed(() => Object.keys(props.tc.args || {}).length > 0)
const rows = computed(() => whole.rows(typed.value))
/** A body of its own shows what the call was about in its own way. */
const hasBody = computed(() => props.tc.kind !== "subagent" && !refusedCall.value && Boolean(toolRenderer.value))
const showsGiven = computed(() => rows.value.length > 0 && !hasBody.value)
const resultShown = computed(() => beginningOf(whole.came.value ? whole.text.value : extractTextContent(props.tc.result), RESULT))
const overflows = useOverflows(resultEl)
/** What is cut and kept nowhere. */
const isLost = computed(() => whole.lost.value && props.tc.status !== "running")
const isCut = computed(() => {
  if (whole.lost.value) return false
  return whole.lacks.value || (hasBody.value && rows.value.length > 0) || overflows.value || resultShown.value.cut || Boolean(whole.cut.value) || rows.value.some((row) => beginningOf(row.text).cut)
})
const openWhole = () => openWindow(whole.windowProps())

// The line of a call inside a sub-agent is the beginning of it; the rest comes when it is opened.
watch(
  () => props.expanded && props.tc.kind !== "subagent" && Boolean(props.tc.args?.info) && props.tc.status,
  (asks) => asks && whole.lacks.value && whole.load().catch(() => {}),
  { immediate: true },
)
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
