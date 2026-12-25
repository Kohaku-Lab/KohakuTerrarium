<template>
  <form ref="form" class="flex flex-col gap-3" data-test="tool-trial" @submit.prevent="run">
    <KField v-if="!params" :label="t('part.try.whole')" :error="wrong[WHOLE]"><textarea v-model="typed[WHOLE]" rows="3" :class="AREA" placeholder="{}" data-test="trial-whole" /></KField>
    <KField v-for="p in shown" :key="p.name" :data-arg="p.name" :label="p.name" :required="p.required" :error="wrong[p.name]">
      <KCheckbox v-if="p.type_hint === 'boolean'" :model-value="!!typed[p.name]" :label="p.name" @update:model-value="typed[p.name] = $event" />
      <textarea v-else-if="isJson(p)" v-model="typed[p.name]" rows="2" :class="AREA" :placeholder="p.type_hint === 'array' ? '[]' : '{}'" :data-test="`trial-${p.name}`" />
      <textarea v-else-if="LONG.has(p.name)" v-model="typed[p.name]" rows="3" :class="AREA" :data-test="`trial-${p.name}`" />
      <KInput v-else v-model="typed[p.name]" :type="isNumber(p) ? 'number' : 'text'" :placeholder="p.default == null ? '' : String(p.default)" :data-test="`trial-${p.name}`" />
    </KField>
    <button v-if="folded" type="button" class="self-start st-link kt-tap-around kt-text-caption" data-test="trial-more" @click="open = true">{{ t("part.try.more", { n: folded }) }}</button>
    <button type="submit" class="st-do kt-text-body self-start" :disabled="running" data-test="trial-run"><span :class="running ? 'i-carbon-circle-dash animate-spin' : 'i-carbon-play'" aria-hidden="true" />{{ t("design.tool.run") }}</button>
    <div v-if="result" class="st-gave" role="status" data-test="trial-result">
      <p class="kt-text-micro mb-1" :class="result.ok ? 'text-[var(--kg-ink-sage)]' : 'text-coral'">
        {{ t(result.ok ? "design.tool.gave" : "studioApp.try.failed") }}<template v-if="result.seconds >= 0.1"> · {{ t("design.tool.seconds", { n: result.seconds }) }}</template>
      </p>
      <p v-if="result.error" class="kt-text-body whitespace-pre-wrap [overflow-wrap:anywhere]" data-test="trial-error">{{ result.error }}</p>
      <pre v-if="codeLine" class="mt-1 kt-text-code font-mono st-mute whitespace-pre-wrap [overflow-wrap:anywhere]" data-test="trial-line">{{ codeLine }}</pre>
      <pre v-if="result.output" class="m-0 kt-text-code font-mono whitespace-pre-wrap [overflow-wrap:anywhere] max-h-80 overflow-y-auto" data-test="trial-output">{{ result.output }}</pre>
      <p v-else-if="result.ok" class="st-mute kt-text-caption">{{ t("studioApp.try.empty") }}</p>
    </div>
  </form>
</template>

<script setup>
import { computed, nextTick, ref } from "vue"

import KCheckbox from "@/features/studio/common/KCheckbox.vue"
import KField from "@/features/studio/common/KField.vue"
import KInput from "@/design/form/KInput.vue"
import { useDesign } from "@/features/studio/design/useDesign"
import { raiseAPI } from "@/features/studio/store/api"
import { useI18n } from "@/platform/i18n/i18n"

/** Calls a tool once as the creature on trial would, where that works, and shows what came back. */
const props = defineProps({
  name: { type: String, required: true },
  /** `[{name, type_hint, default, required, description}]`, types as in JSON; null when nobody knows, then the whole is typed as JSON. */
  params: { type: Array, default: null },
  /** Its code, null where it is not at hand. */
  code: { type: String, default: null },
  /** Writes what was changed on the page; whether that worked. */
  settled: { type: Function, required: true },
})
const emit = defineEmits(["running", "result"])

const AREA = "kt-v2-edge w-full px-2.5 py-1.5 rounded-lg border bg-[var(--v2-card)] font-mono kt-text-code outline-none focus:border-iolite resize-y"
const WHOLE = ""
/** What it need not be given is folded when there is more of it than this. */
const FEW = 2
/** Arguments of these names hold a text of many lines. */
const LONG = new Set(["content", "text", "code", "body", "prompt", "command", "script", "old", "new"])

const { t } = useI18n()
const { name: folder } = useDesign()
const form = ref(null)
const open = ref(false)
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

const needed = computed(() => (props.params || []).filter((p) => p.required))
const folded = computed(() => {
  const more = (props.params || []).length - needed.value.length
  return !open.value && more > FEW ? more : 0
})
const shown = computed(() => (folded.value ? needed.value : props.params || []))

/** The arguments as the model would send them, or null when one cannot be read. */
function collect() {
  wrong.value = {}
  if (!props.params) return wholeOf(typed.value[WHOLE])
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

function wholeOf(text) {
  try {
    return JSON.parse(text || "{}")
  } catch {
    wrong.value[WHOLE] = t("studioApp.try.notJson")
    return null
  }
}

/** Go to the field of the argument `name`. */
async function focus(name) {
  if (!shown.value.some((p) => p.name === name)) open.value = true
  await nextTick()
  const field = form.value?.querySelector(`[data-arg="${CSS.escape(name)}"] :is(input, textarea)`)
  field?.scrollIntoView({ block: "center", behavior: "smooth" })
  field?.focus({ preventScroll: true })
}
defineExpose({ focus })

async function run() {
  const args = !running.value && collect()
  if (!args) return
  running.value = true
  emit("running", true)
  result.value = null
  emit("result", null)
  try {
    result.value = (await props.settled()) ? await raiseAPI.tryTool(folder(), props.name, args) : { ok: false, error: t("part.try.unsaved") }
  } catch (err) {
    result.value = { ok: false, error: err?.message || String(err) }
  } finally {
    running.value = false
    emit("running", false)
    emit("result", result.value)
  }
}
</script>
