/** Who gave the pearl of the row `session`, which then holds nothing else; "" for one of a session. */
export const giverOfPearl = (session) =>
  session?.given?.kind === "pearl" ? session.given.by || "" : ""
