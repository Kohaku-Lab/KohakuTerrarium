<template>
  <SettingsGroup v-if="shows" data-place="at-hand" :title="t('atHand.title')" :description="t('atHand.hint')" data-test="at-hand">
    <SettingsRow :title="t('atHand.widget')" :hint="t('atHand.widgetHint')">
      <KButton size="sm" data-test="at-hand-widget" @click="put('widget')">{{ t("atHand.add") }}</KButton>
    </SettingsRow>
    <SettingsRow v-if="people.length" :title="t('atHand.home')" :hint="t('atHand.homeHint')">
      <select v-model="chosen" class="input-field !w-auto min-h-10 max-w-48" :aria-label="t('atHand.home')" data-test="at-hand-who">
        <option v-for="one in people" :key="one.place" :value="one.place">{{ one.who === one.session ? one.who : `${one.who} · ${one.session}` }}</option>
      </select>
      <KButton size="sm" data-test="at-hand-pin" @click="pin">{{ t("atHand.add") }}</KButton>
    </SettingsRow>
    <SettingsRow v-if="can.tile" :title="t('atHand.tile')" :hint="t('atHand.tileHint')">
      <KButton size="sm" data-test="at-hand-tile" @click="hand('tile')">{{ t("atHand.add") }}</KButton>
    </SettingsRow>
    <PlaceRow />
    <TagRow />
  </SettingsGroup>
</template>

<script setup>
import { ElMessage } from "element-plus"
import { computed, ref } from "vue"

import KButton from "@/design/ActionButton.vue"
import SettingsGroup from "@/design/settings/SettingsGroup.vue"
import SettingsRow from "@/design/settings/SettingsRow.vue"
import { peopleNow, pictured } from "@/features/atHand/people"
import PlaceRow from "@/features/settings/remote/phone/PlaceRow.vue"
import TagRow from "@/features/settings/remote/phone/TagRow.vue"
import { appHands } from "@/platform/device/phoneApp"
import { hand } from "@/platform/device/phoneHands"
import { useI18n } from "@/platform/i18n/i18n"

/** In the app of a phone: KT on the home screen and among the quick settings. Android asks before each. */
const { t } = useI18n()
const shows = appHands()
const can = hand("can")
const people = computed(() => peopleNow().filter((one) => one.place))
const picked = ref("")
const chosen = computed({ get: () => picked.value || people.value[0]?.place, set: (place) => (picked.value = place) })

function put(what, values) {
  if (!hand(what, values).ok) ElMessage.warning(t("atHand.cannot"))
}

async function pin() {
  const one = people.value.find(({ place }) => place === chosen.value)
  if (one) put("pin", await pictured(one))
}
</script>
