<template>
  <div class="h-full min-h-0 flex flex-col" data-test="model-editor">
    <div class="flex-1 min-h-0 overflow-y-auto p-5 max-md:p-3 flex flex-col gap-5" data-editor-body>
      <header class="flex items-start gap-3 flex-wrap">
        <div class="flex-1 min-w-0 max-md:basis-full">
          <div class="flex items-center gap-2 flex-wrap">
            <h3 class="text-lg font-semibold text-warm-800 dark:text-warm-100 [overflow-wrap:anywhere]">{{ headerTitle }}</h3>
            <span v-if="builtin" class="chip-warm">{{ t("settings.models.builtin") }}</span>
            <span v-else-if="editing" class="chip-iolite">{{ t("settings.models.user") }}</span>
            <span v-else class="chip-amber">{{ t("settings.models.unsaved") }}</span>
            <span v-if="saved && preset?.is_default" class="chip-aqua" data-default-tag>{{ t("settings.models.isDefault") }}</span>
          </div>
          <p v-if="builtin" class="mt-1 kt-text-caption text-warm-500">{{ t("settings.models.builtinHint") }}</p>
        </div>
        <div class="flex items-center gap-2 flex-wrap">
          <KButton v-if="saved && !preset?.is_default" size="sm" :title="t('settings.models.setDefaultHint')" data-control="model.default" data-action="set-default" @click="emit('set-default', preset)"><span class="i-carbon-checkmark" />{{ t("settings.models.setAsDefault") }}</KButton>
          <KButton v-if="saved" size="sm" variant="primary" data-action="clone" @click="emit('clone', preset)"><span class="i-carbon-copy" />{{ t("settings.models.clone") }}</KButton>
          <KButton v-if="editing" size="sm" variant="ghost" data-action="delete" @click="emit('delete', preset)"><span class="i-carbon-trash-can text-coral" />{{ t("common.delete") }}</KButton>
        </div>
      </header>
      <p v-if="saved && preset?.provider_missing" class="m-0 kt-text-caption text-amber-shadow dark:text-amber-light" role="status" data-provider-gone>{{ t("deleteProvider.gone", { name: preset.provider }) }}</p>

      <SettingsGroup :title="t('settings.models.section.model')">
        <div class="p-4 grid gap-3 grid-cols-[repeat(auto-fit,minmax(10rem,1fr))] max-md:grid-cols-1">
          <label class="flex flex-col gap-1" data-control="model.name">
            <span :class="LABEL">{{ t("settings.models.field.name") }}</span>
            <el-input v-model="form.name" size="small" :disabled="builtin || editing" placeholder="my-model" data-field="name" />
          </label>
          <label class="flex flex-col gap-1" data-control="model.id">
            <span :class="LABEL">{{ t("settings.models.field.model") }}</span>
            <el-input v-model="form.model" size="small" :disabled="builtin" placeholder="gpt-5.6" data-field="model" />
          </label>
          <label class="flex flex-col gap-1" data-control="model.provider">
            <span :class="LABEL">{{ t("settings.models.field.provider") }}</span>
            <el-select :model-value="form.provider" size="small" class="w-full" :disabled="builtin" :placeholder="t('settings.models.field.providerPlaceholder')" data-field="provider" @update:model-value="changeProvider">
              <el-option v-for="backend in backends" :key="backend.name" :value="backend.name" :label="backendLabel(backend)" />
            </el-select>
          </label>
          <ApiDialectField v-if="isOpenAIBackend(form.provider)" v-model="form.api_dialect" :effective="effectiveDialect" :disabled="builtin" inherit />
          <label class="flex flex-col gap-1">
            <span :class="LABEL">{{ t("settings.models.field.context") }}</span>
            <el-input-number v-model="form.max_context" size="small" :min="1024" :step="1024" :disabled="builtin" controls-position="right" class="!w-full" data-field="max_context" />
            <span v-if="contextWindow" class="kt-text-caption" :class="contextOver ? 'text-amber' : 'text-warm-500'" data-context-window>{{ t("settings.models.contextWindow", { size: formatContext(contextWindow) }) }}</span>
          </label>
          <label class="flex flex-col gap-1">
            <span :class="LABEL">{{ t("settings.models.field.output") }}</span>
            <el-input-number v-model="form.max_output" size="small" :min="1" :step="1024" :disabled="builtin" controls-position="right" class="!w-full" data-field="max_output" />
          </label>
        </div>
        <div v-if="contextOver" class="px-4 pb-4">
          <el-alert type="warning" :closable="false" show-icon :title="t('settings.models.contextOver', { size: formatContext(contextWindow) })" data-context-warning />
        </div>
      </SettingsGroup>

      <SettingsGroup :title="t('settings.models.section.defaults')" :description="t('settings.models.section.defaultsHint')">
        <div class="p-4 grid gap-3 grid-cols-[repeat(auto-fit,minmax(10rem,1fr))] max-md:grid-cols-1">
          <label class="flex flex-col gap-1">
            <span :class="LABEL">{{ t("settings.models.field.temperature") }}</span>
            <el-input-number v-model="form.temperature" size="small" :min="0" :max="2" :step="0.1" :precision="2" :disabled="builtin" controls-position="right" class="!w-full" :placeholder="t('settings.models.field.apiDefault')" />
          </label>
          <label class="flex flex-col gap-1">
            <span :class="LABEL">{{ t("settings.models.field.effort") }}</span>
            <el-input v-model="form.reasoning_effort" size="small" :disabled="builtin" placeholder="low / medium / high" />
          </label>
          <label class="flex flex-col gap-1">
            <span :class="LABEL">{{ t("settings.models.field.tier") }}</span>
            <el-input v-model="form.service_tier" size="small" :disabled="builtin" placeholder="default / priority / flex" />
          </label>
        </div>
      </SettingsGroup>

      <VariationEditor v-model:groups="form.variation_groups" :base="previewBase" :provider="form.provider" :name="form.name" :readonly="builtin" />

      <SettingsGroup :title="t('settings.models.section.advanced')">
        <template #action>
          <KButton size="sm" variant="ghost" :aria-expanded="advancedOpen" @click="advancedOpen = !advancedOpen">{{ advancedOpen ? t("software.advanced.hide") : t("software.advanced.show") }}<span :class="advancedOpen ? 'i-carbon-chevron-up' : 'i-carbon-chevron-down'" /></KButton>
        </template>
        <SettingsRow v-if="!advancedOpen" :title="t('settings.models.advancedHint')" />
        <div v-else class="p-4 flex flex-col gap-1">
          <div class="flex items-center justify-between">
            <span :class="LABEL">extra_body (JSON)</span>
            <KButton size="sm" variant="ghost" :disabled="builtin" @click="formatExtraBody">{{ t("settings.models.format") }}</KButton>
          </div>
          <el-input v-model="form.extra_body" type="textarea" :autosize="{ minRows: 4, maxRows: 16 }" :disabled="builtin" placeholder='{"reasoning":{"enabled":true,"effort":"high"}}' class="font-mono" data-field="extra_body" />
          <p v-if="extraBodyError" class="kt-text-caption text-coral font-mono">{{ extraBodyError }}</p>
        </div>
      </SettingsGroup>
    </div>

    <footer v-if="!builtin" class="kt-v2-panel kt-v2-line shrink-0 px-5 max-md:px-3 py-3 flex items-center gap-2 border-t" data-editor-footer>
      <KButton variant="primary" :disabled="!canSave" data-control="model.save" data-action="save" @click="save">{{ editing ? t("settings.models.update") : t("settings.models.create") }}</KButton>
      <KButton variant="ghost" @click="emit('cancel')">{{ t("common.cancel") }}</KButton>
      <span v-if="saveHint" class="kt-text-caption text-warm-500">{{ saveHint }}</span>
    </footer>
  </div>
</template>

<script setup>
import { computed, reactive, ref, watch } from "vue"

import KButton from "@/design/ActionButton.vue"
import ApiDialectField from "@/features/settings/providers/ApiDialectField.vue"
import VariationEditor from "@/features/settings/models/VariationEditor.vue"
import { deserializeGroups, isBlocking, serializeGroups, validateGroups } from "@/features/settings/models/variationModel"
import { presetKey } from "@/features/settings/models/presetModel"
import SettingsGroup from "@/design/settings/SettingsGroup.vue"
import SettingsRow from "@/design/settings/SettingsRow.vue"
import { exceedsWindow, formatContext, parseContext } from "@/features/models/inventory/contextLength"
import { useI18n } from "@/platform/i18n/i18n"

/** Edits one preset: model fields, defaults, variation groups and raw `extra_body`. Built-ins open read-only. */
const props = defineProps({
  preset: { type: Object, default: null },
  backends: { type: Array, default: () => [] },
  mode: { type: String, default: "new" }, // "new" | "edit" | "view"
})
const emit = defineEmits(["save", "cancel", "clone", "delete", "set-default"])

const { t } = useI18n()
const LABEL = "kt-text-caption text-warm-500"

const form = reactive({
  name: "",
  model: "",
  provider: "",
  api_dialect: null,
  max_context: 128000,
  max_output: 16384,
  temperature: null,
  reasoning_effort: "",
  service_tier: "",
  extra_body: "{}",
  variation_groups: [],
})
const advancedOpen = ref(false)
// The model's known window: shown as a hint and a warning, never as a cap.
const contextWindow = ref(null)
const contextOver = computed(() => exceedsWindow(form.max_context, contextWindow.value))

const builtin = computed(() => props.mode === "view")
const editing = computed(() => props.mode === "edit")
// A "new" editor holds an unsaved copy, which can be neither the default nor cloned.
const saved = computed(() => props.mode !== "new")
const headerTitle = computed(() => form.name || t("settings.models.newPreset"))

const effectiveDialect = computed(() => (saved.value && props.preset?.provider === form.provider ? props.preset?.effective_api_dialect : null))

function backendType(provider) {
  return props.backends.find((backend) => backend.name === provider)?.backend_type
}

function isOpenAIBackend(provider) {
  return backendType(provider) === "openai"
}

function changeProvider(provider) {
  if (!isOpenAIBackend(form.provider) || !isOpenAIBackend(provider)) form.api_dialect = null
  form.provider = provider
}

function backendLabel(backend) {
  const parts = [backend.name]
  if (backend.backend_type) parts.push(`[${backend.backend_type}]`)
  if (backend.available === false) parts.push(`· ${t("settings.models.noKey")}`)
  return parts.join(" ")
}

const extraBodyError = computed(() => {
  if (!form.extra_body?.trim()) return ""
  try {
    const parsed = JSON.parse(form.extra_body)
    if (parsed === null || typeof parsed !== "object" || Array.isArray(parsed)) return t("settings.models.extraBodyObject")
    return ""
  } catch (err) {
    return t("settings.models.extraBodyInvalid", { message: err.message })
  }
})

const variationErrors = computed(() => validateGroups(form.variation_groups).filter(isBlocking))

const canSave = computed(() => !!form.name && !!form.model && !!form.provider && !extraBodyError.value && !variationErrors.value.length)

const saveHint = computed(() => {
  if (!form.name) return t("settings.models.need.name")
  if (!form.model) return t("settings.models.need.model")
  if (!form.provider) return t("settings.models.need.provider")
  if (extraBodyError.value) return t("settings.models.need.extraBody")
  if (variationErrors.value.length) return t("settings.models.need.variations")
  return ""
})

const previewBase = computed(() => {
  let extra = {}
  try {
    extra = form.extra_body ? JSON.parse(form.extra_body) : {}
  } catch {
    extra = {}
  }
  const base = { model: form.model, provider: form.provider, max_context: form.max_context, max_output: form.max_output }
  if (form.temperature !== null && form.temperature !== undefined) base.temperature = form.temperature
  if (form.reasoning_effort) base.reasoning_effort = form.reasoning_effort
  if (form.service_tier) base.service_tier = form.service_tier
  if (extra && Object.keys(extra).length) base.extra_body = extra
  return base
})

/** What the form shows of a preset nobody has changed here. */
function fieldsOf(preset) {
  const provider = preset?.provider || props.backends?.[0]?.name || ""
  const type = backendType(provider)
  return {
    name: preset?.name || "",
    model: preset?.model || "",
    provider,
    api_dialect: !type || type === "openai" ? (preset?.api_dialect ?? null) : null,
    max_context: preset?.max_context || 128000,
    max_output: preset?.max_output || 16384,
    temperature: preset?.temperature ?? null,
    reasoning_effort: preset?.reasoning_effort || "",
    service_tier: preset?.service_tier || "",
    extra_body: JSON.stringify(preset?.extra_body || {}, null, 2),
    variation_groups: deserializeGroups(preset?.variation_groups),
  }
}

/** Each field as text, to tell what was typed; which knobs are expanded does not count. */
function textOf(fields) {
  const text = (value) => JSON.stringify(value, (key, item) => (key === "open" ? undefined : item))
  return Object.fromEntries(Object.entries(fields).map(([key, value]) => [key, text(value)]))
}

let shown = {} // the open preset as it was last read
let sent = null // the form as it was last saved, and what the server got of it

function load(preset) {
  const fields = fieldsOf(preset)
  Object.assign(form, fields)
  contextWindow.value = parseContext(preset?.context_window)
  advancedOpen.value = Object.keys(preset?.extra_body || {}).length > 0
  shown = textOf(fields)
  sent = null
}

/** Show the open preset as it is now, except for the fields that hold something not saved yet. */
function follow(preset) {
  const fields = fieldsOf(preset)
  const now = textOf(form)
  const read = textOf(payloadOf(fields))
  for (const key of Object.keys(fields)) {
    const saved = sent?.text[key] === now[key] && sent.payload[key] === read[key]
    if (now[key] === shown[key] || saved) form[key] = fields[key]
  }
  contextWindow.value = parseContext(preset.context_window)
  shown = textOf(fields)
}

function formatExtraBody() {
  try {
    form.extra_body = JSON.stringify(JSON.parse(form.extra_body || "{}"), null, 2)
  } catch {
    // Left as typed; the error line says what is wrong.
  }
}

function payloadOf(fields) {
  return {
    name: fields.name,
    model: fields.model,
    provider: fields.provider,
    max_context: fields.max_context,
    max_output: fields.max_output,
    temperature: fields.temperature,
    reasoning_effort: fields.reasoning_effort,
    service_tier: fields.service_tier,
    extra_body: fields.extra_body ? JSON.parse(fields.extra_body) : {},
    variation_groups: serializeGroups(fields.variation_groups),
    ...(isOpenAIBackend(fields.provider) ? { api_dialect: fields.api_dialect } : {}),
  }
}

function save() {
  if (!canSave.value) return
  const payload = payloadOf(form)
  sent = { text: textOf(form), payload: textOf(payload) }
  emit("save", payload)
}

watch(
  () => [props.preset, props.mode],
  ([preset, mode], [before, modeBefore] = []) => {
    if (preset === before) return
    const again = mode === "edit" && modeBefore === "edit" && presetKey(preset) === presetKey(before)
    if (again) follow(preset)
    else load(preset)
  },
  { immediate: true },
)
</script>
