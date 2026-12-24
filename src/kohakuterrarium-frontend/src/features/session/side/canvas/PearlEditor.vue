<template>
  <div class="h-full min-h-0 flex flex-col" data-test="pearl-editor">
    <div class="pearl-edit-bar">
      <input class="pearl-edit-title" :value="draft.title" :aria-label="t('pearl.title')" :title="t('pearl.title')" data-test="pearl-edit-title" @input="change({ title: $event.target.value })" />
      <button type="button" class="pearl-edit-btn" data-test="pearl-edit-cancel" @click="drop">{{ t("common.cancel") }}</button>
      <button type="button" class="pearl-edit-btn pearl-edit-save" :disabled="!ready" data-test="pearl-edit-save" @click="save">{{ t("common.save") }}</button>
    </div>
    <p v-if="waits && !behind" class="pearl-edit-waits" role="status" data-test="pearl-edit-waits">{{ away ? t("pearl.waits", { machine: away }) : t("pearl.waitsHeld") }}</p>
    <div v-if="behind" class="pearl-edit-behind" role="status" data-test="pearl-edit-behind">
      <span class="pearl-edit-said">{{ t(pearl.latest.made_by === "user" ? "pearl.newerYours" : "pearl.newer", { n: pearl.latest.number, name: pearl.creature }) }}</span>
      <button type="button" class="pearl-edit-btn" :aria-pressed="comparing" data-test="pearl-edit-compare" @click="compare">{{ t(comparing ? "pearl.compareOff" : "pearl.compareMine") }}</button>
      <button type="button" class="pearl-edit-btn" data-test="pearl-edit-theirs" @click="drop">{{ t("pearl.takeNewer") }}</button>
      <button type="button" class="pearl-edit-btn" data-test="pearl-edit-mine" @click="keepMine">{{ t("pearl.keepMine") }}</button>
      <button v-if="both" type="button" class="pearl-edit-btn pearl-edit-save" data-test="pearl-edit-both" @click="keepBoth">{{ t("pearl.keepBoth") }}</button>
    </div>
    <DiffView v-if="comparing && behind" class="flex-1 min-h-0" :text-size="textSize('canvas')" :original="newest" :modified="draft.content" :language="language" wrap fold :overview="false" />
    <MonacoEditor v-show="!comparing || !behind" ref="editor" class="flex-1 min-h-0" :text-size="textSize('canvas')" :file-path="pearl.key" :content="draft.content" :language="language" @change="(content) => change({ content })" @save="save" />
  </div>
</template>

<script setup>
import { computed, defineAsyncComponent, onBeforeUnmount, ref, shallowRef, watch } from "vue"
import { ElMessage } from "element-plus"

import { mergeLines } from "@/design/diff/mergeLines"
import { pearlLanguage } from "@/features/canvas/cards/pearlText"
import { pearlsAPI } from "@/features/canvas/store/pearlsApi"
import { useSessionCanvas } from "@/features/session/model/canvas/sessionCanvas"
import DiffView from "@/features/session/workspace/DiffView.vue"
import { registerUnsaved } from "@/platform/pageVersion/unsavedWork"
import { useI18n } from "@/platform/i18n/i18n"
import { textSize } from "@/platform/textSize/sizes"

const MonacoEditor = defineAsyncComponent(() => import("@/features/editor/MonacoEditor.vue"))

/**
 * The user's own change of a pearl's text and title, saved as its next version.
 * What is written stays when the view closes; saved while the creature's machine is away
 * or another program has its session open, it waits here until it can be saved. When the creature made a newer
 * version meanwhile, a line says so and nothing is saved until the user chooses.
 * Both changes go into the draft when they touch no place of the text together.
 */
const props = defineProps({ pearl: { type: Object, required: true } })

const canvas = useSessionCanvas()
const { pearls } = canvas
const { t } = useI18n()
const editor = ref(null)
const saving = ref(false)
const comparing = ref(false)
const newest = ref("")

// Its last content stays on screen while the saved version takes its place.
const last = ref({ title: "", content: "" })
const draft = computed(() => pearls.drafts[props.pearl.key] || last.value)
const behind = computed(() => pearls.isBehind(props.pearl))
const language = computed(() => pearlLanguage({ kind: props.pearl.kind, title: draft.value.title }))
const away = computed(() => canvas.awayFrom(props.pearl))
// While another program has the session open, the user can also try again.
const waits = computed(() => !!draft.value.waits)
const ready = computed(() => !(waits.value && away.value) && !saving.value && !behind.value && !!draft.value.title.trim())
registerUnsaved("files", () => !pearls.draftsAreKept())

function change(patch) {
  const before = pearls.drafts[props.pearl.key]
  if (before && Object.keys(patch).some((field) => patch[field] !== before[field])) pearls.setDraft(props.pearl.key, { ...patch, waits: false })
}

const flush = () => editor.value?.flush?.()
window.addEventListener("pagehide", flush)
onBeforeUnmount(() => window.removeEventListener("pagehide", flush))

function drop() {
  last.value = draft.value
  pearls.setDraft(props.pearl.key, null)
}

function report(key, error) {
  ElMessage.error(t(key, { error: error?.response?.data?.detail || error?.message || String(error) }))
}

async function save() {
  flush()
  if (!ready.value) return
  if (!draft.value.content.trim()) return ElMessage.warning(t("pearl.noText"))
  if (away.value) return pearls.setDraft(props.pearl.key, { waits: true })
  saving.value = true
  last.value = draft.value
  try {
    await pearls.saveDraft(props.pearl)
  } catch (error) {
    // A newer version is told by the line above the text, and so is what the text waits for.
    const status = error?.response?.status
    if ([423, 503].includes(status)) pearls.setDraft(props.pearl.key, { waits: true })
    else if (status !== 409) report("pearl.saveFailed", error)
  } finally {
    saving.value = false
  }
}

async function textOf(versionId) {
  const { text, html } = await pearlsAPI.version(props.pearl.scope, props.pearl.pearl_id, versionId)
  return text ?? html
}

async function compare() {
  if (comparing.value) return void (comparing.value = false)
  flush()
  try {
    newest.value = await textOf(props.pearl.latest.version_id)
    comparing.value = true
  } catch (error) {
    report("pearl.loadFailed", error)
  }
}

// The texts of the version the draft started from and of the newest one, while they differ.
const apart = shallowRef(null)
watch(
  () => behind.value && [props.pearl.key, draft.value.basedOn, props.pearl.latest.version_id].join(" "),
  async (which, _, onCleanup) => {
    let current = true
    onCleanup(() => (current = false))
    apart.value = null
    if (!which) return
    const { basedOn } = draft.value
    try {
      const [before, after] = await Promise.all([textOf(basedOn), textOf(props.pearl.latest.version_id)])
      if (current) apart.value = { before, after }
    } catch {
      // The other choices stay.
    }
  },
  { immediate: true },
)

const both = computed(() => {
  if (!behind.value || !apart.value) return null
  const { versions, latest } = props.pearl
  const old = versions.find(({ ids }) => ids.includes(draft.value.basedOn))?.title
  const title = mergeLines(old ?? latest.title, draft.value.title, latest.title)
  const content = mergeLines(apart.value.before, draft.value.content, apart.value.after)
  return title === null || content === null ? null : { title, content }
})

/** Put the newer version's changes into the user's text, which stays open to be read and saved. */
function keepBoth() {
  flush()
  if (!both.value) return
  comparing.value = false
  change({ ...both.value, basedOn: props.pearl.latest.version_id })
}

/** Go on with the user's text; the next save puts it after the newer version. */
function keepMine() {
  comparing.value = false
  change({ basedOn: props.pearl.latest.version_id })
}
</script>

<style scoped>
.pearl-edit-bar,
.pearl-edit-behind {
  display: flex;
  flex: none;
  align-items: center;
  gap: 0.375rem;
  padding: 0.375rem 0.5rem 0.375rem 0.75rem;
  border-bottom: 1px solid var(--color-border, rgba(160, 160, 160, 0.25));
  font-size: var(--kt-fs-body);
}
.pearl-edit-behind {
  flex-wrap: wrap;
  justify-content: flex-end;
  background: var(--kg-wash-amber);
  color: var(--kg-ink-amber);
}
.pearl-edit-waits {
  flex: none;
  margin: 0;
  padding: 0.5rem 0.75rem;
  border-bottom: 1px solid var(--color-border, rgba(160, 160, 160, 0.25));
  background: var(--kg-wash-amber);
  color: var(--kg-ink-amber);
  font-size: var(--kt-fs-body);
}
.pearl-edit-said {
  flex: 1 1 14rem;
  min-width: 0;
}
.pearl-edit-title {
  flex: 1;
  min-width: 0;
  height: 1.75rem;
  padding: 0 0.5rem;
  border: 1px solid var(--color-border, rgba(160, 160, 160, 0.3));
  border-radius: 0.375rem;
  background: transparent;
  color: var(--color-text, inherit);
}
.pearl-edit-btn {
  flex: none;
  height: 1.75rem;
  padding: 0 0.625rem;
  border-radius: 0.375rem;
}
.pearl-edit-btn:hover {
  background: rgba(140, 130, 120, 0.14);
}
.pearl-edit-save,
.pearl-edit-save:hover {
  background: var(--kg-solid-iolite);
  color: #fff;
}
.pearl-edit-save:disabled {
  opacity: 0.5;
}
</style>
