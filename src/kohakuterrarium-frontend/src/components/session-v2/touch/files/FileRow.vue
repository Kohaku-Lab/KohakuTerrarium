<template>
  <button type="button" :class="ROW" :disabled="disabled" :data-test="`file-${row.name}`">
    <span class="w-6 h-6 shrink-0 rounded-md flex items-center justify-center font-mono text-[13px] font-semibold" :class="mark.tone" :title="t(`touch.files.${row.status}`)" :aria-label="t(`touch.files.${row.status}`)"><span v-if="mark.icon" :class="mark.icon" />{{ mark.letter }}</span>
    <span class="flex-1 min-w-0">
      <span class="block truncate text-[15px] leading-[21px] text-warm-800 dark:text-warm-100" :class="row.status === 'deleted' ? 'line-through' : ''">{{ row.name }}</span>
      <span class="flex min-w-0 text-[13px] leading-[18px] text-warm-600 dark:text-warm-400"
        ><span v-if="who" class="shrink-0 max-w-1/2 truncate">{{ who }}</span
        ><span v-if="who && row.folder" class="shrink-0 whitespace-pre"> · </span
        ><span class="min-w-0 truncate font-mono text-[12.5px]" dir="rtl"
          ><bdi>{{ row.folder }}</bdi></span
        ></span
      >
    </span>
    <span v-if="row.added != null" class="shrink-0 font-mono text-[13px]"
      ><span v-if="row.added" class="text-sage-shadow dark:text-sage-light">+{{ row.added }}</span> <span v-if="row.removed" class="text-coral-shadow dark:text-coral-light">−{{ row.removed }}</span></span
    >
  </button>
</template>

<script setup>
import { computed } from "vue"

import { ROW } from "@/components/session-v2/touch/files/look"
import { useI18n } from "@/utils/i18n"

/** One changed or written file: how it changed, its name and folder, who wrote it and by how many lines. */
const props = defineProps({
  row: { type: Object, required: true },
  showWho: { type: Boolean, default: true },
  disabled: { type: Boolean, default: false },
})

const SAGE = "bg-sage/18 text-sage-shadow dark:text-sage-light"
const AMBER = "bg-amber/16 text-amber-shadow dark:text-amber-light"
const CORAL = "bg-coral/18 text-coral-shadow dark:text-coral-light"
const MARKS = {
  added: { letter: "A", tone: SAGE },
  modified: { letter: "M", tone: AMBER },
  renamed: { letter: "R", tone: AMBER },
  deleted: { letter: "D", tone: CORAL },
  conflicted: { letter: "!", tone: CORAL },
  written: { icon: "i-carbon-edit", tone: "bg-warm-200/70 dark:bg-warm-800 text-warm-600 dark:text-warm-300" },
}

const { t } = useI18n()
const mark = computed(() => MARKS[props.row.status] || MARKS.modified)
const who = computed(() => (props.showWho ? props.row.who.join(", ") : ""))
</script>
