<template>
  <div v-if="options.length > 1" ref="stripEl" class="kt-v2-line shrink-0 border-b" data-test="conversation-strip">
    <div class="flex items-center gap-1.5 px-3 py-2 overflow-x-auto scrollbar-none" :style="narrow ? null : { justifyContent: 'safe center' }" @wheel="wheelAlong">
      <template v-for="(o, i) in options" :key="o.creature?.creature_id || o.key">
        <span v-if="i > 0 && o.kind !== options[i - 1].kind" class="kt-v2-edge mx-1 h-5 border-l shrink-0" />
        <button class="kt-v2-b h-7 px-3 rounded-full border flex items-center gap-1.5 kt-text-body shrink-0 transition-colors" :class="o.key === chat.activeTab ? 'bg-iolite/12 border-iolite/50 text-iolite dark:text-iolite-light font-medium' : 'kt-v2-panel kt-v2-line text-warm-600 dark:text-warm-300 hover:border-iolite/40 hover:text-warm-800 dark:hover:text-warm-100'" :aria-pressed="o.key === chat.activeTab" :title="o.privileged ? `${o.name} · ${t('privileged')}` : o.name" :aria-label="heardAs(o)" :data-test="`switch-${o.key}`" :data-control="o.kind === 'channel' ? `channel.open:${o.name}` : null" @click="chat.openTab(o.key)">
          <span v-if="o.kind === 'channel'" class="text-aquamarine-shadow dark:text-aquamarine-light">#</span>
          <CreatureMark v-else :state="stateOf(o)" />
          <LookFace v-if="o.kind === 'creature'" :id="o.creature.look" :size="18" />
          <InlineName v-if="o.kind === 'creature'" :value="o.name" :disabled="!ctx.canRenameCreature?.(o.creature)" :rename="(name) => ctx.renameCreature(o.creature, name)" />
          <InlineName v-else :value="o.name" :disabled="!ctx.canRenameChannel?.(o.channel)" :rename="(name) => ctx.renameChannel(o.channel, name)" />
          <span v-if="whereabouts(o.creature)" class="kt-text-caption font-normal text-warm-500">{{ whereabouts(o.creature) }}</span>
          <span v-if="o.privileged" class="i-carbon-security text-iolite/80" />
          <GuestMark v-if="o.guest" />
          <span v-if="chat.unreadCounts[o.key] && o.key !== chat.activeTab" class="px-1.5 rounded-full bg-amber-shadow text-white kt-text-micro leading-4 font-bold">{{ rooms.newMark(ctx.sessionId.value, o.kind === "channel" ? o.name : "", chat.unreadCounts[o.key]) }}</span>
        </button>
      </template>
    </div>
  </div>
</template>

<script setup>
import { computed, ref, watch } from "vue"

import { rowWords } from "@/design/stateWords"
import CreatureMark from "@/design/marks/CreatureMark.vue"
import LookFace from "@/features/looks/figure/LookFace.vue"
import GuestMark from "@/design/marks/GuestMark.vue"
import InlineName from "@/design/InlineName.vue"
import { wheelAlong } from "@/design/dom/wheelAlong"
import { useSessionV2 } from "@/features/session/model/sessionContext"
import { conversationOptions, creatureState, creatureWork, whereabouts } from "@/state/sessions/members/creatures"
import { useSessionWaits } from "@/features/session/model/useSessionWaits"
import { useV2T } from "@/platform/i18n/sessionTexts"
import { useI18n } from "@/platform/i18n/i18n"
import { useRoomsStore } from "@/state/rooms/rooms"

/**
 * One-click conversation switching above the transcript: creatures
 * (privileged first) then designed channels, each a chip with busy, waiting
 * and unread marks. Hidden when the session has a single conversation.
 */
defineProps({ narrow: { type: Boolean, default: false } })

const ctx = useSessionV2()
const chat = ctx.chat
const rooms = useRoomsStore()
const t = useV2T()
const { markBy } = useSessionWaits(ctx)
const options = computed(() => conversationOptions(ctx.instance.value, chat._rootSourceName))
const { t: it } = useI18n()
const stateOf = (o) => markBy(o.name, creatureState(o.status, creatureWork(chat, o.key)))
const heardAs = (o) => rowWords({ name: o.name, kind: o.kind, privileged: o.privileged, beside: whereabouts(o.creature) }, { state: o.kind === "creature" && stateOf(o), unread: o.key !== chat.activeTab && chat.unreadCounts[o.key], t: it })

const stripEl = ref(null)
const showChosen = () => stripEl.value?.querySelector("[aria-pressed=true]")?.scrollIntoView?.({ block: "nearest", inline: "nearest" })
watch([() => chat.activeTab, () => options.value.length, stripEl], showChosen, { flush: "post" })
</script>
