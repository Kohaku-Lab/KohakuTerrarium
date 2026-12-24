<template>
  <div ref="root" class="flex-1 min-h-0 flex flex-col" data-test="models-section">
    <!-- One column: the list, and the open model as a page in its place. -->
    <template v-if="!side">
      <div v-show="!open" class="flex-1 min-h-0 overflow-y-auto [scrollbar-gutter:stable]" data-models-scroll>
        <SectionShell :title="title" :hint="hint" bare>
          <ModelsInUse v-if="ready" :in-use="inUse" :models="models.presets.value" />
          <ModelList v-if="ready" v-model:query="query" v-bind="list" @open="models.select" @use="use" @duplicate="(model) => models.startFrom(model)" @remove="models.remove" @add="add" @configure="configure" />
        </SectionShell>
      </div>
      <div v-if="open" class="flex-1 min-h-0 overflow-y-auto [scrollbar-gutter:stable]">
        <div class="max-w-4xl mx-auto w-full px-8 pt-6 max-md:px-3 max-md:pt-3 flex flex-col gap-4 min-h-full">
          <KButton variant="ghost" class="self-start -ml-3 max-md:!hidden" data-models-back @click="models.back"><span class="i-carbon-arrow-left" />{{ title }}</KButton>
          <ModelEditor class="flex-1 pb-6" v-bind="editor" @save="models.save" @cancel="models.close" @clone="(model) => models.startFrom(model)" @delete="models.remove" @use="(kind) => use(kind, models.editing.value)" @configure="configure" />
        </div>
      </div>
    </template>

    <!-- Two columns: the list stays beside the open model. -->
    <template v-else>
      <header class="px-8 pt-6 pb-4">
        <h2 class="kt-section-title kt-text-title font-semibold text-warm-800 dark:text-warm-100">{{ title }}</h2>
        <p v-if="hint" class="mt-1 kt-text-body text-warm-500 leading-relaxed">{{ hint }}</p>
      </header>
      <div v-if="ready" class="px-8 pb-4"><ModelsInUse :in-use="inUse" :models="models.presets.value" /></div>
      <div v-if="ready" class="flex-1 min-h-0 flex border-t border-[var(--v2-line)]">
        <aside class="w-96 shrink-0 min-h-0 overflow-y-auto pl-8 pr-4 py-4 border-r border-[var(--v2-line)]">
          <ModelList v-model:query="query" v-bind="list" narrow @open="models.select" @use="use" @duplicate="(model) => models.startFrom(model)" @remove="models.remove" @add="add" @configure="configure" />
        </aside>
        <section class="flex-1 min-w-0 min-h-0 overflow-y-auto pl-6 pr-8 pt-5">
          <ModelEditor v-if="open" class="max-w-3xl pb-6 min-h-full" v-bind="editor" @save="models.save" @cancel="models.close" @clone="(model) => models.startFrom(model)" @delete="models.remove" @use="(kind) => use(kind, models.editing.value)" @configure="configure" />
        </section>
      </div>
    </template>

    <DiscoveryPicker v-model="adding" :from="addFrom" :backends="backends" :presets="models.presets.value" @pick="models.addOffered" @existing="models.openExisting" @configure="configure" @blank="models.startBlank" @own-server="connectModel()" />
  </div>
</template>

<script setup>
import { computed, onMounted, ref, watch } from "vue"
import { useElementSize } from "@vueuse/core"

import KButton from "@/design/ActionButton.vue"
import DiscoveryPicker from "@/features/settings/models/DiscoveryPicker.vue"
import { modelGroups } from "@/features/settings/models/list/modelGroups"
import ModelEditor from "@/features/settings/models/ModelEditor.vue"
import ModelList from "@/features/settings/models/ModelList.vue"
import { presetKey } from "@/features/settings/models/presetModel"
import ModelsInUse from "@/features/settings/models/use/ModelsInUse.vue"
import { useModelsInUse } from "@/features/settings/models/use/useModelsInUse"
import { useModelPresets } from "@/features/settings/models/useModelPresets"
import SectionShell from "@/features/session/settings/SectionShell.vue"
import { useInnerPage } from "@/features/settings/layout/innerPage"
import { connectModel } from "@/features/setup/state"
import { useDensity } from "@/platform/device/useDensity"
import { useI18n } from "@/platform/i18n/i18n"
import { readLocalPref } from "@/platform/prefs/uiPrefs"
import { useServerChanged } from "@/platform/ws/serverChanges/useServerChanged"

/** Settings → Models: the models in use, every other one, and the page of the open model. */
const props = defineProps({
  title: { type: String, default: "" },
  hint: { type: String, default: "" },
  backends: { type: Array, default: () => [] },
})
const emit = defineEmits(["configure"])

// The width at which the list and a model stand side by side.
const BOTH_FIT = 900

const { t } = useI18n()
const { isCompact } = useDensity()
const models = useModelPresets()
const inUse = useModelsInUse()
const query = ref("")
const adding = ref(false)
const addFrom = ref("")
const root = ref(null)
const { width } = useElementSize(root)
const side = computed(() => !isCompact.value && width.value >= BOTH_FIT && readLocalPref("kt.models.view") === "side")
const open = computed(() => models.open.value)
const ready = computed(() => models.loaded.value && inUse.ready.value)

const groups = computed(() =>
  modelGroups(models.presets.value, props.backends, {
    query: query.value,
    inUse: Object.values(inUse.keys.value),
  }),
)
const list = computed(() => ({ groups: groups.value, usesOf: inUse.usesOf, openKey: side.value ? models.selectedKey.value : "" }))
const editor = computed(() => ({
  preset: models.editing.value,
  backends: props.backends,
  mode: models.mode.value,
  uses: models.mode.value === "edit" ? inUse.usesOf(models.editing.value) : [],
}))
useInnerPage({ title: () => models.editing.value?.name || t("settings.models.newModel"), back: models.back, isOpen: () => open.value && !side.value })

function add(provider) {
  addFrom.value = provider
  adding.value = true
}
const configure = (name) => emit("configure", name)
async function use(kind, model) {
  await inUse.choose(kind, model)
  await models.load()
}

function load() {
  models.load()
  inUse.load()
}
onMounted(load)
useServerChanged(["settings", "packages"], load)
// A key saved or removed changes which models can be used.
watch(() => props.backends, load)
// Beside the list the default model is open until another is chosen.
watch([ready, side], () => {
  if (!ready.value || !side.value || open.value) return
  const first = models.presets.value.find((model) => presetKey(model) === inUse.keys.value.default)
  if (first) models.select(first)
})

defineExpose({ models })
</script>
