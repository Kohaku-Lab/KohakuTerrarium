<template>
  <div>
    <section class="st-stage" :aria-label="row.name">
      <div class="st-course st-in">
        <div class="st-it"><PartTile icon="i-carbon-idea" :name="row.name" :about="firstSaid(row.skill.description)" :write="begin" /></div>
      </div>
    </section>
    <div class="st-body">
      <div class="st-pair">
        <section class="st-part" data-test="design-skill-text">
          <PartHead icon="i-carbon-notebook" :title="t('design.skill.text')"><slot name="changed" /></PartHead>
          <PlaceText :model-value="row.skill.body" :before="before" :its="its" :readonly="!row.own" :label="t('design.skill.text')" :placeholder="t('design.skill.empty')" @update:model-value="write({ body: $event })" />
        </section>
        <section ref="field" class="st-part" data-test="design-skill-when">
          <PartHead icon="i-carbon-time" :title="t('design.skill.when')" />
          <PlaceText :model-value="row.skill.description" :readonly="!row.own" :label="t('design.skill.when')" :placeholder="t('part.unsaid')" @update:model-value="write({ description: $event })" />
        </section>
      </div>
      <button v-if="!row.own" type="button" class="st-do kt-text-body mt-6" data-test="design-skill-copy" @click="copy"><span class="i-carbon-copy" aria-hidden="true" />{{ t("design.code.copy") }}</button>
      <slot name="users" />
    </div>
  </div>
</template>

<script setup>
import { computed } from "vue"

import { firstSaid } from "@/features/studio/common/firstSaid"
import { readSkill, writeSkill } from "@/features/studio/design/creature/skillText"
import { skillFile } from "@/features/studio/design/kinds"
import PartHead from "@/features/studio/design/part/PartHead.vue"
import { useSaying } from "@/features/studio/design/part/written/useSaying"
import PartTile from "@/features/studio/design/stage/PartTile.vue"
import PlaceText from "@/features/studio/design/text/PlaceText.vue"
import { useDesign } from "@/features/studio/design/useDesign"
import { useI18n } from "@/platform/i18n/i18n"

/** A skill: its text, and when the creature reads it. One of the creature's own is written here. */
const props = defineProps({
  row: { type: Object, required: true },
  /** Of `usePart`; its text is written with the creature. */
  at: { type: Object, default: undefined },
})

const { t } = useI18n()
const { creature, units } = useDesign()
const { field, write: begin } = useSaying({ name: props.row.name, mayWrite: () => props.row.own })

const file = computed(() => skillFile(props.row.name))
/** Its text before the keeper changed it; null when it did not, "" when it is new. */
const before = computed(() => {
  if (!props.row.own || !units.changed.value.has(`skills:${props.row.name}`)) return null
  return readSkill(units.before.value?.prompts?.[file.value] || "").body
})

const its = computed(() => (units.its.value ? readSkill(units.its.value.prompts?.[file.value] || "").body : null))

function write(changes) {
  creature.setPromptFile(file.value, writeSkill(creature.prompts[file.value], { name: props.row.name, ...changes }))
}

/** Its own one of the same name comes before that of the package. */
function copy() {
  const { name, description, body } = props.row.skill
  creature.setPromptFile(file.value, writeSkill("", { name, description, body }))
}
</script>
