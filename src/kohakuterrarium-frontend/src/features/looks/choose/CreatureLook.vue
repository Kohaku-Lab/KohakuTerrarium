<template>
  <LookDialog :look="lookAsked.look" :name="lookAsked.name" :fault="fault" @pick="give" @close="lookAsked = null" />
</template>

<script setup>
import { ref } from "vue"

import { useGemsStore } from "@/features/gems/store/gems"
import { lookAsked } from "@/features/looks/choose/asked"
import LookDialog from "@/features/looks/choose/LookDialog.vue"
import { looksAPI } from "@/features/looks/own/api"
import { useInstancesStore } from "@/features/shell/store/instances"
import { apiErrorDetail } from "@/platform/api/apiErrors"

/** Gives the creature of `lookAsked` the look the user picks, at once and for good. */
const fault = ref("")

async function give(look) {
  const { sessionId, id } = lookAsked.value
  fault.value = ""
  try {
    await looksAPI.give(sessionId, id, look)
  } catch (error) {
    fault.value = apiErrorDetail(error)
    return
  }
  if (lookAsked.value?.id === id) lookAsked.value = null
  void useInstancesStore().fetchOne(sessionId)
  // It may be the creature of a Gems.
  if (useGemsStore().gems.length) void useGemsStore().load()
}
</script>
