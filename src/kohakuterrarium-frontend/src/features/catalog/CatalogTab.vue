<template>
  <div class="kt-tap kt-pane h-full flex flex-col bg-warm-50 dark:bg-warm-950 overflow-hidden [@media(max-width:767px)_and_(max-height:700px),(max-height:480px)]:overflow-y-auto">
    <!-- On a low screen what stands above the list scrolls with it. -->
    <!-- Header row: tab toggle + search + actions -->
    <div class="flex items-center gap-2 px-3 tight:px-4 pt-3 shrink-0 flex-wrap">
      <Segments v-model="activeTab" :options="tabs" :label="t('lab.library.title')" test-id="library" />

      <div class="relative flex-1 min-w-[min(12rem,100%)] tight:basis-[calc(100%-6.5rem)] tight:order-1">
        <span class="absolute left-2 top-1/2 -translate-y-1/2 i-carbon-search kt-text-body text-warm-400 pointer-events-none" aria-hidden="true" />
        <input v-model="query" type="search" data-control="library.search" class="input-field !pl-7 !py-1 !kt-text-body" :placeholder="searchPlaceholder" />
      </div>

      <button type="button" class="btn-icon tight:order-1 !w-7 !h-7" :title="t('library.refresh')" :disabled="loading" @click="onRefresh">
        <span class="i-carbon-renew kt-text-body" :class="{ 'kohaku-pulse': loading }" />
      </button>

      <LessonEntry v-if="activeTab === 'browse'" id="library" class="tight:order-1" />

      <SitePicker v-if="activeTab !== 'modules'" v-model="machine" :label="t('library.machine')" execution-target data-test="library-machine" />

      <button v-if="auth.mayChangeHost && activeTab === 'installed' && !elsewhere" type="button" class="btn-secondary tight:order-2 !py-1 !px-2 !kt-text-body" :disabled="updatingAll || gitInstalled.length === 0" :title="gitInstalled.length === 0 ? t('library.updateAll.none') : t('library.updateAll.hint', { n: gitInstalled.length })" @click="onUpdateAll">
        <span class="i-carbon-renew kt-text-body mr-1" :class="{ 'kohaku-pulse': updatingAll }" />
        {{ t("library.updateAll") }}
      </button>

      <button v-if="auth.mayChangeHost" type="button" class="btn-secondary tight:order-2 !py-1 !px-2 !kt-text-body" :title="t('library.fromSource.hint')" data-control="library.from-source" @click="installFromSourceOpen = true">
        <span class="i-carbon-add kt-text-body mr-1" />
        {{ t("library.fromSource") }}
      </button>

      <button v-if="auth.mayChangeHost" type="button" class="btn-icon tight:order-1 !w-7 !h-7" :title="t('library.sources')" @click="sourcesOpen = true">
        <span class="i-carbon-settings kt-text-body" />
      </button>
    </div>

    <!-- Tags (browse-tab only) -->
    <ChoiceRow v-if="activeTab === 'browse' && allTags.length" :model-value="activeTag || ''" :options="[{ id: '', label: t('library.allTags') }, ...allTags.map((tag) => ({ id: tag, label: tag }))]" class="shrink-0 mt-0.5 px-3 tight:px-4 [@media(pointer:fine)]:flex-wrap [@media(pointer:fine)]:!gap-1.5" test-id="library-tag" @update:model-value="activeTag = $event === activeTag ? null : $event || null" />

    <!-- Status / error banner -->
    <div v-if="errorText" class="mx-3 tight:mx-4 mt-2 rounded border border-coral/40 px-3 py-2 kt-text-caption text-coral shrink-0 flex items-center gap-3">
      <span class="flex-1 min-w-0">{{ errorText }}</span>
      <button type="button" class="kt-tap-around shrink-0 font-medium hover:underline disabled:opacity-50" :disabled="loading" data-test="library-retry" @click="onRefresh">{{ t("common.retry") }}</button>
    </div>
    <div v-else-if="activeTab === 'browse' && marketplace.unanswered.length" class="mx-3 tight:mx-4 mt-2 rounded border border-amber/40 bg-amber/10 px-3 py-1.5 kt-text-caption text-amber-shadow dark:text-amber-light shrink-0 flex items-center gap-3" data-test="library-unanswered">
      <span class="flex-1 min-w-0 [overflow-wrap:anywhere]" :title="marketplace.unanswered.map((source) => source.error).join('\n')">{{ silentText }}</span>
      <button type="button" class="kt-tap-around shrink-0 font-medium hover:underline disabled:opacity-50" :disabled="loading" data-test="library-retry" @click="onRefresh">{{ t("common.retry") }}</button>
    </div>

    <NewCodeLine class="mx-3 tight:mx-4 mt-2" />

    <!-- Content -->
    <div class="flex-1 overflow-y-auto p-3 tight:px-4 [@media(max-width:767px)_and_(max-height:700px),(max-height:480px)]:flex-none [@media(max-width:767px)_and_(max-height:700px),(max-height:480px)]:overflow-visible">
      <LibraryModules v-if="activeTab === 'modules'" ref="modulesEl" :query="query" @count="moduleCount = $event" />
      <!-- Loading skeleton (only when truly empty) -->
      <div v-else-if="loading && currentList.length === 0" class="grid grid-cols-3 lt-lg:grid-cols-2 narrow:grid-cols-2 tight:grid-cols-1 gap-2">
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
      <div v-else-if="activeTab === 'browse'" class="grid grid-cols-3 lt-lg:grid-cols-2 narrow:grid-cols-2 tight:grid-cols-1 gap-2">
        <template v-for="part in browseParts" :key="part.id">
          <h2 v-if="part.title" class="m-0 col-span-full px-1 kt-text-body font-semibold text-warm-700 dark:text-warm-300" :class="part.id === 'others' ? 'mt-3' : ''" :data-test="`library-${part.id}`">{{ part.title }}</h2>
          <CatalogCard v-for="pkg in part.packages" :key="pkgKey(pkg)" :pkg="pkg" :about="about(pkg)" :installed="installedByName.get(pkg.name) || null" :updating="updatingSet.has(installedByName.get(pkg.name)?.name)" @install="onInstall" @update="onUpdate" @tag-click="onTagClick" />
        </template>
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
        <InstalledPackagesAccordion :packages="currentList" :marketplace-by-name="marketplaceByName" :updating-set="updatingSet" :elsewhere="elsewhere" :fresh="fresh" @run="toRun = $event" @update="onUpdate" @uninstall="onUninstall" @edit-files="onEditFiles" @open-studio="onOpenStudio" />
      </div>
    </div>

    <!-- Status footer -->
    <div v-if="activeTab === 'browse' || activeTab === 'installed'" class="flex items-center justify-between kt-text-caption text-warm-500 px-3 tight:px-4 py-2 shrink-0 border-t border-warm-200 dark:border-warm-700">
      <span>
        {{ activeTab === "browse" ? t("library.shown.browse", { shown: currentList.length, total: marketplace.packages.length }) : t("library.shown.installed", { shown: currentList.length, total: installed.length }) }}
      </span>
      <span v-if="marketplace.lastFetched">{{ t("library.refreshed", { time: relativeTime(marketplace.lastFetched, locale) }) }}</span>
    </div>

    <InstallConfirmModal :open="installOpen" :pkg="pendingInstall" :on-node="target" @close="installOpen = false" @installed="onInstalled" />
    <InstallFromSourceModal :open="installFromSourceOpen" :on-node="target" @close="installFromSourceOpen = false" @installed="onSourceInstalled" />
    <SourceListSettings :open="sourcesOpen" @close="sourcesOpen = false" />
    <NewSessionDialog v-if="toRun" :mode="toRun.mode" :initial-config="toRun.config" @close="toRun = null" />
    <PackageFilesDrawer v-model="filesOpen" :package-name="filesTarget" />
  </div>
</template>

<script setup>
import { computed, onMounted, ref, watch } from "vue"
import { ElMessage, ElMessageBox } from "element-plus"

import Segments from "@/design/choice/Segments.vue"
import ChoiceRow from "@/design/choice/ChoiceRow.vue"
import CatalogCard from "@/features/catalog/CatalogCard.vue"
import InstallConfirmModal from "@/features/catalog/InstallConfirmModal.vue"
import InstallFromSourceModal from "@/features/catalog/InstallFromSourceModal.vue"
import InstalledPackagesAccordion from "@/features/catalog/InstalledPackagesAccordion.vue"
import LibraryModules from "@/features/catalog/LibraryModules.vue"
import SourceListSettings from "@/features/catalog/SourceListSettings.vue"
import PackageFilesDrawer from "@/features/catalog/PackageFilesDrawer.vue"
import SitePicker from "@/features/cluster/SitePicker.vue"
import NewCodeLine from "@/features/catalog/newer/NewCodeLine.vue"
import { tellDone, tellUpdated, tellUpdatedAll } from "@/features/catalog/newer/updateTold"
import { packageName } from "@/features/catalog/packageName"
import { usersOf } from "@/features/catalog/packageUse"
import { updateFor } from "@/features/catalog/updates"
import { useAuthStore } from "@/platform/hosts/auth"
import { useMarketplaceStore } from "@/features/catalog/store/marketplace"
import { marketplaceAPI } from "@/features/catalog/store/marketplaceApi"
import NewSessionDialog from "@/features/newSession/NewSessionDialog.vue"
import { setAppMode } from "@/state/tabs/useAppMode"
import { openWorkspace } from "@/state/tabs/studioDoor"
import { packagesAPI, registryAPI, runtimeGraphAPI } from "@/platform/api/api"
import { saidOfUpdate } from "@/features/chat/message/refused/refusedTool.js"
import LessonEntry from "@/features/pointing/lessons/LessonEntry.vue"
import { useI18n } from "@/platform/i18n/i18n"
import { useServerChanged } from "@/platform/ws/serverChanges/useServerChanged"
import { relativeTime } from "@/platform/time/relativeTime"

// ``tabRequest`` counts how often ``initialTab`` was asked for again.
// ``initialMachine`` is the machine whose packages are shown first, this one without.
const props = defineProps({ initialTab: { type: String, default: "browse" }, initialMachine: { type: String, default: "" }, tabRequest: { type: Number, default: 0 } })

const emit = defineEmits(["view"])

const { t, locale, describe } = useI18n()
const auth = useAuthStore()
const marketplace = useMarketplaceStore()

// The machine that the packages are on. The picker says "" when it left.
const THIS_MACHINE = "_host"
const machine = ref(props.initialMachine || THIS_MACHINE)
const target = computed(() => machine.value || THIS_MACHINE)
const elsewhere = computed(() => target.value !== THIS_MACHINE)
const activeTab = ref(["browse", "installed", "modules"].includes(props.initialTab) ? props.initialTab : "browse")
watch(
  () => props.tabRequest,
  () => {
    activeTab.value = props.initialTab
    machine.value = props.initialMachine || THIS_MACHINE
  },
)
watch(activeTab, (view) => emit("view", view))
const modulesEl = ref(null)
const moduleCount = ref(null)
const query = ref("")
const activeTag = ref(null)
const sourcesOpen = ref(false)
const installOpen = ref(false)
const installFromSourceOpen = ref(false)
const pendingInstall = ref(null)
const filesOpen = ref(false)
const filesTarget = ref("")
const fresh = ref("")
const toRun = ref(null)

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
  for (const p of installed.value.filter((one) => !one.missing)) {
    if (p.manifest_name) found.set(p.manifest_name, p)
  }
  for (const p of installed.value.filter((one) => !one.missing)) {
    if (p.name) found.set(p.name, p)
  }
  return found
})
// What "Update all" has to do; without any the button is disabled.
/** What an entry of the marketplace says it is for; an installed package may say it in more languages. */
const about = (pkg) => describe([pkg, installedByName.value.get(pkg.name)].find((one) => one?.description_i18n?.[locale.value]) || pkg)

const gitInstalled = computed(() => installed.value.filter((p) => p.updates))

const searchPlaceholder = computed(() => {
  if (activeTab.value === "modules") return moduleCount.value ? t("library.search.modulesN", { n: moduleCount.value }) : t("library.search.modules")
  const n = activeTab.value === "browse" ? marketplace.packages.length : installed.value.length
  return n ? t(`library.search.${activeTab.value}N`, { n }) : t(`library.search.${activeTab.value}`)
})

const currentList = computed(() => {
  if (activeTab.value === "browse") {
    return marketplace.search({ query: query.value, tag: activeTag.value, describe: about })
  }
  const q = query.value.trim().toLowerCase()
  return installed.value.filter((pkg) => {
    if (!q) return true
    return `${packageName(pkg, t)} ${describe(pkg)}`.toLowerCase().includes(q)
  })
})

/** What KT recommends stands first while nothing is searched for. */
const browseParts = computed(() => {
  const all = currentList.value
  const named = query.value.trim() || activeTag.value ? [] : marketplace.recommended
  const first = named.map((name) => all.find((pkg) => pkg.name === name)).filter(Boolean)
  if (!first.length) return [{ id: "all", packages: all }]
  return [
    { id: "recommended", title: t("library.recommended"), packages: first },
    { id: "others", title: t("library.others"), packages: all.filter((pkg) => !first.includes(pkg)) },
  ].filter((part) => part.packages.length)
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
/** The entry of the marketplace for an installed package, which may have another name here. */
const listedAs = (pkg) => marketplaceByName(pkg.name) || marketplaceByName(pkg.manifest_name)

async function loadInstalled() {
  const onNode = target.value
  installedLoading.value = true
  installedError.value = ""
  try {
    const data = await packagesAPI.list({ onNode })
    if (onNode !== target.value) return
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
    if (onNode !== target.value) return
    installedError.value = err?.response?.data?.detail || err?.message || String(err)
    installed.value = []
  } finally {
    if (onNode === target.value) installedLoading.value = false
  }
}

/** Who opens the Library asks what is newer; an answer comes after the list. */
async function lookForNewer() {
  const onNode = target.value
  const news = await packagesAPI.look({ onNode }).catch(() => false)
  if (news && onNode === target.value) await loadInstalled()
}

async function onRefresh() {
  if (activeTab.value === "modules") {
    await modulesEl.value?.load()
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

async function onInstalled(done) {
  fresh.value = done?.name || ""
  await loadInstalled()
  activeTab.value = "installed"
}

// The dialog stays while it has something to tell.
async function onSourceInstalled(done) {
  if (!done.notes?.length) installFromSourceOpen.value = false
  await onInstalled(done)
}

async function onUninstall(pkg) {
  const { graphs = [] } = await runtimeGraphAPI.snapshot().catch(() => ({}))
  const { running, needing } = usersOf(pkg, installed.value, graphs, target.value)
  const lines = [t("library.uninstall.ask", { name: pkg.name })]
  if (pkg.editable && !pkg.missing) lines.push(t("library.uninstall.folder", { path: pkg.path }))
  if (running.length) lines.push(t("library.uninstall.running", { names: running.join(", ") }))
  if (needing.length) lines.push(t("library.uninstall.needed", { names: needing.join(", ") }))
  try {
    await ElMessageBox.confirm(lines.join("\n"), t("library.confirm"), {
      type: "warning",
      customStyle: { whiteSpace: "pre-line" },
      confirmButtonText: t("library.uninstall"),
      cancelButtonText: t("library.cancel"),
    })
  } catch {
    return
  }
  try {
    const { notes } = await registryAPI.uninstall(pkg.name, { onNode: target.value })
    await loadInstalled()
    tellDone(t, t("library.uninstall.done", { name: pkg.name }), notes)
  } catch (err) {
    ElMessage.error(err?.response?.data?.detail || err?.message || String(err))
  }
}

async function onUpdate(pkg) {
  const next = new Set(updatingSet.value)
  next.add(pkg.name)
  updatingSet.value = next
  try {
    const onNode = target.value
    // A copied one has no address to ask, but the marketplace may have it. One that was
    // asked for by its version stays at it until it is installed without.
    const asks = pkg.updates === false || (pkg.pinned && updateFor(pkg, listedAs(pkg)))
    const listed = asks && !pkg.lacks?.length ? listedAs(pkg) : null
    const r = listed ? await marketplaceAPI.install({ spec: `@${listed.name}`, name: pkg.name, onNode }) : await registryAPI.update(pkg.name, { onNode })
    await loadInstalled()
    tellUpdated(t, pkg.name, r)
  } catch (err) {
    const message = saidOfUpdate(t, err?.response?.data?.detail || err?.message || String(err))
    ElMessage.error({ message, customClass: "whitespace-pre-line" })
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
    await tellUpdatedAll(t, r)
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
  lookForNewer()
})
watch(target, () => {
  installed.value = []
  loadInstalled()
  lookForNewer()
})
useServerChanged(["packages"], loadInstalled)
// The list of libraries is one of the settings.
useServerChanged(["settings"], () => marketplace.fetch({ force: true }))
</script>
