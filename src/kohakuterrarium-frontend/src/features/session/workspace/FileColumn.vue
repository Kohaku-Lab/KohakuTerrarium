<template>
  <aside v-text-place="'files'" class="h-full min-h-0 flex flex-col" data-test="v2-file-column">
    <header class="h-9 shrink-0 flex items-center gap-2 px-3 border-b kt-v2-line">
      <span class="i-carbon-folder text-warm-500" />
      <span class="kt-text-body font-medium text-warm-600 dark:text-warm-300 truncate flex-1" :title="signsShown(root)">{{ signsShown(rootName) }}</span>
      <button v-if="root && !showsChanges" class="i-carbon-add kt-text-body text-warm-400 hover:text-warm-700 dark:hover:text-warm-200" :title="t('ws.file.add')" :aria-label="t('ws.file.add')" aria-haspopup="menu" data-test="v2-file-add" @click="treeEl?.openMenu($event)" />
      <TextSizeButton place="files" class="kt-text-body text-warm-400 hover:text-warm-700 dark:hover:text-warm-200" />
      <button class="i-carbon-renew kt-text-body text-warm-400 hover:text-warm-700 dark:hover:text-warm-200" :title="t('ws.refresh')" @click="refreshAsked" />
      <button class="i-carbon-side-panel-close kt-text-body text-warm-400 hover:text-warm-700 dark:hover:text-warm-200" :title="t('ws.hideFiles')" @click="$emit('collapse')" />
    </header>
    <button v-if="folders.length > 1" class="shrink-0 min-h-8 flex items-center gap-2 px-3 py-1 border-b kt-v2-line text-left text-warm-600 hover:text-warm-800 dark:text-warm-300 dark:hover:text-warm-100" :title="signsShown(root)" :aria-label="t('ws.folders', { name: signsShown(rootName) })" aria-haspopup="menu" data-test="v2-file-folders" @click="menu = buttonMenuAnchor($event, { align: 'start' })">
      <SiteChip v-if="several" :node-id="node" always-show />
      <PathText class="flex-1 kt-text-caption font-mono" :path="root" :title="root" />
      <span class="i-carbon-chevron-down text-warm-400 shrink-0" />
    </button>

    <div v-if="hasGit" class="shrink-0 px-2 py-1 border-b kt-v2-line">
      <Segments :model-value="view" :options="views" :label="t('ws.view')" test-id="ws-view" @update:model-value="setView" />
    </div>
    <div class="flex-1 min-h-0">
      <ChangedFiles v-if="showsChanges" :style="textZoom('files')" :state="state" :rows="rows" :current="current" :node="node" @open="$emit('open-change', $event, node)" @retry="load" />
      <FileTreeView v-show="!showsChanges" ref="treeEl" :style="textZoom('files')" :root="root" :node="node" :editable="!!root" :changed="(path) => fileMarks.changed(path, node)" @select="$emit('open-file', $event, node)" @edited="fileMarks.refresh" />
    </div>

    <section class="shrink-0 border-t kt-v2-line flex flex-col" :class="touchedOpen ? 'max-h-[45%] min-h-32' : ''">
      <button class="h-8 shrink-0 flex items-center gap-2 px-3 kt-text-micro text-warm-500 hover:text-warm-700 dark:hover:text-warm-200" :aria-expanded="touchedOpen" data-test="v2-touched-toggle" @click="setTouchedOpen(!touchedOpen)">
        <span :class="touchedOpen ? 'i-carbon-chevron-down' : 'i-carbon-chevron-right'" />
        <span class="flex-1 text-left">{{ t("ws.touched") }}</span>
        <span v-if="touchedOpen" class="font-mono">{{ touchedCount }}</span>
      </button>
      <div v-if="touchedOpen" class="flex-1 min-h-0 overflow-y-auto px-2 pb-2 kt-text-caption" :style="textZoom('files')">
        <div v-if="!touchedCount" class="text-warm-400 text-center py-4">{{ t("ws.touchedEmpty") }}</div>
        <template v-for="action in TOUCHED_ACTIONS" :key="action">
          <div v-if="touched[action].length" class="mb-2">
            <div class="px-1 mb-0.5 kt-text-micro text-warm-400">{{ t(`ws.action.${action}`) }} · {{ touched[action].length }}</div>
            <button v-for="entry in touched[action]" :key="`${entry.action}\u0000${entry.node}\u0000${entry.path}\u0000${entry.command}`" class="w-full flex items-center gap-2 px-1.5 py-1 rounded text-left enabled:hover:bg-warm-200/60 dark:enabled:hover:bg-warm-800 disabled:cursor-default" :title="signsShown(entry.path || entry.command)" :disabled="!entry.path" @click="onTouched(entry)">
              <span class="w-3 shrink-0 text-center" :class="ACTION_STYLE[action].cls">{{ ACTION_STYLE[action].glyph }}</span>
              <PathText v-if="entry.path" class="font-mono text-warm-700 dark:text-warm-300 flex-1" :path="shortPath(entry.path)" :title="entry.path" /><span v-else class="font-mono text-warm-700 dark:text-warm-300 truncate flex-1">{{ signsShown(entry.command) }}</span>
              <SiteChip v-if="entry.path && entry.node !== node" :node-id="entry.node" always-show />
              <span v-if="entry.diff" class="kt-text-micro text-iolite shrink-0">{{ t("ws.diff") }}</span>
              <span class="kt-text-micro font-mono text-warm-400 shrink-0">{{ entry.tool }}</span>
            </button>
          </div>
        </template>
      </div>
    </section>
    <GraphContextMenu v-if="menu" v-bind="menu" :items="folderItems" @pick="pickFolder" @close="menu = null" />
  </aside>
</template>

<script setup>
import { signsShown } from "@/design/format/signs"
import { computed, ref, shallowRef, toRaw } from "vue"

import PathText from "@/design/PathText.vue"
import Segments from "@/design/choice/Segments.vue"
import TextSizeButton from "@/design/textSize/TextSizeButton.vue"
import { buttonMenuAnchor } from "@/design/menu/useFloatingMenu"
import SiteChip from "@/features/cluster/SiteChip.vue"
import { machineName } from "@/state/machines/machineName"
import GraphContextMenu from "@/design/menu/GraphContextMenu.vue"
import { useCommitChanges } from "@/features/session/model/changes/commitChanges"
import { useFileMarks } from "@/features/session/model/changes/fileMarks"
import { useSettled } from "@/features/session/model/changes/useSettled"
import { TOUCHED_ACTIONS, collectTouched, shortPath } from "@/features/chat/changes/touchedFiles"
import { baseName } from "@/features/files/languageOf"
import { useSessionV2 } from "@/features/session/model/sessionContext"
import { useV2T } from "@/platform/i18n/sessionTexts"
import ChangedFiles from "@/features/session/workspace/ChangedFiles.vue"
import FileTreeView from "@/features/session/workspace/FileTreeView.vue"
import { useEditorStore } from "@/features/editor/editor"
import { THIS_SERVER } from "@/features/files/filesAt"
import { fileKey } from "@/features/files/paths"
import { creaturePlace } from "@/features/files/reference/creaturePlace"
import { workFolders } from "@/features/files/workFolders"
import { useI18n } from "@/platform/i18n/i18n"
import { readLocalPref, writeLocalPref } from "@/platform/prefs/uiPrefs"
import { textZoom } from "@/platform/textSize/sizes"
import { vTextPlace } from "@/platform/textSize/textPlace"

/**
 * Workspace files: the lazy tree of a folder that creatures of the session work
 * in, on whatever machine, or what differs there from the last commit, and the
 * files they touched. Touched is rescanned when a
 * turn or a job ends (not per streamed token), and only while its section is open.
 */
// `current` is the key of the changed file whose difference is shown.
defineProps({ current: { type: String, default: "" } })
const emit = defineEmits(["collapse", "open-file", "open-diff", "open-change"])

const ACTION_STYLE = {
  wrote: { glyph: "✎", cls: "text-iolite" },
  read: { glyph: "●", cls: "text-aquamarine" },
  errored: { glyph: "✕", cls: "text-coral" },
  exec: { glyph: "$", cls: "text-amber" },
}

const t = useV2T()
const session = useSessionV2()
const chat = session.chat
const editor = useEditorStore()
const fileMarks = useFileMarks(session)
const treeEl = ref(null)
const { t: it } = useI18n()
const own = computed(() => ({ pwd: session.instance.value?.pwd || "", node: session.instance.value?.files_node || THIS_SERVER }))
const keyOf = (folder) => fileKey(folder.node, folder.pwd)
const folders = computed(() => workFolders(session.instance.value).filter((folder) => folder.pwd))
// The folder the user chose; the session's own until then, and when nobody works there any more.
const chosen = ref("")
const shown = computed(() => folders.value.find((folder) => keyOf(folder) === chosen.value) || own.value)
const root = computed(() => shown.value.pwd)
const node = computed(() => shown.value.node)
const menu = ref(null)
const folderItems = computed(() =>
  folders.value.map((folder) => ({
    id: keyOf(folder),
    label: several.value ? `${shortPath(folder.pwd)} · ${machineName(folder.node, it)}` : shortPath(folder.pwd),
    icon: keyOf(folder) === keyOf(shown.value) ? "i-carbon-checkmark" : "i-carbon-folder",
  })),
)
const several = computed(() => new Set(folders.value.map((folder) => folder.node)).size > 1)

function pickFolder(id) {
  chosen.value = id
  menu.value = null
}
const rootName = computed(() => baseName(root.value) || t("ws.files"))

const folder = computed(() => folders.value.find((one) => keyOf(one) === keyOf(shown.value)) || null)
const { state, rows, load } = useCommitChanges(session, () => folder.value)
const viewKey = () => `kt.v2.ws.${session.instanceId.value}.view`
const view = ref(readLocalPref(viewKey()) === "changes" ? "changes" : "files")
const views = computed(() => [
  { id: "files", label: t("ws.files") },
  { id: "changes", label: t("ws.changes"), count: state.value.data ? rows.value.length : null },
])
const hasGit = computed(() => !!folder.value && !!state.value.repo)
// Until the first answer the list says that it loads; the tree tells of a machine that never gave one.
const showsChanges = computed(() => view.value === "changes" && !!folder.value && (hasGit.value || (state.value.repo === undefined && !state.value.error)))

function setView(id) {
  view.value = id
  writeLocalPref(viewKey(), id)
  if (id === "changes") void load()
}

const openKey = () => `kt.v2.ws.${session.instanceId.value}.touched`
const touchedOpen = ref(readLocalPref(openKey()) === "1")
const touched = shallowRef(collectTouched({}))
const touchedCount = computed(() => TOUCHED_ACTIONS.reduce((n, a) => n + touched.value[a].length, 0))

function rescanTouched() {
  if (touchedOpen.value) touched.value = collectTouched(toRaw(chat.messagesByTab), (tab) => creaturePlace(session, tab))
}

function setTouchedOpen(open) {
  touchedOpen.value = open
  writeLocalPref(openKey(), open ? "1" : "0")
  rescanTouched()
}

function refreshAll() {
  treeEl.value?.refresh()
  rescanTouched()
  for (const path of editor.openFilePaths) editor.syncFromDisk(path)
}

function refreshAsked() {
  refreshAll()
  void fileMarks.refresh()
}

function onTouched(entry) {
  if (!entry.path) return
  if (entry.diff) emit("open-diff", { path: entry.path, node: entry.node, old: entry.diff.old, new: entry.diff.new })
  else emit("open-file", entry.path, entry.node)
}

// A finished turn (in any conversation) or job is when the agent's file work lands.
useSettled(chat, refreshAll)

rescanTouched()
</script>
