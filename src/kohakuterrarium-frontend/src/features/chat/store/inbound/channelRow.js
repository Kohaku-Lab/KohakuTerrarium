/** A message of a channel as a row of its conversation. */

/** The time of a message as ISO text: from `ts` in seconds, else the text it came with. */
function timeOf({ ts, timestamp }) {
  const seconds = Number(ts)
  if (seconds > 0) return new Date(seconds * 1000).toISOString()
  return Number.isFinite(Date.parse(timestamp)) ? timestamp : ""
}

/**
 * `source` is a frame or a recorded message, `body` its normalized content.
 * Only creatures have a `senderId`; `quote` (`{ sender, sender_id, text }`)
 * tells how the message begins that this one answers, `answeredBy` names the
 * creatures that answered it in their own chat; one that settled something is `decided`.
 * `model` is the one that wrote it, `provider/name[@variations]`, where the record knows it.
 */
export function channelRow(source, body, id) {
  return {
    id,
    ...(source.message_id != null ? { message_id: source.message_id } : {}),
    role: "channel",
    sender: source.sender || "",
    senderId: source.sender_id || "",
    ...body,
    replyTo: source.reply_to || "",
    answeredBy: source.answered_by || [],
    ...(source.decided ? { decided: true } : {}),
    ...(source.model ? { model: source.model } : {}),
    quote: source.quote || null,
    timestamp: timeOf(source),
  }
}
