---
name: image_gen
description: 'Generate or edit a raster image. Use it whenever a picture, mockup or photo edit helps. Not for diagrams from code - use bash to render the source.'
category: builtin
tags: [media]
---

# image_gen

Produces an image from a prompt, or edits images you point it at, with the
ChatGPT-subscription image model (`gpt-image-2.6-sunburst` by default, configurable via the `model` tool option).

## Arguments

| Arg | Type | Req | Description |
| --- | --- | --- | --- |
| prompt | string | yes | A scene to create, or the changes to make |
| transparent_background | boolean | no | Transparent background, for cutouts and stickers; default false |
| referenced_image_paths | array | no | Edit only: local images to edit, at most 5; omit for a new image |
| num_last_images_to_include | integer | no | Edit only: how many recent conversation images to edit, newest first, 1 to 5; omit for a new image |
| gif | object | no | Looping GIF with `frame_count` 2-16 and `frame_duration_ms` 20-2000; only when the tool's `gif` option is on |

## Behavior

- For a new image pass only `prompt`; pass one image argument to edit.
- Edits keep the source's transparency only when `transparent_background` is true.
- Use `num_last_images_to_include` only for images that have no file; it takes the smallest window that covers every target.
- The result is an image in the tool result, saved as a session artifact.

## Limits

- Needs the Codex login (`kt login codex`); works on any model once signed in.
- Size, quality and still-image format are chosen by the backend.
- One image per call; a call takes up to a few minutes.
