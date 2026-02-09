import discord
from discord.ext import commands
from .config import DISCORD_TOKEN


intents = discord.Intents.default()

bot = commands.Bot(command_prefix="!", intents=intents)


@bot.event
async def on_ready():
    bot.tree.clear_commands(guild=None)
    await bot.tree.sync()
    print("✅ Đã xoá toàn bộ GLOBAL slash command")
    await bot.close()


bot.run(DISCORD_TOKEN)
