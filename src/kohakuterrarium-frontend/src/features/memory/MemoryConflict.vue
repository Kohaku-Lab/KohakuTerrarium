<template>
  <div class="mt-1 rounded kt-v2-b border border-amber/50 bg-amber/5 px-2 py-1.5" role="alert" data-test="memory-conflict">
    <div class="kt-text-caption text-warm-700 dark:text-warm-200">{{ said }}</div>
    <div class="mt-1 max-h-32 overflow-y-auto whitespace-pre-wrap break-words kt-text-caption text-warm-600 dark:text-warm-300">{{ note.text }}</div>
    <div class="mt-1.5 flex justify-end gap-1">
      <button type="button" class="h-6 px-2 rounded kt-text-body text-warm-600 dark:text-warm-300 hover:bg-warm-200/60 dark:hover:bg-warm-800" @click="$emit('theirs')">{{ t("memory.takeTheirs") }}</button>
      <button type="button" class="h-6 px-2 rounded kt-text-body text-iolite dark:text-iolite-light hover:bg-iolite/10" @click="$emit('mine')">{{ t("memory.keepMine") }}</button>
    </div>
  </div>
</template>

<script setup>
import { computed } from "vue"

import { authorName } from "@/features/memory/author"
import { useV2T } from "@/features/session/model/v2Strings"

/** What a note says now, when it is not what the user edited: keep theirs or save one's own. */
const props = defineProps({
  note: { type: Object, required: true },
  exists: { type: Boolean, default: false },
})
defineEmits(["mine", "theirs"])

const t = useV2T()
const said = computed(() => {
  if (props.exists) return t("memory.exists")
  if (props.note.by === "user") return t("memory.conflictOwn")
  return t("memory.conflict", { who: authorName(props.note.by, t) || t("memory.by.creature") })
})
</script>
