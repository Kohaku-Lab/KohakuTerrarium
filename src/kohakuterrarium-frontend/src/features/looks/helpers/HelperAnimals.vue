<template>
  <TransitionGroup tag="span" name="helper" class="helpers" :style="{ height: `${height}px`, gap: `${BETWEEN}px` }">
    <span v-for="one in subagents.slice(0, DRAWN)" :key="one.id" class="helpers__one" :title="one.name" :data-test="`helper-${one.id}`"><SmallAnimal kind="axolotl" :height="height" /></span>
    <span v-if="subagents.length > DRAWN" key="more-subagents" class="helpers__more">+{{ subagents.length - DRAWN }}</span>
    <span v-for="one in commands.slice(0, DRAWN)" :key="one.id" class="helpers__one" :title="t('looks.command', { name: one.name })"><SmallAnimal kind="fish" :height="Math.round(height * FISH)" /></span>
    <span v-if="commands.length > DRAWN" key="more-commands" class="helpers__more">+{{ commands.length - DRAWN }}</span>
  </TransitionGroup>
</template>

<script setup>
import SmallAnimal from "@/features/looks/helpers/SmallAnimal.vue"
import { BETWEEN, DRAWN, FISH } from "@/features/looks/helpers/animals"
import { useI18n } from "@/platform/i18n/i18n"

/** The sub-agents and background commands of a creature as animals that come when one starts and leave when it is done. */
defineProps({
  subagents: { type: Array, default: () => [] },
  commands: { type: Array, default: () => [] },
  height: { type: Number, default: 28 },
})
const { t } = useI18n()
</script>

<style scoped>
.helpers {
  position: relative;
  display: inline-flex;
  align-items: center;
}
.helpers__one {
  display: inline-flex;
}
.helpers__more {
  color: var(--kt-conversation-muted, var(--kt-color-warm-500));
  font-size: var(--kt-fs-caption);
}
.helper-enter-active,
.helper-leave-active,
.helper-move {
  transition:
    transform 0.6s ease-out,
    opacity 0.4s;
}
.helper-enter-from {
  opacity: 0;
  transform: translateX(56px);
}
.helper-leave-active {
  position: absolute;
}
.helper-leave-to {
  opacity: 0;
  transform: translateX(72px);
}
@media (prefers-reduced-motion: reduce) {
  .helper-enter-active,
  .helper-leave-active,
  .helper-move {
    transition: none;
  }
}
</style>
