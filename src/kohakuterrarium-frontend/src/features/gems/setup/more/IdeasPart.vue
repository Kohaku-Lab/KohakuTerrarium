<template>
  <div class="flex flex-col gap-1.5" role="radiogroup" :aria-label="t('gems.setup.ideas')">
    <span :class="LABEL">{{ t("gems.setup.ideas") }}</span>
    <ChoiceRow v-for="way in ['branch', 'in_place']" :key="way" :picked="draft.settings.own_ideas === way" :title="ideas(way)" :data-test="`gem-ideas-${way}`" @pick="draft.settings.own_ideas = way" />
    <span :class="HINT">{{ t("gems.setup.ideasHint") }}</span>
  </div>
</template>

<script setup>
import { branchOf } from "@/features/gems/model/draft"
import ChoiceRow from "@/features/gems/setup/ChoiceRow.vue"
import { HINT, LABEL } from "@/features/gems/setup/words"
import { useI18n } from "@/platform/i18n/i18n"

/** Where the changes go that the Gem thought of itself. */
const props = defineProps({
  // Whether a project here is in a git folder: only then is there a branch to speak of.
  git: { type: Boolean, default: false },
})
const draft = defineModel("draft", { type: Object, required: true })
const { t } = useI18n()

/** The branch is named after the Gem, so it shows once the Gem has a name. */
function ideas(way) {
  const branch = branchOf(draft.value.name)
  if (way === "branch" && !props.git) return t("gems.setup.ideas.beside")
  if (way !== "branch" || !branch) return t(`gems.setup.ideas.${way}`)
  return t("gems.setup.ideas.branchNamed", { branch })
}
</script>
