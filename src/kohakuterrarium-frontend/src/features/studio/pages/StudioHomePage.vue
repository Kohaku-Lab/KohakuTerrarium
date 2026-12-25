<template>
  <div class="h-full w-full overflow-y-auto bg-warm-50 dark:bg-warm-950">
    <div class="max-w-3xl mx-auto px-4 sm:px-6 py-6 sm:py-10">
      <!-- Header -->
      <div class="flex items-center gap-3 mb-2">
        <div class="i-carbon-tool-box text-3xl text-iolite dark:text-iolite-light" />
        <h1 class="text-2xl font-semibold text-warm-800 dark:text-warm-100">
          {{ t("studio.home.title") }}
        </h1>
      </div>
      <p class="kt-text-body text-warm-600 dark:text-warm-400 mb-8 pl-11">
        {{ t("studio.home.subtitle") }}
      </p>

      <!-- Picker card -->
      <div class="rounded-xl border border-warm-200 dark:border-warm-800 bg-white dark:bg-warm-900 p-5 mb-6">
        <div class="kt-text-micro uppercase tracking-wider font-medium text-warm-500 mb-3">
          {{ t("studio.home.openWorkspace") }}
        </div>
        <div class="flex gap-2 mb-3">
          <KInput v-model="pathInput" :placeholder="homePlaceholder" class="flex-1" @keydown.enter="openInput" />
          <KButton variant="secondary" :disabled="loading" icon="i-carbon-folder-open" @click="pickerOpen = true">
            {{ t("studio.home.pickFolder") }}
          </KButton>
          <KButton variant="primary" :disabled="!pathInput.trim() || loading" icon="i-carbon-arrow-right" @click="openInput">
            {{ t("studio.home.openButton") }}
          </KButton>
          <KButton variant="secondary" :disabled="loading" icon="i-carbon-workspace" @click="openCwd">
            {{ t("studio.home.useCwd") }}
          </KButton>
        </div>
        <p class="kt-text-caption text-warm-500">
          {{ t("studio.home.hint") }}
        </p>
        <div v-if="error" class="mt-3 px-3 py-2 rounded bg-coral/10 text-coral-shadow dark:text-coral-light kt-text-caption border border-coral/20">{{ t("studio.home.errorOpen") }} {{ error }}</div>
      </div>

      <!-- Recent -->
      <div>
        <div class="flex items-center justify-between mb-2">
          <div class="kt-text-micro uppercase tracking-wider font-medium text-warm-500">
            {{ t("studio.home.recent") }}
          </div>
          <button v-if="ws.recent.length" class="kt-text-body text-warm-500 hover:text-warm-700 dark:hover:text-warm-300" @click="ws.clearRecent()">
            {{ t("studio.common.delete") }}
          </button>
        </div>
        <div v-if="!ws.recent.length" class="kt-text-caption text-warm-500 py-3">
          {{ t("studio.home.noRecent") }}
        </div>
        <ul v-else class="list-none flex flex-col gap-1">
          <li v-for="path in ws.recent" :key="path">
            <button class="w-full text-left px-3 py-2 rounded-md bg-warm-100 dark:bg-warm-900 border border-warm-200 dark:border-warm-800 hover:border-iolite hover:bg-warm-50 dark:hover:bg-warm-800 transition-colors flex items-center gap-2" :disabled="loading" @click="openPath(path)">
              <div class="i-carbon-folder text-warm-500 shrink-0 kt-text-body" />
              <span class="flex-1 kt-text-body text-warm-800 dark:text-warm-200 font-mono truncate">
                {{ path }}
              </span>
              <div class="i-carbon-arrow-right text-warm-400 kt-text-body" />
            </button>
          </li>
        </ul>
      </div>
    </div>

    <FolderPickerDialog v-model="pickerOpen" :initial-path="pathInput" @pick="onPick" />
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from "vue"

import FolderPickerDialog from "@/features/studio/common/FolderPickerDialog.vue"
import KButton from "@/features/studio/common/KButton.vue"
import KInput from "@/features/studio/common/KInput.vue"
import { useStudioWorkspaceStore } from "@/features/studio/store/workspace"
import { metaAPI } from "@/features/studio/store/api"
import { useStudioNav } from "@/features/studio/store/useStudioNav"
import { configAPI } from "@/platform/api/api"
import { useI18n } from "@/platform/i18n/i18n"
import "@/platform/i18n/studioTexts"

const { t } = useI18n()
const ws = useStudioWorkspaceStore()
const studioNav = useStudioNav()

const pathInput = ref("")
const loading = computed(() => ws.loading)
const error = ref("")
const pickerOpen = ref(false)

const homePlaceholder = computed(() => "/home/you/my-workspace")

onMounted(async () => {
  try {
    await metaAPI.health()
  } catch {
    // backend unreachable — show picker anyway
  }
  await ws.hydrate()
})

function routeToDashboard(root) {
  studioNav.openWorkspace(root)
}

async function openPath(path) {
  error.value = ""
  try {
    await ws.open(path)
    routeToDashboard(ws.root)
  } catch (e) {
    error.value = e?.message || String(e)
  }
}

function openInput() {
  const v = pathInput.value.trim()
  if (!v) return
  openPath(v)
}

function onPick(path) {
  pathInput.value = path
  openPath(path)
}

async function openCwd() {
  error.value = ""
  try {
    const { cwd } = await configAPI.getServerInfo()
    if (cwd) {
      pathInput.value = cwd
      await openPath(cwd)
    }
  } catch (e) {
    error.value = e?.message || String(e)
  }
}
</script>
