<template>
  <div class="flex flex-col gap-4">
    <label class="flex flex-col gap-1.5">
      <span :class="LABEL">{{ t("gems.setup.name") }}</span>
      <el-input v-model="draft.name" maxlength="40" data-test="gem-name" />
    </label>
    <div v-if="looksShown" class="flex flex-col gap-1.5">
      <span :class="LABEL">{{ t("looks.pick") }}</span>
      <LookChoice v-model="draft.look" @removed="chooseFree(looks)" />
    </div>
  </div>
</template>

<script setup>
import { computed, watch } from "vue"

import { LABEL } from "@/features/gems/setup/words"
import { useGemsStore } from "@/features/gems/store/gems"
import LookChoice from "@/features/looks/choose/LookChoice.vue"
import { allLooks } from "@/features/looks/store/catalog"
import { looksShown } from "@/features/looks/store/shown"
import { useI18n } from "@/platform/i18n/i18n"

/**
 * Who the Gem is: its name and its look. A new one starts with a look that no other Gems has,
 * the one it is named after when there is one.
 */
const draft = defineModel("draft", { type: Object, required: true })
const { t } = useI18n()
const gems = useGemsStore()
const looks = computed(allLooks)

watch(
  looks,
  (all) => {
    if (looksShown.value && !draft.value.look && all.length) chooseFree(all)
  },
  { immediate: true },
)

function chooseFree(all) {
  const taken = new Set(gems.gems.map((gem) => gem.look))
  const given = all.filter((look) => look.given !== false)
  const free = given.filter((look) => !taken.has(look.id))
  const from = free.length ? free : given
  const called = from.find((look) => look.name.en === draft.value.name)
  draft.value.look = (called || from[Math.floor(Math.random() * from.length)]).id
}
</script>
