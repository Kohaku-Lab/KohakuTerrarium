<template>
  <SettingsGroup data-place="agents-add" :title="t('remote.agents.add.title')" data-test="add-agent">
    <SettingsRow v-if="!adding && !isTunnel" :title="t('remote.agents.add.more')" :hint="t('remote.agents.add.moreHint')">
      <KButton size="sm" :disabled="remote.busy" data-control="agents.add" data-action="add-agent" @click="begin">{{ t("remote.agents.add.do") }}</KButton>
    </SettingsRow>
    <div v-else class="px-4 py-3 flex flex-col gap-3">
      <template v-if="open.length > 1">
        <AddressChoice v-model="way" :ways="open.map((one) => one.way)" />
        <CommandLine :command="at.address" data-chosen-address />
      </template>
      <div v-if="!isTunnel" class="flex self-start rounded-lg bg-warm-200/60 dark:bg-warm-800/70 p-0.5" role="tablist">
        <button v-for="one in CLIENTS" :key="one" type="button" role="tab" :aria-selected="client === one" class="h-7 px-3 rounded-md border-none cursor-pointer kt-text-caption" :class="client === one ? 'bg-white dark:bg-warm-950 text-warm-800 dark:text-warm-100 shadow-sm' : 'bg-transparent text-warm-500 hover:text-warm-800 dark:hover:text-warm-200'" :data-client="one" @click="client = one">{{ one === "other" ? t("remote.agents.client.other") : NAMES[one] }}</button>
      </div>
      <template v-if="shown === 'other'">
        <p class="kt-text-body text-warm-700 dark:text-warm-200">{{ t("remote.agents.other.signs") }}</p>
        <div class="flex flex-col gap-1">
          <p class="kt-text-caption text-warm-500">Claude Code</p>
          <CommandLine :command="`claude mcp add --transport http kt ${at.address}`" />
        </div>
        <div class="flex flex-col gap-2 pt-1">
          <p class="kt-text-body text-warm-700 dark:text-warm-200">{{ t("remote.agents.other.key") }}</p>
          <template v-if="made">
            <CommandLine :command="made" data-test="key-address" />
            <p class="kt-text-caption text-warm-500">{{ t("remote.agents.key.keep") }}</p>
          </template>
          <form v-else class="flex items-center gap-2 max-w-md" @submit.prevent="make">
            <el-input v-model="name" size="small" class="flex-1" :placeholder="t('remote.agents.key.name')" :aria-label="t('remote.agents.key.name')" autocomplete="off" data-field="key-name" />
            <KButton size="sm" type="submit" :disabled="making" data-action="make-key">{{ t("remote.agents.key.make") }}</KButton>
          </form>
        </div>
      </template>
      <template v-else>
        <ol class="m-0 pl-5 flex flex-col gap-1.5 kt-text-body text-warm-700 dark:text-warm-200">
          <li v-for="n in STEPS[shown]" :key="n">
            <template v-for="(part, i) in stepParts(n)" :key="i"
              ><a v-if="part === SITES[shown]" :href="`https://${part}`" target="_blank" rel="noopener noreferrer" class="text-iolite dark:text-iolite-light">{{ part }}</a
              ><template v-else>{{ part }}</template></template
            >
          </li>
        </ol>
        <p v-if="shown !== 'claude'" class="kt-text-caption text-warm-500" data-plans>{{ t("remote.agents.chatgpt.plans") }}</p>
        <p v-if="expected" class="flex items-center gap-2 kt-text-caption text-warm-500" role="status" data-expected><span class="i-carbon-circle-dash animate-spin shrink-0" />{{ t("remote.agents.add.waits", { time: expected }) }}</p>
      </template>
    </div>
  </SettingsGroup>
</template>

<script setup>
import { computed, ref, watch } from "vue"

import KButton from "@/design/ActionButton.vue"
import CommandLine from "@/features/accounts/hosts/fields/CommandLine.vue"
import AddressChoice from "@/features/settings/remote/AddressChoice.vue"
import { remoteAgentsAPI } from "@/state/remote/api"
import { openNow } from "@/state/remote/openings"
import { useRemoteAccessStore } from "@/state/remote/remoteAccess"
import { useSecondsLeft } from "@/features/settings/remote/useSecondsLeft"
import SettingsGroup from "@/design/settings/SettingsGroup.vue"
import SettingsRow from "@/design/settings/SettingsRow.vue"
import { apiErrorDetail } from "@/platform/api/apiErrors"
import { useI18n } from "@/platform/i18n/i18n"

/** What to do in ChatGPT, Claude or another agent so that it can come in. */
const CLIENTS = ["chatgpt", "claude", "other"]
const NAMES = { chatgpt: "ChatGPT", claude: "Claude" }
const STEPS = { chatgpt: 5, claude: 3, openai: 3 }
const SITES = { chatgpt: "chatgpt.com/plugins", claude: "claude.ai/customize/connectors", openai: "chatgpt.com/plugins" }

const { t } = useI18n()
const remote = useRemoteAccessStore()

const agents = computed(() => remote.status.agents)
const client = ref("chatgpt")
/** The addresses an agent can be given, and the one the steps are for. */
const open = computed(() => openNow(agents.value))
const way = ref("")
const at = computed(() => open.value.find((one) => one.way === way.value) || open.value[0] || agents.value)
const isTunnel = computed(() => at.value.way === "openai")
const shown = computed(() => (isTunnel.value ? "openai" : client.value))
const adding = ref(!agents.value.agents.length || agents.value.seconds_expected > 0)
const name = ref("")
const made = ref("")
const making = ref(false)

const left = useSecondsLeft((status) => status?.agents?.seconds_expected)
const expected = computed(() => (left.value ? `${Math.floor(left.value / 60)}:${String(left.value % 60).padStart(2, "0")}` : ""))

/** The words of a step, with the address of the site on its own. */
function stepParts(n) {
  const site = SITES[shown.value]
  const [before, after] = t(`remote.agents.${shown.value}.${n}`).split(site)
  return after === undefined ? [before] : [before, site, after]
}

function begin() {
  adding.value = true
  made.value = ""
  remote.expectAgent()
}

async function make() {
  making.value = true
  try {
    made.value = (await remoteAgentsAPI.addKey(name.value.trim(), at.value.way)).address
    name.value = ""
  } catch (err) {
    remote.error = apiErrorDetail(err)
  } finally {
    making.value = false
  }
  remote.refresh()
}

// The address with the key is of the way that was chosen then.
watch(way, () => (made.value = ""))

// One that signed in is what the steps were for.
watch(
  () => agents.value.agents.filter((agent) => !agent.has_key).length,
  (now, before) => {
    if (now > before) adding.value = false
  },
)
</script>
