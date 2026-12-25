<template>
  <section class="st-part" data-test="design-code">
    <PartHead icon="i-carbon-code" :title="t('design.code.title')">
      <slot v-if="place.file" name="changed"
        ><span class="st-mute kt-text-caption">{{ t("design.code.direct") }}</span></slot
      >
    </PartHead>
    <template v-if="place.file">
      <p v-if="error" class="kt-text-caption text-coral mb-2 [overflow-wrap:anywhere]" role="alert">{{ error }}</p>
      <div v-if="source !== null" class="kt-v2-line border rounded-xl overflow-hidden bg-[var(--v2-card)]" :style="{ height: `${height}px` }" data-test="design-code-text">
        <MonacoEditor :model-value="text" language="python" @update:model-value="text = $event" @save="save" />
      </div>
      <div v-if="text !== source && source !== null" class="mt-3 flex items-center gap-2">
        <KButton variant="primary" :disabled="writing" title="Ctrl/Cmd-S" data-test="design-code-save" @click="save">{{ t("studio.frame.save") }}</KButton>
        <KButton variant="ghost" :disabled="writing" @click="text = source">{{ t("studio.frame.discard") }}</KButton>
      </div>
    </template>
    <template v-else-if="place.module">
      <p class="st-mute kt-text-body">{{ t("design.code.shared") }}</p>
      <button type="button" class="st-do kt-text-body mt-3" data-test="design-code-open" @click="goStudio({ view: 'module', kind: row.kind, name: place.module })"><span class="i-carbon-launch" aria-hidden="true" />{{ t("design.code.open") }}</button>
    </template>
    <template v-else>
      <p class="st-mute kt-text-body">{{ from ? t("design.code.package", { name: from }) : t("design.code.builtin") }}</p>
      <button type="button" class="st-do kt-text-body mt-3" data-test="design-code-copy" @click="tell(t('design.code.tell', { name: row.name }))"><span class="i-carbon-copy" aria-hidden="true" />{{ t("design.code.copy") }}</button>
    </template>
  </section>
</template>

<script setup>
import { computed, ref, watch } from "vue"

import { goStudio } from "@/features/studio/app/useStudioRoute"
import KButton from "@/features/studio/common/KButton.vue"
import MonacoEditor from "@/features/studio/common/MonacoEditor.vue"
import PartHead from "@/features/studio/design/part/PartHead.vue"
import { useDesign } from "@/features/studio/design/useDesign"
import { creatureAPI } from "@/features/studio/store/api"
import { useI18n } from "@/platform/i18n/i18n"
import { registerUnsaved } from "@/platform/pageVersion/unsavedWork"

/** The code of a part: written here when it is in the folder of the creature, else where it is from. */
const props = defineProps({ row: { type: Object, required: true } })
const emit = defineEmits(["saved"])

const { t } = useI18n()
const { creature, find, raised, tell } = useDesign()

/** `{file}` in the folder of the creature, `{module}` of the workspace, or neither. */
const place = computed(() => {
  const module = String(props.row.entry?.module || "")
  if (props.row.entry?.type !== "custom" || !module.endsWith(".py")) return {}
  if (module.startsWith("@/")) return { module: module.split("/").at(-1).replace(/\.py$/, "") }
  return { file: module.replace(/^\.\//, "") }
})
const from = computed(() => {
  const source = find(props.row.kind, props.row.name)?.source || ""
  return source === "builtin" ? "" : source.replace(/^package:/, "")
})

/** What the file says, null until it is read. */
const source = ref(null)
const text = ref("")
const error = ref("")
const writing = ref(false)
registerUnsaved("studio-code", () => source.value !== null && text.value !== source.value)

const LINE = 19
const height = computed(() => Math.min(Math.max(text.value.split("\n").length + 2, 8) * LINE, 560))

async function read() {
  if (!place.value.file) return
  try {
    const found = await creatureAPI.readPrompt(creature.name, place.value.file)
    const now = typeof found === "string" ? found : found.content
    // What is being typed stays.
    if (source.value === null || text.value === source.value) text.value = now
    source.value = now
    error.value = ""
  } catch (err) {
    error.value = err?.message || String(err)
  }
}
watch([() => place.value.file, () => raised.state.value?.files], read, { immediate: true })

/** Write `next`; whether that worked. */
async function write(next) {
  writing.value = true
  error.value = ""
  try {
    await creatureAPI.writePrompt(creature.name, place.value.file, next)
    source.value = text.value = next
    await raised.look()
    emit("saved")
    return true
  } catch (err) {
    error.value = err?.message || String(err)
    return false
  } finally {
    writing.value = false
  }
}
const save = () => text.value !== source.value && write(text.value)

defineExpose({ source, write })
</script>
