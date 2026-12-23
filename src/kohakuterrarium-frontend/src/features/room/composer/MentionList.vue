<template>
  <div class="room-names kt-v2-float kt-v2-edge" role="listbox" :aria-label="t('room.pickName')" data-test="room-names" @mousedown.prevent>
    <p v-if="!names.length" class="px-2.5 py-1 text-[13px] text-warm-500">{{ t("room.noMembers") }}</p>
    <button v-for="(member, i) in names" :key="member.name" :ref="(el) => (rows[i] = el)" type="button" role="option" class="room-names__row" :class="{ 'is-on': i === selected }" :aria-selected="i === selected" :data-test="`room-name-${member.name}`" @mousemove="$emit('select', i)" @click="$emit('choose', member.name)">
      <RoomFace :name="member.name" class="!w-6 !h-6" /><span class="flex-1 min-w-0 truncate">{{ member.name }}</span
      ><span class="shrink-0 text-xs text-warm-500">{{ t(`room.mode.${modeOf(member)}`) }}</span>
    </button>
  </div>
</template>

<script setup>
import { nextTick, watch } from "vue"

import RoomFace from "@/features/room/message/RoomFace.vue"
import { modeOf } from "@/features/room/model/useRoomMembers"
import { useV2T } from "@/features/session/model/v2Strings"

/** The members to pick a name from after an `@`. It never takes the focus from the text field. */
const props = defineProps({ names: { type: Array, required: true }, selected: { type: Number, default: 0 } })
defineEmits(["choose", "select"])

const t = useV2T()
const rows = []
watch(
  () => props.selected,
  (i) => nextTick(() => rows[i]?.scrollIntoView?.({ block: "nearest" })),
)
</script>

<style scoped>
.room-names {
  position: absolute;
  z-index: 40;
  inset-inline: 0;
  bottom: calc(100% + 0.25rem);
  max-height: min(16.5rem, 45vh);
  overflow-y: auto;
  padding: 0.3125rem;
  border-width: 1px;
  border-radius: 0.75rem;
  box-shadow: 0 8px 24px rgb(0 0 0 / 0.16);
}
.room-names__row {
  display: flex;
  align-items: center;
  gap: 0.625rem;
  width: 100%;
  min-height: 2.25rem;
  padding: 0 0.625rem;
  border: 0;
  border-radius: 0.5rem;
  background: none;
  color: var(--kg-text);
  font: inherit;
  font-size: var(--kt-fs-body);
  text-align: start;
  cursor: pointer;
}
.room-names__row.is-on {
  background: var(--kg-wash-iolite);
}
</style>
