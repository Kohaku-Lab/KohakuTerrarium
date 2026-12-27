<template>
  <div class="min-w-0" data-test="file-preview-body">
    <div v-if="preview" class="border-b border-sapphire/15 dark:border-sapphire/20">
      <div class="flex items-center gap-2 px-3 py-1 kt-text-micro text-warm-500 font-mono">
        <span class="i-carbon-document kt-text-caption" />
        <button v-if="openFile" type="button" dir="rtl" class="truncate hover:text-iolite dark:hover:text-iolite-light hover:underline" :title="signsShown(preview.file_path)" data-test="file-preview-open" @click.stop="openFile({ path: preview.file_path, line: null, endLine: null })">
          <bdi dir="ltr">{{ signsShown(preview.file_path) }}</bdi>
        </button>
        <span v-else class="truncate" dir="rtl" :title="signsShown(preview.file_path)"
          ><bdi dir="ltr">{{ signsShown(preview.file_path) }}</bdi></span
        >
      </div>
      <div v-if="preview.content == null" class="px-3 pb-2 kt-text-caption text-warm-400" data-test="file-preview-too-large">{{ t("chat.call.fileTooLarge") }}</div>
      <div v-else class="px-2 pb-2 max-h-80 overflow-auto kt-text-caption" data-test="file-preview-content"><MarkdownRenderer :content="fenced" /></div>
    </div>
    <div class="kt-text-caption font-mono px-3 py-2 text-warm-500 whitespace-pre-wrap max-h-64 overflow-y-auto bg-sapphire/4 dark:bg-sapphire/6 break-all" data-test="file-preview-output">{{ output }}</div>
  </div>
</template>

<script setup>
import { signsShown } from "@/design/format/signs"
import { computed } from "vue"

import { useFileLinks } from "@/features/markdown/fileLinks.js"
import MarkdownRenderer from "@/features/markdown/MarkdownRenderer.vue"
import { useSharedT } from "@/platform/i18n/sharedT"

/** Built-in body for write / edit / multi_edit: the new file content, then the tool's own output. */
const props = defineProps({ call: { type: Object, required: true } })
const openFile = useFileLinks()
const t = useSharedT()

const preview = computed(() => {
  const p = props.call.resultMeta?.canvas_preview
  return p && p.kind !== "image" && p.file_path ? p : null
})
const fenced = computed(() => {
  const body = String(preview.value?.content ?? "")
  const fence = body.includes("```") ? "~~~~" : "```"
  return `${fence}${preview.value?.lang || ""}\n${body}\n${fence}`
})
const output = computed(() => {
  const parts = Array.isArray(props.call.resultParts) ? props.call.resultParts : []
  const text = parts
    .filter((part) => part?.type === "text")
    .map((part) => part.text || "")
    .join("\n")
  return text || props.call.result || t("chat.call.noOutput")
})
</script>
