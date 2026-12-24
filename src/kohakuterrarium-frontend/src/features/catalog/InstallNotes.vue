<template>
  <ul v-if="notes.length" class="m-0 p-0 list-none flex flex-col gap-1.5 kt-text-caption text-amber-shadow dark:text-amber-light" data-test="install-notes">
    <li v-for="note in notes" :key="note.text" class="flex items-start gap-2">
      <span class="i-carbon-information kt-text-body shrink-0 mt-0.5" />
      <span class="min-w-0 whitespace-pre-line [overflow-wrap:anywhere]">{{ inPageLanguage(note, "text") }}</span>
    </li>
  </ul>
</template>

<script setup>
import { inPageLanguage } from "@/platform/api/said"

/** What there is to tell about a package that was just installed: `{ text, said }` each. */
defineProps({ notes: { type: Array, default: () => [] } })
</script>
