<template>
  <button v-if="may" type="button" class="st-do kt-text-body mt-3.5" data-test="design-part-remove" @click="$emit('remove')"><span class="i-carbon-subtract" aria-hidden="true" />{{ t("design.users.remove", { name: title }) }}</button>
  <p v-else-if="inherited" class="st-mute kt-text-caption mt-3">{{ t("design.shelf.inherited") }}</p>
</template>

<script setup>
import { useDesign } from "@/features/studio/design/useDesign"
import { useI18n } from "@/platform/i18n/i18n"

/** The button that takes a part from the creature, or why there is none. */
defineProps({
  may: { type: Boolean, default: false },
  /** Whether what stays comes from the creature that this one is built on. */
  inherited: { type: Boolean, default: true },
})
defineEmits(["remove"])

const { t } = useI18n()
const { title } = useDesign()
</script>
