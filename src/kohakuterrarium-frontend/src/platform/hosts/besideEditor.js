import { editorHere, inEditor } from "@/platform/desktop/vscode/editor"
import { useHostsStore } from "@/platform/hosts/hosts"
import { besideServer } from "@/platform/hosts/sameComputer"

/** Whether VS Code around this page has the files of the server it shows. */
export const besideEditor = () =>
  inEditor() && editorHere() && besideServer(useHostsStore().activeHost)
