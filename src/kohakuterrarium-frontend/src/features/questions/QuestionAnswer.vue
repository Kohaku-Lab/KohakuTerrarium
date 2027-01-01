<template>
  <div ref="rootEl" class="flex flex-col gap-2 min-w-0" data-test="question-answer">
    <div v-if="spec.options?.length" class="flex flex-col gap-1.5">
      <div v-for="option in spec.options" :key="option.id">
        <button type="button" class="kt-question-option kt-v2-line" :class="{ 'is-picked': picked === option, 'opacity-60': !ready }" :aria-disabled="!ready" :aria-pressed="option.remark ? picked === option : undefined" :data-test="`question-option-${option.id}`" @click="guard(() => choose(option))">
          <span class="kt-question-number">{{ option.id }}</span>
          <span class="min-w-0">
            <span class="block kt-text-body font-medium text-warm-800 dark:text-warm-100">{{ option.label }}</span>
            <span v-if="option.description" class="block kt-text-caption text-warm-600 dark:text-warm-400">{{ option.description }}</span>
          </span>
        </button>
        <ShownList v-if="shownOf(option).length" class="mt-1.5 ml-8" :items="shownOf(option)" @open="$emit('open', $event)" />
      </div>
    </div>
    <button v-if="spec.folder" type="button" class="kt-question-option kt-v2-line" data-test="question-folder" @click="choosing = true">
      <span class="i-carbon-folder shrink-0 mt-0.5 text-warm-500" /><span class="kt-text-body font-medium text-warm-800 dark:text-warm-100">{{ t("question.pickFolder") }}</span>
    </button>
    <FolderChoice v-if="spec.folder" v-model="choosing" :node="machine || '_host'" :title="t('touch.new.pickFolder')" @pick="pick" />
    <div v-if="spec.takes_yes || spec.options?.length" class="flex flex-wrap gap-2" :class="ready ? '' : 'opacity-60'">
      <el-button v-if="spec.takes_yes" type="primary" :aria-disabled="!ready" data-test="question-yes" @click="guard(() => send('yes'))">{{ remarks.length ? t("question.yesWith", { n: remarks.length }) : t("question.yes") }}</el-button>
      <el-button class="!ml-0" :aria-disabled="!ready" data-test="question-no" @click="guard(() => send('no'))">{{ t("question.no") }}</el-button>
    </div>
    <!-- In a narrow card the button stands below the field, which keeps room for words. -->
    <VoiceLine :voice="voice" />
    <div ref="words" class="flex gap-2 items-end flex-wrap" data-kept-typing>
      <AnswerField ref="field" v-model="text" :aria-label="wanted" :placeholder="wanted" class="flex-1 !min-w-[min(100%,15rem)] [@media(pointer:coarse)]:!min-w-[min(100%,7rem)]" data-test="question-words" @send="submit" />
      <VoiceButton :voice="voice" class="w-8 h-8 [@media(pointer:coarse)]:w-11 [@media(pointer:coarse)]:h-11 shrink-0 flex items-center justify-center rounded-md border-0 bg-transparent text-warm-500 hover:text-iolite dark:hover:text-iolite-light" :takes-keys="hasCursor" />
      <el-button :type="!picked && (spec.takes_yes || spec.options?.length) ? '' : 'primary'" :disabled="!picked && !text.trim() && !remarks.length" data-test="question-send" @click="submit">{{ remarks.length ? t("question.sendRemarks", { n: remarks.length }) : t("chat.widget.send") }}</el-button>
    </div>
  </div>
</template>

<script setup>
import { computed, ref, shallowRef, watch } from "vue"
import { ElButton } from "element-plus"

import AnswerField from "@/features/questions/AnswerField.vue"
import { keepTypedAnswer, typedAnswer } from "@/features/questions/typedAnswers"
import { allShown } from "@/features/questions/model"
import VoiceButton from "@/features/voice/hearing/VoiceButton.vue"
import VoiceLine from "@/features/voice/hearing/VoiceLine.vue"
import { useVoiceBox } from "@/features/voice/hearing/useVoiceBox"
import ShownList from "@/features/questions/shown/ShownList.vue"
import { remarksOf } from "@/features/questions/remarks"
import FolderChoice from "@/features/files/choosing/FolderChoice.vue"
import { useSettledTap } from "@/state/waiting/useSettledTap"
import { useI18n } from "@/platform/i18n/i18n"

/**
 * The answers to one open question: its options or yes and no by one press (an option that
 * asks for a remark is picked first and sent with it), and always
 * words of one's own; where a folder is asked for, one that is picked. What is typed, and the remarks on places, go with any of them.
 * With `pictures`, `open(item)` asks to see what an option shows.
 */
const props = defineProps({
  id: { type: String, required: true },
  spec: { type: Object, required: true },
  // What the options show stands under each of them.
  pictures: { type: Boolean, default: false },
  // The machine its creature runs on, when that is another one than the server.
  machine: { type: String, default: "" },
})
const emit = defineEmits(["answer", "open"])

const { t } = useI18n()
const rootEl = ref(null)
const { ready, guard } = useSettledTap(rootEl)
const shownOf = (option) =>
  props.pictures
    ? allShown(props.spec)
        .filter((item) => item.option === String(option.id))
        .map((item) => ({ ...item, pick: "" }))
    : []
const choosing = ref(false)
const text = ref(typedAnswer(props.id))
const field = ref(null)
// The option that waits for its remark.
const picked = shallowRef(null)
const wanted = computed(() => picked.value?.remark || props.spec.placeholder || t(remarks.value.length ? "question.andMore" : "question.ownWords"))
const words = ref(null)
const box = () => words.value?.querySelector("textarea")
const hasCursor = () => !!box() && document.activeElement === box()
const voice = useVoiceBox({ text, box, place: `question:${props.id}`, names: () => ({ names: [props.spec.title, ...(props.spec.options || []).map((one) => one.label)] }) })
const remarks = computed(() => remarksOf(props.id).map(({ place, text, out }) => ({ place, text, ...(out && { out }) })))

watch(text, (now) => keepTypedAnswer(props.id, now))
watch(
  () => typedAnswer(props.id),
  (now) => now.trim() !== text.value.trim() && (text.value = now),
)

function send(action, values = {}) {
  const said = text.value.trim()
  emit("answer", action, { ...values, ...(said && { text: said }), ...(remarks.value.length && { remarks: remarks.value }) })
}

/** An option by one press; one that asks for a remark is only picked, and let go by a second press. */
function choose(option) {
  if (!option.remark) return send("submit", { selected: option.id })
  picked.value = picked.value === option ? null : option
  if (picked.value) field.value?.focus()
}

/** The folder is the answer; what was typed stands below it. */
function pick(folder) {
  text.value = [folder, text.value.trim()].filter(Boolean).join("\n")
  send("submit")
}

function submit() {
  if (picked.value) return send("submit", { selected: picked.value.id })
  if (text.value.trim() || remarks.value.length) send("submit")
}
</script>

<style scoped>
.kt-question-option {
  display: flex;
  align-items: flex-start;
  gap: 0.625rem;
  width: 100%;
  min-height: 2.5rem;
  padding: 0.5rem 0.75rem;
  border-width: 1px;
  border-style: solid;
  border-radius: 0.5rem;
  background: transparent;
  text-align: left;
  cursor: pointer;
}
.kt-question-option:hover {
  border-color: var(--kg-edge-iolite);
  background: color-mix(in srgb, var(--kg-mark-iolite) 6%, transparent);
}
.kt-question-option.is-picked {
  border-color: var(--kg-edge-iolite);
  background: color-mix(in srgb, var(--kg-mark-iolite) 12%, transparent);
}
@media (pointer: coarse) {
  .kt-question-option,
  .el-button {
    min-height: 44px;
  }
}
.kt-question-number {
  color: var(--kg-muted);
  font-family: var(--font-mono, ui-monospace, monospace);
  font-size: var(--kt-fs-caption);
  line-height: 1.25rem;
}
</style>
