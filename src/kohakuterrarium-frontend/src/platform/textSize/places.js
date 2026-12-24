/**
 * The places of the page whose text has a size of its own, in the order Settings lists them.
 * `usual` is the size without a choice, 1 being that of the page around it, and `phone` the
 * same in the phone layout, where that is another; `min` and `max` are the ends of the range.
 * The name shown is the text `textSize.place.<name>`.
 */
export const TEXT_PLACES = {
  // The messages and the message field of a conversation in a session.
  chat: { usual: 1, min: 0.7, max: 1.6 },
  // The same in a node opened on the graph, and the details of that node.
  graphChat: { usual: 0.9, min: 0.6, max: 1.6 },
  graphDetails: { usual: 0.9, min: 0.6, max: 1.6 },
  // The rows of the file tree and of the files a creature touched.
  files: { usual: 1.1, phone: 1, min: 0.8, max: 1.8 },
  // A file: the editors, the rendered page, the read-only view and the comparisons.
  fileText: { usual: 1.1, phone: 1, min: 0.7, max: 2 },
  // A document or a text on the canvas.
  canvas: { usual: 1, min: 0.7, max: 1.8 },
}
