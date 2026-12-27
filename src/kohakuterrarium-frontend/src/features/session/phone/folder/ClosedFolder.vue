<template>
  <span class="kt-closed-folder kt-v2-card kt-v2-edge border" :class="{ 'is-asking': asks }" aria-hidden="true">
    <span v-for="one in tinies" :key="one.id" class="kt-closed-folder__cell" :data-tiny="one.id" :data-test="`closed-${one.id}`">
      <TinyFace v-if="one.kind === 'creature'" :name="one.name" :look="one.look" :state="one.state" :unread="one.unread" />
      <CreatureMark v-else-if="one.kind === 'state'" :state="one.state" />
      <ContextRing v-else-if="one.fill" :fill="one.fill" />
      <span v-else :class="[one.icon, one.asks ? '' : 'text-warm-600 dark:text-warm-300']" />
    </span>
    <span v-if="jobs" class="kt-closed-folder__jobs kt-text-micro bg-aquamarine-shadow text-white" data-test="closed-jobs">{{ jobs > 9 ? "9+" : jobs }}</span>
  </span>
</template>

<script setup>
import CreatureMark from "@/design/marks/CreatureMark.vue"
import ContextRing from "@/features/session/phone/folder/ContextRing.vue"
import TinyFace from "@/features/session/phone/folder/TinyFace.vue"

/** The closed folder of a phone's chat, as on a home screen: up to four of the things in it, small (`closedSigns`), and the number of jobs at its corner; amber while somebody waits for the user. */
defineProps({
  tinies: { type: Array, required: true },
  jobs: { type: Number, default: 0 },
  asks: { type: Boolean, default: false },
})
</script>

<style scoped>
.kt-closed-folder {
  position: relative;
  display: grid;
  grid-template-columns: 15px 15px;
  align-content: center;
  justify-content: center;
  gap: 3px;
  width: 40px;
  height: 40px;
  border-radius: 11px;
}
.kt-closed-folder.is-asking {
  border-color: var(--kt-color-amber, #d4920a);
  background: color-mix(in srgb, var(--kt-color-amber, #d4920a) 18%, var(--v2-card));
}
.kt-closed-folder__cell {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 15px;
  height: 15px;
  font-size: 14px;
  line-height: 1;
}
.kt-closed-folder__jobs {
  position: absolute;
  top: -6px;
  right: -5px;
  min-width: 15px;
  height: 15px;
  padding: 0 3px;
  border-radius: 8px;
  font-weight: 600;
  line-height: 15px;
  text-align: center;
}
</style>
