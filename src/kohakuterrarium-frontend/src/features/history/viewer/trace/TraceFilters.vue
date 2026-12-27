<template>
  <div class="card px-3 py-2 flex flex-wrap items-center gap-3 kt-text-caption">
    <!-- Agent picker -->
    <div class="flex items-center gap-1.5">
      <span class="text-warm-400">{{ t("sessionViewer.trace.filters.agent") }}:</span>
      <el-select :aria-label="t('sessionViewer.trace.filters.agent')" v-model="agentModel" size="small" :style="{ width: longLabels ? '340px' : '140px' }" @change="onAgentChange">
        <el-option v-for="a in agents" :key="a" :value="a" :label="labelOf(a)" />
      </el-select>
    </div>

    <!-- Errors-only chip -->
    <button class="px-2 py-0.5 rounded border kt-text-caption flex items-center gap-1" :class="modelValue.errorsOnly ? 'border-coral bg-coral/10 text-coral-shadow dark:text-coral-light' : 'border-warm-300 dark:border-warm-700 text-warm-500 hover:text-warm-700'" @click="toggleErrorsOnly">
      <div class="i-carbon-warning-alt" />
      <span>{{ t("sessionViewer.trace.filters.errorsOnly") }}</span>
    </button>

    <!-- Type chips -->
    <div class="flex items-center gap-1 flex-wrap">
      <span class="text-warm-400 mr-1">{{ t("sessionViewer.trace.filters.types") }}:</span>
      <button v-for="t2 in TYPE_CHIPS" :key="t2.id" type="button" class="kt-choice" :aria-pressed="isTypeActive(t2.id)" @click="toggleType(t2.id)">{{ t(`sessionViewer.type.${t2.id}`) }}</button>
    </div>

    <!-- Search -->
    <div class="flex items-center gap-1">
      <div class="i-carbon-search text-warm-400" />
      <input :value="modelValue.search" type="text" class="w-44 px-1.5 py-0.5 rounded border border-solid border-warm-300 dark:border-warm-700 bg-transparent kt-text-body text-warm-800 dark:text-warm-100 placeholder:text-warm-500 outline-none focus:border-iolite" :placeholder="t('sessionViewer.trace.filters.search')" @input="onSearchInput" />
      <button v-if="modelValue.search" class="i-carbon-close text-warm-400 hover:text-coral" @click="clearSearch" />
    </div>

    <div class="flex-1" />

    <!-- Live attach -->
    <div v-if="!follows" class="flex items-center gap-1.5">
      <button class="px-2 py-0.5 rounded border kt-text-caption flex items-center gap-1.5" :class="modelValue.live ? 'border-aquamarine bg-aquamarine/10 text-aquamarine-shadow dark:text-aquamarine-light' : 'border-warm-300 dark:border-warm-700 text-warm-500 hover:text-warm-700'" @click="toggleLive">
        <div class="w-1.5 h-1.5 rounded-full" :class="modelValue.live ? 'bg-aquamarine animate-pulse' : 'bg-warm-400'" />
        <span>{{ t("sessionViewer.trace.filters.live") }}</span>
      </button>
      <span v-if="modelValue.live && liveStatus" class="kt-text-micro text-warm-400">{{ liveStatus }}</span>
    </div>
  </div>
</template>

<script setup>
import { computed } from "vue"

import { useI18n } from "@/platform/i18n/i18n"

const { t } = useI18n()

const props = defineProps({
  modelValue: {
    type: Object,
    required: true,
  },
  agents: { type: Array, default: () => [] },
  // What the reader sees for an agent.
  labelOf: { type: Function, default: (agent) => agent },
  liveStatus: { type: String, default: "" },
  // The page follows the session by itself.
  follows: { type: Boolean, default: false },
})
const emit = defineEmits(["update:modelValue"])

const TYPE_CHIPS = [
  { id: "tool", matches: ["tool_call", "tool_result", "tool_error"] },
  { id: "subagent", matches: ["subagent_call", "subagent_result", "subagent_error"] },
  { id: "plugin", matches: ["plugin_hook_timing", "plugin_hook"] },
  { id: "compact", matches: ["compact_start", "compact_complete", "compact_decision", "compact_replace"] },
  { id: "tokens", matches: ["token_usage", "turn_token_usage"] },
  { id: "text", matches: ["text_chunk", "text"] },
  { id: "reasoning", matches: ["assistant_reasoning"] },
]

// Wide enough to tell two records of one plugin apart, which differ in their time.
const longLabels = computed(() => props.agents.some((agent) => props.labelOf(agent).length > 20))
const agentModel = computed({
  get: () => props.modelValue.agent || "",
  set: (v) => emit("update:modelValue", { ...props.modelValue, agent: v }),
})

function onAgentChange(value) {
  emit("update:modelValue", { ...props.modelValue, agent: value })
}

function isTypeActive(id) {
  return (props.modelValue.typeChips || []).includes(id)
}

function toggleType(id) {
  const cur = new Set(props.modelValue.typeChips || [])
  if (cur.has(id)) cur.delete(id)
  else cur.add(id)
  emit("update:modelValue", { ...props.modelValue, typeChips: [...cur] })
}

function toggleErrorsOnly() {
  emit("update:modelValue", {
    ...props.modelValue,
    errorsOnly: !props.modelValue.errorsOnly,
  })
}

function toggleLive() {
  emit("update:modelValue", { ...props.modelValue, live: !props.modelValue.live })
}

function onSearchInput(event) {
  emit("update:modelValue", { ...props.modelValue, search: event.target.value })
}

function clearSearch() {
  emit("update:modelValue", { ...props.modelValue, search: "" })
}

defineExpose({ TYPE_CHIPS })
</script>
