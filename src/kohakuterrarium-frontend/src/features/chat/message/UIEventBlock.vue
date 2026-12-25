<template>
  <!--
    UIEventBlock: one legacy UI event (ask_text, confirm, selection,
    progress, notification, card) in the chat scroll. It renders through
    the widget registry (renderer ``kt.<kind>``) and turns a renderer's
    ``host.send(name, data)`` into the ``reply`` event the hosts already
    handle (``{actionId, values}``).
  -->
  <WidgetBlock :widget="widget" :host="host" mode="inline" />
  <p v-if="getsLater" class="m-0 mb-2 kt-text-caption text-warm-500" data-test="answer-later">{{ t("interaction.getsLater", { machine: awayAt }) }}</p>
</template>

<script setup>
import { computed } from "vue"

import WidgetBlock from "@/features/chat/widgets/WidgetBlock.vue"
import { QUESTION_RENDERER, widgetFromLegacyMessage } from "@/features/chat/widgets/widgetModel.js"
import { useI18n } from "@/platform/i18n/i18n"

const props = defineProps({
  message: { type: Object, required: true },
  // Explicit override; when omitted the host-installed platform origin (or, in
  // the browser, ``window.location.origin``) resolves card Markdown links.
  origin: { type: String, default: null },
  // The machine its creature is on, while that is away: it gets the answer later.
  awayAt: { type: String, default: "" },
  // The machine its creature runs on, when that is another one.
  machine: { type: String, default: "" },
})

const emit = defineEmits(["reply"])

const widget = computed(() => widgetFromLegacyMessage(props.message, props.awayAt, props.machine))

const { t } = useI18n()
// A question of `ask` says so itself.
const getsLater = computed(() => widget.value.awaiting && !!props.awayAt && widget.value.renderer !== QUESTION_RENDERER)

const host = {
  send(name, data) {
    emit("reply", { actionId: name, values: data || {} })
  },
  setState() {},
  close() {},
  openInCanvas() {},
  theme: {},
  get origin() {
    return props.origin
  },
}
</script>
