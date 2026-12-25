<template>
  <div role="group" :aria-label="partName(holder, t)" :data-held="holder.name">
    <button type="button" class="w-full flex items-center gap-3 py-3 text-left" :class="narrow ? 'px-3' : 'px-4'" :aria-expanded="open" @click="open = !open">
      <span class="flex-1 min-w-0">
        <span class="kt-text-body text-warm-500">{{ partName(holder, t) }}</span>
        <span class="ml-2 kt-text-caption text-warm-500">{{ t("settings.modules.held", { n: entry.modules.length }) }}</span>
      </span>
      <span class="w-4 shrink-0 text-warm-500" :class="open ? 'i-carbon-chevron-up' : 'i-carbon-chevron-down'" aria-hidden="true" />
    </button>
    <PluginStanding :module="holder" :home="home" :narrow="narrow" holds />
  </div>
</template>

<script setup>
import { computed } from "vue"

import PluginStanding from "./PluginStanding.vue"
import { holderOf, partName } from "./moduleEntries"

import { useI18n } from "@/platform/i18n/i18n"

/** The head of the tools that a plugin keeps from the creature now: why, the way to the switch, and a fold for the tools. */
const props = defineProps({
  /** One of `moduleEntries()` that is `held`. */
  entry: { type: Object, required: true },
  modules: { type: Array, required: true },
  home: { type: String, required: true },
  /** A list with little room. */
  narrow: Boolean,
})
const open = defineModel("open", { type: Boolean, default: false })

const { t } = useI18n()
const holder = computed(() => holderOf(props.entry.modules[0], props.modules))
</script>
