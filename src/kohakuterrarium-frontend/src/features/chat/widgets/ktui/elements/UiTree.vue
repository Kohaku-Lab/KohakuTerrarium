<template>
  <!-- kt.ui renderer root: owns the live state, the scope and the actions its nodes use. -->
  <div class="ktui" :class="[`ktui-${layout}`, { 'ktui-closed': widget.closed }]" data-test="ktui">
    <div v-if="titleText" class="ktui-title" :class="{ 'ktui-page-header': layout === 'page' }">{{ titleText }}</div>
    <UiNode v-if="spec.root" :node="spec.root" :scope="scope" />
    <div v-if="sendBlocked && !disabled && sendsToCreature(spec.root)" class="ktui-note" data-test="ktui-waits">{{ sendBlocked }}</div>
  </div>
</template>

<script setup>
import { computed, provide, reactive, watch } from "vue"

import "@/features/chat/widgets/ktui/ktui.css"
import { KTUI_KEY } from "@/features/chat/widgets/ktui/live/context.js"
import { buildScope, computedOrder, resolveText, sendsToCreature } from "@/features/chat/widgets/ktui/live/runtime.js"
import UiNode from "./UiNode.vue"
import { useSharedT } from "@/platform/i18n/sharedT"

const props = defineProps({
  widget: { type: Object, required: true },
  host: { type: Object, required: true },
})

const t = useSharedT()
const sendBlocked = computed(() => (props.host.awayAt ? t("interaction.whenBack", { machine: props.host.awayAt }) : ""))

const spec = computed(() => (props.widget.spec && typeof props.widget.spec === "object" ? props.widget.spec : {}))
const layout = computed(() => (["page", "line"].includes(spec.value.layout) ? spec.value.layout : "inline"))
// Each part is read through its own computed so an update that leaves it equal does not rebuild the scope.
const specState = computed(() => spec.value.state)
const specComputed = computed(() => spec.value.computed)
const order = computed(() => computedOrder(specComputed.value))
const UI_KEY = "__ui"
const local = reactive({})
// UI-only state by node path (table sort, open tree nodes …), saved beside the block state.
const ui = reactive({})

function adopt(source) {
  for (const [key, value] of Object.entries(source || {})) {
    if (key === UI_KEY) adoptUi(value)
    else local[key] = value
  }
}

function adoptUi(source) {
  if (!source || typeof source !== "object") return
  for (const [path, entry] of Object.entries(source)) if (entry && typeof entry === "object") ui[path] = { ...entry }
}

adopt(specState.value)
adopt(props.widget.state)
watch(specState, (state) => {
  for (const [key, value] of Object.entries(state || {})) if (!(key in local)) local[key] = value
})
watch(() => props.widget.state, adopt, { deep: true })

const scope = computed(() => buildScope({ state: specState.value, computed: specComputed.value }, local, order.value))
const titleText = computed(() => (spec.value.title ? resolveText(spec.value.title, scope.value) : ""))
const disabled = computed(() => props.widget.closed === true)

provide(KTUI_KEY, {
  get disabled() {
    return disabled.value
  },
  get streaming() {
    return props.widget.streaming === true
  },
  get sayBlocked() {
    return typeof props.host.sayBlocked === "string" ? props.host.sayBlocked : ""
  },
  get sendBlocked() {
    return sendBlocked.value
  },
  setVar(name, value) {
    if (disabled.value) return
    local[name] = value
    props.host.setState({ [name]: value })
  },
  setVars(values) {
    if (disabled.value || !Object.keys(values).length) return
    Object.assign(local, values)
    props.host.setState({ ...values })
  },
  send(name, data) {
    if (disabled.value || sendBlocked.value) return
    props.host.send(name, data || {})
  },
  uiState(path) {
    return ui[path] || {}
  },
  setUiState(path, patch) {
    if (disabled.value || !path || !patch || typeof patch !== "object") return
    ui[path] = { ...(ui[path] || {}), ...patch }
    props.host.setState({ [UI_KEY]: JSON.parse(JSON.stringify(ui)) })
  },
  say(text) {
    if (disabled.value || typeof props.host.say !== "function") return
    const message = String(text ?? "").trim()
    if (message) props.host.say(message)
  },
})
</script>
