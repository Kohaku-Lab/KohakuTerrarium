/**
 * What makes a field hide a key. With a type of `password` browsers offer to save the key
 * as the password of KT, in a window over the page.
 */
export function secretField() {
  if (globalThis.CSS?.supports?.("-webkit-text-security", "disc"))
    return { type: "text", style: "-webkit-text-security: disc" }
  return { type: "password" }
}
