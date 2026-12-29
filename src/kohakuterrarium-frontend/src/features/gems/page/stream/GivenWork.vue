<template>
  <TeamLine v-for="team in teams" :key="team.id" class="self-start" :team="team" @click="$emit('open', team)" />
</template>

<script setup>
import TeamLine from "@/features/gems/page/team/TeamLine.vue"

/** The teams that work for a Gems, below the newest message. */
defineProps({ teams: { type: Array, required: true } })
defineEmits(["open"])
</script>
