<template>
  <div class="room-call" role="status" :data-state="call.state" data-test="room-call">
    <CreatureMark v-if="AT_WORK.includes(call.state)" state="processing" />
    <span
      ><button type="button" class="room-call__who kt-tap-around" @click="$emit('open')">{{ call.name }}</button> {{ words }}</span
    >
  </div>
</template>

<script setup>
import { computed } from "vue"

import CreatureMark from "@/design/marks/CreatureMark.vue"
import { useV2T } from "@/platform/i18n/sessionTexts"
import { useI18n } from "@/platform/i18n/i18n"
import { listText } from "@/platform/i18n/listText"
import { whenNext } from "@/state/gems/times"
import { troubleText } from "@/state/gems/why"

/** What became of a message for a Gems or Symbiont that it calls: `call` is one of `called` of a room. */
const props = defineProps({ call: { type: Object, required: true } })
defineEmits(["open"])

const AT_WORK = ["waits", "works"]

const t = useV2T()
const { locale, t: it } = useI18n()
const words = computed(() => {
  const { state, trouble, machines, at } = props.call
  return t(`room.call.${state}`, {
    when: at ? whenNext(at, it, locale.value) : "",
    error: troubleText(trouble, it),
    machines: listText(machines || [], locale.value),
  })
})
</script>

<style scoped>
.room-call > :first-child:not(:last-child) {
  display: inline-block;
  vertical-align: -0.125em;
  margin-inline-end: 0.375rem;
}
.room-call__who {
  padding: 0;
  border: 0;
  background: none;
  color: var(--kg-text);
  font: inherit;
  cursor: pointer;
}
.room-call__who:hover {
  text-decoration: underline;
}
</style>
