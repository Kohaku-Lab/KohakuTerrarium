<template>
  <div class="flex items-center gap-2 min-w-0">
    <!-- Terrarium target (root vs creature) — only for terrarium instances -->
    <el-select v-if="isTerrarium" :model-value="selectedTarget" :aria-label="t('common.agent')" size="small" class="status-select target-select" :disabled="!activeInstanceId" @change="onPickTarget">
      <el-option v-for="target in targetOptions" :key="target.value" :label="target.label" :value="target.value" />
    </el-select>

    <!-- Current-model pill: click to open switcher drawer.  Drawer
         (not popover) for both mobile and desktop — popper.js
         positions teleported popovers using layout-coord math that
         CSS ``zoom`` on ``<html>`` inflates relative to the visual
         viewport, which pushed the popover off-screen at zoom > 1.
         Drawer positions relative to the viewport itself. -->
    <button type="button" class="model-pill" :class="{ 'is-disabled': !canPickModel }" :disabled="!canPickModel" :title="currentModel" :aria-label="heardAs" aria-haspopup="dialog" :aria-expanded="popoverVisible" @click="popoverVisible = !popoverVisible">
      <span v-if="loading && !models.length" class="text-warm-400 kt-text-caption">{{ t("switcher.loadingModels") }}</span>
      <template v-else>
        <span class="flex items-center gap-x-2 min-w-0" :class="ctx.setting && 'flex-wrap'">
          <ModelName v-if="currentLabel" class="kt-text-caption" :name="currentLabel" data-test="model-pill-name" />
          <span v-else class="kt-text-body truncate">{{ emptyLabel }}</span>
          <template v-if="currentOptions.length">
            <span class="model-pill-options kt-text-micro text-warm-500" :class="!ctx.setting && 'min-w-0 shrink-[9999] truncate'">{{ optionLine(currentOptions) }}</span>
            <span class="model-pill-options-short hidden kt-text-micro text-warm-500 whitespace-nowrap" aria-hidden="true">{{ optionLine(currentOptions, true) }}</span>
          </template>
        </span>
        <el-icon class="shrink-0 ml-auto text-warm-400"><ArrowDown /></el-icon>
      </template>
    </button>
    <el-drawer v-model="popoverVisible" :title="t('switcher.dialog')" :direction="drawerDirection" :with-header="false" :size="drawerSize" :modal="true" :close-on-click-modal="true" :destroy-on-close="false" append-to-body class="model-switcher-drawer" @open-auto-focus="startList">
      <div v-if="picturing" class="p-3 h-full overflow-y-auto" data-test="pictures-pane">
        <PicturesRow open :told="pictures" class="mb-2" @toggle="picturing = false" />
        <CreaturePictures :pictures="ctx.pictures" />
      </div>
      <div v-else class="model-switcher-body flex flex-col gap-3 p-3 h-full overflow-hidden">
        <!-- Search -->
        <div class="flex items-center gap-2">
          <el-input ref="searchField" v-model="searchQuery" size="small" :placeholder="t('switcher.search')" :aria-label="t('switcher.search')" clearable @keydown.esc="popoverVisible = false" @keydown="enterRows($event, list)" />
          <el-button size="small" :title="showCatalog ? t('switcher.refreshFrom', { provider: draftProvider }) : t('switcher.refreshSaved')" :loading="refreshing || catalogBusy" @click="refreshInventory">{{ t("switcher.refresh") }}</el-button>
        </div>

        <!-- Provider rail | model list | variations side by side when the drawer is wide; stacked when narrow. -->
        <div class="model-switcher-panes min-h-0 flex-1">
          <div class="model-switcher-providers">
            <div :id="`${uid}-providers-label`" class="model-switcher-heading">{{ t("switcher.provider") }}</div>
            <div role="tablist" :aria-labelledby="`${uid}-providers-label`" class="provider-tabs scrollbar-none" data-test="model-provider-tabs" @keydown="moveTabFocus">
              <button v-for="(provider, index) in providerOptions" :key="provider.name" type="button" role="tab" :aria-selected="draftProvider === provider.name" :aria-controls="`${uid}-list`" :tabindex="providerTabIndex(provider.name, index)" :title="provider.name" class="provider-tab" :class="{ 'is-active': draftProvider === provider.name, 'is-unavailable': !provider.available }" @click="selectProvider(provider.name)">
                <span class="truncate" :title="provider.label">{{ provider.label }}</span>
                <span v-if="!provider.discoverable" class="provider-tab-count">{{ provider.count }}</span>
              </button>
            </div>
            <button v-if="mayAdd" type="button" class="mt-1 min-h-8 max-md:min-h-11 px-1 flex items-center gap-1.5 text-left kt-text-caption text-warm-600 dark:text-warm-300 hover:text-iolite dark:hover:text-iolite-light" data-test="model-add-provider" @click="addProvider"><span class="i-carbon-add shrink-0" aria-hidden="true" />{{ t("setup.connect") }}</button>
          </div>

          <div class="model-switcher-list">
            <div v-if="catalogBackend" role="tablist" :aria-label="t('switcher.source')" class="source-tabs" data-test="model-source-tabs" @keydown="moveTabFocus">
              <button type="button" role="tab" :aria-selected="!showSaved" :aria-controls="`${uid}-list`" :tabindex="showSaved ? -1 : 0" :title="t('switcher.providerModels')" class="source-tab" :class="{ 'is-active': !showSaved }" @click="showSaved = false">{{ t("switcher.providerModels") }}</button>
              <button type="button" role="tab" :aria-selected="showSaved" :aria-controls="`${uid}-list`" :tabindex="showSaved ? 0 : -1" :title="t('switcher.savedPresets')" class="source-tab" :class="{ 'is-active': showSaved }" @click="showSaved = true">{{ t("switcher.savedPresets") }}</button>
            </div>
            <div v-else class="model-switcher-heading">{{ t("switcher.savedPresets") }}</div>
            <OlderPackage v-if="behind" :provider="behind" class="px-2 pb-2" @leave="popoverVisible = false" />
            <div :id="`${uid}-list`" ref="list" :key="[draftProvider, showCatalog].join('/')" :role="catalogBackend ? 'tabpanel' : 'region'" :aria-label="t(showCatalog ? 'switcher.providerModels' : 'switcher.savedPresets')" class="min-h-0 flex-1 overflow-y-auto" @keydown="moveInRows($event, list, { leave: focusSearch, apply: applySelection })">
              <div v-if="providersError" class="text-warm-500 kt-text-caption p-2" role="status">{{ providersError }}</div>
              <div v-if="inventoryError" class="text-coral kt-text-caption p-2" role="alert">{{ t("switcher.savedFailed", { error: inventoryError }) }}</div>
              <template v-if="showCatalog">
                <div v-if="!catalogBackend.available && filteredCatalog.length" class="text-warm-500 kt-text-caption p-2">{{ t("switcher.configureProvider") }}</div>
                <template v-for="row in filteredCatalog.slice(0, catalogLimit)" :key="row.id">
                  <button type="button" :tabindex="row.id === tabStop ? 0 : -1" class="model-row" :class="{ 'is-active': selectedId === row.id }" :aria-pressed="selectedId === row.id" @click="row.stalePreset ? refreshCatalogSelection() : (selectedId = row.id)">
                    <span class="font-medium kt-text-body truncate">{{ row.preset?.model && row.preset.model !== row.id ? row.preset.name : row.name || row.id }}</span>
                    <span v-if="row.stalePreset" class="kt-text-micro text-warm-500">{{ t("switcher.refreshPreset") }}</span>
                    <span v-else-if="row.preset?.model && row.preset.model !== row.id" class="kt-text-micro text-warm-400 font-mono truncate">{{ row.preset.model }}</span>
                    <span v-else-if="row.name && row.name !== row.id" class="kt-text-micro text-warm-400 font-mono truncate">{{ row.id }}</span>
                  </button>
                  <div v-if="selectedId === row.id && row.preset_choices?.length" class="px-2 py-1.5 flex items-center flex-wrap gap-1">
                    <span class="kt-text-caption text-warm-500">{{ t("switcher.choosePreset") }}</span>
                    <button v-for="name in row.preset_choices" :key="name" type="button" class="variation-chip" @click="selectSavedAlias(name)">{{ name }}</button>
                  </div>
                </template>
                <button v-if="filteredCatalog.length > catalogLimit" type="button" class="variation-chip" @click="catalogLimit += 50">{{ t("switcher.showMore", { count: filteredCatalog.length - catalogLimit }) }}</button>
                <div v-if="catalogBusy || catalogError || !filteredCatalog.length" class="text-warm-500 kt-text-caption p-2 whitespace-pre-line break-words" role="status">{{ catalogBusy ? t("switcher.loadingProvider") : catalogError || t("switcher.noProviderMatch") }}</div>
              </template>
              <template v-else>
                <button v-for="preset in shownPresets" :key="preset.name" type="button" :tabindex="preset.name === tabStop ? 0 : -1" class="model-row" :class="{ 'is-active': draftPreset === preset.name, 'is-unavailable': !preset.available }" :aria-pressed="draftPreset === preset.name" @click="selectPreset(preset.name)">
                  <div class="flex items-center gap-2 w-full">
                    <span class="font-medium kt-text-body truncate">{{ preset.name }}</span>
                    <span v-if="preset.is_default" class="kt-text-micro px-1 rounded bg-iolite/20 text-iolite shrink-0">{{ t("switcher.default") }}</span>
                    <span v-if="hasVariations(preset)" class="kt-text-micro text-warm-400 shrink-0">{{ t("switcher.options", { count: Object.keys(preset.variation_groups).length }) }}</span>
                  </div>
                  <div class="kt-text-micro text-warm-400 font-mono truncate w-full">
                    {{ preset.model }}<span v-if="preset.provider_missing"> · {{ t("switcher.providerMissing") }}</span>
                  </div>
                </button>
                <button v-if="shownPresets.length < filteredPresets.length" type="button" class="variation-chip" data-test="model-more" @click="allPresets = true">{{ t("switcher.showMore", { count: filteredPresets.length - shownPresets.length }) }}</button>
                <div v-if="!filteredPresets.length && !inventoryError" class="text-warm-400 kt-text-caption italic p-2 text-center">{{ loading ? t("switcher.loadingSaved") : t("switcher.noPresetMatch") }}</div>
              </template>
            </div>
          </div>

          <div v-if="draftPresetData && hasVariations(draftPresetData)" class="model-switcher-variations" data-test="model-variations">
            <div class="model-switcher-heading">{{ t("switcher.variations") }}</div>
            <div v-for="group in draftVariationGroups" :key="group.name" role="group" :aria-label="optionTitle(group.name, t)" class="flex flex-col min-w-0 mb-3">
              <div class="variation-group-title" :title="group.name">{{ optionTitle(group.name, t) }}</div>
              <div class="flex flex-wrap gap-1 min-w-0">
                <button v-for="option in group.options" :key="option" type="button" class="variation-chip" :class="{ 'is-active': draftSelections[group.name] === option }" :aria-pressed="draftSelections[group.name] === option" :title="option" @click="toggleVariation(group.name, option)">{{ option }}</button>
              </div>
            </div>
          </div>
        </div>

        <div v-if="draftPresetData && !contextClash && !ctx.noContext" class="flex flex-col gap-1 pt-2 border-t border-warm-100 dark:border-warm-800" data-test="model-context">
          <div class="flex items-center gap-1.5 flex-wrap">
            <span class="kt-text-micro text-warm-400 mr-1">{{ t("switcher.context") }}</span>
            <el-input :model-value="contextInput" size="small" class="context-input" clearable :placeholder="contextPlaceholder ? t('switcher.presetDefaultIs', { size: contextPlaceholder }) : t('switcher.presetDefault')" :aria-label="t('switcher.contextLength')" data-test="model-context-input" @update:model-value="contextDraft.edit" />
            <button v-for="count in contextSuggestions" :key="count" type="button" class="variation-chip" :class="{ 'is-active': contextPinned && contextValue === count }" :aria-pressed="contextPinned && contextValue === count" :data-context-pick="count" @click="contextDraft.pick(count)">{{ count === contextWindow ? t("switcher.sizeOfModel", { size: formatContext(count) }) : formatContext(count) }}</button>
          </div>
          <div class="kt-text-micro" data-test="model-context-note">
            <span v-if="contextInvalid" class="text-coral" role="alert">{{ t("switcher.contextInvalid") }}</span>
            <span v-else-if="contextExceeds" class="text-amber" role="status" data-test="model-context-warning">{{ t("switcher.contextOver", { size: formatContext(contextWindow) }) }}</span>
            <span v-else-if="contextWindow" class="text-warm-400">{{ t("switcher.contextWindow", { size: formatContext(contextWindow) }) }}</span>
            <span v-if="!contextInvalid && !contextPinned" class="text-warm-400"> {{ t(ctx.setting ? "switcher.contextHintNew" : "switcher.contextHint") }}</span>
          </div>
        </div>

        <KeyRow v-if="ctx.keys?.told.value" :keys="ctx.keys" class="-my-1 shrink-0" />
        <PicturesRow v-if="pictures" :told="pictures" class="-my-1 shrink-0" @toggle="picturing = true" />

        <div v-if="forNew" class="flex flex-col gap-1">
          <el-checkbox :model-value="isForNew || wanted" class="self-start !h-auto max-md:min-h-9" data-test="model-for-new" @change="tickForNew">{{ t("switcher.alsoForNew") }}</el-checkbox>
          <p v-if="stays && isForNew" class="m-0 kt-text-caption text-warm-600 dark:text-warm-400 break-words" role="status" data-test="model-for-new-stays">{{ t("switcher.forNewAlready", { model: modelLine(forNew.selector.value, models, t) }) }}</p>
        </div>

        <!-- Footer: selector preview + actions -->
        <div class="flex flex-col sm:flex-row sm:items-center gap-2 pt-2 border-t border-warm-100 dark:border-warm-800">
          <div class="flex-1 min-w-0">
            <div class="kt-text-micro text-warm-400">{{ t("switcher.selector") }}</div>
            <code class="font-mono kt-text-caption text-warm-700 dark:text-warm-300 break-all sm:truncate block">
              {{ draftSelector || "—" }}
            </code>
          </div>
          <div class="flex items-center gap-2 justify-end shrink-0">
            <el-button size="small" @click="popoverVisible = false">{{ t("common.cancel") }}</el-button>
            <el-button size="small" type="primary" :disabled="applying || !canApply" :loading="applying" @click="applySelection">{{ buttonLabel }}</el-button>
          </div>
        </div>
      </div>
    </el-drawer>
  </div>
</template>

<script setup>
import { computed, nextTick, ref, reactive, toValue, useId, watch, onMounted, onUnmounted } from "vue"
import { ElButton, ElCheckbox, ElDrawer, ElIcon, ElInput, ElMessage, ElOption, ElSelect } from "element-plus"
import { ArrowDown } from "@element-plus/icons-vue"

import { useContextDraft } from "@/features/models/inventory/useContextDraft"
import { modelName } from "@/features/models/inventory/modelName"
import { byFamily, fold } from "@/features/models/inventory/modelOrder"
import { alsoOf } from "@/features/models/inventory/companies"
import { providerName } from "@/features/models/inventory/providerName"
import { useDensity } from "@/platform/device/useDensity"
import { formatContext, takeContext, withContext } from "@/features/models/inventory/contextLength"
import { useSharedT } from "@/platform/i18n/sharedT"
import { rowSelectable, selectableRows } from "@/features/models/inventory/modelAccess"

import { useModelSwitcherContext } from "./modelSwitcherContext"
import { moveTabFocus } from "@/state/tabs/tabFocus"
import { enterRows, moveInRows, showChosen } from "./rowKeys"
import OlderPackage from "@/features/models/inventory/OlderPackage.vue"
import KeyRow from "@/features/models/keys/KeyRow.vue"
import CreaturePictures from "@/features/models/pictures/CreaturePictures.vue"
import PicturesRow from "@/features/models/pictures/PicturesRow.vue"
import ModelName from "@/features/models/named/ModelName.vue"
import { modelLine, optionLine, optionTitle, optionWords, sameChoice } from "@/features/models/named/optionWords"
import { parseSelector } from "@/features/models/named/selector"
import { useSwitcherCatalog } from "./useSwitcherCatalog"

import { getActivePinia } from "pinia"
import { useAuthStore } from "@/platform/hosts/auth"
import { connectModel } from "@/state/setup/state"

// The model picker. Which instance it is for, how a switch is sent and which
// models there are comes from its context, so the status bar, the settings and
// the graph draw the same picker.
const ctx = useModelSwitcherContext()
const t = useSharedT()

const { models, initialLoading: loading, refreshing, error: inventoryError, ensureLoaded: loadModels, revalidateIfStale, refresh: refreshModels } = ctx.inventory

/** The settings of the host are open to this account; an app that embeds the picker has none. */
const mayAdd = computed(() => Boolean(getActivePinia()) && useAuthStore().mayChangeHost)
function addProvider() {
  popoverVisible.value = false
  connectModel()
}

const isTerrarium = ctx.isTerrarium
const targetOptions = ctx.targetOptions
const selectedTarget = ctx.selectedTarget
const currentModel = ctx.currentModel
// The creature's {creatureClass, lockedBackend}; hosts without it filter nothing.
const access = computed(() => toValue(ctx.modelAccess) || null)
const selectableModels = computed(() => selectableRows(models.value, access.value))
const activeInstanceId = computed(() => ctx.instance.value?.id || null)
const canPickModel = computed(() => !!activeInstanceId.value && !!selectedTarget.value)

const uid = `model-switcher-${useId()}`
const applying = ref(false)
const popoverVisible = ref(false)
// The model that draws, for a creature with the tool for it, and whether it is being chosen.
const pictures = computed(() => ctx.pictures?.told.value || null)
const picturing = ref(false)
const searchQuery = ref("")
const searchField = ref(null)
const list = ref(null)

// Mobile → bottom drawer (full-bleed sheet).  Desktop → right-side
// drawer (sized to fit common widths without dominating the screen).
// Drawer position is viewport-relative, so it stays correct under
// CSS ``zoom`` on ``<html>`` regardless of zoom level.
const { isCompact } = useDensity()

const drawerDirection = computed(() => (isCompact.value ? "btt" : "rtl"))
const drawerSize = computed(() => (isCompact.value ? "85%" : "min(640px, 90%)"))

const draftProvider = ref("")
const draftPreset = ref("")
const draftSelections = reactive({})
const catalog = useSwitcherCatalog(ctx.inventory, popoverVisible, draftProvider)
const catalogLimit = ref(50)
const allPresets = ref(false)
watch([draftProvider, searchQuery, popoverVisible], () => {
  catalogLimit.value = 50
  allPresets.value = false
})
const { behind, visible: catalogVisible, showSaved, selectedId, busy: catalogBusy, error: catalogError, providersError } = catalog
const catalogBackend = computed(() => (catalog.backend.value && rowSelectable(catalog.backend.value, access.value) ? catalog.backend.value : undefined))
const showCatalog = computed(() => catalogVisible.value && !!catalogBackend.value)
const filteredCatalog = computed(() => {
  const q = searchQuery.value.toLowerCase().trim()
  const backendType = catalogBackend.value?.backend_type
  return catalog.rows.value.filter((row) => rowSelectable({ ...row, backend_type: backendType }, access.value)).filter((row) => [row.name, row.id, row.preset?.name, row.preset?.model, ...(row.preset_choices || []), draftProvider.value].some((s) => s?.toLowerCase().includes(q)))
})
const needsSave = computed(() => showCatalog.value && catalog.selected.value && !catalog.selected.value.has_preset)
// A row whose saved preset is behind the provider's current facts updates it on switch.
const needsUpdate = computed(() => showCatalog.value && !!catalog.selected.value?.latest_preset && !catalog.selected.value.preset_choices?.length)
async function selectSavedAlias(name) {
  searchQuery.value = ""
  showSaved.value = true
  selectPreset(name)
  if (!draftPresetData.value) {
    await refreshModels()
    if (draftPreset.value === name && !draftPresetData.value) ElMessage.error(t("switcher.presetUnavailable"))
  }
  syncDraftChoices()
}

const currentParsed = computed(() => parseSelector(currentModel.value))
const currentLabel = computed(() => {
  const { provider, name } = currentParsed.value
  return provider && name ? modelName(`${provider}/${name}`, models.value) : name
})
const emptyLabel = computed(() => toValue(ctx.noModel) || t("switcher.noModel"))
const currentOptions = computed(() => optionWords(currentParsed.value.selections, currentEntry.value, t))
const heardAs = computed(() => {
  const label = currentLabel.value || emptyLabel.value
  return [`${t("graph.field.model")}: ${label}`, optionLine(currentOptions.value)].filter(Boolean).join(", ")
})

/** Whether a search for `query` finds a model of `provider`, by its own name or one of the company. */
const answers = (model, provider, query) => [model.name, model.model, provider, model.provider_title, alsoOf(provider)].join(" ").toLowerCase().includes(query)

// Provider tabs: group available models by provider, keep availability info
const providerOptions = computed(() => {
  const query = searchQuery.value.trim().toLowerCase()
  const map = new Map()
  for (const model of selectableModels.value) {
    const provider = model.provider || model.login_provider || "unknown"
    if (query) {
      if (!answers(model, provider, query)) continue
    }
    if (!map.has(provider)) {
      map.set(provider, { name: provider, title: model.provider_title, count: 0, available: false })
    }
    const entry = map.get(provider)
    entry.count += 1
    if (model.available) entry.available = true
  }
  for (const backend of catalog.providers.value) {
    if (rowSelectable(backend, access.value)) map.set(backend.name, { name: backend.name, title: backend.title, available: backend.available, discoverable: true })
  }
  const own = new Set(catalog.providers.value.filter((backend) => backend.built_in === false).map((backend) => backend.name))
  const labelled = Array.from(map.values(), (entry) => ({ ...entry, label: providerName(entry.name, !own.has(entry.name), entry.title) }))
  return labelled.sort((a, b) => {
    if (a.available !== b.available) return a.available ? -1 : 1
    return a.label.localeCompare(b.label)
  })
})

// The selected provider tab takes keyboard focus; the first tab does when a search hides it.
function providerTabIndex(name, index) {
  const shown = providerOptions.value.some((p) => p.name === draftProvider.value)
  return (shown ? name === draftProvider.value : index === 0) ? 0 : -1
}

const filteredPresets = computed(() => {
  const query = searchQuery.value.trim().toLowerCase()
  const found = selectableModels.value
    .filter((m) => (m.provider || m.login_provider) === draftProvider.value)
    .filter((m) => {
      if (!query) return true
      return answers(m, draftProvider.value, query)
    })
  return byFamily(found).sort((a, b) => {
    if (a.available !== b.available) return a.available ? -1 : 1
    return Number(b.source === "user") - Number(a.source === "user") || Number(b.front !== false) - Number(a.front !== false)
  })
})
// Without a search the recommended ones and the chosen one; the others behind "more".
const shownPresets = computed(() => (allPresets.value || searchQuery.value.trim() ? filteredPresets.value : fold(filteredPresets.value, (m) => m.name === draftPreset.value).front))

// The one row of the list that Tab reaches: the chosen one, or the first.
const tabStop = computed(() => {
  const names = showCatalog.value ? filteredCatalog.value.slice(0, catalogLimit.value).map((row) => row.id) : shownPresets.value.map((m) => m.name)
  const chosen = showCatalog.value ? selectedId.value : draftPreset.value
  return names.includes(chosen) ? chosen : names[0]
})

// A search without a match in the list shown goes on to the saved models that match, then to the provider's own list.
watch([searchQuery, catalogBusy], () => {
  if (!searchQuery.value.trim() || catalogBusy.value || (showCatalog.value ? filteredCatalog : filteredPresets).value.length) return
  const query = searchQuery.value.trim().toLowerCase()
  const holds = (name) => selectableModels.value.some((m) => providerOf(m) === name && answers(m, name, query))
  const provider = [draftProvider.value, ...providerOptions.value.map((p) => p.name)].find(holds)
  if (!provider) {
    if (catalogBackend.value) showSaved.value = false
    return
  }
  selectProvider(provider)
  showSaved.value = true
})

// Look up the draft preset's full record so the variation panel can
// render its option groups.  ALWAYS match on (provider, name) — under
// the (provider, name) hierarchy the same preset name (e.g. ``gpt-5.4``)
// exists on multiple providers, and a name-only fallback would pull
// variation metadata from whichever provider's row happens to come
// first in ``models.value``.  When the active provider has no match
// (in-flight filter / search edge cases), return null and skip the
// variation panel instead of silently displaying the wrong provider's
// data.
const draftPresetData = computed(() => {
  if (showCatalog.value) {
    const row = catalog.selected.value
    // Provider models show the provider's current facts: when the row's saved
    // preset is outdated, ``latest_preset`` is that preset with current facts
    // merged in, so the variations panel, default context and window follow it.
    if (!row?.preset_choices?.length) return row?.latest_preset || row?.preset
    const current = currentPreset.value
    return current && providerOf(current) === draftProvider.value && current.model === row.id && row.preset_choices.includes(current.name) ? current : null
  }
  const provider = draftProvider.value
  const name = draftPreset.value
  if (!name) return null
  return filteredPresets.value.find((m) => m.name === name) || selectableModels.value.find((m) => m.name === name && (m.provider || m.login_provider) === provider) || null
})

const draftVariationGroups = computed(() => {
  const groups = draftPresetData.value?.variation_groups || {}
  return Object.entries(groups).map(([name, options]) => ({
    name,
    options: Object.keys(options || {}),
  }))
})

// Under the (provider, name) hierarchy, bare names can be ambiguous
// across providers (``gpt-5.4`` exists on codex, openai, openrouter,
// and any custom backend the user added). Always emit ``provider/name``
// so the backend resolver can pick the exact entry without guessing.
function joinSelector(provider, name, selections) {
  if (!name) return ""
  const base = provider ? `${provider}/${name}` : name
  const entries = Object.entries(selections)
    .filter(([, value]) => value)
    .sort(([a], [b]) => a.localeCompare(b))
  if (!entries.length) return base
  return `${base}@${entries.map(([g, o]) => `${g}=${o}`).join(",")}`
}

const currentEntry = computed(() => {
  const { provider, name } = currentParsed.value
  return models.value.find((m) => m.name === name && (!provider || (m.provider || m.login_provider) === provider)) || null
})
const currentContextOverride = computed(() => takeContext(currentParsed.value.selections, currentEntry.value?.variation_groups).context)
// The current model in the form ``draftSelector`` builds, so an untouched draft reads as unchanged.
const currentNormalized = computed(() => {
  const { provider, name, selections } = currentParsed.value
  return withContext(joinSelector(provider, name, takeContext(selections, currentEntry.value?.variation_groups).selections), currentContextOverride.value)
})
const isCurrent = (selector) => selector === currentModel.value || selector === currentNormalized.value

const sameAsCurrent = computed(() => {
  const draft = draftPresetData.value
  const { provider, name } = currentParsed.value
  return !!draft && draft.name === name && (!provider || provider === draftProvider.value)
})
// A preset with its own ``context`` variation group keeps ``context=`` as that group's choice.
const contextClash = computed(() => !!draftPresetData.value?.variation_groups && "context" in draftPresetData.value.variation_groups)
const draftDefaultContext = computed(() => {
  const draft = draftPresetData.value
  if (!draft) return 0
  // A catalog row carrying ``latest_preset`` shows the provider's current
  // facts even for the current model's row: its default context is the latest
  // one, not the live session's (possibly outdated) value.
  const latestRow = showCatalog.value && catalog.selected.value?.latest_preset ? catalog.selected.value : null
  if (latestRow) return draft.max_context || 0
  const live = toValue(ctx.currentMaxContext)
  if (sameAsCurrent.value && live && !currentContextOverride.value) return live
  return draft.max_context || 0
})
const draftContextWindow = computed(() => {
  // Same as the default context above: a row with ``latest_preset`` follows
  // the latest window, not the live session's stale one.
  const latestRow = showCatalog.value && catalog.selected.value?.latest_preset ? catalog.selected.value : null
  if (latestRow) return draftPresetData.value?.context_window || null
  const own = draftPresetData.value?.context_window || (showCatalog.value && draftPresetData.value?.model === selectedId.value ? catalog.selected.value?.context_window : null)
  if (own) return own
  return (sameAsCurrent.value && toValue(ctx.currentContextWindow)) || null
})
const contextDraft = useContextDraft(draftDefaultContext, draftContextWindow)
const { text: contextInput, pinned: contextPinned, value: contextValue, invalid: contextInvalid, exceeds: contextExceeds, window: contextWindow, suggestions: contextSuggestions, placeholder: contextPlaceholder } = contextDraft

const draftSelector = computed(() => {
  const name = draftPresetData.value?.name
  const selector = joinSelector(draftProvider.value, name, draftSelections)
  return contextClash.value ? selector : withContext(selector, contextDraft.override.value)
})

function hasVariations(preset) {
  return !!preset?.variation_groups && Object.keys(preset.variation_groups).length > 0
}

const providerOf = (preset) => preset.provider || preset.login_provider || ""

// The saved preset the current selector names: by ``provider/name``, then
// by bare name or model id for session data that stores bare ids.
const currentPreset = computed(() => {
  const { provider, name } = currentParsed.value
  if (!name) return null
  if (provider) return models.value.find((m) => providerOf(m) === provider && m.name === name) || null
  return models.value.find((m) => m.name === name) || models.value.find((m) => m.model === name) || null
})

function isCurrentPreset(entry) {
  const current = currentPreset.value
  return !!entry && !!current && entry.name === current.name && entry.model === current.model && (providerOf(entry) || draftProvider.value) === providerOf(current)
}

// The drafted entry's variations: the current model's choices and context when it is the current preset, its own defaults otherwise.
function syncDraftChoices() {
  Object.keys(draftSelections).forEach((k) => delete draftSelections[k])
  const entry = draftPresetData.value
  if (!isCurrentPreset(entry)) {
    // Not the current preset: the draft starts from the entry's own defaults,
    // so a context pinned to a previous model doesn't leak into this one.
    contextDraft.start("")
    return false
  }
  const picks = takeContext(currentParsed.value.selections, entry.variation_groups)
  Object.entries(picks.selections).forEach(([g, o]) => (draftSelections[g] = o))
  contextDraft.start(picks.context)
  return true
}

function resetDraftFromCurrent() {
  const matched = currentPreset.value || (!currentParsed.value.provider && models.value[0])
  draftProvider.value = matched ? providerOf(matched) : currentParsed.value.provider || providerOptions.value[0]?.name || ""
  draftPreset.value = matched?.name || ""
  syncDraftChoices()
}

function selectProvider(provider) {
  if (draftProvider.value === provider) return
  draftProvider.value = provider
  const first = filteredPresets.value[0]
  if (first) {
    draftPreset.value = first.name
  } else {
    draftPreset.value = ""
  }
  // Going through syncDraftChoices restores the current preset's own
  // choices and context, or starts the newly picked entry from its defaults.
  syncDraftChoices()
}

function selectPreset(name) {
  if (draftPreset.value === name) return
  draftPreset.value = name
  // Same: picking the current preset restores its choices, any other starts
  // from that preset's defaults (context included).
  syncDraftChoices()
}

// Picking a catalog row starts from its defaults; the reset to no row while a list reloads keeps the draft.
watch(
  selectedId,
  (id) => {
    if (id) syncDraftChoices()
  },
  { flush: "sync" },
)
watch(showSaved, syncDraftChoices, { flush: "sync" })
// Latest-provider facts may rename or drop variation options; keep the draft
// pointing at choices that still exist.
watch(draftPresetData, () => reconcileDraftChoices())

function reconcileDraftChoices() {
  const entry = draftPresetData.value
  if (!entry) return
  const groups = entry.variation_groups || {}
  for (const [group, option] of Object.entries(draftSelections)) {
    if (!groups[group]?.[option]) delete draftSelections[group]
  }
}

// A freshly listed catalog marks the row that is the current model, with the current choices.
watch(catalog.rows, (rows) => {
  const entry = currentPreset.value
  if (!showCatalog.value || selectedId.value || !entry || providerOf(entry) !== draftProvider.value) return
  const row = rows.find((r) => (r.preset_choices?.length ? r.id === entry.model && r.preset_choices.includes(entry.name) : r.preset?.model === entry.model && r.preset?.name === entry.name))
  if (!row) return
  selectedId.value = row.id
  syncDraftChoices()
})

function toggleVariation(group, option) {
  if (draftSelections[group] === option) {
    delete draftSelections[group]
  } else {
    draftSelections[group] = option
  }
}

function reconcileDraft() {
  if (showCatalog.value) return
  if (!draftPreset.value) {
    resetDraftFromCurrent()
    return
  }
  const preset = models.value.find((model) => model.name === draftPreset.value && (model.provider || model.login_provider || "") === draftProvider.value)
  if (!preset) {
    resetDraftFromCurrent()
    return
  }
  const groups = preset.variation_groups || {}
  for (const [group, option] of Object.entries(draftSelections)) {
    if (!groups[group]?.[option]) delete draftSelections[group]
  }
}

async function refreshCatalogSelection() {
  selectedId.value = ""
  await Promise.all([refreshModels(), catalog.refresh()])
}

async function refreshInventory() {
  if (showCatalog.value) {
    if (catalog.selected.value?.stalePreset) await refreshCatalogSelection()
    else catalog.refresh()
    return
  }
  if (providersError.value) catalog.refresh()
  await refreshModels()
  reconcileDraft()
}

function onPickTarget(target) {
  if (!target || !isTerrarium.value) return
  ctx.selectTarget(target)
}

// In the picker of a creature: ticked while new creatures start with the drafted model, or once
// it is to be saved for them.
const newCreatures = ctx.forNew?.(popoverVisible)
const forNew = computed(() => (newCreatures?.may() ? newCreatures : null))
const isForNew = computed(() => sameChoice(forNew.value?.selector.value, draftSelector.value, models.value))
const wanted = ref(false)
const keepsForNew = computed(() => !!forNew.value && wanted.value && !isForNew.value)
// Whether a press was told that the tick cannot be taken away here.
const stays = ref(false)
watch(draftSelector, () => (stays.value = false))
function tickForNew(on, event) {
  if (!isForNew.value) return void (wanted.value = on)
  stays.value = true
  event.target.checked = true
}
const switches = computed(() => needsUpdate.value || !isCurrent(draftSelector.value))
const canApply = computed(() => {
  if (!canPickModel.value || !draftSelector.value || contextInvalid.value || draftPresetData.value?.provider_missing) return false
  if (showCatalog.value && !catalogBackend.value.available) return false
  return switches.value || keepsForNew.value
})

const buttonLabel = computed(() => {
  if (!switches.value && keepsForNew.value) return t("common.save")
  if (needsUpdate.value) return t("switcher.updateSwitch")
  if (ctx.setting) return t("switcher.use")
  return needsSave.value ? t("switcher.saveSwitch") : t("switcher.switch")
})

async function saveCatalogSelection(row) {
  // Keep this catalog selection while the refresh adds the first saved preset.
  showSaved.value = false
  const owner = selectionVersion
  try {
    await ctx.inventory.catalog.saveProfile({ ...row.preset, create_only: true, catalog_model_id: row.id })
  } catch (err) {
    if (owner !== selectionVersion) return false
    if (err?.response?.status !== 409) throw err
    ElMessage.warning(t("switcher.presetsChanged"))
    await refreshCatalogSelection()
    return false
  }
  if (owner !== selectionVersion) return false
  await refreshModels()
  return owner === selectionVersion
}

// A row whose saved preset is behind the provider's current facts: overwrite
// the same-name preset with the latest payload. The plain profile POST upserts
// by name and preserves api_dialect because it is omitted.
async function updateCatalogSelection(row) {
  // Keep this catalog selection while the refresh recomputes its preset facts.
  showSaved.value = false
  const owner = selectionVersion
  try {
    // The plain profile POST upserts the same-name preset and preserves
    // api_dialect because it is omitted; it cannot 409 (no create_only), so
    // unlike saveCatalogSelection there is no conflict branch here.
    await ctx.inventory.catalog.saveProfile({ ...row.latest_preset })
  } catch (err) {
    if (owner !== selectionVersion) return false
    throw err
  }
  if (owner !== selectionVersion) return false
  // saveProfile invalidates the provider-models cache, so a plain load now
  // rebinds rows against the updated preset: the backend serves its fresh
  // memory snapshot and latest_preset disappears without an upstream fetch.
  await Promise.all([refreshModels(), catalog.load()])
  return owner === selectionVersion
}

async function applySelection() {
  const modelName = draftSelector.value
  if (applying.value || !canApply.value) return
  const keep = keepsForNew.value
  const target = selectedTarget.value
  const wasTerrarium = isTerrarium.value
  applying.value = true
  try {
    if (needsUpdate.value && !(await updateCatalogSelection(catalog.selected.value))) return
    if (needsSave.value && !(await saveCatalogSelection(catalog.selected.value))) return
    // The host context owns the route/session/target resolution and state
    // update; it returns the canonical ``provider/name[@variations]`` the
    // backend accepted so the pill matches what ``/model`` would show.
    if (switches.value) {
      const canonical = await ctx.switchModel({ target, selector: modelName })
      const label = wasTerrarium ? t("switcher.switchedTarget", { target, model: canonical }) : t("switcher.switched", { model: canonical })
      // A host that keeps a setting says itself what was saved.
      if (!ctx.setting) ElMessage.success(label)
    }
    if (keep) await keepForNew(modelName)
    popoverVisible.value = false
  } catch (err) {
    ElMessage.error(t("switcher.switchFailed", { error: err?.response?.data?.detail || err?.message || err }))
  } finally {
    applying.value = false
  }
}

async function keepForNew(selector) {
  try {
    ElMessage.success(t("switcher.savedForNew", { model: modelLine(await newCreatures.save(selector), models.value, t) }))
    await refreshModels()
  } catch (err) {
    ElMessage.error(t("switcher.newNotSaved", { error: err?.response?.data?.detail || err?.message || err }))
  }
}

let selectionVersion = 0
watch([activeInstanceId, selectedTarget, popoverVisible, draftProvider, showSaved, selectedId, draftSelector], () => selectionVersion++, { flush: "sync" })
watch(popoverVisible, (open) => {
  if (!open) return
  picturing.value = false
  ctx.pictures?.load()
  wanted.value = stays.value = false
  searchQuery.value = ""
  resetDraftFromCurrent()
  revalidateIfStale().then(() => reconcileDraft())
})
const focusSearch = () => searchField.value?.input?.focus({ preventScroll: true })
// The drawer first takes the focus itself, one tick after this event.
async function startList() {
  await nextTick()
  await nextTick()
  showChosen(list.value)
  if (!isCompact.value) focusSearch()
}
watch([popoverVisible, draftProvider, showCatalog, () => models.value.length], ([open]) => open && showChosen(list.value), { flush: "post" })

watch(pictures, (now) => now || (picturing.value = false))
watch(currentModel, () => {
  if (!popoverVisible.value) resetDraftFromCurrent()
})

let _stopHostChange = null
let _stopOpen = null
onMounted(() => {
  loadModels().then(() => reconcileDraft())
  _stopHostChange = ctx.onHostChange(() => {
    popoverVisible.value = false
    resetDraftFromCurrent()
  })
  _stopOpen = ctx.onOpenRequest(() => (popoverVisible.value = true))
})
onUnmounted(() => {
  selectionVersion++
  if (_stopHostChange) _stopHostChange()
  if (_stopOpen) _stopOpen()
})
</script>

<style>
.status-select {
  --el-input-bg-color: transparent;
  --el-fill-color-blank: transparent;
  --el-border-color: color-mix(in srgb, var(--kt-color-warm-500, #8a8480) 25%, transparent);
  --el-border-color-hover: color-mix(in srgb, var(--kt-color-warm-500, #8a8480) 40%, transparent);
  --el-text-color-regular: currentColor;
}

.target-select {
  width: 7rem;
}
@media (min-width: 768px) {
  .target-select {
    width: 8.5rem;
  }
}

.model-pill {
  display: flex;
  align-items: center;
  gap: 0.5rem;
  padding: 0.25rem 0.6rem;
  min-height: 32px;
  border-radius: 0.5rem;
  border: 1px solid color-mix(in srgb, var(--kt-color-warm-500, #8a8480) 25%, transparent);
  background: transparent;
  color: inherit;
  cursor: pointer;
  transition:
    border-color 0.1s ease,
    background 0.1s ease;
  min-width: 7rem;
  max-width: 24rem;
}
@media (min-width: 768px) {
  .model-pill {
    min-width: 12rem;
  }
}
.model-pill:hover:not(.is-disabled) {
  border-color: color-mix(in srgb, var(--kt-color-warm-500, #8a8480) 50%, transparent);
  background: color-mix(in srgb, var(--kt-color-warm-500, #8a8480) 6%, transparent);
}
.model-pill.is-disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.model-switcher-body {
  container-type: inline-size;
}

.model-switcher-heading {
  margin-bottom: 0.25rem;
  font-size: var(--kt-fs-micro);
  white-space: nowrap;
  color: var(--kg-muted);
}
html.dark .model-switcher-heading {
  color: #a09a92;
}

/* Narrow drawer: provider tab strip, model list, then variations, stacked. */
.model-switcher-panes {
  display: flex;
  flex-direction: column;
  gap: 0.75rem;
}
.model-switcher-providers {
  min-width: 0;
  flex-shrink: 0;
}
.model-switcher-providers .model-switcher-heading {
  display: none;
}
.model-switcher-list {
  display: flex;
  flex: 1 1 auto;
  flex-direction: column;
  min-width: 0;
  min-height: 8rem;
}
.model-switcher-variations {
  display: flex;
  flex: 0 0 auto;
  flex-direction: column;
  min-width: 0;
  max-height: 30vh;
  overflow-y: auto;
  padding-top: 0.5rem;
  border-top: 1px solid #efece7;
}
html.dark .model-switcher-variations {
  border-top-color: #3a3632;
}

/* Wide drawer: provider rail | model list | variation column. */
@container (min-width: 31.5rem) {
  .model-switcher-panes {
    flex-direction: row;
  }
  .model-switcher-providers {
    display: flex;
    flex-direction: column;
    width: 8rem;
    overflow-y: auto;
  }
  .model-switcher-providers .model-switcher-heading {
    display: block;
  }
  .model-switcher-list {
    flex: 1 1 0;
    min-width: 13rem;
    min-height: 0;
  }
  .model-switcher-variations {
    flex: 0 1 12rem;
    min-width: 9rem;
    max-height: none;
    padding: 0 0 0 0.75rem;
    border-top: 0;
    border-left: 1px solid #efece7;
  }
  html.dark .model-switcher-variations {
    border-left-color: #3a3632;
  }
}

/* Provider tabs: an underlined strip when narrow, a rail with an accent bar when wide. */
.provider-tabs {
  display: flex;
  gap: 0.25rem;
  overflow-x: auto;
  border-bottom: 1px solid #e0dbd4;
}
html.dark .provider-tabs {
  border-bottom-color: #3a3632;
}
.provider-tab {
  position: relative;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.5rem;
  flex-shrink: 0;
  min-width: 0;
  height: 1.875rem;
  padding: 0 0.5rem;
  border: 0;
  border-radius: 4px 4px 0 0;
  background: transparent;
  font-size: var(--kt-fs-caption);
  line-height: 1;
  white-space: nowrap;
  text-align: left;
  color: #6a645f;
  cursor: pointer;
}
.provider-tab::after {
  content: "";
  position: absolute;
  left: 0.25rem;
  right: 0.25rem;
  bottom: 0;
  height: 2px;
  border-radius: 2px;
  background: transparent;
}
.provider-tab:hover {
  background: rgba(160, 154, 146, 0.12);
  color: #3a3632;
}
.provider-tab.is-active {
  color: var(--kg-ink-iolite);
  font-weight: 600;
}
.provider-tab.is-active::after {
  background: var(--kg-mark-iolite);
}
.provider-tab.is-unavailable:not(.is-active) {
  color: var(--kt-color-warm-500, #8a8480);
}
.provider-tab-count {
  flex-shrink: 0;
  font-size: var(--kt-fs-micro);
  font-weight: 400;
  font-variant-numeric: tabular-nums;
  color: var(--kg-muted);
}
html.dark .provider-tab-count {
  color: #a09a92;
}
html.dark .provider-tab {
  color: #c5bfb7;
}
html.dark .provider-tab:hover {
  background: rgba(160, 154, 146, 0.14);
  color: #efece7;
}
html.dark .provider-tab.is-unavailable:not(.is-active) {
  color: var(--kt-color-warm-500, #8a8480);
}
@container (min-width: 31.5rem) {
  .provider-tabs {
    flex-direction: column;
    gap: 1px;
    overflow: visible;
    border-bottom: 0;
  }
  .provider-tab {
    width: 100%;
    height: 1.75rem;
    padding: 0 0.5rem 0 0.625rem;
    border-radius: 4px;
  }
  .provider-tab::after {
    top: 0.375rem;
    bottom: 0.375rem;
    left: 0;
    right: auto;
    width: 2px;
    height: auto;
  }
  .provider-tab.is-active {
    background: var(--kg-wash-iolite);
  }
}

/* Model source: a compact segmented control. */
.source-tabs {
  display: inline-grid;
  grid-auto-flow: column;
  grid-auto-columns: 1fr;
  align-self: flex-start;
  flex-shrink: 0;
  max-width: 100%;
  gap: 2px;
  margin-bottom: 0.5rem;
  padding: 2px;
  border: 1px solid #c5bfb7;
  border-radius: 6px;
}
html.dark .source-tabs {
  border-color: #4a4540;
}
.source-tab {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  unicode-bidi: plaintext;
  height: 1.5rem;
  padding: 0 0.625rem;
  border: 0;
  border-radius: 4px;
  background: transparent;
  font-size: var(--kt-fs-caption);
  line-height: 1;
  white-space: nowrap;
  color: #6a645f;
  cursor: pointer;
}
.source-tab:hover {
  color: #3a3632;
}
.source-tab.is-active {
  background: #fff;
  color: #3a3632;
  font-weight: 600;
  box-shadow:
    0 1px 2px rgba(26, 24, 22, 0.12),
    0 0 0 1px rgba(26, 24, 22, 0.04);
}
html.dark .source-tab {
  color: #a09a92;
}
html.dark .source-tab:hover {
  color: #e0dbd4;
}
html.dark .source-tab.is-active {
  background: #4a4540;
  color: #efece7;
  box-shadow: 0 1px 2px rgba(0, 0, 0, 0.4);
}

.provider-tab:focus-visible,
.source-tab:focus-visible,
.model-row:focus-visible,
.variation-chip:focus-visible {
  outline: 2px solid var(--kg-mark-iolite);
  outline-offset: -2px;
}

.model-row {
  display: flex;
  flex-direction: column;
  width: 100%;
  padding: 0.4rem 0.5rem;
  margin-bottom: 2px;
  border-radius: 4px;
  border: 1px solid transparent;
  background: transparent;
  text-align: left;
  color: inherit;
  cursor: pointer;
}
.model-row:hover {
  background: color-mix(in srgb, var(--kt-color-warm-500, #8a8480) 8%, transparent);
}
.model-row.is-active {
  background: var(--kg-wash-iolite);
  border-color: var(--kg-edge-iolite);
}
.model-row.is-unavailable {
  opacity: 0.6;
}

.model-switcher-body .context-input {
  width: 11rem;
}

.variation-group-title {
  margin-bottom: 0.25rem;
  overflow: hidden;
  font-size: var(--kt-fs-micro);
  font-weight: 500;
  white-space: nowrap;
  text-overflow: ellipsis;
  unicode-bidi: plaintext;
  color: var(--kt-color-warm-500, #8a8480);
}

.variation-chip {
  max-width: 100%;
  overflow: hidden;
  padding: 0.2rem 0.5rem;
  border-radius: 4px;
  border: 1px solid color-mix(in srgb, var(--kt-color-warm-500, #8a8480) 30%, transparent);
  background: transparent;
  font-size: var(--kt-fs-caption);
  line-height: 1.3;
  white-space: nowrap;
  text-overflow: ellipsis;
  unicode-bidi: plaintext;
  color: inherit;
  cursor: pointer;
  transition: background 0.1s ease;
}
.variation-chip:hover {
  background: color-mix(in srgb, var(--kt-color-warm-500, #8a8480) 10%, transparent);
}
.variation-chip.is-active {
  background: var(--kg-wash-iolite);
  border-color: var(--kg-mark-iolite);
  color: var(--kg-ink-iolite);
  font-weight: 500;
}

/* Tap target bump on touch devices. */
@media (pointer: coarse) {
  .variation-chip {
    padding: 0.4rem 0.8rem;
    font-size: var(--kt-fs-body);
  }
  .provider-tab,
  .source-tab {
    height: 2.25rem;
    font-size: var(--kt-fs-body);
  }
  .model-row {
    padding: 0.6rem 0.5rem;
  }
}
</style>
