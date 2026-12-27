<template>
  <div class="relative" data-project-drop-block :data-test="`project-${project.id}`" @dragover="emit('drag-over', $event, 'block')" @dragleave="emit('drag-leave', $event, 'block')" @drop="emit('drop-on', $event, 'block')">
    <span v-if="dropTarget?.zone === 'project'" :class="lineClass" :data-placement="lineTarget.placement" data-test="project-insertion-line" aria-hidden="true" />
    <div class="group relative flex items-center gap-1.5 px-3 py-1 [@media(pointer:coarse)]:py-0 [@media(pointer:coarse)]:min-h-11 cursor-pointer hover:bg-warm-300/50 dark:hover:bg-warm-700/50" role="group" :aria-label="projectLabel(project)" :title="tooltip" data-test="project-row" :draggable="!editingName" @dragstart="emit('drag-project', $event)" @dragover.stop="emit('drag-over', $event, 'header')" @dragleave.stop="emit('drag-leave', $event, 'header')" @drop.stop="emit('drop-on', $event, 'header')" @click="projects.toggleExpanded(project.id)" @contextmenu.prevent="openMenu(contextMenuAnchor($event))">
      <span v-if="dropTarget?.zone !== 'project' && lineTarget && !lineTarget.key" :class="lineClass" :data-placement="lineTarget.placement" data-test="project-insertion-line" aria-hidden="true" />
      <span class="shrink-0" :class="[icon, project.exists === false ? 'text-coral' : 'text-warm-600 dark:text-warm-400']" />
      <InlineName defer-click class="min-w-0 truncate kt-text-body" :class="[projectAbove && !editingName ? '' : 'flex-1', project.hidden ? 'text-warm-500 italic' : 'text-warm-800 dark:text-warm-200']" role="button" tabindex="0" :aria-expanded="expanded" data-test="project-name" @keydown.enter.space.self.prevent="projects.toggleExpanded(project.id)" :value="project.name" :rename="(name) => projects.rename(project.id, name)" @activate="projects.toggleExpanded(project.id)" @editing="editingName = $event" />
      <span v-if="projectAbove && !editingName" class="flex-1 min-w-0 truncate kt-text-caption text-warm-500" data-test="project-above">{{ signsShown(projectAbove) }}</span>
      <span v-if="isRemoteProject(project)" class="max-w-[45%] truncate kt-text-caption text-warm-500" data-test="project-machine">{{ machineName(project.node, t) }}</span>
      <span v-if="project.pinned" class="i-carbon-pin-filled shrink-0 kt-text-micro text-warm-500" data-test="project-pinned" />
      <span v-if="project.running_count" class="shrink-0 flex items-center gap-1 kt-text-micro text-aquamarine-shadow dark:text-aquamarine-light" :title="t('lab.rail.projects.running', { n: project.running_count })" role="img" :aria-label="t('lab.rail.projects.running', { n: project.running_count })" data-test="project-running"><span class="w-1.5 h-1.5 rounded-full bg-aquamarine" />{{ project.running_count }}</span>
      <span v-if="project.session_count > (project.running_count || 0)" class="shrink-0 kt-text-caption project-count text-warm-500 tabular-nums" :title="t('lab.rail.projects.sessions', { n: project.session_count })" role="img" :aria-label="t('lab.rail.projects.sessions', { n: project.session_count })" data-test="project-count">{{ project.session_count }}</span>
      <button v-if="project.hidden" type="button" class="shrink-0 kt-text-micro px-1 rounded text-iolite hover:bg-iolite/10" data-test="project-unhide" @click.stop="projects.unhide(project.id)">{{ t("lab.rail.projects.unhide") }}</button>
      <button type="button" class="shrink-0 w-4 h-4 project-more [@media(pointer:coarse)]:-ml-1.5 [@media(pointer:coarse)]:-mr-3 flex items-center justify-center rounded text-warm-500 hover:text-warm-800 dark:hover:text-warm-200" :title="t('lab.rail.projects.more')" data-test="project-more" @click.stop="openMenu(buttonMenuAnchor($event))"><span class="i-carbon-overflow-menu-horizontal" /></button>
    </div>

    <WaitingLine v-if="!expanded" :asks="asks" class="max-w-full pl-8 pr-3 pb-1 kt-text-micro" @pick="waiting.show" />

    <div v-if="expanded" class="ml-5 flex flex-col border-l border-warm-300 dark:border-warm-700 pb-1" data-test="project-sessions">
      <div v-if="entry?.error" class="pl-3 pr-3 py-1 kt-text-caption text-coral" data-test="project-sessions-error">
        {{ t("lab.rail.projects.loadFailed") }}
        <button type="button" class="underline" @click="projects.loadSessions(project.id, { force: true })">{{ t("common.retry") }}</button>
      </div>
      <div v-else-if="!entry?.loaded && !sessionRows.length" class="pl-3 pr-3 py-1 kt-text-caption text-warm-500 italic">{{ t("sessions.loading") }}</div>
      <div v-else-if="!sessionRows.length && (hiddenHere || !teams.length)" class="pl-3 pr-3 py-1 kt-text-caption text-warm-500 italic" data-test="project-sessions-empty">{{ hiddenHere ? t("marks.count", { n: hiddenHere }) : t("lab.rail.projects.noSessions") }}</div>
      <div v-for="row in sessionRows" :key="row.key" class="relative" @dragover.stop="emit('drag-over', $event, 'session', row)" @dragleave.stop="emit('drag-leave', $event, 'session', row)" @drop.stop="emit('drop-on', $event, 'session', row)">
        <span v-if="lineTarget?.key === row.key" :class="lineClass" :data-placement="lineTarget.placement" data-test="project-insertion-line" aria-hidden="true" />
        <RailItem v-if="row.live" :instance="row.open" :session="row.session" :label="row.label" :data-test="`project-session-${sessionSavedName(row) || row.open.id}`" @dragstart="emit('drag-session', $event, row)" />
        <RailProjectSession v-else :session="row.session" :conversation="row.open" deletable @deleted="removeSession" @dragstart="emit('drag-session', $event, row)" />
      </div>
      <TeamsHere :teams="teams" />
    </div>

    <Teleport to="body">
      <div v-if="menuAt" ref="backdropEl" class="kt-tap fixed inset-0 z-[60]" :style="above" @click.stop="menuAt = null" @contextmenu.prevent.stop="menuAt = null">
        <div ref="menuEl" role="menu" :aria-label="projectLabel(project)" class="absolute box-border max-w-[calc(100%-8px)] max-h-[calc(100%-8px)] overflow-auto w-52 bg-warm-50 dark:bg-warm-900 border border-solid border-warm-200 dark:border-warm-700 rounded shadow-lg py-1 kt-text-body" data-test="project-menu" @click.stop @contextmenu.prevent.stop>
          <div class="px-3 py-1 text-warm-400 truncate kt-text-micro border-b border-warm-200 dark:border-warm-700 mb-1">{{ signsShown(projectLabel(project)) }}</div>
          <template v-for="(item, i) in menuItems" :key="item.id || `sep-${i}`">
            <div v-if="item.separator" class="border-t border-warm-200 dark:border-warm-700 my-1" />
            <button v-else type="button" role="menuitem" class="w-full text-left px-3 py-1.5 flex items-center gap-2 hover:bg-warm-200/60 dark:hover:bg-warm-800 disabled:opacity-50 disabled:cursor-not-allowed" :class="item.id === 'forget' ? 'text-coral' : ''" :disabled="item.enabled === false" :title="item.hint || ''" :data-test="`project-action-${item.id}`" @click="choose(item.id)"><span :class="MENU_ICONS[item.id]" />{{ item.label }}</button>
          </template>
        </div>
      </div>
      <ProjectServers v-if="serversOpen" :project="project" @close="serversOpen = false" @changed="projects.load({ force: true })" />
    </Teleport>
  </div>
</template>

<script setup>
import { computed, ref, watch } from "vue"

import DialogFrame from "@/design/DialogFrame.vue"
import { ElMessageBox } from "@/design/dialog/questions"
import { signsShown } from "@/design/format/signs"
import InlineName from "@/design/InlineName.vue"
import RailItem from "@/features/shell/rail/running/RailItem.vue"
import TeamsHere from "@/features/history/list/TeamsHere.vue"
import WaitingLine from "@/features/waiting/WaitingLine.vue"
import RailProjectSession from "@/features/shell/rail/projects/RailProjectSession.vue"
import { openPhoneFiles } from "@/features/files/phoneFiles"
import { projectMenuItems } from "@/features/shell/rail/projects/projectMenu"
import { projectLabel } from "@/state/sessions/projects/projectName"
import { newHereBlocker } from "@/state/sessions/projects/newHere"
import { projectRowsFromCache, sessionDropAnchor, sessionSavedName } from "@/features/shell/rail/projects/projectSessions"
import { useShownMarks } from "@/features/shell/rail/useShownMarks"
import { isPatient } from "@/features/questions/model"
import { useWaiting } from "@/features/waiting/useWaiting"
import { useAboveSheet } from "@/design/sheet/layerZ"
import { buttonMenuAnchor, contextMenuAnchor, useFloatingMenu } from "@/design/menu/useFloatingMenu"
import { useClusterStore } from "@/state/machines/cluster"
import { machineName } from "@/state/machines/machineName"
import { isSaidBeside } from "@/state/sessions/projects/projectName"
import { useConversationsStore } from "@/state/sessions/conversations"
import { isRemoteProject, useProjectsStore } from "@/state/sessions/projects/projects"
import { useTabsStore } from "@/state/tabs/tabs"
import { useI18n } from "@/platform/i18n/i18n"
import { lazyView } from "@/platform/pageVersion/lazyView"
import { nativeMenuSupported, showNativeMenu } from "@/platform/desktop/nativeMenu"

/**
 * One project in the sidebar: its folder, running and session counts, and,
 * when open, all its sessions and the teams of others that work in it. Its menu
 * (right click or the hover button) starts a session there, shows its MCP servers,
 * renames, pins, hides or forgets it. `new-session` asks the section for the dialog.
 */
const props = defineProps({ project: { type: Object, required: true }, dropTarget: { type: Object, default: null }, blockSource: { type: Object, default: null } })
const emit = defineEmits(["new-session", "drag-project", "drag-session", "drag-over", "drag-leave", "drop-on"])
const ProjectServers = lazyView(() => import("@/features/settings/mcp/ProjectServers.vue"), { prefetch: false, frame: DialogFrame })
const MENU_ICONS = {
  "new-session": "i-carbon-add-large",
  "open-history": "i-carbon-recently-viewed",
  servers: "i-carbon-plug",
  "phone-files": "i-carbon-folder",
  rename: "i-carbon-edit",
  pin: "i-carbon-pin",
  unpin: "i-carbon-pin-filled",
  hide: "i-carbon-view-off",
  unhide: "i-carbon-view",
  forget: "i-carbon-trash-can",
}

const { t } = useI18n()
const projects = useProjectsStore()
const conversations = useConversationsStore()
const cluster = useClusterStore()
const marks = useShownMarks()
const tabs = useTabsStore()
const editingName = ref(false)
const above = useAboveSheet()
const serversOpen = ref(false)
// What tells it from another of its name; its machine stands beside it anyway.
const projectAbove = computed(() => (isSaidBeside(props.project) ? "" : props.project.above))
const menuAt = ref(null)
const backdropEl = ref(null)
const menuEl = ref(null)
useFloatingMenu({ backdropEl, menuEl, anchor: () => menuAt.value, onClose: () => (menuAt.value = null) })

const expanded = computed(() => projects.isExpanded(props.project.id))
const entry = computed(() => projects.sessions[props.project.id] || null)
const sessionRows = computed(() => (expanded.value ? projectRowsFromCache(props.project.id, projects.sessions, conversations.ownRows, cluster.awayOf, marks.value) : []))
const hiddenHere = computed(() => (entry.value?.rows || []).filter((row) => marks.value.isHidden(row.name)).length)
const teams = computed(() => conversations.teamsIn(props.project.id, entry.value?.rows))
const waiting = useWaiting()
const asks = computed(() => {
  const ids = new Set(conversations.liveRows.filter((row) => row.project?.id === props.project.id).map((row) => row.runtime_id))
  return waiting.elsewhere.value.filter((item) => !isPatient(item) && ids.has(item.sessionId))
})
const lineTarget = computed(() => {
  if (props.dropTarget?.zone !== "block") return props.dropTarget
  if (!expanded.value || !entry.value?.loaded || !props.blockSource) return { placement: "after" }
  return sessionDropAnchor(sessionRows.value, props.blockSource)
})
const lineClass = computed(() => ["pointer-events-none absolute inset-x-1 z-10 h-[3px] rounded-full bg-iolite-mark", lineTarget.value?.placement === "before" ? "top-0" : "bottom-0"])
const menuItems = computed(() => projectMenuItems(props.project, t))
const icon = computed(() => {
  if (props.project.exists === false) return "i-carbon-folder-off"
  if (isRemoteProject(props.project)) return "i-carbon-cloud"
  return expanded.value ? "i-carbon-folder-open" : "i-carbon-folder"
})
const tooltip = computed(() => {
  const lines = [props.project.path]
  if (props.project.node) lines.push(t("lab.rail.projects.onNode", { node: machineName(props.project.node, t) }))
  if (props.project.exists === false) lines.push(t("lab.rail.projects.missing"))
  return lines.join("\n")
})

watch(
  [expanded, entry],
  ([open, cached]) => {
    if (open && !cached) void projects.loadSessions(props.project.id)
  },
  { immediate: true },
)

async function openMenu(anchor) {
  if (nativeMenuSupported()) {
    const items = menuItems.value.map((item) => (item.separator ? item : { id: item.id, label: item.label, enabled: item.enabled }))
    if (await showNativeMenu(items, choose)) return
  }
  menuAt.value = anchor
}

function openHistory() {
  tabs.openTab({ kind: "saved-sessions", id: "saved-sessions", project: props.project.id })
}

async function rename() {
  let answer
  try {
    answer = await ElMessageBox.prompt(t("lab.rail.projects.renamePrompt"), t("lab.rail.projects.rename"), {
      inputValue: props.project.name || "",
      confirmButtonText: t("common.save"),
      cancelButtonText: t("common.cancel"),
    })
  } catch {
    return
  }
  await projects.rename(props.project.id, answer?.value ?? "")
}

function choose(id) {
  menuAt.value = null
  switch (id) {
    case "new-session":
      if (!newHereBlocker(props.project, t)) emit("new-session", props.project)
      return
    case "open-history":
      return openHistory()
    case "servers":
      serversOpen.value = true
      return
    case "phone-files":
      return openPhoneFiles(t, props.project.path)
    case "rename":
      return void rename()
    case "pin":
      return void projects.setPinned(props.project.id, true)
    case "unpin":
      return void projects.setPinned(props.project.id, false)
    case "hide":
      return void projects.hide(props.project.id)
    case "unhide":
      return void projects.unhide(props.project.id)
    case "forget":
      return void projects.forget(props.project.id)
  }
}

/** Drop a deleted session's row and refresh the project's counts and lists. */
async function removeSession(name) {
  projects.removeCachedSession(props.project.id, name)
  await Promise.all([projects.load({ force: true }), conversations.fetchAll({ force: true })])
}
</script>

<style scoped>
/* Under a mouse the button takes the place of the number; for a finger both are there. */
@media not (pointer: coarse) {
  .group:not(:hover):not(:focus-within) > .project-more {
    position: absolute;
    right: 0.75rem;
    opacity: 0;
    pointer-events: none;
  }
  .group:is(:hover, :focus-within) > .project-count {
    display: none;
  }
}
</style>
