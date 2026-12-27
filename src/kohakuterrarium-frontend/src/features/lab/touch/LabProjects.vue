<template>
  <section data-test="lab-projects-few">
    <LabCap v-if="few.length" :title="t('lab.rail.projects.title')" />
    <div v-for="p in few" :key="p.id" class="kt-row kt-v2-line min-h-14 flex items-center border-b" :data-test="`lab-project-${p.id}`">
      <button type="button" class="flex-1 min-w-0 min-h-14 flex items-center gap-3 pl-4 pr-2 py-2 text-left active:bg-warm-200/60 dark:active:bg-warm-800" data-test="lab-project-open" @click="$emit('open', p)">
        <span class="shrink-0 text-[17px]" :class="p.exists === false ? 'i-carbon-folder-off text-coral' : isRemoteProject(p) ? 'i-carbon-cloud text-warm-500' : 'i-carbon-folder text-warm-500'" />
        <span class="flex-1 min-w-0">
          <span class="block truncate text-[15.5px] leading-[21px] text-warm-800 dark:text-warm-100" data-test="lab-project-name"
            >{{ signsShown(p.name) }}<span v-if="p.above && !isSaidBeside(p)" class="kt-text-caption text-warm-600 dark:text-warm-400">&nbsp; {{ signsShown(p.above) }}</span></span
          >
          <span class="flex items-center gap-1.5 text-[13px] leading-[18px] text-warm-600 dark:text-warm-400">
            <span v-if="p.running_count" class="shrink-0 w-1.5 h-1.5 rounded-full bg-aquamarine" />
            <span class="min-w-0 truncate">{{ about(p) }}</span>
          </span>
        </span>
      </button>
      <button v-if="!newHereBlocker(p, t)" type="button" class="shrink-0 w-12 h-14 flex items-center justify-center text-lg text-iolite dark:text-iolite-light active:bg-warm-200/60 dark:active:bg-warm-800" :aria-label="`${t('lab.rail.projects.newHere')}: ${projectLabel(p)}`" data-test="lab-project-new" @click="$emit('new', p)"><span class="i-carbon-add" /></button>
    </div>
    <button type="button" class="kt-v2-line w-full min-h-14 flex items-center gap-3 px-4 border-x-0 border-t-0 border-b text-left active:bg-warm-200/60 dark:active:bg-warm-800" data-test="lab-projects" @click="allOpen = true">
      <span class="i-carbon-folders text-[17px] text-warm-500 shrink-0" />
      <span class="flex-1 min-w-0 text-[15.5px] text-warm-800 dark:text-warm-100">{{ t(few.length ? "lab.history.allProjects" : "touch.lab.projects") }}</span>
      <span v-if="few.length" class="font-mono text-[13px] text-warm-500">{{ listed.length }}</span>
      <span class="i-carbon-chevron-right text-warm-400 shrink-0" />
    </button>
    <AppSheet v-if="allOpen" full :title="t('touch.lab.projects')" test-id="lab-projects-sheet" @close="allOpen = false"
      ><div class="lab-all-projects pt-2"><slot /></div
    ></AppSheet>
  </section>
</template>

<script setup>
import { computed, ref } from "vue"

import { signsShown } from "@/design/format/signs"
import AppSheet from "@/design/sheet/AppSheet.vue"
import { whenLabel } from "@/state/sessions/saved/historyRows"
import { lastUsed } from "@/features/lab/model/lastProjects"
import LabCap from "@/features/lab/touch/LabCap.vue"
import { machineName } from "@/state/machines/machineName"
import { useConversationsStore } from "@/state/sessions/conversations"
import { isSaidBeside, projectLabel } from "@/state/sessions/projects/projectName"
import { newHereBlocker } from "@/state/sessions/projects/newHere"
import { teamHere } from "@/state/sessions/names/sessionLabels"
import { isRemoteProject, useProjectsStore } from "@/state/sessions/projects/projects"
import { useI18n } from "@/platform/i18n/i18n"

/**
 * The projects used last on the phone's first page, and a row to all of them,
 * which the slot draws in a sheet.
 * `open` asks for the sessions of one, `new` for a new session in its folder.
 */
defineEmits(["open", "new"])

const SHOWN = 4

const { t } = useI18n()
const projects = useProjectsStore()
const conversations = useConversationsStore()
const allOpen = ref(false)
const listed = computed(() => projects.projects.filter((p) => !p.hidden))
const few = computed(() => lastUsed(listed.value).slice(0, SHOWN))

/**
 * Under a project: its machine, what runs, how many sessions, or else the team of another that
 * works in it, and when it was last used if nothing runs.
 */
function about(p) {
  const [team] = p.session_count ? [] : conversations.teamsIn(p.id)
  if (team) return [p.node && machineName(p.node, t), teamHere(t, team)].filter(Boolean).join(" · ")
  const running = p.running_count ? t("lab.rail.projects.running", { n: p.running_count }) : ""
  const all = p.session_count > (p.running_count || 0) || !p.running_count ? t("lab.rail.projects.sessions", { n: p.session_count }) : ""
  const node = isRemoteProject(p) ? machineName(p.node, t) : ""
  return [node, running, all, running ? "" : whenLabel(p.last_active, t)].filter(Boolean).join(" · ")
}
</script>

<style scoped>
/* The sidebar's rows and buttons, at the size of a finger. */
.lab-all-projects :deep(:is([data-test="project-row"], [data-test="project-sessions"] > div)) {
  min-height: 44px;
}
.lab-all-projects :deep([data-test="project-sessions"] > div > *) {
  min-height: 44px;
  box-sizing: border-box;
}
.lab-all-projects :deep(:is([data-test="projects-show-hidden"], [data-test="projects-add"])) {
  width: 44px;
  height: 44px;
}
</style>
