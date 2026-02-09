from discord.ext import commands


class Listener(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @commands.Cog.listener()
    async def on_message(self, message):
        # ❌ Không phản hồi chính mình
        if message.author.bot:
            return

        # Nếu ai gõ hello
        if message.content.lower() == "hello":
            await message.channel.send("👋 Hello bạn ê!")


async def setup(bot):
    await bot.add_cog(Listener(bot))
