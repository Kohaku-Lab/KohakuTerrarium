<template>
  <!-- One kt.ui node; layout nodes recurse into UiNode for their children. -->
  <template v-if="visible">
    <MarkdownRenderer v-if="broken" :content="spokenWords(node, scope)" :breaks="true" data-test="ktui-words" />
    <div v-else-if="type === 'stack'" class="ktui-stack" :class="[`ktui-gap-${shown.gap || 'md'}`, `ktui-align-${shown.align || 'stretch'}`, { 'ktui-row': shown.direction === 'row', 'ktui-wrap': flagValue(shown.wrap) }]">
      <UiNode v-for="(child, i) in children" :key="i" :node="child" :scope="scope" :path="`${path}.children[${i}]`" />
    </div>
    <div v-else-if="type === 'grid'" class="ktui-grid" :class="`ktui-gap-${shown.gap || 'md'}`" :style="{ gridTemplateColumns: `repeat(${gridColumns}, minmax(0, 1fr))` }">
      <UiNode v-for="(child, i) in children" :key="i" :node="child" :scope="scope" :path="`${path}.children[${i}]`" />
    </div>
    <div v-else-if="type === 'card'" class="ktui-card" :class="{ [`ktui-card-toned ktui-callout-${shown.tone}`]: shown.tone && shown.tone !== 'neutral' }">
      <div v-if="shown.title || shown.subtitle || shown.icon" class="ktui-card-header">
        <span v-if="shown.icon" class="ktui-card-icon" :class="ICON_CLASSES[shown.icon]" aria-hidden="true" />
        <span class="font-semibold text-sm">{{ text(shown.title) }}</span>
        <span v-if="shown.subtitle" class="text-xs text-warm-500">{{ text(shown.subtitle) }}</span>
      </div>
      <UiNode v-for="(child, i) in children" :key="i" :node="child" :scope="scope" :path="`${path}.children[${i}]`" />
    </div>
    <section v-else-if="type === 'section'" class="ktui-section">
      <div v-if="shown.title" class="ktui-section-title">{{ text(shown.title) }}</div>
      <UiNode v-for="(child, i) in children" :key="i" :node="child" :scope="scope" :path="`${path}.children[${i}]`" />
    </section>
    <el-tabs v-else-if="type === 'tabs'" v-model="activeTab" class="ktui-tabs">
      <template v-for="(tab, i) in children" :key="i">
        <el-tab-pane v-if="isShown(tab)" :label="text(tab.label)" :name="String(i)">
          <UiNode v-for="(child, j) in tab.children || []" :key="j" :node="child" :scope="scope" :path="`${path}.children[${i}].children[${j}]`" />
        </el-tab-pane>
      </template>
    </el-tabs>
    <hr v-else-if="type === 'divider'" class="ktui-divider" />
    <details v-else-if="type === 'accordion'" class="ktui-accordion" :open="accordionOpen" data-test="ktui-accordion" @toggle="onAccordionToggle">
      <summary class="ktui-accordion-title">
        {{ text(shown.title) }}<span v-if="shown.date" class="ktui-accordion-date"> · {{ dateText(text(shown.date), locale) }}</span>
      </summary>
      <div class="ktui-accordion-body">
        <UiNode v-for="(child, i) in children" :key="i" :node="child" :scope="scope" :path="`${path}.children[${i}]`" />
      </div>
    </details>

    <div v-else-if="type === 'text'" class="ktui-text" :class="[`ktui-text-${shown.size || 'md'}`, { 'text-warm-500': flagValue(shown.muted) }]">
      <MarkdownRenderer :content="text(shown.value)" :breaks="true" />
    </div>
    <component :is="`h${headingLevel}`" v-else-if="type === 'heading'" class="ktui-heading" :class="`ktui-h${headingLevel}`">{{ text(shown.value) }}</component>
    <span v-else-if="type === 'badge'" class="ktui-badge" :class="`ktui-tone-${shown.tone || 'neutral'}`">{{ text(shown.value) }}</span>
    <div v-else-if="type === 'stat'" class="ktui-stat" :class="`ktui-tone-${shown.tone || 'neutral'}`">
      <div v-if="shown.label" class="ktui-stat-label">{{ text(shown.label) }}</div>
      <div class="ktui-stat-value" data-test="ktui-stat-value">{{ text(shown.value) }}<UiSparkline v-if="shown.trend !== undefined" :data="listOf(shown.trend)" /></div>
      <div v-if="shown.hint" class="ktui-stat-hint">{{ text(shown.hint) }}</div>
    </div>
    <aside v-else-if="type === 'callout'" class="ktui-callout" :class="`ktui-callout-${calloutTone}`" role="note" data-test="ktui-callout">
      <div v-if="shown.title" class="ktui-callout-title">{{ text(shown.title) }}</div>
      <MarkdownRenderer :content="text(shown.value)" :breaks="true" />
    </aside>
    <figure v-else-if="type === 'quote'" class="ktui-quote" data-test="ktui-quote">
      <blockquote><MarkdownRenderer :content="text(shown.value)" :breaks="true" /></blockquote>
      <figcaption v-if="shown.cite" class="ktui-quote-cite">— {{ text(shown.cite) }}</figcaption>
    </figure>
    <UiSteps v-else-if="type === 'steps' || type === 'timeline'" :mode="type" :items="listOf(shown.items)" :current="num(shown.current, null)" :display="display" />
    <UiProgress v-else-if="type === 'progress'" :value="num(shown.value, 0)" :max="num(shown.max, 100)" :label="shown.label ? text(shown.label) : ''" :tone="shown.tone || 'info'" :variant="shown.style || 'bar'" />
    <UiTreeList v-else-if="type === 'tree'" :items="listOf(shown.items)" :open="shown.open === undefined ? true : flagValue(shown.open)" :display="display" :toggled="uiOpen" @toggle="(key, value) => setUi({ open: { ...uiOpen, [key]: value } })" />
    <dl v-else-if="type === 'kv'" class="ktui-kv" :style="{ '--ktui-kv-columns': kvColumns }">
      <template v-for="(field, i) in listOf(shown.fields)" :key="i">
        <dt>{{ display(field?.label) }}</dt>
        <dd>{{ display(field?.value) }}</dd>
      </template>
    </dl>
    <component :is="flagValue(shown.ordered) ? 'ol' : 'ul'" v-else-if="type === 'list'" class="ktui-list">
      <li v-for="(item, i) in listOf(shown.items)" :key="i">{{ display(item) }}</li>
    </component>
    <UiFileData v-else-if="fromFile && type === 'table'" :src="fileSrc" :columns="fileColumns" :sortable="flagValue(shown.sortable)" :filter="flagValue(shown.filter)" :ui-state="ui" @ui="setUi" />
    <UiTable v-else-if="type === 'table'" :columns="columns" :rows="listOf(shown.rows)" :sortable="flagValue(shown.sortable)" :filter="flagValue(shown.filter)" :display="display" :ui-state="ui" @ui="setUi" />
    <UiImage v-else-if="type === 'image'" v-slot="{ url }" :src="fileSrc" :alt="text(shown.alt || '')"><img class="ktui-image" :src="url" :alt="text(shown.alt || '')" :style="shown.width ? { maxWidth: `${shown.width}px` } : {}" /></UiImage>
    <pre v-else-if="type === 'code'" class="ktui-code"><code>{{ text(shown.value) }}</code></pre>

    <UiFileData v-else-if="fromFile && type === 'chart'" v-slot="plot" :src="fileSrc" :chart="fileChart">
      <UiChart :kind="shown.kind" :labels="plot.labels" :series="plot.series" v-bind="chartLook" />
    </UiFileData>
    <UiChart v-else-if="type === 'chart'" :kind="shown.kind" :labels="filled(shown.labels)" :series="seriesOf(shown.series)" v-bind="chartLook" />
    <UiDiagram v-else-if="type === 'diagram'" :source="text(shown.source)" :title="shown.title ? text(shown.title) : ''" />
    <UiExtra v-else-if="EXTRA_TYPES.has(type)" :node="shown" :scope="scope" :path="path" />

    <label v-else-if="isInput" class="ktui-field" :class="`ktui-field-${type}`">
      <span v-if="shown.label" class="ktui-label">{{ text(shown.label) }}</span>
      <NumberInput v-if="type === 'number'" :model-value="numberValue" :min="num(shown.min, -Infinity)" :max="num(shown.max, Infinity)" :step="num(shown.step, 1)" :disabled="ctx.disabled" size="small" controls-position="right" @update:model-value="(v) => set(v ?? null)" />
      <div v-else-if="type === 'slider'" class="ktui-slider">
        <el-slider :aria-label="text(shown.label || '') || undefined" :model-value="numberValue ?? num(shown.min, 0)" :min="num(shown.min, 0)" :max="num(shown.max, 100)" :step="num(shown.step, 1)" :disabled="ctx.disabled" @update:model-value="set" />
        <span class="ktui-slider-value">{{ display(bound) }}</span>
      </div>
      <el-input v-else-if="type === 'text_input'" :model-value="bound ?? ''" :placeholder="text(shown.placeholder || '')" :type="flagValue(shown.multiline) ? 'textarea' : 'text'" :autosize="flagValue(shown.multiline) ? { minRows: 2, maxRows: 8 } : undefined" :disabled="ctx.disabled" size="small" @update:model-value="set" />
      <el-select v-else-if="type === 'select'" :model-value="bound" :disabled="ctx.disabled" size="small" @update:model-value="set">
        <el-option v-for="(opt, i) in optionsOf(shown.options)" :key="i" :label="opt.label" :value="opt.value" />
      </el-select>
      <el-radio-group v-else-if="type === 'radio'" :aria-label="text(shown.label || '') || undefined" :model-value="bound" :disabled="ctx.disabled" @update:model-value="set">
        <el-radio v-for="(opt, i) in optionsOf(shown.options)" :key="i" :value="opt.value">{{ opt.label }}</el-radio>
      </el-radio-group>
      <el-switch v-else-if="type === 'toggle'" :model-value="bound === true" :disabled="ctx.disabled" @update:model-value="set" />
      <el-checkbox v-else-if="type === 'checkbox'" :model-value="bound === true" :disabled="ctx.disabled" @update:model-value="set" />
      <el-date-picker v-else-if="type === 'date'" :model-value="bound || ''" type="date" value-format="YYYY-MM-DD" :disabled="ctx.disabled" size="small" @update:model-value="set" />
    </label>

    <span v-else-if="type === 'button'" class="ktui-button-wrap" :title="tip">
      <el-button :type="buttonType" :disabled="ctx.disabled || flagValue(shown.disabled) || Boolean(blocked)" size="small" data-test="ktui-button" @click="press">{{ text(shown.label) }}</el-button>
    </span>
    <form v-else-if="type === 'form'" class="ktui-form" @submit.prevent="submit">
      <UiNode v-for="(child, i) in children" :key="i" :node="child" :scope="scope" :path="`${path}.children[${i}]`" />
      <div>
        <span class="ktui-button-wrap" :title="tip">
          <el-button type="primary" native-type="submit" size="small" :disabled="ctx.disabled || Boolean(blocked)" data-test="ktui-submit">{{ text(shown.submit) || t("chat.widget.submit") }}</el-button>
        </span>
      </div>
    </form>

    <template v-else-if="type === 'each'">
      <div v-if="each.error" class="ktui-note" :title="each.error">⚠ {{ each.error }}</div>
      <UiNode v-for="(item, i) in each.items" :key="i" :node="shown.child" :scope="{ ...scope, [shown.as || 'item']: item, index: i }" :path="`${path}.child[${i}]`" />
    </template>
    <div v-else-if="type === 'left_out'" class="ktui-note" :title="shown.why" data-test="ktui-left-out">{{ t("chat.inlineUi.partFailed", { error: shown.what }) }}</div>
    <div v-else class="ktui-note">{{ t("chat.inlineUi.unknownComponent", { name: type }) }}</div>
  </template>
</template>

<script setup>
import { computed, onErrorCaptured, ref, watch } from "vue"
import { ElButton, ElCheckbox, ElDatePicker, ElInput, ElInputNumber, ElOption, ElRadio, ElRadioGroup, ElSelect, ElSlider, ElSwitch, ElTabPane, ElTabs } from "element-plus"

import NumberInput from "@/design/form/NumberInput.vue"
import MarkdownRenderer from "@/features/markdown/MarkdownRenderer.vue"
import { useChartLocale } from "@/features/chat/widgets/ktui/chart/useChartLocale.js"
import { useKtUi } from "@/features/chat/widgets/ktui/live/context.js"
import { evaluate, toDisplay, truthy } from "@/features/chat/widgets/ktui/live/expr.js"
import { boundNames, dateText, eachItems, isVisible, normalizeOptions, resolve, resolveDeep, resolveText, tableColumns } from "@/features/chat/widgets/ktui/live/runtime.js"
import { ICON_CLASSES } from "./icons.js"
import { settled } from "@/features/chat/widgets/ktui/live/settle.js"
import { spokenWords } from "@/features/chat/widgets/ktui/live/spoken.js"
import UiDiagram from "./UiDiagram.vue"
import UiExtra from "./UiExtra.vue"
import UiFileData from "@/features/chat/widgets/ktui/files/UiFileData.vue"
import UiImage from "@/features/chat/widgets/ktui/files/UiImage.vue"
import UiProgress from "./UiProgress.vue"
import UiSparkline from "./UiSparkline.vue"
import UiSteps from "./UiSteps.vue"
import UiTable from "./UiTable.vue"
import UiTreeList from "./UiTreeList.vue"
import { useSharedT } from "@/platform/i18n/sharedT"
import { lazyView } from "@/platform/pageVersion/lazyView"

defineOptions({ name: "UiNode" })

const t = useSharedT()

const props = defineProps({
  node: { type: Object, required: true },
  scope: { type: Object, required: true },
  // Where this node sits in the spec; the key of its UI-only state.
  path: { type: String, default: "root" },
})

const INPUTS = new Set(["number", "slider", "text_input", "select", "radio", "toggle", "checkbox", "date"])
const EXTRA_TYPES = new Set(["html", "math", "link", "icon", "gallery", "compare", "copy", "timer", "quiz", "rating"])
const UiChart = lazyView(() => import("@/features/chat/widgets/ktui/chart/UiChart.vue"))
const CALLOUT_TONES = new Set(["neutral", "info", "tip", "success", "warning", "danger"])

const ctx = useKtUi()
const activeTab = ref("0")
// A part of this node failed to draw: its words stand in its place.
const broken = ref(false)
const locale = useChartLocale()

// The node with its choices and lists worked out in this scope.
const shown = computed(() => settled(props.node, props.scope))
const type = computed(() => shown.value?.type)
const visible = computed(() => !!shown.value && typeof shown.value === "object" && isVisible(shown.value, props.scope))
const children = computed(() => (Array.isArray(shown.value.children) ? shown.value.children : []))
const isInput = computed(() => INPUTS.has(type.value))
const bound = computed(() => (typeof shown.value.bind === "string" ? (props.scope[shown.value.bind] ?? null) : null))
const numberValue = computed(() => (typeof bound.value === "number" ? bound.value : null))
const columns = computed(() => tableColumns(valueOf(shown.value.columns)))
const each = computed(() => (type.value === "each" ? eachItems(shown.value, props.scope) : { items: [], error: "" }))
const fromFile = computed(() => "src" in shown.value)
const fileSrc = computed(() => valueOf(shown.value.src))
const fileColumns = computed(() => columns.value.map((c) => ({ ...c, label: display(c.label) })))
const chartLook = computed(() => ({
  title: shown.value.title ? text(shown.value.title) : "",
  height: num(shown.value.height, null),
  min: num(shown.value.min, null),
  max: num(shown.value.max, null),
}))
const fileChart = computed(() => ({ kind: shown.value.kind, x: shown.value.x ? text(shown.value.x) : "", y: listOf(shown.value.y).map(display) }))
const headingLevel = computed(() => {
  const level = num(shown.value.level, 2)
  return Math.min(4, Math.max(1, Math.round(level)))
})
const gridColumns = computed(() => Math.min(12, Math.max(1, Math.round(num(shown.value.columns, 2)))))
const kvColumns = computed(() => Math.min(4, Math.max(1, Math.round(num(shown.value.columns, 1)))))
const blocked = computed(() => {
  if (typeof shown.value.message === "string") return ctx.sayBlocked || ""
  return shown.value.type === "form" || typeof shown.value.send === "string" ? ctx.sendBlocked || "" : ""
})
// What a press would say in the name of the user stands there before it.
const tip = computed(() => blocked.value || (typeof shown.value.message === "string" ? text(shown.value.message) : undefined))
const calloutTone = computed(() => (CALLOUT_TONES.has(shown.value.tone) ? shown.value.tone : "info"))
const ui = computed(() => ctx.uiState?.(props.path) || {})
const uiOpen = computed(() => (ui.value.open && typeof ui.value.open === "object" ? ui.value.open : {}))
const accordionOpen = computed(() => (typeof ui.value.open === "boolean" ? ui.value.open : flagValue(shown.value.open)))
const buttonType = computed(() => ({ primary: "primary", danger: "danger" })[shown.value.style] || "")

onErrorCaptured(() => {
  broken.value = true
  return false
})
watch(
  () => props.node,
  () => (broken.value = false),
)

function valueOf(value) {
  return resolve(value, props.scope).value
}

function text(value) {
  return resolveText(value, props.scope)
}

function display(value) {
  return typeof value === "string" ? text(value) : toDisplay(value)
}

function listOf(value) {
  const out = valueOf(value)
  return Array.isArray(out) ? out : []
}

/** A list with the templates inside it filled in, nested lists included. */
function filled(value) {
  return resolveDeep(listOf(value), props.scope)
}

function optionsOf(value) {
  return normalizeOptions(listOf(value))
}

function seriesOf(value) {
  return listOf(value).map((s) => (s && typeof s === "object" ? { name: display(s.name ?? ""), data: filled(s.data) } : { name: "", data: [] }))
}

function num(value, fallback) {
  const out = valueOf(value)
  return typeof out === "number" && Number.isFinite(out) ? out : fallback
}

function flagValue(value) {
  if (value === undefined) return false
  const { value: out, error } = resolve(value, props.scope)
  return !error && truthy(out)
}

function setUi(patch) {
  ctx.setUiState?.(props.path, patch)
}

function onAccordionToggle(event) {
  const open = Boolean(event?.target?.open)
  if (open !== accordionOpen.value) setUi({ open })
}

function isShown(node) {
  return node && typeof node === "object" && isVisible(node, props.scope)
}

function set(value) {
  if (typeof shown.value.bind === "string") ctx.setVar(shown.value.bind, value)
}

function press() {
  const node = shown.value
  if (node.set && typeof node.set === "object") {
    const updates = {}
    for (const [key, expr] of Object.entries(node.set)) {
      try {
        updates[key] = evaluate(expr, props.scope)
      } catch {
        // A failed assignment leaves that key unchanged.
      }
    }
    ctx.setVars(updates)
  }
  if (typeof node.message === "string") ctx.say(text(node.message))
  else if (typeof node.send === "string") ctx.send(node.send, resolveDeep(node.data || {}, props.scope))
}

function submit() {
  if (typeof shown.value.message === "string") {
    ctx.say(text(shown.value.message))
    return
  }
  const values = {}
  for (const name of boundNames(shown.value)) values[name] = props.scope[name] ?? null
  const extra = resolveDeep(shown.value.data || {}, props.scope)
  ctx.send(shown.value.send, { ...values, ...(extra && typeof extra === "object" ? extra : {}) })
}
</script>
