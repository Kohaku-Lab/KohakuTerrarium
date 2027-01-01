---
title: Several computers (laboratory)
summary: One team over several computers. Let other machines join this KT with one line, choose where each creature runs, and what happens while a machine is away.
tags:
  - guides
  - laboratory
  - multi-node
  - serving
---

# Several computers

Let your other computers join this KT, and each creature runs where its work is: on the machine with the
graphics card, on the laptop with the files, on a server, on a phone. They are still one team in one
conversation: channels, answers, group tools and drives go from machine to machine, and you see and steer all of
it from one page.

A computer that joins has a KT of its own. Two other pages are for less than that:

- [Work on a server or in a container](work-elsewhere.md): only commands and files are there, nothing is
  installed, the creature stays here.
- [Use from outside](use-from-outside.md): the page of this KT on another device.

In the texts for administrators the computer others join is the **host**, one that joined is a **worker**, and
all of them together are the **laboratory**.

## Where to set it

| To do | Web page, desktop app | ktui | Command line |
|---|---|---|---|
| [Add a server over SSH](#add-a-server-you-reach-with-ssh) | Settings → **Machines** → **A server you reach with SSH** → **Add** | `/machines` → **add a machine** → **Add a server over SSH** | `kt machine add user@server` |
| Let other machines join | Settings → **Machines** → **Let other machines join** | `/machines` | `kt serve start --mode lab-host` on the first machine |
| Join a machine | Settings → **Machines** → **Copy command** | `/machines` → **add a machine** → **Add one from this network** gives the line for it | `kt lab-client` on the second machine |
| [Let one of another network join](#let-a-computer-of-another-network-join) | Settings → **Machines** → **From another network** → **Open** | `/machines` → **add a machine** → **Add one from another network** | `kt serve tunnel --machines` |
| Join from another network | Settings → **Machines** → **Join another KohakuTerrarium**, on that computer | | `kt join <address> <code>` there |
| Remove such a computer for good | Settings → **Machines** → **Remove** in its row | `/machines` → **change one** | `kt serve tunnel remove <id>` |
| Start a creature on it | **New session** → **Run on** | | |
| Add one there to a session | **Add to session** → **Creature** | Graph page → `a` | |
| Give it its own keys | Settings → **Providers** → **Manage on** | | `kt login` on that machine, with its `KT_CONFIG_DIR` |
| [Disconnect it](#disconnect-a-machine) | Settings → **Machines** → the machine's menu | `/machines` → **change one** | Ctrl+C on that machine |
| Connect it again | Settings → **Machines** → its row → **Connect again** | `/machines` → **change one** | Enter in the terminal of the worker, or `kt service join` there |
| Block it | Settings → **Machines** → the machine's menu | | |
| Let a blocked machine join again | Settings → **Machines** → its row → **Unblock** | | |

**Run on** and **Manage on** appear while another machine is connected.

## When to use it

- A creature needs what another computer has: a graphics card, a large memory, files, a program, a network.
- What it does must not touch the computer you work at: a virtual machine, an old laptop, a server.
- Work has to go on while your own computer is off: let a server be the host, or let the creatures run on one.
- A machine has a login of its own, such as another ChatGPT subscription. One without borrows
  [the logins of the host](#per-worker-provider-credentials).

One computer alone needs none of this.

## Which way for which computer

- **A server you reach with `ssh user@server`**: [add it with that](#add-a-server-you-reach-with-ssh). Nothing has to be
  done there, wherever it is.
- **A computer in your own network**: [let it join](#let-machines-join-from-the-page) with one line.
- **A computer outside, without SSH**: [pair it over a tunnel](#let-a-computer-of-another-network-join),
  `kt serve tunnel --machines` here and `kt join <address> <code>` there.

## Add a server you reach with SSH

Settings → **Machines** → **A server you reach with SSH**: type what you would give to `ssh`, such as
`dev@vps.example` or a name of your SSH config, and press **Add**. In a terminal, while KT runs:

```bash
kt machine add dev@vps.example
```

After a minute or two the server is a machine of this KT, and **New session** → **Run on** lists it. KT does the rest
by itself:

1. It logs in with your own `ssh`, so your keys, agent, SSH config and jump hosts count. A server that is new to this
   computer shows its fingerprint once: compare it and press **It is this server**. KT asks for no password and keeps
   none; for a server that wants one there is [one line](#a-server-that-asks-for-a-password).
2. It looks for a KT there. One of yours that fits is used as it is. Otherwise KT installs itself in a folder of its own,
   with a Python of its own, about 700 MB in all, and touches no other Python there. No administrator rights are needed.
   A server without internet gets the libraries from this computer.
3. It starts KT there and connects through the SSH line. No port is opened on either side, and no other user of the
   server can join or listen.

**When the line breaks**, because the laptop sleeps, the network changes or KT here restarts, KT connects again by itself.
The creatures there [go on meanwhile](#when-a-worker-is-away). As long as a creature is in a turn, a command runs, a
terminal is open, or a Drive or a timer goes on, KT there stays, however long the line is away. When nothing works there
and this KT has not come for 24 hours, not counting the time the server sleeps, it ends; it starts again when this KT is
back. Another number of hours is `ends_without_host_hours` in `client.yaml` of its folder.

**What KT puts there** is all in `~/.local/share/kohakuterrarium`, and the page shows the folder and its size. When the home
folder is small, name another one under **More**, or `kt machine add dev@vps.example --folder /scratch/dev`. It needs
1 GB free while it installs.

**Remove** asks whether KT there goes too: **Remove it, and KT there** ends the work and deletes that folder;
**Remove it here only** ends the work and leaves the files. In a terminal: `kt machine remove NAME`, with `--keep` for
the second. Before KT there is deleted it sends what this KT does not have yet, also from a server you had disconnected.
When that does not work, KT says so and deletes nothing there, unless you say yes to losing it (`--anyway`).

- **When something is in the way** the row says what it is and what to do: no key fits, no room, no build for that
  processor. **Try again** does so at once; what passes by itself is tried again without you.
- **Several login nodes behind one name** and a shared home folder: KT remembers on which one the worker runs, goes there,
  and starts no second one beside it. When that node is off, it goes on at another one after about two minutes.
- **The versions** of KT here and there may differ. The one there is renewed at its next start.
- **With user accounts** only administrators add servers, since KT uses the SSH login of the computer it runs on.
  **More** chooses whose machine it is.
- The server runs Linux or macOS, on x86-64 or ARM. For Windows and Alpine Linux, use one of the other ways.
- One KT keeps these lines. A second one with the same config folder, also on another computer that shares it, says so and
  takes over when the first one ends.

### A server that asks for a password

KT logs in by itself, so it needs an SSH key. When the server takes only your password so far, the row shows one line for
a terminal of the computer KT runs on:

```bash
kt machine add dev@vps.example
```

It says what it does first: it takes a key of yours that opens without a passphrase, or makes a new one where you have
none (`~/.ssh/id_ed25519`), and adds the public half to `~/.ssh/authorized_keys` at the server. `ssh` asks for the password
once; KT does not see it. No key you have is replaced. Then KT goes on by itself, on the page too. It works the same on
Windows.

**A server that wants a password or a second factor at every login**, even with a key, cannot be kept this way, unless a
login of yours stays open (`ControlMaster` and `ControlPersist` in your SSH config, not on Windows). Install KT at the
server and [join it with `kt join`](#let-a-computer-of-another-network-join).

To have only commands and files at the server, without a KT there, see
[Work on a server or in a container](work-elsewhere.md).

## Let machines join, from the page

Settings → **Machines** → **Let other machines join** opens an address where other
computers join this KT. It is off until you switch it on, works at once without a
restart, and touches no running session.

| Choice | Where KT listens |
|---|---|
| **In my home network** (recommended) | At the address of this computer in its network, which KT finds by itself. The connection is [not encrypted](#encryption-between-the-machines). |
| **Only on this computer** | At `127.0.0.1`: for another KT on this computer, or behind your own proxy or tunnel. |

**More** holds the port (8100), an address of your own and a new pass code. The own
address may be:

- an IP address of this computer, when it has several: KT listens there,
- a name of this computer: KT listens where it would without it, and the command names it,
- the `ws://` or `wss://` address of your proxy or tunnel: only the command names it.

**Add a machine** → **Copy command** gives one line for the terminal of the other
computer, with address and pass code in it. KT must be installed there; **Name and start…** shows the
line that installs it. The machine is named after that computer; the same window sets
another name, takes another account, or makes a command that also
[starts it when you log in](#start-a-worker-when-you-log-in).

- **Switching it off** disconnects the machines. Their creatures go on there, and the
  page says beforehand how many there are. The machines show as away until you switch
  it on again and they come back by themselves.
- **After a restart** of KT it is open again if it was on.
- **When the address of this computer changes** KT opens at the new one and the page
  shows it. A machine that joined at the old address needs the command once more: the
  page says so beside it, and so does the terminal there. The name of this computer as own address, or a fixed address in the router, avoids that.
- **When it cannot open**, because another program has the port or there is no network,
  the page says so in one sentence, and KT tries again by itself.
- **Nothing happens on the other computer?** The firewall of this one may block the port.
  Windows asks on the first use; allow it for private networks.
- **WSL and Docker on this computer** have a `127.0.0.1` of their own, so the command for
  that address does not work there. With Docker Desktop, keep **Only on this computer**
  and put `host.docker.internal` in as own address. For WSL, choose
  **In my home network**, and let the firewall of Windows pass the port; only in WSL's
  `mirrored` network mode is `127.0.0.1` the one of Windows.
- **A second KT on this computer** joins at the address the page shows, not at
  `127.0.0.1`, while **In my home network** is chosen. `kt client` names the right
  address when it finds nothing at `127.0.0.1`.

With user accounts only an administrator sees the switch and may change it. Settings →
**Security check** lists an address that is open in your network, with a button that closes it.

A KT started with `--mode lab-host` is open as its flags say until it starts without
them, and the page shows no switch.

## Let a computer of another network join

A laptop at the office, a server in a data centre or the computer of a friend joins over a tunnel that KT runs.
You pair it as you pair a phone: a code that works once, a number to compare, one press.

**On this computer**

1. Settings → **Machines** → **From another network** → **Open** beside a way. They are
   [those for a phone](use-from-outside.md#the-ways-in), with the same setup: the temporary Cloudflare address
   (experimental), your own domain at Cloudflare, or ngrok. Several can be open side by side, each with its own
   **Close**; a computer stays with the address it joined at.
2. **Add a computer** shows a command with an address and a code. The code works for 5 minutes and for one
   computer.

**On the other computer**, where KT is installed

3. Run the command, `kt join <address> <code>`, or enter both in its Settings → **Machines** → **Join another
   KohakuTerrarium**. It shows a number.
4. The same number is asked about here. Press **Same number, allow**. The number says that it is your computer
   that asks, and not another one that has the code. It does not tell whether the company of the tunnel, which can
   read the line, changed something in the moment of pairing.

It works for this KT from then on. As with `kt client`, it does so in the terminal the command runs in, and
`kt client` alone starts it again. With **Join again whenever you log in to that computer** ticked, the
command ends in `--at-login`: the computer works in the background and
[starts at every login](#start-a-worker-when-you-log-in). When the page of the other computer joins, it works in the
background at once, and a switch in its row has it start at login.

**What joining allows.** The creatures of this KT run on the other computer, with its files and programs, and
whoever uses this KT can open a terminal there. This computer sends it the conversations of those creatures and
[the model logins they need](#per-worker-provider-credentials).

**What the address allows.** Only computers you paired get in, and only to work for this KT. The page and its API
cannot be reached there, and the pass code of the home network is not accepted. An address you opened for a phone
lets no computer join until you open the way here too; if both use the same way, they share the address.
Cloudflare or ngrok carries what is sent and can read it.

**When the address changes.** A computer keeps its key and comes back by itself after a break or a restart, as
long as the address stays. With your own domain or ngrok nothing has to be done: the way also opens again by
itself when KT starts. The temporary address is a new one each time it opens, and somebody has to open it after a
restart of KT. The computers then need the new address, without pairing anew: run
`kt join <new address>` there, or press **New address…** in the row on its page Settings → **Machines**.
The row on that page and `kt join` say since when this KT is not reached, and where the new address stands.
**Your machines** here shows the command under each one that looks at an old address. The other computer first makes
sure that the same KT answers and shows its key to no other one. Its creatures go on meanwhile.

**Take one away.** **Remove** in its row under **Your machines**, for a lost laptop for example, ends the connection at once,
and that computer cannot come back, whether it was on or off at that moment. The others notice nothing. The
conversations of its creatures stay on its disk, and a worker that runs has the logins it was lent in its memory: for a
lost computer, change the keys of the providers too. If it also joined
once with the pass code that is good now, it can still come in with that in your home network: KT says so at that
moment and has a button for a new pass code.

**Leave.** On the other computer: **Leave** on its page, or `kt join --leave`. The pairing ends on both sides. Its
folder with the sessions stays, and so does a key, by which it gets its name back when it joins again with a new code.
When this KT cannot be reached at that moment, the other computer says so: press **Remove** here too, as whoever gets
that folder could come in with the key until then.

- One computer can work for several KTs: join each of them. Each has a folder of its own there.
- With user accounts, administrators pair computers. A computer belongs to the account of who allows it, or to
  the one chosen under **Whose machine**, and is removed with that account.
- A paired computer has one name, which it gets here. A name that another machine of this KT ever had is not given
  again, because the conversations of that one belong to it: the new one becomes `laptop-2`. The same computer
  keeps its name when it is paired again.
- Machines that joined with the pass code stay as they are. You need no pairing in your own network.
- [Disconnect](#disconnect-a-machine) and **Block** work as with every machine.
- Both computers need KohakuTerrarium with this function; a host that is older refuses the connection.
- Settings → **Security check** lists the way while it is open.

## Spawn a creature on a worker

**On the page.** **New session** → **Run on** lists this computer and the connected machines. Choose one, then the
creature and its working folder; **Browse…** shows the folders of that machine. The creatures offered are those
installed there and those this KT has: what the other machine lacks, the start brings there, a package in the
version it has here, a creature from a folder as it is. **Add creature** in a running session has **Run on**
too; the new one joins by a channel of the session, or by a new one called `team`.

**In ktui.** `a` on the Graph page asks where the new creature runs, then which one it is and its folder there.

**By a creature.** `group_add_node` takes a `machine`, so a creature starts its helpers where they fit. One that
runs on a worker starts them on workers, never on the host.

**On that machine itself** a package is installed as anywhere, `kt install @kt-biome`, with the same
`KT_CONFIG_DIR` as the worker's `--home-dir` if it has one. In the Library the machine list does it from here.
When the model of a creature needs a package its machine lacks, the chat names it and has a button for it.

A session on another machine is worked on like one of this computer, in the page, on the phone and in ktui:
rename, pin, search, export, move to another project of that machine, or go on from its middle in a new session,
which starts there too. A team over several machines has one name on all of them and stands under the project of
its part on this computer. Such a team cannot be moved to another project or continued from its middle.

A creature that is removed from such a team stays in its session, as on one computer: the session is one row in
every list and in the search, and what the creature did can be read under the creatures that left. Deleting the
session deletes its record on every machine too, and **Restore** brings it back. It is never started again with the
team. Each such creature has a file of its own on its machine and a copy on the host, about 60 KB each for a short
task, for as long as the session is kept.

## Per-worker provider credentials

`Settings → Providers` has a **Manage on:** dropdown that picks the
node whose credential store you're editing.

- **This computer**: keys + Codex tokens land on the host (the lab-host
  process's `--home-dir`).
- **A worker name**: keys + Codex login route to that worker via
  Lab APP; the worker writes to its OWN `--home-dir`. For
  [Codex](#codex-on-a-worker) the page shows an address and a code of the worker.

The local-first lookup means a creature on `worker-gpu-1` looks up
its OpenAI key in:

1. `worker-gpu-1`'s `<--home-dir>/api_keys.yaml`
2. `OPENAI_API_KEY` env on the worker
3. The host's identity store (via the Lab APP `studio.identity`
   namespace), only if (1) and (2) miss. Of
   [several keys](models-and-keys.md#several-keys-for-one-provider) it gives all with their order, and
   both machines know which of them rest or are used up.

The host lends a login while it starts a creature, applies a recipe,
resumes a session or switches a model on that worker: the logins of the models
named there, those of sub-agents and of compaction included. If the host cannot
read the config of a creature, because it lies on the worker, it lends the logins
the worker asks for, at most eight. The logins of the default model
and of the model for compaction serve every creature: a worker that has started one
gets them, also when the model is chosen later. A creature without a model of its own
uses the default model of the worker, and that of the host if the worker has none.

A worker gets a login it was lent again at any time, so a sub-agent with a model
of its own can start hours later. A key you remove or change on the host is
replaced on the worker after its next use, 30 seconds or more after it was lent.

A Codex login is lent as an access token without the refresh token;
the worker asks the host for a new one when it runs out. After the
worker restarts, start a creature or choose its model again to lend it
again. To keep a worker independent of the host, log Codex in on the
worker.

A worker can ask the host only for what running a creature takes, and
other workers only for channel messages. A creature of a worker can have the
host start a child on another worker, but not on the host itself.

## Settings that hold on every machine

Whether creatures ask before changes, **Never ask again, in any conversation** included, and how
many creatures others may start are settings of the whole KT. The host has them, and every
worker follows a change within a second or two; while it is away it keeps what it heard last. The
same settings on the worker's own computer count only for a KohakuTerrarium that runs there by itself.
**Allow everything** pressed on a question of a creature on a worker holds everywhere. What
you [choose for one creature](asking-before-changes.md#one-creature) holds for that one, on
whichever machine it runs. A host or a worker with an
older KohakuTerrarium leaves the worker with the settings of its own computer.

## When a worker is away

A machine that loses its connection keeps its creatures working and joins again by itself. Meanwhile:

| | While it is away |
|---|---|
| Its creatures | Stay in the list and on the graph, grey, with `away since`. The rest of the team goes on, its channels too. |
| Their conversations, pearls and notes | Can be read up to the time shown. A pearl you change is kept in your browser and saved later; notes can be changed only when the machine is back. |
| What you or other creatures write to them | Waits, on disk, and arrives once and in order. You can take yours back until then. |
| A question of theirs | Can be answered at once; the answer waits in the same way. |
| Stop, pause, remove, end | Counts for the team at once, and happens there when the machine is back. **Keep it running** takes it back. |

A machine that hangs is treated the same after about 7.5 seconds without a sign of life. One that is only slow
holds up nobody else: the lists show what it said last, and after 20 seconds `last known` stands at its name.

**Go on without it.** Resume the session on another connected machine: on the page, or with `kt resume NAME --here`
on the host. It belongs to that machine from then on. When the first one comes back it stops its copy, and what it did
alone becomes a branch of the same conversation. A line where the two parted says so (`bay went on by itself from
14:02 to 14:40: 6 messages.`) with **Show them** and **Back**, or the `/branch` command for a terminal. The files it changed stay in the folder on that machine; pictures and
pearls come along. If the session was joined with another or divided meanwhile, it becomes a saved session with the
name of the machine instead.

**When it is back** its sessions run again, also after a restart of that machine or of the host. A turn that was
cut off there waits for **Continue**. One that does not come back says why, on the first page, in History and in its
chat, with **Retry**; `kt serve start --no-resume` turns the coming back off.

How this works between the machines: [Concepts → While a node is away](../concepts/laboratory.md#while-a-node-is-away).

## Disconnect a machine

**Disconnect** parts from a machine until somebody wants it back. It stays off when either
side starts again.

- **On that computer** its creatures go on with their work. The terminal of the worker says
  that it was disconnected, and by which host.
- **Here** the machine shows as disconnected and its creatures as away. What you send them
  waits, and so do their questions.
- **To have it back** press **Connect again** here: the worker asks every few seconds
  whether it may come. Or join again on that computer, with Enter in the terminal of the
  worker or, when it runs in the background, with `kt service join`. On a phone, switch
  **This phone works for the computer** off and on. The pass code stays
  the same.
- **Take off this list**, in the menu of a machine that is away, hides it until it connects.
  Its sessions stay. One that was disconnected can then only be connected on that computer.
- **Block** is the harder one: the machine cannot join, whatever is done there, until you
  unblock it.
- A worker that still runs KohakuTerrarium 2 does not know this: it connects again by itself
  after a moment. The menu says so.

## Start a worker when you log in

On Windows, macOS and Linux a worker can come back by itself whenever you log in to its
computer. It is off until you switch it on, in one of three ways:

- Settings → **Machines**: a switch for each connected machine.
- Settings → **Machines** → **Add a machine** → **Name and start…**: tick **Join again
  whenever you log in to that computer**, and the command you copy does it.
- On the worker's computer:

```bash
kt service install --client --name gpu1 --host-url ws://192.168.1.10:8100 --host-token <token>
kt service status --client
kt service uninstall --client --name gpu1
```

`install` starts the worker at once, in the background. `uninstall` ends it and
keeps its folder. The switch in Settings changes only what happens at the next
login; the worker runs on.

- It needs a login: after a restart the worker is away until you log in, and it ends
  when you log out. It needs no administrator rights.
- On Linux it can do without a login: `sudo loginctl enable-linger <user>` lets it run
  on after a logout, over ssh too, and starts it with the computer. `install` prints
  the command.
- Address, token and name are kept in `client.yaml` of the worker's folder. The token
  is neither in the entry of the system nor in the command line of the running worker. On macOS and Linux only you
  can read the file; on Windows it has the access rights of its folder.
- The folder is `~/.kohakuterrarium`, and `~/.kohakuterrarium-workers/<name>` for
  another worker on the same computer. With `--home-dir` it is the folder with the
  worker's name below that one.
- It writes to `at-login/worker.log` in its folder. When it fails or the host
  refuses it, it is started again after 5 seconds, then after twice as long each
  time, up to 10 minutes.
- After an update of KohakuTerrarium it starts the new version. When the Python it
  was installed with is gone, `status` and Settings say so; install it again.
- When you rotate the pairing token, connected workers that start at login get the
  new one. For others, run `install` again with it. A token you gave the host
  yourself applies again when the host restarts, so it is not passed on.

Windows keeps the entry in the `Run` key of your user, where the list of startup
apps shows it as **KohakuTerrarium worker** (as **pythonw** where KT was
installed with pip into a Python outside of a virtual environment) and can
switch it off; macOS keeps it in
`~/Library/LaunchAgents`. Switching it off under Login Items of macOS works too, but
`status` and Settings still show it as on. Linux keeps it as a systemd unit of your
user in `~/.config/systemd/user`; `systemctl --user disable` switches it off. That needs
a login of your own, at the screen or over ssh, not through `su`, and does not exist in
a container.

On Linux the same command with `sudo` installs a
[unit of the whole computer](deployment-systemd.md) instead. That one starts with the
computer and has a folder of its own below `/var/lib`.

## Files and pictures

The page asks the host only; the host fetches a file from the machine that has it,
over the connection the worker opened. No port has to be opened on a worker.

- When a team works in several folders, on one machine or more, the Workspace tab names
  the shown one over the files; a click on it leads to the others. A file that a creature
  touched is opened on the machine of that creature.
- Pictures and other files a session keeps (`<session>.artifacts/`) are copied to
  the host with the session's record. They stay visible while the worker is away.
  One that had not been copied yet says that its machine is not connected, and
  appears once the machine is back.
- A picture that a message names by its path is read on the machine of its
  conversation, never from the host's disk. While that machine is away it says so.
- When a session goes on on another machine, its pictures are there before its
  creatures start. Files over 8 MB follow once it runs.
- A picture in a channel message goes along to creatures on other machines, made
  smaller above 2 MB.
- Other files stay where they are until you open or download them. Downloads have
  no size limit, videos can jump, and an interrupted download can go on as long as
  the file has not changed.
- Files go in small pieces, fewer at a time on a slow line, so that chat text keeps
  arriving meanwhile. When the connection ends, the transfer ends with an error, and
  an unfinished upload leaves no file.
- With accounts, an account's folder limits hold on every machine.

## Encryption between the machines

The port of the host has no encryption of its own. Over `ws://` between two
computers, others on the network between can read what is sent: the token, the
conversations and the model logins the host lends. Such a connection works; the
host and the worker write a warning to their logs, Settings lists the machine
among the things that are open, and its row in `GET /api/lab/status` says
`private: false`. The addresses of
[Cloudflare and ngrok](#let-a-computer-of-another-network-join) are encrypted up to that company.

It makes no difference on one computer, inside a VPN or through an SSH tunnel.
Otherwise put TLS in front of the host, as in
[Reverse-proxy deployment](deployment-reverse-proxy.md), and give the workers
the `wss://` address. A VPN looks like any other network to KohakuTerrarium, so
the warning stays there.

## Versions and clocks

The host and its workers may run different KohakuTerrarium versions. Only the
laboratory version counts, a number of its own: a worker's may be the same as
the host's or lower. A worker with a higher one is refused and says "the host
is older than this machine: update KohakuTerrarium on the host". So when you
update, update the host first. On the host, Settings > **Machines** names a
machine that could not join for this reason. `GET /api/lab/status` gives `lab_version` and
`kt_version` of the host and of each connected worker.

The machines may have different clocks. The host measures how far the clock of each worker is from its
own; the lists of sessions, and the time at which a silent service is asked again, go by the time of the
host. When it is a minute or more off, Settings >
**Machines** says so at that machine, and `clock_ahead` in `GET /api/lab/status` gives the seconds. The
records inside a session keep the time of the machine that wrote them.

A worker that still runs KohakuTerrarium 2 connects and its sessions can be
read, but its creatures do not answer until KohakuTerrarium is updated there.

## Boot the host from the command line

```bash
# Foreground (recommended while you're setting up)
kt serve start --mode lab-host \
               --foreground \
               --lab-bind 0.0.0.0:8100 \
               --lab-token "$(openssl rand -hex 24)" \
               --home-dir ~/.kohakuterrarium-host

# Daemon (production, exits the terminal)
kt serve start --mode lab-host \
               --lab-bind 0.0.0.0:8100 \
               --lab-token <shared-secret> \
               --home-dir /var/lib/kohakuterrarium/host
```

Flags:

- `--mode lab-host`: accept worker connections in addition to the
  normal web stack. Creatures run on the host as they do without this
  mode, unless you choose a worker for them.
- `--lab-bind host:port`: the WebSocket endpoint workers connect
  to. Use a bind address reachable from your workers; for
  production put it behind nginx / Cloudflare with TLS termination.
  Default: `127.0.0.1:8100`, which only this computer reaches.
- `--lab-token`: shared secret. Every worker presents this in its
  Hello handshake; mismatched tokens are rejected. Without it the
  host makes one, keeps it in `<KT_CONFIG_DIR>/host-token` and shows
  the command that joins a worker with it. With user accounts each account
  has workers of its own, see
  [Workers of an account](authentication.md#layer-4-user-accounts).
- `--home-dir`: re-homes `KT_CONFIG_DIR`. API keys, OAuth tokens,
  LLM profiles, MCP servers, sessions all live under here. Defaults
  to `~/.kohakuterrarium` when omitted.

The web UI still serves on `--host:--port` (default `127.0.0.1:8001`)
exactly as in standalone mode; `--lab-bind` is a *second* listener for
worker connections.

`kt host` is the short form for a server that workers reach at once: it stays in the
foreground, with the workers' port at `0.0.0.0:8100`. The web page is at `127.0.0.1:8001`,
for this computer only; `--host 0.0.0.0` opens it to others. The flags of `kt serve start`,
and address, port, token and config folder of `kt host`, can also stand in environment
variables or in `host.yaml`: see
[Settings of a server without flags](../reference/cli.md#settings-of-a-server-without-flags).

## Connect a worker

On another machine (or another shell on the same machine):

```bash
kt lab-client \
  --host  wss://your-host.example/lab        \
  --token <same-shared-secret>               \
  --name  worker-gpu-1                       \
  --home-dir ~/.kohakuterrarium-workers/gpu1
```

A phone with the KT app joins from its settings, see
[The Android app](use-from-outside.md#the-android-app).

Flags:

- `--host`: `ws://<host>:<lab port>` to reach the host directly; that
  port itself has no TLS. Behind Cloudflare or an nginx proxy that
  adds TLS, use the public `wss://` endpoint; the Lab protocol
  traverses WebSocket-aware proxies unchanged.
- `--token`: must match the host's `--lab-token`.
- `--name`: the node id the host knows this worker by. Must be
  unique among connected workers. Without it, the name of that computer.
- `--home-dir`: **per-worker** config home. Give each worker its
  own directory so their `api_keys.yaml`, Codex OAuth tokens, and
  session files don't collide. This is the only sound way to use
  Codex from a worker.
- `--session-dir`: optional override; defaults to
  `<home-dir>/sessions`.
- `--heartbeat-interval`: seconds between two signs of life, by default 5.
- `--log-level`: what the worker writes to its log, by default `INFO`.

`kt client` is the same command. Address, token, name and the rest can also come from
environment variables or `client.yaml`: see
[Settings of a server without flags](../reference/cli.md#settings-of-a-server-without-flags).

When the worker connects, it appears under Settings → **Machines** and in
every **Run on** list.

A worker refused on its first attempt stops with the reason. One that
has been connected keeps trying after every loss, also while the host
refuses it, at most ten seconds apart: after a changed token it logs the refusal, and joins again
as soon as its token is accepted. To give it another token, restart it.

## Common workflows

### Move a creature off your laptop

```bash
# Your dev box keeps the dashboard, code editor, terminal.
kt serve start --mode lab-host --foreground \
               --lab-bind 0.0.0.0:8100 --lab-token T

# A bigger remote box runs the actual agent.
ssh gpu-box "kt lab-client --host ws://laptop.tailnet:8100 \
                           --token T --name gpu-box \
                           --home-dir ~/.kohakuterrarium-gpu"

# In the page: New session, Run on, gpu-box.
```

### Codex on a worker

To give a worker a Codex login of its own, log in on the worker:

1. Settings → **Providers** → set **Manage on** to your worker.
2. Click **Log in** next to **Codex**. It shows an address and a code of the worker; enter
   the code on any device.
3. The login lands in
   `<worker --home-dir>/codex-auth.json`.
4. Spawn any creature on that worker with a Codex-backed model;
   it picks up the local token via the local-first IdentityCache.

### Two laptops, shared session

Both laptops connect to a third box running `kt serve start --mode
lab-host`. Either laptop's dashboard sees the same session list,
the same creatures, and chats with them through the host's mirror
of the worker's session file. (The session file lives on whichever
worker hosts the creature; the mirror is on the host.)

### Distributed debugging

Each worker has its own filesystem, terminal,
and process group. A creature on `worker-test` can run `pytest`
without touching the dev box. The host's PTY panel transparently
proxies stdin/stdout/stderr.

## From the HTTP API

Every session/topology endpoint accepts `on_node` for new spawns
and routes per-creature ops by the home registry once spawned.

```bash
# Spawn a recipe-defined creature on worker-gpu-1
curl -X POST http://localhost:8001/api/sessions/active/creature \
     -H 'Content-Type: application/json' \
     -d '{"config_path": "/home/user/creatures/researcher",
          "on_node": "worker-gpu-1"}'
```

Without `on_node`, or with `_host`, the creature runs on the host. `config_path` is an absolute path on the worker, or a
package reference such as `@kt-biome/creatures/general`, which the worker resolves with its own packages; a package
that only this KT has is installed there first, if the account may install packages. `POST /api/registry/bring` with
`name` and `on_node` does only that. `GET /api/configs/creatures?on_node=<worker>` is the list for one machine:
`from_here` marks what comes from this KT, and `installs` names the package a start installs.

## Programmatically

There are TWO different programmatic surfaces; pick the one that
matches what you're building:

### A) You're INSIDE the running `kt serve start --mode lab-host`

For example: a custom HTTP route, a plugin, or a background task
spawned from the same process. Use FastAPI's dependency injection
to receive the active service:

```python
from fastapi import Depends, APIRouter

from kohakuterrarium.api.deps import get_service
from kohakuterrarium.terrarium.service.service import TerrariumService

router = APIRouter()

@router.post("/my/spawn")
async def my_spawn(service: TerrariumService = Depends(get_service)):
    info = await service.add_creature(
        "/home/user/creatures/researcher",
        on_node="worker-gpu-1",
        is_privileged=True,
    )
    return {"creature_id": info.creature_id}
```

The injected `service` is the `MultiNodeTerrariumService` of the account
that sends the request, or the only one on a server without accounts. It is
the same class in every mode; `connected_nodes()` is empty while no worker is
connected. **You cannot just call `get_service()` at module load**; it's a
dependency provider and needs a request.

### B) You're EMBEDDING a lab-host inside your own Python program

If you're writing a daemon / Python entry point and want to drive a
multi-node cluster directly (no FastAPI), build the node of the host
and the address its workers connect to, the same way the server does:

<!-- kt-docs: not run: needs a connected worker -->
```python
import asyncio

from kohakuterrarium.api.node import make_node
from kohakuterrarium.laboratory._internal.door import Door
from kohakuterrarium.laboratory._internal.transport.ws import WebSocketTransport
from kohakuterrarium.utils.config_dir import config_dir

TOKEN = "shared-secret"


async def main():
    # 1. The node of this computer: its engine, the service your app uses,
    #    what its workers ask it for, and the copies of their sessions.
    node = make_node(config_dir() / "sessions")
    service = node.service

    # 2. Where workers connect. Of a token the function gives the host it
    #    belongs to; a server with accounts has one node for each.
    async def host_of(token: str):
        return await node.open() if token == TOKEN else None

    door = Door(WebSocketTransport(), host_of)
    await door.open("0.0.0.0", 8100)

    # 3. Wait for at least one worker to connect.
    while not list(service.connected_nodes()):
        await asyncio.sleep(0.5)
    print("connected nodes:", list(service.connected_nodes()))

    # 4. Spawn on a worker. Without ``on_node`` the creature runs here.
    info = await service.add_creature(
        "/abs/path/to/creature/on/worker/disk",
        on_node="worker-gpu-1",
        is_privileged=True,
    )
    print(info.creature_id, info.graph_id, service.home_of(info.creature_id))

    # 5. Drive chat over the Protocol.
    async for token in service.chat(info.creature_id, "hello"):
        print(token, end="", flush=True)

    await door.close()
    await node.stop()


asyncio.run(main())
```

Two ways to make the path resolvable on the worker:

1. **Shared filesystem**: host and worker mount the same network
   share; no deployment needed.
2. **`studio.deploy`**: push the creature folder via Lab. The host
   walks the local folder, hashes every file, streams the bytes
   to the worker's `config://recipe/` scope, and returns the
   worker-side absolute path:

<!-- kt-docs: not run: needs a connected worker -->
```python
from pathlib import Path
from kohakuterrarium.studio.deploy import deploy_creature_to_node

target_path = await deploy_creature_to_node(
    node.laboratory,     # the node from step 1
    "worker-gpu-1",
    Path("/home/user/creatures/researcher"),
)
info = await service.add_creature(target_path, on_node="worker-gpu-1")
```

What the creature builds on goes along: the folders that `base_config` leads to, and
the files its configs name, wherever they are on this computer. Installed packages
(`@package/...`) do not: the worker needs them itself. A file over 512 KB cannot be
sent; the error names it.

Send the folder again after a change: the files then go into a folder of their
own, so creatures that run keep theirs. Always use the path you get back.

For inline `AgentConfig` (no folder on disk anywhere), pass the
config object directly; it crosses the wire as a packed dict:

<!-- kt-docs: not run: needs a connected worker -->
```python
from kohakuterrarium.core.config.types import AgentConfig, InputConfig, OutputConfig

cfg = AgentConfig(
    name="ephemeral",
    system_prompt="You are a tiny SWE agent.",
    input=InputConfig(type="cli"),
    output=OutputConfig(type="stdout"),
    llm_profile="openai/gpt-6-luna",
)
info = await service.add_creature(cfg, on_node="worker-gpu-1")
```

## Multi-node terrariums

A *terrarium* (multi-creature graph) can span workers via cross-node
channels. A recipe runs whole on the machine you choose: Studio's **Run on** selector (or `apply_recipe(...,
on_node="worker-1")`) deploys the complete recipe to one connected
worker, which also owns its session persistence. Its creatures and the files it names
go along, also those beside its folder (`base_config: ../moss`). The same recipe can run
on several workers: a creature id is in use on one worker at a time, so the
second team gets numbered ids (`coder_2`). To split one
terrarium across multiple workers, build the topology imperatively:

<!-- kt-docs: not run: needs a connected worker -->
```python
# Spawn alpha on worker-1, bravo on worker-2
alpha_cfg = AgentConfig(name="alpha", system_prompt="You write.")
bravo_cfg = AgentConfig(name="bravo", system_prompt="You review.")
alpha = await service.add_creature(alpha_cfg, on_node="worker-1")
bravo = await service.add_creature(bravo_cfg, on_node="worker-2")

# Connect across nodes: auto-creates the channel on both sides,
# wires send + listen, cross-subscribes via the broadcast adapter,
# records the cluster link.
result = await service.connect(alpha.creature_id, bravo.creature_id)
print(result.channel, result.delta_kind)  # "alpha_to_bravo", "cross_node"
```

After `connect`, `alpha` and `bravo` form a **cluster**. From every
read API (listing, history viewer, runtime graph snapshot, chat WS)
the cluster looks like one logical session with two creatures,
even though each worker still owns its own engine graph + session
file.

## Resume

Single-creature on a worker (resume the same session on the same
worker, or move it to a different one):

```http
POST /api/sessions/{sid}/resume
{"on_node": "worker-1"}
```

Cluster (a graph that spans multiple workers): pass the full member
list so every worker re-adopts its own piece, then the host
re-issues `service.connect` to repopulate `_cluster_links`:

```http
POST /api/sessions/{primary_sid}/resume
{
  "on_node": "worker-1",
  "members": [
    {"sid": "graph_abc", "on_node": "worker-1"},
    {"sid": "graph_def", "on_node": "worker-2"}
  ]
}
```

When you omit `members` the route reads them from the saved session. The host keeps
the team in the file of every member while it runs, so a power cut loses nobody.
Omit `on_node` too, and each member resumes on its own machine.

Members whose machine is not connected do not hold up the others: these resume
together, the answer names the missing creatures in `absent`, and each joins by
itself when its machine is back. A member whose session you deleted is left out.
A session you bring to another machine than its own comes back without its team.

A session that runs already, here or on a worker, is not resumed again: the answer
is the running session, with `"already_running": true` and its machine in
`on_node`, whatever machine or folder the request names. Members of a team that
still run stay as they are, and the others join them.

> A machine you name yourself must be connected. If it is offline you get
> `404 not a connected lab node`; reconnect it and retry, or name another one.

What actually happens on the wire (see the [concept doc](../concepts/laboratory.md)
for the full mechanism): the host opens each member's mirror file,
checkpoints in-memory writes, streams the bytes to the target
worker's `config://resume/` scope, then calls the worker's
`terrarium.session.resume` adapter; the worker rebuilds the engine
graph and reattaches the session store. Subsequent events flow
back to the host mirror as normal.

## Verify the wiring

```bash
# On the host
curl http://localhost:8001/api/lab/status          # the workers that are connected, and those away
curl http://localhost:8001/api/runtime/graph \
  | jq '.graphs[].creatures[] | {name, home_node}' # each creature and its machine
```

If a worker is connected but its creatures
aren't visible: check the worker's stderr; most boot-time
adapter errors are logged at WARNING level on the worker side and
won't appear in the host's logs.

## Troubleshooting

| Symptom | Likely cause |
|---------|--------------|
| A creature runs on the host instead of a worker | The request named no `on_node`. Pick the worker under **Run on**. A recipe runs wholly on the machine you pick; it is not split across machines automatically. |
| Worker connects then immediately disconnects | Token mismatch. The host's log has a line `rejecting client: auth failed`. |
| `worker 'X' resume failed: Session has no config_path or config_snapshot in metadata` | The saved file does not say which creature it belongs to. Start the creature again. |
| `The host has no valid Codex login to lend to this machine` | The worker has no Codex login of its own, and the one of the host is missing or has expired. Log in on the host (`kt login codex`), then choose the model again; or [log in on the worker](#codex-on-a-worker). |
| `Codex subscription login expired. Run: kt login codex` | The worker's own login ended. [Log in on the worker](#codex-on-a-worker) again. |
| `kt join` says that nothing answers at this address | The temporary address is another one since the way opened again. The page of the host shows the one of now. |
| `kt join` says that another KohakuTerrarium answers there | The address belongs to another KT. Copy it again from the host this computer was paired with. |
| `worker 'X' is not a connected lab node` (resume) | Worker disconnected. Reconnect via `kt lab-client …` and retry. |
| Path-form `add_creature("./creature/")` fails on a remote spawn | The worker can't see that path. Either share the filesystem or `studio.deploy.deploy_creature_to_node(...)` first. |

## Reference

- CLI: see [`kt serve start`](../reference/cli.md) and
  `kt lab-client --help`.
- HTTP API: every existing `/api/sessions/...` endpoint accepts
  `on_node` (POST body field for spawns, `?node=` query for
  identity routes). See [HTTP API reference](../reference/http.md).
- Python: `kohakuterrarium.terrarium.MultiNodeTerrariumService`
  (this computer and its workers), `RemoteTerrariumService` (per-worker handle),
  `kohakuterrarium.laboratory._internal.client.ClientConnector` (the worker's
  client object; drive your own embedded worker).
- Concepts: [Laboratory](../concepts/laboratory.md): wire format,
  session sync, resume semantics, identity model.
