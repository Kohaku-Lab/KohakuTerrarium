<template>
  <dl class="call-given m-0 px-3 py-2 min-w-0 kt-text-caption" data-test="call-arguments">
    <template v-for="row in shown" :key="row.name">
      <dt v-if="row.name" class="min-w-0 font-mono text-warm-500 [overflow-wrap:anywhere]">{{ signsShown(row.name) }}</dt>
      <dd class="m-0 min-w-0 whitespace-pre-wrap [overflow-wrap:anywhere] text-warm-700 dark:text-warm-200" :class="[row.words ? '' : 'font-mono', row.name ? '' : 'col-span-2']">{{ signsShown(row.text) || '""' }}<button v-if="row.hides" type="button" class="call-eye kt-tap-around" :class="typed ? 'i-carbon-view-off' : 'i-carbon-view'" :aria-pressed="typed" :title="t(typed ? 'chat.whole.hide' : 'chat.whole.typed')" :aria-label="t(typed ? 'chat.whole.hide' : 'chat.whole.typed')" data-test="call-typed" @click.stop="$emit('update:typed', !typed)" /></dd>
    </template>
  </dl>
</template>

<script setup>
import { computed } from "vue"

import { signsShown } from "@/design/format/signs"
import { beginningOf } from "@/features/chat/whole/beginning"
import { useSharedT } from "@/platform/i18n/sharedT"

/** The arguments of a call (`argumentRows.js`) by name, each with its beginning. */
const props = defineProps({ rows: { type: Array, required: true }, typed: { type: Boolean, default: false } })
defineEmits(["update:typed"])

const t = useSharedT()
const shown = computed(() => props.rows.map((row) => ({ ...row, text: beginningOf(row.text).text })))
</script>

<style scoped>
.call-given {
  display: grid;
  grid-template-columns: fit-content(35%) minmax(0, 1fr);
  column-gap: 0.75rem;
  row-gap: 0.25rem;
  line-height: 1.5;
}
.call-eye {
  margin-inline-start: 0.5rem;
  vertical-align: -0.125em;
  color: var(--kg-ink-iolite);
  cursor: pointer;
}
</style>
