<template>
  <form class="kt-v2-line border-t pt-3 flex flex-col gap-3" data-test="design-own" @submit.prevent="make">
    <div class="grid grid-cols-[minmax(0,220px)_minmax(0,1fr)] tight:grid-cols-1 gap-3">
      <KField :label="t('design.own.name')" :error="wrong"><KInput v-model="name" :placeholder="t(`design.${kind.id}.example`)" autofocus data-test="design-own-name" /></KField>
      <KField :label="t(kind.id === 'plugins' ? 'design.own.does' : 'design.own.when')"><KInput v-model="about" data-test="design-own-about" /></KField>
    </div>
    <div class="flex items-center gap-2">
      <KButton variant="primary" type="submit" :disabled="busy || !name.trim() || !about.trim()" data-test="design-own-make">{{ t("design.own.make") }}</KButton>
      <KButton variant="ghost" @click="$emit('close')">{{ t("common.cancel") }}</KButton>
    </div>
  </form>
</template>

<script setup>
import { ref, watch } from "vue"

import KButton from "@/features/studio/common/KButton.vue"
import KField from "@/features/studio/common/KField.vue"
import KInput from "@/features/studio/common/KInput.vue"
import { blankPart, codeName } from "@/features/studio/design/shelf/blank"
import { useDesign } from "@/features/studio/design/useDesign"
import { creatureAPI } from "@/features/studio/store/api"
import { useI18n } from "@/platform/i18n/i18n"

/** Begins a part that the user writes: its name and what it is for; then its page opens. */
const props = defineProps({
  /** One of `KINDS`. */
  kind: { type: Object, required: true },
})
const emit = defineEmits(["close", "made"])

const { t } = useI18n()
const { creature, made, raised } = useDesign()
const name = ref("")
const about = ref("")
const wrong = ref("")
const busy = ref(false)
watch(name, () => (wrong.value = ""))

async function make() {
  const kind = props.kind.id
  const called = kind === "skills" ? codeName(name.value).replaceAll("_", "-") : codeName(name.value)
  if (!called) return void (wrong.value = t("design.own.letters"))
  if (made.value[kind].some((one) => one.name === called)) return void (wrong.value = t("design.own.taken", { name: called }))
  busy.value = true
  try {
    const { file, text, entry } = blankPart(kind, called, about.value.trim())
    if (kind === "skills") creature.setPromptFile(file, text)
    else {
      await creatureAPI.writePrompt(creature.name, file, text)
      creature.addModule(props.kind.entry, called, entry)
    }
    await raised.save()
    emit("made", { kind, name: called })
  } catch (err) {
    wrong.value = err?.message || String(err)
  } finally {
    busy.value = false
  }
}
</script>
