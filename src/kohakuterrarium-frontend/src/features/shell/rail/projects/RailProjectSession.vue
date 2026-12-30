<template>
  <div :data-test="`project-session-${session.name}`" :draggable="!editingName" class="[@media(pointer:coarse)]:flex [@media(pointer:coarse)]:items-center" @click.self="open" @contextmenu="onContextMenu">
    <button type="button" class="w-full min-w-0 flex items-center gap-2 pl-3 pr-3 py-1 text-left hover:bg-warm-300/50 dark:hover:bg-warm-700/50 disabled:cursor-wait" :class="busy ? 'opacity-70' : ''" :disabled="busy" :title="[row.label, row.damage ? t(`history.damage.${row.damage}`) : recentUnder(row)].filter(Boolean).join('\n')" @click="open">
      <span v-if="row.damage" class="i-carbon-warning-alt shrink-0 kt-text-micro" :class="row.damage === 'unreadable' ? 'text-coral' : 'text-amber'" data-test="project-session-damaged" />
      <span v-else class="w-1.5 h-1.5 rounded-full shrink-0 bg-warm-400" />
      <InlineName defer-click class="flex-1 min-w-0 truncate kt-text-body" :class="hidden ? 'text-warm-500 italic' : 'text-warm-700 dark:text-warm-300'" :value="row.label" :rename="sessionTitle.rename" @activate="open" @editing="editingName = $event" />
      <span v-if="pinned" class="i-carbon-pin-filled shrink-0 kt-text-micro text-warm-500" role="img" :aria-label="t('marks.pinned')" data-test="session-pinned" />
      <span v-if="conversation?.pwd_change_pending" class="shrink-0 kt-text-micro text-amber-shadow dark:text-amber-light" data-test="project-move-pending">{{ t("projectDrag.pendingBadge") }}</span>
      <span v-if="away" class="shrink-0 kt-text-micro text-warm-500" :title="awaySentence(away)" data-test="project-session-away">{{ sessionLine(useClusterStore().stoppingOf(session.name), away) }}</span>
      <span v-else-if="converts" class="shrink-0 kt-text-micro text-warm-600 dark:text-warm-300 tabular-nums" data-test="project-session-converting">{{ t("sessions.resumePhase.converting") }} {{ converts.percent }}%</span>
      <span v-else class="shrink-0 kt-text-micro text-warm-500 tabular-nums">{{ whenLabel(row.lastActive, t) }}</span>
    </button>
    <!-- A mouse has the right-click; not every touch screen has a long press. -->
    <button type="button" class="hidden [@media(pointer:coarse)]:flex shrink-0 -ml-3 items-center justify-center rounded text-warm-500" :title="t('lab.rail.turn.actions')" data-test="rested-session-more" @click.stop="openMenu(buttonMenuAnchor($event))"><span class="i-carbon-overflow-menu-horizontal" /></button>

    <Teleport to="body">
      <div v-if="menuAt" ref="backdropEl" class="kt-tap fixed inset-0 z-[60]" :style="above" @click.stop="menuAt = null" @contextmenu.prevent.stop="menuAt = null">
        <div ref="menuEl" role="menu" :aria-label="row.label" class="absolute box-border max-w-[calc(100%-8px)] max-h-[calc(100%-8px)] overflow-auto w-52 bg-warm-50 dark:bg-warm-900 border border-solid border-warm-200 dark:border-warm-700 rounded shadow-lg py-1 kt-text-body" data-test="session-menu" @click.stop @contextmenu.prevent.stop>
          <div class="px-3 py-1 text-warm-400 truncate kt-text-micro border-b border-warm-200 dark:border-warm-700 mb-1">{{ row.label }}</div>
          <button v-for="item in menuItems" :key="item.id" type="button" role="menuitem" class="w-full text-left px-3 py-1.5 flex items-center gap-2 hover:bg-warm-200/60 dark:hover:bg-warm-800" :class="item.red ? 'text-coral' : ''" :data-test="`session-action-${item.id}`" @click="choose(item.id)"><span :class="item.icon" />{{ item.label }}</button>
        </div>
      </div>
    </Teleport>
  </div>
</template>

<script setup>
import { computed, ref } from "vue"

import { useMachineTexts } from "@/state/machines/useMachineTexts"
import InlineName from "@/design/InlineName.vue"
import { historyRow, knownBy, resumeNode, whenLabel } from "@/state/sessions/saved/historyRows"
import { MARKS } from "@/features/history/list/markEntries"
import { useConvertingStore } from "@/state/sessions/saved/converting"
import { openSaved } from "@/state/sessions/saved/openSaved"
import { recentUnder } from "@/features/history/list/touch/recentRow"
import { sessionMenuItems } from "@/features/shell/rail/projects/sessionMenu"
import { useAboveSheet } from "@/design/sheet/layerZ"
import { buttonMenuAnchor, contextMenuAnchor, useFloatingMenu } from "@/design/menu/useFloatingMenu"
import { namesOf, useSessionMarksStore } from "@/state/sessions/saved/sessionMarks"
import { useSessionTitle } from "@/state/sessions/names/useSessionTitle"
import { useClusterStore } from "@/state/machines/cluster"
import { tellNotResumed } from "@/state/resume/notResumed"
import { useConversationsStore } from "@/state/sessions/conversations"
import { useTabsStore } from "@/state/tabs/tabs"
import { useI18n } from "@/platform/i18n/i18n"
import { nativeMenuSupported, showNativeMenu } from "@/platform/desktop/nativeMenu"
import { loadPart } from "@/platform/pageVersion/lazyView"

/**
 * One stopped project session. A click opens the conversation or resumes
 * the saved session on its last node, one that cannot be read is shown in History; the menu (right-click, or its button for a finger) pins it, puts it away and deletes its data
 * when `deletable`; and `deleted` tells the owner to drop its cached row.
 * Other lists that show the session learn of it from the session-delete store.
 */
const props = defineProps({ session: { type: Object, required: true }, conversation: { type: Object, default: null }, deletable: { type: Boolean, default: false } })
const emit = defineEmits(["deleted"])
const { t } = useI18n()
const tabs = useTabsStore()
const conversations = useConversationsStore()
const busy = ref(false)
const editingName = ref(false)
const above = useAboveSheet()
const sessionTitle = useSessionTitle({ savedName: () => props.session.name })
const menuAt = ref(null)
const backdropEl = ref(null)
const menuEl = ref(null)
useFloatingMenu({ backdropEl, menuEl, anchor: () => menuAt.value, onClose: () => (menuAt.value = null) })

const row = computed(() => historyRow(props.session))
const { awaySentence, sessionLine } = useMachineTexts()
const away = computed(() => useClusterStore().waitsFor({ ...props.session, ...props.conversation, saved_name: props.session.name }))
const converts = computed(() => useConvertingStore().of(props.session.name))
const marks = useSessionMarksStore()
const pinned = computed(() => marks.isPinned(props.session.name))
const hidden = computed(() => marks.isHidden(props.session.name))
const menuItems = computed(() => sessionMenuItems({ pinned: pinned.value, hidden: hidden.value, deletable: props.deletable, t }))

async function open() {
  if (busy.value) return
  if (row.value.damage === "unreadable") return openSaved(row.value)
  busy.value = true
  try {
    if (props.conversation) {
      await conversations.openSurface(props.conversation, "chat")
    } else {
      const id = await tabs.createSession({ kind: "resume", sessionName: props.session.name, converting: row.value.converts ? { label: row.value.label } : undefined, attachMode: "chat", onNode: resumeNode(props.session, "", useClusterStore().connected) })
      if (id) void conversations.fetchAll({ force: true })
    }
  } catch (err) {
    tellNotResumed(t, err)
  } finally {
    busy.value = false
  }
}

function onContextMenu(event) {
  event.preventDefault()
  void openMenu(contextMenuAnchor(event))
}

async function openMenu(anchor) {
  if (nativeMenuSupported()) {
    const items = menuItems.value.map((item) => ({ id: item.id, label: item.label }))
    if (await showNativeMenu(items, choose)) return
  }
  menuAt.value = anchor
}

async function remove() {
  const name = props.session.name
  const { deleteSession } = await loadPart(() => import("@/features/history/list/deletion/deleteSession"))
  const session = { name, label: knownBy(row.value), live: !!props.conversation }
  if (!(await deleteSession(t, session))) return
  emit("deleted", name)
}

function choose(id) {
  menuAt.value = null
  if (id === "delete") return void remove()
  void marks.mark(namesOf(props.session.name, props.session.parts), MARKS[id])
}
</script>
