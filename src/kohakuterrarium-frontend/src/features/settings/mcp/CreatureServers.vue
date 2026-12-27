<template>
  <div class="flex flex-col" :class="narrow ? 'gap-2' : 'gap-4'" data-test="creature-servers">
    <p v-if="!narrow" class="m-0 kt-text-caption text-warm-500 leading-relaxed">{{ t("settings.mcp.ofOneHint") }}</p>
    <p v-if="!servers.length" class="m-0 kt-text-body text-warm-500">{{ t("settings.mcp.ofOneNone") }}</p>
    <div v-else :class="!narrow && 'kt-v2-card divide-y divide-[var(--v2-line)] overflow-hidden'">
      <div v-for="server in servers" :key="server.name" class="flex items-start gap-3" :class="narrow ? 'py-1.5' : 'px-4 py-3'" data-test="creature-server" :data-server="server.name">
        <div class="flex-1 min-w-0">
          <div class="flex flex-wrap items-baseline gap-x-2 gap-y-0.5">
            <span class="kt-text-body font-mono [overflow-wrap:anywhere]" :class="server.enabled ? 'text-warm-800 dark:text-warm-100' : 'text-warm-500'">{{ server.name }}</span>
            <WhoseMenu :name="server.name" :source="server.source" :options="answered ? choices.for_whom : FOR_WHOM" :studio="Boolean(choices.studio)" :busy="busy || moving || !answered" @move="(to) => move(server, to)" @studio="openCreatureInStudio({ workspace: PROJECT_REF, name: choices.studio })" />
          </div>
          <p v-if="!server.enabled" class="m-0 mt-0.5 kt-text-caption text-warm-500">{{ t("settings.modules.off") }}</p>
          <p v-else-if="server.status === 'waiting'" class="m-0 mt-0.5 kt-text-caption text-warm-500">{{ t("settings.mcp.waiting") }}</p>
          <McpTry v-else class="mt-0.5" :result="resultOf(server)" :program="server.transport === 'stdio'" :help="server.source === 'everyone'" />
          <div v-if="server.status === 'failed' || isOurs(server)" class="mt-1.5 flex gap-2">
            <KButton v-if="server.status === 'failed'" size="sm" variant="ghost" icon="i-carbon-renew" :disabled="busy" data-test="server-again" @click="$emit('toggle', server, true)">{{ t("settings.mcp.again") }}</KButton>
            <KButton v-if="isOurs(server)" size="sm" variant="ghost" icon="i-carbon-trash-can" :disabled="busy" data-test="server-remove" @click="remove(server)">{{ t("common.remove") }}</KButton>
          </div>
        </div>
        <el-switch class="shrink-0" :size="narrow ? 'small' : undefined" :model-value="server.enabled" :loading="toggling === `mcp:${server.name}`" :disabled="busy" :aria-label="server.name" @change="$emit('toggle', server, $event)" />
      </div>
    </div>
    <p v-if="error" class="m-0 kt-text-caption text-coral" role="alert">{{ error }}</p>
    <div v-if="!adding">
      <KButton size="sm" :variant="narrow ? 'ghost' : 'secondary'" icon="i-carbon-add" data-test="add-for-one-open" @click="adding = true">{{ t("settings.mcp.addOne") }}</KButton>
    </div>
    <div v-else :class="!narrow && 'kt-v2-card p-4'" data-test="add-for-one">
      <div class="mb-2 flex items-center">
        <h3 class="m-0 kt-text-body font-medium text-warm-800 dark:text-warm-100">{{ t("settings.mcp.addOne") }}</h3>
        <KButton size="sm" variant="ghost" icon="i-carbon-close" class="ml-auto" :aria-label="t('common.close')" @click="adding = false" />
      </div>
      <McpPaste :names="names" :read="(text) => creatureServersAPI.read(sessionId, creatureId, text)" :save="add"><ForWhom v-model="whose" :options="choices.for_whom" /></McpPaste>
    </div>
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from "vue"

import ForWhom from "./ForWhom.vue"
import McpPaste from "./McpPaste.vue"
import McpTry from "./McpTry.vue"
import { FOR_WHOM } from "./whose"
import WhoseMenu from "./WhoseMenu.vue"

import KButton from "@/design/ActionButton.vue"
import { creatureServersAPI } from "@/platform/api/api"
import { apiErrorDetail } from "@/platform/api/apiErrors"
import { useI18n } from "@/platform/i18n/i18n"
import { openCreatureInStudio } from "@/state/tabs/studioDoor"
import { PROJECT_REF } from "@/state/tabs/useStudioRoute"

/** The MCP servers of one live creature: for whom each is and how it stands, a switch, and adding one. */
const props = defineProps({
  sessionId: { type: String, required: true },
  creatureId: { type: String, required: true },
  /** Its modules of the type `mcp`. */
  servers: { type: Array, required: true },
  busy: { type: Boolean, default: false },
  /** The key of the module that is being switched. */
  toggling: { type: String, default: "" },
  /** In a column beside something else, or on a phone. */
  narrow: { type: Boolean, default: false },
})
/** `look`: the servers may stand otherwise by now. */
const emit = defineEmits(["toggle", "look"])

const LOOK_AGAIN_MS = 1500

const { t } = useI18n()
const error = ref("")
const adding = ref(false)
const moving = ref(false)
/** For whom the next one is. */
const whose = ref(FOR_WHOM[0])
/** What the server lets this user choose; before it answers, what is always there. */
const choices = ref({ for_whom: FOR_WHOM.slice(0, 2), studio: null })
const answered = ref(false)
/** Whether this list is the only one it is in. */
const isOurs = ({ source }) => source === "creature" || source === "session"
const names = computed(() => props.servers.map((one) => one.name))

const resultOf = ({ status, tools, error }) => ({
  busy: status === "connecting",
  ok: status === "connected",
  tool_count: tools.length,
  tools,
  error,
})

async function add(servers) {
  await creatureServersAPI.add(props.sessionId, props.creatureId, servers, whose.value)
  error.value = ""
  adding.value = false
  whose.value = FOR_WHOM[0]
  emit("look")
}

async function move({ name, source }, to) {
  error.value = ""
  moving.value = true
  try {
    await creatureServersAPI.move(props.sessionId, props.creatureId, name, source, to)
  } catch (err) {
    error.value = apiErrorDetail(err)
  } finally {
    moving.value = false
  }
  emit("look")
}

async function remove({ name, source }) {
  error.value = ""
  try {
    await creatureServersAPI.remove(props.sessionId, props.creatureId, name, source)
  } catch (err) {
    error.value = apiErrorDetail(err)
  }
  emit("look")
}

onMounted(async () => {
  try {
    choices.value = await creatureServersAPI.choices(props.sessionId, props.creatureId)
  } catch {
    // The two that need nothing from the server stay.
  }
  answered.value = true
})

/** One that connects is looked at until it answered. */
let timer = 0
watch(
  () => props.servers,
  (servers) => {
    clearTimeout(timer)
    if (servers.some((one) => one.status === "connecting")) timer = setTimeout(again, LOOK_AGAIN_MS)
  },
  { immediate: true },
)
function again() {
  emit("look")
  timer = setTimeout(again, LOOK_AGAIN_MS)
}
onBeforeUnmount(() => clearTimeout(timer))
</script>
