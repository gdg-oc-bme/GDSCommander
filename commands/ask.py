'''/ask, questions about the club answered by gemini'''
import asyncio
import logging
import re
import time
from os import getenv

import discord
from discord import app_commands
from google.genai import errors

from setup import bot
from config import ASK_CATEGORY_IDS, ASK_COOLDOWN
from database import first_ask
from ai.gemini import NO_ANSWER, answer
from ai.rag import retrieve

logger = logging.getLogger("GDSCommander.ask")

NOTICE = ("Heads up: /ask runs on Google's Gemini free tier, so Google can use your questions and the answers "
          "to improve its products, including training its AI. Don't put anything private or personal in here. "
          "You'll only see this once.")

UNKNOWN = "That's not in my notes yet, try asking a core team member."

last_asked = {}  # user id -> when they last asked


CITATION = re.compile(r"\s*\[(\d+(?:\s*,\s*\d+)*)\]")  # [2] or [1, 3]


def cited_numbers(text):
    return [int(number) for group in CITATION.findall(text) for number in group.split(",")]


def clean_answer(text):
    # None if gemini said the notes don't cover it, otherwise the text without the [n] markers
    # (the footer links the sources, bare numbers would point at nothing)
    if NO_ANSWER in text:
        text = text.replace(NO_ANSWER, "").strip()
        if len(text) < 60:  # just the sentinel, maybe with a "sorry"
            return None
    return CITATION.sub("", text).strip() or None


def sources_footer(text, chunks, room):
    # only the notes the answer cites ([2] and so on), or all of them if it cites none
    cited = cited_numbers(text)
    used = [chunks[number - 1] for number in dict.fromkeys(cited) if 1 <= number <= len(chunks)] or chunks
    links = {}  # url -> link, drops repeats and keeps the order
    for chunk in used:
        label = " › ".join(part for part in (chunk.source, chunk.heading.split(" › ")[-1]) if part)
        links.setdefault(chunk.url, f"[{label.replace('[', '').replace(']', '')}](<{chunk.url}>)")
    links = list(links.values())
    while links:
        footer = "\n-# sources: " + " · ".join(links)
        if len(footer) <= room:
            return footer
        links.pop()  # too long for discord, drop links from the end
    return ""


async def build_reply(question):
    header = f"> {question}\n"  # discord doesn't show what was asked, so quote it
    try:
        chunks = await retrieve(question)
        if not chunks:
            return header + UNKNOWN  # nothing close enough, no point asking gemini
        text = await asyncio.wait_for(answer(question, chunks), timeout=30)
    except Exception as error:
        logger.exception("Couldn't answer /ask")
        if isinstance(error, errors.APIError) and error.code == 429:
            return header + "I'm out of free AI quota for now, try again later."
        return header + "Couldn't get an answer right now, try again in a bit."
    if not text:
        return header + "I couldn't come up with an answer, try asking it differently."
    shown = clean_answer(text)
    if shown is None:
        return header + UNKNOWN
    # discord caps messages at 2000 characters
    footer = sources_footer(text, chunks, 2000 - len(header) - min(len(shown), 1500))  # a very long answer gets cut instead
    return header + shown[:2000 - len(header) - len(footer)] + footer


@bot.tree.command(name="ask", description="Ask the bot something!")
@app_commands.guild_only()
@app_commands.describe(question="What do you want to know?")
async def ask(interaction: discord.Interaction, question: app_commands.Range[str, 1, 300]):
    if interaction.channel.category_id not in ASK_CATEGORY_IDS:
        await interaction.response.send_message("You can't use /ask here yet.", ephemeral=True)
        return
    if not getenv("GEMINI_API_KEY"):
        await interaction.response.send_message("/ask isn't set up yet, the bot has no Gemini key.", ephemeral=True)
        return
    wait = last_asked.get(interaction.user.id, 0) + ASK_COOLDOWN - time.monotonic()
    if wait > 0:
        await interaction.response.send_message(f"Slow down! You can ask again in {wait:.0f}s.", ephemeral=True)
        return
    last_asked[interaction.user.id] = time.monotonic()

    # everyone sees "GDSCommander is thinking...", then the answer replaces it
    await interaction.response.defer(thinking=True)
    await interaction.edit_original_response(content=await build_reply(question), allowed_mentions=discord.AllowedMentions.none())
    # after the answer on purpose, the first followup would replace the thinking message instead
    if first_ask(interaction.user.id):
        await interaction.followup.send(NOTICE, ephemeral=True)
