<template>
  <section v-if="part && !inConfig" class="st-part" data-test="design-code">
    <PartHead icon="i-carbon-code" :title="t('design.code.title')">
      <slot name="changed"
        ><span v-if="part.module" class="ml-auto st-mute kt-text-caption">{{ t("design.code.direct") }}</span></slot
      >
    </PartHead>
    <template v-if="part.module">
      <p v-if="shared" class="st-mute kt-text-caption mb-2">{{ t("design.code.shared") }}</p>
      <div class="kt-v2-line border rounded-xl overflow-hidden bg-[var(--v2-card)]" :style="{ height: `${height}px` }" data-test="design-code-text">
        <MonacoEditor :model-value="text" language="python" @update:model-value="at.type" @save="at.saveCode" />
      </div>
      <div v-if="at.typed.value !== null" class="mt-3 flex items-center gap-2">
        <KButton variant="primary" :disabled="at.busy.value" title="Ctrl/Cmd-S" data-test="design-code-save" @click="at.saveCode">{{ t("studio.frame.save") }}</KButton>
        <KButton variant="ghost" :disabled="at.busy.value" @click="at.type(at.source.value)">{{ t("studio.frame.discard") }}</KButton>
      </div>
    </template>
    <template v-else>
      <p class="st-mute kt-text-body">{{ from }}</p>
      <button v-if="mayCopy" type="button" class="st-do kt-text-body mt-3" data-test="design-code-copy" @click="tell(t('design.code.tell', { name: row.name }))"><span class="i-carbon-copy" aria-hidden="true" />{{ t("design.code.copy") }}</button>
    </template>
  </section>
</template>

<script setup>
import { computed } from "vue"

import KButton from "@/features/studio/common/KButton.vue"
import MonacoEditor from "@/features/studio/common/MonacoEditor.vue"
import PartHead from "@/features/studio/design/part/PartHead.vue"
import { useDesign } from "@/features/studio/design/useDesign"
import { useI18n } from "@/platform/i18n/i18n"

/** The code of a part: written here when it is of this project, else where it is from. */
const props = defineProps({
  row: { type: Object, required: true },
  /** Of `usePart`. */
  at: { type: Object, required: true },
})

const { t } = useI18n()
const { tell } = useDesign()

const part = computed(() => props.at.part.value)
const text = computed(() => props.at.typed.value ?? props.at.source.value)
/** It lies in the folder of the project and not in that of the creature. */
const shared = computed(() => part.value.origin.kind === "workspace")
/** All of it is said in the config of the creature. */
const inConfig = computed(() => !part.value.module && part.value.origin.kind === "creature")

const FROM = { package: "design.code.package", plugin: "part.from.plugin", mcp: "part.from.mcp" }
const from = computed(() => t(FROM[part.value.origin.kind] || "design.code.builtin", { name: part.value.origin.name }))
const mayCopy = computed(() => ["builtin", "package"].includes(part.value.origin.kind))

const LINE = 19
const height = computed(() => Math.min(Math.max(text.value.split("\n").length + 2, 8) * LINE, 560))
</script>
