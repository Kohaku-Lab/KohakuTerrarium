---
title: Your first package in Studio
summary: Say what a creature shall do, give it a tool of its own, and take it to another computer.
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

## Step 1: Say what it shall do

1. At the top of the left column choose **Studio**. It opens your **Local project**, a folder
   of KT for what you make yourself.
2. Under **What shall it do?** write: *Be the clerk of a plant shop and answer the questions of
   customers in one or two friendly sentences.*
3. **Raise it**. On the side **Build** you now talk with the keeper, a creature of KT that
   builds yours. It looks up what KT has, writes the files and tries the result. In the folder
   of your creature it does that without a question. It asks before anything outside of it,
   and before it installs something: then choose **Allow once** or **Deny**.
4. While it works, look at **Try** as well: there the new creature answers. A mark at **Build**
   or **Try** shows where somebody waits for you.
5. When the keeper is done it says what it made. Click the name at the top and call the
   creature `clerk`.

On the right stands what the creature is made of: **Who it is**, **What it thinks with**,
**What it can do** and so on. What the keeper touched carries the word **changed**, with
**Before and after** and **Take back**. A click on a part opens it, and you change it by hand.

Without the keeper: **Start empty** gives you a creature that only talks, and **Copy one…**
begins with one you have.

## Step 2: Try it

Under **Try**, write *Does a fern like the sun?* The creature answers with the files as they
are now, and it works in a folder of its own, away from yours.

Is an answer not what you want? Go to **Build** and say so: *It should mention that a Boston
fern is safe for cats.* The keeper changes the part that is wrong and sends the message again.

## Step 3: A tool of its own

The keeper also writes tools when what you ask for needs one. This one you make yourself:

1. On the right open **What it can do**. Under **This workspace** choose **Make your own…**,
   then **A tool it can call**.
2. Start from **Return a value** and name it `reserve`. Under **What is it for?** write *Reserve
   plants for a customer.*: the model reads this when it decides whether to call it. The tick
   beside `clerk` is set: the tool is plugged into it.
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
6. Go back to `clerk`, choose **Try** and write *Please reserve three ferns.* The call of
   `reserve` stands in the conversation with what the tool gave back.

When you are content, choose **Run** at the top right, then the folder it works in and
**Start**: that is a session like any other, in **Terrarium**. A session that runs already keeps
what it began with; after a change in Studio, **Run** starts a new one.

## Step 4: Where the files are

The first page of Studio shows the folder at the bottom; a click copies it. In it are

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

1. On the first page of Studio, under **Use it on another computer**, choose **Make a
   package…**.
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
