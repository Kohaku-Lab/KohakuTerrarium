<template>
  <div class="kt-tap pb-1 flex-1 flex flex-col" data-test="rail-projects" @dragenter="dragEnterRoot" @dragover="dragOverRoot" @drop="dropOnRoot">
    <div role="group" :aria-label="t('lab.rail.projects.title')" class="shrink-0 flex items-center gap-1 [@media(pointer:coarse)]:gap-0 px-3 py-1 [@media(pointer:coarse)]:py-0">
      <span class="flex-1 kt-text-micro uppercase tracking-wider text-warm-600 dark:text-warm-500 font-medium">{{ t("lab.rail.projects.title") }}</span>
      <button type="button" class="w-5 h-5 flex items-center justify-center rounded hover:text-warm-800 dark:hover:text-warm-200 hover:bg-warm-300/50 dark:hover:bg-warm-700/50" :class="projects.includeHidden ? 'text-iolite' : 'text-warm-500'" :aria-pressed="projects.includeHidden" :title="projects.includeHidden ? t('lab.rail.projects.hideHidden') : t('lab.rail.projects.showHidden')" data-test="projects-show-hidden" @click="projects.setIncludeHidden(!projects.includeHidden)"><span :class="projects.includeHidden ? 'i-carbon-view' : 'i-carbon-view-off'" /></button>
      <button type="button" class="-mr-1 [@media(pointer:coarse)]:-mr-3 w-5 h-5 flex items-center justify-center rounded text-warm-500 hover:text-warm-800 dark:hover:text-warm-200 hover:bg-warm-300/50 dark:hover:bg-warm-700/50" :title="t('lab.rail.projects.add')" data-test="projects-add" @click="pickerOpen = true"><span class="i-carbon-add" /></button>
    </div>

    <p v-if="reading.counting.value" class="shrink-0 m-0 px-3 py-1.5 kt-text-caption text-warm-600 dark:text-warm-400 tabular-nums" data-test="projects-reading">{{ reading.line.value }}</p>
    <LoadingLine v-else-if="!projects.loaded && !projects.error" class="shrink-0 px-3 py-1.5" />
    <p v-else-if="!projects.loaded" class="shrink-0 m-0 px-3 py-1.5 kt-text-caption text-coral" role="alert" data-test="projects-error">
      {{ projects.error }} <button type="button" class="border-none bg-transparent p-0 text-inherit underline" @click="projects.load({ force: true })">{{ t("common.retry") }}</button>
    </p>
    <div v-if="empty" class="shrink-0 px-3 py-1.5 flex flex-col items-start gap-1" data-test="projects-empty">
      <span class="kt-text-caption text-warm-600 dark:text-warm-400 italic">{{ t("lab.rail.projects.empty") }}</span>
      <button type="button" class="kt-text-body text-iolite hover:underline flex items-center gap-1" data-test="projects-empty-add" @click="pickerOpen = true"><span class="i-carbon-folder-add" />{{ t("lab.rail.projects.add") }}</button>
    </div>

    <RailProjectRow v-for="p in projects.projects" :key="p.id" class="shrink-0" :project="p" :drop-target="hovered?.id === p.id ? hovered : null" :block-source="drag?.row" @new-session="startIn" @drag-project="startDrag($event, p)" @drag-session="(event, row) => startDrag(event, p, row)" @drag-over="(event, zone, row) => dragOver(event, p, zone, row)" @drag-leave="(event, zone, row) => dragLeave(event, p, zone, row)" @drop-on="(event, zone, row) => dropOn(event, p, zone, row)" />

    <!-- Blank space remains a project drop target without changing session drops. -->
    <div v-if="!empty" class="relative flex-1 min-h-[16px]" data-test="projects-tail-dropzone" @dragleave="dragLeaveTail" @dragover.stop="dragOverTail" @drop.stop="dropOnTail" />

    <FolderSheet v-if="isCompact && pickerOpen" :depth="1" :title="t('lab.rail.projects.add')" @close="pickerOpen = false" @pick="onFolder" />
    <DirectoryPicker v-else-if="!isCompact && pickerUsed" v-model="pickerOpen" @pick="onPick" />
    <NewSession v-if="newIn" :key="newIn.id" :initial-pwd="newIn.path" :initial-node="projectNode(newIn) || undefined" @close="newIn = null" />
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from "vue"
import { ElMessage } from "element-plus"

import { DirectoryPicker } from "@/design/dialog/laterDialogs"
import LoadingLine from "@/design/text/LoadingLine.vue"
import { useIndexReading } from "@/features/history/list/useIndexReading"
import RailProjectRow from "@/features/shell/rail/RailProjectRow.vue"
import { projectRowsFromCache, sessionOrderAtDrop, sessionSavedName } from "@/features/shell/rail/projectSessions"
import { useShownMarks } from "@/features/shell/rail/useShownMarks"
import NewSession from "@/features/shell/newSession/NewSession.vue"
import { FolderSheet } from "@/features/shell/newSession/laterFolderSheet"
import { useDensity } from "@/platform/device/useDensity"
import { useOnce } from "@/design/dom/useOnce"
import { useClusterStore } from "@/features/cluster/store/cluster"
import { useConversationsStore } from "@/features/shell/store/conversations"
import { projectNode, useProjectsStore } from "@/features/shell/store/projects"
import { getRuntimeScope } from "@/platform/scope/runtimeScope"
import { sessionAPI } from "@/platform/api/api"
import { projectMoveMessage } from "@/features/shell/store/projectMove"
import { useI18n } from "@/platform/i18n/i18n"

/**
 * The sidebar's Projects: the working folders sessions ran in (and the ones
 * added by hand). Polls while
 * shown and re-reads when a session starts or stops.
 */
const { t } = useI18n()
const projects = useProjectsStore()
const conversations = useConversationsStore()
const cluster = useClusterStore()
const marks = useShownMarks()
const { isCompact } = useDensity()
const pickerOpen = ref(false)
const pickerUsed = useOnce(pickerOpen)
const newIn = ref(null)
const drag = ref(null)
const hovered = ref(null)
const DRAG_TYPE = "application/x-kt-project-drag"
let moving = false

const empty = computed(() => projects.loaded && !projects.projects.length)
const reading = useIndexReading(() => !projects.loaded && projects.loading)

function startDrag(event, project, row = null) {
  if (!event.dataTransfer) return
  event.dataTransfer.setData(DRAG_TYPE, project.id)
  event.dataTransfer.effectAllowed = "move"
  hovered.value = null
  drag.value = { project, row, scope: getRuntimeScope() }
}

function hasProjectDrag(event) {
  return Array.from(event.dataTransfer?.types ?? []).includes(DRAG_TYPE)
}

function clearDrag() {
  drag.value = null
  hovered.value = null
}

function onWindowDrop(event) {
  if (!hasProjectDrag(event)) return clearDrag()
  const source = drag.value
  setTimeout(() => {
    if (drag.value === source) clearDrag()
  }, 0)
}

function dropTarget(event, target, zone, row) {
  const source = drag.value
  if (!hasProjectDrag(event) || moving || projects._reordering || !source || source.scope !== getRuntimeScope() || projectNode(source.project) !== projectNode(target)) return null
  const sameProject = source.project.id === target.id
  if (!source.row) {
    if (sameProject || Boolean(source.project.pinned) !== Boolean(target.pinned)) return null
    const element = event.currentTarget.closest?.("[data-project-drop-block]") || event.currentTarget
    return { id: target.id, zone: "project", placement: zone === "tail" ? "after" : edgeOf(event, zone === "header" ? event.currentTarget : element) }
  }
  const block = sameProject ? null : { id: target.id, zone: "block" }
  if (zone !== "session") return block
  const sourceName = sessionSavedName(source.row)
  const targetName = sessionSavedName(row)
  if (!sourceName || !targetName || row.live !== source.row.live || row.pinned || source.row.pinned) return block
  if (sameProject && sourceName === targetName) return null
  return { id: target.id, zone: "session", key: row.key, placement: edgeOf(event) }
}

function edgeOf(event, element = event.currentTarget) {
  const { top, height } = element.getBoundingClientRect()
  return event.clientY >= top + height / 2 ? "after" : "before"
}

function setHovered(next) {
  const current = hovered.value
  if (current?.id !== next?.id || current?.zone !== next?.zone || current?.key !== next?.key || current?.placement !== next?.placement) hovered.value = next
}

function dragOver(event, target, zone, row) {
  setHovered(dropTarget(event, target, zone, row))
  dragEnterRoot(event)
}

function tailProject(event) {
  const source = drag.value
  if (!source || source.row || !hasProjectDrag(event) || source.scope !== getRuntimeScope() || moving || projects._reordering) return null
  const target = [...projects.projects].reverse().find((project) => projectNode(project) === projectNode(source.project) && Boolean(project.pinned) === Boolean(source.project.pinned))
  return target?.id !== source.project.id ? target : null
}

function dragOverTail(event) {
  const target = tailProject(event)
  setHovered(target ? dropTarget(event, target, "tail") : null)
  dragEnterRoot(event)
}

function dragLeaveTail(event) {
  if (event.relatedTarget instanceof Node && event.currentTarget.contains(event.relatedTarget)) return
  setHovered(null)
}

function dropOnTail(event) {
  const target = tailProject(event)
  if (target) return dropOn(event, target, "tail")
  if (!drag.value || !hasProjectDrag(event)) return
  event.preventDefault()
  clearDrag()
}

function dragEnterRoot(event) {
  if (!drag.value || !hasProjectDrag(event)) return
  event.preventDefault()
  event.dataTransfer.dropEffect = "move"
}

function dragOverRoot(event) {
  if (event.defaultPrevented || !drag.value || !hasProjectDrag(event)) return
  if (hovered.value !== null) hovered.value = null
  event.preventDefault()
  event.dataTransfer.dropEffect = "move"
}

function dragLeave(event, target, zone, row) {
  const hover = hovered.value
  if (hover?.id !== target.id || (hover.zone !== "project" && hover.zone !== "block" && hover.key !== row?.key)) return
  const next = event.relatedTarget
  const element = hover.zone === "project" || (hover.zone === "block" && zone !== "block") ? event.currentTarget.closest("[data-project-drop-block]") : event.currentTarget
  if (next instanceof Node && element?.contains(next)) return
  hovered.value = null
}

function orderAfterDrop(id, source, anchor, placement) {
  const entry = projects.sessions[id]
  if (!entry?.loaded) return null
  const rows = projectRowsFromCache(id, projects.sessions, conversations.ownRows, cluster.awayOf, marks.value)
  return sessionOrderAtDrop(rows, entry.session_order, source, anchor, placement)
}

async function loadDropOrder(id, source, anchor, placement, scope) {
  await projects.loadSessions(id, { forMove: true })
  // Settlement or a project refresh can invalidate the load during the move.
  if (scope === getRuntimeScope() && !projects.sessions[id]?.loaded && !projects.sessions[id]?.error) {
    await projects.loadSessions(id)
  }
  if (scope !== getRuntimeScope()) return null
  return orderAfterDrop(id, source, anchor, placement)
}

async function dropOn(event, target, zone, targetRow) {
  const drop = dropTarget(event, target, zone, targetRow)
  if (!drop) {
    if (drag.value && hasProjectDrag(event)) {
      event.preventDefault()
      clearDrag()
    }
    return
  }
  const anchor = drop.zone === "session" ? targetRow : null
  event.preventDefault()
  const { project, row, scope } = drag.value
  clearDrag()
  if (!row) {
    await projects.reorder(project.id, target.id, drop.placement)
    return
  }

  const name = sessionSavedName(row)
  const sameProject = project.id === target.id
  moving = true
  let snapshot
  let conversation
  let accepted = false
  const rollback = () => {
    if (scope !== getRuntimeScope()) return
    if (conversation) conversations.finishWorkspaceMove(conversation, true)
    if (snapshot) projects.finishSessionMove(snapshot, { rollback: true })
  }
  try {
    let order = name && orderAfterDrop(target.id, row, anchor, drop.placement)
    if (sameProject) {
      if (!order) order = await loadDropOrder(target.id, row, anchor, drop.placement, scope)
      if (scope !== getRuntimeScope()) return
      if (order) await projects.setSessionOrder(target.id, order)
      else ElMessage.error(t("projectDrag.reorderFailed"))
      return
    }

    snapshot = projects.beginSessionMove(project.id, target.id, row, order)
    if (row.live) conversation = conversations.beginWorkspaceMove(row.open.id, target)
    const move = await sessionAPI.moveToProject(name || row.open.id, target.id)
    if (scope !== getRuntimeScope()) return
    if (move?.pwd_change_error) {
      rollback()
      await conversations.fetchAll({ force: true })
      return
    }
    accepted = true
    if (row.live && move?.project) conversations.applyWorkspaceMove(row.open.id, { ...move, pwd: move.pwd || target.path })
    if (name) {
      if (!order) order = await loadDropOrder(target.id, row, anchor, drop.placement, scope)
      if (scope !== getRuntimeScope()) return
      if (!order || !(await projects.setSessionOrder(target.id, order))) {
        const entry = projects.sessions[target.id]
        const prior = snapshot.entries.find(([id]) => id === target.id)?.[1]
        if (entry && prior?.loaded) entry.session_order = prior.session_order
        if (!order) ElMessage.error(t("projectDrag.reorderFailed"))
      }
    }
    if (scope !== getRuntimeScope()) return
    projects.finishSessionMove(snapshot)
    if (conversation) conversations.finishWorkspaceMove(conversation)
    await Promise.all([projects.load({ force: true }), conversations.fetchAll({ force: true })])
    if (scope !== getRuntimeScope()) return
    await Promise.all(
      [project.id, target.id].map((id) => {
        if (projects.isExpanded(id) && projects.byId(id)) return projects.loadSessions(id, { force: true })
        projects.invalidateSessions(id)
      }),
    )
  } catch (err) {
    if (!accepted) rollback()
    else if (scope === getRuntimeScope()) {
      projects.finishSessionMove(snapshot)
      if (conversation) conversations.finishWorkspaceMove(conversation)
    }
    if (scope === getRuntimeScope()) ElMessage.error(projectMoveMessage(t, err?.response?.data?.code))
  } finally {
    moving = false
  }
}

function dropOnRoot(event) {
  if (event.defaultPrevented || !drag.value || !hasProjectDrag(event)) return
  event.preventDefault()
  clearDrag()
}

function startIn(project) {
  newIn.value = project
}

async function onPick(path) {
  if (path) await projects.add(path)
}

function onFolder(path) {
  pickerOpen.value = false
  return onPick(path)
}

watch(
  () => conversations.liveRows,
  (current, previous) => {
    const settled = previous.filter((row) => row.pwd_change_pending && current.some((next) => next.id === row.id && next._hostScope === row._hostScope && !next.pwd_change_pending))
    if (!settled.length) return
    const affected = new Set(settled.map((row) => row.project?.id))
    for (const [id, { rows }] of Object.entries(projects.sessions)) {
      if (rows.some((session) => settled.some((row) => session.name === row.saved_name || (session.conversation_id && session.conversation_id === row.conversation_id)))) affected.add(id)
    }
    for (const id of affected) if (id) projects.invalidateSessions(id)
    if (projects.loaded) void projects.load({ force: true })
  },
  { flush: "sync" },
)

watch(
  () => JSON.stringify(conversations.ownLiveRows.map((row) => [row.id, row.project?.id]).sort()),
  () => {
    if (!moving && projects.loaded) void projects.load({ force: true })
  },
)

onMounted(() => {
  projects.startPolling()
  window.addEventListener("dragend", clearDrag, true)
  window.addEventListener("drop", onWindowDrop, true)
})
onBeforeUnmount(() => {
  projects.stopPolling()
  clearDrag()
  window.removeEventListener("dragend", clearDrag, true)
  window.removeEventListener("drop", onWindowDrop, true)
})
</script>
