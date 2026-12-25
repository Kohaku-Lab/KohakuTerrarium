<template>
  <div v-if="lines.length" class="px-4 pb-3 -mt-1 flex flex-col gap-1.5 kt-text-caption text-warm-600 dark:text-warm-300" data-test="gaps">
    <GapLines v-if="first.length" :lines="first" />
    <details v-if="more.length" data-test="gaps-more">
      <FoldSummary>{{ t(`${WORDS}.${first.length ? "more.label" : "label"}`) }}</FoldSummary>
      <GapLines :lines="more" class="mt-1.5 pl-4" />
    </details>
  </div>
</template>

<script setup>
import { computed } from "vue"

import GapLines from "./GapLines.vue"

import FoldSummary from "@/design/FoldSummary.vue"
import { pricePlace } from "@/features/settings/models/ownPrice"
import { openSettingsSection } from "@/state/settings/settingsNav"
import { useAuthStore } from "@/platform/hosts/auth"
import { useI18n } from "@/platform/i18n/i18n"

/**
 * What a guard that is on cannot hold back: the `first` of it openly, the rest in a fold.
 * One without words here is left out.
 */
const props = defineProps({
  name: { type: String, required: true },
  gaps: { type: Array, required: true },
})

const { t } = useI18n()
const WORDS = `settings.moduleInfo.plugin.${props.name}.gap`

const auth = useAuthStore()

/** What the user can do about it, for whoever may change this KT. */
function wayOf(what, [model]) {
  if (what !== "cost_price" || !model || !auth.mayChangeHost) return null
  const go = () => openSettingsSection("models", { anchor: pricePlace(model) })
  return { label: t("settings.models.ownPrice.give"), go }
}

const lines = computed(() =>
  props.gaps
    .map(({ what, names = [], first = false }) => ({
      what,
      first,
      label: t(`${WORDS}.${what}.label`),
      doc: t(`${WORDS}.${what}.doc`),
      names: names.join(", "),
      way: wayOf(what, names),
    }))
    .filter(({ what, label }) => label !== `${WORDS}.${what}.label`),
)
const first = computed(() => lines.value.filter((line) => line.first))
const more = computed(() => lines.value.filter((line) => !line.first))
</script>
