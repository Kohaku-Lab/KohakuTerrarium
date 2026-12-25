<template>
  <div class="flex flex-col" data-test="model-editor">
    <div class="flex flex-col gap-5" data-editor-body>
      <header class="flex items-start gap-3 flex-wrap">
        <div class="flex-1 min-w-48" :class="usable && !uses.includes('default') && 'tight:basis-full'">
          <div class="flex items-center gap-2 flex-wrap">
            <h3 v-if="!saved || !isCompact" class="kt-text-title font-semibold text-warm-800 dark:text-warm-100 [overflow-wrap:anywhere]">{{ saved ? form.name : t("settings.models.newModel") }}</h3>
            <span v-if="uses.includes('default')" class="chip-aqua" data-default-tag>{{ t("settings.models.isDefault") }}</span>
            <span v-if="uses.includes('compaction')" class="chip-aqua">{{ t("settings.models.forCompaction") }}</span>
            <span v-if="mark" class="chip-warm" :data-model-mark="mark">{{ t(`settings.models.mark.${mark}`) }}</span>
          </div>
          <p v-if="saved" class="mt-1 kt-text-caption text-warm-500 [overflow-wrap:anywhere]">{{ [backendLabel(form.provider), preset.model].join(" · ") }}<ModelPrice :known="known" @give="givePrice" /></p>
        </div>
        <div v-if="saved" class="flex items-center gap-2 flex-wrap">
          <KButton v-if="usable && !uses.includes('default')" size="sm" :title="t('settings.models.setDefaultHint')" data-control="model.default" data-action="set-default" @click="emit('use', 'default')">{{ t("settings.models.setAsDefault") }}</KButton>
          <ModelMenu :model="preset" :uses="uses" :usable="usable" @use="(kind) => emit('use', kind)" @duplicate="emit('clone', preset)" @remove="emit('delete', preset)" />
        </div>
      </header>

      <p v-if="saved && preset.provider_missing" class="m-0 kt-text-body text-amber-shadow dark:text-amber-light" role="status" data-provider-gone>{{ t("deleteProvider.gone", { name: preset.provider }) }}</p>
      <div v-else-if="saved && !usable" class="kt-v2-card px-4 py-3 flex items-center gap-3 flex-wrap" role="status" data-locked>
        <p class="flex-1 min-w-48 m-0 kt-text-body text-warm-700 dark:text-warm-200">{{ t(signIn ? "settings.models.needsSignIn" : "settings.models.needsKey", { name: backendLabel(form.provider) }) }}</p>
        <KButton size="sm" @click="emit('configure', form.provider)">{{ t(signIn ? "settings.models.signIn" : "settings.models.addKey") }}</KButton>
      </div>

      <SettingsGroup v-if="!saved" :title="t('settings.models.section.model')">
        <ModelIdentity v-model:model="form.model" v-model:name="form.name" :provider="form.provider" :backends="backends" :provider-label="backendLabel" @provider="changeProvider" />
      </SettingsGroup>

      <SettingsGroup :title="t('settings.models.usual.title')" :description="saved ? `${t('settings.models.usual.hint')} ${t('settings.models.fromWhen')}` : t('settings.models.usual.hint')">
        <SettingsRow v-for="{ group, chosen, silent } in usual" :key="group.name" :title="groupTitle(group.name)" wraps :data-usual="group.name">
          <Segments :model-value="chosen" :options="[...(silent ? [] : [{ id: '', label: t('settings.models.usual.none') }]), ...group.options.map((option) => ({ id: option.name, label: option.name }))]" :label="groupTitle(group.name)" @update:model-value="pickUsual(group, $event)" />
        </SettingsRow>
        <SettingsRow wraps :title="t('settings.models.field.context')" :hint="contextWindow ? t('settings.models.contextWindow', { size: formatContext(contextWindow) }) : ''" :status="contextOver ? t('settings.models.contextOver', { size: formatContext(contextWindow) }) : ''" tone="warn">
          <el-input-number v-model="form.max_context" size="small" :min="1024" :step="1024" :precision="0" controls-position="right" class="!w-36" :aria-label="t('settings.models.field.context')" data-field="max_context" @change="(value) => keepNumber('max_context', value)" />
        </SettingsRow>
        <SettingsRow v-if="sends('max_output')" wraps :title="t('settings.models.field.output')">
          <el-input-number v-model="form.max_output" size="small" :min="1" :step="1024" :precision="0" controls-position="right" class="!w-36" :aria-label="t('settings.models.field.output')" data-field="max_output" @change="(value) => keepNumber('max_output', value)" />
        </SettingsRow>
      </SettingsGroup>

      <p v-if="startsWith" class="m-0 kt-text-caption text-warm-500" data-starts-with>{{ t("settings.models.startsWith", { options: startsWith }) }}</p>

      <button type="button" class="self-start flex items-center gap-1.5 kt-text-body text-warm-600 dark:text-warm-300 hover:text-warm-800 dark:hover:text-warm-100" :aria-expanded="advancedOpen" data-all-settings @click="advancedOpen = !advancedOpen"><span :class="advancedOpen ? 'i-carbon-chevron-up' : 'i-carbon-chevron-down'" />{{ t("settings.models.allSettings") }}</button>
      <template v-if="advancedOpen">
        <SettingsGroup v-if="saved && !preset.built_in" :title="t('settings.models.section.model')">
          <ModelIdentity v-model:model="form.model" v-model:name="form.name" :provider="form.provider" :backends="backends" :provider-label="backendLabel" named @provider="changeProvider" />
        </SettingsGroup>

        <SettingsGroup :title="t('settings.models.section.defaults')" :description="t('settings.models.section.defaultsHint')">
          <div class="p-4 grid gap-3 grid-cols-[repeat(auto-fit,minmax(10rem,1fr))] tight:grid-cols-1">
            <label v-if="sends('temperature')" class="flex flex-col gap-1" data-field="temperature">
              <span :class="LABEL">{{ t("settings.models.field.temperature") }}</span>
              <el-input-number v-model="form.temperature" size="small" :min="0" :max="2" :step="0.1" :precision="2" controls-position="right" class="!w-full" :placeholder="t('settings.models.field.apiDefault')" />
            </label>
            <label v-if="sends('reasoning_effort')" class="flex flex-col gap-1" data-field="reasoning_effort">
              <span :class="LABEL">{{ t("settings.models.field.effort") }}</span>
              <el-input v-model="form.reasoning_effort" size="small" placeholder="low / medium / high" />
            </label>
            <label v-if="sends('service_tier')" class="flex flex-col gap-1" data-field="service_tier">
              <span :class="LABEL">{{ t("settings.models.field.tier") }}</span>
              <el-input v-model="form.service_tier" size="small" placeholder="default / priority / flex" />
            </label>
            <TakesField v-model="form.takes" />
            <ApiDialectField v-if="isOpenAIBackend(form.provider)" v-model="form.api_dialect" :effective="effectiveDialect" inherit />
          </div>
        </SettingsGroup>

        <PriceFields v-model="form.price" :known="known" :place="saved ? pricePlace(presetKey(preset)) : undefined" />

        <VariationEditor v-model:groups="form.variation_groups" :base="previewBase" :sends="sends" :provider="form.provider" :name="form.name" />

        <SettingsGroup title="extra_body" :description="t('settings.models.advancedHint')">
          <template #action>
            <KButton size="sm" variant="ghost" @click="formatExtraBody">{{ t("settings.models.format") }}</KButton>
          </template>
          <div class="p-4 flex flex-col gap-1">
            <el-input :aria-label="'extra_body'" v-model="form.extra_body" type="textarea" :autosize="{ minRows: 4, maxRows: 16 }" placeholder='{"reasoning":{"enabled":true,"effort":"high"}}' class="font-mono" data-field="extra_body" />
            <p v-if="extraBodyError" class="kt-text-caption text-coral font-mono">{{ extraBodyError }}</p>
          </div>
        </SettingsGroup>
      </template>
    </div>

    <footer v-if="!saved || dirty" class="kt-v2-canvas kt-v2-line sticky bottom-0 mt-5 py-3 flex items-center gap-2 border-t" data-editor-footer>
      <KButton variant="primary" :disabled="!canSave" data-control="model.save" data-action="save" @click="save">{{ saved ? t("common.save") : t("settings.models.create") }}</KButton>
      <KButton variant="ghost" data-action="cancel" @click="saved ? load(preset) : emit('cancel')">{{ saved ? t("settings.models.discard") : t("common.cancel") }}</KButton>
      <span v-if="saveHint" class="kt-text-caption text-warm-500">{{ saveHint }}</span>
    </footer>
  </div>
</template>

<script setup>
import { computed, nextTick, reactive, ref, shallowRef, watch } from "vue"

import Segments from "@/design/choice/Segments.vue"
import KButton from "@/design/ActionButton.vue"
import ApiDialectField from "@/features/settings/providers/ApiDialectField.vue"
import ModelMenu from "@/features/settings/models/list/ModelMenu.vue"
import ModelIdentity from "@/features/settings/models/ModelIdentity.vue"
import ModelPrice from "@/features/settings/models/ModelPrice.vue"
import PriceFields from "@/features/settings/models/PriceFields.vue"
import TakesField from "@/features/settings/models/TakesField.vue"
import VariationEditor from "@/features/settings/models/VariationEditor.vue"
import { deserializeGroups, isBlocking, serializeGroups, validateGroups } from "@/features/settings/models/variationModel"
import { isWholePrice, priceFields, priceOf, pricePlace } from "@/features/settings/models/ownPrice"
import { markOf, presetKey } from "@/features/settings/models/presetModel"
import { canBeUsual, chooseUsual, usualOption } from "@/features/settings/models/usualOption"
import { providerName, signsIn } from "@/features/models/inventory/providerName"
import SettingsGroup from "@/design/settings/SettingsGroup.vue"
import SettingsRow from "@/design/settings/SettingsRow.vue"
import { exceedsWindow, formatContext, parseContext } from "@/features/models/inventory/contextLength"
import { revealAnchor } from "@/features/settings/store/settingsNav"
import { useModelPrices } from "@/platform/cost/modelPrice"
import { useDensity } from "@/platform/device/useDensity"
import { useI18n } from "@/platform/i18n/i18n"

/**
 * One model: what it usually does, kept as soon as it is chosen, and behind "All settings"
 * its fields, variation groups and raw `extra_body`, kept with Save. A built-in model that is
 * changed is saved as the user's own of the same name.
 */
const props = defineProps({
  preset: { type: Object, default: null },
  backends: { type: Array, default: () => [] },
  mode: { type: String, default: "new" }, // "new" | "edit"
  uses: { type: Array, default: () => [] }, // "default" | "compaction"
  startsWith: { type: String, default: "" }, // the options it has as the default model
})
const emit = defineEmits(["save", "cancel", "clone", "delete", "use", "configure"])

const { t } = useI18n()
// On a phone the bar of the page says the name.
const { isCompact } = useDensity()
const LABEL = "kt-text-caption text-warm-500"
const KNOWN_GROUPS = ["reasoning", "effort", "speed", "mode", "thinking", "cache"]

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
  takes: null,
  price: priceFields(null),
  extra_body: "{}",
  variation_groups: [],
})
const advancedOpen = ref(false)
// The model's known window: shown as a hint and a warning, never as a cap.
const contextWindow = ref(null)
const contextOver = computed(() => exceedsWindow(form.max_context, contextWindow.value))

// A "new" editor holds an unsaved copy, which can be neither the default nor cloned.
const saved = computed(() => props.mode !== "new")
const prices = useModelPrices(() => (saved.value ? [presetKey(props.preset)] : []))
const known = computed(() => (saved.value ? (prices(presetKey(props.preset)) ?? null) : null))

/** Show the fields of the price. */
async function givePrice() {
  advancedOpen.value = true
  await nextTick()
  revealAnchor(pricePlace(presetKey(props.preset)))
}
defineExpose({ givePrice })

const usable = computed(() => props.preset?.available !== false)
const mark = computed(() => (saved.value ? markOf(props.preset) : ""))
const backendOf = (provider) => props.backends.find((backend) => backend.name === provider)
const signIn = computed(() => signsIn(backendOf(form.provider)))

const effectiveDialect = computed(() => (saved.value && props.preset?.provider === form.provider ? props.preset?.effective_api_dialect : null))

function backendType(provider) {
  return backendOf(provider)?.backend_type
}

function isOpenAIBackend(provider) {
  return backendType(provider) === "openai"
}

/** Whether a request to the chosen provider carries `field`. */
function sends(field) {
  return backendOf(form.provider)?.model_fields?.includes(field) ?? true
}

function changeProvider(provider) {
  if (!isOpenAIBackend(form.provider) || !isOpenAIBackend(provider)) form.api_dialect = null
  form.provider = provider
}

const backendLabel = (name) => providerName(name, backendOf(name)?.built_in !== false, backendOf(name)?.title)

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

const pricedWhole = computed(() => isWholePrice(form.price))

const canSave = computed(() => !!form.model && !!form.provider && !extraBodyError.value && !variationErrors.value.length && pricedWhole.value)

const saveHint = computed(() => {
  if (!form.model) return t("settings.models.need.model")
  if (!form.provider) return t("settings.models.need.provider")
  if (extraBodyError.value) return t("settings.models.need.extraBody")
  if (variationErrors.value.length) return t("settings.models.need.variations")
  if (!pricedWhole.value) return t("settings.models.need.price")
  return ""
})

const previewBase = computed(() => {
  let extra = {}
  try {
    extra = form.extra_body ? JSON.parse(form.extra_body) : {}
  } catch {
    extra = {}
  }
  const base = { model: form.model, provider: form.provider, max_context: form.max_context }
  const given = (value) => value !== null && value !== undefined && value !== ""
  for (const field of ["max_output", "temperature", "reasoning_effort", "service_tier"]) if (sends(field) && given(form[field])) base[field] = form[field]
  if (extra && Object.keys(extra).length) base.extra_body = extra
  return base
})

/** What the form shows of a preset nobody has changed here. */
function fieldsOf(preset) {
  const provider = preset?.provider || (props.backends.find((backend) => backend.available) || props.backends[0])?.name || ""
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
    takes: preset?.takes ?? null,
    price: priceFields(preset?.price),
    extra_body: JSON.stringify(preset?.extra_body || {}, null, 2),
    variation_groups: deserializeGroups(preset?.variation_groups),
  }
}

/** Each field as text, to tell what was typed; which knobs are expanded does not count. */
function textOf(fields) {
  const text = (value) => JSON.stringify(value, (key, item) => (key === "open" ? undefined : item))
  return Object.fromEntries(Object.entries(fields).map(([key, value]) => [key, text(value)]))
}

const shown = shallowRef({}) // the open preset as it was last read
let sent = null // the form as it was last saved, and what the server got of it

function load(preset) {
  const fields = fieldsOf(preset)
  Object.assign(form, fields)
  contextWindow.value = parseContext(preset?.context_window)
  shown.value = textOf(fields)
  sent = null
}

/** Show the open preset as it is now, except for the fields that hold something not saved yet. */
function follow(preset) {
  const fields = fieldsOf(preset)
  const now = textOf(form)
  const read = textOf(payloadOf(fields))
  for (const key of Object.keys(fields)) {
    const saved = sent?.text[key] === now[key] && sent.payload[key] === read[key]
    if (now[key] === shown.value[key] || saved) form[key] = fields[key]
  }
  contextWindow.value = parseContext(preset.context_window)
  shown.value = textOf(fields)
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
    name: fields.name || fields.model,
    model: fields.model,
    provider: fields.provider,
    max_context: fields.max_context,
    max_output: fields.max_output,
    temperature: fields.temperature,
    reasoning_effort: fields.reasoning_effort,
    service_tier: fields.service_tier,
    takes: fields.takes,
    price: priceOf(fields.price),
    extra_body: fields.extra_body ? JSON.parse(fields.extra_body) : {},
    variation_groups: serializeGroups(fields.variation_groups),
    ...(isOpenAIBackend(fields.provider) ? { api_dialect: fields.api_dialect } : {}),
  }
}

const dirty = computed(() => {
  const now = textOf(form)
  return Object.keys(now).some((key) => now[key] !== shown.value[key])
})

const usual = computed(() => {
  const fields = saved.value ? fieldsOf(props.preset) : form
  return fields.variation_groups.filter(canBeUsual).map((group) => ({
    group,
    chosen: usualOption(fields, group),
    // an option that changes nothing already says "as the model does"
    silent: group.options.some((option) => option.name && !option.patches.length),
  }))
})

/** Keep `change`, fields or a function on them, at once and without what is typed below it. */
function keep(change) {
  if (!saved.value) return typeof change === "function" ? change(form) : undefined
  const fields = fieldsOf(props.preset)
  const before = JSON.stringify(fields)
  if (typeof change === "function") change(fields)
  else Object.assign(fields, change)
  if (JSON.stringify(fields) !== before) emit("save", payloadOf(fields))
}

/** Keep a length; an emptied field goes back to what is saved. */
function keepNumber(field, value) {
  if (value) keep({ [field]: value })
  else form[field] = fieldsOf(props.preset)[field]
}

const pickUsual = (group, name) => keep((fields) => chooseUsual(fields, group, name))
const groupTitle = (name) => (KNOWN_GROUPS.includes(name) ? t(`settings.models.usual.${name}`) : name)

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
