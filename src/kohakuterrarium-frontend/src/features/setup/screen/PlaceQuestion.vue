<template>
  <ChoiceList :question="question" test-id="setup-place" @pick="$emit('pick', $event)" />
</template>

<script setup>
import { computed } from "vue"

import ChoiceList from "@/features/setup/screen/ChoiceList.vue"
import { useI18n } from "@/platform/i18n/i18n"

/** The first question in the app of a phone: `computer` or `phone`. */
defineEmits(["pick"])

const { t } = useI18n()
const text = (key) => ({ text: t(key) })
const option = (id) => ({ id, title: text(`appPlace.${id}`), detail: text(`appPlace.${id}.detail`) })
const question = computed(() => ({ title: text("appPlace.ask"), detail: text("appPlace.ask.detail"), options: [option("computer"), option("phone")] }))
</script>
