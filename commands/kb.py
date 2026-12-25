'''/kb-status and /kb-sync, for the core team to look after what /ask knows'''
import discord
from discord import app_commands

from setup import bot
from config import KB_ADMIN_ROLE, KB_PATH, KB_REPO, kb_branch, kb_source
from database import kb_load, kb_version
from ai import rag


def is_admin(interaction):
    role = discord.utils.get(interaction.guild.roles, name=KB_ADMIN_ROLE)
    return role is not None and role in interaction.user.roles


NOPE = f"Only the {KB_ADMIN_ROLE} can use this."


@bot.tree.command(name="kb-status", description="What /ask knows and when it last synced")
@app_commands.guild_only()
async def kb_status(interaction: discord.Interaction):
    if not is_admin(interaction):
        await interaction.response.send_message(NOPE, ephemeral=True)
        return
    source = f"github, {KB_REPO} ({kb_branch()}) /{KB_PATH}" if kb_source() == "github" else f"local, ./{KB_PATH}"
    rows = kb_load()
    embedded = sum(row["embedding"] is not None for row in rows)
    at = rag.last_sync["at"]
    await interaction.response.send_message(
        f"**/ask knowledge base**\n"
        f"source: {source}\n"
        f"version: `{(kb_version() or 'none')[:10]}`\n"
        f"chunks: {len(rows)} ({embedded} with embeddings)\n"
        f"last sync: {discord.utils.format_dt(at, 'R') if at else 'not since the bot started'}, {rag.last_sync['result']}",
        ephemeral=True)


@bot.tree.command(name="kb-sync", description="Pull the latest notes now instead of waiting")
@app_commands.guild_only()
async def kb_sync(interaction: discord.Interaction):
    if not is_admin(interaction):
        await interaction.response.send_message(NOPE, ephemeral=True)
        return
    await interaction.response.defer(ephemeral=True, thinking=True)
    await interaction.edit_original_response(content=f"Sync: {await rag.sync(force=True)}")
