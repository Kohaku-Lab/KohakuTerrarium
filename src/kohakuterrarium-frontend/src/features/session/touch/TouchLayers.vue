<template>
  <LayerHost v-for="(layer, i) in ctx.layers.value" :key="layer.id" :z="BASE_Z + i" :covered="ctx.layers.value.slice(i + 1).some((over) => over.page)" :depth="layer.trail?.length || 1">
    <Teleport v-if="layer.page" to="body">
      <component :is="ownPage(layer)" v-if="ownPage(layer)" v-bind="layer.page === 'side' ? { payload: layer.payload } : {}" @back="ctx.closeSide()" />
      <TouchPage v-else :title="titleOf(layer)" :sub="layer.kind === 'question' ? questionAt(layer.payload.id)?.payload.title : ''" :scroll="false" :pill-except="layer.kind === 'question' ? (item) => item.key === questionAt(layer.payload.id)?.eventId : null" :test-id="layer.page === 'side' ? 'phone-side' : `phone-tab-${layer.kind}`" @back="ctx.closeSide()">
        <component :is="pageOf(layer)" v-if="pageOf(layer)" v-bind="layer.page === 'side' ? { payload: layer.payload, mode: 'side' } : {}" class="flex-1 min-h-0" />
      </TouchPage>
    </Teleport>
    <template v-else>
      <InsideSheet v-if="shown(layer).kind === 'inside'" @stop="$emit('stop')" />
      <ModelSheet v-else-if="shown(layer).kind === 'model'" :key="`model:${shown(layer).payload.agent || ''}`" :initial-agent="shown(layer).payload.agent || ''" />
      <PhoneAgentSheet v-else-if="shown(layer).kind === 'agent'" :key="`agent:${shown(layer).payload.name}`" :name="shown(layer).payload.name" />
      <LinksSheet v-else-if="shown(layer).kind === 'links'" :key="`links:${shown(layer).payload.id}`" v-bind="shown(layer).payload" />
      <MembersSheet v-else-if="shown(layer).kind === 'members'" :key="`members:${shown(layer).payload.channel}`" :channel="shown(layer).payload.channel" />
      <AppSheet v-else full :title="widgetTitle(shown(layer).payload.id)" :close-label="t('close')" body-class="flex flex-col" :test-id="`phone-widget-${shown(layer).payload.id}`" :depth="layer.trail.length" @close="ctx.closeSheet()" @back="ctx.backSheet()">
        <component :is="TOUCH_WIDGETS[shown(layer).payload.id]" v-if="TOUCH_WIDGETS[shown(layer).payload.id]" class="flex-1 min-h-0" />
        <component :is="widgetOf(shown(layer).payload.id)" v-else :key="shown(layer).payload.id" mode="side" class="flex-1 min-h-0" />
      </AppSheet>
    </template>
  </LayerHost>

  <Teleport v-if="ctx.addKind.value" to="body">
    <div class="kt-v2">
      <AddDialog :key="ctx.addKind.value" :kind="ctx.addKind.value" :channel="ctx.addChannel?.value" />
    </div>
  </Teleport>
</template>

<script setup>
import AppSheet from "@/design/sheet/AppSheet.vue"
import MembersSheet from "@/features/room/members/MembersSheet.vue"
import AddDialog from "@/features/session/add/AddDialog.vue"
import { SIDES, TABS, WIDGETS } from "@/features/session/model/registry"
import { isOpenQuestion } from "@/features/chat/widgets/widgetModel"
import { creatureNameFor } from "@/features/session/model/creatureKeys"
import { findQuestion } from "@/features/session/model/questions"
import { useSessionV2 } from "@/features/session/model/sessionContext"
import { useV2T } from "@/features/session/model/v2Strings"
import { baseName } from "@/features/session/model/workspace/languageOf"
import PhoneAgentSheet from "@/features/session/phone/PhoneAgentSheet.vue"
import InsideSheet from "@/features/session/touch/InsideSheet.vue"
import LayerHost from "@/features/session/touch/LayerHost.vue"
import LinksSheet from "@/features/session/touch/graph/LinksSheet.vue"
import ModelSheet from "@/features/session/touch/pick/ModelSheet.vue"
import { TOUCH_PAGES, TOUCH_TABS, TOUCH_WIDGETS } from "@/features/session/touch/registry"
import TouchPage from "@/features/shell/touch/TouchPage.vue"
import { useI18n } from "@/platform/i18n/i18n"
import { dockPanelComponent, dockPanelTitle } from "@/ext/kinds/dockPanels"

/**
 * Everything a phone session shows over its chat, in the order it was opened:
 * a session tab or a side view as a page of its own, a sheet, a widget as a
 * full sheet; and the "Add to session" dialog on top.
 */
defineEmits(["stop"])

// Over the shell's pages, under dialogs and the sheet of what waits (2000).
const BASE_Z = 1900

const ctx = useSessionV2()
const t = useV2T()
const { t: said } = useI18n()

const shown = (layer) => layer.trail[layer.trail.length - 1]
const ownPage = ({ page, kind }) => (page === "tab" ? TOUCH_TABS : TOUCH_PAGES)[kind]
const widgetOf = (id) => WIDGETS[id] || dockPanelComponent(id)
const widgetTitle = (id) => dockPanelTitle(id, () => t(`widget.${id}.title`))

function pageOf({ page, kind, payload }) {
  if (page === "tab") return TABS[kind]
  return kind === "widget" ? widgetOf(payload.id) : SIDES[kind]
}

/** The question of the version `id` as it stands now. */
const questionAt = (id) => findQuestion(ctx.chat, id)?.versions.at(-1)

/** Who asks, as in the lists of what waits; once it is answered, whose question it was. */
function questionTitle(id) {
  const found = findQuestion(ctx.chat, id)
  if (!found) return t("side.question.title")
  const who = creatureNameFor(found.tab, ctx.chat._rootSourceName)
  return isOpenQuestion(found.versions.at(-1)) ? `${who} ${said("touch.ask.asksYou")}` : `${who} · ${t("side.question.title")}`
}

function titleOf({ page, kind, payload }) {
  if (page === "tab") return t(`tab.${kind}`)
  if (kind === "widget") return widgetTitle(payload.id)
  if (kind === "question") return questionTitle(payload.id)
  return (kind === "file" && baseName(payload.path)) || t(`side.${kind}.title`)
}
</script>
