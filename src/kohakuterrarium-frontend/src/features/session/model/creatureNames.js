/**
 * The name behind each creature id of a session (`Map`): of its creatures, and of
 * those that left one of its channels.
 */
export function creatureNames(instance) {
  const names = new Map()
  for (const channel of instance?.channels || []) {
    for (const line of channel.attendance || []) names.set(line.creature_id, line.name)
  }
  for (const one of instance?.creatures || []) names.set(one.creature_id, one.name)
  return names
}
