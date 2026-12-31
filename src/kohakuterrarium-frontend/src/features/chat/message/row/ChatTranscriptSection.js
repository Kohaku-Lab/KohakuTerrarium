import { Fragment, cloneVNode, defineComponent, h } from "vue"

import "./chat-transcript-section.css"
import { SteadyText } from "@/design/dom/SteadyText"
import { ASKS_SIGN } from "@/design/signs.js"
import { endsAnswer } from "@/features/chat/message/answers.js"
import { provideDecisions } from "@/features/chat/tools/decisions.js"
import { provideJoinedCalls } from "@/features/chat/tools/joinedCalls.js"
import { keptRows } from "./keptRows"
import { provideLaterParts } from "./laterParts"
import { provideMessageEditDrafts } from "./messageEditDrafts"
import { rowFacts } from "./rowFacts"
import { inboundGrouper, inboundRuns } from "@/features/chat/store/inbound/inboundGroups.js"

const objectKeys = new WeakMap()
let nextObjectKey = 0

function objectKey(message) {
  if (!objectKeys.has(message)) objectKeys.set(message, nextObjectKey++)
  return objectKeys.get(message)
}

const explicitKey = (id) => (id == null ? null : `message:id:${typeof id}:${String(id)}`)

function messageKey(
  message,
  explicit,
  absoluteIndex,
  previousKeys,
  reservedKeys,
  duplicateExplicitKeys,
  usedKeys,
) {
  const isObject = message && typeof message === "object"
  const previous = isObject ? previousKeys.get(message) : null
  if (previous && !usedKeys.has(previous)) return previous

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
    // It waits for an answer of the user.
    processingAsks: { type: Boolean, default: false },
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
    // `(message)` gives what stands below the row that a message is drawn in, or null.
    below: { type: Function, default: () => null },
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
    const { coveredBy } = provideJoinedCalls(() => props.messages, isDecision)
    let viewport = null
    let previousKeys = new WeakMap()
    const groupOf = inboundGrouper()
    const factsOf = rowFacts()
    const setViewport = (element) => {
      if (!element || element === viewport) return
      viewport = element
      emit("viewport-ready", element)
    }
    const reply =
      (message) =>
      (actionId, values = {}) =>
        emit("reply", { message, actionId, values })
    const { moved } = provideLaterParts()
    const rows = keptRows((key, message, { explicit, ...context }) =>
      cloneVNode(props.renderMessage(message, { ...context, reply: reply(message) }), {
        key,
        "data-message-key": explicit == null ? key : String(explicit),
      }),
    )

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
      const messages = [...props.messages]
      const facts = messages.map(factsOf)
      const ids = facts.map(({ id }) => id)
      const explicitKeys = ids.map(explicitKey)
      const explicitCounts = new Map()
      for (const explicit of explicitKeys) {
        if (explicit) explicitCounts.set(explicit, (explicitCounts.get(explicit) || 0) + 1)
      }
      const duplicateExplicitKeys = new Set(
        [...explicitCounts].filter(([, count]) => count > 1).map(([key]) => key),
      )
      const reservedKeys = new Set()
      for (const message of messages) {
        if (message && typeof message === "object") {
          const previous = previousKeys.get(message)
          if (previous) reservedKeys.add(previous)
        }
      }
      const usedKeys = new Set()
      const nextKeys = new WeakMap()
      const rowKeys = messages.map((message, index) => {
        const absoluteIndex = props.messageOffset + index
        const key = messageKey(
          message,
          explicitKeys[index],
          absoluteIndex,
          previousKeys,
          reservedKeys,
          duplicateExplicitKeys,
          usedKeys,
        )
        usedKeys.add(key)
        if (message && typeof message === "object") nextKeys.set(message, key)
        return { key, explicit: ids[index] }
      })
      let drawnTo = 0
      for (const [start, runEnd] of inboundRuns(facts, ({ inbound }) => inbound)) {
        if (start < drawnTo) continue
        const inToolRow = isDecision(messages[start])
        const covered = coveredBy(messages[start])
        const end = covered ? messages.indexOf(covered, start) + 1 : runEnd
        drawnTo = end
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
        const below = () =>
          messages.slice(start, end).forEach((message, at) => {
            const line = props.below(message)
            if (line) content.push(cloneVNode(line, { key: `${rowKeys[start + at].key}:below` }))
          })
        if (inToolRow) {
          below()
          continue
        }
        const isGroup = !covered && end - start > 1
        const message = isGroup ? groupOf(messages.slice(start, end)) : messages[start]
        const absoluteIndex = props.messageOffset + end - 1
        const { key, explicit } = rowKeys[start]
        content.push(
          rows.row(key, message, {
            explicit,
            previousMessage: start > 0 ? messages[start - 1] : props.previousMessage,
            // The last of the messages that this row draws.
            lastMessage: messages[end - 1],
            isFirst: props.messageOffset + start === 0,
            endsAnswer: endsAnswer(facts, end - 1),
            isLastAssistant:
              !isGroup && facts[start].role === "assistant" && absoluteIndex === totalCount - 1,
          }),
        )
        below()
      }
      rows.drawn()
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
              h("span", {
                class: props.processingAsks ? ASKS_SIGN : "kt-transcript-processing__dot",
                "aria-hidden": "true",
              }),
              h("span", { class: "kt-transcript-processing__label" }, [
                h(SteadyText, { text: props.processingLabel }),
              ]),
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
            onScroll: (event) => {
              moved()
              emit("scroll", event)
            },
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
