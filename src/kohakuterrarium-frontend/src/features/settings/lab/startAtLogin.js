/** Whether a machine said that it cannot start at login; one that never said is not such a one. */
export const cannotStartAtLogin = (state) => Boolean(state) && !state.supported
