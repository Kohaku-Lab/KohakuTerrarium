import { computed, defineComponent, h, reactive, ref } from "vue"

import "./conversation-message.css"
import TextPart from "./ConversationTextPart"

import { triggerRenderers } from "@/ext/kinds/chat/renderers.js"
import { goesOnKey } from "@/features/chat/store/inbound/inboundMessage"
import { firedName } from "@/features/chat/store/inbound/triggerName"
import { widgetHidden } from "@/ext/kinds/chat/widgets.js"
import { skippedReason, summaryToRead } from "@/features/chat/message/compaction"
import { otherBranch } from "@/features/chat/message/refused/fileNote.js"
import { deliverySummary } from "@/features/chat/message/backgroundResult.js"

import { MediaImage } from "@/features/markdown/media/MediaPreview.js"
import { computeRenderGroups, isBatchOpen } from "@/features/chat/tools/chatToolGrouping.js"
import { useJoinedCalls } from "@/features/chat/tools/joinedCalls.js"
import ToolCallBatch from "@/features/chat/tools/ToolCallBatch.vue"
import ToolCallBlock from "@/features/chat/tools/ToolCallBlock.vue"
import GivenFile from "@/features/chat/message/GivenFile.vue"
import { isRecording } from "@/features/markdown/media/mediaRefs.js"
import UIEventBlock from "@/features/chat/message/UIEventBlock.vue"
import WidgetBlock from "@/features/chat/widgets/WidgetBlock.vue"
import { useSharedLocale, useSharedT } from "@/platform/i18n/sharedT"
import { widgetFromMessage } from "@/state/message/widgetModel.js"
import { askerOf, stopperOf } from "./asker.js"
import { errorWords, idleWords, writerWords } from "./compactWriter.js"
import { fileNoteText } from "@/features/chat/message/refused/fileNoteText.js"
import { errorText, errorTitle } from "@/features/chat/message/refused/messageError.js"

function plainText(content) {
  return h("div", { class: "kt-conversation-text" }, content || "")
}

// ``options`` marks assistant text (``{assistant, streaming}``) for hosts that draw inline UI.
function renderedText(renderer, content, breaks = false, options = null) {
  return renderer ? renderer(content, breaks, options) : plainText(content)
}

function compactLabel(t, message) {
  if (message.status === "running") return t("chat.row.compacting")
  if (message.status === "away") return t("chat.row.compactAway")
  if (message.status === "skipped") {
    const reason = skippedReason(t, message.reason)
    return `${t("chat.row.compactSkipped")}${reason ? ` (${reason})` : ""}`
  }
  return t("chat.row.compacted", { round: message.round || "?" })
}

let compactSummaryId = 0

export default defineComponent({
  name: "ConversationMessage",
  props: {
    message: { type: Object, required: true },
    renderText: { type: Function, default: null },
    renderTool: { type: Function, default: null },
    renderUiEvent: { type: Function, default: null },
    renderContentPart: { type: Function, default: null },
    selectBranch: { type: Function, default: null },
    // Has the question of a ``file_note`` answered again; the button is shown with it.
    answerAgain: { type: Function, default: null },
    bare: { type: Boolean, default: false },
  },
  emits: ["reply", "widget-message", "widget-state"],
  setup(props, { emit, slots }) {
    const t = useSharedT()
    const locale = useSharedLocale()
    const compactExpanded = ref(false)
    const branchButton = (message) => {
      const other = props.selectBranch && otherBranch(message)
      if (!other) return null
      const onClick = () => props.selectBranch(message.note.turn, other.branch)
      const key = other.away ? "chat.fileNote.show" : "chat.fileNote.back"
      const label = t(key, { count: message.note.messages })
      return h("button", { type: "button", class: "kt-conversation-file-note__go", onClick }, label)
    }
    const againButton = (message) =>
      message.note.kind === "answering" && props.answerAgain
        ? h(
            "button",
            {
              type: "button",
              class: "kt-conversation-file-note__go",
              onClick: () => props.answerAgain(message.note.turn),
            },
            t("chat.fileNote.answerAgain"),
          )
        : null
    const expandedReasoning = reactive(new Set())
    // Which tools of the message are open, where the caller keeps no such list itself.
    const { partsOf, opened: expandedTools } = useJoinedCalls(() => props.message)
    const compactContentId = `kt-compact-summary-${++compactSummaryId}`
    const assistantParts = computed(() => {
      const message = props.message
      const rawParts = message.parts?.length
        ? message.parts
        : [
            ...(message.content ? [{ type: "text", content: message.content }] : []),
            ...(message.tool_calls || []).map((tool) => ({ ...tool, type: "tool" })),
          ]
      return computeRenderGroups(partsOf(rawParts)).map((group) =>
        group.type === "tool-batch"
          ? { type: "tool-batch", id: group.id, tools: group.tools }
          : group.part,
      )
    })

    function toggleTool(key) {
      expandedTools[key] = !expandedTools[key]
    }

    // Stable per-part disclosure key. A backend id is preserved verbatim so
    // live expansion survives streaming appends; a part that arrives without
    // one (an idless tool, or a batch whose leading tool has no id) falls back
    // to its structural position within the message. Without the fallback every
    // idless part collapsed onto the ``undefined`` key and one click expanded
    // them all.
    function expansionKey(part, index) {
      if (part.type === "tool-batch") {
        const firstId = part.tools?.[0]?.id
        return firstId == null ? `tool-batch:${index}` : `batch_${firstId}`
      }
      return part.id == null ? `${part.type}:${index}` : part.id
    }

    // The one production tool leaf. The Dashboard overrides via ``renderTool``;
    // every other host gets the same ToolCallBlock the Dashboard renders rather
    // than a reduced native fallback.
    function renderTool(tool, key) {
      if (props.renderTool) return props.renderTool(tool)
      return h(ToolCallBlock, {
        tc: tool,
        expanded: !!expandedTools[key],
        onToggle: () => toggleTool(key),
      })
    }

    function renderPart(part, index, textBreaks = false, assistant = false) {
      const key = expansionKey(part, index)
      let content = props.renderContentPart ? props.renderContentPart(part) : null
      if (!content && part.type === "text")
        content = h(TextPart, {
          part,
          renderText: props.renderText,
          breaks: textBreaks,
          assistant,
        })
      else if (!content && part.type === "reasoning") {
        const reasoningKey = part.id ?? `reasoning_${index}`
        const text = part.text || ""
        const previewSlice = text.slice(0, 240)
        const lastCodeUnit = previewSlice.charCodeAt(previewSlice.length - 1)
        const safeSlice =
          lastCodeUnit >= 0xd800 && lastCodeUnit <= 0xdbff
            ? previewSlice.slice(0, -1)
            : previewSlice
        const preview = text.length > 240 ? `${safeSlice}…` : text
        const fullText = part.signature
          ? text
            ? `${text}\n[signature: ${part.signature}]`
            : `[signature: ${part.signature}]`
          : text
        content = h(
          "details",
          {
            class: "kt-conversation-reasoning reasoning-details",
            open: expandedReasoning.has(reasoningKey),
            onToggle: (event) => {
              if (event.currentTarget.open) expandedReasoning.add(reasoningKey)
              else expandedReasoning.delete(reasoningKey)
            },
          },
          [
            h("summary", [
              h(
                "span",
                {
                  class:
                    "reasoning-summary-row inline-flex items-center gap-2 min-w-0 align-middle",
                },
                [
                  h("span", t("chat.row.thinking")),
                  h(
                    "span",
                    {
                      class:
                        "reasoning-preview truncate flex-1 min-w-0 text-warm-600 dark:text-warm-400 font-mono",
                    },
                    preview,
                  ),
                ],
              ),
            ]),
            expandedReasoning.has(reasoningKey)
              ? h("pre", { class: "reasoning-full" }, fullText)
              : null,
          ],
        )
      } else if (!content && part.type === "tool") content = renderTool(part, key)
      else if (!content && part.type === "tool-batch") {
        // The shared ToolCallBatch the Dashboard also renders — its own header
        // counters, media strip, and per-tool expand state — never a second
        // native batch.
        const tools = part.tools || []
        const toolKeys = tools.map((tool, i) => (tool.id == null ? `${key}:tool:${i}` : tool.id))
        const isOpen = isBatchOpen(expandedTools, key, toolKeys)
        content = h(ToolCallBatch, {
          tools,
          toolKeys,
          expanded: isOpen,
          toolExpanded: expandedTools,
          onToggle: () => (expandedTools[key] = !isOpen),
          onToolToggle: (one) => {
            expandedTools[key] = true
            toggleTool(one)
          },
        })
      } else if (!content && part.type === "image_url" && part.image_url?.url) {
        // Media resolution is a host seam: the shared leaf consumes the injected
        // resolver (browser direct URL or Host-spooled webview URI).
        content = h(MediaImage, {
          src: part.image_url.url,
          alt: part.meta?.source_name || t("chat.row.generatedImage"),
          name: part.meta?.source_name || part.file?.name || "",
        })
      } else if (!content && part.type === "file") {
        // The single production leaf is shared with the Dashboard; the
        // host-neutral resolver decides direct URL vs Host-spooled URI.
        content = isRecording(part)
          ? h(GivenFile, { file: part.file })
          : h(
              "div",
              { class: "kt-conversation-file" },
              part.file?.name || part.file?.path || "file",
            )
      }
      return content
        ? h("div", { class: `kt-conversation-part is-${part.type}`, key }, [content])
        : null
    }

    return () => {
      const message = props.message
      const role = message.role || "unknown"
      const rootClass = ["kt-conversation-message", `kt-conversation-message--${role}`]
      let content

      if (role === "ui_event") {
        // The one production UI-event widget (ask_text/confirm/selection/
        // progress/notification/card) is the shared default, so both hosts
        // render the same interactive surfaces instead of a reduced fallback.
        // A host may still override via ``renderUiEvent`` (the Dashboard does),
        // but the fallback is no longer a second, partial implementation.
        content = props.renderUiEvent
          ? props.renderUiEvent(message, (reply) => emit("reply", reply))
          : h(UIEventBlock, {
              message,
              onReply: (reply) => emit("reply", reply),
            })
      } else if (role === "widget") {
        // A host without its own widget transport gets the messages and
        // state changes as ``widget-message`` / ``widget-state`` events.
        const widget = widgetFromMessage(message)
        if (widgetHidden(widget)) return null
        content = h(WidgetBlock, {
          widget,
          host: {
            send: (name, data) =>
              emit("widget-message", { eventId: message.eventId, name, data: data || {} }),
            setState: (patch) =>
              emit("widget-state", { eventId: message.eventId, state: patch || {} }),
            close: () => {},
            openInCanvas: () => {},
            theme: {},
          },
        })
      } else if (role === "assistant") {
        const parts = assistantParts.value
        content = parts.length
          ? h(
              "div",
              { class: "kt-conversation-parts" },
              parts.map((part, index) => renderPart(part, index, false, true)),
            )
          : renderedText(props.renderText, message.content, false, {
              assistant: true,
              streaming: message._streaming === true,
            })
      } else if (role === "user") {
        const userContent = message.contentParts?.length
          ? h(
              "div",
              { class: "kt-conversation-parts" },
              message.contentParts.map((part, index) => renderPart(part, index, true)),
            )
          : renderedText(props.renderText, message.content, true)
        content = props.bare
          ? userContent
          : h("div", { class: "kt-conversation-user-bubble" }, [
              h("div", { class: "kt-conversation-author" }, askerOf(message, t)),
              userContent,
            ])
      } else if (role === "clear") {
        content = h("div", { class: "kt-conversation-divider" }, [
          h(
            "span",
            `${t("chat.row.cleared")}${message.messagesCleared ? ` — ${t("chat.row.messagesCleared", { count: message.messagesCleared })}` : ""}`,
          ),
        ])
      } else if (role === "stopped") {
        content = h("div", { class: "kt-conversation-stopped" }, stopperOf(message, t))
      } else if (role === "file_note") {
        content = h("div", { class: "kt-conversation-file-note" }, [
          h("div", [
            fileNoteText(t, message.note),
            " ",
            branchButton(message),
            againButton(message),
          ]),
          message.note.file
            ? h("div", [`${t("chat.fileNote.file")} `, h("code", message.note.file)])
            : null,
          // What the user can do about it, from a host that offers that.
          slots.note?.(),
        ])
      } else if (role === "compact") {
        const hasSummary = Boolean(message.summary)
        const facts = [
          idleWords(t, message),
          message.messagesCompacted &&
            t("chat.row.messagesCompacted", { count: message.messagesCompacted }),
          message.withMemory && t("chat.row.memoryKept"),
          !message.failedModel && writerWords(t, message),
          errorWords(t, message),
        ]
          .filter(Boolean)
          .join(" · ")
        content = h("section", { class: "kt-conversation-banner is-compact" }, [
          h(
            "button",
            {
              type: "button",
              class: "kt-conversation-compact__header",
              "aria-expanded": hasSummary ? compactExpanded.value : false,
              "aria-controls": hasSummary ? compactContentId : undefined,
              disabled: !hasSummary,
              onClick: () => {
                if (hasSummary) compactExpanded.value = !compactExpanded.value
              },
            },
            [
              message.status === "running"
                ? h("span", { class: "kt-conversation-compact__status", "aria-hidden": "true" })
                : null,
              h("span", { class: "kt-conversation-compact__said" }, [
                h("strong", { class: "kt-conversation-compact__label" }, compactLabel(t, message)),
                facts ? h("span", { class: "kt-conversation-compact__metadata" }, facts) : null,
                message.failedModel
                  ? h(
                      "span",
                      { class: "kt-conversation-compact__metadata", "data-test": "compact-failed" },
                      writerWords(t, message),
                    )
                  : null,
              ]),
              hasSummary
                ? h("span", {
                    class: [
                      "kt-conversation-compact__chevron",
                      compactExpanded.value ? "is-expanded" : "",
                    ],
                    "aria-hidden": "true",
                  })
                : null,
            ],
          ),
          hasSummary && compactExpanded.value
            ? h("div", { id: compactContentId, class: "kt-conversation-compact__summary" }, [
                renderedText(props.renderText, summaryToRead(t, message.summary)),
              ])
            : null,
        ])
      } else if (role === "error") {
        content = h(
          "section",
          { class: ["kt-conversation-banner", message.stopped ? "is-stopped" : "is-error"] },
          [
            h("strong", errorTitle(t, message)),
            h("pre", errorText(t, message, message.content || "", locale.value)),
          ],
        )
      } else if (role === "channel") {
        const channelContent = message.contentParts?.length
          ? h(
              "div",
              { class: "kt-conversation-parts" },
              message.contentParts.map((part, index) => renderPart(part, index, true)),
            )
          : renderedText(props.renderText, message.content, true)
        content = h("section", { class: "kt-conversation-channel" }, [
          h("header", { class: "kt-conversation-author" }, message.sender || "channel"),
          channelContent,
        ])
      } else if (role === "wire_inbound") {
        content = h("section", { class: "kt-conversation-banner is-compact" }, [
          h("strong", t("chat.row.inboundFrom", { name: message.from || "?" })),
          message.preview ? renderedText(props.renderText, message.preview) : null,
        ])
      } else if (role === "trigger") {
        const renderer =
          (message.triggerName && triggerRenderers.get(message.triggerName)) ||
          (message.triggerUiName && triggerRenderers.get(message.triggerUiName)) ||
          null
        content = h("section", { class: "kt-conversation-banner is-compact" }, [
          h(
            "strong",
            message.fromPage
              ? message.content
              : goesOnKey(message.triggerName)
                ? t(goesOnKey(message.triggerName))
                : firedName(t, message)
                  ? t("chat.row.triggeredBy", { name: firedName(t, message) })
                  : t("chat.row.triggered"),
          ),
          renderer
            ? h(renderer.component, { event: message })
            : message.triggerContent
              ? message.fromPage
                ? h("div", message.triggerContent)
                : renderedText(props.renderText, message.triggerContent)
              : null,
        ])
      } else if (role === "bg_result") {
        content = h("div", { class: "kt-conversation-divider" }, [
          h(
            "span",
            t(message.kind === "subagent" ? "chat.row.subagentResult" : "chat.row.toolResult", {
              label: deliverySummary(message),
            }),
          ),
        ])
      } else {
        content = h("div", { class: "kt-conversation-system" }, message.content || "")
      }

      return props.bare ? content : h("article", { class: rootClass }, [content])
    }
  },
})
