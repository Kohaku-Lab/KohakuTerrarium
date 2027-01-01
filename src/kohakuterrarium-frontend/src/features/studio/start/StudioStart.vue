<template>
  <div class="h-full overflow-y-auto" data-test="studio-overview">
    <div class="max-w-4xl mx-auto px-4 sm:px-8 pb-12 flex flex-col gap-10" :class="alone ? 'pt-4' : 'pt-[clamp(1.5rem,9vh,6rem)]'">
      <StudioWorkspaceMenu v-if="alone" class="!mx-0 !-mb-3 [--kt-shell-rail:var(--v2-card)]" />
      <section>
        <div class="mb-4 flex items-center gap-2">
          <h1 class="kt-text-h2 font-semibold text-warm-800 dark:text-warm-100">{{ t("raise.start.title") }}</h1>
          <LessonEntry id="studio" />
        </div>
        <LessonQuestion v-if="ws.summary" id="studio" class="mb-4" :busy="busy || hasOwn" />
        <SentenceBox v-model="sentence" :busy="busy" @begin="begin" @empty="begin('')" @copy="goStudio({ view: 'new', kind: 'creatures', mode: 'fork' })" />
        <p v-if="installed" class="mt-2 kt-text-caption text-warm-500" data-test="studio-into-project">{{ t("raise.start.intoProject", { name: ws.summary.package.name }) }}</p>
        <p v-if="refusal" class="mt-2 kt-text-body text-coral" role="alert" data-test="studio-refusal">{{ refusal }}</p>
      </section>

      <OwnThings v-if="hasOwn" :creatures="ws.creatures" :teams="teams" :parts="parts" @creature="goStudio({ view: 'creature', name: folderOf($event) })" @team="goStudio({ view: 'team', name: teamFolderOf($event) })" @part="goStudio({ view: 'module', kind: $event.kind, name: $event.name })" />

      <div class="flex flex-col gap-6">
        <MakePart />
        <ElsewhereSection />
        <DeletedThings />
        <div class="flex items-center gap-1 min-w-0 kt-text-caption text-warm-500">
          <button type="button" class="h-8 px-1.5 -ml-1.5 min-w-0 rounded-lg flex items-center gap-1.5 font-mono hover:bg-iolite/10" :title="`${ws.root}\n${t('studioApp.away.copyPath')}`" data-test="studio-root" @click="copyRoot"><span class="i-carbon-folder shrink-0" /><PathText :path="ws.root" /></button>
          <button type="button" class="shrink-0 h-8 w-8 rounded-lg flex items-center justify-center hover:bg-iolite/10" :title="t('studioApp.overview.refresh')" :aria-label="t('studioApp.overview.refresh')" data-test="studio-refresh" @click="ws.refresh()"><span class="i-carbon-renew" /></button>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed, ref } from "vue"
import { ElMessage } from "element-plus"

import PathText from "@/design/PathText.vue"
import LessonEntry from "@/features/pointing/lessons/LessonEntry.vue"
import LessonQuestion from "@/features/pointing/lessons/LessonQuestion.vue"
import StudioWorkspaceMenu from "@/features/studio/app/rail/StudioWorkspaceMenu.vue"
import ElsewhereSection from "@/features/studio/app/package/ElsewhereSection.vue"
import { isInstalled, toOwnProject } from "@/features/studio/app/ownProject"
import { folderOf, teamFolderOf, workspaceModules } from "@/features/studio/app/studioKinds"
import { goStudio } from "@/state/tabs/useStudioRoute"
import { beginWith } from "@/features/studio/raise/beginWith"
import DeletedThings from "@/features/studio/deleting/DeletedThings.vue"
import MakePart from "@/features/studio/start/MakePart.vue"
import OwnThings from "@/features/studio/start/OwnThings.vue"
import SentenceBox from "@/features/studio/start/SentenceBox.vue"
import { sentence } from "@/features/studio/start/sentence"
import { useStudioWorkspaceStore } from "@/features/studio/store/workspace"
import { useCopy } from "@/platform/clipboard/useCopy"
import { useShellKind } from "@/platform/device/useShellKind"
import { useI18n } from "@/platform/i18n/i18n"

/** The first page of Studio: one sentence that begins a creature, and what is there already. */
const { t } = useI18n()
const { copy } = useCopy()
const ws = useStudioWorkspaceStore()
const { compact, columns } = useShellKind()
/** Whether no list stands beside it to choose the project in. */
const alone = computed(() => compact.value && columns.value === 1)

const teams = computed(() => ws.summary?.terrariums || [])
/** A creature is being made. */
const busy = ref(false)
/** Whether an installed package is open: what is made there goes into the user's project. */
const installed = computed(() => isInstalled(ws))
/** Why none could be made. */
const refusal = ref("")

/** Make a creature and open it; the keeper builds what the sentence says. */
async function begin(said) {
  if (busy.value) return
  busy.value = true
  refusal.value = ""
  try {
    await toOwnProject(ws)
    const name = await beginWith(said, t)
    if (said) sentence.value = ""
    void ws.refresh().catch(() => {})
    goStudio({ view: "creature", name })
  } catch (err) {
    refusal.value = err?.message || String(err)
  } finally {
    busy.value = false
  }
}

const parts = computed(() => workspaceModules(ws.summary))
/** Whether the user has made something here. */
const hasOwn = computed(() => ws.creatures.length + teams.value.length + parts.value.length > 0)

async function copyRoot() {
  if (await copy(ws.root)) ElMessage.success(t("studioApp.overview.copied", { ref: ws.root }))
}
</script>
