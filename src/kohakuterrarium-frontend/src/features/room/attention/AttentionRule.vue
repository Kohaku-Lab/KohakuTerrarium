<template>
  <div class="attention" :class="[rows ? 'attention--rows' : touch ? 'attention--touch' : '']" data-test="attention-rule">
    <label>
      <span>{{ t("attention.mode") }}</span>
      <select :key="`mode:${nonce}`" class="input-field" :value="rule.mode || AS_ABOVE" :disabled="busy" data-test="attention-mode" @change="pick('mode', $event.target.value)">
        <option v-if="above" :value="AS_ABOVE">{{ t("attention.asAbove", { value: modeText(above.mode) }) }}</option>
        <option v-for="mode in MODES" :key="mode" :value="mode">{{ modeText(mode) }}</option>
      </select>
    </label>
    <p v-if="rows || rule.mode">{{ t(`attention.means.${mode}`) }}</p>
    <template v-if="mode === 'addressed'">
      <label v-for="row in numbersOf(rule)" :key="row.key">
        <span>{{ t(`attention.${row.key}`) }}</span>
        <select :key="`${row.key}:${nonce}`" class="input-field" :value="row.value" :disabled="busy" :data-test="`attention-${row.key}`" @change="pick(row.key, $event.target.value)">
          <option v-if="above" :value="AS_ABOVE">{{ t("attention.asAbove", { value: shown(row.key, above[row.key]) }) }}</option>
          <option v-for="option in row.options" :key="option" :value="option">{{ shown(row.key, option) }}</option>
        </select>
      </label>
    </template>
  </div>
</template>

<script setup>
import { computed, ref } from "vue"

import { AS_ABOVE, MODES, numbersOf } from "@/features/room/attention/attention"
import { useI18n } from "@/platform/i18n/i18n"

/**
 * Who reads the messages of a channel at once, and when the others do. `rule` holds what is
 * said here, `above` the whole rule that fills the rest; without it every value is chosen
 * here. `change` gets what was picked, null for a value left to `above`, and may be refused.
 * `rows`: they are lines of a settings card.
 */
const props = defineProps({
  rule: { type: Object, required: true },
  above: { type: Object, default: null },
  change: { type: Function, required: true },
  // It is that of a single creature.
  one: { type: Boolean, default: false },
  touch: { type: Boolean, default: false },
  rows: { type: Boolean, default: false },
})

const { t } = useI18n()
const busy = ref(false)
const nonce = ref(0)
const mode = computed(() => props.rule.mode || props.above?.mode || MODES[0])

const modeText = (id) => t(`attention.${props.one ? "of" : "mode"}.${id}`)
const isTime = (key) => key.endsWith("_seconds")
function shown(key, value) {
  const n = Number(value)
  if (!isTime(key)) return String(n)
  return n && n % 60 === 0 ? t("attention.minutes", { n: n / 60 }) : t("attention.seconds", { n })
}

async function pick(key, value) {
  busy.value = true
  try {
    const picked = key === "mode" ? value : Number(value)
    await props.change({ [key]: value === AS_ABOVE ? null : picked })
  } finally {
    busy.value = false
    // Shows the server's value again when the change was refused.
    nonce.value += 1
  }
}
</script>

<style scoped>
.attention {
  box-sizing: border-box;
  min-width: 0;
  color: var(--kg-text-2);
  font-size: var(--kt-fs-caption);
}
.attention label {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.125rem 0.5rem;
  min-height: 2rem;
}
.attention label > span {
  flex: 1 1 8.5rem;
  min-width: 0;
}
.attention select {
  width: auto;
  max-width: 100%;
  height: 1.75rem;
  padding: 0 0.5rem;
  font-size: inherit;
  text-overflow: ellipsis;
}
.attention p {
  margin: 0;
  padding: 0.125rem 0 0.375rem;
  color: var(--kg-muted);
  line-height: 1.5;
}
.attention--rows > * {
  border-top: 1px solid var(--v2-line);
}
.attention--rows > :first-child,
.attention--rows > p {
  border-top: 0;
}
.attention--rows label {
  gap: 0.25rem 1rem;
  padding: 0.75rem 1rem;
  color: var(--kg-text);
  font-size: var(--kt-fs-body);
  font-weight: 500;
}
.attention--rows select {
  background-color: var(--el-fill-color-blank);
  font-weight: 400;
}
.attention--rows p {
  margin-top: -0.5rem;
  padding: 0 1rem 0.75rem;
}
.attention--touch {
  color: var(--kg-text);
  font-size: var(--kt-fs-body);
}
.attention--touch label {
  min-height: 3.375rem;
  padding: 0.25rem 0;
}
.attention--touch select {
  height: 2.75rem;
  padding: 0 0.75rem;
}
</style>
