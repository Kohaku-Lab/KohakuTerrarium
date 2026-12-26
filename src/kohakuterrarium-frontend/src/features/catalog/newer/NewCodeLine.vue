<template>
  <div v-if="old" class="kt-v2-card !rounded-lg shrink-0 pl-3 pr-1.5 py-1.5 flex flex-wrap items-center gap-x-2 kt-text-body text-warm-700 dark:text-warm-200" role="status" data-test="new-code">
    <div class="flex-1 min-w-0 max-sm:basis-full max-sm:py-1 [overflow-wrap:anywhere]">
      <div v-if="old.packages.length">{{ t(`node.newCode.${kind}`, { packages, losses }) }}</div>
      <div v-if="losses" class="kt-text-caption text-warm-500">{{ old.by_hand ? t("settings.node.restartEnds", { losses }) : t("node.newCode.nowEnds") }}</div>
      <div v-if="programs" class="kt-text-caption text-warm-500" data-test="new-code-program">{{ t("node.newCode.program", { name: programs }) }}</div>
      <div v-if="old.at_next_start.length" data-test="new-code-later">{{ t("node.newCode.later", { packages: listText(old.at_next_start, locale) }) }}</div>
    </div>
    <button v-if="(losses || old.by_hand) && old.packages.length && (node.isSeparate || auth.mayChangeHost)" type="button" class="min-h-11 sm:min-h-7 px-3 rounded-md border-none font-medium bg-iolite text-white hover:bg-iolite-shadow disabled:opacity-60" :disabled="node.asking" data-test="new-code-now" @click="now">{{ t("node.newCode.now") }}</button>
  </div>
</template>

<script setup>
import { computed } from "vue"
import { ElMessage } from "element-plus"

import { useAuthStore } from "@/platform/hosts/auth"
import { apiErrorDetail } from "@/platform/api/apiErrors"
import { listText } from "@/platform/i18n/listText"
import { useI18n } from "@/platform/i18n/i18n"
import { lossText } from "@/state/machines/lossText"
import { useNodeProcessStore } from "@/state/machines/nodeProcess"

/** Which updated packages the creatures do not use yet, and what that waits for. */
const { t, locale } = useI18n()
const auth = useAuthStore()
const node = useNodeProcessStore()
const old = computed(() => node.oldCode)
const packages = computed(() => listText(old.value.packages, locale.value))
const kind = computed(() => (old.value.by_hand ? "byHand" : losses.value ? "waits" : "soon"))
// MCP servers: they end with their creature, not by themselves.
const programs = computed(() => {
  const names = old.value.losses.filter(({ kind }) => kind === "mcp").map(({ name }) => name)
  return names.length ? listText([...new Set(names)], locale.value) : ""
})
const losses = computed(() => lossText(t, old.value.losses, locale.value))

async function now() {
  try {
    await node.restart()
    ElMessage.success(t("settings.node.restarted"))
  } catch (err) {
    ElMessage.error(apiErrorDetail(err))
  }
}
</script>
