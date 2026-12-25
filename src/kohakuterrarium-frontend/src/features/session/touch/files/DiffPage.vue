<template>
  <TouchPage :title="name" :sub="sub" :scroll="false" test-id="diff-page" @back="$emit('back')">
    <template #actions>
      <TextSizeButton v-if="hunks.length" place="fileText" :class="ACTION" class="text-lg" />
      <button v-if="hunks.length" type="button" :class="[ACTION, wrap ? '!text-iolite dark:!text-iolite-light' : '']" :aria-pressed="wrap" :aria-label="t('touch.files.wrap')" data-test="diff-wrap" @click="wrap = !wrap"><span class="i-carbon-text-wrap text-lg" /></button>
      <button v-if="entry?.status !== 'deleted'" type="button" :class="ACTION" :aria-label="t('touch.files.whole')" data-test="diff-whole" @click="openWhole"><span class="i-carbon-document text-lg" /></button>
    </template>
    <div ref="scroller" v-text-place="'fileText'" :style="textZoom('fileText')" :class="{ 'kt-diff-page--long': !wrap }" class="kt-diff-page flex-1 min-h-0 overflow-auto overscroll-contain pb-4" :aria-busy="loading" data-test="diff-body">
      <p v-if="counts && (counts.added || counts.removed)" class="kt-diff-note !pb-2 font-mono" :class="NOTE" data-test="diff-counts">
        <span v-if="counts.added" class="text-sage-ink">+{{ counts.added }}</span> <span v-if="counts.removed" class="text-coral-shadow dark:text-coral-light">−{{ counts.removed }}</span>
      </p>
      <p v-if="error" :class="NOTE" class="kt-diff-note !text-coral-shadow dark:!text-coral-light" role="alert">{{ error }}</p>
      <p v-else-if="loading && !hunks.length" :class="NOTE">{{ t("touch.session.loading") }}</p>
      <p v-for="note in notes" :key="note.key" :class="NOTE" class="kt-diff-note" :data-test="`diff-note-${note.key}`">{{ t(`touch.files.${note.key}`, note.params) }}</p>
      <button v-if="!loading && !error && !hunks.length && entry?.status !== 'deleted'" type="button" class="kt-v2-line mx-4 min-h-11 px-4 border rounded-xl text-[15px] font-medium text-iolite dark:text-iolite-light active:bg-warm-200/60 dark:active:bg-warm-800" data-test="diff-open" @click="openWhole">{{ t("touch.files.whole") }}</button>
      <UnifiedDiff v-if="hunks.length" :hunks="hunks" :wrap="wrap" :picked="picked" askable :expandable="!rebuilt" @pick="picked = $event" @expand="expand" />
    </div>
    <SayAbout v-if="picked" class="kt-v2-chrome kt-v2-line shrink-0 border-t !px-3 pt-2" @say="say" />
    <footer v-if="picked" :class="FOOT" class="gap-1 !border-t-0" data-test="diff-ask-bar">
      <button type="button" :class="ACTION" :aria-label="t('touch.files.lineUp')" data-test="diff-line-up" @click="step(-1)"><span class="i-carbon-chevron-up text-xl" /></button>
      <button type="button" :class="ACTION" :aria-label="t('touch.files.lineDown')" data-test="diff-line-down" @click="step(1)"><span class="i-carbon-chevron-down text-xl" /></button>
      <button type="button" class="flex-1 min-w-0 h-12 px-3 rounded-xl bg-iolite text-white active:bg-iolite-shadow flex flex-col items-center justify-center" data-test="diff-ask" @click="ask">
        <span class="max-w-full truncate text-[15px] leading-[19px] font-medium">{{ t("touch.files.askWho", { name: asked }) }}</span
        ><span class="max-w-full truncate font-mono text-[12px] leading-[15px] opacity-85" data-test="diff-place">{{ placeName(name, part.lines) }}</span>
      </button>
      <button type="button" :class="ACTION" :aria-label="t('common.cancel')" data-test="diff-unpick" @click="picked = null"><span class="i-carbon-close text-xl" /></button>
    </footer>
    <footer v-else-if="list.length > 1" :class="FOOT">
      <button type="button" class="disabled:opacity-35" :class="[ACTION, '!w-14']" :disabled="at < 1" :aria-label="t('touch.files.previous')" data-test="diff-previous" @click="go(at - 1)"><span class="i-carbon-chevron-left text-xl" /></button>
      <span class="flex-1 text-center text-[13.5px] text-warm-600 dark:text-warm-400" data-test="diff-position">{{ t("touch.files.position", { i: at + 1, n: list.length }) }}</span>
      <button type="button" class="disabled:opacity-35" :class="[ACTION, '!w-14']" :disabled="at >= list.length - 1" :aria-label="t('touch.files.next')" data-test="diff-next" @click="go(at + 1)"><span class="i-carbon-chevron-right text-xl" /></button>
    </footer>
  </TouchPage>
</template>

<script setup>
import { computed, nextTick, ref, shallowRef, watch } from "vue"

import UnifiedDiff from "@/design/diff/UnifiedDiff.vue"
import { countChanges, movePick, partOf } from "@/design/diff/diffLines"
import TextSizeButton from "@/design/textSize/TextSizeButton.vue"
import { placeName, quoteLines } from "@/features/canvas/pointing/fileReference"
import { creatureNameFor, tabKeyFor } from "@/features/session/model/creatureKeys"
import { useSessionV2 } from "@/features/session/model/sessionContext"
import { baseName } from "@/features/session/model/workspace/languageOf"
import SayAbout from "@/features/session/touch/files/SayAbout.vue"
import { callHunks, writtenFiles } from "@/features/session/touch/files/changes"
import { fileKey, fullPath, pathBelow, pathKey } from "@/features/session/model/files/paths"
import { ACTION, FOOT, NOTE } from "@/features/session/touch/files/look"
import { useChanges } from "@/features/session/touch/files/useChanges"
import { creaturePlace } from "@/features/session/model/files/reference/creaturePlace"
import { useAskAbout } from "@/features/session/model/files/reference/useAskAbout"
import TouchPage from "@/features/shell/touch/TouchPage.vue"
import { terrariumAPI } from "@/platform/api/api"
import { useI18n } from "@/platform/i18n/i18n"
import { cssZoom } from "@/platform/textSize/cssZoom"
import { textZoom } from "@/platform/textSize/sizes"
import { vTextPlace } from "@/platform/textSize/textPlace"

/**
 * One file's change since the last commit; without one, what the conversations
 * tell was written. `payload`: `{ path, creature, root }` with an absolute path,
 * and `list` and `at` to go to the files before and after it. A picked line or
 * part goes into the message to the creature that wrote it.
 */
const props = defineProps({ payload: { type: Object, required: true } })
defineEmits(["back"])

// Unchanged lines around a change: each step shows more of the file.
const CONTEXTS = [3, 25, 150, 100_000]

const ctx = useSessionV2()
const { t } = useI18n()
const changes = useChanges(ctx)
const about = useAskAbout(ctx)

const scroller = ref(null)
const wrap = ref(true)
const picked = ref(null)
const entry = shallowRef(null)
const diff = shallowRef(null)
const loading = ref(false)
const error = ref("")
let context = 0
let request = 0

const list = computed(() => props.payload.list || [])
const at = computed(() => props.payload.at || 0)
const name = computed(() => baseName(props.payload.path))
const written = computed(() => writtenFiles(ctx.chat, ctx.instance.value).get(fileKey(creaturePlace(ctx, props.payload.creature).node, props.payload.path)))
const rebuilt = computed(() => !loading.value && !error.value && !diff.value?.status)
const hunks = computed(() => (rebuilt.value ? callHunks(written.value?.calls) : diff.value?.hunks || []))
const counts = computed(() => {
  if (rebuilt.value) return hunks.value.length ? countChanges(hunks.value) : null
  return diff.value?.added != null ? { added: diff.value.added, removed: diff.value.removed } : null
})
const pwdOf = (creature) => (ctx.instance.value?.creatures || []).find((c) => c.name === creature)?.pwd || ctx.instance.value?.pwd || ""
const sub = computed(() =>
  [
    written.value?.who.join(", "),
    pathBelow(entry.value ? props.payload.root || diff.value?.root || "" : pwdOf(props.payload.creature), props.payload.path)
      .split("/")
      .slice(0, -1)
      .join("/"),
  ]
    .filter(Boolean)
    .join(" · "),
)

const notes = computed(() => {
  if (loading.value || error.value) return []
  if (rebuilt.value) return [{ key: hunks.value.length ? "rebuilt" : "noDiff" }]
  const { status, old_path: was, binary, reason, truncated } = diff.value
  return [status === "renamed" && { key: "was", params: { path: was || entry.value?.old_path } }, status === "conflicted" && { key: "conflict" }, reason === "too_large" ? { key: "tooLarge" } : binary && { key: "binary" }, entry.value?.mode_changed && { key: "mode" }, truncated && { key: "diffCut" }, !hunks.value.length && !binary && !reason && ["added", "deleted"].includes(status) && { key: "noLines" }].filter(Boolean)
})

// The creature whose chat gets the question: one that wrote the file, else the shown one.
const asked = computed(() => {
  const shown = creatureNameFor(ctx.chat.activeTab, ctx.chat._rootSourceName) || ""
  const who = written.value?.who || []
  if (who.includes(shown)) return shown
  return who[who.length - 1] || (shown && !shown.startsWith("ch:") ? shown : props.payload.creature)
})

/** What to say when the files of `creature` cannot be asked for: what the chat has of them is shown while its machine is away. */
function failure(creature, said) {
  const machine = said && ctx.chat.machineAwayAt?.(tabKeyFor(creature, ctx.chat._rootSourceName))
  if (!machine) return said
  return callHunks(written.value?.calls).length ? "" : t("machine.away", { machine })
}

/** Find the file among the changes and read its difference; `keep` leaves what is shown until then. */
async function load({ keep = false } = {}) {
  const mine = ++request
  const { path, creature, root = "" } = props.payload
  loading.value = true
  error.value = ""
  picked.value = null
  if (!keep) diff.value = entry.value = null
  try {
    const all = (keep && changes.at(creature, root).data) || (await changes.load(creature, root))
    if (mine !== request) return
    const problem = all ? "" : changes.at(creature, root).error
    const found = (all?.files || []).find((file) => file.readable !== false && pathKey(fullPath(all.root, file.path)) === pathKey(path))
    const answer = found ? await terrariumAPI.getDiff(ctx.sessionId.value, creature, { path: found.path, oldPath: found.old_path, root: all.root, context: CONTEXTS[context] }) : null
    if (mine !== request) return
    entry.value = found || null
    // A file too long to compare has a reason but no status of its own.
    diff.value = answer && { ...answer, status: answer.status || (answer.reason ? found.status : null) }
    error.value = failure(creature, problem)
  } catch (err) {
    if (mine === request) error.value = failure(creature, err?.response?.data?.detail || err?.message || String(err))
  } finally {
    if (mine === request) loading.value = false
  }
}

watch(
  () => [props.payload.path, props.payload.creature, props.payload.root],
  () => {
    context = 0
    if (scroller.value) scroller.value.scrollTop = scroller.value.scrollLeft = 0
    void load()
  },
  { immediate: true },
)

/** Show more unchanged lines; the part under the tapped row stays where it is. */
async function expand(h) {
  const line = hunks.value[h].lines.find((l) => l.new != null)
  const find = () => line && scroller.value?.querySelector(`[data-new="${line.new}"]`)
  const before = find()?.getBoundingClientRect().top
  context = Math.min(context + 1, CONTEXTS.length - 1)
  await load({ keep: true })
  for (let i = 0; before != null && i < 2; i++) {
    await nextTick()
    const now = find()?.getBoundingClientRect().top
    if (now != null) scroller.value.scrollTop += (now - before) / cssZoom(scroller.value)
    await new Promise((done) => requestAnimationFrame(done))
  }
}

async function step(by) {
  picked.value = movePick(hunks.value, picked.value, by)
  await nextTick()
  scroller.value?.querySelector(".kt-diff__line--picked")?.scrollIntoView?.({ block: "nearest" })
}

const go = (i) => ctx.openSide("diff", { ...list.value[i], list: list.value, at: i })
const openWhole = () => ctx.openSide("file", { path: props.payload.path, scope: { session: ctx.sessionId.value, creature: props.payload.creature } })

const part = computed(() => picked.value && partOf(hunks.value[picked.value.hunk], picked.value.from, picked.value.to))
function chosen() {
  const { lines, rows } = part.value
  const { path, creature } = props.payload
  const machine = creaturePlace(ctx, creature).node
  return { path, machine, lines, diff: true, ...quoteLines((n) => rows[n - 1], 1, rows.length) }
}
const ask = () => about.ask(chosen(), asked.value)
const say = (text) => about.say(chosen(), text, asked.value)
</script>

<style scoped>
.kt-diff-page {
  container-type: inline-size;
}
/* What is no line of code stays in view while long lines scroll sideways. */
.kt-diff-page--long {
  scrollbar-gutter: stable;
}
.kt-diff-page--long .kt-diff-note {
  position: sticky;
  left: 0;
  width: 100cqi;
  box-sizing: border-box;
}
</style>
