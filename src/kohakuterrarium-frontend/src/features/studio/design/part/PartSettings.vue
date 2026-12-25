<template>
  <section v-if="kind === 'plugin' || params.length" class="st-part" data-test="design-settings">
    <PartHead icon="i-carbon-settings" :title="t('design.settings.title')" />
    <template v-if="row.entry">
      <ModuleEditForm v-if="declared && Object.keys(declared).length" part-of-draft :name="row.name" :schema="declared" :values="values" :presentation="presentation" :submit-fn="take" data-test="slot-options" @applied="values = $event.options" />
      <div v-else-if="!declared && params.length" class="flex flex-col gap-3">
        <SchemaFormField v-for="p in params" :key="p.name" :param="p" :model-value="read(p.name)" @change="write(p.name, $event)" />
      </div>
      <p v-else-if="!loading" class="st-mute kt-text-body">{{ t("design.settings.none") }}</p>
    </template>
    <template v-else>
      <p class="st-mute kt-text-body">{{ t("design.shelf.inherited") }}</p>
      <button type="button" class="st-do kt-text-body mt-3" data-test="slot-override" @click="creature.addModule(kind, row.name)">{{ t("design.settings.override") }}</button>
    </template>
  </section>
</template>

<script setup>
import { computed, ref, watch } from "vue"

import ModuleEditForm from "@/features/settings/modules/ModuleEditForm.vue"
import { modulePresentation } from "@/features/settings/modules/modulePresentation"
import SchemaFormField from "@/features/studio/common/SchemaFormField.vue"
import PartHead from "@/features/studio/design/part/PartHead.vue"
import { useDesign } from "@/features/studio/design/useDesign"
import { schemaAPI } from "@/features/studio/store/api"
import { useI18n } from "@/platform/i18n/i18n"
import "@/platform/i18n/settingsTexts"

/** What can be set of a tool or plugin; nothing is shown of a tool that has only its limits. */
const props = defineProps({
  /** "tool" or "plugin". */
  kind: { type: String, required: true },
  row: { type: Object, required: true },
  /** What the server says a plugin takes, `{params, schema}`; null until it is there. */
  options: { type: Object, default: null },
})

/** How far a tool may go, and how it is run, is set where the creature works. */
const LIMITS = ["timeout", "background_after", "max_output", "notify_controller_on_background_complete"]

const { t, locale } = useI18n()
const { creature } = useDesign()

const loading = ref(true)
const params = ref([])
/** The options a plugin says itself, or null. */
const declared = ref(null)
const values = ref({})
let taken = ""

const isPlugin = computed(() => props.kind === "plugin")
/** The one dict of all options, which many plugins take. */
const isWhole = (name) => isPlugin.value && name === "options" && params.value.length === 1
const keyOf = (name) => (isPlugin.value && !isWhole(name) ? `options.${name}` : name)
const read = (name) => (isPlugin.value && !isWhole(name) ? props.row.entry.options?.[name] : props.row.entry[name])
const write = (name, value) => creature.patchEntry(props.kind, props.row.name, keyOf(name), value)

const presentation = (now) => modulePresentation({ type: "plugin", name: props.row.name, schema: declared.value }, now, t, locale.value)

/** Put what was changed in the form into the entry; an emptied option leaves it. */
async function take(_name, changed) {
  const options = { ...props.row.entry.options }
  for (const [key, value] of Object.entries(changed)) {
    if (value === null) delete options[key]
    else options[key] = value
    write(key, value ?? undefined)
  }
  taken = JSON.stringify(options)
  return {}
}

watch(
  () => JSON.stringify(props.row.entry?.options || {}),
  (now) => {
    if (now === taken) return
    taken = ""
    values.value = { ...props.row.entry?.options }
  },
  { immediate: true },
)
watch(
  () => props.options,
  (told) => {
    if (!isPlugin.value) return
    declared.value = told?.schema || null
    params.value = told?.params || []
    loading.value = !told
  },
  { immediate: true },
)
watch(
  () => [props.row.name, props.row.entry?.type, props.row.entry?.module, props.row.entry?.class],
  async () => {
    if (isPlugin.value) return
    const { entry, name } = props.row
    loading.value = true
    try {
      const found = await schemaAPI.moduleSchema({ kind: "tools", name, type: entry?.type || "builtin", module: entry?.module || null, class_name: entry?.class || entry?.class_name || null })
      params.value = (found?.params || []).filter((one) => !LIMITS.includes(one.name))
    } catch {
      // Its page says elsewhere what is wrong with it.
      params.value = []
    } finally {
      loading.value = false
    }
  },
  { immediate: true },
)
</script>
