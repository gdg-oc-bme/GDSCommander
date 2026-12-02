import logging

from discord.ext import tasks
from setup import bot
from config import KB_SYNC_MINUTES
from ai import rag

logger = logging.getLogger("GDSCommander.kbSync")


@tasks.loop(minutes=KB_SYNC_MINUTES)
async def sync_knowledge():
    # the first run is right when it starts, then every KB_SYNC_MINUTES
    logger.info("Knowledge sync: %s", await rag.sync())


@bot.listen("on_ready")
async def start_kb_sync():
    # on_ready fires again after reconnects, so only start once
    if not sync_knowledge.is_running():
        # answers work from what's stored right away, the sync only brings updates
        logger.info("Loaded %s stored knowledge chunks", rag.load_index())
        sync_knowledge.start()
