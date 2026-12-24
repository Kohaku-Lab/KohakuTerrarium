---
name: video_gen
description: 'Generate a video from a prompt. Use it whenever motion or a short clip helps the user. Not for still images - use image_gen.'
category: builtin
tags: [media]
---

# video_gen

Submits a video generation job and returns the result when it completes.

## Arguments

| Arg | Type | Req | Description |
| --- | --- | --- | --- |
| prompt | string | yes | What to produce |
| title | string | no | Its short name, also of its file |
| input_image | string | no | Image to start from: public URL, local path, id of an image you made, artifact URL, or `latest` |
| duration | integer | no | Seconds, 1 to 15 |
| aspect_ratio | string | no | A ratio such as `16:9`, `9:16`, `1:1` |
| resolution | string | no | `480p`, `720p` or `1080p` |
| model | string | no | Video model; omit for the configured one |

## Behavior

- Generation is asynchronous and can take minutes.
- In-flight work is not resumed after a restart.
