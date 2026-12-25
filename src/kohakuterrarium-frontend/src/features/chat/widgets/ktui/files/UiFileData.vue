<template>
  <!-- A kt.ui table or chart whose rows come from a file named in ``src``. -->
  <div v-if="problem || !data" class="ktui-note ktui-file-note" :class="{ 'ktui-file-error': problem }" :role="problem ? 'alert' : 'status'" data-test="ktui-data-note">
    <template v-if="problem"
      ><span class="i-carbon-data-table" /><span
        >{{ problem }}<code class="ktui-file-path">{{ readablePath(src).slice(0, 200) }}</code></span
      ></template
    >
    <template v-else>{{ t("chat.file.loading") }}</template>
  </div>
  <UiTable v-else-if="chart === null" :columns="table.columns" :rows="table.rows" :limit="MAX_TABLE_ROWS" :sortable="sortable" :filter="filter" :display="toDisplay" :ui-state="uiState" @ui="(patch) => emit('ui', patch)" />
  <template v-else>
    <slot :labels="plot.labels" :series="plot.series" />
    <div v-if="data.rows.length > MAX_CHART_POINTS" class="ktui-note">{{ t("chat.inlineUi.firstRows", { n: MAX_CHART_POINTS, total: data.rows.length }) }}</div>
  </template>
</template>

<script setup>
import { computed } from "vue"

import { MAX_CHART_POINTS, chartData, parseDataFile, pickColumns } from "./dataFile.js"
import { toDisplay } from "@/features/chat/widgets/ktui/live/expr.js"
import { useUiFile } from "./fileSource.js"
import { readablePath } from "@/features/files/uiFiles.js"
import { tableColumns } from "@/features/chat/widgets/ktui/live/runtime.js"
import { useKtUiText } from "@/features/chat/widgets/ktui/elements/text.js"
import UiTable from "@/features/chat/widgets/ktui/elements/UiTable.vue"

const MAX_TABLE_ROWS = 500

const props = defineProps({
  src: { type: null, default: "" },
  // Table columns with resolved labels; empty shows every column of the file.
  columns: { type: Array, default: () => [] },
  // ``{kind, x, y}`` for a chart; null draws a table.
  chart: { type: Object, default: null },
  sortable: { type: Boolean, default: false },
  filter: { type: Boolean, default: false },
  uiState: { type: Object, default: () => ({}) },
})
const emit = defineEmits(["ui"])

const t = useKtUiText()
const file = useUiFile(
  () => props.src,
  "text",
  () => t("chat.file.dataSource"),
)

const data = computed(() => (file.path.value ? parseDataFile(file.value.value, file.path.value) : null))
const table = computed(() => {
  if (!data.value || props.chart) return { columns: [], rows: [], missing: "" }
  if (!props.columns.length) {
    const align = (i) => (data.value.rows.some((row) => typeof row[i] === "number") ? "right" : "left")
    const columns = tableColumns(data.value.columns.map((key, i) => ({ key, align: align(i) })))
    return { columns, rows: data.value.rows, missing: "" }
  }
  return {
    columns: props.columns,
    ...pickColumns(
      data.value,
      props.columns.map((c) => c.key),
    ),
  }
})
const plot = computed(() => (data.value && props.chart ? chartData(data.value, props.chart.kind, props.chart) : { labels: [], series: [], missing: "" }))
const problem = computed(() => {
  if (file.error.value) return file.error.value
  if (!file.path.value) return ""
  if (!data.value) return t("chat.file.badData")
  const missing = table.value.missing || plot.value.missing
  if (missing) return t("chat.file.noColumn", { name: missing, columns: data.value.columns.slice(0, 12).join(", ") })
  if (!data.value.rows.length || (props.chart && !plot.value.series.length)) return t("chat.file.noData")
  return ""
})
</script>
