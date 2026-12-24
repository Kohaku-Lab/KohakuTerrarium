<template>
  <main v-text-place="'fileText'" class="h-full min-w-0 min-h-0 flex flex-col" data-test="v2-editor-column">
    <div class="h-9 shrink-0 flex items-center gap-0.5 px-2 border-b kt-v2-line overflow-x-auto scrollbar-none" @wheel="wheelAlong">
      <button v-for="path in editor.openFilePaths" :key="path" class="group flex items-center gap-1.5 h-7 px-2.5 rounded-md kt-text-body shrink-0 max-w-48" :class="!activeDiff && editor.activeFilePath === path ? 'bg-warm-100 dark:bg-warm-800 text-warm-800 dark:text-warm-100' : 'text-warm-500 hover:text-warm-800 dark:hover:text-warm-200'" :title="path" @click="selectFile(path)">
        <span v-if="editor.openFiles[path]?.dirty" class="w-1.5 h-1.5 rounded-full bg-amber shrink-0" />
        <span class="truncate">{{ baseName(path) }}</span>
        <span class="i-carbon-close kt-text-caption text-warm-400 opacity-0 group-hover:opacity-100 hover:text-warm-700" :title="t('close')" @click.stop="closeFile(path)" />
      </button>
      <button v-for="d in diffs" :key="d.id" class="group flex items-center gap-1.5 h-7 px-2.5 rounded-md kt-text-body shrink-0 max-w-48" :class="activeDiff === d.id ? 'bg-iolite/10 text-iolite dark:text-iolite-light' : 'text-warm-500 hover:text-warm-800 dark:hover:text-warm-200'" :title="d.path" @click="activeDiff = d.id">
        <span class="i-carbon-compare shrink-0" />
        <span class="truncate">{{ baseName(d.path) }}</span>
        <span class="i-carbon-close kt-text-caption text-warm-400 opacity-0 group-hover:opacity-100 hover:text-warm-700" :title="t('close')" @click.stop="closeDiff(d.id)" />
      </button>
      <span class="flex-1" />
      <template v-if="!activeDiff && editor.activeFile">
        <button v-for="view in availableViews" :key="view.key" class="h-6 px-2 rounded kt-text-body flex items-center gap-1 shrink-0" :class="activeView?.key === view.key ? 'bg-iolite/15 text-iolite' : 'text-warm-500 hover:text-warm-800 dark:hover:text-warm-200'" :title="view.label" :data-test="`ext-file-view-${view.id}`" @click="toggleView(view)"><span :class="view.icon" />{{ view.label }}</button>
        <button v-if="isMarkdown" class="h-6 px-2 rounded kt-text-body flex items-center gap-1 shrink-0" :class="richMarkdown ? 'bg-iolite/15 text-iolite' : 'text-warm-500 hover:text-warm-800 dark:hover:text-warm-200'" @click="toggleRich"><span :class="richMarkdown ? 'i-carbon-document' : 'i-carbon-code'" />{{ richMarkdown ? t("ws.rich") : t("ws.code") }}</button>
        <button class="h-6 px-2 rounded kt-text-body text-warm-500 hover:text-warm-800 dark:hover:text-warm-200 disabled:opacity-40 shrink-0" :disabled="!editor.activeFile.dirty" @click="editor.revertFile(editor.activeFilePath)">{{ t("ws.revert") }}</button>
        <button class="h-6 px-2.5 rounded kt-text-body bg-iolite text-white disabled:opacity-40 shrink-0" :disabled="!editor.activeFile.dirty" @click="editor.saveFile(editor.activeFilePath)">{{ t("ws.save") }}</button>
      </template>
      <span v-else-if="currentDiff" class="kt-text-caption text-warm-400 font-mono truncate max-w-72" :title="currentDiff.path">{{ currentDiff.path }}</span>
      <TextSizeButton v-if="currentDiff || editor.activeFile" place="fileText" class="w-7 h-7 rounded-md kt-text-body text-warm-500 hover:text-warm-800 dark:hover:text-warm-200" />
    </div>

    <div v-if="!activeDiff && editor.activeFile?.saveError" class="kt-v2-line shrink-0 flex items-center gap-2 px-3 py-1.5 border-b kt-text-caption text-coral" role="alert">
      <span class="i-carbon-warning-alt shrink-0" />
      <span class="flex-1 min-w-0 truncate">{{ t("ws.saveFailed", { error: editor.activeFile.saveError }) }}</span>
    </div>
    <div v-if="!activeDiff && editor.activeFile?.conflict" class="kt-v2-line shrink-0 flex items-center gap-2 px-3 py-1.5 border-b kt-text-caption bg-amber/10 text-amber-shadow dark:text-amber-light" role="alert">
      <span class="i-carbon-warning-alt shrink-0" />
      <span class="flex-1 min-w-0">{{ t("ws.conflict") }}</span>
      <button class="shrink-0 hover:underline" @click="editor.revertFile(editor.activeFilePath)">{{ t("ws.reload") }}</button>
    </div>
    <ChangeBar v-if="showsCode && (marks.length || undoProblem)" :key="editor.activeFilePath" :marks="marks" :current="openMark" :problem="undoProblem" @pick="goTo" @problem="undoProblem = $event" />
    <OldLines v-if="oldLines" :style="textZoom('fileText')" :text="oldLines" @close="oldLines = ''" />
    <div class="flex-1 min-h-0">
      <DiffView v-if="currentDiff" :text-size="textSize('fileText')" :original="currentDiff.old" :modified="currentDiff.new" :language="languageOf(currentDiff.path)" @ask="askDiff">
        <template #mark="{ mark: part }"><AskAboutButton :keys="ASK_KEYS" @ask="askDiff(part)" @say="sayDiff(part, $event)" /></template>
      </DiffView>
      <template v-else-if="editor.activeFile">
        <FileViewHost v-if="activeView" :key="activeView.key" :style="textZoom('fileText')" :view="activeView" :path="editor.activeFilePath" :content="editor.activeFile.content" :language="editor.activeFile.language || languageOf(editor.activeFilePath)" />
        <VditorEditor v-else-if="isMarkdown && richMarkdown" ref="richEl" :text-size="textSize('fileText')" :buffer="editor.activeFile" :file-path="editor.activeFilePath" :content="editor.activeFile.content" @edit="onEdit" @change="onChange" @save="onSave" />
        <MonacoEditor v-else ref="codeEl" :text-size="textSize('fileText')" :buffer="editor.activeFile" :file-path="editor.activeFilePath" :content="editor.activeFile.content" :language="editor.activeFile.language || languageOf(editor.activeFilePath)" :place="place" :changes="marks" :change="openMark" @edit="onEdit" @change="onChange" @save="onSave" @mark="mark = $event" @ask="ask" @pick="openMark = openMark === $event ? '' : $event">
          <template #mark><AskAboutButton :keys="ASK_KEYS" @ask="ask" @say="say" /></template>
          <template #change><ChangeStrip v-if="shownMark" :key="openMark" :mark="shownMark" @close="openMark = ''" @problem="undoProblem = $event" /></template>
        </MonacoEditor>
      </template>
      <div v-else class="h-full flex flex-col items-center justify-center gap-2 px-6 text-center text-warm-400 kt-text-body">
        <span class="i-carbon-document text-3xl opacity-30" />
        <span>{{ editor.loading ? t("loading") : t("ws.pickFile") }}</span>
      </div>
    </div>
  </main>
</template>

<script setup>
import { ElMessageBox } from "element-plus"
import { computed, nextTick, onBeforeUnmount, ref, shallowRef, watch } from "vue"

import { wheelAlong } from "@/design/dom/wheelAlong"
import TextSizeButton from "@/design/textSize/TextSizeButton.vue"
import { findPlace } from "@/features/canvas/pointing/fileReference"
import MonacoEditor from "@/features/editor/MonacoEditor.vue"
import { VditorEditor } from "@/features/editor/lazyVditor"
import { useFileMarks } from "@/features/session/model/changes/fileMarks"
import { useSettled } from "@/features/session/model/changes/useSettled"
import { fileScope } from "@/features/session/model/files/conversationFiles"
import { fileKind } from "@/features/session/model/files/fileKind"
import { THIS_SERVER, filesAt } from "@/features/session/model/files/filesAt"
import { creaturePlace } from "@/features/session/model/files/reference/creaturePlace"
import { useAskAbout } from "@/features/session/model/files/reference/useAskAbout"
import { useSessionV2 } from "@/features/session/model/sessionContext"
import { baseName, languageOf } from "@/features/session/model/workspace/languageOf"
import { useV2T } from "@/features/session/model/v2Strings"
import AskAboutButton from "@/features/session/side/file/AskAboutButton.vue"
import OldLines from "@/features/session/side/file/OldLines.vue"
import ChangeBar from "@/features/session/workspace/ChangeBar.vue"
import ChangeStrip from "@/features/session/workspace/ChangeStrip.vue"
import DiffView from "@/features/session/workspace/DiffView.vue"
import { fullPath, pathKey } from "@/features/session/touch/files/changes"
import FileViewHost from "@/ext/kinds/FileViewHost.vue"
import { defaultFileView, fileViewsFor } from "@/ext/kinds/fileViews"
import { useEditorStore } from "@/features/editor/store/editor"
import { displayAccelerator } from "@/platform/desktop/accelerator"
import { readWorkspaceText } from "@/platform/api/workspaceFiles"
import { textSize, textZoom } from "@/platform/textSize/sizes"
import { vTextPlace } from "@/platform/textSize/textPlace"

/**
 * The workspace editor: open-file tabs of the session's editor store,
 * Monaco (or the rich markdown editor), and read-only diff tabs for an
 * agent edit's before / after. Marked lines can go into the draft; `ask` is
 * emitted before they do. Lines that creatures changed carry a mark with its undo.
 */
const emit = defineEmits(["ask"])

const t = useV2T()
const ctx = useSessionV2()
const editor = useEditorStore()
const about = useAskAbout(ctx)
const ASK_KEYS = displayAccelerator("CommandOrControl+I")
const diffs = ref([])
const activeDiff = ref(null)
const richFiles = ref(new Set())
let diffSeq = 0

const currentDiff = computed(() => diffs.value.find((d) => d.id === activeDiff.value) || null)
const isMarkdown = computed(() => /\.(md|markdown|mdx)$/i.test(editor.activeFilePath || ""))
const richMarkdown = computed(() => richFiles.value.has(editor.activeFilePath))

function selectFile(path) {
  activeDiff.value = null
  editor.selectFile(path)
}

async function closeFile(path) {
  if (editor.openFiles[path]?.dirty) {
    try {
      await ElMessageBox.confirm(t("ws.closeDirty", { name: baseName(path) }), t("ws.closeDirtyTitle"), {
        type: "warning",
        confirmButtonText: t("ws.discard"),
        cancelButtonText: t("ws.keep"),
      })
    } catch {
      return
    }
  }
  editor.closeFile(path)
}

const inFolder = (path) => fullPath(ctx.instance.value?.pwd || "", path)
/** The open tab of the file at `path`, whatever way it is spelled, or `path` for a new one. */
const tabOf = (path) => editor.openFilePaths.find((open) => pathKey(fullPath("", open)) === pathKey(fullPath("", path))) || path

/** Open a file of the tree: text in the editor, anything else in the file view beside the chat. */
async function openFile(path) {
  activeDiff.value = null
  const whole = inFolder(path)
  if (isText(path) && (await editor.openFile(tabOf(whole === fullPath("", path) ? path : whole))) !== false) return
  const reader = ctx.instance.value?.creatures?.find((c) => (c.home_node || THIS_SERVER) === editor.node)
  ctx.openSide("file", { path: whole, scope: fileScope(ctx, reader?.name) })
}
const isText = (path) => ["text", "markdown", "html"].includes(fileKind(path))

function showDiff({ path, old, new: next }) {
  const existing = diffs.value.find((d) => d.path === path && d.old === old && d.new === next)
  if (existing) {
    activeDiff.value = existing.id
    return
  }
  const id = `diff:${++diffSeq}`
  diffs.value = [...diffs.value, { id, path, old, new: next }]
  activeDiff.value = id
}

// The lines the user marked in the open file: `{from, to, quote}`.
const mark = shallowRef(null)
const opened = computed(() => {
  const file = editor.activeFile
  if (activeDiff.value || !file) return null
  const { from, to, quote } = mark.value || {}
  return { path: editor.activeFilePath, machine: file.node, unsaved: file.dirty, ...(from ? { lines: [from, to], quote } : {}) }
})
const owner = {}
watch(opened, (file) => ctx.viewing.show(owner, file), { immediate: true })
onBeforeUnmount(() => ctx.viewing.show(owner, null))

function marked() {
  const { quote, ...file } = opened.value
  return { ...file, ...quote() }
}
function ask() {
  emit("ask")
  void about.ask(marked())
}
function say(text) {
  emit("ask")
  void about.say(marked(), text)
}

/** Lines of the shown change: old ones as removed, new ones where the file has them now. */
async function markedInDiff({ side, quote }) {
  const { path } = currentDiff.value
  const { text, cut } = quote()
  const file = { path, machine: editor.node, text, cut }
  if (side === "old") return { ...file, diff: true, text: text.replace(/^/gm, "-") }
  try {
    const { content } = await filesAt(editor.node).readFile(inFolder(path))
    const found = findPlace(content, { text, cut })
    return found ? { ...file, lines: [found.from, found.to] } : file
  } catch {
    return file
  }
}
async function askDiff(part) {
  const file = await markedInDiff(part)
  emit("ask")
  void about.ask(file)
}
async function sayDiff(part, text) {
  const file = await markedInDiff(part)
  emit("ask")
  void about.say(file, text)
}

// Where a link or a reference leads in the open file, and what it said there when that is gone.
const place = shallowRef(null)
// The id of the changed place whose strip is open.
const openMark = ref("")
const undoProblem = ref("")
const oldLines = ref("")
watch(
  () => editor.activeFilePath,
  () => {
    mark.value = place.value = null
    oldLines.value = openMark.value = undoProblem.value = ""
  },
  { flush: "sync" },
)

/** Open a text file that a conversation names, at its lines; false for what the editor cannot show. */
async function openNamed({ path, line, endLine, place: said, machine, scope }) {
  if (!isText(path)) return false
  const node = machine || creaturePlace(ctx, scope.creature).node
  try {
    if (!machine) path = (await readWorkspaceText(scope, path)).path
  } catch {
    return false
  }
  path = tabOf(path)
  const wasOpen = !!editor.openFiles[path]
  await editor.openFile(path, node)
  if (editor.activeFilePath !== path) return false
  if (wasOpen) await editor.syncFromDisk(path)
  activeDiff.value = null
  if (!line && !said) return true
  showCode(path)
  const lines = said?.lines || (line ? [line, endLine || line] : null)
  place.value = findPlace(editor.activeFile.content, { ...said, lines })
  oldLines.value = place.value ? "" : said?.text || ""
  return true
}

function closeDiff(id) {
  diffs.value = diffs.value.filter((d) => d.id !== id)
  if (activeDiff.value === id) activeDiff.value = diffs.value.at(-1)?.id || null
}

const viewChoice = ref({})
const availableViews = computed(() => fileViewsFor(editor.activeFilePath))
const activeView = computed(() => {
  const path = editor.activeFilePath
  const chosen = viewChoice.value[path]
  if (chosen === "code") return null
  if (chosen) return availableViews.value.find((view) => view.key === chosen) || null
  return defaultFileView(path)
})

// Picking the shown view again returns to the code editor.
function toggleView(view) {
  const path = editor.activeFilePath
  viewChoice.value = { ...viewChoice.value, [path]: activeView.value?.key === view.key ? "code" : view.key }
}

/** Show the text of a file, not its rendered page. */
function showCode(path) {
  viewChoice.value = { ...viewChoice.value, [path]: "code" }
  richFiles.value = new Set([...richFiles.value].filter((one) => one !== path))
}

function toggleRich() {
  const next = new Set(richFiles.value)
  if (next.has(editor.activeFilePath)) next.delete(editor.activeFilePath)
  else next.add(editor.activeFilePath)
  richFiles.value = next
}

const codeEl = ref(null)
const fileMarks = useFileMarks(ctx)
const showsCode = computed(() => !activeDiff.value && editor.activeFile && !activeView.value && !(isMarkdown.value && richMarkdown.value))
const marks = computed(() => {
  const file = editor.activeFile
  return showsCode.value ? fileMarks.marksIn({ path: editor.activeFilePath, node: file.node, text: file.content, saved: file.diskContent }) : []
})
const shownMark = computed(() => marks.value.find((one) => one.id === openMark.value) || null)
void fileMarks.refresh()
useSettled(ctx.chat, fileMarks.refresh)
// What git compares is the file on disk.
watch(
  () => [editor.activeFilePath, editor.activeFile?.diskContent],
  ([path, saved], [before, was]) => path === before && saved !== was && void fileMarks.refresh(),
)

async function goTo(id) {
  openMark.value = id
  await nextTick()
  codeEl.value?.reveal(id)
}

function onChange(content, buffer, path) {
  editor.updateContent(path, content, buffer)
}

function onEdit(buffer, path) {
  editor.markEdited(path, buffer)
}

// A reload keeps what was typed up to the last key.
const richEl = ref(null)
const flush = () => (codeEl.value || richEl.value)?.flush?.()
window.addEventListener("pagehide", flush)
onBeforeUnmount(() => window.removeEventListener("pagehide", flush))

// A file kept over a reload may have changed on disk meanwhile.
for (const path of editor.openFilePaths) if (editor.openFiles[path].dirty) void editor.syncFromDisk(path)

function onSave(buffer, path) {
  if (editor.openFiles[path] === buffer) editor.saveFile(path)
}

defineExpose({ openFile, openNamed, showDiff })
</script>
