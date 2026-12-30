<template>
  <el-dialog :model-value="modelValue" :title="t('settings.models.add')" width="min(35rem, 94%)" @update:model-value="emit('update:modelValue', $event)">
    <div class="flex flex-col gap-3" data-control="model.found">
      <div class="flex items-end gap-2">
        <label class="flex flex-col gap-1 flex-1 min-w-0" data-control="model.from"
          ><span class="kt-text-caption text-warm-500">{{ t("settings.models.field.provider") }}</span>
          <el-select v-model="provider" :aria-label="t('settings.models.field.provider')">
            <el-option v-for="backend in available" :key="backend.name" :value="backend.name" :label="labelOf(backend)" />
          </el-select>
        </label>
        <KButton :disabled="!provider || loading" @click="load(true)"><span class="i-carbon-renew" :class="{ 'animate-spin': loading }" />{{ t("discovery.refresh") }}</KButton>
      </div>
      <p v-if="fetchedAt" class="kt-text-caption text-warm-500" data-fetched-at>{{ [t("discovery.updated", { time: formatFetchedAt(fetchedAt) }), entry.listedBy.value].filter(Boolean).join(" · ") }}</p>
      <p v-if="provider === 'opencode-go' && available.some((b) => b.name === provider && b.built_in && !b.available)" class="kt-text-caption text-warm-500">{{ t("discovery.public") }}</p>
      <el-input v-model="query" clearable :placeholder="t('discovery.search')" :aria-label="t('discovery.search')"
        ><template #prefix><span class="i-carbon-search" /></template
      ></el-input>
      <div class="kt-v2-card overflow-y-auto max-h-72 divide-y divide-[var(--v2-line)]" :aria-busy="busy">
        <p v-if="busy || error || !matches.length" class="px-4 py-6 text-center whitespace-pre-line break-words kt-text-body" role="status">{{ busy ? t("discovery.loading") : error || t(query ? "settings.models.noMatch" : "discovery.empty") }}</p>
        <button v-for="row in matches.slice(0, limit)" :key="JSON.stringify([row.id, row.preset?.name])" type="button" class="w-full flex items-center gap-3 px-4 py-3 text-left hover:bg-iolite/10 focus-visible:bg-iolite/10" @click="choose(row)">
          <span class="min-w-0 flex-1 flex flex-col gap-0.5">
            <span class="flex items-center gap-1.5 min-w-0">
              <strong class="truncate kt-text-body">{{ row.preset?.model && row.preset.model !== row.id ? row.preset.name : row.name || row.id }}</strong>
              <span v-if="row.has_preset" class="shrink-0 chip-warm" data-preset-badge="existing">{{ t("discovery.hasPreset") }}</span>
            </span>
            <span v-if="row.preset?.model && row.preset.model !== row.id" class="block truncate kt-text-caption font-mono text-warm-500">{{ row.preset.model }}</span>
            <span v-else-if="row.name && row.name !== row.id" class="block truncate kt-text-caption font-mono text-warm-500">{{ row.id }}</span>
            <span v-if="row.reasoning_levels?.length" class="flex flex-wrap items-center gap-1" :title="row.reasoning_levels.join(', ')" data-reasoning-levels>
              <span class="kt-text-caption text-warm-500 mr-0.5">{{ t("discovery.reasoning") }}</span>
              <span v-for="level in row.reasoning_levels.slice(0, LEVELS_SHOWN)" :key="level" class="px-1.5 rounded border border-warm-200 dark:border-warm-700 kt-text-micro leading-4 font-mono text-warm-600 dark:text-warm-300" data-reasoning-level>{{ level }}</span>
              <span v-if="row.reasoning_levels.length > LEVELS_SHOWN" class="kt-text-micro text-warm-500">+{{ row.reasoning_levels.length - LEVELS_SHOWN }}</span>
            </span>
          </span>
          <span v-if="row.context_window || row.max_context" class="shrink-0 kt-text-caption text-warm-500" data-context>{{ t("settings.models.metaContext", { size: formatCount(row.context_window || row.max_context) }) }}</span>
          <span class="text-warm-500" :class="row.has_preset ? 'i-carbon-chevron-right' : 'i-carbon-add'" />
        </button>
        <KButton v-if="matches.length > limit" variant="ghost" @click="limit += 50">{{ t("discovery.more", { count: matches.length - limit }) }}</KButton>
      </div>
    </div>
    <template #footer>
      <div class="flex flex-wrap items-center gap-x-5 gap-y-1 [&>button]:!px-0">
        <KButton variant="ghost" class="hover:!bg-transparent hover:underline" data-control="model.blank" @click="leave('blank', provider)">{{ t("settings.models.byHand") }}</KButton>
        <KButton variant="ghost" class="hover:!bg-transparent hover:underline" data-own-server @click="leave('own-server')">{{ t("settings.models.ownServer") }}</KButton>
        <KButton v-if="chosen" variant="ghost" class="hover:!bg-transparent hover:underline" @click="leave('configure', provider)">{{ t("discovery.configure") }}</KButton>
      </div>
    </template>
  </el-dialog>
</template>
<script setup>
import { computed, ref, shallowRef, watch } from "vue"
import KButton from "@/design/ActionButton.vue"
import { formatCount } from "@/features/settings/models/presetModel"
import { providerName } from "@/features/models/inventory/providerName"
import { settingsAPI } from "@/platform/api/api"
import { useI18n } from "@/platform/i18n/i18n"
import { bindProviderPresets, loadProviderModels, providerModelsEntry } from "@/platform/api/providerModels"
import { CLOCK, dateText } from "@/platform/time/dateText"
import { tablesAge } from "@/platform/ws/serverChanges/tables"
/** Adds a model: those a provider offers, one described by hand, or a server of one's own. */
const props = defineProps({
  modelValue: Boolean,
  presets: { type: Array, default: () => [] },
  backends: { type: Array, default: () => [] },
  from: { type: String, default: "" }, // the provider to start with
})
const emit = defineEmits(["update:modelValue", "pick", "existing", "configure", "blank", "own-server"])
const { t } = useI18n()
const LEVELS_SHOWN = 6
const limit = ref(50)
const provider = ref(""),
  query = ref(""),
  entry = shallowRef(null)
const rows = computed(() =>
  bindProviderPresets(entry.value?.rows.value || [], props.presets, provider.value).flatMap((row) => {
    if (!row.preset_choices?.length) return row
    return row.preset_choices.map((name) => ({ ...row, name, preset: { ...row.preset, name } }))
  }),
)
const loading = computed(() => Boolean(entry.value?.loading.value))
const busy = computed(() => loading.value && !entry.value.hasLoaded.value)
const error = computed(() => (entry.value?.failed.value ? entry.value.errorDetail.value || t("discovery.failed") : ""))
const fetchedAt = computed(() => entry.value?.fetchedAt.value || "")
const usableFirst = (a, b) => Number(Boolean(b.available)) - Number(Boolean(a.available))
const available = computed(() => props.backends.filter((b) => b.model_discovery).sort(usableFirst))
const chosen = computed(() => available.value.find((b) => b.name === provider.value))
function labelOf(backend) {
  const name = providerName(backend.name, backend.built_in !== false, backend.title)
  return backend.available ? name : `${name} · ${t("settings.models.noKey")}`
}
const matches = computed(() => {
  const needle = query.value.trim().toLowerCase()
  const found = rows.value.filter((row) => [row.id, row.name, row.preset?.name, row.preset?.model].join(" ").toLowerCase().includes(needle))
  // What is not in KT yet comes first: it is what somebody adding a model looks for.
  return found.sort((a, b) => Number(Boolean(a.has_preset)) - Number(Boolean(b.has_preset)))
})
watch([query, provider, () => props.modelValue], () => {
  limit.value = 50
})
// Cached rows show at once; a stale list or the Refresh button refetches.
function load(refresh = false) {
  if (!props.modelValue || !provider.value) {
    entry.value = null
    return
  }
  entry.value = providerModelsEntry(settingsAPI, provider.value)
  loadProviderModels(settingsAPI, provider.value, { refresh })
}
function formatFetchedAt(iso) {
  const time = new Date(iso)
  return Number.isNaN(time.getTime()) ? iso : dateText(time, CLOCK)
}
watch(
  available,
  (items) => {
    if (!items.some((b) => b.name === provider.value)) provider.value = (items.find((b) => b.available) || items.find((b) => b.name === "opencode-go") || items[0])?.name || ""
  },
  { immediate: true },
)
watch(
  () => props.modelValue,
  (open) => {
    if (open && available.value.some((b) => b.name === props.from)) provider.value = props.from
  },
  { immediate: true },
)
watch(
  [() => props.modelValue, provider],
  () => {
    query.value = ""
    load()
  },
  { immediate: true },
)
watch(tablesAge, () => load())
function leave(event, ...args) {
  emit("update:modelValue", false)
  emit(event, ...args)
}
function choose(row) {
  if (row.has_preset && row.preset?.name) emit("existing", { provider: provider.value, name: row.preset.name })
  else emit("pick", row.preset)
  emit("update:modelValue", false)
}
</script>
