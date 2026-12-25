<p align="center">
  <img src="icon.png" width="140" alt="Maximus, a pixel penguin with a laurel wreath">
</p>

<h1 align="center">Maximus add-on</h1>

<p align="center">A little emperor penguin for your Claude app on Windows.<br>by lwykq</p>

<p align="center">
  <a href="https://github.com/lwykq/maximus-addon/releases/latest/download/Maximus.mcpb"><b>Download for Windows</b></a>
</p>

<p align="center"><a href="https://t.me/lwykqs">Telegram</a> · <a href="https://www.youtube.com/@lwykq">YouTube</a></p>

![The penguin says hello and reminds you of something](pictures/hello.png)

This is the small version of [Maximus](https://github.com/lwykq/maximus). You add him to the Claude app you already have. He needs no key and no extra account, and he works with a free Claude account too.

This is unofficial. It's not made by, approved by or connected to Anthropic.

## Install

1. [Download Maximus.mcpb](https://github.com/lwykq/maximus-addon/releases/latest/download/Maximus.mcpb).
2. Double-click it. The Claude app opens and shows him. Click **Install**.
3. Write "show the penguin" in a new chat. Claude asks if it may do that, so allow it. Done.

There's nothing else to download or fill in.

He's brand new, and nobody has installed him on another computer yet. If something looks different for you, [tell me](https://github.com/lwykq/maximus-addon/issues).

If the double-click does nothing, open the Claude app and go to Settings, **Desktop app**, and click **Manage** next to Extensions. In some versions there's an **Extensions** page right in Settings. Drag the file onto that page.

**What you need:** Windows 11 (that's what I tried him on), the [Claude app](https://claude.com/download) with any account, and about 100 MB of space. If your account belongs to a company or a school, they can block add-ons.

**New version?** Download it and double-click it again. Your to-dos and reminders stay.

## What he can do

You write to Claude like always. Some things you can ask:

- "Look at my screen. What does this error mean?"
- "Remind me in 20 minutes to take the pizza out."
- "Put milk on my to-do list." And later: "What's on my list?"
- "Why is my computer so slow?"
- "Show the penguin and let him say good luck."

You can drag him somewhere else. Point at him and an x shows up, that sends him away.

## What he can see

**Your screen.** He takes a picture only when Claude uses that tool in your chat. The picture goes to Claude, like a picture you put in the chat yourself. The add-on doesn't save it. He sees whatever is on your screen, so close private stuff first. You can also turn it off in his settings in the Claude app, and then no picture is taken at all.

**Your computer.** When you ask how it's doing, Claude gets the numbers and the names of the apps that use the most memory.

**Your to-dos and reminders.** They're in the folder `.maximus-addon` in your user folder. Claude gets them when it reads your list.

Everything Claude gets goes to Anthropic through your own account. I don't get any of it. The add-on itself doesn't go online. It can't use your mouse or keyboard, open your files or run commands.

## What he can't do

- Reminders only pop up while the Claude app is open. If you missed one, it comes when you open the app again.
- You can't write to the penguin. You talk to Claude in the Claude app.
- What you ask counts toward the normal limits of your Claude account.
- He doesn't run on a Mac yet.

The [full Maximus](https://github.com/lwykq/maximus) can do a lot more, but he needs an account with credit. Only he can:

- use your mouse and keyboard, work with your files, run commands, open apps and control your music
- watch your screen the whole time and coach you while you play
- listen and talk
- chat with you right on the screen, with keys to open him or stop everything
- use websites by himself, run routines, and do more than one thing at once
- make widgets, wear other outfits and remember facts about you
- call you, and work together with your phone and your other computers

## Is he safe?

- All of his code is on this page. It's short, so you can read it.
- The Claude app can warn you when you install him, because an add-on runs on your computer with your rights. That's true for every add-on. Only install him if you got the file from this page.
- The download has Python inside, so you don't have to install it. It's only used for him.

If Windows says it found a **virus** or a **threat**, don't use him, delete the file and [tell me](https://github.com/lwykq/maximus-addon/issues). If it says **Smart App Control** blocked him, he can't run on your PC yet. Don't turn it off just for him.

## Removing him

Remove him on the Extensions page in the settings of the Claude app. Then delete the folder `.maximus-addon` in your user folder. Your to-dos and reminders are in there.

## If something breaks

Open an [issue](https://github.com/lwykq/maximus-addon/issues) and write what you did and what happened. Check your screenshots for private stuff first.

## For people who want to look inside

You need Windows, Python 3.12 and [uv](https://github.com/astral-sh/uv).

```
uv run pytest
uv run python tools/pack.py
```

The second one makes `dist/Maximus.mcpb`.

## Rights

Free to download and use, also at school or work, and you can change your own copy. Please don't upload him somewhere else or sell him. The details are in [LICENSE](LICENSE).

[Python](https://www.python.org) and the other parts in the download aren't mine. Their licences are in there too.
