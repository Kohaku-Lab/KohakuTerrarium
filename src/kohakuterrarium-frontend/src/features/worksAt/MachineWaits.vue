<template>
  <SettingsGroup v-if="places.needsAddress" data-test="machine-waits">
    <SettingsRow :title="t(caller ? 'worksAt.calls.here' : 'worksAt.address.title', { name: signsShown(caller) })" :hint="t(caller ? 'worksAt.address.done' : 'worksAt.address.hint')">
      <KButton v-if="caller" size="sm" data-test="machine-new-session" @click="starting = true">{{ t("lab.new.title") }}</KButton>
      <KButton v-else size="sm" data-test="machine-line" @click="adding = true">{{ t("worksAt.address.make") }}</KButton>
    </SettingsRow>
  </SettingsGroup>
  <AddPlace v-if="adding" first="calls" @added="caller = $event.place.slice(CALLED.length)" @close="adding = false" @left="adding = false" />
  <NewSession v-if="starting" :initial-node="placeNode('_host', CALLED + caller)" @close="starting = false" @started="places.needsAddress = false" />
</template>

<script setup>
import { onBeforeUnmount, ref } from "vue"

import KButton from "@/design/ActionButton.vue"
import { signsShown } from "@/design/format/signs"
import SettingsGroup from "@/design/settings/SettingsGroup.vue"
import SettingsRow from "@/design/settings/SettingsRow.vue"
import NewSession from "@/features/newSession/NewSession.vue"
import AddPlace from "@/features/worksAt/AddPlace.vue"
import { placeNode } from "@/platform/api/placeNode"
import { useI18n } from "@/platform/i18n/i18n"
import { CALLED, usePlacesStore } from "@/state/places/places"

/** For who came to open an address because of a machine: the way back to its line, then to a session there. */
const { t } = useI18n()
const places = usePlacesStore()
const adding = ref(false)
const starting = ref(false)
const caller = ref("")
onBeforeUnmount(() => {
  if (caller.value) places.needsAddress = false
})
</script>
