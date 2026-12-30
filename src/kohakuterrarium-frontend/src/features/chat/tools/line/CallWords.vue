<template>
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
  <span v-if="failure && !expanded" class="kt-text-caption text-warm-500 shrink-0 max-w-[45%] truncate" :title="failure" aria-hidden="true" data-testid="tool-failure">{{ failure }}</span>
  <span v-else-if="decision" class="kt-text-caption text-warm-500 shrink-0 max-w-[45%] truncate" :title="decision" aria-hidden="true" data-testid="tool-decision">{{ decision }}</span>
  <span v-if="tc.notStarted" class="kt-text-caption text-warm-500 shrink-0" data-testid="tool-not-started">{{ t("chat.call.notStarted") }}</span>
  <span v-if="away" class="kt-text-micro text-warm-500 shrink-0">{{ t("machine.awayShort") }}</span>
  <span v-else-if="elapsed" class="kt-text-micro text-warm-400 font-mono shrink-0">{{ elapsed }}</span>
  <span v-if="showScreen || canPromote" class="contents [@media(pointer:coarse)]:flex [@media(pointer:coarse)]:items-center [@media(pointer:coarse)]:gap-7 [@media(pointer:coarse)]:mx-3">
    <button v-if="showScreen" type="button" class="i-carbon-screen kt-text-body shrink-0 text-iolite hover:opacity-70" :title="t('chat.call.screen')" :aria-label="t('chat.call.screen')" data-testid="tool-screen" @click.stop="showIt" />
    <button v-if="canPromote" type="button" class="i-carbon-send-to-back kt-text-body shrink-0 text-iolite hover:opacity-70" :title="t('chat.call.promote')" :aria-label="t('chat.call.promoteLabel')" data-testid="tool-promote" @click.stop="chat.promoteTask(tc.jobId || tc.id)" />
  </span>
</template>

<script setup>
import { computed, inject, unref } from "vue"

import { signsShown } from "@/design/format/signs"
import { useChatStore } from "@/features/chat/store/chat"
import { placeOf, useScreenLink, worksAtScreen } from "@/features/chat/tools/screen/screenLink.js"
import { useFileLinks } from "@/features/markdown/fileLinks.js"
import { useModelNames } from "@/features/models/inventory/useModelNames"
import { holdsTurn } from "@/features/questions/open"
import { useI18n } from "@/platform/i18n/i18n"

import { useCallState } from "./callState.js"

/** What stands in the line of a call: its state, its name, what it was given, and what can be done while it runs. `expanded`: the opened part says why it failed. */
const props = defineProps({
  tc: { type: Object, required: true },
  expanded: { type: Boolean, default: false },
})

const chat = inject("chatStore", null) || useChatStore()
const messageTab = inject("messageTab", null)
const { t } = useI18n()
const nameOfModel = useModelNames()
const openFile = useFileLinks()
const { name, argPieces, decision, away, running, elapsed, failure, statusIcon } = useCallState(() => props.tc)

const screenLink = useScreenLink()
const showScreen = computed(() => worksAtScreen(props.tc) && Boolean(screenLink?.pathOf(placeOf(props.tc))))
const showIt = () => screenLink.open(placeOf(props.tc))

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
</script>
