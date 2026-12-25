<template>
  <form class="flex flex-col gap-3" data-test="tool-trial" @submit.prevent="run">
    <KField v-for="p in params" :key="p.name" :label="p.name" :required="p.required" :error="wrong[p.name]">
      <KCheckbox v-if="p.type_hint === 'boolean'" :model-value="!!typed[p.name]" :label="p.name" @update:model-value="typed[p.name] = $event" />
      <textarea v-else-if="isJson(p)" v-model="typed[p.name]" rows="2" class="kt-v2-edge w-full px-2.5 py-1.5 rounded-lg border bg-[var(--v2-card)] font-mono kt-text-code outline-none focus:border-iolite resize-y" :placeholder="p.type_hint === 'array' ? '[]' : '{}'" :data-test="`trial-${p.name}`" />
      <KInput v-else v-model="typed[p.name]" :type="isNumber(p) ? 'number' : 'text'" :placeholder="p.default == null ? '' : String(p.default)" :data-test="`trial-${p.name}`" />
    </KField>
    <button type="submit" class="st-do kt-text-body self-start" :disabled="running || !ready" data-test="trial-run"><span :class="running ? 'i-carbon-circle-dash animate-spin' : 'i-carbon-play'" aria-hidden="true" />{{ t("design.tool.run") }}</button>
    <div v-if="result" class="st-gave" role="status" data-test="trial-result">
      <p class="kt-text-micro mb-1" :class="result.ok ? 'text-[var(--kg-ink-sage)]' : 'text-coral'">
        {{ t(result.ok ? "design.tool.gave" : "studioApp.try.failed") }}<template v-if="result.seconds"> · {{ t("design.tool.seconds", { n: result.seconds }) }}</template>
      </p>
      <p v-if="result.error" class="kt-text-body whitespace-pre-wrap [overflow-wrap:anywhere]" data-test="trial-error">{{ result.error }}</p>
      <pre v-if="codeLine" class="mt-1 kt-text-code font-mono st-mute whitespace-pre-wrap [overflow-wrap:anywhere]" data-test="trial-line">{{ codeLine }}</pre>
      <pre v-if="result.output" class="m-0 kt-text-code font-mono whitespace-pre-wrap [overflow-wrap:anywhere] max-h-80 overflow-y-auto" data-test="trial-output">{{ result.output }}</pre>
      <p v-else-if="result.ok" class="st-mute kt-text-caption">{{ t("studioApp.try.empty") }}</p>
    </div>
  </form>
</template>

<script setup>
import { computed, ref } from "vue"

import KCheckbox from "@/features/studio/common/KCheckbox.vue"
import KField from "@/features/studio/common/KField.vue"
import KInput from "@/features/studio/common/KInput.vue"
import { useDesign } from "@/features/studio/design/useDesign"
import { raiseAPI } from "@/features/studio/store/api"
import { useI18n } from "@/platform/i18n/i18n"

/** Calls a tool once as the creature on trial would, where that works, and shows what came back. */
const props = defineProps({
  name: { type: String, required: true },
  /** `[{name, type_hint, default, required, description}]`, types as in JSON. */
  params: { type: Array, default: () => [] },
  /** Its code, null where it is not at hand. */
  code: { type: String, default: null },
  /** Whether it is known what the tool takes. */
  ready: { type: Boolean, default: false },
})
const emit = defineEmits(["running", "result"])

const { t } = useI18n()
const { name: folder, raised } = useDesign()
const typed = ref({})
const wrong = ref({})
const running = ref(false)
const result = ref(null)

/** The line of its code at which it went wrong. */
const codeLine = computed(() => {
  const n = result.value?.line
  const text = n && props.code?.split("\n")[n - 1]
  return text ? `${n}  ${text.trim()}` : ""
})

const isNumber = (p) => ["integer", "number"].includes(p.type_hint)
const isJson = (p) => ["array", "object"].includes(p.type_hint)

/** The arguments as the model would send them, or null when one cannot be read. */
function collect() {
  wrong.value = {}
  const args = {}
  for (const p of props.params) {
    const value = typed.value[p.name]
    if (value === undefined || value === "") {
      if (p.required) wrong.value[p.name] = t("design.tool.needed")
      continue
    }
    try {
      args[p.name] = isJson(p) ? JSON.parse(value) : isNumber(p) ? Number(value) : value
    } catch {
      wrong.value[p.name] = t("studioApp.try.notJson")
    }
  }
  return Object.keys(wrong.value).length ? null : args
}

async function run() {
  const args = !running.value && collect()
  if (!args) return
  running.value = true
  emit("running", true)
  result.value = null
  emit("result", null)
  try {
    result.value = (await raised.save()) && (await raiseAPI.tryTool(folder(), props.name, args))
  } catch (err) {
    result.value = { ok: false, error: err?.message || String(err) }
  } finally {
    running.value = false
    emit("running", false)
    emit("result", result.value)
  }
}
</script>
