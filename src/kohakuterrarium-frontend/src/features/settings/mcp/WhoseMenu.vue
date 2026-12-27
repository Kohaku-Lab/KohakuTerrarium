<template>
  <span v-if="source !== CONFIG && !options.includes(source)" class="kt-text-caption text-warm-500" data-test="server-whose">{{ t(`settings.mcp.whose.${source}`) }}</span>
  <button v-else-if="source === CONFIG" type="button" class="kt-tap-around kt-text-caption text-left text-warm-500 hover:text-iolite dark:hover:text-iolite-light" :disabled="!studio" data-test="server-whose" @click="$emit('studio')">{{ t("settings.mcp.whose.config") }}<span v-if="studio" class="i-carbon-arrow-up-right ml-0.5 align-middle" aria-hidden="true" /></button>
  <el-dropdown v-else trigger="click" :disabled="busy" @command="(to) => to !== source && $emit('move', to)">
    <button type="button" class="kt-tap-around kt-text-caption text-left text-warm-500 hover:text-iolite dark:hover:text-iolite-light" :disabled="busy" :aria-label="t('settings.mcp.forWhomOf', { name })" data-test="server-whose">{{ t(`settings.mcp.whose.${source}`) }}<span class="i-carbon-chevron-down ml-0.5 align-middle" aria-hidden="true" /></button>
    <template #dropdown>
      <el-dropdown-menu>
        <el-dropdown-item v-for="to in options" :key="to" :command="to" :data-test="`server-for-${to}`">
          <span class="w-4 mr-1 shrink-0" :class="to === source ? 'i-carbon-checkmark text-iolite dark:text-iolite-light' : ''" aria-hidden="true" />
          <span :class="to === source && 'text-iolite dark:text-iolite-light'">{{ t(`settings.mcp.for.${to}`) }}</span>
        </el-dropdown-item>
      </el-dropdown-menu>
    </template>
  </el-dropdown>
</template>

<script setup>
import { CONFIG } from "./whose"

import { useI18n } from "@/platform/i18n/i18n"

/** Whence a server of a creature is, which is also where that is changed. */
defineProps({
  name: { type: String, required: true },
  source: { type: String, required: true },
  /** For whom it may be, of `FOR_WHOM`. */
  options: { type: Array, required: true },
  /** Whether Studio can open the config of the creature. */
  studio: { type: Boolean, default: false },
  busy: { type: Boolean, default: false },
})
defineEmits(["move", "studio"])
const { t } = useI18n()
</script>
