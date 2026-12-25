<template>
  <div class="flex flex-col items-center gap-2 text-center select-none max-w-full">
    <LookButton :look="creature?.look" :size="40" :changes="ctx.canChangeLook(creature)" @change="ctx.changeLook(creature)"><BrandMark class="w-10 h-10 rounded-full opacity-90" /></LookButton>
    <h2 class="kt-text-h2 font-semibold text-warm-800 dark:text-warm-100">{{ title }}</h2>
    <WorkFolder :tab-key="tabKey" />
    <WakesNext v-if="wakesAt" :at="wakesAt" />
    <p v-if="!isCompact" class="kt-text-caption text-warm-500">{{ t("hero.hint") }}</p>
  </div>
</template>

<script setup>
import { computed, ref, watch } from "vue"

import LookButton from "@/features/looks/choose/LookButton.vue"
import { creatureNameFor } from "@/features/session/model/creatureKeys"
import { useSessionV2 } from "@/features/session/model/sessionContext"
import { creatureOfTab } from "@/features/session/model/creatures"
import { useV2T } from "@/features/session/model/v2Strings"
import WorkFolder from "@/features/session/chat/WorkFolder.vue"
import WakesNext from "@/features/shell/newSession/WakesNext.vue"
import BrandMark from "@/features/shell/macro/BrandMark.vue"
import { terrariumAPI } from "@/platform/api/api"
import { useDensity } from "@/platform/device/useDensity"

/** The greeting above the centered composer of an empty conversation, with the face and the name of the creature and its folder; the keyboard hint is left out on phones. */
const props = defineProps({
  tabKey: { type: String, default: null },
})

const ctx = useSessionV2()
const t = useV2T()
const { isCompact } = useDensity()
const creature = computed(() => creatureOfTab(ctx.instance.value, props.tabKey || "", ctx.chat._rootSourceName))
const title = computed(() => t("hero.title", { name: creatureNameFor(props.tabKey || "", ctx.chat._rootSourceName) || t("hero.anyone") }))

/** When it wakes by itself, in seconds since 1970. */
const wakesAt = ref(0)
watch(
  () => creature.value?.creature_id,
  async (id) => {
    wakesAt.value = 0
    if (!id || creature.value.guest) return
    const triggers = await terrariumAPI.listTriggers(ctx.sessionId.value, creature.value.name).catch(() => [])
    if (creature.value?.creature_id !== id || !Array.isArray(triggers)) return
    wakesAt.value = Math.min(...triggers.map((one) => one.next_at).filter(Boolean), Infinity)
    if (wakesAt.value === Infinity) wakesAt.value = 0
  },
  { immediate: true },
)
</script>
