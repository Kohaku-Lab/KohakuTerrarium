<template>
  <div>
    <LifeStage :label="row.name" :ins-title="t('design.subagent.gets')" :outs-title="t('design.subagent.gives')" :of="row.about">
      <template #ins>
        <li><StagePort still icon="i-carbon-chat" :name="t('design.subagent.task')" :about="t('design.subagent.taskAbout')" /></li>
      </template>
      <PartTile icon="i-carbon-bee-bat" :name="row.name" :about="row.about" />
      <template #outs>
        <li><StagePort still icon="i-carbon-checkmark-outline" :name="t('design.subagent.result')" :about="t('design.subagent.resultAbout')" /></li>
      </template>
    </LifeStage>
    <div class="st-body">
      <div class="st-pair">
        <section class="st-part">
          <PartHead icon="i-carbon-user-avatar" :title="t('raise.part.who')" />
          <PlaceText :model-value="description" readonly :label="t('raise.part.who')" />
        </section>
        <section class="st-part" data-test="design-subagent-tools">
          <PartHead icon="i-carbon-tools" :title="t('design.subagent.tools')" />
          <p v-if="!tools.length" class="st-mute kt-text-body">{{ t(row.own ? "design.subagent.inCode" : "design.subagent.noTools") }}</p>
          <ul v-else class="flex flex-wrap gap-x-4 gap-y-1.5">
            <li v-for="name in tools" :key="name" class="kt-text-code font-mono">{{ name }}</li>
          </ul>
        </section>
      </div>
      <section class="st-part" data-test="design-subagent-mind">
        <PartHead icon="i-carbon-chip" :title="t('design.subagent.mind')" />
        <ModelField v-if="row.entry" class="max-w-md" :config="{ model: row.entry.model || '' }" :standard="t('design.subagent.sameMind')" @patch="patchModel" />
        <p v-else class="st-mute kt-text-body">{{ t("design.shelf.inherited") }}</p>
      </section>
      <PartCode :row="row"
        ><template #changed><slot name="changed" /></template
      ></PartCode>
      <slot name="users" />
    </div>
  </div>
</template>

<script setup>
import { computed } from "vue"

import ModelField from "@/features/studio/creature/main/ModelField.vue"
import PartCode from "@/features/studio/design/part/code/PartCode.vue"
import PartHead from "@/features/studio/design/part/PartHead.vue"
import LifeStage from "@/features/studio/design/stage/LifeStage.vue"
import PartTile from "@/features/studio/design/stage/PartTile.vue"
import StagePort from "@/features/studio/design/stage/StagePort.vue"
import PlaceText from "@/features/studio/design/text/PlaceText.vue"
import { useDesign } from "@/features/studio/design/useDesign"
import { useI18n } from "@/platform/i18n/i18n"

/** A sub-agent: what it is asked and brings back, what it is for, its tools and its model. */
const props = defineProps({ row: { type: Object, required: true } })

const { t } = useI18n()
const { creature, find } = useDesign()

const known = computed(() => find("subagents", props.row.name))
const description = computed(() => props.row.entry?.description || known.value?.description || props.row.about || t("design.subagent.inCode"))
const tools = computed(() => props.row.entry?.tools || known.value?.tools || [])

/** The picker writes the model of a creature; a sub-agent has only its name. */
function patchModel(path, value) {
  if (path === "controller.llm") creature.patchEntry("subagent", props.row.name, "model", value)
}
</script>
