import discord
from discord.ext import commands
from .config import DISCORD_TOKEN


intents = discord.Intents.default()
intents.message_content = True


class MyBot(commands.Bot):
    async def setup_hook(self):
        print("🔄 setup_hook chạy")

        await self.load_extension("bot.cogs.tracuu")
        await self.load_extension("bot.cogs.fun")
        await self.load_extension("bot.cogs.listener")
        await self.load_extension("bot.cogs.slash")

        guild = discord.Object(id=760156981498478622)  # ← GUILD ID
        self.tree.copy_global_to(guild=guild)
        synced = await self.tree.sync(guild=guild)

        print(f"🌐 Sync {len(synced)} slash command (GUILD)")


bot = MyBot(command_prefix="!", intents=intents)


@bot.event
async def on_ready():
    print(f"🟢 Bot online: {bot.user}")


bot.run(DISCORD_TOKEN)
