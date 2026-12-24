<template>
  <div class="max-w-[30rem] flex flex-col items-center gap-1.5 text-center" data-test="room-empty">
    <h2 class="max-w-full [overflow-wrap:anywhere] kt-text-h2 font-semibold text-warm-800 dark:text-warm-100"><span class="text-aquamarine-shadow dark:text-aquamarine-light">#</span> {{ room.channel.value }}</h2>
    <p v-if="room.about.value" class="kt-text-body text-warm-600 dark:text-warm-400">{{ room.about.value }}</p>
    <p v-if="members.length" class="kt-text-body text-warm-500">{{ t("room.ready", { names: members.map((m) => m.name).join(t("room.and")) }) }}</p>
    <template v-else>
      <p class="kt-text-body text-warm-500">{{ t("room.nobody") }}</p>
      <div class="kt-tap mt-3 flex flex-wrap justify-center gap-2">
        <button v-for="creature in room.others.value" :key="creature.name" type="button" :class="CHIP" :disabled="room.working.value.has(creature.name)" :title="t('room.join', { name: creature.name })" :data-test="`room-join-${creature.name}`" @click="room.join(creature.name)"><CreatureMark :state="creatureState(creature.status, isCreatureBusy(ctx.chat, creature.key))" />{{ creature.name }}</button>
        <button type="button" :class="CHIP" data-test="room-join-new" @click="ctx.openAdd('creature', { channel: room.channel.value })"><span class="i-carbon-add text-iolite dark:text-iolite-light" />{{ t("room.newCreature") }}</button>
      </div>
    </template>
  </div>
</template>

<script setup>
import { computed } from "vue"

import CreatureMark from "@/design/CreatureMark.vue"
import { useRoom } from "@/features/room/model/room"
import { useSessionV2 } from "@/features/session/model/sessionContext"
import { creatureState, isCreatureBusy } from "@/features/session/model/sessionModel"
import { useV2T } from "@/features/session/model/v2Strings"

/** A channel nobody wrote in yet: what it is for and who is there, or the creatures that can join. */
const CHIP = "kt-v2-edge kt-v2-float min-h-9 px-3.5 rounded-full border inline-flex items-center gap-2 kt-text-body text-warm-800 dark:text-warm-100 hover:border-iolite/60 disabled:opacity-50"

const ctx = useSessionV2()
const t = useV2T()
const room = useRoom()
const members = computed(() => room.members.value)
</script>
