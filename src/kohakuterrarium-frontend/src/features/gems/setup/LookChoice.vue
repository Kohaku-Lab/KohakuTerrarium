<template>
  <div v-if="looksShown" class="flex flex-col gap-1.5">
    <span id="gem-look" :class="LABEL">{{ t("looks.pick") }}</span>
    <div class="look-choice" role="radiogroup" aria-labelledby="gem-look" data-test="gem-look">
      <button v-for="look in [...looks, ...made]" :key="look.id" type="button" role="radio" :aria-checked="look.id === chosen" :aria-label="lookName(look, locale)" :title="lookName(look, locale)" class="look-choice__one" :class="{ 'is-chosen': look.id === chosen }" :data-test="`gem-look-${look.id}`" @click="chosen = look.id">
        <img :src="look.files.still || undefined" alt="" draggable="false" data-kt-decor loading="lazy" />
        <span>{{ lookName(look, locale) }}</span>
      </button>
      <button v-if="madeLimits()" type="button" class="look-choice__one" data-test="gem-look-own" @click="making = true">
        <span class="look-choice__add"><span class="i-carbon-add" /></span>
        <span>{{ t("gems.look.own") }}</span>
      </button>
    </div>
    <button v-if="mine" type="button" class="self-start kt-text-caption" :class="LINK" data-test="gem-look-remove" @click="remove">{{ t("gems.look.remove", { name: mine.name }) }}</button>
    <OwnLook v-if="making" @close="making = false" @made="take" />
  </div>
</template>

<script setup>
import { computed, ref, watch } from "vue"
import { ElMessage, ElMessageBox } from "element-plus"

import { LABEL, LINK } from "@/features/gems/setup/words"
import { useGemsStore } from "@/features/gems/store/gems"
import { looksAPI } from "@/features/looks/own/api"
import OwnLook from "@/features/looks/own/OwnLook.vue"
import { allLooks, lookName } from "@/features/looks/store/catalog"
import { loadMade, madeLimits, madeLooks } from "@/features/looks/store/madeLooks"
import { looksShown } from "@/features/looks/store/shown"
import { apiErrorDetail } from "@/platform/api/apiErrors"
import { useI18n } from "@/platform/i18n/i18n"
import { useLocaleStore } from "@/platform/i18n/locale"

/**
 * The looks a Gems can have: KT's own, those the user has made, and the way to make one.
 * A new Gems starts with one that no other has, the one it is named after when there is one.
 */
const props = defineProps({ name: { type: String, default: "" } })
const chosen = defineModel({ type: String, required: true })
const { t } = useI18n()
const gems = useGemsStore()
const locale = computed(() => useLocaleStore().locale)
const looks = computed(allLooks)
const made = computed(madeLooks)
const mine = computed(() => made.value.find((look) => look.id === chosen.value))
const making = ref(false)

watch(
  looks,
  (all) => {
    if (!chosen.value && all.length) chooseFree(all)
  },
  { immediate: true },
)

function chooseFree(all) {
  const taken = new Set(gems.gems.map((gem) => gem.look))
  const given = all.filter((look) => look.given !== false)
  const free = given.filter((look) => !taken.has(look.id))
  const from = free.length ? free : given
  const called = from.find((look) => look.name.en === props.name)
  chosen.value = (called || from[Math.floor(Math.random() * from.length)]).id
}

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
    for (const [gem, look] of Object.entries(changed)) gems.put({ id: gem, look })
  } catch (error) {
    // Deleted on another page meanwhile.
    if (error?.response?.status !== 404) return ElMessage.error(apiErrorDetail(error))
  }
  await loadMade()
  if (chosen.value === id) chooseFree(looks.value)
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
  text-overflow: ellipsis;
  unicode-bidi: plaintext;
  white-space: nowrap;
}
.look-choice__one > .look-choice__add {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 4rem;
  height: 4rem;
  font-size: 1.5rem;
  opacity: 0.7;
}
</style>
