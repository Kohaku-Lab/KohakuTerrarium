<template>
  <div class="w-full h-full">
    <div ref="containerEl" class="w-full h-full" />
    <Teleport v-if="$slots.mark && markEl && marked" :to="markEl"><slot name="mark" /></Teleport>
    <Teleport v-if="stripEl" :to="stripEl"><slot name="change" /></Teleport>
  </div>
</template>

<script setup>
import { endEditor, ownAction } from "@/features/editor/editorLife"
import { gemMonacoTheme, loadMonaco } from "@/features/editor/gemMonaco"
import { editorFont, editorText } from "@/features/editor/editorText"
import { suggestionOptions } from "@/features/editor/suggestions"
import { useChangeMarks } from "@/features/editor/useChangeMarks"
import { useLineMark } from "@/features/editor/useLineMark"
import { useI18n } from "@/platform/i18n/i18n"
import { useThemeStore } from "@/platform/prefs/theme"

/**
 * The text editor. `mark` tells which lines the user marked, `{from, to, quote}` with
 * `quote()` giving what stands there, or null; the slot `mark` lies beside them,
 * and `ask` is the key or menu entry to ask about them.
 * `changes` are lines somebody else changed (`useChangeMarks.js`); the slot `change` lies
 * below the one with the id `change`, and `pick` is a click on the edge of one.
 * `place` (`{from, to}`) is scrolled to and coloured until the user puts the cursor elsewhere.
 */
const props = defineProps({
  buffer: { type: Object, default: null },
  filePath: { type: String, default: "" },
  content: { type: String, default: "" },
  language: { type: String, default: "" },
  place: { type: Object, default: null },
  changes: { type: Array, default: () => [] },
  change: { type: String, default: "" },
  // How much larger than usual the text is.
  textSize: { type: Number, default: 1 },
})

const emit = defineEmits(["edit", "change", "save", "mark", "ask", "pick"])

const containerEl = ref(null)
const theme = useThemeStore()
const { t } = useI18n()

let editor = null
let changeTimeout = null
let loadedBuffer = null
let loadedPath = ""
let suppressChange = false
let disposed = false

const lineMark = useLineMark({ onMark: (mark) => emit("mark", mark), onAsk: useSlots().mark && (() => emit("ask")), label: t("reference.askThis") })
const { el: markEl, marked } = lineMark
const changeMarks = useChangeMarks({ onPick: (id) => emit("pick", id) })
const stripEl = changeMarks.el
let colored = null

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

/** What it is for a screen reader, and how the keys get out of it. */
const spoken = () => `${props.filePath.split(/[\\/]/).pop()}. ${t("keys.editor")}`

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
    ariaLabel: spoken(),
    language: mapLanguage(props.language),
    theme: monacoTheme.value,
    automaticLayout: true,
    minimap: { enabled: false },
    ...editorText(props.textSize),
    ...editorFont(monaco),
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

  lineMark.attach(monaco, editor)
  changeMarks.attach(editor)
  changeMarks.show(props.changes, props.change)
  editor.onDidChangeCursorSelection(({ source }) => {
    if (source === "mouse" || source === "keyboard") colored?.clear()
  })
  showPlace()

  // Ctrl+S / Cmd+S save
  ownAction(editor, {
    id: "kt.save",
    label: t("common.save"),
    keybindings: [monaco.KeyMod.CtrlCmd | monaco.KeyCode.KeyS],
    run() {
      flushChange()
      emit("save", loadedBuffer, loadedPath)
    },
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
        lineMark.clear()
        const language = mapLanguage(props.language)
        editor.updateOptions({ ...suggestionOptions(language), ariaLabel: spoken() })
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

// After the text, which takes the marks with it.
watch(
  () => [props.changes, props.change],
  () => changeMarks.show(props.changes, props.change),
)

watch(
  () => props.place,
  () => editor && showPlace(),
)

watch(
  () => props.textSize,
  (size) => editor?.updateOptions(editorText(size)),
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
defineExpose({ flush: flushChange, reveal: changeMarks.reveal })

onBeforeUnmount(() => {
  disposed = true
  lineMark.forget()
  changeMarks.forget()
  emit("mark", null)
  flushChange()
  if (editor) {
    endEditor(editor)
    editor = null
  }
})
</script>

<style>
.kt-editor-place {
  background: color-mix(in srgb, var(--kg-mark-amber) 18%, transparent);
}
.kt-editor-change {
  background: color-mix(in srgb, var(--kg-mark-sage) 12%, transparent);
}
.kt-editor-change-edge,
.kt-editor-gone-edge {
  cursor: pointer;
}
.kt-editor-change-edge {
  border-left: 3px solid var(--kg-mark-sage);
}
.kt-editor-change-edge:hover {
  border-left-width: 6px;
}
.kt-editor-gone-edge::after {
  content: "";
  position: absolute;
  bottom: -4px;
  left: 0;
  border: 4px solid transparent;
  border-left: 6px solid var(--kg-mark-coral);
}
.kt-editor-gone-edge--top::after {
  top: -4px;
  bottom: auto;
}
.kt-editor-strip {
  z-index: 10;
}
.kt-editor-place-edge {
  border-left: 2px solid var(--kg-mark-amber);
}
</style>
