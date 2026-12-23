<template>
  <!-- The values at the place of a chart being read. -->
  <div class="ktui-chart-tip" role="status" :style="place" data-test="ktui-chart-tip">
    <div v-if="tip.title" class="ktui-chart-tip-title">{{ tip.title }}</div>
    <div v-for="(row, i) in tip.rows" :key="i" class="ktui-chart-tip-row" :class="{ 'ktui-chart-tip-on': row.on }">
      <i v-if="row.color" class="ktui-chart-key" :style="{ background: row.color }" />
      <b>{{ row.value }}</b>
      <span>{{ row.name }}</span>
    </div>
    <div v-if="tip.more" class="ktui-chart-tip-title">{{ tip.more }}</div>
  </div>
</template>

<script setup>
import { computed } from "vue"

const props = defineProps({
  // `{x, y, title, rows: [{color, value, name, on}], more}`; x and y in pixels of the plot.
  tip: { type: Object, required: true },
  width: { type: Number, required: true },
})

const GAP = 12

const place = computed(() => {
  const right = props.tip.x > props.width / 2
  const side = right ? { right: `${props.width - props.tip.x + GAP}px` } : { left: `${props.tip.x + GAP}px` }
  const room = (right ? props.tip.x : props.width - props.tip.x) - GAP
  return { ...side, top: `${props.tip.y}px`, maxWidth: `${Math.max(96, room)}px` }
})
</script>
