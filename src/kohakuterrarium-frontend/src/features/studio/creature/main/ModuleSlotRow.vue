<template>
  <div class="border border-transparent hover:border-warm-200 dark:hover:border-warm-800 rounded transition-colors">
    <!-- Compact row -->
    <div :class="['group flex items-center gap-2 px-2 py-1.5 [@media(pointer:coarse)]:py-0 rounded cursor-default', expanded && !inherited ? 'bg-warm-100/60 dark:bg-warm-800/60' : 'hover:bg-warm-200/60 dark:hover:bg-warm-800/60']">
      <button v-if="!inherited" class="shrink-0 w-4 h-4 inline-flex items-center justify-center text-warm-500 hover:text-warm-700 dark:hover:text-warm-300" :title="expanded ? t('studio.creature.modules.collapse') : t('studio.creature.modules.expand')" @click.stop="expanded = !expanded">
        <div :class="[expanded ? 'i-carbon-chevron-down' : 'i-carbon-chevron-right', 'kt-text-caption']" />
      </button>
      <span v-else class="shrink-0 w-4" aria-hidden="true" />

      <div :class="[kindIcon, 'kt-text-body shrink-0', kindInk]" :title="t(`studioApp.kind.${kind}s.noun`)" />
      <span class="shrink-0 max-w-[45%] kt-text-body text-warm-800 dark:text-warm-200 truncate" :class="label && label !== name ? '' : 'font-mono'" :title="name">{{ label || name }}</span>
      <span class="flex-1 min-w-0 kt-text-caption text-warm-500 truncate" :title="description">{{ description }}</span>

      <span v-if="inherited" class="kt-text-micro px-2 py-0.5 rounded-full bg-warm-200/60 dark:bg-warm-800 text-warm-500" :title="t('studio.creature.modules.inheritedFrom')">{{ t("studio.creature.modules.inherited") }}</span>
      <span v-else-if="!own && type !== 'builtin' && type !== 'trigger'" class="kt-text-micro px-2 py-0.5 rounded-full bg-warm-200/60 dark:bg-warm-800 text-warm-500">
        {{ type }}
      </span>

      <button v-if="own" type="button" class="shrink-0 px-1.5 kt-text-caption text-iolite dark:text-iolite-light hover:underline" :data-test="`slot-open-${name}`" @click.stop="$emit('open')">{{ t("studioApp.creature.openModule") }}</button>
      <button v-if="!inherited" class="w-9 h-9 sm:w-6 sm:h-6 inline-flex items-center justify-center rounded text-warm-500 hover:bg-coral/20 hover:text-coral hover-only-action" :title="t('studio.creature.modules.remove')" @click.stop="$emit('remove')">
        <div class="i-carbon-close kt-text-emphasis sm:kt-text-body" />
      </button>
      <button v-else class="w-9 h-9 sm:w-6 sm:h-6 inline-flex items-center justify-center rounded text-warm-500 hover:bg-iolite/15 hover:text-iolite hover-only-action" :title="t('studio.creature.modules.convertOverride')" data-test="slot-override" @click.stop="$emit('override')">
        <div class="i-carbon-edit kt-text-emphasis sm:kt-text-body" />
      </button>
    </div>

    <!-- Expanded panel -->
    <div v-if="expanded && !inherited" class="ml-4 mr-1 mb-1 border-l-2 border-iolite/30 pl-3 py-2 flex flex-col gap-2">
      <!-- Custom-type: module + class inputs -->
      <div v-if="!own && (type === 'custom' || type === 'package')" class="grid grid-cols-1 sm:grid-cols-2 gap-2">
        <KField :label="t('studio.moduleOptions.module')">
          <KInput :model-value="entry.module || ''" placeholder="./custom/my_tool.py" @update:model-value="emitTopLevel('module', $event || undefined)" />
        </KField>
        <KField :label="t('studio.moduleOptions.className')">
          <KInput :model-value="classValue" placeholder="MyTool" @update:model-value="emitTopLevel('class', $event || undefined)" />
        </KField>
      </div>

      <!-- Plugin of KT or of a package: the form of the settings. -->
      <ModuleEditForm v-if="declared" part-of-draft :name="name" :schema="declared" :values="formValues" :presentation="presentation" :submit-fn="take" data-test="slot-options" @applied="formValues = $event.options" />

      <!-- Plugin with a free-form options=dict param: render ONE JSON
           editor that writes to entry.options wholesale. -->
      <template v-else-if="isPluginOptionsBlob">
        <KField :label="t('studio.plugin.optionsLabel')" :hint="t('studio.plugin.optionsHint')">
          <textarea :value="optionsBlobText" rows="5" class="w-full px-2.5 py-1.5 rounded-md kt-text-code font-mono bg-warm-50 dark:bg-warm-950 border border-warm-200 dark:border-warm-700 focus:outline-none focus:border-iolite resize-y" :placeholder="`{\n  &quot;budget_usd&quot;: 5.0\n}`" @change="onOptionsBlobChange" />
        </KField>
        <div v-if="optionsBlobError" class="kt-text-caption text-coral -mt-1">
          {{ optionsBlobError }}
        </div>
      </template>

      <!-- Regular schema-driven form -->
      <template v-else>
        <div v-if="schemaLoading" class="kt-text-caption text-warm-500">
          {{ t("studio.common.loading") }}
        </div>
        <div v-else-if="schemaError" class="kt-text-caption text-coral">
          {{ schemaError }}
        </div>
        <div v-else-if="!params.length" class="kt-text-caption text-warm-500 italic">
          {{ t("studio.schema.noOptions") }}
        </div>

        <SchemaFormField v-for="p in params" :key="p.name" :param="p" :model-value="readField(p.name)" @change="emitField(p.name, $event)" />
      </template>

      <div v-for="w in schemaWarnings" :key="w.code" class="kt-text-caption text-warm-500 italic flex items-center gap-1">
        <div class="i-carbon-information kt-text-caption" />
        {{ w.message }}
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed, ref, watch } from "vue"

import KField from "@/features/studio/common/KField.vue"
import KInput from "@/features/studio/common/KInput.vue"
import ModuleEditForm from "@/features/settings/modules/ModuleEditForm.vue"
import { modulePresentation } from "@/features/settings/modules/modulePresentation"
import { schemaAPI } from "@/features/studio/store/api"
import { useI18n } from "@/platform/i18n/i18n"

import SchemaFormField from "@/features/studio/common/SchemaFormField.vue"

const { t, locale } = useI18n()

const props = defineProps({
  kind: { type: String, required: true }, // tool | subagent | trigger | plugin
  name: { type: String, required: true },
  /** What it is called in the group it is part of. */
  label: { type: String, default: "" },
  type: { type: String, default: "builtin" },
  inherited: { type: Boolean, default: false },
  entry: { type: Object, default: () => ({}) },
  description: { type: String, default: "" },
  /** Whether it is a module of this workspace. */
  own: { type: Boolean, default: false },
})

const emit = defineEmits(["open", "remove", "patch", "override"])

const expanded = ref(false)

/** Top-level fields on the entry (module / class / name / type etc.)
 *  are written directly regardless of kind. */
function emitTopLevel(key, value) {
  emit("patch", key, value)
}

/** For plugins, schema fields map to `entry.options.<key>` (the plugin
 *  __init__ takes ``options: dict``). For every other kind, fields
 *  are top-level on the entry (per kt-biome YAML convention — core's
 *  _parse_tool_config hoists non-reserved top-level keys into the
 *  tool's options dict at load time). */
function emitField(key, value) {
  if (props.kind === "plugin") {
    emit("patch", `options.${key}`, value)
  } else {
    emit("patch", key, value)
  }
}

function readField(name) {
  if (props.kind === "plugin") return props.entry.options?.[name]
  return props.entry[name]
}

// Schema fetching
const schemaLoading = ref(false)
const schemaError = ref("")
const params = ref([])
const schemaWarnings = ref([])
/** The options the plugin itself declares, or null. */
const declared = ref(null)
const formValues = ref({})
let taken = ""

const presentation = (values) => modulePresentation({ type: "plugin", name: props.name, schema: declared.value }, values, t, locale.value)

/** Put what was changed in the form into the entry; an emptied option leaves it. */
async function take(_name, values) {
  const options = { ...props.entry.options }
  for (const [key, value] of Object.entries(values)) {
    if (value === null) delete options[key]
    else options[key] = value
    emitField(key, value ?? undefined)
  }
  taken = JSON.stringify(options)
  return {}
}

watch(
  () => JSON.stringify(props.entry.options || {}),
  (now) => {
    if (now === taken) return
    taken = ""
    formValues.value = { ...props.entry.options }
  },
  { immediate: true },
)

watch(
  () => [expanded.value, props.kind, props.type, props.entry?.module, props.entry?.class, props.entry?.class_name],
  async ([exp]) => {
    if (!exp || props.inherited) return
    await fetchSchema()
  },
  { immediate: false },
)

async function fetchSchema() {
  schemaLoading.value = true
  schemaError.value = ""
  try {
    const kindToApi = {
      tool: "tools",
      subagent: "subagents",
      trigger: "triggers",
      plugin: "plugins",
    }
    const res = await schemaAPI.moduleSchema({
      kind: kindToApi[props.kind] || props.kind,
      name: props.name,
      type: props.type || "builtin",
      module: props.entry.module || null,
      class_name: props.entry.class || props.entry.class_name || null,
    })
    declared.value = res?.schema || null
    params.value = res?.params || []
    schemaWarnings.value = res?.warnings || []
  } catch (e) {
    schemaError.value = e?.message || String(e)
    declared.value = null
    params.value = []
    schemaWarnings.value = []
  } finally {
    schemaLoading.value = false
  }
}

/** Plugins whose __init__ signature is ``(self, options: dict)`` —
 *  very common in kt-biome. The schema parser returns a single param
 *  named ``options`` with a dict type hint; that's indistinguishable
 *  from real nested options from the frontend's perspective.
 *
 *  Special-case: render ONE JSON editor that writes to the entry's
 *  ``options:`` dict wholesale, instead of writing to
 *  ``entry.options.options`` (which would be wrong). */
const isPluginOptionsBlob = computed(() => {
  if (props.kind !== "plugin") return false
  if (params.value.length !== 1) return false
  const p = params.value[0]
  if (p.name !== "options") return false
  const hint = (p.type_hint || "").toLowerCase()
  return hint.includes("dict") || hint === "" || hint.includes("any")
})

const optionsBlobError = ref("")
const optionsBlobText = computed(() => {
  const v = props.entry.options
  if (v == null) return ""
  try {
    return JSON.stringify(v, null, 2)
  } catch {
    return String(v)
  }
})

function onOptionsBlobChange(e) {
  const text = e.target.value.trim()
  if (!text) {
    optionsBlobError.value = ""
    emit("patch", "options", undefined)
    return
  }
  let parsed
  try {
    parsed = JSON.parse(text)
  } catch (err) {
    optionsBlobError.value = err.message
    return
  }
  if (typeof parsed !== "object" || Array.isArray(parsed) || parsed == null) {
    optionsBlobError.value = t("studio.plugin.optionsMustBeObject")
    return
  }
  optionsBlobError.value = ""
  emit("patch", "options", parsed)
}

const classValue = computed(() => props.entry.class ?? props.entry.class_name ?? "")

const kindIcon = computed(() => {
  switch (props.kind) {
    case "tool":
      return "i-carbon-tool-kit"
    case "subagent":
      return "i-carbon-bot"
    case "trigger":
      return "i-carbon-alarm"
    case "plugin":
      return "i-carbon-plug"
    default:
      return "i-carbon-document"
  }
})

const KIND_INKS = {
  tool: "text-[var(--kg-ink-aquamarine)]",
  subagent: "text-iolite dark:text-iolite-light",
  trigger: "text-[var(--kg-ink-amber)]",
  plugin: "text-[var(--kg-ink-taaffeite)]",
}
const kindInk = computed(() => KIND_INKS[props.kind] || "text-warm-500")
</script>
