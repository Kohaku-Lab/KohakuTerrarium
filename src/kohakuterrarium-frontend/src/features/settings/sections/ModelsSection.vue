<template>
  <div class="flex-1 min-h-0 flex flex-col" data-test="models-section">
    <header class="px-8 pt-6 pb-3 max-md:hidden">
      <h2 class="kt-section-title kt-text-title font-semibold text-warm-800 dark:text-warm-100">{{ title }}</h2>
      <p v-if="hint" class="mt-1 kt-text-body text-warm-500 leading-relaxed">{{ hint }}</p>
    </header>
    <div class="models-room flex-1 min-h-0 flex flex-col gap-3" :class="page ? '' : 'px-8 pb-6 max-md:px-3 max-md:pb-3 max-md:pt-3'">
      <CompactModel v-if="!page" :backends="backends" class="shrink-0" />
      <div class="flex-1 min-h-0 flex overflow-hidden" :class="[page ? '' : 'kt-v2-card', { 'models-panes': !isCompact, 'is-open': models.open.value }]">
        <aside v-if="!isCompact || !models.open.value" class="kt-v2-edge min-h-0" :class="isCompact ? 'w-full' : 'w-80 shrink-0 border-r'">
          <ModelList v-model:query="models.query.value" v-model:filter="models.filter.value" :groups="models.groups.value" :total="models.presets.value.length" :shown-count="models.shownCount.value" :selected-key="models.selectedKey.value" @select="models.select" @discover="discoveryOpen = true" @new-blank="models.startBlank" @new-existing="pickerOpen = true" @clone="(preset) => models.startFrom(preset)" @set-default="models.setDefault" @delete="models.remove" />
        </aside>

        <section v-if="!isCompact || models.open.value" class="flex-1 min-w-0 min-h-0 flex flex-col">
          <ModelEditor v-if="models.open.value" :preset="models.editing.value" :backends="backends" :mode="models.mode.value" @save="models.save" @cancel="models.close" @clone="(preset) => models.startFrom(preset)" @delete="models.remove" @set-default="models.setDefault" />
          <div v-else class="flex-1 overflow-y-auto p-5 flex flex-col items-center justify-center gap-3 text-center" data-model-empty>
            <span class="i-carbon-model-alt text-4xl text-warm-300 dark:text-warm-600" />
            <p class="kt-text-body text-warm-600 dark:text-warm-300">{{ t("settings.models.empty") }}</p>
            <div class="flex flex-wrap justify-center items-center gap-2">
              <KButton variant="primary" data-control="model.find" @click="discoveryOpen = true"><span class="i-carbon-search" />{{ t("discovery.title") }}</KButton>
              <KButton data-control="model.blank" @click="models.startBlank"><span class="i-carbon-add" />{{ t("settings.models.newBlank") }}</KButton>
              <KButton @click="pickerOpen = true">{{ t("settings.models.newFromExisting") }}</KButton>
            </div>
            <p class="kt-text-caption text-warm-500 max-w-full break-words">{{ t("settings.models.storageHint", { place: storedIn }) }}</p>
          </div>
        </section>
      </div>
    </div>

    <DiscoveryPicker v-model="discoveryOpen" :backends="backends" :presets="models.presets.value" @pick="models.startDiscovered" @existing="models.openExisting" @configure="(name) => emit('configure', name)" />
    <ExistingPicker v-model="pickerOpen" :presets="models.presets.value" :backends="backends" @pick="({ preset, provider }) => models.startFrom(preset, provider)" />
  </div>
</template>

<script setup>
import { computed, onMounted, ref, watch } from "vue"

import KButton from "@/design/ActionButton.vue"
import CompactModel from "@/features/settings/models/CompactModel.vue"
import DiscoveryPicker from "@/features/settings/models/DiscoveryPicker.vue"
import ExistingPicker from "@/features/settings/models/ExistingPicker.vue"
import ModelEditor from "@/features/settings/models/ModelEditor.vue"
import ModelList from "@/features/settings/models/ModelList.vue"
import { useModelPresets } from "@/features/settings/models/useModelPresets"
import { useInnerPage } from "@/features/settings/layout/innerPage"
import { useDensity } from "@/platform/device/useDensity"
import { useI18n } from "@/platform/i18n/i18n"
import { useServerChanged } from "@/platform/ws/serverChanges/useServerChanged"

/** Settings → Models: the preset list and the editor of the open preset, as a split view (a list-then-page flow on phones). */
const props = defineProps({
  title: { type: String, default: "" },
  hint: { type: String, default: "" },
  backends: { type: Array, default: () => [] },
  storedIn: { type: String, default: "" },
})

const { t } = useI18n()
const { isCompact } = useDensity()
const models = useModelPresets()
const emit = defineEmits(["configure"])
const discoveryOpen = ref(false)
const pickerOpen = ref(false)
// On a phone the open preset is a page of its own.
const page = computed(() => isCompact.value && models.open.value)
useInnerPage({ back: models.back, isOpen: page })

onMounted(models.load)
useServerChanged(["settings", "packages"], models.load)
// A key saved or removed changes which presets are ready.
watch(() => props.backends, models.load)

defineExpose({ models })
</script>

<style scoped>
.models-room {
  container-type: inline-size;
}
/* Without room for two panes the list has all of it, and an opened model comes below the list. */
@container (max-width: 40rem) {
  .models-panes {
    flex-direction: column;
  }
  .models-panes > aside {
    flex: 1 1 0;
    width: 100%;
    border-right: 0;
  }
  .models-panes > section {
    flex: 2 1 0;
    border-top: 1px solid var(--v2-line);
  }
  .models-panes:not(.is-open) > section {
    display: none;
  }
}
</style>
