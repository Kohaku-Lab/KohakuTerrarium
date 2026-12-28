<template>
  <div ref="scrollEl" class="h-full overflow-y-auto kt-text-body" data-test="v2-file-tree" @scroll="onScroll" @contextmenu="onRowMenu($event, top)">
    <div v-if="!tree && treeError" class="px-3 py-4 flex flex-col items-center gap-2 text-center" role="alert">
      <span class="text-coral break-words">{{ t("ws.treeFailed", { error: treeError }) }}</span>
      <button class="text-iolite dark:text-iolite-light hover:underline" @click="refresh">{{ t("ws.retry") }}</button>
    </div>
    <div v-else-if="!tree" class="px-3 py-4 text-warm-500 text-center">{{ root ? t("loading") : t("ws.noRoot") }}</div>
    <div v-else-if="!rows.length" class="px-3 py-4 text-warm-400 text-center">{{ t("ws.empty") }}</div>
    <div v-else role="tree" :aria-label="signsShown(top.name)" :style="{ height: `${rows.length * ROW}px`, position: 'relative' }">
      <div role="presentation" :style="{ transform: `translateY(${range[0] * ROW}px)` }">
        <button v-for="row in slice" :key="row.node.path" role="treeitem" :aria-level="row.depth + 1" :aria-posinset="row.at" :aria-setsize="row.of" :aria-expanded="canExpand(row.node) ? expanded.has(row.node.path) : null" :aria-selected="row.node.path === editor.activeFilePath" :tabindex="row.node.path === stop ? 0 : -1" :data-path="row.node.path" class="w-full flex items-center gap-1 pr-2 text-left select-none transition-colors" :class="row.node.path === editor.activeFilePath ? 'bg-iolite/10 text-iolite dark:text-iolite-light' : 'text-warm-600 dark:text-warm-300 hover:bg-warm-200/60 dark:hover:bg-warm-800'" :style="{ height: `${ROW}px`, paddingLeft: `${row.depth * 14 + 8}px` }" :title="signsShown(row.node.path)" :draggable="row.node.type !== 'directory'" @focus="focused = row.node.path" @keydown="onRowKey($event, row)" @click="onRow(row.node)" @contextmenu.stop="onRowMenu($event, row.node)" @dragstart="onRowDrag($event, row.node)">
          <template v-if="row.node.type === 'directory'">
            <span class="w-3 shrink-0 kt-text-micro text-warm-400" :class="loading.has(row.node.path) ? 'i-carbon-circle-dash animate-spin' : canExpand(row.node) ? (expanded.has(row.node.path) ? 'i-carbon-chevron-down' : 'i-carbon-chevron-right') : ''" />
            <span class="shrink-0" :class="expanded.has(row.node.path) ? 'i-carbon-folder-open text-amber' : 'i-carbon-folder text-amber/70'" />
          </template>
          <span v-else class="i-carbon-document shrink-0 ml-4 text-warm-400" />
          <span class="truncate">{{ signsShown(row.node.name) }}</span>
          <span v-if="row.node.type !== 'directory' && changed(row.node.path)" class="shrink-0 ml-auto px-1 rounded kt-text-micro bg-sage/12 text-sage-ink" :title="t('ws.changedHint')" data-test="tree-changed">{{ t("ws.changed") }}</span>
        </button>
      </div>
    </div>
    <input ref="pickerEl" type="file" multiple class="hidden" data-test="v2-file-picker" @change="onPicked" @cancel="onPicked" />
    <p v-if="files.progress.value" class="kt-v2-panel sticky bottom-0 px-3 py-1.5 truncate text-warm-500" role="status">{{ files.progress.value }}</p>
    <GraphContextMenu v-if="menu" :x="menu.x" :y="menu.y" :title="menu.node.name" :items="menu.items" @pick="onMenuPick" @close="menu = null" />
  </div>
</template>

<script>
// Expanded folders per tree root, shared by every mount of the tree.
const EXPANDED_BY_ROOT = new Map()
</script>

<script setup>
import { signsShown } from "@/design/format/signs"
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from "vue"

import GraphContextMenu from "@/design/menu/GraphContextMenu.vue"
import { canExpand, flattenTree, visibleRange } from "@/features/session/model/workspace/treeRows"
import { contextMenuAnchor } from "@/design/menu/useFloatingMenu"
import { actionMenuItems, runActionMenuId } from "@/ext/kinds/actions/actions"
import { baseName } from "@/features/files/languageOf"
import { useFileActions } from "@/features/session/workspace/useFileActions"
import { useV2T } from "@/platform/i18n/sessionTexts"
import { useEditorStore } from "@/features/editor/editor"
import { useHostsStore } from "@/platform/hosts/hosts"
import { THIS_SERVER } from "@/features/files/filesAt"
import { dragFile, handOverFile } from "@/features/files/reference/fileDrag"
import { fileDragOutSupported, startFileDrag } from "@/platform/desktop/hostBridge"

/** The workspace file tree: lazy-expanding directories, only the rows in view rendered; expanded folders persist per root for the page's life. */
const props = defineProps({
  root: { type: String, default: "" },
  // The machine that holds the files.
  node: { type: String, default: THIS_SERVER },
  // Whether the files can be changed from here.
  editable: { type: Boolean, default: false },
  // Whether the file at a path has lines of a creature that are not committed.
  changed: { type: Function, default: () => false },
})
const emit = defineEmits(["select", "edited"])

const ROW = 26
const t = useV2T()
const editor = useEditorStore()
const hosts = useHostsStore()
const scrollEl = ref(null)
const scrollTop = ref(0)
const viewport = ref(480)
const rootKey = () => `${props.node}\u0000${props.root}`
const expanded = ref(new Set(EXPANDED_BY_ROOT.get(rootKey()) || []))
watch(expanded, (set) => props.root && EXPANDED_BY_ROOT.set(rootKey(), set))
const loading = ref(new Set())
let frame = null
let resizeObserver = null

const shown = computed(() => editor.treeRoot === props.root && editor.node === props.node)
const tree = computed(() => (shown.value ? editor.treeData : null))
const treeError = computed(() => (shown.value ? editor.treeError : ""))
const rows = computed(() => flattenTree(tree.value, expanded.value))
const range = computed(() => visibleRange(rows.value.length, scrollTop.value, viewport.value, ROW))
const slice = computed(() => rows.value.slice(range.value[0], range.value[1]))

watch(
  rootKey,
  (key, previous) => {
    if (previous !== undefined) expanded.value = new Set(EXPANDED_BY_ROOT.get(key) || [])
    if (!props.root) return
    if (!shown.value) {
      editor.setTreeRoot(props.root, props.node)
      if (expanded.value.size) refresh()
    } else refresh()
  },
  { immediate: true },
)

function onScroll() {
  if (frame !== null) return
  frame = requestAnimationFrame(() => {
    frame = null
    scrollTop.value = scrollEl.value?.scrollTop || 0
  })
}

const menu = ref(null)

const top = computed(() => ({ path: props.root, name: baseName(props.root), type: "directory" }))
const pickerEl = ref(null)
let answerPicked = null

function pickFiles() {
  answerPicked?.([])
  pickerEl.value.value = ""
  return new Promise((resolve) => {
    answerPicked = resolve
    pickerEl.value.click()
  })
}

function onPicked() {
  answerPicked?.([...pickerEl.value.files])
  answerPicked = null
}

const files = useFileActions({
  node: () => props.node,
  pickFiles,
  changed: (folder) => {
    emit("edited")
    if (folder !== props.root) setOpen(folder, true)
    return refresh()
  },
})

function onRowMenu(event, node) {
  if (!props.root) return
  const own = props.editable ? files.menuItems(node, props.root) : []
  const added = node.path === props.root ? [] : actionMenuItems("file")
  const items = own.length && added.length ? [...own, { id: "added", divider: true }, ...added] : [...own, ...added]
  if (!items.length) return
  event.preventDefault()
  menu.value = { ...contextMenuAnchor(event), node, items }
}

function onMenuPick(id) {
  const node = menu.value?.node
  menu.value = null
  if (!node) return
  if (files.handles(id)) return files.run(id, node)
  runActionMenuId(id, { target: "file", path: node.path, name: node.name, isDirectory: node.type === "directory", node: props.node })
}

// A file row can be dragged to the desktop only when the tree lists this machine's own files.
const dragsOut = computed(() => fileDragOutSupported() && !hosts.activeHost && props.node === THIS_SERVER)

function onRowDrag(event, node) {
  if (node.type === "directory") return
  const file = { path: node.path, machine: props.node }
  if (!dragsOut.value) return dragFile(event, file)
  event.preventDefault()
  handOverFile(file)
  void startFileDrag([node.path])
}

// Tab stops at one row: the one that had the focus last, else the open file, else the first in view.
const focused = ref("")
const stop = computed(() => {
  const inView = (path) => slice.value.some((row) => row.node.path === path)
  return [focused.value, editor.activeFilePath].find(inView) ?? slice.value[0]?.node.path
})

async function focusRow(at) {
  const row = rows.value[at]
  if (!row) return
  const el = scrollEl.value
  const above = el.scrollTop - at * ROW
  const below = (at + 1) * ROW - el.scrollTop - el.clientHeight
  if (above > 0 || below > 0) el.scrollTop += above > 0 ? -above : below
  scrollTop.value = el.scrollTop
  await nextTick()
  el.querySelector(`[data-path="${CSS.escape(row.node.path)}"]`)?.focus({ preventScroll: true })
}

/** Up and down along the rows; right opens a folder or goes into it, left closes it or goes to the one it lies in. */
function onRowKey(event, row) {
  if (event.ctrlKey || event.altKey || event.metaKey || event.shiftKey) return
  const at = rows.value.findIndex((one) => one.node.path === row.node.path)
  const open = expanded.value.has(row.node.path)
  let to = null
  if (event.key === "ArrowDown") to = Math.min(at + 1, rows.value.length - 1)
  else if (event.key === "ArrowUp") to = Math.max(at - 1, 0)
  else if (event.key === "Home") to = 0
  else if (event.key === "End") to = rows.value.length - 1
  else if (event.key === "ArrowRight") {
    if (canExpand(row.node) && !open) void onRow(row.node)
    else if (rows.value[at + 1]?.depth > row.depth) to = at + 1
  } else if (event.key === "ArrowLeft") {
    if (open) setOpen(row.node.path, false)
    else to = rows.value.findLastIndex((one, i) => i < at && one.depth < row.depth)
  } else return
  event.preventDefault()
  if (to !== null) void focusRow(to)
}

function setOpen(path, open) {
  const next = new Set(expanded.value)
  if (open) next.add(path)
  else next.delete(path)
  expanded.value = next
}

async function onRow(node) {
  if (node.type !== "directory") {
    emit("select", node.path)
    return
  }
  if (expanded.value.has(node.path)) return setOpen(node.path, false)
  if (canExpand(node) && !(node.children || []).length) {
    loading.value = new Set(loading.value).add(node.path)
    try {
      await editor.expandTreeNode(node.path)
    } finally {
      const next = new Set(loading.value)
      next.delete(node.path)
      loading.value = next
    }
  }
  setOpen(node.path, true)
}

/**
 * Reload the tree, then reload every still-present expanded directory,
 * parents before children. Folders the user opens or closes meanwhile keep
 * that state.
 */
async function refresh() {
  const wanted = new Set(expanded.value)
  await editor.refreshTree()
  const byDepth = [...wanted].sort((a, b) => a.length - b.length)
  const reloaded = new Set()
  const gone = new Set()
  for (const path of byDepth) {
    if (!flattenTree(editor.treeData, reloaded).some((row) => row.node.path === path)) {
      gone.add(path)
      continue
    }
    await editor.expandTreeNode(path)
    reloaded.add(path)
  }
  if (gone.size) expanded.value = new Set([...expanded.value].filter((p) => !gone.has(p)))
}

onMounted(() => {
  if (typeof ResizeObserver === "undefined" || !scrollEl.value) return
  resizeObserver = new ResizeObserver(([entry]) => {
    viewport.value = entry.contentRect.height
  })
  resizeObserver.observe(scrollEl.value)
})
onBeforeUnmount(() => {
  resizeObserver?.disconnect()
  if (frame !== null) cancelAnimationFrame(frame)
})

defineExpose({ refresh, openMenu: (event) => onRowMenu(event, top.value) })
</script>
