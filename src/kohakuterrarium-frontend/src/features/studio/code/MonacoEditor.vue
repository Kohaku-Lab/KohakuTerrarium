<template>
  <div ref="containerEl" @focusout="tell" class="w-full h-full" />
</template>

<script setup>
import { onMounted, onUnmounted, ref, watch } from "vue"

import { endEditor, ownAction } from "@/features/editor/editorLife"
import { gemMonacoTheme, loadMonaco } from "@/features/editor/gemMonaco"
import { suggestionOptions } from "@/features/editor/suggestions"
import { useI18n } from "@/platform/i18n/i18n"
import { useThemeStore } from "@/platform/theme/theme"

/**
 * Studio-local Monaco wrapper.
 *
 * Deliberately a fresh component, not an import of the runner's
 * MonacoEditor — studio wants different defaults (body-only mode,
 * readonly toggle, studio-tuned language dispatch) and the isolation
 * contract forbids cross-tree imports.
 *
 * Languages: "python" | "yaml" | "json" | "markdown" | "plaintext"
 * — anything Monaco recognises works. We let the caller pass the
 * identifier directly and fall back to plaintext on miss.
 */

const props = defineProps({
  modelValue: { type: String, default: "" },
  language: { type: String, default: "plaintext" },
  readOnly: { type: Boolean, default: false },
  /** Hide the left gutter (line numbers + folding). Useful for tight embeds. */
  minimal: { type: Boolean, default: false },
  /** Autofocus after mount. */
  autofocus: { type: Boolean, default: false },
})

const emit = defineEmits(["update:modelValue", "save"])

const containerEl = ref(null)
const theme = useThemeStore()
const { t } = useI18n()

let editor = null
let suppressEmit = false
let changeDebounce = null
let unmounted = false

/** Hands over what was typed since the last time, so that a button outside acts on all of it. */
function tell() {
  if (!changeDebounce) return
  clearTimeout(changeDebounce)
  changeDebounce = null
  emit("update:modelValue", editor.getValue())
}

onMounted(async () => {
  const monaco = await loadMonaco()
  // The import is async: a page that re-renders while loading unmounts this first.
  if (unmounted || !containerEl.value) return

  editor = monaco.editor.create(containerEl.value, {
    value: props.modelValue,
    ariaLabel: t("keys.editor"),
    language: mapLanguage(props.language),
    theme: gemMonacoTheme(theme.dark),
    automaticLayout: true,
    minimap: { enabled: false },
    fontSize: 13.5,
    lineNumbers: props.minimal ? "off" : "on",
    folding: !props.minimal,
    glyphMargin: !props.minimal,
    lineDecorationsWidth: props.minimal ? 0 : 10,
    scrollBeyondLastLine: false,
    wordWrap: "on",
    tabSize: 4,
    insertSpaces: true,
    renderWhitespace: "selection",
    bracketPairColorization: { enabled: true },
    readOnly: props.readOnly,
    contextmenu: true,
    ...suggestionOptions(mapLanguage(props.language)),
  })

  editor.onDidChangeModelContent(() => {
    if (suppressEmit) return
    clearTimeout(changeDebounce)
    changeDebounce = setTimeout(tell, 180)
  })

  ownAction(editor, {
    id: "kt.save",
    label: t("common.save"),
    keybindings: [monaco.KeyMod.CtrlCmd | monaco.KeyCode.KeyS],
    run() {
      tell()
      emit("save")
    },
  })

  if (props.autofocus) editor.focus()
})

watch(
  () => props.modelValue,
  (next) => {
    if (!editor) return
    const current = editor.getValue()
    if (current === next) return
    suppressEmit = true
    editor.setValue(next ?? "")
    suppressEmit = false
  },
)

watch(
  () => props.language,
  async (next) => {
    if (!editor) return
    const monaco = await loadMonaco()
    const model = editor.getModel()
    if (model) monaco.editor.setModelLanguage(model, mapLanguage(next))
    editor.updateOptions(suggestionOptions(mapLanguage(next)))
  },
)

watch(
  () => props.readOnly,
  (next) => {
    if (editor) editor.updateOptions({ readOnly: !!next })
  },
)

watch(
  () => theme.dark,
  async (dark) => {
    const monaco = await loadMonaco()
    monaco.editor.setTheme(gemMonacoTheme(dark))
  },
)

onUnmounted(() => {
  unmounted = true
  if (changeDebounce) clearTimeout(changeDebounce)
  if (editor) {
    endEditor(editor)
    editor = null
  }
})

function mapLanguage(lang) {
  if (!lang) return "plaintext"
  const l = String(lang).toLowerCase()
  if (l === "py") return "python"
  if (l === "yml") return "yaml"
  if (l === "md") return "markdown"
  return l
}
</script>
