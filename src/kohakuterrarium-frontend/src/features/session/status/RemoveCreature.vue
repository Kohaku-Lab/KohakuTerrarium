<template>
  <ConfirmCard v-if="request" :key="request.title" :request="request" @cancel="$emit('close')" @done="$emit('close')" />
  <p v-else class="m-0 kt-text-caption text-warm-500" role="status">{{ live.error || t("common.loading") }}</p>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, watch } from "vue"

import ConfirmCard from "@/features/graph/details/ConfirmCard.vue"
import { creatureDeleteRequest } from "@/features/graph/details/deleteRequests"
import { useGraphActions } from "@/features/graph/live/useGraphActions"
import { useGraphLiveStore } from "@/features/graph/store/live"
import { useI18n } from "@/platform/i18n/i18n"

/** The question before a creature is removed, with what becomes of those below it. */
const props = defineProps({ creatureId: { type: String, required: true } })
const emit = defineEmits(["close"])

const { t } = useI18n()
const live = useGraphLiveStore()
const view = {
  isSample: false,
  get model() {
    return live.model
  },
}
const actions = useGraphActions(view)
const creature = computed(() => live.model.creatures.find((c) => c.id === props.creatureId) || null)
const request = computed(() => creature.value && creatureDeleteRequest(view, actions, t, creature.value))
// A creature that is gone, whoever removed it, leaves nothing to ask.
watch(creature, (now, before) => before && !now && emit("close"))

onMounted(() => live.acquire())
onBeforeUnmount(() => live.release())
</script>
