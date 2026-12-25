/**
 * Lets one conversation use files: links in its text open them, and its
 * pictures and kt.ui blocks load them, read as the creature that wrote them.
 */

import { defineComponent, h } from "vue"

import { creatureNameFor } from "@/features/session/model/creatureKeys"
import { provideFileMedia } from "@/features/session/model/files/workspaceMedia"
import { useSessionV2 } from "@/features/session/model/sessionContext"
import { provideFileLinks } from "@/features/chat/markdown/fileLinks"
import { inConversation } from "@/features/chat/markdown/mediaRefs"

/** `{session, creature}` for text under tab key or creature name `who`; a channel or an outside sender falls back to the root. */
export function fileScope(ctx, who) {
  const creatures = ctx.instance.value?.creatures || []
  const name = creatureNameFor(who || "", ctx.chat._rootSourceName)
  const known = creatures.some((c) => c.name === name || c.creature_id === name)
  const isCreature = name && !name.startsWith("ch:") && (known || !creatures.length)
  const fallback = ctx.chat._rootSourceName || creatures[0]?.name || "root"
  return { session: ctx.sessionId.value, creature: isCreature ? name : fallback }
}

/** The URL of a canvas picture, read as the creature that made it. */
export function canvasPicture(ctx, artifact) {
  return inConversation(artifact.content, fileScope(ctx, artifact.tab || ctx.chat.activeTab))
}

/**
 * Provide file links and file media below the calling component; `who()` names the creature
 * the text belongs to. `inSide` marks a side view, which the file can go back to.
 * A file opens in the Workspace while that is shown, else beside the chat.
 */
export function provideConversationFiles(ctx, who, { inSide = false } = {}) {
  provideFileLinks(async (target) => {
    const back = inSide ? ctx.side.value : null
    const payload = { ...target, scope: fileScope(ctx, who()), back }
    if (!(await ctx.openHere?.value?.(payload))) ctx.openSide("file", payload)
  })
  provideFileMedia(() => fileScope(ctx, who()))
}

/** Wraps the one row of a channel message, so its paths resolve for the creature that sent it. */
export const SenderFiles = defineComponent({
  name: "SenderFiles",
  props: { sender: { type: String, default: "" } },
  setup(props, { slots }) {
    provideConversationFiles(useSessionV2(), () => props.sender)
    return () => [slots.default?.()].flat()[0]
  },
})

/** The drawn `row` of `message`, with the paths in it resolved for whoever sent it. */
export const withSenderFiles = (message, row) =>
  message.sender ? h(SenderFiles, { sender: message.sender }, { default: () => row }) : row
