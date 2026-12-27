<template>
  <div v-if="row" class="kt-v2-card !rounded-lg" data-test="new-waits"><InstallRow :row="row" :goes-on="false" /></div>
</template>

<script setup>
import { computed, watch } from "vue"

import InstallRow from "@/features/setup/installs/InstallRow.vue"
import { useInstalls } from "@/state/setup/installs"

/** The package `name` that the chosen creature comes with, while KT fetches it; `here` once it can start. */
const props = defineProps({ name: { type: String, required: true } })
const emit = defineEmits(["here"])

const { rows, look } = useInstalls()
const row = computed(() => rows.value.find((one) => one.id === props.name))
// It leaves the list as soon as it is installed.
look().then(() => watch(row, (now) => now || emit("here"), { immediate: true }))
</script>
