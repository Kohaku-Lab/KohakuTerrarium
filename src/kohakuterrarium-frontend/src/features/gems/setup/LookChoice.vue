<template>
  <div v-if="looksShown" class="flex flex-col gap-1.5">
    <span id="gem-look" :class="LABEL">{{ t("looks.pick") }}</span>
    <div class="look-choice" role="radiogroup" aria-labelledby="gem-look" data-test="gem-look">
      <button v-for="look in looks" :key="look.id" type="button" role="radio" :aria-checked="look.id === chosen" :aria-label="lookName(look, locale)" :title="lookName(look, locale)" class="look-choice__one" :class="{ 'is-chosen': look.id === chosen }" :data-test="`gem-look-${look.id}`" @click="chosen = look.id">
        <img :src="look.files.still" alt="" draggable="false" loading="lazy" />
        <span>{{ lookName(look, locale) }}</span>
      </button>
    </div>
  </div>
</template>

<script setup>
import { computed, watch } from "vue"

import { LABEL } from "@/features/gems/setup/words"
import { useGemsStore } from "@/features/gems/store/gems"
import { allLooks, lookName } from "@/features/looks/store/catalog"
import { looksShown } from "@/features/looks/store/shown"
import { useI18n } from "@/platform/i18n/i18n"
import { useLocaleStore } from "@/platform/i18n/locale"

/** The looks a Gems can have; a new one starts with one that no other has, the one it is named after when there is one. */
const props = defineProps({ name: { type: String, default: "" } })
const chosen = defineModel({ type: String, required: true })
const { t } = useI18n()
const gems = useGemsStore()
const locale = computed(() => useLocaleStore().locale)
const looks = computed(allLooks)

watch(
  looks,
  (all) => {
    if (chosen.value || !all.length) return
    const taken = new Set(gems.gems.map((gem) => gem.look))
    const given = all.filter((look) => look.given !== false)
    const free = given.filter((look) => !taken.has(look.id))
    const from = free.length ? free : given
    const called = from.find((look) => look.name.en === props.name)
    chosen.value = (called || from[Math.floor(Math.random() * from.length)]).id
  },
  { immediate: true },
)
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
.look-choice__one span {
  max-width: 100%;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
</style>
