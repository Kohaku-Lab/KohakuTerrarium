<template>
  <footer class="kt-tap kt-v2 kt-v2-chrome kt-v2-line shrink-0 px-4 py-2.5" :class="{ 'border-t': line }" data-test="viewer-resume-bar">
    <p v-if="resuming && resumeNote(t, name)" class="m-0 mb-2 text-center kt-text-caption leading-[1.125rem] text-warm-600 dark:text-warm-400" role="status" data-test="viewer-resume-note">{{ resumeNote(t, name) }}</p>
    <button type="button" class="w-full min-h-12 px-4 rounded-xl border-0 bg-iolite text-white active:bg-iolite-shadow flex items-center justify-center gap-2 kt-text-emphasis font-semibold" :class="meta ? '' : 'opacity-60'" :disabled="!meta || !!resuming" data-test="viewer-resume" @click="resume(row)"><span :class="resuming ? 'i-carbon-circle-dash animate-spin' : live ? 'i-carbon-chat' : 'i-carbon-play'" />{{ resuming ? resumeLabel(t, name) : t(live ? "common.open" : "common.resume") }}</button>
  </footer>
</template>

<script setup>
import { computed } from "vue"

import { liveOf, originNode } from "@/features/history/list/historyRows"
import { useResumeSession } from "@/features/history/list/useResumeSession"
import { useConversationsStore } from "@/features/shell/store/conversations"
import { resumeLabel, resumeNote } from "@/platform/api/resumeProgress"
import { useI18n } from "@/platform/i18n/i18n"

/** Below a saved session that is being read: go on with it, or open it when it runs. `meta` says where it last ran, `parts` where those of its team did; until `meta` is there nothing can be resumed. `line` parts it from what lies above. */
const props = defineProps({ name: { type: String, required: true }, label: { type: String, default: "" }, meta: { type: Object, default: null }, parts: { type: Array, default: () => [] }, line: { type: Boolean, default: true } })

const { t } = useI18n()
const conversations = useConversationsStore()
const { resuming, resume } = useResumeSession()
const live = computed(() => liveOf({ name: props.name, parts: props.parts }, conversations.liveBySavedName))
const row = computed(() => ({ key: props.name, label: props.label || props.name, node: originNode(props.meta), parts: props.parts, live: live.value }))
</script>
