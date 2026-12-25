<template>
  <div class="room-find" :class="{ 'room-find--touch': touch }">
    <label class="room-find__field">
      <span class="i-carbon-search shrink-0" />
      <input v-model="words" type="search" :placeholder="t('room.find', { channel })" :aria-label="t('room.find', { channel })" data-test="room-find" @keydown.esc.stop="words = ''" />
    </label>
    <section v-if="asked" :aria-busy="busy" data-test="room-found">
      <p v-if="!hits.length" class="px-1.5 py-1 text-warm-500" role="status">{{ busy ? "…" : t("room.findNone") }}</p>
      <RoomHit v-for="hit in hits" :key="hit.message_id" :hit="hit" @go="$emit('go', hit.message_id)" />
      <p v-if="more" class="px-1.5 py-1 kt-text-caption text-warm-500">{{ t("room.findMore") }}</p>
    </section>
    <section v-else-if="decisions.length" data-test="room-decisions">
      <h4>
        {{ t("room.decisions") }}<span>{{ decisions.length }}</span>
      </h4>
      <RoomHit v-for="hit in all ? decisions : decisions.slice(0, SHOWN)" :key="hit.message_id" :hit="hit" decided @go="$emit('go', hit.message_id)" />
      <button v-if="decisions.length > SHOWN" type="button" class="room-find__all" data-test="room-decisions-all" @click="all = !all">{{ all ? t("room.showLess") : t("room.decisionsAll", { n: decisions.length }) }}</button>
    </section>
    <slot v-if="!asked" />
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, ref, watch } from "vue"

import RoomHit from "@/features/room/find/RoomHit.vue"
import { roomsAPI } from "@/features/room/store/roomsApi"
import { useRoomsStore } from "@/features/room/store/rooms"
import { useV2T } from "@/features/session/model/v2Strings"

/**
 * What someone looks for in a room: a field that finds messages by their words
 * or their writer, and without words the decisions, newest first. The slot is
 * what else there is to the room. A hit emits `go` with its message.
 */
const props = defineProps({
  session: { type: String, required: true },
  channel: { type: String, required: true },
  touch: { type: Boolean, default: false },
})
defineEmits(["go"])

const SHOWN = 3
const PAUSE_MS = 200

const t = useV2T()
const rooms = useRoomsStore()
const words = ref("")
const asked = computed(() => words.value.trim())
const hits = ref([])
const more = ref(false)
const busy = ref(false)
const all = ref(false)
const decisions = computed(() => rooms.decisionsOf(props.session, props.channel))

let timer = null
let current = null
function stop() {
  clearTimeout(timer)
  current?.abort()
}
async function find() {
  current = new AbortController()
  const { signal } = current
  try {
    const found = await roomsAPI.find(props.session, props.channel, asked.value, { signal })
    hits.value = found.messages
    more.value = found.more
  } catch {
    if (signal.aborted) return
    hits.value = []
    more.value = false
  }
  busy.value = false
}
watch([asked, () => props.channel], ([text]) => {
  stop()
  busy.value = !!text
  if (text) timer = setTimeout(find, PAUSE_MS)
  else hits.value = []
})
watch(
  () => props.channel,
  () => {
    words.value = ""
    all.value = false
  },
)
onBeforeUnmount(stop)
</script>

<style scoped>
.room-find {
  font-size: var(--kt-fs-body);
  color: var(--kg-text);
}
.room-find > section,
.room-find__field {
  margin: 0.625rem 0.5rem 0;
}
.room-find__field {
  display: flex;
  align-items: center;
  gap: 0.5rem;
  min-height: 2rem;
  padding: 0 0.625rem;
  border: 1px solid var(--kg-line-strong);
  border-radius: 0.5rem;
  background: var(--kg-field);
  color: var(--kg-muted);
}
.room-find__field:focus-within {
  border-color: var(--kg-edge-iolite);
}
.room-find__field input {
  flex: 1;
  min-width: 0;
  border: 0;
  outline: none;
  background: none;
  color: var(--kg-text);
  font: inherit;
}
.room-find h4 {
  margin: 0 0.375rem 0.25rem;
  color: var(--kg-muted);
  font-size: var(--kt-fs-caption);
  font-weight: 600;
}
.room-find h4 span {
  margin-inline-start: 0.375rem;
  font-family: var(--font-mono);
  font-weight: 400;
}
.room-find__all {
  min-height: 1.75rem;
  padding: 0 0.375rem;
  border: 0;
  background: none;
  color: var(--kg-ink-iolite);
  font: inherit;
  font-size: var(--kt-fs-caption);
  cursor: pointer;
}
.room-find--touch {
  font-size: var(--kt-fs-emphasis);
}
.room-find--touch > section,
.room-find--touch .room-find__field {
  margin-inline: 1rem;
}
.room-find--touch .room-find__field {
  min-height: 2.75rem;
}
.room-find--touch h4,
.room-find--touch .room-find__all {
  font-size: var(--kt-fs-body);
}
.room-find--touch .room-find__all {
  min-height: 2.75rem;
}
</style>
