<template>
  <div class="flex-1 min-h-0 flex flex-col" data-test="models-section">
    <!-- The list, and the open model as a page in its place. -->
    <div v-show="!open" class="flex-1 min-h-0 overflow-y-auto [scrollbar-gutter:stable]" data-models-scroll>
      <SectionShell :title="title" :hint="hint" bare>
        <LoadingLine v-if="!settled" />
        <ModelsInUse v-if="ready" :class="!settled && 'invisible'" :in-use="inUse" :models="models.presets.value" @settled="settled = true" />
        <ModelList v-if="settled" v-model:query="query" v-bind="list" @open="models.select" @use="use" @duplicate="(model) => models.startFrom(model)" @remove="models.remove" @add="add" @configure="configure" />
      </SectionShell>
    </div>
    <div v-if="open" class="flex-1 min-h-0 overflow-y-auto [scrollbar-gutter:stable]">
      <div class="max-w-4xl mx-auto w-full px-8 pt-6 tight:px-4 tight:pt-3 flex flex-col gap-4 min-h-full">
        <KButton v-if="!isCompact" variant="ghost" class="self-start -ml-3 max-md:!hidden" data-models-back @click="models.back"><span class="i-carbon-arrow-left" />{{ title }}</KButton>
        <ModelEditor ref="page" class="flex-1 pb-6" v-bind="editor" @save="models.save" @cancel="models.close" @clone="(model) => models.startFrom(model)" @delete="models.remove" @use="(kind) => use(kind, models.editing.value)" @configure="configure" />
      </div>
    </div>

    <DiscoveryPicker v-model="adding" :from="addFrom" :backends="backends" :presets="models.presets.value" @pick="models.addOffered" @existing="models.openExisting" @configure="configure" @blank="models.startBlank" @own-server="connectModel()" />
  </div>
</template>

<script setup>
import { computed, nextTick, onMounted, ref, watch } from "vue"

import KButton from "@/design/ActionButton.vue"
import LoadingLine from "@/design/LoadingLine.vue"
import DiscoveryPicker from "@/features/settings/models/DiscoveryPicker.vue"
import { modelGroups } from "@/features/settings/models/list/modelGroups"
import ModelEditor from "@/features/settings/models/ModelEditor.vue"
import ModelList from "@/features/settings/models/ModelList.vue"
import ModelsInUse from "@/features/settings/models/use/ModelsInUse.vue"
import { useModelsInUse } from "@/features/settings/models/use/useModelsInUse"
import { optionsText, presetKey } from "@/features/settings/models/presetModel"
import { useModelPresets } from "@/features/settings/models/useModelPresets"
import SectionShell from "@/design/settings/SectionShell.vue"
import { useInnerPage } from "@/state/settings/innerPage"
import { pricePlace } from "@/features/settings/models/ownPrice"
import { askedAnchor } from "@/state/settings/settingsNav"
import { connectModel } from "@/state/setup/state"
import { useDensity } from "@/platform/device/useDensity"
import { useI18n } from "@/platform/i18n/i18n"
import { useServerChanged } from "@/platform/ws/serverChanges/useServerChanged"

/** Settings → Models: the models in use, every other one, and the page of the open model. */
const props = defineProps({
  title: { type: String, default: "" },
  hint: { type: String, default: "" },
  backends: { type: Array, default: () => [] },
})
const emit = defineEmits(["configure"])

const { t } = useI18n()
// The header of the touch shell has the way back.
const { isCompact } = useDensity()
const models = useModelPresets()
const inUse = useModelsInUse()
const query = ref("")
const adding = ref(false)
const addFrom = ref("")
const page = ref(null)
const open = computed(() => models.open.value)
const ready = computed(() => models.loaded.value && inUse.ready.value)
// A row that comes later would move the list under a finger.
const settled = ref(false)

const groups = computed(() =>
  modelGroups(models.presets.value, props.backends, {
    query: query.value,
    inUse: Object.values(inUse.keys.value),
  }),
)
const list = computed(() => ({ groups: groups.value, usesOf: inUse.usesOf }))
const uses = computed(() => (models.mode.value === "edit" ? inUse.usesOf(models.editing.value) : []))
const editor = computed(() => ({
  preset: models.editing.value,
  backends: props.backends,
  mode: models.mode.value,
  uses: uses.value,
  startsWith: uses.value.includes("default") ? optionsText(inUse.standard.value, models.editing.value, t) : "",
}))
useInnerPage({ title: () => models.editing.value?.name || t("settings.models.newModel"), back: models.back, isOpen: () => open.value })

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

// A link to the price of a model opens that model.
watch(
  [askedAnchor, models.presets],
  ([anchor, presets]) => {
    const asked = anchor && presets.find((one) => pricePlace(presetKey(one)) === anchor)
    if (!asked) return
    askedAnchor.value = ""
    models.select(asked)
    nextTick(() => page.value?.givePrice())
  },
  { immediate: true },
)

defineExpose({ models })
</script>
