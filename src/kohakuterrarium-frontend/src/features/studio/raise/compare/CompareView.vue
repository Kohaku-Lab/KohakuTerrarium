<template>
  <div ref="body" class="h-full min-h-0 flex flex-col" data-test="raise-compare">
    <div class="kt-pane shrink-0 min-h-12 px-3 py-1.5 flex items-center gap-3 min-w-0">
      <h2 class="m-0 shrink-0 kt-text-body font-semibold text-warm-800 dark:text-warm-100">{{ t("raise.compare.title") }}</h2>
      <p class="m-0 flex-1 min-w-0 truncate kt-text-caption text-warm-500" :title="note" data-test="raise-compare-note">{{ note }}</p>
      <KButton class="shrink-0" variant="ghost" icon="i-carbon-close" :disabled="busy" data-test="raise-compare-leave" @click="raised.endComparison()">{{ t("raise.compare.leave") }}</KButton>
    </div>
    <p v-if="raised.errors.trial" class="m-0 shrink-0 px-4 py-2 kt-text-caption text-coral [overflow-wrap:anywhere]" role="alert">{{ raised.errors.trial }}</p>
    <div v-if="narrow" class="kt-v2-line shrink-0 px-3 py-2 border-b">
      <Segments v-model="shown" :options="tabs" :label="t('raise.compare.which')" test-id="raise-compare-tab" class="!w-full [&>button]:flex-1">
        <template #after="{ option }"><SideMark :mark="markOf(sideOf[option.id])" /></template>
      </Segments>
    </div>
    <div class="kt-v2-line shrink-0 flex border-y">
      <CompareSide v-for="place in PLACES" v-show="!narrow || shown === place" :key="place" class="flex-1" :class="{ 'kt-v2-line border-l': !narrow && place === 'right' }" :place="place" :side="sideOf[place]" :other="sideOf[OTHER[place]].generation" :generations="generations" :busy="busy" @choose="choose(place, $event)" @keep="keep(place)" />
    </div>
    <div v-if="ended" class="kt-v2-line shrink-0 border-b px-4 py-2 flex items-center gap-3">
      <p class="m-0 min-w-0 kt-text-caption text-warm-500">{{ t("raise.compare.ended") }}</p>
      <KButton class="shrink-0" variant="secondary" size="sm" :disabled="busy" @click="raised.compare(sideOf.left.generation, sideOf.right.generation)">{{ t("raise.compare.again") }}</KButton>
    </div>
    <div ref="scroller" class="compare-scroller relative flex-1 min-h-0 overflow-y-auto" tabindex="-1">
      <div class="kt-conversation-host relative min-h-full grid content-start" :class="narrow ? 'grid-cols-1' : 'grid-cols-2'">
        <span v-if="!narrow && questions.length" class="kt-v2-line absolute inset-y-0 left-1/2 border-l" aria-hidden="true" />
        <h3 v-for="(question, at) in questions" :key="at" class="compare-question relative m-0 px-4 py-2 font-medium kt-text-body whitespace-pre-wrap [overflow-wrap:anywhere]" :class="{ 'mt-1': at > 0 }" :style="{ gridRow: rowOf(at), gridColumn: '1 / -1' }" data-test="raise-compare-question">{{ question }}</h3>
        <template v-for="(place, index) in PLACES" :key="`${place}:${sideOf[place].session_id}`">
          <CompareAnswers v-if="sideOf[place].session_id" v-show="!narrow || shown === place" :visible="!narrow || shown === place" :session-id="sideOf[place].session_id" :column="narrow ? 1 : index + 1" :data-test="`raise-compare-answers-${place}`" @questions="asked[place] = $event" />
        </template>
      </div>
      <p v-if="!questions.length" class="m-0 absolute inset-0 px-6 flex items-center justify-center text-center kt-text-body text-warm-500">{{ t("raise.compare.silent") }}</p>
    </div>
    <div class="kt-v2-line shrink-0 border-t px-4 py-3">
      <div class="mx-auto w-full max-w-3xl flex flex-col gap-2">
        <div v-if="said.length" class="flex flex-wrap items-center gap-1.5 [@media(pointer:coarse)]:gap-3" role="group" :aria-label="t('raise.compare.said')">
          <button v-if="said.length > 1" type="button" class="kt-choice shrink-0" :disabled="resting" data-test="raise-compare-all" @click="say(said)"><span class="i-carbon-renew mr-1" aria-hidden="true" />{{ t("raise.compare.all") }}</button>
          <button v-for="one in said" :key="one" type="button" class="kt-choice min-w-0 max-w-72" :title="one" :disabled="resting" data-test="raise-compare-said" @click="say([one])">
            <span class="truncate">{{ one }}</span>
          </button>
        </div>
        <SayBox v-model="text" :placeholder="t('raise.compare.placeholder')" :busy="busy" @send="sayText" />
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed, nextTick, reactive, ref, watch } from "vue"
import { ElMessage } from "element-plus"

import Segments from "@/design/choice/Segments.vue"
import { useNarrow } from "@/design/split/useNarrow"
import { raiseAPI } from "@/features/studio/store/api"
import KButton from "@/features/studio/common/KButton.vue"
import CompareAnswers from "@/features/studio/raise/compare/CompareAnswers.vue"
import CompareSide from "@/features/studio/raise/compare/CompareSide.vue"
import { rowOf } from "@/features/studio/raise/compare/grid"
import SideMark from "@/features/studio/design/frame/SideMark.vue"
import SayBox from "@/features/studio/raise/talk/SayBox.vue"
import { useI18n } from "@/platform/i18n/i18n"

/** Two generations of a creature: every message stands once, both answers beside each other below it, until one is kept or the user leaves. */
const props = defineProps({
  /** The folder of the creature. */
  name: { type: String, required: true },
  /** Of `useRaised`; its state has `compared`. */
  raised: { type: Object, required: true },
})

const PLACES = ["left", "right"]
const OTHER = { left: "right", right: "left" }
/** Narrower than this (rem) the two are tabs. */
const NARROW = 46
/** How many messages are offered to be asked again. */
const SAID = 5

const { t } = useI18n()
const body = ref(null)
const narrow = useNarrow(body, NARROW)
const shown = ref("left")
const text = ref("")
const generations = ref([])
const said = ref([])

const compared = computed(() => props.raised.state.value.compared)
const sideOf = computed(() => ({ left: compared.value.sides[0], right: compared.value.sides[1] }))
const busy = computed(() => props.raised.busy.value)
const resting = computed(() => busy.value || compared.value.sides.some((side) => side.busy))
const note = computed(() => (compared.value.copied ? t("raise.compare.apart") : t("raise.compare.same", { folder: compared.value.works_in })))
const tabs = computed(() => [
  { id: "left", label: t("raise.compare.left") },
  { id: "right", label: t("raise.compare.right") },
])
const ended = computed(() => compared.value.sides.some((side) => !side.session_id))
const markOf = (side) => (side.asks ? "asks" : side.busy ? "busy" : "")

// What was said on each side; one of them may be a message behind.
const asked = reactive({ left: [], right: [] })
const questions = computed(() => (asked.left.length > asked.right.length ? asked.left : asked.right))
watch(
  () => compared.value.sides.map((side) => side.session_id).join(),
  () => Object.assign(asked, { left: [], right: [] }),
)

const scroller = ref(null)
// The first of the messages just sent, which comes to the top when it is there.
let next = -1
watch(
  () => questions.value.length,
  async (count) => {
    if (next < 0 || count <= next) return
    const at = next
    next = -1
    await nextTick()
    scroller.value?.querySelectorAll(".compare-question")[at]?.scrollIntoView({ block: "start" })
  },
)

watch(
  () => compared.value.sides.map((side) => side.generation).join(),
  async () => {
    const found = await raiseAPI.generations(props.name).catch(() => null)
    if (!found) return
    // After going back the older one is the present one too; it stands there once.
    const present = found.generations.find((one) => one.now)
    generations.value = found.generations.filter((one) => one === present || !one.now)
    said.value = found.said
  },
  { immediate: true },
)

async function say(messages) {
  next = questions.value.length
  await props.raised.sayToBoth(messages)
  if (props.raised.errors.trial) return false
  said.value = [...said.value.filter((one) => !messages.includes(one)), ...messages].slice(-SAID)
  return true
}

async function sayText() {
  if (await say([text.value.trim()])) text.value = ""
}

function choose(place, generation) {
  const chosen = { left: sideOf.value.left.generation, right: sideOf.value.right.generation, [place]: generation }
  void props.raised.compare(chosen.left, chosen.right)
}

/** The present one is kept by leaving; for another the creature goes back to it. */
async function keep(place) {
  const { generation } = sideOf.value[place]
  const isNow = generations.value.find((one) => one.id === generation)?.now
  if (isNow) return props.raised.endComparison()
  await props.raised.goBack(generation)
  if (!props.raised.errors.trial) ElMessage.success(t("raise.compare.kept"))
}
</script>

<style scoped>
.compare-scroller {
  container-type: size;
  --kt-card-room: calc(100cqh - 4rem);
}
.compare-question {
  color: var(--kt-conversation-text);
  background: var(--kt-conversation-surface);
}
</style>
