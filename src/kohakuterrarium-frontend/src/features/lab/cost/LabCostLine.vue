<template>
  <div v-if="line" ref="el" class="relative" @keydown.esc="shown = false">
    <button type="button" class="max-w-full border-0 p-0 bg-transparent text-left kt-text-caption text-warm-500 hover:text-warm-700 dark:hover:text-warm-300 tabular-nums" :aria-expanded="shown" data-test="lab-cost" @click="shown = !shown">{{ line }}</button>
    <AppSheet v-if="shown && touch" :title="line" test-id="lab-cost-sheet" @close="shown = false"><UsedBySession :sessions="sessions" :unread="unread" @opened="shown = false" /></AppSheet>
    <div v-else-if="shown" class="kt-v2-float kt-v2-edge absolute left-0 bottom-full mb-2 z-20 w-96 max-w-full max-h-80 overflow-y-auto rounded-lg border shadow-lg" data-test="lab-cost-list"><UsedBySession :sessions="sessions" :unread="unread" @opened="shown = false" /></div>
  </div>
</template>

<script setup>
import { onBeforeUnmount, ref, watch } from "vue"

import AppSheet from "@/design/sheet/AppSheet.vue"
import UsedBySession from "@/features/lab/cost/UsedBySession.vue"
import { useUsedSince } from "@/features/lab/cost/useUsedSince"

/** What was used since the last visit, in one quiet line; a click lists it by session. Nothing while nothing was used. */
defineProps({ touch: { type: Boolean, default: false } })

const { line, sessions, unread } = useUsedSince()
const shown = ref(false)
const el = ref(null)
const outside = (event) => el.value?.contains(event.target) || (shown.value = false)

watch(shown, (open) => document[open ? "addEventListener" : "removeEventListener"]("pointerdown", outside))
onBeforeUnmount(() => document.removeEventListener("pointerdown", outside))
</script>
