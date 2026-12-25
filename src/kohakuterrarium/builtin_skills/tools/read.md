---
name: read
description: 'Read a file: numbered text, images, PDFs, sound, video. Use it to inspect any file, and before write or multi_edit. Not for notebooks - use notebook_read.'
category: builtin
tags: [file, io]
---

# read

Returns text with the number of each line and a tab before it, images, or text and an
image of each page of a PDF. A sound or video is played to you if you can take it; else
you get its length, loudness and pictures.

## Arguments

| Arg | Type | Req | Description |
| --- | --- | --- | --- |
| path | string | yes | File to read |
| offset | integer | no | First line (from 1), PDF page or second of a recording |
| limit | integer | no | How many lines, pages or seconds |

## Behavior

- Reading a file is what unlocks `write` and `multi_edit` on it; both refuse
  otherwise, and refuse again if the file changed since you read it.
- One call gives 2000 lines or about 25,000 tokens; the end of the output says
  which `offset` goes on. Images may have 20MB.
- In the text of a PDF `|` separates the cells of a table; the page's picture
  settles what is unclear.
- PDFs over 20 pages need offset and limit.
- A missing path gets the files of that name.
- Binary files are rejected; open them with a library through `python`.

## Limits

- Text in UTF-16 or an old encoding of Windows (Big5, GBK, Shift JIS, cp1252 ...)
  is recognized and named at the end; edits keep the encoding and the line endings.
- Image formats: png, jpg, jpeg, gif, webp. An svg is read as text. Convert anything else first.
- Lines longer than 2000 characters are cut with a notice; `limit=1` shows one whole.

## Reference

### Output format

```
1	first line content
2	second line content
```

### PDF paging

`offset` and `limit` count pages, so `offset=5, limit=10` reads pages 5-14.

### Sound and video

`offset=90, limit=30` plays from 1:30 to 2:00. The first line of the answer has the length,
the size of the picture, channels, sample rate, loudness (LUFS) and true peak (dBFS) of the
part you asked for, so you can also measure a mix you cannot hear. A model that sees and
does not hear gets a spectrogram of that part: which tones are in it, how strong and when.
A shorter part shows more, of a video pictures that lie closer together.

### Dependencies

PDF support depends on optional dependencies; report the error to the user if
it is unavailable rather than falling back silently.
