---
name: image_gen
description: 'Generate or edit a raster image. Use it whenever a picture, mockup or photo edit helps. Not for diagrams from code - use bash to render the source.'
category: builtin
tags: [media]
---

# image_gen

Makes an image from a prompt, or changes one, with the picture model the user chose.

## Arguments

| Arg | Type | Req | Description |
| --- | --- | --- | --- |
| prompt | string | yes | A scene to create, or the changes to make |
| title | string | no | A new image's short name, also of its file |
| pearl | string | no | The image to change, by its id; `i_...@1` goes back to version 1 |
| referenced_image_paths | array | no | Images to work from: files or ids |
| num_last_images_to_include | integer | no | How many recent conversation images to work from |
| transparent_background | boolean | no | For cutouts and stickers |
| aspect_ratio | string | no | Such as `16:9` |
| resolution | string | no | `1K` to `8K`, as far as the model has it |
| quality | string | no | `low`, `medium` or `high` |
| n | integer | no | How many variants, 1 to 10; each one costs |
| gif | object | no | Looping GIF, only with the `gif` option on |

## Behavior

- The result names the image's id, version and file.
- `pearl` makes the next version of that image, so the user can compare the two;
  `title` alone makes a new one.
- For a set that belongs together make the first, then pass its id in
  `referenced_image_paths` for the others, each with its own `title`.

## Reference

- Needs a sign-in or a key of a service that draws: `kt login codex`, or a key of
  OpenAI, Gemini or OpenRouter. The model of the conversation can be any.
- How many images it works from depends on the model: 5 with ChatGPT and Grok, 14 with
  Gemini, 16 with OpenAI. It takes up to a few minutes.
- An aspect ratio or a resolution the model does not have is refused before anything is
  drawn, with those it has. With ChatGPT the backend chooses size and quality itself.
- `num_last_images_to_include` is gone when the user has set the number.
- `gif` takes `frame_count` 2-16 and `frame_duration_ms` 20-2000.
- To put an image into the project, copy its file.
