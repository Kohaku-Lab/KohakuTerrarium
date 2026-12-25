<template>
  <!-- The parts every kt.ui chart has: title, unit, legend, the drawing and its table of values. -->
  <figure class="ktui-chart" data-test="ktui-chart" :data-kind="kind">
    <figcaption class="ktui-chart-head">
      <div class="ktui-chart-names">
        <span v-if="title" class="ktui-section-title">{{ title }}</span>
        <span v-if="note && !empty" class="ktui-chart-note">{{ note }}</span>
      </div>
      <button v-if="!empty" type="button" class="ktui-chart-switch" :aria-pressed="asTable" :title="t('chat.chart.table')" :aria-label="t('chat.chart.table')" data-test="ktui-chart-switch" @click="asTable = !asTable"><span :class="asTable ? 'i-carbon-chart-bar' : 'i-carbon-table'" /></button>
    </figcaption>
    <div v-if="empty" class="ktui-chart-empty" data-test="ktui-chart-empty">{{ t("chat.chart.empty") }}</div>
    <div v-else-if="asTable" class="ktui-chart-table" tabindex="0">
      <table class="ktui-table">
        <thead>
          <tr>
            <th v-for="(name, i) in table.head" :key="i" scope="col" :class="{ 'ktui-chart-number': i }">{{ name }}</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="(row, r) in table.rows" :key="r">
            <td v-for="(cell, i) in row" :key="i" :class="{ 'ktui-chart-number': i }">{{ cell }}</td>
          </tr>
        </tbody>
      </table>
    </div>
    <template v-else>
      <div v-if="legend.length" class="ktui-chart-legend" data-test="ktui-chart-legend">
        <span v-for="(item, i) in legend" :key="i" class="ktui-chart-label"><i class="ktui-chart-key" :class="{ 'ktui-chart-key-dot': dots }" :style="{ background: item.color }" />{{ item.name }}</span>
      </div>
      <slot />
    </template>
  </figure>
</template>

<script setup>
import { computed, ref } from "vue"

import { useKtUiText } from "@/features/chat/widgets/ktui/elements/text.js"

const props = defineProps({
  kind: { type: String, required: true },
  title: { type: String, default: "" },
  // The unit, and the name of the only series, above the drawing.
  note: { type: String, default: "" },
  legend: { type: Array, default: () => [] },
  // Whether the marks are filled shapes, so that the legend shows squares, not lines.
  dots: { type: Boolean, default: false },
  empty: { type: Boolean, default: false },
  // Builds `{head, rows}`; called only while the table is shown.
  values: { type: Function, required: true },
})

const t = useKtUiText()
const asTable = ref(false)
const table = computed(() => props.values())
</script>
