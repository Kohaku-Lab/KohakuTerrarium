<template>
  <div class="w-full h-full">
    <div ref="containerEl" class="w-full h-full" />
    <Teleport v-if="$slots.mark && markEl && marked" :to="markEl"><slot name="mark" /></Teleport>
  </div>
</template>

<script setup>
import { quoteLines } from "@/features/canvas/pointing/fileReference"
import { gemMonacoTheme, loadMonaco } from "@/features/editor/gemMonaco"
import { suggestionOptions } from "@/features/editor/suggestions"
import { useThemeStore } from "@/platform/theme/theme"

/**
 * The text editor. `mark` tells which lines the user marked, `{from, to, quote}` with
 * `quote()` giving what stands there, or null; the slot `mark` lies beside them.
 * `place` (`{from, to}`) is scrolled to and coloured until the user puts the cursor elsewhere.
 */
const props = defineProps({
  buffer: { type: Object, default: null },
  filePath: { type: String, default: "" },
  content: { type: String, default: "" },
  language: { type: String, default: "" },
  place: { type: Object, default: null },
})

const emit = defineEmits(["edit", "change", "save", "mark"])

const containerEl = ref(null)
const theme = useThemeStore()

let editor = null
let changeTimeout = null
let loadedBuffer = null
let loadedPath = ""
let suppressChange = false
let disposed = false

const MARK_SETTLES_MS = 120
const markEl = shallowRef(null)
const marked = shallowRef(null)
let markTimer = null
let markAt = null
let colored = null

/** Take over the selection; one that is still being drawn has no slot yet. */
function readMark(selection) {
  clearTimeout(markTimer)
  marked.value = markAt = null
  editor.layoutContentWidget(markWidget)
  if (!selection || selection.isEmpty()) return emit("mark", null)
  const from = selection.startLineNumber
  // A selection that ends before a line's first character does not hold that line.
  const to = selection.endColumn === 1 ? Math.max(from, selection.endLineNumber - 1) : selection.endLineNumber
  const model = editor.getModel()
  const lineAt = (n) => (n <= model.getLineCount() ? model.getLineContent(n) : "")
  const mark = { from, to, quote: () => (model.isDisposed() ? { text: "", cut: false } : quoteLines(lineAt, from, to)) }
  emit("mark", mark)
  markTimer = setTimeout(() => {
    marked.value = mark
    const upwards = selection.getDirection() === 1
    markAt = { position: selection.getPosition(), preference: upwards ? [1, 2] : [2, 1] }
    editor.layoutContentWidget(markWidget)
  }, MARK_SETTLES_MS)
}

const markWidget = {
  getId: () => "kt.mark",
  getDomNode: () => markEl.value,
  getPosition: () => markAt,
  suppressMouseDown: true,
}

function showPlace() {
  colored?.clear()
  if (!props.place) return
  const { from, to } = props.place
  const range = { startLineNumber: from, startColumn: 1, endLineNumber: to, endColumn: 1 }
  editor.setPosition({ lineNumber: from, column: 1 })
  colored = editor.createDecorationsCollection([{ range, options: { isWholeLine: true, className: "kt-editor-place", linesDecorationsClassName: "kt-editor-place-edge" } }])
  editor.revealLinesInCenter(from, to)
}

function flushChange() {
  if (changeTimeout === null) return
  clearTimeout(changeTimeout)
  changeTimeout = null
  if (editor) emit("change", editor.getValue(), loadedBuffer, loadedPath)
}

function replaceContent(content) {
  if (changeTimeout !== null) clearTimeout(changeTimeout)
  changeTimeout = null
  suppressChange = true
  try {
    editor.setValue(content)
  } finally {
    suppressChange = false
  }
}

const monacoTheme = computed(() => gemMonacoTheme(theme.dark))

/** Map common language identifiers to Monaco language IDs */
function mapLanguage(lang) {
  const map = {
    py: "python",
    python: "python",
    js: "javascript",
    javascript: "javascript",
    ts: "typescript",
    typescript: "typescript",
    jsx: "javascript",
    tsx: "typescript",
    md: "markdown",
    markdown: "markdown",
    json: "json",
    yaml: "yaml",
    yml: "yaml",
    toml: "ini",
    html: "html",
    css: "css",
    scss: "scss",
    vue: "html",
    sh: "shell",
    bash: "shell",
    rs: "rust",
    go: "go",
    java: "java",
    cpp: "cpp",
    c: "c",
    rb: "ruby",
    xml: "xml",
    sql: "sql",
    dockerfile: "dockerfile",
  }
  return map[lang?.toLowerCase()] || lang || "plaintext"
}

onMounted(async () => {
  const monaco = await loadMonaco()
  if (disposed) return
  loadedBuffer = props.buffer
  loadedPath = props.filePath

  editor = monaco.editor.create(containerEl.value, {
    value: props.content,
    language: mapLanguage(props.language),
    theme: monacoTheme.value,
    automaticLayout: true,
    minimap: { enabled: false },
    fontSize: 13,
    lineNumbers: "on",
    scrollBeyondLastLine: false,
    wordWrap: "on",
    tabSize: 2,
    renderWhitespace: "selection",
    bracketPairColorization: { enabled: true },
    ...suggestionOptions(mapLanguage(props.language)),
  })

  // Content change with debounce
  editor.onDidChangeModelContent(() => {
    if (suppressChange) return
    emit("edit", loadedBuffer, loadedPath)
    if (changeTimeout !== null) clearTimeout(changeTimeout)
    changeTimeout = setTimeout(flushChange, 300)
  })

  markEl.value = document.createElement("div")
  editor.addContentWidget(markWidget)
  editor.onDidChangeCursorSelection(({ selection, source }) => {
    readMark(selection)
    if (source === "mouse" || source === "keyboard") colored?.clear()
  })
  showPlace()

  // Ctrl+S / Cmd+S save
  editor.addCommand(monaco.KeyMod.CtrlCmd | monaco.KeyCode.KeyS, () => {
    flushChange()
    emit("save", loadedBuffer, loadedPath)
  })
})

// Watch filePath changes -> update content
watch(
  () => [props.filePath, props.buffer],
  () => {
    if (editor && props.content !== undefined) {
      flushChange()
      loadedBuffer = props.buffer
      loadedPath = props.filePath
      const model = editor.getModel()
      if (model) {
        replaceContent(props.content)
        readMark(null)
        const language = mapLanguage(props.language)
        editor.updateOptions(suggestionOptions(language))
        loadMonaco().then((m) => {
          if (!disposed && editor?.getModel() === model) m.editor.setModelLanguage(model, language)
        })
      }
    }
  },
)

// Watch content prop for external updates (e.g., revert)
watch(
  () => props.content,
  (newContent) => {
    if (editor && newContent !== editor.getValue()) {
      replaceContent(newContent)
    }
  },
)

watch(
  () => props.place,
  () => editor && showPlace(),
)

// Watch theme changes
watch(monacoTheme, (newTheme) => {
  if (editor) {
    loadMonaco().then((m) => {
      m.editor.setTheme(newTheme)
    })
  }
})

// Text typed in the last moment reaches the owner before it saves.
defineExpose({ flush: flushChange })

onBeforeUnmount(() => {
  disposed = true
  clearTimeout(markTimer)
  emit("mark", null)
  flushChange()
  if (editor) {
    editor.dispose()
    editor = null
  }
})
</script>

<style>
.kt-editor-place {
  background: color-mix(in srgb, var(--kg-mark-amber) 18%, transparent);
}
.kt-editor-place-edge {
  border-left: 2px solid var(--kg-mark-amber);
}
</style>
