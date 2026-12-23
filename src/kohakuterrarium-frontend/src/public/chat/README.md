# Chat composer file-paste hooks

`ChatComposer` is a controlled component exported by `@kohakuterrarium/chat-ui`.
Its optional file-paste props let a host insert references instead of attachments:

- `pastedFilesText(files)` (default `null`) receives the pasted `File[]` and returns
  a string or a promise of a string. A nonempty string replaces the selection
  captured at paste time. An empty result or a thrown/rejected lookup falls back
  to the normal attachment validation and `attachmentTransform` flow. Plain-text
  pastes do not call this hook.
- `pasteContext` (string, default `""`) identifies the current draft. Hosts that
  reuse a composer across drafts must change it whenever the draft identity
  changes, even when both drafts contain identical text.

Pending paste results are discarded after input/model changes, context changes,
disabling, or unmounting. The same guard covers asynchronous attachment fallback.
Moving only the caret does not invalidate the paste-time selection. Path insertion
emits the usual `update:modelValue` and `input` events; it never submits a message.

The desktop session composer supplies a JSON-encoded tuple of instance id,
instance generation, graph id, and tab key as `pasteContext`. This invalidates
pending pastes even when a session is rebound with the same tab key. It resolves
native clipboard paths through `hostBridge`. Windows Tauri reads Explorer file
paths; unsupported shells and clipboard formats retain attachment behavior.

## What to attach

With `hostAttach` (default `false`) the composer has one attach button, labelled
`labels.attach`, that emits `attach`. The host asks what to attach in its own way
and passes the chosen files to the exposed `addFiles(files, kind)`, where `kind` is
`"image"` or `"file"`. The size limits and `attachmentTransform` apply as usual.
