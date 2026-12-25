<template>
  <aside class="kt-v2-panel kt-v2-edge h-full shrink-0 flex flex-col" :class="inside ? '' : 'border-l'" :style="inside ? null : { width: `${width}px`, maxWidth: 'max(15rem, 45%)' }" :data-region="inside ? null : ''" :aria-label="t('members.title')" data-test="channel-members">
    <p v-if="inside && people.about.value" class="shrink-0 px-3.5 pt-2.5 kt-text-caption leading-normal text-warm-500 [overflow-wrap:anywhere]">{{ people.about.value }}</p>
    <header v-if="!inside" class="kt-v2-line shrink-0 flex items-start gap-2 pl-3.5 pr-2 py-2.5 border-b">
      <div class="flex-1 min-w-0">
        <h3 class="truncate kt-text-body font-semibold text-warm-800 dark:text-warm-100"><span class="text-aquamarine-shadow dark:text-aquamarine-light">#</span> {{ channel }}</h3>
        <p v-if="people.about.value" class="kt-text-caption leading-normal text-warm-500 [overflow-wrap:anywhere]">{{ people.about.value }}</p>
      </div>
      <button class="i-carbon-close mt-0.5 text-warm-400 hover:text-warm-700 dark:hover:text-warm-200" :title="t('members.hide')" :aria-label="t('members.hide')" data-test="channel-members-hide" @click="$emit('hide')" />
    </header>
    <RoomFinder class="flex-1 min-h-0 overflow-y-auto" :session="ctx.sessionId.value" :channel="channel" @go="goTo">
      <MemberList :channel="channel" :people="people" @options="(name, event) => (menu = { name, anchor: buttonMenuAnchor(event) })" />
    </RoomFinder>
    <div v-if="menu" ref="backdropEl" class="fixed inset-0 z-[60]" @click.stop="close" @contextmenu.prevent.stop="close">
      <div ref="menuEl" class="kt-v2-float kt-v2-edge absolute min-w-48 max-w-72 p-1 rounded-xl border shadow-lg kt-text-body" :aria-label="menu.name" role="menu" data-test="member-menu" @click.stop @contextmenu.prevent.stop>
        <template v-for="action in actions" :key="action.id">
          <div v-if="action.line" class="kt-v2-line border-t my-1" />
          <button type="button" role="menuitem" class="w-full min-h-8 flex items-center gap-2.5 px-2.5 rounded-lg border-0 bg-transparent text-left hover:bg-warm-200/60 dark:hover:bg-warm-800" :class="action.danger ? 'text-coral-shadow dark:text-coral-light' : 'text-warm-800 dark:text-warm-100'" :data-test="`member-act-${action.id}`" @click="run(action)">
            <span class="flex-1 truncate">{{ action.label }}</span
            ><span v-if="action.on" class="i-carbon-checkmark text-iolite dark:text-iolite-light" />
          </button>
        </template>
      </div>
    </div>
    <div v-if="!inside" class="kt-v2-grip -left-[5px]" :class="{ 'is-dragging': dragging }" :aria-label="it('grip.width', { name: t('members.title') })" :aria-description="it('grip.hint')" data-test="channel-members-grip" v-bind="grip" />
  </aside>
</template>

<script setup>
import { computed, ref, watch } from "vue"

import { buttonMenuAnchor, useFloatingMenu } from "@/design/menu/useFloatingMenu"
import { useResizableWidth } from "@/design/split/useResizableWidth"
import RoomFinder from "@/features/session/room/find/RoomFinder.vue"
import MemberList from "@/features/session/room/members/MemberList.vue"
import { memberActions } from "@/features/session/room/members/memberActions"
import { useRoomMembers } from "@/features/chat/room/useRoomMembers"
import { tabKeyFor } from "@/state/sessions/members/creatureKeys"
import { useSessionV2 } from "@/features/session/model/sessionContext"
import { useV2T } from "@/platform/i18n/sessionTexts"
import { useI18n } from "@/platform/i18n/i18n"

/** The panel beside a channel: what it is for, what was decided, a field to find messages, who is in it and who can join. As wide as its left edge is dragged; a double click there resets it. */
const props = defineProps({
  channel: { type: String, required: true },
  // In the place of a pinned window, which has a head of its own.
  inside: { type: Boolean, default: false },
})
defineEmits(["hide"])

const ctx = useSessionV2()
const t = useV2T()
const { t: it } = useI18n()
const people = useRoomMembers(ctx, () => props.channel)
const { width, dragging, grip } = useResizableWidth({ key: "kt.v2.members.width", min: 180, max: 560, initial: 240, edge: "left" })

const menu = ref(null)
const backdropEl = ref(null)
const menuEl = ref(null)
const close = () => (menu.value = null)
useFloatingMenu({ backdropEl, menuEl, anchor: () => menu.value?.anchor, onClose: close })
watch(() => props.channel, close)

const actions = computed(() => {
  const name = menu.value?.name
  if (!name) return []
  return memberActions({ people, name, t, say: it, chat: ctx.chat, open: () => ctx.chat.openTab(tabKeyFor(name, ctx.chat._rootSourceName)) })
})
/** Show a message in the conversation the panel belongs to. */
function goTo(message) {
  const tab = `ch:${props.channel}`
  ctx.chat.landing = { tab, message }
  if (!ctx.chat.visibleTabs?.includes(tab)) ctx.showConversation(tab)
}
function run(action) {
  close()
  action.run()
}
</script>
