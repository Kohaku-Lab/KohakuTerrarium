<template>
  <span class="kt-v2-card kt-v2-edge shrink-0 border flex flex-wrap content-center justify-center" :class="small ? 'w-[30px] h-[30px] !rounded-lg gap-[3px] p-1' : 'w-10 h-10 !rounded-[9px] gap-1 p-1.5'" role="img" :aria-label="t('sessions.agentCount', { count: creatures.length })">
    <template v-for="c in creatures.slice(0, MAX)" :key="c.id || c.name">
      <span v-if="waiting.includes(c.name)" :class="[ASKS_SIGN, small ? 'w-[9px] h-[9px] -m-[2px]' : 'w-3 h-3 -m-[3px]']" data-test="jar-asks" />
      <span v-else class="rounded-full" :class="[small ? 'w-[5px] h-[5px]' : 'w-1.5 h-1.5', statusStyle(c.status).dot, c.status === 'idle' ? '!border-[1.5px]' : '']" />
    </template>
  </span>
</template>

<script setup>
import { ASKS_SIGN } from "@/design/signs"
import { statusStyle } from "@/state/sessions/members/creatureStatus"
import { useI18n } from "@/platform/i18n/i18n"

/** A session in its glass: one dot per creature in the colour of its status, a question mark for one that waits for the user. Read aloud it says how many they are. */
const MAX = 9
defineProps({
  creatures: { type: Array, required: true },
  waiting: { type: Array, default: () => [] },
  small: { type: Boolean, default: false },
})
const { t } = useI18n()
</script>
