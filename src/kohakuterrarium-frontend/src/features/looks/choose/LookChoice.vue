<template>
  <div class="flex flex-col gap-1.5">
    <div class="look-choice" role="radiogroup" :aria-label="t('looks.pick')" data-test="look-choice">
      <button v-if="random" type="button" role="radio" :aria-checked="!chosen" class="look-choice__one" :class="{ 'is-chosen': !chosen }" data-test="look-choice-random" @click="chosen = ''">
        <span class="look-choice__sign"><span class="i-carbon-shuffle" /></span>
        <span>{{ t("looks.random") }}</span>
      </button>
      <button v-for="look in [...looks, ...made]" :key="look.id" type="button" role="radio" :aria-checked="look.id === chosen" :aria-label="lookName(look, locale)" :title="lookName(look, locale)" class="look-choice__one" :class="{ 'is-chosen': look.id === chosen }" :data-test="`look-choice-${look.id}`" @click="chosen = look.id">
        <img :src="look.files.still || undefined" alt="" draggable="false" data-kt-decor loading="lazy" />
        <span>{{ lookName(look, locale) }}</span>
      </button>
      <button v-if="madeLimits()" type="button" class="look-choice__one" data-test="look-choice-own" @click="making = true">
        <span class="look-choice__sign"><span class="i-carbon-add" /></span>
        <span>{{ t("gems.look.own") }}</span>
      </button>
    </div>
    <p class="m-0 kt-text-caption text-warm-500" data-test="look-licence">
      {{ t("looks.licence") }} {{ BY }}, <a :href="licenceOf('').link" target="_blank" rel="noopener noreferrer" class="text-inherit underline">{{ licenceOf("").name }}</a
      ><template v-if="lookOf('kohaku')">
        · {{ lookName(lookOf("kohaku"), locale) }}: <a :href="licenceOf('kohaku').link" target="_blank" rel="noopener noreferrer" class="text-inherit underline">{{ licenceOf("kohaku").name }}</a></template
      >
    </p>
    <button v-if="mine" type="button" class="self-start kt-text-caption" :class="LINK" data-test="look-choice-remove" @click="remove">{{ t("gems.look.remove", { name: mine.name }) }}</button>
    <OwnLook v-if="making" @close="making = false" @made="take" />
  </div>
</template>

<script setup>
import { computed, ref } from "vue"
import { ElMessage, ElMessageBox } from "element-plus"

import { LINK } from "@/design/settings/formText"
import { useGemsStore } from "@/state/gems/gems"
import { looksAPI } from "@/features/looks/own/api"
import OwnLook from "@/features/looks/own/OwnLook.vue"
import { allLooks, lookName, lookOf } from "@/features/looks/store/catalog"
import { BY, licenceOf } from "@/features/looks/store/licence"
import { loadMade, madeLimits, madeLooks } from "@/features/looks/store/madeLooks"
import { apiErrorDetail } from "@/platform/api/apiErrors"
import { useI18n } from "@/platform/i18n/i18n"
import { useLocaleStore } from "@/platform/i18n/locale"
import "@/platform/i18n/gemsTexts"

/**
 * The looks a creature or a Gems can have: KT's own, those the user has made, and the way to
 * make one. With `random` an empty choice stands first, for one that KT picks.
 */
defineProps({ random: { type: Boolean, default: false } })
const emit = defineEmits([
  // The chosen look was deleted.
  "removed",
])
const chosen = defineModel({ type: String, required: true })
const { t } = useI18n()
const locale = computed(() => useLocaleStore().locale)
const looks = computed(allLooks)
const made = computed(madeLooks)
const mine = computed(() => made.value.find((look) => look.id === chosen.value))
const making = ref(false)

function take(id) {
  making.value = false
  chosen.value = id
}

async function remove() {
  const { id, name } = mine.value
  try {
    await ElMessageBox.confirm(t("gems.look.removeQuestion", { name }), t("common.delete"), { type: "warning", confirmButtonText: t("common.delete"), cancelButtonText: t("common.cancel") })
  } catch {
    return
  }
  try {
    const { gems: changed } = await looksAPI.remove(id)
    for (const [gem, look] of Object.entries(changed)) useGemsStore().put({ id: gem, look })
  } catch (error) {
    // Deleted on another page meanwhile.
    if (error?.response?.status !== 404) return ElMessage.error(apiErrorDetail(error))
  }
  await loadMade()
  if (chosen.value === id) emit("removed")
}
</script>

<style scoped>
.look-choice {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(5.25rem, 1fr));
  gap: 0.375rem;
}
.look-choice__one {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 0.125rem;
  min-width: 0;
  padding: 0.375rem 0.25rem;
  border: 1px solid transparent;
  border-radius: 0.75rem;
  background: transparent;
  color: inherit;
  font: inherit;
  font-size: var(--kt-fs-caption);
  cursor: pointer;
}
.look-choice__one:hover {
  background: color-mix(in srgb, currentColor 7%, transparent);
}
.look-choice__one.is-chosen {
  border-color: var(--kg-mark-iolite, var(--kg-ink-iolite));
  background: color-mix(in srgb, var(--kg-ink-iolite) 14%, transparent);
}
.look-choice__one img {
  width: 4rem;
  height: 4rem;
}
.look-choice__one > span {
  max-width: 100%;
  overflow: hidden;
  overflow-wrap: anywhere;
  text-align: center;
  unicode-bidi: plaintext;
}
.look-choice__one > .look-choice__sign {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 4rem;
  height: 4rem;
  font-size: 1.5rem;
  opacity: 0.7;
}
</style>
