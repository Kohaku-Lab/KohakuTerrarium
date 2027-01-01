<template>
  <div class="flex flex-col gap-8" data-test="studio-contents">
    <section v-if="creatures.length">
      <h2 :class="HEAD">{{ t("studioApp.nav.creatures") }}</h2>
      <div class="grid gap-3 grid-cols-[repeat(auto-fill,minmax(min(100%,17rem),1fr))]">
        <div v-for="c in creatures" :key="c.path" class="relative flex" @contextmenu="open($event, creatureThing(c))">
          <button type="button" class="flex-1 min-w-0 kt-v2-card p-4 text-left flex flex-col gap-1 hover:border-iolite/60 transition-colors" :data-test="`studio-creature-${c.name}`" @click="$emit('creature', c)">
            <span class="flex items-center gap-2 min-w-0 pr-8">
              <LookFace :id="faces[folderOf(c)]" :size="28" class="shrink-0"><span :class="CREATURE_ICON" class="text-iolite dark:text-iolite-light shrink-0" /></LookFace>
              <span class="kt-text-emphasis font-semibold text-warm-800 dark:text-warm-100 truncate" :title="c.name">{{ c.name }}</span>
              <SideMark :mark="marks.creatures[folderOf(c)]" class="shrink-0" />
            </span>
            <span v-if="c.error" class="kt-text-body text-coral line-clamp-2" :title="inPageLanguage(c, 'error')">{{ t("raise.start.unreadable") }}</span>
            <span v-else-if="c.description" class="kt-text-body text-warm-600 dark:text-warm-300 line-clamp-2" :title="describe(c)">{{ describe(c) }}</span>
            <span v-else class="kt-text-body text-warm-400 dark:text-warm-500">{{ t("raise.start.undescribed") }}</span>
            <LacksLine :lacks="c.lacks" />
            <span v-if="c.base_config" class="mt-auto pt-1.5 kt-text-caption text-warm-500 truncate" :title="c.base_config">{{ t("raise.descends", { name: baseName(c.base_config) }) }}</span>
          </button>
          <MoreButton v-if="has" :name="c.name" class="absolute right-2.5 top-3" :data-test="`studio-more-${c.name}`" @click="open($event, creatureThing(c))" />
        </div>
      </div>
    </section>

    <section v-if="teams.length">
      <h2 :class="HEAD">{{ t("raise.start.teams") }}</h2>
      <div class="grid gap-3 grid-cols-[repeat(auto-fill,minmax(min(100%,17rem),1fr))]">
        <div v-for="team in teams" :key="team.path || team.name" class="relative flex" @contextmenu="open($event, teamThing(team))">
          <button type="button" class="flex-1 min-w-0 kt-v2-card p-4 text-left flex flex-col gap-1 hover:border-iolite/60 transition-colors" :data-test="`studio-terrarium-${team.name}`" @click="$emit('team', team)">
            <span class="flex items-center gap-2 min-w-0 pr-8">
              <span :class="TERRARIUM_ICON" class="text-taaffeite shrink-0" />
              <span class="kt-text-emphasis font-semibold text-warm-800 dark:text-warm-100 truncate" :title="team.name">{{ team.name }}</span>
              <SideMark :mark="marks.teams[teamFolderOf(team)]" class="shrink-0" />
            </span>
            <span v-if="team.error" class="kt-text-body text-coral line-clamp-2" :title="inPageLanguage(team, 'error')">{{ t("raise.start.unreadable") }}</span>
            <span v-else-if="team.description" class="kt-text-body text-warm-600 dark:text-warm-300 line-clamp-2" :title="describe(team)">{{ describe(team) }}</span>
            <LacksLine :lacks="team.lacks" />
            <span v-if="team.members?.length" class="mt-auto pt-1.5 kt-text-caption text-warm-500 truncate" :title="team.members.join(', ')">{{ team.members.join(", ") }}</span>
          </button>
          <MoreButton v-if="has" :name="team.name" class="absolute right-2.5 top-3" :data-test="`studio-more-${team.name}`" @click="open($event, teamThing(team))" />
        </div>
      </div>
    </section>

    <section v-if="parts.length">
      <h2 :class="HEAD">{{ t("raise.start.parts") }}</h2>
      <div class="kt-v2-card divide-y divide-[var(--v2-line)] overflow-hidden">
        <div v-for="m in parts" :key="`${m.kind}/${m.name}`" class="flex items-center hover:bg-iolite/5" @contextmenu="open($event, partThing(m))">
          <button type="button" class="flex-1 min-w-0 pl-4 pr-2 py-3 flex items-center gap-3 text-left" :data-test="`studio-module-${m.kind}-${m.name}`" @click="$emit('part', m)">
            <span :class="[kindMeta(m.kind).icon, kindMeta(m.kind).accent]" class="shrink-0" />
            <span class="min-w-0 flex-1 flex flex-col">
              <span class="flex items-baseline gap-2 min-w-0">
                <span class="kt-text-body font-medium text-warm-800 dark:text-warm-100 truncate" :title="m.name">{{ m.name }}</span>
                <span class="kt-text-caption text-warm-500 shrink-0">{{ t(`studioApp.kind.${m.kind}.noun`) }}</span>
              </span>
              <span v-if="m.description" class="kt-text-caption text-warm-500 truncate" :title="describe(m)">{{ describe(m) }}</span>
            </span>
            <span v-if="m.users?.length" class="kt-text-caption text-warm-500 truncate max-w-[40%]" :title="m.users.join(', ')">{{ m.users.join(", ") }}</span>
            <span v-else-if="m.users" class="kt-text-caption text-warm-400 dark:text-warm-500 shrink-0">{{ t("studioApp.overview.unused") }}</span>
          </button>
          <MoreButton v-if="has" :name="m.name" class="shrink-0 mr-2.5" :data-test="`studio-more-${m.name}`" @click="open($event, partThing(m))" />
        </div>
      </div>
    </section>
    <ThingMenu :menu="menu" @close="menu = null" />
  </div>
</template>

<script setup>
import { CREATURE_ICON, TERRARIUM_ICON, folderOf, kindMeta, teamFolderOf } from "@/features/studio/app/studioKinds"
import { baseName } from "@/features/studio/raise/anatomy/baseName"
import LacksLine from "@/features/studio/deleting/LacksLine.vue"
import MoreButton from "@/features/studio/deleting/MoreButton.vue"
import ThingMenu from "@/features/studio/deleting/ThingMenu.vue"
import { creatureThing, partThing, teamThing, useThingMenu } from "@/features/studio/deleting/useThingMenu"
import LookFace from "@/features/looks/figure/LookFace.vue"
import SideMark from "@/features/studio/design/frame/SideMark.vue"
import { useFaces } from "@/features/studio/raise/useFaces"
import { useMarks } from "@/features/studio/raise/useMarks"
import { inPageLanguage } from "@/platform/api/said"
import { useI18n } from "@/platform/i18n/i18n"

/** What the open folder holds already: its creatures, its teams and the parts somebody wrote for them, each with its menu. */
defineProps({
  creatures: { type: Array, default: () => [] },
  teams: { type: Array, default: () => [] },
  parts: { type: Array, default: () => [] },
})
defineEmits(["creature", "team", "part"])

const HEAD = "kt-text-micro text-warm-500 mb-2"
const { t, describe } = useI18n()
const marks = useMarks()
const faces = useFaces()
const { menu, has, open } = useThingMenu()
</script>
