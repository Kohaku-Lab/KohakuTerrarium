<template>
  <section v-if="kind === 'plugin' || specs.length" class="st-part" data-test="design-settings">
    <PartHead icon="i-carbon-settings" :title="t('design.settings.title')" />
    <template v-if="row.entry">
      <div v-if="specs.length" class="flex flex-col gap-5" data-test="slot-options">
        <OptionField v-for="one in specs" :key="one.key" :spec="one" :model-value="values[one.key]" @change="write(one.key, $event)" />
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

import { modulePresentation } from "@/features/settings/modules/modulePresentation"
import OptionField from "@/features/studio/common/options/OptionField.vue"
import { fromParams, fromSchema } from "@/features/studio/common/options/optionSpecs"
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

const asked = ref(false)
/** What the code of a tool takes. */
const taken = ref([])

const isPlugin = computed(() => props.kind === "plugin")
const loading = computed(() => (isPlugin.value ? !props.options : asked.value))
/** The one dict of all options, which many plugins take, is no option itself. */
const isWhole = computed(() => isPlugin.value && props.options?.params?.length === 1 && props.options.params[0].name === "options")
const values = computed(() => (isPlugin.value && !isWhole.value ? props.row.entry?.options : props.row.entry) || {})
const write = (key, value) => creature.patchEntry(props.kind, props.row.name, isPlugin.value && !isWhole.value ? `options.${key}` : key, value)

const specs = computed(() => {
  if (!isPlugin.value) return fromParams(taken.value)
  const { schema, params } = props.options || {}
  if (!schema) return fromParams(params)
  return fromSchema(schema, modulePresentation({ type: "plugin", name: props.row.name, schema }, values.value, t, locale.value).fields)
})

watch(
  () => [props.row.name, props.row.entry?.type, props.row.entry?.module, props.row.entry?.class],
  async () => {
    if (isPlugin.value) return
    const { entry, name } = props.row
    asked.value = true
    try {
      const found = await schemaAPI.moduleSchema({ kind: "tools", name, type: entry?.type || "builtin", module: entry?.module || null, class_name: entry?.class || entry?.class_name || null })
      taken.value = (found?.params || []).filter((one) => !LIMITS.includes(one.name))
    } catch {
      // Its page says elsewhere what is wrong with it.
      taken.value = []
    } finally {
      asked.value = false
    }
  },
  { immediate: true },
)
</script>
