<template>
  <div ref="rootEl" class="relative ml-3 mb-1.5">
    <button type="button" class="kt-v2-edge w-full min-h-9 py-1 px-2.5 rounded-lg border flex items-center gap-2 text-left hover:border-iolite/60 bg-[var(--kt-shell-rail)] dark:bg-warm-800/40" :title="ws.root || ''" :aria-expanded="open" data-test="studio-ws-switch" @click="open = !open">
      <span :class="ws.summary?.is_project ? 'i-carbon-home' : 'i-carbon-folder'" class="text-warm-500 shrink-0" />
      <span class="min-w-0 flex-1">
        <span class="kt-text-body leading-tight font-medium text-warm-800 dark:text-warm-100 line-clamp-2">{{ label || t("studioApp.ws.opening") }}</span>
      </span>
      <span class="i-carbon-chevron-sort text-warm-400 shrink-0" />
    </button>
    <div v-if="open" ref="menuEl" class="kt-v2-float kt-v2-edge absolute left-0 right-0 top-full mt-1 z-30 rounded-lg border shadow-lg py-1 max-h-[60vh] overflow-y-auto" :aria-label="t('studioApp.ws.packages')" role="menu" data-test="studio-ws-menu">
      <button type="button" role="menuitem" :class="ROW" data-test="studio-ws-project" @click="pick(PROJECT_REF)">
        <span class="i-carbon-home text-iolite shrink-0" />
        <span class="flex-1 truncate">{{ t(ws.summary?.own_project ? "studioApp.ws.mine" : "studioApp.ws.project") }}</span>
        <span v-if="!ws.summary?.own_project" class="font-mono kt-text-caption text-warm-400">@</span>
      </button>
      <button v-if="ws.summary?.own_project" type="button" role="menuitem" :class="ROW" data-test="studio-ws-server" @click="pick(SERVER_PROJECT_REF)">
        <span class="i-carbon-folder-shared text-warm-500 shrink-0" />
        <span class="flex-1 truncate">{{ t("studioApp.ws.server") }}</span>
        <span class="font-mono kt-text-caption text-warm-400">@</span>
      </button>
      <template v-if="packages.length">
        <div :class="HEAD">{{ t("studioApp.ws.packages") }}</div>
        <button v-for="p in packages" :key="p.name" type="button" role="menuitem" :class="ROW" :data-test="`studio-ws-pkg-${p.name}`" @click="pick(`@${p.name}`)">
          <span class="i-carbon-box text-warm-500 shrink-0" />
          <span class="flex-1 min-w-0 truncate">{{ p.name }}</span>
          <span class="shrink-0 max-w-[45%] truncate font-mono kt-text-caption text-warm-400">@{{ p.name }}</span>
        </button>
      </template>
      <template v-if="recent.length">
        <div :class="HEAD">{{ t("studioApp.ws.recent") }}</div>
        <button v-for="path in recent" :key="path" type="button" role="menuitem" :class="ROW" :title="path" @click="pick(path)">
          <span class="i-carbon-folder text-warm-500 shrink-0" />
          <PathText class="flex-1 font-mono kt-text-caption" :path="path" />
        </button>
      </template>
      <div class="kt-v2-line border-t my-1" />
      <button type="button" role="menuitem" :class="ROW" data-test="studio-ws-folder" @click="openPicker">
        <span class="i-carbon-folder-open text-warm-500 shrink-0" />
        <span class="flex-1">{{ t("studioApp.ws.openFolder") }}</span>
      </button>
    </div>
    <FolderPickerDialog v-model="pickerOpen" :initial-path="ws.root || ''" @pick="pick" />
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from "vue"

import { useLayer } from "@/design/layer/useLayer"
import PathText from "@/design/PathText.vue"
import FolderPickerDialog from "@/features/studio/common/FolderPickerDialog.vue"
import { workspaceLabel } from "@/features/studio/app/studioKinds"
import { PROJECT_REF, SERVER_PROJECT_REF } from "@/features/studio/app/useStudioRoute"
import { useStudioWorkspace } from "@/features/studio/app/useStudioWorkspace"
import { packagesAPI } from "@/features/studio/api/api"
import { useI18n } from "@/platform/i18n/i18n"

/** The open workspace and where else Studio can work: the local project, installed packages, recent folders, any folder. */
const ROW = "w-full px-3 py-1.5 flex items-center gap-2 text-left kt-text-body text-warm-700 dark:text-warm-200 hover:bg-warm-200/60 dark:hover:bg-warm-700/50"
const HEAD = "px-3 pt-2 pb-1 kt-text-micro uppercase tracking-wider text-warm-400"

const { t } = useI18n()
const { ws, openWorkspace } = useStudioWorkspace()
const open = ref(false)
const pickerOpen = ref(false)
const allPackages = ref([])
const rootEl = ref(null)
const menuEl = ref(null)
useLayer(menuEl, { close: () => (open.value = false), menu: true })

const label = computed(() => workspaceLabel(ws.summary, t))
const packages = computed(() => allPackages.value.filter((p) => p.name))
const recent = computed(() => ws.recent.filter((p) => p !== ws.root))

async function loadPackages() {
  try {
    allPackages.value = await packagesAPI.list()
  } catch {
    allPackages.value = []
  }
}

async function pick(target) {
  open.value = false
  await openWorkspace(target).catch(() => {})
}

function openPicker() {
  open.value = false
  pickerOpen.value = true
}

function onDocClick(e) {
  if (open.value && rootEl.value && !rootEl.value.contains(e.target)) open.value = false
}

watch(open, (v) => {
  if (v) loadPackages()
})
onMounted(() => document.addEventListener("pointerdown", onDocClick))
onBeforeUnmount(() => document.removeEventListener("pointerdown", onDocClick))
</script>
