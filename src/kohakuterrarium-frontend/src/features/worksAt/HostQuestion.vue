<template>
  <PlaceCheck :told="told" :error="error" :busy="busy" @know="answer" />
</template>

<script setup>
import { onMounted } from "vue"

import PlaceCheck from "@/features/worksAt/PlaceCheck.vue"
import { usePlaceCheck } from "@/features/worksAt/usePlaceCheck"
import { useI18n } from "@/platform/i18n/i18n"

/** Asks whether a server that this computer has not met is the right one; `known` once it is reached. */
const props = defineProps({
  place: { type: String, required: true },
  node: { type: String, default: "_host" },
})
const emit = defineEmits(["known"])

const { t } = useI18n()
const { told, error, busy, check, know } = usePlaceCheck({ node: () => props.node, t })

async function answer(key) {
  await know(key)
  if (told.value?.ok) emit("known")
}

onMounted(async () => {
  if (await check(props.place)) emit("known")
})
</script>
