<template>
  <div class="absolute inset-0 z-20 flex justify-end">
    <div v-if="!touch" class="absolute inset-0" data-test="gem-team-beside" @click="$emit('close')" />
    <section ref="el" tabindex="-1" role="dialog" :aria-label="name" class="kt-tap kt-v2-panel relative h-full flex flex-col outline-none" :class="touch ? 'w-full' : 'kt-v2-edge border-l shadow-2xl w-[min(100%,46rem)]'" data-test="gem-team">
      <header class="kt-v2-chrome kt-v2-line shrink-0 border-b flex items-center gap-1" :class="touch ? 'min-h-12 px-[calc(var(--kt-side,1rem)-0.75rem)]' : 'min-h-12 pl-4 pr-2'">
        <button v-if="touch || (single && !alone && picked)" type="button" :class="BUTTON" :aria-label="t('common.back')" data-test="gem-team-back" @click="back"><span class="i-carbon-chevron-left kt-text-title" /></button>
        <h2 class="m-0 flex-1 min-w-0 truncate kt-text-emphasis font-semibold text-warm-800 dark:text-warm-100">{{ single && picked ? picked.name : name }}</h2>
        <button type="button" class="h-9 px-3 shrink-0 rounded-lg flex items-center gap-1.5 kt-text-body text-iolite dark:text-iolite-light hover:bg-iolite/10" data-test="gem-team-whole" @click="$emit('whole')"><span class="i-carbon-launch" />{{ t("gems.team.whole") }}</button>
        <button v-if="!touch" type="button" :class="BUTTON" :title="t('common.close')" :aria-label="t('common.close')" data-test="gem-team-close" @click="$emit('close')"><span class="i-carbon-close kt-text-title" /></button>
      </header>
      <div class="flex-1 min-h-0 flex">
        <nav v-if="!alone && !(single && picked)" class="overflow-y-auto p-2" :class="single ? 'flex-1' : 'kt-v2-line w-52 shrink-0 border-r'" :aria-label="name" data-test="gem-team-members">
          <TeamMember v-for="row in rows" :key="row.key" :row="row" :on="picked?.key === row.key" @click="key = row.key" />
        </nav>
        <NodeChat v-if="picked" :key="picked.key" class="flex-1 min-w-0" text-place="chat" :session-id="team.id" :creature="picked.creature" :channel="picked.channel" />
      </div>
    </section>
  </div>
</template>

<script setup>
import { computed, onMounted, ref, watch } from "vue"

import { useLayer } from "@/design/dom/useLayer"
import { useNarrow } from "@/design/split/useNarrow"
import { provideTranscriptForm } from "@/features/chat/column/transcriptForm"
import { provideTalk } from "@/features/chat/message/talk/talk"
import TeamMember from "@/features/gems/page/team/TeamMember.vue"
import NodeChat from "@/features/session/graph/NodeChat.vue"
import { useBackClose } from "@/platform/navigation/useBackClose"
import { listedChannels } from "@/state/sessions/members/creatures"
import { useInstancesStore } from "@/state/sessions/instances"
import { useSessionNames } from "@/state/sessions/names/useSessionNames"
import { useI18n } from "@/platform/i18n/i18n"

/**
 * A team of a Gems inside its page: its creatures and channels, and the conversation of one, in
 * which the user can write. It lies over the right side; with `touch` it is the whole page.
 */
const props = defineProps({
  // As `teamsOf` gives it.
  team: { type: Object, required: true },
  // The name of the creature to begin with.
  who: { type: String, default: "" },
  touch: { type: Boolean, default: false },
})
const emit = defineEmits(["close", "whole"])

const BUTTON = "w-9 h-9 [@media(pointer:coarse)]:w-11 [@media(pointer:coarse)]:h-11 shrink-0 flex items-center justify-center rounded-lg text-warm-600 dark:text-warm-300 hover:bg-warm-300/50 dark:hover:bg-warm-700/50"

// Its conversations look as in every session, not as the one with the Gems.
provideTranscriptForm(null)
provideTalk(null)

const { t } = useI18n()
const { nameOf } = useSessionNames()
const instances = useInstancesStore()
const el = ref(null)
const narrow = useNarrow(el, 32)
/** Whether the list and a conversation take turns. */
const single = computed(() => props.touch || narrow.value)
const name = computed(() => (props.team.own ? t("gems.team.own") : nameOf(props.team.id)))

const channels = ref([])
watch(
  () => props.team.row,
  async ({ runtime_id: id }) => {
    const instance = await instances.fetchOne(id).catch(() => null)
    if (instance) channels.value = listedChannels(instance)
  },
  { immediate: true },
)
const rows = computed(() => [
  ...props.team.members.map(({ creature, state }) => ({
    key: creature.creature_id,
    name: creature.name,
    creature,
    state,
    asks: [...(props.team.row.asks || []), ...(props.team.row.questions || [])].find((one) => one.creature === creature.name)?.text || "",
    ended: !!creature.turn?.ended_at,
  })),
  ...channels.value.map((channel) => ({ key: `ch:${channel.name}`, name: channel.name, channel })),
])
const alone = computed(() => rows.value.length === 1)

const key = ref("")
const first = () => rows.value.find((row) => row.state === "waiting") || rows.value.find((row) => row.state === "asked") || rows.value.find((row) => row.state === "processing") || rows.value[0]
const picked = computed(() => rows.value.find((row) => row.key === key.value) || (alone.value || !single.value ? first() : null))
if (props.who) key.value = rows.value.find((row) => row.name === props.who)?.key || ""
// The one that was chosen for the user stays when another begins to work.
onMounted(() => !single.value && picked.value && (key.value = picked.value.key))

function back() {
  if (single.value && !alone.value && picked.value) key.value = ""
  else emit("close")
}
if (props.touch) useBackClose(back, true, () => (picked.value && !alone.value ? 2 : 1))
useLayer(el, { close: () => emit("close") })
</script>
