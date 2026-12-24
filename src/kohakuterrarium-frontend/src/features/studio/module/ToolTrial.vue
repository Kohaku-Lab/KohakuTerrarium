<template>
  <form class="flex flex-col gap-2" data-test="tool-trial" @submit.prevent="run">
    <p v-if="!params.length && !byHand" class="kt-text-caption text-warm-500">{{ t("studioApp.try.noParams") }}</p>
    <KField v-if="byHand" label="args" :error="wrong.args">
      <textarea v-model="typed.args" rows="4" :class="AREA" placeholder="{}" data-test="trial-args" />
    </KField>
    <KField v-for="p in byHand ? [] : params" :key="p.name" :label="p.name" :hint="p.description" :required="p.required" :error="wrong[p.name]">
      <KCheckbox v-if="p.type_hint === 'boolean'" :model-value="!!typed[p.name]" :label="p.name" @update:model-value="typed[p.name] = $event" />
      <textarea v-else-if="isJson(p)" v-model="typed[p.name]" rows="2" :class="AREA" :placeholder="p.type_hint === 'array' ? '[]' : '{}'" :data-test="`trial-${p.name}`" />
      <KInput v-else v-model="typed[p.name]" :type="isNumber(p) ? 'number' : 'text'" :placeholder="p.default == null ? '' : String(p.default)" :data-test="`trial-${p.name}`" />
    </KField>
    <LocalPathField v-model="folder" :label="t('studioApp.try.folder')" :placeholder="root" :browse-label="t('lab.new.browse')" test-id="trial-folder" />
    <KButton class="self-start" size="sm" variant="primary" type="submit" :icon="running ? 'i-carbon-circle-dash animate-spin' : 'i-carbon-play'" :disabled="running" :title="dirty ? t('studioApp.try.saveFirst') : ''" data-test="trial-run">{{ t(running ? "studioApp.try.running" : "studioApp.try.run") }}</KButton>

    <div v-if="result" class="kt-v2-b rounded-lg border px-2.5 py-2 flex flex-col gap-1.5" :class="result.ok ? 'border-sage/40 bg-sage/10' : 'border-coral/40 bg-coral/10'" role="status" data-test="trial-result">
      <div class="flex items-center gap-1.5 kt-text-body font-medium" :class="result.ok ? 'text-sage-shadow dark:text-sage' : 'text-coral'">
        <span :class="result.ok ? 'i-carbon-checkmark-filled' : 'i-carbon-warning-filled'" class="shrink-0" />
        <span class="flex-1">{{ t(result.ok ? "studioApp.try.answered" : "studioApp.try.failed") }}</span>
      </div>
      <p v-if="result.error" class="kt-text-body text-warm-800 dark:text-warm-100 whitespace-pre-wrap [overflow-wrap:anywhere]" data-test="trial-error">{{ result.error }}</p>
      <pre v-if="codeLine" class="kt-text-code font-mono text-warm-700 dark:text-warm-200 whitespace-pre-wrap [overflow-wrap:anywhere]" data-test="trial-line">{{ codeLine }}</pre>
      <pre v-if="result.output" class="kt-text-code font-mono text-warm-800 dark:text-warm-100 whitespace-pre-wrap [overflow-wrap:anywhere] max-h-80 overflow-y-auto" data-test="trial-output">{{ result.output }}</pre>
      <p v-else-if="result.ok" class="kt-text-caption text-warm-500">{{ t("studioApp.try.empty") }}</p>
    </div>
  </form>
</template>

<script setup>
import { onMounted, ref, watch } from "vue"

import LocalPathField from "@/features/session/add/LocalPathField.vue"
import { lastWorkdir } from "@/features/shell/newSession/lastWorkdir"
import { moduleAPI } from "@/features/studio/api/api"
import KButton from "@/features/studio/common/KButton.vue"
import KCheckbox from "@/features/studio/common/KCheckbox.vue"
import KField from "@/features/studio/common/KField.vue"
import KInput from "@/features/studio/common/KInput.vue"
import { configAPI } from "@/platform/api/api"
import { useI18n } from "@/platform/i18n/i18n"

/**
 * Calls the tool once with arguments the user types, in a folder they choose, and shows
 * what it answers or where its code went wrong. It runs what is on disk: `save` is asked
 * for first when there are unsaved edits, and answers whether it worked.
 */
const props = defineProps({
  name: { type: String, required: true },
  /** `[{name, type_hint, default, required, description}]`, types as in JSON. */
  params: { type: Array, default: () => [] },
  /** The arguments are built in code, so they are typed as one JSON object. */
  byHand: { type: Boolean, default: false },
  source: { type: String, default: "" },
  root: { type: String, default: "" },
  dirty: { type: Boolean, default: false },
  save: { type: Function, required: true },
})

const AREA = "kt-v2-edge w-full px-2.5 py-1.5 rounded-lg border bg-[var(--v2-card)] font-mono kt-text-code text-warm-800 dark:text-warm-200 outline-none focus:border-iolite resize-y"

const { t } = useI18n()
const typed = ref({})
const wrong = ref({})
const folder = ref(lastWorkdir("_host") || "")
const running = ref(false)
const result = ref(null)

const isNumber = (p) => ["integer", "number"].includes(p.type_hint)
const isJson = (p) => ["array", "object"].includes(p.type_hint)

const codeLine = ref("")

/** The arguments as the model would send them, or null when one cannot be read. */
function collect() {
  wrong.value = {}
  const read = (key, text) => {
    try {
      return JSON.parse(text)
    } catch {
      wrong.value[key] = t("studioApp.try.notJson")
      return undefined
    }
  }
  let args = {}
  if (props.byHand) args = read("args", typed.value.args || "{}")
  else
    for (const p of props.params) {
      const value = typed.value[p.name]
      if (value === undefined || value === "") continue
      args[p.name] = isJson(p) ? read(p.name, value) : isNumber(p) ? Number(value) : value
    }
  return Object.keys(wrong.value).length ? null : args
}

async function run() {
  if (running.value) return
  const args = collect()
  if (!args) return
  running.value = true
  result.value = null
  codeLine.value = ""
  const asked = props.name
  try {
    if (props.dirty && !(await props.save())) return
    const answer = await moduleAPI.tryTool(asked, { args, pwd: folder.value.trim() })
    if (asked !== props.name) return
    codeLine.value = (answer.line && props.source.split("\n")[answer.line - 1]?.trim()) || ""
    result.value = answer
  } catch (err) {
    result.value = { ok: false, error: err?.message || String(err) }
  } finally {
    running.value = false
  }
}

// The folder a new session would work in.
onMounted(async () => {
  if (folder.value) return
  const info = await configAPI.getServerInfo({ onNode: "_host" }).catch(() => null)
  folder.value ||= info?.workdir || info?.cwd || ""
})

watch(
  () => props.name,
  () => {
    typed.value = {}
    wrong.value = {}
    result.value = null
    codeLine.value = ""
  },
)
</script>
