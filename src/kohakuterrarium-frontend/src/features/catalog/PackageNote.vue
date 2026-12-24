<template>
  <div v-if="pkg" class="flex flex-wrap items-center gap-x-3 gap-y-1.5 kt-text-caption leading-snug text-warm-600 dark:text-warm-300" data-test="package-note">
    <span class="i-carbon-box text-warm-500 shrink-0" />
    <p class="m-0 flex-1 min-w-48">{{ says.join(" ").replaceAll("。 ", "。") }}</p>
    <slot />
  </div>
</template>

<script setup>
import { computed } from "vue"

import { useI18n } from "@/platform/i18n/i18n"
import "@/platform/i18n/studioTexts"

/** What a change of an installed package means; the slot has what to do instead. */
const props = defineProps({
  // `{name, on_update, shared, writable}` of the server; null outside packages.
  pkg: { type: Object, default: null },
  // Whether a copy of the open file works without the rest of the package.
  copyLoads: { type: Boolean, default: true },
})

const { t } = useI18n()

const says = computed(() => {
  const { name, shared, writable, on_update: after } = props.pkg
  const lines = [t("studioApp.package.of", { name })]
  if (shared) lines.push(t("studioApp.package.shared"))
  if (!writable) lines.push(t("studioApp.package.readOnly"))
  else if (after) lines.push(t(`studioApp.package.${after}`))
  if (!props.copyLoads) lines.push(t("studioApp.package.notAlone"))
  return lines
})
</script>
