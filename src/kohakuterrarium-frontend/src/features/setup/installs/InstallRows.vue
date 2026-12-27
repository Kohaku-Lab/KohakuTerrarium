<template>
  <section v-if="rows.length" ref="list" class="flex flex-col gap-2" data-test="installs">
    <h3 class="kt-text-micro m-0 text-warm-500">{{ t("setup.installs") }}</h3>
    <div class="kt-v2-card divide-y divide-[var(--v2-line)] overflow-hidden">
      <InstallRow v-for="row in rows" :key="row.id" :row="row" @connect="$emit('connect', $event)" />
    </div>
  </section>
</template>

<script setup>
import { ref, watch } from "vue"

import InstallRow from "@/features/setup/installs/InstallRow.vue"
import { useInstalls } from "@/state/setup/installs"
import { useI18n } from "@/platform/i18n/i18n"

/** What was asked for and is not connected yet; `connect` names the program that is ready for it. */
defineEmits(["connect"])

const { t } = useI18n()
const { rows } = useInstalls()
const list = ref(null)

// What was asked for further down moves up here.
watch(
  () => rows.value.length,
  (now, before) => now > before && list.value?.scrollIntoView({ block: "center" }),
  { flush: "post" },
)
</script>
