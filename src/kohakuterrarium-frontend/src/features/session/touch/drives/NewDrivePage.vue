<template>
  <TouchPage :title="t('touch.drive.new')" test-id="drive-new-page" @back="$emit('back')">
    <form class="pb-[max(1.5rem,env(safe-area-inset-bottom))]" @submit.prevent="create">
      <template v-if="kinds.length > 1">
        <span :class="LABEL">{{ words.t("field.kind") }}</span>
        <Segments v-model="form.kind" class="mx-4" :options="kinds.map((kind) => ({ id: kind, label: words.kind(kind) }))" :label="words.t('field.kind')" test-id="drive-kind" />
      </template>
      <label :class="LABEL" :for="`${uid}-what`">{{ words.t(isGoal ? "edit.objective" : "field.title") }}</label>
      <textarea :id="`${uid}-what`" ref="whatEl" v-model="form.what" rows="3" :class="FIELD" :placeholder="words.t(isGoal ? 'edit.objectiveHint' : 'edit.titleHint')" data-test="drive-what" />
      <ChipRow :title="t('touch.new.who')" :chips="who" :picked="form.creatureId" :empty="words.t('edit.noCreatures')" test-id="drive-who" @pick="(chip) => (form.creatureId = chip.key)" />

      <div v-if="isGoal" class="kt-v2-line mt-3 border-b">
        <label v-for="option in ['goesOn', 'confirm']" :key="option" :class="ROW">
          <span class="flex-1 min-w-0">
            {{ t(`touch.drive.${option}`) }}<span class="block text-[13px] leading-[18px] text-warm-600 dark:text-warm-400">{{ t(`touch.drive.${option}.${form[option] ? "on" : "off"}`) }}</span>
          </span>
          <input v-model="form[option]" type="checkbox" class="w-5 h-5 shrink-0 accent-iolite" :data-test="`drive-${option}`" />
        </label>
      </div>

      <button type="button" :class="[ROW, isGoal ? '' : 'mt-3', '!text-warm-600 dark:!text-warm-400']" :aria-expanded="more" data-test="drive-more" @click="more = !more"><span class="i-carbon-chevron-right w-5 shrink-0 transition-transform" :class="{ 'rotate-90': more }" />{{ t("touch.drive.more") }}</button>
      <template v-if="more && isGoal">
        <label :class="LABEL" :for="`${uid}-criteria`">{{ words.t("edit.criteria") }}</label>
        <textarea :id="`${uid}-criteria`" v-model="form.criteria" rows="2" :class="FIELD" data-test="drive-criteria" />
        <label :class="LABEL" :for="`${uid}-constraints`">{{ words.t("edit.constraints") }}</label>
        <textarea :id="`${uid}-constraints`" v-model="form.constraints" rows="2" :class="FIELD" />
        <label :class="LABEL" :for="`${uid}-turns`">{{ words.t("edit.maxTurns") }}</label>
        <input :id="`${uid}-turns`" v-model.number="form.maxTurns" type="number" inputmode="numeric" min="1" :class="FIELD" data-test="drive-turns" />
        <p class="px-4 pt-1 text-[13px] text-warm-600 dark:text-warm-400">{{ words.t("edit.budgetHint") }}</p>
      </template>
      <template v-else-if="more">
        <label :class="LABEL" :for="`${uid}-spec`">{{ words.t("edit.spec") }}</label>
        <textarea :id="`${uid}-spec`" v-model="form.spec" rows="5" autocapitalize="off" autocorrect="off" spellcheck="false" :class="[FIELD, '!font-mono']" data-test="drive-spec" />
        <p v-if="badSpec" class="px-4 pt-1 text-sm text-coral-shadow dark:text-coral-light" role="alert">{{ words.t("edit.invalidJson", { label: words.t("section.spec") }) }}</p>
      </template>

      <div class="px-4 pt-4">
        <button type="submit" class="w-full min-h-12 rounded-xl bg-iolite text-white text-base font-medium disabled:opacity-40" :disabled="!request || actions.saving.value" data-test="drive-create">{{ words.t("edit.create") }}</button>
      </div>
    </form>
  </TouchPage>
</template>

<script setup>
import { computed, nextTick, onMounted, reactive, ref, useId } from "vue"

import Segments from "@/design/choice/Segments.vue"
import { useSessionV2 } from "@/features/session/model/sessionContext"
import { useSessionDrives } from "@/features/session/model/useSessionDrives"
import { focusedCreature } from "@/features/session/model/widgets/widgetData"
import { driveRequest, readSpec } from "@/features/session/touch/drives/newDrive"
import ChipRow from "@/features/shell/newSession/touch/ChipRow.vue"
import TouchPage from "@/features/shell/touch/TouchPage.vue"
import { useDriveActions } from "@/features/drives/store/useDriveActions"
import { useDriveText } from "@/features/drives/store/useDriveText"
import { useI18n } from "@/platform/i18n/i18n"

/** The form for a new drive of one of `payload.kinds`: what to reach and who does it; the rest has a usual value. The new drive opens in its place. */
const props = defineProps({ payload: { type: Object, required: true } })
defineEmits(["back"])

const LABEL = "block px-4 pt-4 pb-1.5 text-xs font-semibold tracking-[0.05em] text-warm-600 dark:text-warm-400"
const FIELD = "kt-v2-canvas kt-v2-edge block font-sans w-[calc(100%-2rem)] mx-4 min-h-11 px-3 py-2.5 border rounded-xl text-base text-warm-800 dark:text-warm-100 placeholder:text-warm-500 focus:outline-none focus:border-iolite"
const ROW = "kt-v2-line w-full min-h-[52px] flex items-center gap-3 px-4 py-2 border-x-0 border-b-0 border-t text-left text-[15.5px] text-warm-800 dark:text-warm-100"
const NOBODY = ""

const ctx = useSessionV2()
const { t } = useI18n()
const words = useDriveText()
const { store } = useSessionDrives(ctx)
const actions = useDriveActions(store, { sessionId: ctx.sessionId })
const uid = useId()
const whatEl = ref(null)
const more = ref(false)

const kinds = computed(() => props.payload.kinds)
const creatures = computed(() => ctx.instance.value?.creatures || [])
const focused = focusedCreature(ctx.instance.value, ctx.chat.activeTab, ctx.chat._rootSourceName)
const first = creatures.value.find((c) => c.name === focused) || creatures.value[0]
const form = reactive({ kind: kinds.value[0], what: "", creatureId: first?.creature_id || NOBODY, goesOn: false, confirm: false, criteria: "", constraints: "", maxTurns: "", spec: "{}" })

const isGoal = computed(() => form.kind === "goal")
const who = computed(() => [...creatures.value.map((c) => ({ key: c.creature_id, label: c.name, icon: "i-carbon-bot" })), ...(isGoal.value ? [] : [{ key: NOBODY, label: t("touch.drive.nobody"), icon: "i-carbon-unlink" }])])
const badSpec = computed(() => !isGoal.value && !readSpec(form.spec))
const request = computed(() => driveRequest(form))

async function create() {
  if (!request.value || actions.saving.value) return
  const known = new Set(store.order)
  if (!(await actions.onCreate(request.value))) return
  const driveId = store.order.find((id) => !known.has(id))
  ctx.closeSide()
  if (driveId) ctx.openSide("drive", { driveId })
}

onMounted(async () => {
  await nextTick()
  whatEl.value?.focus()
})
</script>
