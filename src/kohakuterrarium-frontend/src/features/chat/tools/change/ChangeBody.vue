<template>
  <div class="min-w-0" data-test="change-body">
    <div class="flex items-center gap-2 pl-3 pr-1.5 min-h-8 kt-text-caption text-warm-500">
      <span class="i-carbon-document shrink-0" aria-hidden="true" />
      <button v-if="openFile" type="button" class="min-w-0 truncate [@media(pointer:coarse)]:py-3 font-mono hover:text-iolite dark:hover:text-iolite-light hover:underline" :title="signsShown(change.path)" data-test="change-open" @click.stop="openFile({ path: change.path, line: firstLine, endLine: null })">{{ signsShown(shownPath) }}</button>
      <span v-else class="min-w-0 truncate font-mono" :title="signsShown(change.path)">{{ signsShown(shownPath) }}</span>
      <ChangeCounts :counts="changeCounts(change, host?.isUndone)" />
      <span class="flex-1" />
      <UndoButton :host="host" :items="[item]" :label="hunks.length > 1 ? t('change.undoAll') : ''" @problem="problem = $event" />
    </div>
    <p v-if="problem" class="kt-change-note" role="status" data-test="change-problem">{{ problem }}</p>
    <p v-if="change.lost" class="px-3 pb-2 kt-text-caption text-warm-500" data-test="change-lost">{{ t(`change.lost.${change.lost}`) }}</p>
    <div v-if="hunks.length" class="kt-v2-line max-h-80 overflow-auto border-t kt-text-caption">
      <UnifiedDiff :hunks="hunks">
        <template v-if="hunks.length > 1" #actions="{ index }"><UndoButton :host="host" :items="[{ ...item, only: [index] }]" @problem="problem = $event" /></template>
      </UnifiedDiff>
    </div>
    <div v-else-if="made != null" class="px-2 pb-2 max-h-80 overflow-auto kt-text-caption" data-test="change-made"><MarkdownRenderer :content="made" /></div>
    <div v-if="output" class="kt-text-caption font-mono px-3 py-2 text-warm-500 whitespace-pre-wrap max-h-64 overflow-y-auto bg-sapphire/4 dark:bg-sapphire/6 break-all" data-test="change-output">{{ output }}</div>
  </div>
</template>

<script setup>
import { signsShown } from "@/design/format/signs"
import { computed, ref } from "vue"

import UnifiedDiff from "@/design/diff/UnifiedDiff.vue"
import { useFileLinks } from "@/features/markdown/fileLinks"
import MarkdownRenderer from "@/features/markdown/MarkdownRenderer.vue"
import ChangeCounts from "@/features/chat/tools/change/ChangeCounts.vue"
import UndoButton from "@/features/chat/tools/change/UndoButton.vue"
import { useChangeHost } from "@/features/chat/tools/change/changeHost"
import { changeCounts, changeHunks, madeText } from "@/features/chat/tools/change/changeHunks"
import { languageOf } from "@/features/files/languageOf"
import { useI18n } from "@/platform/i18n/i18n"

/** Body of a call that changed a file: the lines before and after, each place with its undo, then what the tool said. */
const props = defineProps({ call: { type: Object, required: true } })

const { t } = useI18n()
const openFile = useFileLinks()
const host = useChangeHost()
const problem = ref("")

const change = computed(() => props.call.resultMeta.change)
const item = computed(() => ({ change: change.value, call: props.call }))
const hunks = computed(() => changeHunks(change.value))
const shownPath = computed(() => host?.shortPath(change.value.path) || change.value.path)
const firstLine = computed(() => change.value.hunks?.[0]?.at || null)
const made = computed(() => {
  const text = change.value.made ? madeText(props.call) : null
  if (text == null) return null
  const fence = text.includes("```") ? "~~~~" : "```"
  return `${fence}${languageOf(change.value.path)}\n${text}\n${fence}`
})
// The difference that some tools add to their answer stands above already.
const output = computed(() => String(props.call.result || "").split(/\n+--- /)[0])
</script>

<style scoped>
.kt-change-note {
  margin: 0;
  padding: 0.25rem 0.75rem 0.5rem;
  color: var(--kg-ink-amber);
  font-size: var(--kt-fs-caption);
  line-height: 1.125rem;
}
</style>
