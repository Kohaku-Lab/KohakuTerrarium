<template>
  <details data-test="studio-make" @toggle="onToggle">
    <FoldSummary class="kt-text-body">{{ t("raise.start.byItself") }}</FoldSummary>
    <div class="mt-3 kt-v2-card divide-y divide-[var(--v2-line)] overflow-hidden">
      <button v-for="k in MODULE_KINDS" :key="k.kind" type="button" :class="ROW" :data-test="`studio-make-${k.kind}`" @click="goStudio({ view: 'new', kind: k.kind })">
        <span :class="[k.icon, k.accent]" class="shrink-0" />
        <span class="min-w-0">
          <span class="block kt-text-body font-medium text-warm-800 dark:text-warm-100">{{ t(`studioApp.kind.${k.kind}.title`) }}</span>
          <span class="block kt-text-caption text-warm-500">{{ t(`studioApp.kind.${k.kind}.what`) }}</span>
        </span>
      </button>
      <button v-for="s in starters" :key="s.id" type="button" :class="ROW" :data-test="`studio-starter-${s.id}`" @click="goStudio({ view: 'new', kind: 'creatures', starter: s.id })">
        <span :class="CREATURE_ICON" class="shrink-0 text-iolite dark:text-iolite-light" />
        <span class="min-w-0">
          <span class="block kt-text-body font-medium text-warm-800 dark:text-warm-100">{{ starterText("creatures", s.id, "label", s.label) }}</span>
          <span class="block kt-text-caption text-warm-500">{{ starterText("creatures", s.id, "summary", s.summary) }}</span>
        </span>
      </button>
    </div>
  </details>
</template>

<script setup>
import { ref } from "vue"

import FoldSummary from "@/design/text/FoldSummary.vue"
import { starterAPI } from "@/features/studio/api/api"
import { CREATURE_ICON, MODULE_KINDS } from "@/features/studio/app/studioKinds"
import { goStudio } from "@/features/studio/app/useStudioRoute"
import { useI18n } from "@/platform/i18n/i18n"

/** A part by itself, or a creature from a form instead of a sentence. */
const ROW = "w-full px-4 py-3 flex items-center gap-3 text-left hover:bg-iolite/5"

const { t, starterText } = useI18n()
const starters = ref([])

async function onToggle(event) {
  if (!event.target.open || starters.value.length) return
  try {
    const all = await starterAPI.list("creatures")
    // The empty one stands beside the sentence.
    starters.value = all.filter((one) => one.id !== "blank")
  } catch {
    starters.value = []
  }
}
</script>
