<template>
  <ListPopover v-model:visible="open" :width="480" placement="bottom-start" popper-class="kt-tap studio-model-picker-popover" @show="fetchModels()">
    <template #reference>
      <slot
        ><button type="button" class="kt-v2-edge w-full px-2.5 py-1.5 rounded-lg border bg-[var(--v2-card)] kt-text-body text-left text-warm-800 dark:text-warm-200 flex items-center gap-2 hover:border-iolite/60 transition-colors" data-test="creature-model">
          <span class="flex-1 min-w-0 truncate" :title="summary">{{ summary }}</span>
          <span class="i-carbon-chevron-down text-warm-500 shrink-0" /></button
      ></slot>
    </template>

    <div class="flex flex-col gap-2 p-1 max-h-[60vh]">
      <div class="flex items-center gap-2">
        <input v-model="search" type="text" :placeholder="t('switcher.search')" class="flex-1 px-2 py-1 kt-text-body rounded bg-warm-50 dark:bg-warm-950 border border-warm-200 dark:border-warm-700 focus:outline-none focus:border-iolite" />
        <button class="kt-text-caption text-warm-500 hover:text-warm-700 px-2 py-1" :disabled="loading" @click="fetchModels({ force: true })">
          {{ t("studio.model.refresh") }}
        </button>
      </div>

      <button :class="['text-left px-3 py-2 rounded border transition-colors', !hasExplicitModel ? 'border-iolite bg-iolite/10' : 'border-transparent hover:bg-warm-50 dark:hover:bg-warm-800']" @click="onInherit">
        <div class="flex items-center gap-2">
          <div class="i-carbon-user text-warm-500 shrink-0" />
          <div class="flex-1 min-w-0 kt-text-body font-medium text-warm-800 dark:text-warm-200">{{ standard || t("studioApp.create.defaultModel") }}</div>
          <span v-if="defaultModel && !standard" class="kt-text-caption text-warm-500 truncate">{{ defaultModel.name }}</span>
        </div>
      </button>

      <div class="flex flex-col gap-1 max-h-72 overflow-y-auto">
        <div v-if="loading" class="kt-text-caption text-warm-500 p-2">
          {{ t("studio.common.loading") }}
        </div>
        <button v-for="m in filtered" :key="selectorOf(m)" :data-test="`creature-model-${selectorOf(m)}`" :class="['text-left px-2.5 py-1.5 rounded border kt-text-body transition-colors', isCurrent(m) ? 'border-iolite bg-iolite/10' : m.available ? 'border-transparent hover:bg-warm-50 dark:hover:bg-warm-800' : 'border-transparent text-warm-500 cursor-not-allowed']" :disabled="!m.available" @click="onPick(m)">
          <div class="flex items-center gap-2">
            <span class="font-medium kt-text-body">{{ m.name }}</span>
            <span v-if="m.is_default" class="kt-text-micro px-1 rounded bg-iolite/20 text-iolite">
              {{ t("studio.model.userDefault") }}
            </span>
            <span v-if="!m.available" class="kt-text-micro text-warm-500">
              {{ t("studio.model.notAvailable") }}
            </span>
          </div>
          <div class="kt-text-micro text-warm-500 font-mono truncate">{{ m.provider_title || m.provider }} · {{ m.model }}</div>
        </button>
        <div v-if="!loading && !filtered.length" class="kt-text-caption text-warm-500 italic p-2 text-center">
          {{ t("switcher.noPresetMatch") }}
        </div>
      </div>
      <ModelPick v-if="hasExplicitModel" :value="currentLlm || currentModel" :save="keep" context data-test="creature-model-options" />
      <slot name="more" />
    </div>
  </ListPopover>
</template>

<script setup>
import { computed, onMounted, ref } from "vue"

import ListPopover from "@/design/menu/ListPopover.vue"
import { catalogAPI } from "@/features/studio/store/api"
import ModelPick from "@/features/models/choice/ModelPick.vue"
import { modelSelector as selectorOf, saysEffort, usableFirst } from "@/features/studio/common/modelChoice"
import { useI18n } from "@/platform/i18n/i18n"

const { t } = useI18n()

const props = defineProps({
  /** Current creature config — read llm_profile / model fields. */
  config: { type: Object, default: () => ({}) },
  /** What it says instead of the default model where none is chosen. */
  standard: { type: String, default: "" },
})

const emit = defineEmits(["patch"])

const open = ref(false)
const models = ref([])
const loading = ref(false)
const search = ref("")

async function fetchModels({ force = false } = {}) {
  if (loading.value) return
  if (models.value.length && !force) return
  loading.value = true
  try {
    models.value = usableFirst(await catalogAPI.models())
  } catch {
    models.value = []
  } finally {
    loading.value = false
  }
}

onMounted(() => fetchModels())

// LLM-profile fields live under `config.controller.*` in kt-biome-style
// YAML (the key is `llm`, not `llm_profile`). Fall back to top-level
// for legacy configs that put them at the root.
const controller = computed(() => props.config.controller || {})
const currentLlm = computed(() => controller.value.llm ?? props.config.llm_profile ?? "")
const currentModel = computed(() => controller.value.model ?? props.config.model ?? "")

const hasExplicitModel = computed(() => !!(currentLlm.value || currentModel.value))

const defaultModel = computed(() => models.value.find((m) => m.is_default))
const summary = computed(() => {
  if (currentLlm.value || currentModel.value) return currentLlm.value || currentModel.value
  if (props.standard) return props.standard
  const standard = t("studioApp.create.defaultModel")
  return defaultModel.value ? `${standard} (${defaultModel.value.name})` : standard
})

const filtered = computed(() => {
  const q = search.value.trim().toLowerCase()
  if (!q) return models.value
  return models.value.filter((m) => m.name.toLowerCase().includes(q) || (m.model || "").toLowerCase().includes(q) || (m.provider || "").toLowerCase().includes(q))
})

function isCurrent(m) {
  const base = (currentLlm.value || currentModel.value).split("@")[0]
  return !!base && [currentLlm.value ? m.name : m.model, selectorOf(m)].includes(base)
}

/** Clear controller.llm/model/provider + legacy top-level fields —
 *  runtime falls back to the user's default model. */
function onInherit() {
  emit("patch", "controller.llm", undefined)
  emit("patch", "controller.model", undefined)
  emit("patch", "controller.provider", undefined)
  emit("patch", "llm_profile", undefined)
  emit("patch", "model", undefined)
  emit("patch", "provider", undefined)
  open.value = false
}

/** Pick a model of the list; the one it has keeps its options. */
function onPick(m) {
  if (!m.available) return
  if (!isCurrent(m)) keep(selectorOf(m))
  open.value = false
}

/** Store the model `selector`, with its options, as the `controller.llm` reference. */
function keep(selector) {
  emit("patch", "controller.llm", selector)
  if (saysEffort(selector)) {
    emit("patch", "controller.reasoning_effort", undefined)
    emit("patch", "reasoning_effort", undefined)
  }
  emit("patch", "controller.model", undefined)
  emit("patch", "controller.provider", undefined)
  emit("patch", "llm_profile", undefined)
  emit("patch", "model", undefined)
  emit("patch", "provider", undefined)
  return selector
}
</script>

<style>
/* The list goes to the edge of the popover. */
.studio-model-picker-popover.el-popover.el-popper {
  padding: 8px !important;
}
</style>
