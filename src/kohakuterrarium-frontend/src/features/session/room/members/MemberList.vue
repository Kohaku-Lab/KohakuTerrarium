<template>
  <div class="room-members" :class="{ 'room-members--touch': touch }">
    <h4>
      {{ t("members.title") }}<span>{{ members.length }}</span>
    </h4>
    <p v-if="!members.length" class="px-1.5 py-1 text-warm-500" data-test="room-members-none">{{ t("room.noMembers") }}</p>
    <div v-for="member in members" :key="member.name" class="room-member" :data-test="`member-${member.name}`" @contextmenu="openRowMenu">
      <button type="button" class="room-member__who" :title="t('room.openChat', { name: member.name })" @click="open(member.name)">
        <RoomFace :name="member.name" :state="stateOf(member)" class="room-member__face" />
        <span class="min-w-0 flex-1">
          <span class="flex items-center gap-1 min-w-0"
            ><span class="truncate">{{ member.name }}</span
            ><span v-if="member.privileged" class="i-carbon-security kt-text-caption text-iolite/80 shrink-0" /><GuestMark v-if="member.guest" class="kt-text-caption" />
          </span>
          <small v-if="!openBy(member.name).length"
            ><span :title="member.absence && absentLine(member.absence)" :data-test="member.absence && `member-away-${member.name}`">{{ member.absence ? absentLine(member.absence) : t(`room.mode.${modeOf(member)}`) }}</span
            ><span v-if="member.listens && apartOf(people.known.value, member).mode" :data-test="`member-reads-${member.name}`" class="basis-full">{{ it(`attention.of.${apartOf(people.known.value, member).mode}`) }}</span
            ><SiteChip v-if="member.site" class="min-w-0" :node-id="member.site"
          /></small>
        </span>
      </button>
      <span v-if="people.working.value.has(member.name)" class="room-member__side"><span class="i-carbon-circle-dash animate-spin" /></span>
      <button v-else type="button" class="room-member__side" :title="t('room.options', { name: member.name })" :aria-label="t('room.options', { name: member.name })" data-row-more :data-test="`member-options-${member.name}`" @click="$emit('options', member.name, $event)"><span class="i-carbon-overflow-menu-horizontal" /></button>
      <WaitingLine :marked="isAsking(stateOf(member))" :asks="openBy(member.name)" :name="member.name" class="room-member__asks" :class="{ 'is-held': asksBy(member.name).length }" @pick="open(member.name)" />
      <AttentionRule v-if="people.reading.value === member.name" class="room-member__reads" one :rule="apartOf(people.known.value, member)" :above="{ ...all, ...ruleOf(people.known.value) }" :change="(rule) => people.setReading(rule, member.name)" :touch="touch" />
    </div>
    <button v-if="members.length" type="button" class="room-reads" :aria-expanded="readingAll" data-test="room-reads" @click="people.reading.value = readingAll ? '' : EVERYBODY">
      <span>{{ it("attention.mode") }}</span
      ><span class="room-reads__who flex-1 min-w-0 truncate">{{ it(`attention.mode.${ruleOf(people.known.value).mode || all.mode}`) }}</span
      ><span :class="readingAll ? 'i-carbon-chevron-up' : 'i-carbon-chevron-down'" />
    </button>
    <AttentionRule v-if="readingAll" class="px-1.5" :rule="ruleOf(people.known.value)" :above="all" :change="people.setReading" :touch="touch" />
    <h4 v-if="others.length">
      {{ t("room.canJoin") }}<span>{{ others.length }}</span>
    </h4>
    <div v-for="other in others" :key="other.name" class="room-member room-member--out" :data-test="`outside-${other.name}`">
      <span class="room-member__who"
        ><RoomFace :name="other.name" :state="stateOf(other)" class="room-member__face" /><span class="min-w-0 flex-1"
          ><span class="block truncate">{{ other.name }}</span
          ><small
            ><span v-if="other.absence">{{ absentLine(other.absence) }}</span
            ><SiteChip v-if="other.site" class="min-w-0" :node-id="other.site" /></small></span
        ><GuestMark v-if="other.guest" class="kt-text-caption"
      /></span>
      <span v-if="people.working.value.has(other.name)" class="room-member__side"><span class="i-carbon-circle-dash animate-spin" /></span>
      <button v-else type="button" class="room-member__side room-member__add" :title="t('room.join', { name: other.name })" :aria-label="t('room.join', { name: other.name })" :data-test="`member-add-${other.name}`" @click="people.join(other.name)"><span class="i-carbon-add" /></button>
    </div>
    <button type="button" class="room-member__new" data-test="member-new" @click="ctx.openAdd('creature', { channel })"><span class="i-carbon-add" />{{ t("room.newCreature") }}</button>
  </div>
</template>

<script setup>
import { computed } from "vue"

import { openRowMenu } from "@/design/menu/rowMenu"
import GuestMark from "@/design/marks/GuestMark.vue"
import SiteChip from "@/features/cluster/SiteChip.vue"
import { useMachineTexts } from "@/state/machines/useMachineTexts"
import AttentionRule from "@/features/room/attention/AttentionRule.vue"
import { apartOf, ruleOf, useAttentionOfAll } from "@/features/room/attention/attention"
import RoomFace from "@/features/chat/room/RoomFace.vue"
import { EVERYBODY, modeOf } from "@/features/chat/room/useRoomMembers"
import { tabKeyFor } from "@/state/sessions/members/creatureKeys"
import { useSessionV2 } from "@/features/session/model/sessionContext"
import { creatureState, creatureWork } from "@/state/sessions/members/creatures"
import { useSessionWaits } from "@/features/session/model/useSessionWaits"
import { useV2T } from "@/platform/i18n/sessionTexts"
import { isAsking } from "@/state/waiting/asks"
import WaitingLine from "@/features/waiting/WaitingLine.vue"
import { useI18n } from "@/platform/i18n/i18n"

/**
 * Who is in a channel, who of them reads a message at once, and which creatures of the
 * session can join it with one press. `people` is a `useRoomMembers`. Emits `options` with a member's name
 * and the click.
 */
const props = defineProps({
  channel: { type: String, required: true },
  people: { type: Object, required: true },
  touch: { type: Boolean, default: false },
})
const emit = defineEmits(["options", "opened"])

const ctx = useSessionV2()
const t = useV2T()
const { t: it } = useI18n()
const all = useAttentionOfAll()
const { absentLine } = useMachineTexts()
const members = computed(() => props.people.members.value)
const others = computed(() => props.people.others.value)
const readingAll = computed(() => props.people.reading.value === EVERYBODY)
const { asksBy, openBy, markBy } = useSessionWaits(ctx)
const stateOf = (creature) => markBy(creature.name, creatureState(creature.status, creatureWork(ctx.chat, creature.key)))

function open(name) {
  ctx.chat.openTab(tabKeyFor(name, ctx.chat._rootSourceName))
  emit("opened")
}
</script>

<style scoped>
.room-members {
  padding: 0.375rem 0.5rem 0.75rem;
  font-size: var(--kt-fs-body);
  color: var(--kg-text);
}
.room-members h4 {
  margin: 0.625rem 0.375rem 0.25rem;
  color: var(--kg-muted);
  font-size: var(--kt-fs-caption);
  font-weight: 600;
}
.room-members h4 span {
  margin-inline-start: 0.375rem;
  font-family: var(--font-mono);
  font-weight: 400;
}
.room-member {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  border-radius: 0.5625rem;
}
.room-member:hover {
  background: var(--v2-tab-hover);
}
.room-members button {
  border: 0;
  background: none;
  color: inherit;
  font: inherit;
  text-align: left;
  cursor: pointer;
}
.room-member__who {
  display: flex;
  flex: 1;
  align-items: center;
  gap: 0.625rem;
  min-width: 0;
  min-height: 2.625rem;
  padding: 0.1875rem 0.25rem 0.1875rem 0.375rem;
  line-height: 1.35;
}
.room-member__who small {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.125rem 0.375rem;
  color: var(--kg-muted);
  font-size: var(--kt-fs-caption);
}
.room-members .room-member__asks {
  flex: 0 0 100%;
  margin-top: -0.25rem;
  padding: 0 0.375rem 0.3125rem 2.75rem;
  color: var(--kg-muted);
  font-size: var(--kt-fs-caption);
}
.room-members .room-member__reads {
  flex: 0 0 100%;
  padding: 0 0.375rem 0.375rem 2.75rem;
}
.room-members .room-reads {
  display: flex;
  align-items: center;
  gap: 0.5rem;
  width: 100%;
  min-height: 2rem;
  padding: 0 0.625rem 0 0.375rem;
  border-radius: 0.5625rem;
  color: var(--kg-muted);
  font-size: var(--kt-fs-caption);
}
.room-reads__who {
  color: var(--kg-text-2);
}
.room-members .room-reads:hover {
  background: var(--v2-tab-hover);
}
.room-members--touch .room-reads {
  min-height: 3rem;
  font-size: var(--kt-fs-body);
}
.room-members .room-member__asks.is-held {
  color: var(--kg-ink-amber);
}
.room-member--out .room-member__who {
  opacity: 0.8;
}
.room-members .room-member__side {
  display: flex;
  align-items: center;
  justify-content: center;
  flex: none;
  width: 1.875rem;
  height: 1.875rem;
  margin-inline-end: 0.25rem;
  border-radius: 0.5rem;
  color: var(--kg-muted);
}
.room-members button.room-member__side:hover {
  background: var(--kg-wash-iolite);
  color: var(--kg-ink-iolite);
}
.room-members .room-member__add,
.room-members .room-member__new {
  color: var(--kg-ink-iolite);
}
.room-member__new {
  display: flex;
  align-items: center;
  gap: 0.625rem;
  width: 100%;
  min-height: 2.5rem;
  padding: 0 0.5rem;
  border-radius: 0.5625rem;
}
.room-member__new:hover {
  background: var(--kg-wash-iolite);
}
.room-members--touch {
  font-size: var(--kt-fs-emphasis);
  --room-under: var(--v2-float);
}
.room-members--touch h4,
.room-members--touch .room-member__who small {
  font-size: var(--kt-fs-body);
}
.room-members--touch .room-member__who,
.room-members--touch .room-member__new {
  min-height: 3.375rem;
}
.room-members--touch .room-member__side {
  width: 2.75rem;
  height: 2.75rem;
}
.room-members--touch .room-member__face {
  width: 2.125rem;
  height: 2.125rem;
  font-size: var(--kt-fs-body);
}
</style>
