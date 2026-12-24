---
name: image_gen
description: 'Generate or edit a raster image. Use it whenever a picture, mockup or photo edit helps. Not for diagrams from code - use bash to render the source.'
category: builtin
tags: [media]
---

# image_gen

Makes an image from a prompt, or changes one, with the ChatGPT-subscription
image model (option `model`).

## Arguments

| Arg | Type | Req | Description |
| --- | --- | --- | --- |
| prompt | string | yes | A scene to create, or the changes to make |
| title | string | no | A new image's short name, also of its file |
| pearl | string | no | The image to change, by the id its result gave; `i_...@1` goes back to version 1 |
| referenced_image_paths | array | no | Images to work from: files or ids |
| num_last_images_to_include | integer | no | How many recent conversation images to work from, newest first |
| transparent_background | boolean | no | For cutouts and stickers; default false |
| gif | object | no | Looping GIF: `frame_count` 2-16, `frame_duration_ms` 20-2000; only with the `gif` option on |

## Behavior

- The result names the image's id, version and file.
- `pearl` makes the next version of that image, so the user can compare the two;
  `title` alone makes a new one.
- For a set that belongs together make the first, then pass its id in
  `referenced_image_paths` for the others, each with its own `title`.
- To put it into the project, copy its file.

## Limits

- Needs the Codex login (`kt login codex`), with any model.
- At most 5 images to work from, one image per call; it takes up to a few minutes.
- The backend chooses size and quality.
