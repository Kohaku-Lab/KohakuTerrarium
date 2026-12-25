/** How the file view shows a file, by extension. */

const IMAGE = /\.(?:png|jpe?g|gif|webp|avif|bmp|ico|svg)$/i
const VIDEO = /\.(?:mp4|webm|mov|m4v|ogv)$/i
const AUDIO = /\.(?:mp3|wav|ogg|flac|m4a|aac)$/i
const BINARY =
  /\.(?:zip|tar|gz|7z|rar|whl|exe|dll|so|dylib|bin|db|sqlite|parquet|npy|npz|safetensors|ckpt|pth?|onnx|gguf|kohakutr(?:-v\d+)?|docx?|xlsx?|pptx?|tiff?|mkv)$/i

/** One of image, pdf, video, audio, markdown, html, binary, text. */
export function fileKind(path) {
  const name = String(path || "")
  if (IMAGE.test(name)) return "image"
  if (/\.pdf$/i.test(name)) return "pdf"
  if (VIDEO.test(name)) return "video"
  if (AUDIO.test(name)) return "audio"
  if (/\.(?:md|mdx|markdown)$/i.test(name)) return "markdown"
  if (/\.html?$/i.test(name)) return "html"
  return BINARY.test(name) ? "binary" : "text"
}

/** Kinds that also have a text source to switch to. */
export function hasSource(path) {
  return ["markdown", "html"].includes(fileKind(path)) || /\.svg$/i.test(path || "")
}

const isAbsolute = (path) => /^(?:[\\/]|[A-Za-z]:|~[\\/])/.test(path)

/** `path` as named inside the file `from`: beside that file, unless it is absolute. */
export function besideFile(from, path) {
  const folder = String(from || "").replace(/[^\\/]*$/, "")
  if (!folder || isAbsolute(path)) return path
  let joined = folder + path
  // Fold "." and "folder/.." so the path reads as a person would write it.
  joined = joined.replace(/(^|[\\/])(?:\.[\\/])+/g, "$1")
  for (let last = ""; last !== joined; ) {
    last = joined
    joined = joined.replace(/(^|[\\/])(?!\.\.[\\/]|~[\\/]|[A-Za-z]:)[^\\/]+[\\/]\.\.[\\/]/, "$1")
  }
  return joined
}
