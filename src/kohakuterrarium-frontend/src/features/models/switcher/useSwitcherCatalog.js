import { computed, ref, shallowRef, watch } from "vue"

import { olderPackageOf } from "@/features/models/inventory/olderPackage"
import { useSharedT } from "@/platform/i18n/sharedT.js"
import {
  bindProviderPresets,
  loadProviderModels,
  providerModelsEntry,
} from "@/platform/api/providerModels.js"
import { tablesAge } from "@/platform/ws/serverChanges/tables.js"

// Discovery is an optional host capability. Only the provider being viewed
// contacts its upstream, and only an explicit save can create a preset.
// Catalogs come from the shared provider-models cache: cached rows show at
// once and a stale list revalidates in the background. A provider opens on the models
// KT has for it, and on its own list where KT has none.
export function useSwitcherCatalog(inventory, open, provider) {
  const t = useSharedT()
  const { catalog: api, models: presets, hasLoaded } = inventory
  const known = ref([])
  const providers = computed(() => known.value.filter((b) => b.model_discovery))
  const entry = shallowRef(null)
  const rows = computed(() =>
    bindProviderPresets(
      entry.value?.rows.value || [],
      presets.value,
      provider.value,
      hasLoaded?.value,
    ),
  )
  const busy = computed(() => Boolean(entry.value?.loading.value && !entry.value.hasLoaded.value))
  const error = computed(() =>
    entry.value?.failed.value
      ? entry.value.errorDetail.value || t("switcher.providerModelsFailed")
      : "",
  )
  const fetchedAt = computed(() => entry.value?.fetchedAt.value || "")
  const providersError = ref("")
  const sourceOverride = ref(null)
  const showSaved = computed({
    get: () =>
      sourceOverride.value ??
      (hasLoaded?.value === false ||
        presets.value.some((p) => (p.provider || p.login_provider) === provider.value)),
    set: (saved) => {
      sourceOverride.value = saved
    },
  })
  const selectedId = ref("")
  const refreshIndex = ref(0)
  const retryProviders = ref(0)
  const backend = computed(() => providers.value.find((b) => b.name === provider.value))
  // A provider without a list may come from a package that is behind.
  const behind = computed(() => olderPackageOf(known.value, provider.value))
  const visible = computed(() => Boolean(backend.value) && !showSaved.value)
  const selected = computed(() => rows.value.find((row) => row.id === selectedId.value))

  watch(
    [open, retryProviders, tablesAge],
    async ([isOpen], _, onCleanup) => {
      let current = true
      onCleanup(() => {
        current = false
      })
      providersError.value = ""
      if (!isOpen || !api) {
        known.value = []
        return
      }
      try {
        const { backends } = await api.getBackends()
        if (current) known.value = backends
      } catch (cause) {
        if (current)
          providersError.value = cause?.response?.data?.detail || t("switcher.catalogsFailed")
      }
    },
    { flush: "sync" },
  )

  watch(
    open,
    () => {
      sourceOverride.value = null
    },
    { flush: "sync" },
  )
  watch(
    [open, provider, visible, refreshIndex],
    ([isOpen, name, showCatalog, index], previous) => {
      const forced = previous !== undefined && index !== previous[3]
      if (!forced) selectedId.value = ""
      if (!isOpen || !showCatalog || !api) {
        entry.value = null
        return
      }
      entry.value = providerModelsEntry(api, name)
      loadProviderModels(api, name, { refresh: forced })
    },
    { flush: "sync" },
  )
  watch(tablesAge, () => {
    if (entry.value) loadProviderModels(api, provider.value)
  })
  watch(rows, (list) => {
    if (selectedId.value && !list.some((row) => row.id === selectedId.value)) selectedId.value = ""
  })
  return {
    providers,
    backend,
    behind,
    visible,
    showSaved,
    selectedId,
    selected,
    rows,
    busy,
    error,
    fetchedAt,
    providersError,
    refresh() {
      if (providersError.value) retryProviders.value++
      else refreshIndex.value++
      return entry.value?.inFlight
    },
    // Plain (non-forced) reload of the current entry. After saveProfile
    // invalidated the provider-models cache this rebinds rows against the new
    // saved preset without an upstream fetch or manual registry recheck.
    load() {
      if (!entry.value) return Promise.resolve()
      return loadProviderModels(api, provider.value, {})
    },
  }
}
