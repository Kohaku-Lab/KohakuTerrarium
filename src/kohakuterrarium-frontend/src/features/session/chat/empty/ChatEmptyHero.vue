<template>
  <div class="flex flex-col items-center gap-2 text-center select-none max-w-full">
    <LookButton :look="creature?.look" :size="40" :changes="ctx.canChangeLook(creature)" @change="ctx.changeLook(creature)"><BrandMark class="w-10 h-10 rounded-full opacity-90" /></LookButton>
    <h2 class="kt-text-h2 font-semibold text-warm-800 dark:text-warm-100">{{ title }}</h2>
    <WorkFolder :tab-key="tabKey" />
    <WakesNext v-if="wakesAt" :at="wakesAt" />
    <p v-if="!isCompact" class="kt-text-caption text-warm-500">{{ t(hint, { key: MOD_KEY }) }}</p>
  </div>
</template>

<script setup>
import { computed, ref, watch } from "vue"

import LookButton from "@/features/looks/choose/LookButton.vue"
import { creatureNameFor } from "@/state/sessions/members/creatureKeys"
import { useSessionV2 } from "@/features/session/model/sessionContext"
import { creatureOfTab } from "@/state/sessions/members/creatures"
import { useV2T } from "@/platform/i18n/sessionTexts"
import WorkFolder from "@/features/session/chat/empty/WorkFolder.vue"
import WakesNext from "@/features/newSession/WakesNext.vue"
import BrandMark from "@/design/marks/BrandMark.vue"
import { terrariumAPI } from "@/platform/api/api"
import { useDensity } from "@/platform/device/useDensity"
import { MOD_KEY } from "@/platform/keyboard/keyNames"
import { isForFingers } from "@/platform/keyboard/send/realKeyboard"
import { useSendKey } from "@/platform/keyboard/send/useSendKey"
import { triggersKind } from "@/platform/ws/serverChanges/poller"
import { useServerChanged } from "@/platform/ws/serverChanges/useServerChanged"

/** The greeting above the centered composer of an empty conversation, with the face and the name of the creature and its folder; the keyboard hint is left out on phones. */
const props = defineProps({
  tabKey: { type: String, default: null },
})

const ctx = useSessionV2()
const t = useV2T()
const { isCompact } = useDensity()
const { choice } = useSendKey()
const hint = computed(() => (choice.value === "line" ? "hero.hintLine" : choice.value === "auto" && isForFingers() ? "hero.hintTouch" : "hero.hint"))
const creature = computed(() => creatureOfTab(ctx.instance.value, props.tabKey || "", ctx.chat._rootSourceName))
const title = computed(() => t("hero.title", { name: creatureNameFor(props.tabKey || "", ctx.chat._rootSourceName) || t("hero.anyone") }))

/** When it wakes by itself, in seconds since 1970. */
const wakesAt = ref(0)
const wakes = computed(() => (creature.value?.guest ? "" : creature.value?.name || ""))
async function lookWhenItWakes() {
  const id = creature.value?.creature_id
  if (!wakes.value) return
  const triggers = await terrariumAPI.listTriggers(ctx.sessionId.value, wakes.value).catch(() => [])
  if (creature.value?.creature_id !== id || !Array.isArray(triggers)) return
  const next = Math.min(...triggers.map((one) => one.next_at).filter(Boolean), Infinity)
  wakesAt.value = next === Infinity ? 0 : next
}
watch(
  () => creature.value?.creature_id,
  () => {
    wakesAt.value = 0
    lookWhenItWakes()
  },
  { immediate: true },
)
useServerChanged(() => [triggersKind(ctx.sessionId.value, wakes.value)], lookWhenItWakes)
</script>
