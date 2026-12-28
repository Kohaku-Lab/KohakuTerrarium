<template>
  <div class="h-full flex flex-col min-h-0" data-test="question-view">
    <div class="flex-1 min-h-0 flex flex-col" :class="item ? '' : 'overflow-y-auto'">
      <nav v-if="files.length" class="shrink-0 flex items-center gap-1 px-2 py-1.5 border-b kt-v2-line overflow-x-auto" :aria-label="t('question.look')">
        <button type="button" class="kt-question-tab" :class="item ? '' : 'is-on'" :aria-pressed="!item" data-test="question-tab-text" @click="key = ''">{{ t("question.whole") }}</button>
        <button v-for="one in files" :key="one.key" ref="tabs" type="button" class="kt-question-tab" :class="item?.key === one.key ? 'is-on' : ''" :aria-pressed="item?.key === one.key" :title="one.name" :data-test="`question-tab-${one.key}`" @click="key = one.key"><span :class="shownIcon(one)" />{{ shownLabel(one) }}</button>
      </nav>
      <ShownFile v-if="item" :key="`${message.eventId}:${item.key}`" class="flex-1" :item="item" :former="formerOf(item, message, versions)" :number="spec.number" :version="leaves" :marks="marks" :closed="!open" :picking="picking" :scope="scope" @pick="picking = $event" @open-file="$emit('openFile', { ...$event, show: item.key })" />
      <div v-else class="px-4 py-3">
        <h3 class="m-0 mb-2 kt-text-title font-semibold text-warm-800 dark:text-warm-100">
          {{ spec.title }}<span v-if="spec.number > 1" class="ml-2 kt-text-caption font-normal text-warm-500">{{ t("pearl.version", { n: spec.number }) }}</span>
        </h3>
        <QuestionText full :spec="spec" :machine="machine"><ShownList :items="shown" :version="leaves" @open="openItem" /></QuestionText>
        <details v-if="earlier.length" open class="mt-4 kt-text-caption" data-test="question-earlier">
          <summary class="cursor-pointer text-warm-500">{{ t("question.earlier", { n: earlier.length }) }}</summary>
          <ol class="m-0 mt-1.5 p-0 list-none flex flex-col gap-1.5">
            <li v-for="one in earlier" :key="one.eventId">
              <b class="font-medium">{{ t("pearl.version", { n: one.payload.number }) }}</b> · {{ endOf(one.payload, widgetFromLegacyMessage(one).resolution, t) || "–"
              }}<template v-for="(remark, i) in one.repliedValues?.remarks || []" :key="i"
                ><br /><span class="text-warm-500 font-mono">{{ remark.place }}</span> {{ remark.text }}</template
              >
            </li>
          </ol>
        </details>
      </div>
    </div>
    <footer class="shrink-0 border-t kt-v2-line px-4 pt-3 pb-3 flex flex-col gap-2 max-h-[55%] overflow-y-auto">
      <form v-if="open && picking" class="flex flex-col gap-1.5" data-test="question-remark" @submit.prevent="addRemark">
        <span class="font-mono kt-text-caption text-warm-500 break-words">{{ picking.place }}</span>
        <div class="flex gap-2 items-end">
          <AnswerField ref="field" v-model="remark" :placeholder="t('question.remarkHere')" data-test="question-remark-words" @send="addRemark" @keydown.esc.stop="picking = null" />
          <el-button type="primary" :disabled="!remark.trim()" data-test="question-remark-add" @click="addRemark">{{ t("question.addRemark") }}</el-button>
        </div>
      </form>
      <p v-else-if="open && item && markable && !remarks.length" class="m-0 kt-text-caption text-warm-500">{{ t(shownKind(item) === "image" ? "question.hintArea" : shownKind(item) === "markdown" ? "question.hintText" : "question.hintLine") }}</p>
      <ol v-if="open && remarks.length" class="m-0 p-0 list-none flex flex-col gap-1" data-test="question-remarks">
        <li v-for="(one, i) in remarks" :key="i" class="flex items-start gap-2 kt-text-caption">
          <span class="text-warm-500">{{ i + 1 }}</span>
          <span class="flex-1 min-w-0 break-words"
            ><span class="font-mono text-warm-500">{{ one.place }}</span> {{ one.text }}</span
          >
          <button type="button" class="kt-tap-around shrink-0 border-0 bg-transparent p-0 text-warm-500 hover:text-coral cursor-pointer" :aria-label="t('common.delete')" @click="dropRemark(i)"><span class="i-carbon-close" /></button>
        </li>
      </ol>
      <p v-if="open && away" class="m-0 kt-text-caption text-warm-500" data-test="question-later">{{ t("interaction.getsLater", { machine: away }) }}</p>
      <QuestionAnswer v-if="open" :id="message.eventId" :key="message.eventId" :spec="spec" :machine="machine" @answer="(action, values) => $emit('answer', action, values)" />
      <AnswerGiven v-else :spec="spec" :resolution="resolution" />
      <button v-if="!open && next" type="button" class="kt-question-tab self-start !max-w-full -ml-2.5" data-test="question-next" @click="$emit('next')">
        <span class="shrink-0 i-carbon-arrow-right" /><span class="truncate">{{ t("question.next", { title: next }) }}</span>
      </button>
    </footer>
  </div>
</template>

<script setup>
import { computed, nextTick, ref, watch } from "vue"
import { ElButton } from "element-plus"

import { isOpenQuestion, widgetFromLegacyMessage } from "@/state/message/widgetModel"
import AnswerField from "@/features/questions/AnswerField.vue"
import AnswerGiven from "@/features/questions/AnswerGiven.vue"
import QuestionAnswer from "@/features/questions/QuestionAnswer.vue"
import QuestionText from "@/features/questions/QuestionText.vue"
import { allShown, endOf, formerOf, hasParts, shownIcon, shownKind, shownLabel } from "@/features/questions/model"
import { keepRemarks, remarksOf } from "@/features/questions/remarks"
import ShownFile from "@/features/questions/shown/ShownFile.vue"
import ShownList from "@/features/questions/shown/ShownList.vue"
import { useI18n } from "@/platform/i18n/i18n"

/**
 * All of one question: its text and each file it shows, with remarks on places of them,
 * and the answers below. `versions` are its other versions, `show` the key of the thing
 * to begin with, `machine` the one its creature runs on when that is
 * not the server, `away` the same while it is away and gets the answer later, `next` the
 * title of another one that waits, `scope` the `{session, creature, pwd}` whose files a shown page
 * may load. Emits `answer(action, values)`, `pearl(item)`, `next`, and `openFile` when a page
 * leads to another file: `{path, hash, folder}` with the key `show` of the page.
 */
const props = defineProps({
  message: { type: Object, required: true },
  versions: { type: Array, default: () => [] },
  show: { type: String, default: "" },
  away: { type: String, default: "" },
  machine: { type: String, default: "" },
  next: { type: String, default: "" },
  scope: { type: Object, default: null },
})
const emit = defineEmits(["answer", "pearl", "next", "openFile"])

const MARKABLE = ["diff", "text", "image", "markdown"]

const { t } = useI18n()
const key = ref(props.show)
const picking = ref(null)
const remark = ref("")
const field = ref(null)
const tabs = ref([])

const spec = computed(() => props.message.payload || {})
const open = computed(() => isOpenQuestion(props.message))
const resolution = computed(() => widgetFromLegacyMessage(props.message).resolution)
const shown = computed(() => allShown(spec.value))
const files = computed(() => shown.value.filter((one) => one.kind === "file"))
const item = computed(() => files.value.find((one) => one.key === key.value) || null)
const markable = computed(() => item.value && MARKABLE.includes(shownKind(item.value)))
const leaves = computed(() => (open.value && hasParts(spec.value) ? props.message.eventId : ""))
const earlier = computed(() => props.versions.filter((one) => one.payload.number < spec.value.number))
const remarks = computed(() => remarksOf(props.message.eventId))
const marks = computed(() => {
  const numbered = remarks.value.map((one, i) => ({ ...one, number: i + 1 }))
  const now = picking.value?.at ? [{ at: picking.value.at, key: key.value, number: numbered.length + 1 }] : []
  return [...numbered, ...now].filter((one) => one.at && one.key === key.value)
})

watch(
  () => props.show,
  (show) => (key.value = show),
)
watch(key, async () => {
  picking.value = null
  await nextTick()
  const chosen = tabs.value.find((tab) => tab.classList.contains("is-on"))
  chosen?.scrollIntoView({ block: "nearest", inline: "nearest" })
})
watch(picking, async (now) => {
  if (!now) return
  await nextTick()
  field.value?.focus()
})

function openItem(one) {
  if (one.kind === "pearl") emit("pearl", one)
  else key.value = one.key
}

function addRemark() {
  const text = remark.value.trim()
  if (!text || !picking.value) return
  const { place, at } = picking.value
  keepRemarks(props.message.eventId, [...remarks.value, { place, text, ...(at && { at, key: key.value }) }])
  remark.value = ""
  picking.value = null
}

function dropRemark(i) {
  keepRemarks(
    props.message.eventId,
    remarks.value.filter((_, at) => at !== i),
  )
}
</script>

<style scoped>
.kt-question-tab {
  display: inline-flex;
  flex: none;
  align-items: center;
  gap: 0.375rem;
  min-height: 1.75rem;
  max-width: 14rem;
  padding: 0 0.625rem;
  overflow: hidden;
  border: 0;
  border-radius: 0.375rem;
  background: transparent;
  color: var(--kg-muted);
  font-size: var(--kt-fs-caption);
  white-space: nowrap;
  cursor: pointer;
}
.kt-question-tab:hover {
  background: rgb(120 110 98 / 0.14);
}
.kt-question-tab.is-on {
  background: color-mix(in srgb, var(--kg-mark-iolite) 16%, transparent);
  color: var(--color-text);
}
@media (pointer: coarse) {
  :deep(.el-textarea__inner) {
    min-height: 44px !important;
    padding-block: 0.625rem;
  }
  .kt-question-tab {
    min-height: 2.5rem;
  }
}
</style>
