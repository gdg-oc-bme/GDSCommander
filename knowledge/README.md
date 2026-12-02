# Writing notes for /ask

The notes in this folder are what the `/ask` command answers from. If it's not here, the bot says it doesn't know.

## Everything here is public

Anyone on the Discord can get any sentence in these files back out of `/ask`, and the notes are also sent to Google's Gemini on the free tier (Google may use that to improve its products). So **never** put these here:

- personal contact data (phone numbers, private emails, home addresses)
- passwords, tokens, invite links that should stay private
- internal plans, money, sponsor terms, anything about a specific person that they wouldn't want shared

If you wouldn't be fine with a stranger on the server reading it, leave it out.

## How to write a note

- One topic per file, in a folder that fits (`club/`, `tech/`, `events/`...). Keep the names short and lowercase, like `club/overview-and-faq.md`.
- Use headings (`#`, `##`, `###`) and make each one say what the section answers. Questions work really well for FAQs, e.g. `## Can non-BME students join?`. The bot answers from one section at a time, so each section should make sense on its own.
- Write dates in full, like `15 March 2027`, never "next week" or "this semester".
- Keep sections short. Anything over about 400 words gets cut into parts.
- Links to official pages are great, so people can read more.

## Optional front matter

You can start a file with this block:

```yaml
---
title: Spring Hackathon
expires: 2027-03-01
tags: [events, hackathon]
---
```

- `title`: a name for the note.
- `expires`: after this date (`YYYY-MM-DD`) the bot stops using the note. Good for events.
- `tags`: for your own use.

## When does it go live?

Open a pull request. Once it's merged to `main` the bot picks the change up by itself within about 30 minutes, no redeploy needed. A core team member can also run `/kb-sync` to get it right away.

This README is never read by the bot.
