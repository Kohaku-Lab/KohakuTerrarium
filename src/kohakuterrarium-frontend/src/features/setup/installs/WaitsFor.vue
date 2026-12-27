<template>
  <div v-if="row" class="kt-v2-card !rounded-lg" data-test="new-waits">
    <InstallRow :row="row" :goes-on="false" @stopping="stopped = $event" />
    <p v-if="row.state === 'installing'" class="m-0 px-4 pb-3 kt-text-caption text-warm-500">{{ t("lab.new.waits") }}</p>
  </div>
</template>

<script setup>
import { computed, ref, watch } from "vue"

import InstallRow from "@/features/setup/installs/InstallRow.vue"
import { useInstalls } from "@/state/setup/installs"
import { useI18n } from "@/platform/i18n/i18n"

/** The package `name` that the chosen creature comes with, while KT fetches it; `here` once it can start, `gone` when the user stopped that. */
const props = defineProps({ name: { type: String, required: true } })
const emit = defineEmits(["here", "gone"])

const { t } = useI18n()
const { rows, look } = useInstalls()
const row = computed(() => rows.value.find((one) => one.id === props.name))
const stopped = ref(false)
// It leaves the list as soon as it is installed or stopped.
look().then(() => watch(row, (now) => now || emit(stopped.value ? "gone" : "here"), { immediate: true }))
</script>
