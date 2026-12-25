import { Fragment, cloneVNode, defineComponent, h } from "vue"

import "./chat-transcript-section.css"
import { endsAnswer } from "@/features/chat/message/answers.js"
import { provideDecisions } from "@/features/chat/tools/decisions.js"
import { provideMessageEditDrafts } from "./messageEditDrafts"
import {
  inboundGrouper,
  inboundOf,
  inboundRuns,
} from "@/features/chat/store/inbound/inboundGroups.js"

const objectKeys = new WeakMap()
let nextObjectKey = 0

function objectKey(message) {
  if (!objectKeys.has(message)) objectKeys.set(message, nextObjectKey++)
  return objectKeys.get(message)
}

function explicitKey(message) {
  const explicit = message?.id ?? message?.eventId ?? message?.clientId
  return explicit == null ? null : `message:id:${typeof explicit}:${String(explicit)}`
}

function messageKey(
  message,
  absoluteIndex,
  previousKeys,
  reservedKeys,
  duplicateExplicitKeys,
  usedKeys,
) {
  const isObject = message && typeof message === "object"
  const previous = isObject ? previousKeys.get(message) : null
  if (previous && !usedKeys.has(previous)) return previous

  const explicit = explicitKey(message)
  if (
    explicit &&
    !duplicateExplicitKeys.has(explicit) &&
    !reservedKeys.has(explicit) &&
    !usedKeys.has(explicit)
  )
    return explicit
  if (explicit && isObject) return `${explicit}:object:${objectKey(message)}`
  if (isObject) return `message:object:${objectKey(message)}`
  return `message:primitive:${typeof message}:${String(message)}:index:${absoluteIndex}`
}

export default defineComponent({
  name: "ChatTranscriptSection",
  props: {
    messages: { type: Array, default: () => [] },
    messageOffset: { type: Number, default: 0 },
    totalCount: { type: Number, default: undefined },
    previousMessage: { type: Object, default: null },
    emptyTitle: { type: String, default: "" },
    emptySubtitle: { type: String, default: "" },
    processing: { type: Boolean, default: false },
    processingLabel: { type: String, default: "" },
    // `{label, run}` each: what the user can do beside the processing line.
    processingActions: { type: Array, default: () => [] },
    // The line stands still, for a wait during which nothing works.
    processingStill: { type: Boolean, default: false },
    processingQuiet: { type: Boolean, default: false },
    reconnecting: { type: Boolean, default: false },
    reconnectLabel: { type: String, default: "" },
    partial: { type: Boolean, default: false },
    partialLabel: { type: String, default: "" },
    hasNewer: { type: Boolean, default: false },
    newerLabel: { type: String, default: "" },
    resetRequired: { type: Boolean, default: false },
    resetLabel: { type: String, default: "" },
    canLoadEarlier: { type: Boolean, default: false },
    earlierCount: { type: Number, default: 0 },
    earlierLabel: { type: String, default: "" },
    // "loading", "failed", "away", "more" or "start" replaces the button by a line that tells the state.
    earlierState: { type: String, default: "" },
    earlierStatus: { type: String, default: "" },
    retryLabel: { type: String, default: "" },
    renderMessage: { type: Function, required: true },
  },
  emits: [
    "load-earlier",
    "reload",
    "scroll",
    "wheel",
    "keydown",
    "touchstart",
    "touchmove",
    "viewport-ready",
    "reply",
  ],
  setup(props, { emit, slots }) {
    provideMessageEditDrafts()
    const { isDecision } = provideDecisions(() => props.messages)
    let viewport = null
    let previousKeys = new WeakMap()
    const groupOf = inboundGrouper()
    const setViewport = (element) => {
      if (!element || element === viewport) return
      viewport = element
      emit("viewport-ready", element)
    }
    const reply =
      (message) =>
      (actionId, values = {}) =>
        emit("reply", { message, actionId, values })

    // Every state takes the same height, so a change of state moves no message.
    const renderTop = (showEarlier) => {
      const state = props.earlierState
      const line = [
        h("span", { key: "status", class: "kt-transcript-top__status", role: "status" }, [
          state === "loading"
            ? h("span", { class: "kt-transcript-top__spinner", "aria-hidden": "true" })
            : null,
          state === "more" ? "" : props.earlierStatus,
        ]),
      ]
      if (state === "failed") {
        line.push(
          h(
            "button",
            {
              key: "retry",
              type: "button",
              class: "kt-transcript-earlier",
              "data-history-retry": "",
              onClick: () => emit("load-earlier"),
            },
            props.retryLabel,
          ),
        )
      } else if (showEarlier) {
        line.push(
          h(
            "button",
            {
              key: "earlier",
              type: "button",
              class: "kt-transcript-earlier kt-transcript-top__fallback",
              "aria-disabled": state === "loading" ? "true" : undefined,
              onClick: () => state !== "loading" && emit("load-earlier"),
            },
            props.earlierLabel,
          ),
        )
      }
      return h(
        "div",
        { key: "sentinel:top", class: "kt-transcript-top", "data-history-top": state },
        line,
      )
    }

    return () => {
      const totalCount = props.totalCount ?? props.messageOffset + props.messages.length
      const content = []
      if (props.partial) {
        content.push(
          h(
            "p",
            { key: "sentinel:partial", class: "kt-transcript-partial", "data-history-partial": "" },
            props.partialLabel,
          ),
        )
      }
      if (props.hasNewer) {
        content.push(
          h(
            "button",
            {
              key: "sentinel:newer",
              type: "button",
              class: "kt-transcript-newer self-center",
              "data-history-newer": "",
              onClick: () => emit("reload"),
            },
            props.newerLabel,
          ),
        )
      }
      if (props.resetRequired) {
        content.push(
          h(
            "button",
            {
              key: "sentinel:reset",
              type: "button",
              class: "kt-transcript-reset self-center",
              "data-history-reset": "",
              onClick: () => emit("reload"),
            },
            props.resetLabel,
          ),
        )
      }
      const isEffectivelyEmpty =
        !["loading", "failed", "away", "gone"].includes(props.earlierState) &&
        props.messages.length === 0 &&
        totalCount === 0 &&
        props.earlierCount === 0
      if (isEffectivelyEmpty) {
        content.push(
          h("div", { class: "kt-transcript-empty" }, [
            h("div", { class: "kt-transcript-empty__icon", "aria-hidden": "true" }, "◇"),
            h("p", { class: "kt-transcript-empty__title" }, props.emptyTitle),
            h("p", { class: "kt-transcript-empty__subtitle" }, props.emptySubtitle),
          ]),
        )
      }
      const showEarlier = props.canLoadEarlier || props.earlierCount > 0
      if (props.earlierState) {
        content.push(renderTop(showEarlier))
      } else if (showEarlier) {
        content.push(
          h(
            "button",
            {
              key: "sentinel:earlier",
              type: "button",
              class: "kt-transcript-earlier self-center",
              onClick: () => emit("load-earlier"),
            },
            props.earlierLabel,
          ),
        )
      }
      const explicitCounts = new Map()
      for (const message of props.messages) {
        const explicit = explicitKey(message)
        if (explicit) explicitCounts.set(explicit, (explicitCounts.get(explicit) || 0) + 1)
      }
      const duplicateExplicitKeys = new Set(
        [...explicitCounts].filter(([, count]) => count > 1).map(([key]) => key),
      )
      const reservedKeys = new Set()
      for (const message of props.messages) {
        if (message && typeof message === "object") {
          const previous = previousKeys.get(message)
          if (previous) reservedKeys.add(previous)
        }
      }
      const usedKeys = new Set()
      const nextKeys = new WeakMap()
      const rowKeys = props.messages.map((message, index) => {
        const absoluteIndex = props.messageOffset + index
        const explicit = message?.id ?? message?.eventId ?? message?.clientId
        const key = messageKey(
          message,
          absoluteIndex,
          previousKeys,
          reservedKeys,
          duplicateExplicitKeys,
          usedKeys,
        )
        usedKeys.add(key)
        if (message && typeof message === "object") nextKeys.set(message, key)
        return { key, explicit }
      })
      for (const [start, end] of inboundRuns(props.messages, inboundOf)) {
        const inToolRow = isDecision(props.messages[start])
        for (const { key, explicit } of rowKeys.slice(start, end)) {
          if (explicit == null) continue
          content.push(
            h("span", {
              key: `${key}:anchor`,
              class: "kt-transcript-message-anchor",
              "data-message-id": String(explicit),
              "aria-hidden": "true",
            }),
          )
        }
        if (inToolRow) continue
        const message =
          end - start > 1 ? groupOf(props.messages.slice(start, end)) : props.messages[start]
        const absoluteIndex = props.messageOffset + end - 1
        const rendered = props.renderMessage(message, {
          index: end - 1,
          absoluteIndex,
          previousMessage: start > 0 ? props.messages[start - 1] : props.previousMessage,
          isFirst: props.messageOffset + start === 0,
          endsAnswer: endsAnswer(props.messages, end - 1),
          isLastAssistant: message?.role === "assistant" && absoluteIndex === totalCount - 1,
          reply: reply(message),
        })
        const { key, explicit } = rowKeys[start]
        const dataMessageKey = explicit == null ? key : String(explicit)
        content.push(cloneVNode(rendered, { key, "data-message-key": dataMessageKey }))
      }
      previousKeys = nextKeys
      if (props.processing) {
        content.push(
          h(
            "div",
            {
              key: "sentinel:processing",
              class: [
                "kt-transcript-processing",
                { "is-still": props.processingStill, "is-quiet": props.processingQuiet },
              ],
            },
            [
              h("span", { class: "kt-transcript-processing__dot", "aria-hidden": "true" }),
              h("span", { class: "kt-transcript-processing__label" }, props.processingLabel),
              h(
                "span",
                { class: "kt-transcript-processing__actions" },
                props.processingActions.map((action) =>
                  h(
                    "button",
                    {
                      key: action.label,
                      type: "button",
                      class: "kt-transcript-processing__action",
                      "data-test": "processing-action",
                      onClick: () => action.run(),
                    },
                    action.label,
                  ),
                ),
              ),
            ],
          ),
        )
      }

      const end = slots.end?.()
      if (end) content.push(h(Fragment, { key: "sentinel:end" }, end))

      return h("section", { class: "kt-transcript-section" }, [
        props.reconnecting
          ? h("div", { class: "kt-transcript-reconnect", role: "status" }, [
              h("span", { class: "kt-transcript-reconnect__icon", "aria-hidden": "true" }, "↻"),
              h("span", props.reconnectLabel),
            ])
          : null,
        h(
          "div",
          {
            ref: setViewport,
            class: "kt-transcript-viewport",
            onScroll: (event) => emit("scroll", event),
            onWheel: (event) => emit("wheel", event),
            onKeydown: (event) => emit("keydown", event),
            onTouchstart: (event) => emit("touchstart", event),
            onTouchmove: (event) => emit("touchmove", event),
          },
          [h("div", { class: "kt-conversation-list" }, content)],
        ),
      ])
    }
  },
})
