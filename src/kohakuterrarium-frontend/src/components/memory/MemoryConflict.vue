<template>
  <div class="mt-1 rounded kt-v2-b border border-amber/50 bg-amber/5 px-2 py-1.5" role="alert" data-test="memory-conflict">
    <div class="text-[11px] text-warm-700 dark:text-warm-200">{{ exists ? t("memory.exists") : t("memory.conflict", { who: authorName(note.by, t) || t("memory.by.creature") }) }}</div>
    <div class="mt-1 max-h-32 overflow-y-auto whitespace-pre-wrap break-words text-[11px] text-warm-600 dark:text-warm-300">{{ note.text }}</div>
    <div class="mt-1.5 flex justify-end gap-1">
      <button type="button" class="h-6 px-2 rounded text-[11px] text-warm-600 dark:text-warm-300 hover:bg-warm-100 dark:hover:bg-warm-800" @click="$emit('theirs')">{{ t("memory.takeTheirs") }}</button>
      <button type="button" class="h-6 px-2 rounded text-[11px] text-iolite dark:text-iolite-light hover:bg-iolite/10" @click="$emit('mine')">{{ t("memory.keepMine") }}</button>
    </div>
  </div>
</template>

<script setup>
import { authorName } from "@/components/memory/author"
import { useV2T } from "@/components/session-v2/model/v2Strings"

/** What a note says now, when it is not what the user edited: keep theirs or save one's own. */
defineProps({
  note: { type: Object, required: true },
  exists: { type: Boolean, default: false },
})
defineEmits(["mine", "theirs"])

const t = useV2T()
</script>
