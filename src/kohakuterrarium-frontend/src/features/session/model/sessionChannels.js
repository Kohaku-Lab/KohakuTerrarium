/**
 * A session's channels as people see them. A creature's direct channel (the
 * message alias a recipe creates under its name) is not a channel anyone
 * designed, so it is never listed.
 */
export function visibleChannels(instance) {
  const names = new Set((instance?.creatures || []).map((c) => c.name))
  return (instance?.channels || []).filter((ch) => !isDirectChannel(ch, names))
}

/**
 * Whether `channel` is a creature's direct channel. The server's `direct`
 * flag decides; without one (an older server), a name shared with a creature
 * in `creatureNames` does.
 */
export function isDirectChannel(channel, creatureNames) {
  if (typeof channel?.direct === "boolean") return channel.direct
  return creatureNames.has(channel?.name)
}
