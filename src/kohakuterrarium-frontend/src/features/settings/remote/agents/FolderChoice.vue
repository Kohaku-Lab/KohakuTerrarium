<template>
  <SettingsGroup data-place="agents-folders" :title="t('remote.agents.folders.title')" :description="t('remote.agents.folders.hint')" data-test="agents-folders">
    <button v-for="folder in shown" :key="folder.path" type="button" role="checkbox" :aria-checked="Boolean(folder.id)" class="w-full px-4 py-2.5 flex items-start gap-3 text-left bg-transparent border-none cursor-pointer hover:bg-warm-200/60 dark:hover:bg-warm-800/40 disabled:cursor-default" :disabled="remote.busy" :data-folder="folder.path" :data-control="`agents.folder:${folder.path}`" @click="toggle(folder)">
      <span class="mt-0.5 shrink-0 kt-text-emphasis" :class="folder.id ? 'i-carbon-checkbox-checked-filled text-iolite dark:text-iolite-light' : 'i-carbon-checkbox text-warm-400'" />
      <span class="flex-1 min-w-0">
        <span class="block kt-text-body text-warm-800 dark:text-warm-100 break-words">{{ folder.name }}</span>
        <span class="block kt-text-caption font-mono text-warm-500 [overflow-wrap:anywhere]">{{ folder.path }}</span>
        <span v-if="folder.there === false" class="block kt-text-caption text-amber-shadow dark:text-amber-light">{{ t("remote.agents.folders.gone") }}</span>
      </span>
    </button>
    <button type="button" class="w-full px-4 py-2.5 flex items-center gap-3 text-left bg-transparent border-none cursor-pointer kt-text-body text-warm-600 dark:text-warm-300 hover:bg-warm-200/60 dark:hover:bg-warm-800/40" data-control="agents.folder-other" data-action="other-folder" @click="picking = true"><span class="i-carbon-add shrink-0 kt-text-emphasis" />{{ t("remote.agents.folders.other") }}</button>
    <DirectoryPickerDialog v-if="picking" v-model="picking" purpose="agents" @pick="remote.addFolder($event)" />
  </SettingsGroup>
</template>

<script setup>
import { computed, onMounted, ref } from "vue"

import DirectoryPickerDialog from "@/design/dialog/DirectoryPickerDialog.vue"
import SettingsGroup from "@/design/settings/SettingsGroup.vue"
import { useRemoteAccessStore } from "@/state/remote/remoteAccess"
import { projectLabel } from "@/state/sessions/projects/projectName"
import { projectsAPI } from "@/platform/api/api"
import { useI18n } from "@/platform/i18n/i18n"

/** The folders agents start in: the chosen ones, then the projects KT knows. */
const OFFERED = 5

const { t } = useI18n()
const remote = useRemoteAccessStore()
const projects = ref([])
const picking = ref(false)

const plain = (path) => path.replaceAll("\\", "/").replace(/\/+$/, "").toLowerCase()
const lastPart = (path) => path.split(/[\\/]/).filter(Boolean).at(-1) || path

const shown = computed(() => {
  const chosen = remote.status.agents.folders.map((folder) => ({ ...folder, name: lastPart(folder.path) }))
  const taken = new Set(chosen.map((folder) => plain(folder.path)))
  const others = projects.value.filter((project) => !taken.has(plain(project.path)))
  return [...chosen, ...others.slice(0, OFFERED)]
})

onMounted(async () => {
  const known = await projectsAPI.list().catch(() => ({ projects: [] }))
  projects.value = known.projects.filter((one) => one.path && (!one.node || one.node === "_host") && one.exists !== false).map((one) => ({ path: one.path, name: projectLabel(one) || lastPart(one.path) }))
})

const toggle = (folder) => (folder.id ? remote.removeFolder(folder.id) : remote.addFolder(folder.path))
</script>
