import discord
from discord import app_commands
from discord.ext import commands


class Slash(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @app_commands.command(
        name="hey_chilling", description="Chào theo phong cách Chilling 😎"
    )
    async def hey_chilling(self, interaction: discord.Interaction):
        await interaction.response.send_message("❄️ Hey Chilling đây!", ephemeral=False)


async def setup(bot):
    await bot.add_cog(Slash(bot))
