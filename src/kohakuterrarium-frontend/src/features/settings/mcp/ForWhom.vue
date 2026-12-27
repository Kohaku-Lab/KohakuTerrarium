<template>
  <fieldset class="border-0 p-0 m-0 min-w-0" data-test="for-whom">
    <legend class="p-0 mb-1 kt-text-body text-warm-600 dark:text-warm-300">{{ t("settings.mcp.forWhom") }}</legend>
    <label v-for="to in options" :key="to" class="flex items-start gap-2 py-1 kt-text-body cursor-pointer" :class="to === chosen ? 'text-warm-800 dark:text-warm-100' : 'text-warm-600 dark:text-warm-300'">
      <input v-model="chosen" type="radio" :name="name" :value="to" class="mt-1 accent-iolite" :data-test="`for-whom-${to}`" />
      <span>{{ t(`settings.mcp.for.${to}`) }}</span>
    </label>
  </fieldset>
</template>

<script setup>
import { useId } from "vue"

import { useI18n } from "@/platform/i18n/i18n"

/** For whom a new server is: one of `options`, of `FOR_WHOM`. */
defineProps({ options: { type: Array, required: true } })
const chosen = defineModel({ type: String, required: true })
const { t } = useI18n()
const name = useId()
</script>
