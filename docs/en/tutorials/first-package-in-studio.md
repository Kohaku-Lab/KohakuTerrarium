---
title: Your first package in Studio
summary: Make a creature with a tool of its own in the page, try it, and take it to another computer.
tags:
  - tutorials
  - package
  - studio
---

# First Package in Studio

**Problem:** you want a creature with a tool of your own, you work in the page, and later the
creature should run on another computer too.

**End state:** a creature `clerk` that calls your tool `reserve`, and a package `plant-shop`
that takes both along.

**Prerequisites:** a model is connected (`kt setup`, or the first page of KT).

## Step 1: The creature

1. At the top of the left column choose **Studio**. It opens your **Local project**, a folder
   of KT for what you make yourself.
2. Under **Make something** choose **Just talk**.
3. Name it `clerk`, and write under **What is it for?**: *You are the clerk of a plant shop.*
   On the right you see the files this writes.
4. **Create Creature**.

## Step 2: A tool of its own

1. In the left list of the creature, under **This workspace**, choose **Make your own…**, then
   **A tool it can call**.
2. Start from **Return a value** and name it `reserve`. Under **What is it for?** write *Reserve
   plants for a customer.*: the model reads this when it decides whether to call it. The tick beside `clerk` is set: the
   tool is plugged into it.
3. **Create Tool**. The tool works already: it gives back the text it got.
4. Under **Form** you change the description, the parameters and the code. Make this the last
   line of the code:

   <!-- kt-docs: not run: one line of a function -->
   ```python
   return ToolResult(output=f"Reserved: {args['text']}", exit_code=0)
   ```

5. On the right, under **Try it**, write *three ferns* for `text` and choose **Run it**. KT
   saves the tool and calls it once: what it answers stands there, or the mistake with the
   line it is in.

## Step 3: Try it

Go to `clerk` on the left and choose **Run**, then **Start**. Write *Please reserve three
ferns.* KT asks whether the tool may run: choose **Allow once**. The call of `reserve` shows in the conversation with what the tool gave back.

After a change in Studio, **Run** starts a new session with it. A session that runs already
keeps what it began with.

## Step 4: Where the files are

The overview of Studio shows the folder at the top; a click copies it. In it are

```text
creatures/clerk/config.yaml
creatures/clerk/prompts/system.md
modules/tools/reserve.py
```

You can change them with any editor. In configs the folder is called `@`, so your creature is
`@/creatures/clerk`, in a terminal too: `kt ui @/creatures/clerk`.

## Step 5: Make a package

`@` is a different folder on every computer, so copying these files elsewhere does not work.
A package has a name of its own:

1. At the bottom of the overview choose **Make a package…**.
2. Name it `plant-shop` and choose where its folder goes. `clerk` is ticked, and `reserve`
   comes with it.
3. **Make it**. KT writes the folder, changes `@/…` into `@plant-shop/…`, and installs the
   package from there.

The package is a copy: what you change in the local project does not change it. To go on
working on the package, choose **Open it in Studio**; it also stands under **Packages** in the
list of workspaces.

## Step 6: On the other computer

Take the folder `plant-shop` there, as a folder or a zip file, or push it to a git address. Then, in the page of that
KT, **Library** → **Install from source** with the folder, the zip file or the address, or in a terminal:

```bash
kt install ./plant-shop
kt ui @plant-shop/creatures/clerk
```

Does the creature use another package, such as `kt-biome`? KT puts it into `kohaku.yaml`, and
it is installed along with yours. One that exists only on your computer cannot come along: the
page names it when the package is made, and the `README.md` too. A Python library that your
tool imports goes into `kohaku.yaml`:

```yaml
python_dependencies:
  - rapidfuzz>=3
```

## Where to go after

- [First Package](first-package.md): the same by hand, with a plugin that has a setting and a
  test.
- [Share a package](sharing-a-package.md): versions, updates and the marketplace.
- [Packages](../guides/packages.md): what else a package can hold, and how to publish it.
- [Creatures](../guides/creatures.md): everything a creature's config can say.
