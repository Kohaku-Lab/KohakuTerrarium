<template>
  <div v-if="says.length" class="flex flex-wrap items-center gap-x-3 gap-y-1.5 text-[13px] leading-snug text-warm-600 dark:text-warm-300" data-test="package-note">
    <span class="i-carbon-box text-warm-500 shrink-0" />
    <p class="m-0 flex-1 min-w-48">{{ says.join(" ").replaceAll("。 ", "。") }}</p>
    <slot />
  </div>
</template>

<script setup>
import { computed } from "vue"

import { useStudioWorkspaceStore } from "@/features/studio/store/workspace"
import { useI18n } from "@/platform/i18n/i18n"

/** What a change means while the open workspace is an installed package; the slot has what to do instead. */
const { t } = useI18n()
const ws = useStudioWorkspaceStore()

const says = computed(() => {
  const pkg = ws.summary?.package
  if (!pkg) return []
  const more = []
  if (pkg.shared) more.push(t("studioApp.package.shared"))
  if (!pkg.writable) more.push(t("studioApp.package.readOnly"))
  else if (pkg.on_update) more.push(t(`studioApp.package.${pkg.on_update}`))
  // A linked folder of the user alone: nothing to say.
  return more.length ? [t("studioApp.package.of", { name: pkg.name }), ...more] : []
})
</script>
