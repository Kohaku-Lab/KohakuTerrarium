<template>
  <div v-if="line" class="relative">
    <button type="button" class="max-w-full border-0 p-0 bg-transparent text-left kt-text-caption text-warm-500 hover:text-warm-700 dark:hover:text-warm-300 tabular-nums" :aria-expanded="shown" data-test="lab-cost" @click="shown = !shown">{{ line }}</button>
    <AppSheet v-if="shown && touch" :title="line" test-id="lab-cost-sheet" @close="shown = false"><UsedBySession :sessions="sessions" :unread="unread" @opened="shown = false" /></AppSheet>
    <div v-else-if="shown" ref="listEl" role="group" :aria-label="line" class="kt-v2-float kt-v2-edge absolute left-0 bottom-full mb-2 z-20 w-96 max-w-full max-h-80 overflow-y-auto rounded-lg border shadow-lg" data-test="lab-cost-list"><UsedBySession :sessions="sessions" :unread="unread" @opened="shown = false" /></div>
  </div>
</template>

<script setup>
import { ref } from "vue"

import { useLayer } from "@/design/dom/useLayer"
import AppSheet from "@/design/sheet/AppSheet.vue"
import UsedBySession from "@/features/lab/cost/UsedBySession.vue"
import { useUsedSince } from "@/features/lab/cost/useUsedSince"

/** What was used since the last visit, in one quiet line; a click lists it by session. Nothing while nothing was used. */
defineProps({ touch: { type: Boolean, default: false } })

const { line, sessions, unread } = useUsedSince()
const shown = ref(false)
const listEl = ref(null)
useLayer(listEl, { close: () => (shown.value = false), list: true })
</script>
