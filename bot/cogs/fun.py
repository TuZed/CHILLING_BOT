from discord.ext import commands


class Fun(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @commands.command()
    async def hey_chilling(self, ctx):
        await ctx.send("❄️ Hey Chilling đây!")


async def setup(bot):
    await bot.add_cog(Fun(bot))
