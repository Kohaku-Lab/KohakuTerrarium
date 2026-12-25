<template>
  <section class="flex flex-col gap-2" data-test="connect-lessons">
    <h3 class="m-0 kt-text-body font-medium text-warm-800 dark:text-warm-100">{{ t("connect.ask") }}</h3>
    <PickList :rows="rows" @pick="$emit('pick', $event)" />
  </section>
</template>

<script setup>
import { computed } from "vue"

import { LESSON_IDS } from "@/features/setup/lessons/connectLessons"
import PickList from "@/features/setup/screen/PickList.vue"
import { useI18n } from "@/platform/i18n/i18n"

/** What the user may have already; each leads through its own way to a model. */
defineEmits(["pick"])

const { t } = useI18n()
const rows = computed(() => LESSON_IDS.map((id) => ({ id, name: t(`connect.have.${id}`) })))
</script>
