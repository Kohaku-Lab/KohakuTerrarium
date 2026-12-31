<template>
  <SectionShell :title="title" :hint="hint" bare>
    <template #aside><NodeScope v-model="node" /></template>
    <div class="flex flex-col gap-6">
      <ForOneOnly />
      <SettingsGroup v-if="servers.length" data-place="mcp-servers">
        <div v-for="server in servers" :key="server.name" class="px-4 py-3" data-test="mcp-server">
          <div class="flex flex-wrap items-center gap-2 mb-1">
            <span class="kt-text-body font-medium text-warm-800 dark:text-warm-100 break-all">{{ server.name }}</span>
            <span class="kt-text-caption px-2 py-0.5 rounded-full bg-sapphire/15 text-sapphire dark:text-sapphire-light font-mono">{{ server.transport }}</span>
            <div class="ml-auto tight:ml-0 tight:basis-full flex gap-2 [&>.el-button]:!ml-0">
              <el-button size="small" plain :loading="!!tries[server.name]?.busy" data-test="mcp-try" @click="tryServer(server.name)">{{ t("settings.mcp.try") }}</el-button>
              <el-button size="small" plain @click="edit(server)">
                <span class="i-carbon-edit mr-1" />
                {{ t("common.edit") }}
              </el-button>
              <el-popconfirm :title="t('settings.mcp.deleteConfirm')" @confirm="removeServer(server.name)">
                <template #reference>
                  <el-button size="small" type="danger" plain>{{ t("common.remove") }}</el-button>
                </template>
              </el-popconfirm>
            </div>
          </div>
          <div class="kt-text-caption text-warm-500 font-mono [overflow-wrap:anywhere]">
            <span v-if="server.command">{{ server.command }} {{ argsText(server.args) }}</span>
            <span v-if="server.url">{{ server.url }}</span>
          </div>
          <McpTry v-if="tries[server.name]" class="mt-2" :result="tries[server.name]" :program="server.transport === 'stdio'" />
        </div>
      </SettingsGroup>
      <p v-else class="m-0 kt-text-caption text-warm-500">{{ t("settings.mcp.none") }}</p>

      <SettingsGroup data-place="mcp" :title="t('settings.mcp.addServer')">
        <div class="p-4">
          <McpPaste :names="names" :save="add" />
          <div class="kt-text-body text-warm-500 mt-4 pt-3 mb-3 border-t border-warm-100 dark:border-warm-800">{{ t("settings.mcp.byFields") }}</div>
          <div class="grid grid-cols-2 tight:grid-cols-1 gap-3">
            <div>
              <label :class="LABEL">{{ t("settings.mcp.name") }}</label>
              <el-input :aria-label="t('settings.mcp.name')" v-model="form.name" data-control="mcp.name" size="small" placeholder="my-server" />
              <p v-if="taken" class="kt-text-caption text-amber-shadow dark:text-amber-light mt-1" role="status" data-test="mcp-name-taken">{{ t("settings.mcp.nameTaken") }}</p>
            </div>
            <div>
              <label :class="LABEL">{{ t("settings.mcp.transport") }}</label>
              <el-select :aria-label="t('settings.mcp.transport')" v-model="form.transport" data-control="mcp.transport" size="small" class="w-full">
                <el-option v-for="option in MCP_TRANSPORT_OPTIONS" :key="option.value" :value="option.value" :label="t(option.labelKey)" />
              </el-select>
              <p class="kt-text-caption text-warm-500 mt-1" data-test="mcp-add-transport-hint">{{ t(transportOption(form.transport).hintKey) }}</p>
            </div>
            <template v-if="form.transport === 'stdio'">
              <div>
                <label :class="LABEL">{{ t("settings.mcp.command") }}</label>
                <el-input :aria-label="t('settings.mcp.command')" v-model="form.command" data-control="mcp.command" size="small" placeholder="npx" />
              </div>
              <div>
                <label :class="LABEL">{{ t("settings.mcp.args") }}</label>
                <el-input :aria-label="t('settings.mcp.args')" v-model="form.args" data-control="mcp.args" size="small" placeholder="-y @modelcontextprotocol/server-filesystem ./" />
              </div>
            </template>
            <div v-else class="col-span-2 tight:col-span-1" data-test="mcp-add-url">
              <label :class="LABEL">{{ t("settings.mcp.url") }}</label>
              <el-input :aria-label="t('settings.mcp.url')" v-model="form.url" data-control="mcp.url" size="small" placeholder="https://mcp.example.com/mcp" />
            </div>
          </div>
          <div class="flex gap-2 mt-3">
            <KButton variant="primary" size="sm" :disabled="!complete" data-control="mcp.add" @click="addFromFields">
              {{ t(taken ? "settings.mcp.replace" : "settings.mcp.addServerButton") }}
            </KButton>
          </div>
        </div>
      </SettingsGroup>
    </div>
    <MCPServerEditModal v-model="editing" :server="edited" :node="node" @saved="saved" />
  </SectionShell>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from "vue"
import { ElMessage } from "element-plus"

import KButton from "@/design/ActionButton.vue"
import SettingsGroup from "@/design/settings/SettingsGroup.vue"
import { LABEL } from "@/features/accounts/hosts/fields/styles"
import NodeScope from "@/features/cluster/NodeScope.vue"
import SectionShell from "@/design/settings/SectionShell.vue"
import MCPServerEditModal from "@/features/settings/modules/MCPServerEditModal.vue"
import { argsOf, argsText } from "@/features/settings/modules/commandArgs"
import { MCP_TRANSPORT_OPTIONS, transportOption } from "@/features/settings/modules/mcpTransports"
import { useServerChanged } from "@/platform/ws/serverChanges/useServerChanged"
import { useI18n } from "@/platform/i18n/i18n"

import ForOneOnly from "./ForOneOnly.vue"
import McpPaste from "./McpPaste.vue"
import McpTry from "./McpTry.vue"
import { useMcpServers } from "./useMcpServers"

defineProps({ title: { type: String, default: "" }, hint: { type: String, default: "" } })
const emit = defineEmits(["not-loaded"])
const { t } = useI18n()

const node = ref("_host")
const { servers, tries, load, add, remove, tryServer } = useMcpServers(node, (error) => emit("not-loaded", error))
const names = computed(() => servers.value.map((server) => server.name))

const form = reactive({ name: "", transport: "stdio", command: "", args: "", url: "" })
/** A server that has the name already is replaced when the form is saved. */
const taken = computed(() => names.value.includes(form.name))
const complete = computed(() => !!form.name && !!(form.transport === "stdio" ? form.command : form.url))

const editing = ref(false)
const edited = ref(null)

function edit(server) {
  edited.value = server
  editing.value = true
}

function saved({ name }) {
  load().then(() => tryServer(name))
}

async function addFromFields() {
  const { name, transport, url } = form
  const said = taken.value ? "settings.mcp.saved" : "settings.mcp.added"
  const program = { command: form.command, args: argsOf(form.args) }
  try {
    await add([transport === "stdio" ? { name, transport, ...program } : { name, transport, url }])
    ElMessage.success(t(said, { name }))
    Object.assign(form, { name: "", command: "", args: "", url: "" })
  } catch (err) {
    ElMessage.error(err.response?.data?.detail || t("settings.mcp.addFailed"))
  }
}

async function removeServer(name) {
  try {
    await remove(name)
    ElMessage.success(t("settings.mcp.removed", { name }))
  } catch (err) {
    ElMessage.error(err.response?.data?.detail || t("settings.mcp.removeFailed"))
  }
}

onMounted(load)
useServerChanged(["settings", "packages"], load)
</script>
