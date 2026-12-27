<template>
  <input v-if="rows.length > MANY" v-model="query" type="search" :class="INPUT" :placeholder="t('touch.model.search')" :aria-label="t('touch.model.search')" autocapitalize="off" autocomplete="off" spellcheck="false" data-test="setup-pick-search" />
  <div class="kt-v2-card divide-y divide-[var(--v2-line)] max-h-72 overflow-y-auto">
    <button v-for="row in shown" :key="row.id || row" type="button" class="w-full min-h-11 px-4 py-2 border-none bg-transparent text-left kt-text-body text-warm-800 dark:text-warm-100 hover:bg-warm-200/60 dark:hover:bg-warm-800/60 [overflow-wrap:anywhere]" :data-test="`setup-pick-${row.id || row}`" @click="$emit('pick', row.id || row)">{{ row.name || row }}</button>
  </div>
</template>

<script setup>
import { computed, ref } from "vue"

import { INPUT } from "@/features/accounts/hosts/fields/styles"
import { useI18n } from "@/platform/i18n/i18n"

/** Names to pick one of: texts, or `{id, name}`. Many can be searched. */
const props = defineProps({ rows: { type: Array, required: true } })
defineEmits(["pick"])

const MANY = 15
const { t } = useI18n()
const query = ref("")
const shown = computed(() => {
  const asked = query.value.trim().toLowerCase()
  return props.rows.filter((row) => (row.name || row).toLowerCase().includes(asked))
})
</script>
