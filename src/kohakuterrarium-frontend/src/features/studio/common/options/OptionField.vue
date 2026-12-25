<template>
  <div class="min-w-0" :data-field="spec.key" :data-test="`option-${spec.key}`">
    <div class="flex items-start gap-1.5" :class="{ 'mb-1.5': spec.kind !== 'switch' }">
      <span :id="`${id}-label`" class="min-w-0 kt-text-body [overflow-wrap:anywhere]" :class="{ 'font-mono': spec.named }">{{ spec.label }}<span v-if="spec.required" class="text-coral ml-0.5" :title="t('option.required')">*</span></span>
      <button type="button" class="kt-tap-around shrink-0 mt-1 kt-text-caption st-mute hover:text-[var(--kg-ink-iolite)]" :title="t('option.ask')" :aria-label="t('option.ask')" :aria-expanded="asked" data-test="option-ask" @click="asked = !asked"><span class="i-carbon-help block" aria-hidden="true" /></button>
      <el-switch v-if="spec.kind === 'switch'" class="ml-auto shrink-0 !h-6" :model-value="!!value" :aria-labelledby="`${id}-label`" :aria-label="spec.label" @update:model-value="$emit('change', $event)" />
    </div>
    <slot>
      <KSelect v-if="spec.kind === 'choice'" :model-value="chosen" :label="spec.label" :options="choices" @update:model-value="choose" />
      <ValueList v-else-if="spec.kind === 'words' || spec.kind === 'numbers'" :values="Array.isArray(value) ? value : []" :numbers="spec.kind === 'numbers'" :label="spec.label" :placeholder="spec.placeholder" @change="say($event, !$event.length && !spec.default?.length)" />
      <textarea v-else-if="spec.kind === 'json'" :value="typed ?? json" rows="3" :class="AREA" :aria-label="spec.label" :placeholder="spec.placeholder || (/^list/.test(spec.type || '') ? '[]' : '{}')" @input="typeJson($event.target.value)" @blur="wrong || (typed = null)" />
      <input v-else-if="spec.kind !== 'switch'" :value="modelValue ?? ''" :type="spec.kind === 'number' ? 'number' : 'text'" :min="spec.min" :max="spec.max" step="any" :list="spec.suggestions?.length ? `${id}-offers` : undefined" :placeholder="spec.placeholder || shownValue(spec.default)" :aria-label="spec.label" class="kt-v2-edge w-full px-2.5 py-1.5 rounded-lg border bg-[var(--v2-card)] kt-text-body outline-none focus:border-iolite" @input="type($event.target.value)" />
      <datalist v-if="spec.suggestions?.length" :id="`${id}-offers`">
        <option v-for="one in spec.suggestions" :key="one" :value="one" />
      </datalist>
    </slot>
    <p v-if="wrong" class="mt-1 kt-text-caption text-coral">{{ wrong }}</p>
    <p v-if="spec.about" class="mt-1 st-mute kt-text-caption [overflow-wrap:anywhere]">{{ spec.about }}</p>
    <p v-for="one in closed" :key="one.value" class="mt-1 st-mute kt-text-caption whitespace-pre-line">{{ one.label }}: {{ one.why }}</p>
    <p v-if="asked" class="mt-1 st-mute kt-text-caption [overflow-wrap:anywhere]" data-test="option-told">
      <code class="font-mono">{{ spec.path || spec.key }}</code> · {{ t(`option.kind.${spec.kind}`) }}<template v-if="usual"> · {{ t("option.usual", { value: usual }) }}</template>
    </p>
  </div>
</template>

<script setup>
import { computed, ref, useId } from "vue"

import KSelect from "@/design/form/KSelect.vue"
import { shownValue } from "@/features/studio/common/options/optionSpecs"
import ValueList from "@/features/studio/common/options/ValueList.vue"
import { useI18n } from "@/platform/i18n/i18n"

/** One option: the sentence that says what it is for, and a field that fits its type. Its name, type and default are told to who asks. */
const props = defineProps({
  /** As in `optionSpecs.js`; with `path`, where it stands in the config. */
  spec: { type: Object, required: true },
  /** What is set, undefined while nothing is. */
  modelValue: { default: undefined },
})
/** `undefined` takes the option out, so that its default counts. */
const emit = defineEmits(["change"])

const AREA = "kt-v2-edge w-full px-2.5 py-1.5 rounded-lg border bg-[var(--v2-card)] font-mono kt-text-code outline-none focus:border-iolite resize-y"
/** The choice that takes the option out. */
const NONE = "\0"

const { t } = useI18n()
const id = useId()
const asked = ref(false)
const wrong = ref("")

const value = computed(() => props.modelValue ?? props.spec.default)
const usual = computed(() => nameOf(props.spec.default) || shownValue(props.spec.default))
const nameOf = (one) => props.spec.choices?.find(({ value: it }) => it === one)?.label
const say = (one, out) => emit("change", out ? undefined : one)

const chosen = computed(() => (props.modelValue === undefined || props.modelValue === null ? NONE : String(props.modelValue)))
const choices = computed(() => {
  const offered = props.spec.choices.map((one) => ({ value: String(one.value), label: one.label, disabled: !!one.why }))
  const own = chosen.value !== NONE && !offered.some((one) => one.value === chosen.value)
  const none = usual.value ? t("option.asUsual", { value: usual.value }) : t("option.none")
  return [{ value: NONE, label: none }, ...offered, ...(own ? [{ value: chosen.value, label: chosen.value }] : [])]
})
const closed = computed(() => (props.spec.choices || []).filter((one) => one.why))
function choose(text) {
  const found = props.spec.choices.find((one) => String(one.value) === text)
  say(found ? found.value : text, text === NONE)
}

function type(text) {
  if (props.spec.kind !== "number") return say(text, !text)
  const number = Number(text)
  say(number, text === "" || Number.isNaN(number))
}

const json = computed(() => (value.value === null || value.value === undefined ? "" : JSON.stringify(value.value, null, 2)))
/** What stands in the field while it is no JSON, or is written in another way. */
const typed = ref(null)
function typeJson(text) {
  typed.value = text
  wrong.value = ""
  if (!text.trim()) return say(undefined, true)
  try {
    say(JSON.parse(text))
  } catch {
    wrong.value = t("studioApp.try.notJson")
  }
}
</script>
