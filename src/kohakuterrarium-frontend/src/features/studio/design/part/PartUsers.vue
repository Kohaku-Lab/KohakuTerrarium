<template>
  <section class="st-part" data-test="design-users">
    <PartHead icon="i-carbon-user-avatar" :title="t('design.users.title')" />
    <ul v-if="rows.length" class="st-rows">
      <li v-for="one in rows" :key="one.name">
        <button type="button" :data-test="`design-user-${one.name}`" @click="go(one.name)">
          <b class="kt-text-body shrink-0 max-w-1/2 truncate">{{ one.title }}</b
          ><span class="flex-1 st-mute kt-text-caption truncate">{{ one.about }}</span
          ><span class="i-carbon-chevron-right st-mute shrink-0" aria-hidden="true" />
        </button>
      </li>
    </ul>
    <slot />
  </section>
</template>

<script setup>
import { computed } from "vue"

import { goStudio } from "@/state/tabs/useStudioRoute"
import PartHead from "@/features/studio/design/part/PartHead.vue"
import { useDesign } from "@/features/studio/design/useDesign"
import { useStudioWorkspaceStore } from "@/features/studio/store/workspace"
import { useI18n } from "@/platform/i18n/i18n"

/** The creatures of the project that have the part; the open one comes first. */
const props = defineProps({
  /** Their folders, as the server found them. */
  users: { type: Array, default: () => [] },
  /** False for a part that the open creature leaves out. */
  used: { type: Boolean, default: true },
})

const { t } = useI18n()
const { close, creature, title } = useDesign()
const ws = useStudioWorkspaceStore()

const rows = computed(() => [...(props.used ? [{ name: creature.name, title: title.value, about: creature.config.description }] : []), ...props.users.filter((one) => one !== creature.name).map((one) => ({ name: one, title: one, about: ws.creatures.find((row) => row.name === one)?.description || "" }))])

function go(to) {
  close()
  if (to !== creature.name) goStudio({ view: "creature", name: to })
}
</script>
