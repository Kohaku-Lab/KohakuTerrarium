/** The words for how a way is; a new temporary address takes a while to open. */
export const stateKey = (state, way) =>
  state === "opening" && way === "cloudflare_quick"
    ? "remote.state.openingNew"
    : `remote.state.${state}`
