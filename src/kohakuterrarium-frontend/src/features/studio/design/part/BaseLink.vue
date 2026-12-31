<template>
  <button type="button" class="st-do kt-text-body mt-3.5" data-test="design-part-base" @click="go"><span class="i-carbon-arrow-up-right" aria-hidden="true" />{{ t("part.gone.open", { name: label }) }}</button>
</template>

<script setup>
import { useDesign } from "@/features/studio/design/useDesign"
import { leavePart } from "@/features/studio/raise/openPart"
import { useI18n } from "@/platform/i18n/i18n"
import { openCreatureInStudio } from "@/state/tabs/studioDoor"

/** To the same part in the creature that this one inherits it from. */
const props = defineProps({
  /** `{workspace, name}` of that creature. */
  place: { type: Object, required: true },
  /** What the page calls it. */
  label: { type: String, required: true },
  /** The part, as `partId` names it. */
  part: { type: String, required: true },
})

const { t } = useI18n()
const { creature, raised } = useDesign()

async function go() {
  if (creature.dirty && !raised.differs?.value) await raised.save()
  leavePart(props.place.name, props.part)
  await openCreatureInStudio(props.place)
}
</script>
