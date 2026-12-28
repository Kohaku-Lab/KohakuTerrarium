<template>
  <div class="w-full h-full" data-test="v2-diff-view">
    <div ref="containerEl" class="w-full h-full" />
    <template v-for="side in sides" :key="side.name">
      <Teleport v-if="side.el.value && side.marked.value" :to="side.el.value"><slot name="mark" :mark="{ ...side.marked.value, side: side.name }" /></Teleport>
    </template>
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref, useSlots, watch } from "vue"

import { endEditor } from "@/features/editor/editorLife"
import { gemMonacoTheme, loadMonaco } from "@/features/editor/gemMonaco"
import { editorFont, editorText } from "@/features/editor/editorText"
import { useLineMark } from "@/features/editor/useLineMark"
import { useI18n } from "@/platform/i18n/i18n"
import { useThemeStore } from "@/platform/prefs/theme"

/**
 * Read-only side-by-side diff of two texts (Monaco's diff editor, loaded on mount).
 * The slot `mark` lies beside lines marked on either side and gets
 * `{from, to, quote, side: "old" | "new"}`; `ask` brings the same from the key.
 */
const props = defineProps({
  original: { type: String, default: "" },
  modified: { type: String, default: "" },
  language: { type: String, default: "plaintext" },
  wrap: { type: Boolean, default: false },
  // Long unchanged parts show as one line that opens on a click.
  fold: { type: Boolean, default: false },
  // From this width on the texts are side by side; below it old lines cannot be marked.
  besideFrom: { type: Number, default: 900 },
  // The bar at the edge that marks the changes of the whole text.
  overview: { type: Boolean, default: true },
  // New texts are those of the same file, which stays where the user reads.
  keepPlace: { type: Boolean, default: false },
  // How much larger than usual the text is.
  textSize: { type: Number, default: 1 },
})

const emit = defineEmits(["ask"])
const slots = useSlots()

const { t } = useI18n()
const sides = ["old", "new"].map((name) => ({ name, ...useLineMark({ onAsk: (mark) => emit("ask", { ...mark, side: name }), label: t("reference.askThis") }) }))
const containerEl = ref(null)
const theme = useThemeStore()
const monacoTheme = computed(() => gemMonacoTheme(theme.dark))
let monacoApi = null
let diffEditor = null
let models = []
let disposed = false

function setModels() {
  if (!monacoApi || !diffEditor) return
  const next = [monacoApi.editor.createModel(props.original, props.language), monacoApi.editor.createModel(props.modified, props.language)]
  const place = props.keepPlace && models.length ? diffEditor.saveViewState() : null
  diffEditor.setModel({ original: next[0], modified: next[1] })
  if (place) diffEditor.restoreViewState(place)
  for (const model of models) model.dispose()
  models = next
}

onMounted(async () => {
  const monaco = await loadMonaco()
  if (disposed) return
  monacoApi = monaco
  diffEditor = monaco.editor.createDiffEditor(containerEl.value, {
    readOnly: true,
    automaticLayout: true,
    renderSideBySide: true,
    renderSideBySideInlineBreakpoint: props.besideFrom,
    wordWrap: props.wrap ? "on" : "off",
    minimap: { enabled: false },
    renderOverviewRuler: props.overview,
    hideUnchangedRegions: { enabled: props.fold },
    ...editorText(props.textSize),
    ...editorFont(monaco),
    scrollBeyondLastLine: false,
    theme: monacoTheme.value,
  })
  if (slots.mark) {
    sides[0].attach(monaco, diffEditor.getOriginalEditor())
    sides[1].attach(monaco, diffEditor.getModifiedEditor())
  }
  setModels()
})

watch(() => [props.original, props.modified, props.language], setModels)
watch(
  () => props.textSize,
  (size) => diffEditor?.updateOptions(editorText(size)),
)
watch(monacoTheme, (name) => monacoApi?.editor.setTheme(name))

onBeforeUnmount(() => {
  disposed = true
  for (const side of sides) side.forget()
  if (diffEditor) endEditor(diffEditor)
  for (const model of models) model.dispose()
  models = []
})
</script>
