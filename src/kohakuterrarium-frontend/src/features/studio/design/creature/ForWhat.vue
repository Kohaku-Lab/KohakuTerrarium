<template>
  <textarea v-if="writing" ref="box" v-model="text" rows="3" class="st-forwhat kt-text-caption" :aria-label="t('design.unsaid.write')" data-keeps-escape data-test="design-about-text" @blur="done" @keydown="onKey" />
  <button v-else type="button" class="st-forwhat kt-text-caption" :title="t('design.unsaid.write')" data-test="design-about" @click="begin">
    <span class="line-clamp-3 [overflow-wrap:anywhere]">{{ creature.config.description || t("design.unsaid") }}</span>
  </button>
</template>

<script setup>
import { nextTick, ref } from "vue"

import { useDesign } from "@/features/studio/design/useDesign"
import { useI18n } from "@/platform/i18n/i18n"

/** What the creature is for, in a sentence, which a click makes a field. Lists and the start of a session show it. */
const { t } = useI18n()
const { creature } = useDesign()

const box = ref(null)
const writing = ref(false)
const text = ref("")

async function begin() {
  text.value = creature.config.description || ""
  writing.value = true
  await nextTick()
  box.value.focus()
}
function done() {
  if (!writing.value) return
  writing.value = false
  const said = text.value.trim().replace(/\s*\n\s*/g, " ")
  if (said !== (creature.config.description || "")) creature.patch("description", said || undefined)
}
function onKey(event) {
  if (event.isComposing || event.keyCode === 229) return
  if (event.key === "Escape") writing.value = false
  else if (event.key === "Enter") done()
  else return
  event.preventDefault()
  event.stopPropagation()
}
</script>
