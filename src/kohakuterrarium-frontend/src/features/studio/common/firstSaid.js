/** The first sentence of a description that is written for a model. */
export const firstSaid = (text) =>
  /^.*?(?:[.!?](?=\s|$)|[。！？])/s.exec(String(text || "").trim())?.[0] ||
  String(text || "").trim()
