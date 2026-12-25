/** The rhythms of a Gem and their times of day. */

/** The times of day a rhythm has of its own; `slots` are those of each. */
export const ownTimes = (slots, rhythm) => slots[rhythm] || ["09:00", "21:00"]

/** The fixed times of `rhythm` with these settings: chosen ones belong to the rhythm that is set. */
export const timesOf = (settings, slots, rhythm = settings.rhythm) =>
  rhythm === settings.rhythm && settings.slots.length ? settings.slots : ownTimes(slots, rhythm)

/** The order the setup offers them in. */
export const RHYTHMS = ["patrol", "day", "steady"]
