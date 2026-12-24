<template>
  <div class="kt-tap h-full flex flex-col bg-warm-50 dark:bg-warm-950 overflow-hidden">
    <!-- Header row: tab toggle + search + actions -->
    <div class="flex items-center gap-2 px-3 pt-3 shrink-0 flex-wrap">
      <div class="flex items-center gap-0.5 rounded bg-warm-100 dark:bg-warm-800 p-0.5 min-w-0 overflow-x-auto scrollbar-none" @wheel="wheelAlong">
        <button v-for="tab in tabs" :key="tab.id" type="button" :aria-pressed="activeTab === tab.id" :data-test="`library-${tab.id}`" class="px-2.5 max-sm:px-2 py-1 rounded kt-text-body font-medium whitespace-nowrap transition-colors" :class="activeTab === tab.id ? 'bg-white dark:bg-warm-900 text-iolite dark:text-iolite-light shadow-sm' : 'text-warm-600 dark:text-warm-300 hover:text-warm-800 dark:hover:text-warm-200'" @click="activeTab = tab.id">
          {{ tab.label }}
          <span v-if="tab.count != null" class="ml-1 kt-text-caption text-warm-500 font-normal">({{ tab.count }})</span>
        </button>
      </div>

      <div class="relative flex-1 min-w-[12rem]" :class="activeTab === 'pearls' ? '' : 'max-sm:basis-[calc(100%-6.5rem)]'">
        <span class="absolute left-2 top-1/2 -translate-y-1/2 i-carbon-search kt-text-body text-warm-400 pointer-events-none" aria-hidden="true" />
        <input v-model="query" type="search" data-control="library.search" class="input-field !pl-7 !py-1 !kt-text-body" :placeholder="searchPlaceholder" />
      </div>

      <button type="button" class="btn-icon !w-7 !h-7" :title="t('library.refresh')" :disabled="loading" @click="onRefresh">
        <span class="i-carbon-renew kt-text-body" :class="{ 'kohaku-pulse': loading }" />
      </button>

      <button v-if="auth.mayChangeHost && activeTab === 'installed'" type="button" class="btn-secondary max-sm:order-1 !py-1 !px-2 !kt-text-body" :disabled="updatingAll || gitInstalled.length === 0" :title="gitInstalled.length === 0 ? t('library.updateAll.none') : t('library.updateAll.hint', { n: gitInstalled.length })" @click="onUpdateAll">
        <span class="i-carbon-renew kt-text-body mr-1" :class="{ 'kohaku-pulse': updatingAll }" />
        {{ t("library.updateAll") }}
      </button>

      <button v-if="auth.mayChangeHost && activeTab !== 'pearls'" type="button" class="btn-secondary max-sm:order-1 !py-1 !px-2 !kt-text-body" :title="t('library.fromSource.hint')" data-control="library.from-source" @click="installFromSourceOpen = true">
        <span class="i-carbon-add kt-text-body mr-1" />
        {{ t("library.fromSource") }}
      </button>

      <button v-if="auth.mayChangeHost && activeTab !== 'pearls'" type="button" class="btn-icon !w-7 !h-7" :title="t('library.sources')" @click="sourcesOpen = true">
        <span class="i-carbon-settings kt-text-body" />
      </button>
    </div>

    <!-- Tag chips (browse-tab only) -->
    <div v-if="activeTab === 'browse' && allTags.length" class="flex flex-wrap gap-1 shrink-0 px-3 pt-2 [@media(pointer:coarse)]:flex-nowrap [@media(pointer:coarse)]:overflow-x-auto scrollbar-none">
      <button type="button" class="chip !kt-text-body shrink-0 justify-center" :class="!activeTag ? 'chip-iolite' : 'chip-warm hover:bg-warm-200 dark:hover:bg-warm-700'" @click="activeTag = null">{{ t("library.allTags") }}</button>
      <button v-for="tag in allTags" :key="tag" type="button" class="chip !kt-text-body shrink-0 justify-center" :class="activeTag === tag ? 'chip-iolite' : 'chip-warm hover:bg-warm-200 dark:hover:bg-warm-700'" @click="activeTag = activeTag === tag ? null : tag">
        {{ tag }}
      </button>
    </div>

    <!-- Status / error banner -->
    <div v-if="errorText" class="mx-3 mt-2 rounded border border-coral/40 px-3 py-2 kt-text-caption text-coral shrink-0 flex items-center gap-3">
      <span class="flex-1 min-w-0">{{ errorText }}</span>
      <button type="button" class="kt-tap-around shrink-0 font-medium hover:underline disabled:opacity-50" :disabled="loading" data-test="library-retry" @click="onRefresh">{{ t("common.retry") }}</button>
    </div>
    <div v-else-if="activeTab === 'browse' && marketplace.unanswered.length" class="mx-3 mt-2 rounded border border-amber/40 bg-amber/10 px-3 py-1.5 kt-text-caption text-amber-shadow dark:text-amber-light shrink-0 flex items-center gap-3" data-test="library-unanswered">
      <span class="flex-1 min-w-0 [overflow-wrap:anywhere]" :title="marketplace.unanswered.map((source) => source.error).join('\n')">{{ silentText }}</span>
      <button type="button" class="kt-tap-around shrink-0 font-medium hover:underline disabled:opacity-50" :disabled="loading" data-test="library-retry" @click="onRefresh">{{ t("common.retry") }}</button>
    </div>

    <!-- Content -->
    <div class="flex-1 overflow-y-auto p-3">
      <LibraryModules v-if="activeTab === 'modules'" ref="modulesEl" :query="query" @count="moduleCount = $event" />
      <PearlLibrary v-else-if="activeTab === 'pearls'" ref="pearlsEl" :query="query" @count="pearlCount = $event" />
      <!-- Loading skeleton (only when truly empty) -->
      <div v-else-if="loading && currentList.length === 0" class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-2">
        <div v-for="i in 6" :key="i" class="card p-3 animate-pulse flex flex-col gap-2">
          <div class="flex gap-2">
            <div class="w-9 h-9 rounded-lg bg-warm-200 dark:bg-warm-800" />
            <div class="flex-1 space-y-1.5">
              <div class="h-3 w-1/2 bg-warm-200 dark:bg-warm-800 rounded" />
              <div class="h-2.5 w-3/4 bg-warm-200 dark:bg-warm-800 rounded" />
            </div>
          </div>
          <div class="space-y-1">
            <div class="h-2.5 bg-warm-200 dark:bg-warm-800 rounded" />
            <div class="h-2.5 w-5/6 bg-warm-200 dark:bg-warm-800 rounded" />
          </div>
        </div>
      </div>

      <!-- Empty state -->
      <div v-else-if="currentList.length === 0" v-show="!errorText" class="flex flex-col items-center text-center gap-2 py-12">
        <span class="i-carbon-search-locate kt-text-h2 text-warm-400 dark:text-warm-600" aria-hidden="true" />
        <h3 class="kt-text-body font-semibold text-warm-700 dark:text-warm-300">
          {{ emptyTitle }}
        </h3>
        <p class="kt-text-caption text-warm-500 max-w-xs">{{ emptyHint }}</p>
        <button v-if="query || activeTag" class="btn-secondary !py-1 !px-2.5 !kt-text-body mt-1" @click="clearFilters">{{ t("library.clearFilters") }}</button>
      </div>

      <!-- Browse: card grid -->
      <div v-else-if="activeTab === 'browse'" class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-2">
        <CatalogCard v-for="pkg in currentList" :key="pkgKey(pkg)" :pkg="pkg" :installed="installedByName.get(pkg.name) || null" :updating="updatingSet.has(installedByName.get(pkg.name)?.name)" @install="onInstall" @update="onUpdate" @tag-click="onTagClick" />
      </div>

      <!-- Installed: section header + accordion (one row per package,
           expand to see contributed creatures / terrariums / tools /
           plugins / llm_presets / io / triggers / skills / commands /
           user_commands / prompts). -->
      <div v-else class="flex flex-col gap-2">
        <h2 class="kt-text-body font-semibold text-warm-700 dark:text-warm-300 px-1">
          {{ t("library.installedTitle") }}
          <span class="kt-text-caption font-normal text-warm-500"> ({{ currentList.length }}) </span>
        </h2>
        <InstalledPackagesAccordion :packages="currentList" :marketplace-by-name="marketplaceByName" :updating-set="updatingSet" @update="onUpdate" @uninstall="onUninstall" @edit-files="onEditFiles" @open-studio="onOpenStudio" />
      </div>
    </div>

    <!-- Status footer -->
    <div v-if="activeTab === 'browse' || activeTab === 'installed'" class="flex items-center justify-between kt-text-caption text-warm-500 px-3 py-2 shrink-0 border-t border-warm-200 dark:border-warm-700">
      <span>
        {{ activeTab === "browse" ? t("library.shown.browse", { shown: currentList.length, total: marketplace.packages.length }) : t("library.shown.installed", { shown: currentList.length, total: installed.length }) }}
      </span>
      <span v-if="marketplace.lastFetched">{{ t("library.refreshed", { time: relativeTime(marketplace.lastFetched, locale) }) }}</span>
    </div>

    <InstallConfirmModal :open="installOpen" :pkg="pendingInstall" @close="installOpen = false" @installed="onInstalled" />
    <InstallFromSourceModal :open="installFromSourceOpen" @close="installFromSourceOpen = false" @installed="onSourceInstalled" />
    <SourceListSettings :open="sourcesOpen" @close="sourcesOpen = false" />
    <PackageFilesDrawer v-model="filesOpen" :package-name="filesTarget" />
  </div>
</template>

<script setup>
import { computed, onMounted, ref, watch } from "vue"
import { ElMessage, ElMessageBox } from "element-plus"

import { wheelAlong } from "@/design/dom/wheelAlong"
import { useLibraryPlaceStore } from "@/features/canvas/library/libraryPlace"
import PearlLibrary from "@/features/canvas/library/PearlLibrary.vue"
import CatalogCard from "@/features/catalog/CatalogCard.vue"
import InstallConfirmModal from "@/features/catalog/InstallConfirmModal.vue"
import InstallFromSourceModal from "@/features/catalog/InstallFromSourceModal.vue"
import InstalledPackagesAccordion from "@/features/catalog/InstalledPackagesAccordion.vue"
import LibraryModules from "@/features/catalog/LibraryModules.vue"
import SourceListSettings from "@/features/catalog/SourceListSettings.vue"
import PackageFilesDrawer from "@/features/catalog/PackageFilesDrawer.vue"
import { packageName } from "@/features/catalog/packageName"
import { useAuthStore } from "@/platform/hosts/auth"
import { useMarketplaceStore } from "@/features/catalog/store/marketplace"
import { setAppMode } from "@/features/shell/rail/useAppMode"
import { useStudioWorkspace } from "@/features/shell/rail/useOpenStudio"
import { packagesAPI, registryAPI } from "@/platform/api/api"
import { useI18n } from "@/platform/i18n/i18n"
import { useServerChanged } from "@/platform/ws/serverChanges/useServerChanged"
import { relativeTime } from "@/platform/time/relativeTime"

// ``tabRequest`` counts how often ``initialTab`` was asked for again.
const props = defineProps({ initialTab: { type: String, default: "browse" }, tabRequest: { type: Number, default: 0 } })

const emit = defineEmits(["view"])

const { t, locale } = useI18n()
const auth = useAuthStore()
const marketplace = useMarketplaceStore()
const { openWorkspace } = useStudioWorkspace()

const activeTab = ref(["browse", "installed", "modules", "pearls"].includes(props.initialTab) ? props.initialTab : "browse")
watch(
  () => props.tabRequest,
  () => (activeTab.value = props.initialTab),
)
watch(activeTab, (view) => emit("view", view))
const modulesEl = ref(null)
const moduleCount = ref(null)
const pearlsEl = ref(null)
const pearlCount = ref(null)
const query = ref((activeTab.value === "pearls" && useLibraryPlaceStore().returnTo()?.query) || "")
const activeTag = ref(null)
const sourcesOpen = ref(false)
const installOpen = ref(false)
const installFromSourceOpen = ref(false)
const pendingInstall = ref(null)
const filesOpen = ref(false)
const filesTarget = ref("")

// Installed-packages list — one row per kt package (NOT per
// creature/terrarium) so the Installed tab can render each package
// as an accordion whose body shows every manifest contribution
// (creatures, terrariums, tools, plugins, llm_presets, io,
// triggers, skills, commands, user_commands, prompts).  Backed by
// ``/api/studio/packages`` which wraps ``packages.walk.list_packages``.
const installed = ref([])
const installedLoading = ref(false)
const installedError = ref("")
const updatingSet = ref(new Set())
const updatingAll = ref(false)

const tabs = computed(() => [
  { id: "browse", label: t("library.tab.browse"), count: marketplace.packages.length || null },
  { id: "installed", label: t("library.tab.installed"), count: installed.value.length || null },
  { id: "modules", label: t("library.tab.modules"), count: moduleCount.value || null },
  { id: "pearls", label: t("library.tab.pearls"), count: pearlCount.value || null },
])

const loading = computed(() => (activeTab.value === "browse" ? marketplace.loading : installedLoading.value))

const errorText = computed(() => {
  const err = activeTab.value === "browse" ? marketplace.error : installedError.value
  if (!err) return ""
  if (err?.response?.status === 503) return t("library.sources.noAnswer")
  return typeof err === "string" ? err : err?.response?.data?.detail || err?.message || String(err)
})

const allTags = computed(() => marketplace.allTags)
const silentText = computed(() => {
  const names = marketplace.unanswered.map((source) => source.alias || source.url).join(", ")
  return t("library.sources.silent", { n: marketplace.unanswered.length, total: marketplace.sources.length, names })
})
// Browse-side "Installed" mark: match the marketplace card by EITHER
// the install-dir name OR the manifest name (a rename via
// ``kt install --name X`` decouples them).
const installedByName = computed(() => {
  const found = new Map()
  for (const p of installed.value) {
    if (p.manifest_name) found.set(p.manifest_name, p)
  }
  for (const p of installed.value) {
    if (p.name) found.set(p.name, p)
  }
  return found
})
// "Update all" target list: non-editable packages.  ``registryAPI.updateAll``
// already filters out non-git internally, so we just exclude editable
// here.  Empty list → button is disabled.
const gitInstalled = computed(() => installed.value.filter((p) => !p.editable))

const searchPlaceholder = computed(() => {
  if (activeTab.value === "pearls") return t("library.search.pearls")
  if (activeTab.value === "modules") return moduleCount.value ? t("library.search.modulesN", { n: moduleCount.value }) : t("library.search.modules")
  const n = activeTab.value === "browse" ? marketplace.packages.length : installed.value.length
  return n ? t(`library.search.${activeTab.value}N`, { n }) : t(`library.search.${activeTab.value}`)
})

const currentList = computed(() => {
  if (activeTab.value === "browse") {
    return marketplace.search({ query: query.value, tag: activeTag.value })
  }
  const q = query.value.trim().toLowerCase()
  return installed.value.filter((pkg) => {
    if (!q) return true
    return (packageName(pkg, t) || "").toLowerCase().includes(q) || (pkg.description || "").toLowerCase().includes(q)
  })
})

const emptyTitle = computed(() => {
  if (activeTab.value === "browse") return t("library.empty.browse")
  return t(installed.value.length ? "library.empty.installed" : "library.empty.none")
})
const emptyHint = computed(() => {
  if (activeTab.value === "browse") {
    if (marketplace.packages.length === 0) return t("library.empty.load")
    return t("library.empty.otherTag")
  }
  if (installed.value.length === 0) return t("library.empty.first")
  return t("library.empty.other")
})

function pkgKey(pkg) {
  return `${pkg.name}:${pkg.version || pkg.versions?.[0]?.tag || "?"}`
}

function clearFilters() {
  query.value = ""
  activeTag.value = null
}

// Bound store getter passed to the accordion so it can flag
// "update available" per-row without importing the store itself.
const marketplaceByName = (name) => marketplace.byName(name)

async function loadInstalled() {
  installedLoading.value = true
  installedError.value = ""
  try {
    const data = await packagesAPI.list()
    if (Array.isArray(data)) {
      installed.value = data
    } else if (data && typeof data === "object") {
      const out = []
      for (const [type, arr] of Object.entries(data)) {
        if (Array.isArray(arr)) for (const it of arr) out.push({ ...it, type })
      }
      installed.value = out
    } else {
      installed.value = []
    }
  } catch (err) {
    installedError.value = err?.response?.data?.detail || err?.message || String(err)
    installed.value = []
  } finally {
    installedLoading.value = false
  }
}

async function onRefresh() {
  if (activeTab.value === "modules") {
    await modulesEl.value?.load()
  } else if (activeTab.value === "pearls") {
    await pearlsEl.value?.load(true)
  } else if (activeTab.value === "browse") {
    await marketplace.invalidate()
    // Browse-tab refresh may surface new updates → re-scan installed
    // so "update available" badges stay accurate.
    await loadInstalled()
  } else {
    await loadInstalled()
  }
}

function onInstall(pkg) {
  // Browse-tab click → marketplace spec install confirm modal.
  pendingInstall.value = pkg
  installOpen.value = true
}

async function onInstalled() {
  await loadInstalled()
  activeTab.value = "installed"
}

async function onSourceInstalled() {
  installFromSourceOpen.value = false
  await loadInstalled()
  activeTab.value = "installed"
}

async function onUninstall(pkg) {
  try {
    await ElMessageBox.confirm(t("library.uninstall.ask", { name: pkg.name }), t("library.confirm"), {
      type: "warning",
      confirmButtonText: t("library.uninstall"),
      cancelButtonText: t("library.cancel"),
    })
  } catch {
    return
  }
  try {
    await registryAPI.uninstall(pkg.name)
    ElMessage.success(t("library.uninstall.done", { name: pkg.name }))
    await loadInstalled()
  } catch (err) {
    ElMessage.error(err?.response?.data?.detail || err?.message || String(err))
  }
}

async function onUpdate(pkg) {
  const next = new Set(updatingSet.value)
  next.add(pkg.name)
  updatingSet.value = next
  try {
    const r = await registryAPI.update(pkg.name)
    if (r?.status === "newest") ElMessage.info(t("library.update.newest", { name: pkg.name }))
    else ElMessage.success([t("library.update.done", { name: pkg.name }), ...(r?.message || "").split("\n").slice(1)].join(" · "))
    await loadInstalled()
  } catch (err) {
    ElMessage.error(err?.response?.data?.detail || err?.message || String(err))
  } finally {
    const cleared = new Set(updatingSet.value)
    cleared.delete(pkg.name)
    updatingSet.value = cleared
  }
}

async function onUpdateAll() {
  if (gitInstalled.value.length === 0) return
  updatingAll.value = true
  try {
    const r = await registryAPI.updateAll()
    const lines = (r.messages || []).join("\n")
    await ElMessageBox.alert(lines || t("library.updateAll.nothing"), t("library.updateAll.result", { updated: r.updated || 0, skipped: r.skipped || 0 }), { confirmButtonText: t("library.close") }).catch(() => {})
    await loadInstalled()
  } catch (err) {
    ElMessage.error(err?.response?.data?.detail || err?.message || String(err))
  } finally {
    updatingAll.value = false
  }
}

function onEditFiles(pkg) {
  filesTarget.value = pkg.name
  filesOpen.value = true
}

/** Shows the folder of a linked package, or the local project, in Studio. */
async function onOpenStudio(pkg) {
  try {
    await openWorkspace(`@${pkg.name}`)
  } catch {
    return
  }
  setAppMode("studio")
}

function onTagClick(tag) {
  activeTag.value = tag
  activeTab.value = "browse"
}

watch(
  activeTab,
  (tab) => {
    if (tab === "browse" && marketplace.packages.length === 0) {
      marketplace.fetch().catch(() => {})
    } else if (tab === "installed") {
      loadInstalled()
    }
  },
  { immediate: true },
)

onMounted(() => {
  marketplace.fetch().catch(() => {})
  loadInstalled()
})
useServerChanged(["packages"], loadInstalled)
// The list of libraries is one of the settings.
useServerChanged(["settings"], () => marketplace.fetch({ force: true }))
</script>
