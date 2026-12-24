<template>
  <label class="kt-v2-card min-h-11 px-3 py-1.5 flex items-center gap-2.5 cursor-pointer">
    <span class="i-carbon-power shrink-0 text-warm-500" />
    <span class="flex-1 min-w-0">
      <span class="block kt-text-body text-warm-800 dark:text-warm-100">{{ t("gems.stay.withComputer") }}</span>
      <span class="block" :class="HINT">{{ hint }}</span>
    </span>
    <el-switch v-model="wanted" data-test="gem-with-computer" />
  </label>
</template>

<script setup>
import { HINT } from "@/features/gems/setup/words"
import { useI18n } from "@/platform/i18n/i18n"

/** The offer of a new Gem to have KT start with the computer. */
defineProps({ hint: { type: String, required: true } })
const wanted = defineModel({ type: Boolean, default: false })
const { t } = useI18n()
</script>
