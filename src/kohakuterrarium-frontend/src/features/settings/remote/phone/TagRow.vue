<template>
  <SettingsRow v-if="nfc !== 'none'" :title="t('phone.tag')" :hint="t('phone.tag.hint')" :status="note" :tone="tone" data-test="phone-tag">
    <KButton v-if="nfc === 'off'" size="sm" data-test="phone-tag-settings" @click="hand('nfcSettings')">{{ t("phone.tag.openSettings") }}</KButton>
    <template v-else>
      <KInput v-model="name" class="!w-44" maxlength="100" :placeholder="t('phone.tag.example')" :aria-label="t('phone.tag.name')" data-test="phone-tag-name" />
      <select v-if="people.length" v-model="opens" class="input-field min-h-10 max-w-48" :aria-label="t('phone.tag.opens')" data-test="phone-tag-opens">
        <option value="">{{ t("phone.tag.opensNothing") }}</option>
        <option v-for="one in people" :key="one.place" :value="one.place">{{ t("phone.tag.opensOne", { name: one.who === one.session ? one.who : `${one.who} · ${one.session}` }) }}</option>
      </select>
      <KButton size="sm" :disabled="!name.trim()" data-test="phone-tag-write" @click="waits ? stop() : write()">{{ waits ? t("common.cancel") : t("phone.tag.write") }}</KButton>
    </template>
  </SettingsRow>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref } from "vue"

import KButton from "@/design/ActionButton.vue"
import KInput from "@/design/form/KInput.vue"
import SettingsRow from "@/design/settings/SettingsRow.vue"
import { peopleNow } from "@/features/atHand/people"
import { hand, onHand } from "@/platform/device/phoneHands"
import { useI18n } from "@/platform/i18n/i18n"

/** Write a name on an NFC tag; what a touch wakes is chosen where the times of a creature are. */
const { t } = useI18n()
const readNfc = () => hand("can").nfc || "none"
const nfc = ref(readNfc())
const name = ref("")
const opens = ref("")
const waits = ref(false)
/** What became of the last tag held to the phone, as `Tags.java` calls it. */
const became = ref("")
const people = computed(() => peopleNow().filter((one) => one.place))

const PROBLEMS = ["locked", "small", "other", "again"]
const note = computed(() => {
  if (nfc.value === "off") return t("phone.tag.off")
  if (became.value === "written") return t("phone.tag.written")
  if (PROBLEMS.includes(became.value)) return t(`phone.tag.${became.value}`)
  return waits.value ? t("phone.tag.hold") : ""
})
const tone = computed(() => (became.value === "written" ? "ok" : PROBLEMS.includes(became.value) ? "warn" : "muted"))

function write() {
  became.value = ""
  waits.value = true
  hand("tagWrite", { name: name.value.trim(), opens: opens.value })
}

function stop() {
  waits.value = false
  became.value = ""
  hand("tagEnd")
}

const look = () => (nfc.value = readNfc())
const forget = onHand("tag", (told) => {
  became.value = told.became
  if (told.became === "written") waits.value = false
})
onMounted(() => document.addEventListener("visibilitychange", look))
onBeforeUnmount(() => {
  document.removeEventListener("visibilitychange", look)
  forget()
  if (waits.value) stop()
})
</script>
