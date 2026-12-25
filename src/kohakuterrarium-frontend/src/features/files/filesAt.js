/** The files of the machine a session works on. */

import { filesAPI } from "@/platform/api/api"

export const THIS_SERVER = "_host"

/** `filesAPI` for the files of `node`. */
export function filesAt(node) {
  return !node || node === THIS_SERVER ? filesAPI : filesAPI.at(node)
}
