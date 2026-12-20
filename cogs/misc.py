import asyncio
import discord
from discord.ext import commands
from network.socket_functions import C1socket
from network.ftp_functions import FTPps
from network.exceptions import SocketError
from utils.constants import (
    IP, PORT_FTP, CON_FAIL, CON_FAIL_MSG, COMMAND_COOLDOWN, MISC_TIMEOUT, CECIE_PLATFORM,
    logger, bot,
    BASE_ERROR_MSG
)
from utils.embeds import (
    embinit, loadkeyset_emb,
    keyset_emb, embpingsuccess, embpingfail
)
from utils.helpers import ThreadButton, error_handling, embed_edit, embed_construct
from utils.workspace import fetchall_threadid_db, delall_threadid_db, make_workspace
from utils.orbis import keyset_to_max_fw, keyset_str
from utils.instance_lock import INSTANCE_LOCK_global
from utils.exceptions import WorkspaceError

class Misc(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    info_group = discord.SlashCommandGroup("info")

    @info_group.command(description="Display the maximum firmware/keyset the hoster's console can mount/unmount a save from.")
    @commands.cooldown(1, COMMAND_COOLDOWN, commands.BucketType.user)
    async def keyset(self, ctx: discord.ApplicationContext) -> None:
        workspace_folders = []
        try: await make_workspace(ctx, workspace_folders, ctx.channel_id, skip_gd_check=True)
        except (WorkspaceError, discord.HTTPException): return

        try:
            await ctx.respond(embed=loadkeyset_emb)
        except discord.HTTPException as e:
            logger.info(f"Error while responding to msg: {e}", exc_info=True)
            await INSTANCE_LOCK_global.release(ctx.author.id)
            return

        try:
            async with asyncio.timeout(MISC_TIMEOUT):
                keyset = await C1socket.socket_keyset()
            fw = keyset_to_max_fw(keyset)
            keyset = keyset_str(keyset)

            await embed_edit(
                ctx, keyset_emb,
                description_kwargs=dict(
                    keyset=keyset, fw=fw
                )
            )
        except TimeoutError:
            await error_handling(ctx, "Timed out!", workspace_folders, None, None, None)
            logger.info(f"Timed out!")
        except (SocketError, OSError) as e:
            status = "expected"
            if isinstance(e, OSError) and e.errno in CON_FAIL:
                e = CON_FAIL_MSG
            elif isinstance(e, OSError):
                e = BASE_ERROR_MSG
                status = "unexpected"
            await error_handling(ctx, e, workspace_folders, None, None, None)
            if status == "expected":
                logger.info(f"{e} - {ctx.user.name} - ({status})", exc_info=True)
            else:
                logger.exception(f"{e} - {ctx.user.name} - ({status})")
        except Exception as e:
            await error_handling(ctx, BASE_ERROR_MSG, workspace_folders, None, None, None)
            logger.exception(f"{e} - {ctx.user.name} - (unexpected)")
        finally:
            await INSTANCE_LOCK_global.release(ctx.author.id)

    @discord.slash_command(description="Checks if the bot is functional.")
    @commands.cooldown(1, COMMAND_COOLDOWN, commands.BucketType.user)
    async def ping(self, ctx: discord.ApplicationContext) -> None:
        try:
            await ctx.defer()
        except discord.HTTPException as e:
            logger.info(f"Error while deferring: {e}", exc_info=True)
            return

        latency = self.bot.latency * 1000
        result = 0

        C1ftp = FTPps(IP, PORT_FTP, "", "", "", "", "", "", "", "")

        ftp_result = socket_result = "Unavailable"

        try:
            await C1ftp.test_connection()
            result += 1
            ftp_result = "Available"
        except OSError as e:
            logger.exception(f"PING: FTP could not connect: {e}")

        try:
            await C1socket.test_connection()
            result += 1
            socket_result = "Available"
        except OSError as e:
            logger.exception(f"PING: SOCKET (Cecie) could not connect: {e}")

        if result == 2:
            emb = embpingsuccess
        else:
            emb = embpingfail
        emb = embed_construct(
            emb,
            title_kwargs=dict(
                ftp_result=ftp_result,
                socket_result=socket_result,
                platform=CECIE_PLATFORM,
                instances_len=INSTANCE_LOCK_global.instances_len,
                maximum_instances=INSTANCE_LOCK_global.maximum_instances,
                latency=latency
            )
        )

        try:
            await ctx.respond(embed=emb)
        except discord.HTTPException as e:
            logger.info(f"Error while responding to msg: {e}", exc_info=True)
            return

    @discord.slash_command(description="Send the panel to create threads.")
    @commands.is_owner()
    async def init(self, ctx: discord.ApplicationContext) -> None:
        await ctx.respond("Sending panel...", ephemeral=True)
        await ctx.send(embed=embinit, view=ThreadButton())

    @discord.slash_command(description="Remove all threads created by the bot.")
    @commands.is_owner()
    async def clear_threads(self, ctx: discord.ApplicationContext) -> None:
        await ctx.respond("Clearing threads...", ephemeral=True)
        try:
            db_dict = await fetchall_threadid_db()
            await delall_threadid_db(db_dict)

            for _, thread_id in db_dict.items():
                thread = bot.get_channel(thread_id)
                if thread is not None:
                    await thread.delete()
        except (discord.Forbidden, WorkspaceError) as e:
            logger.error(f"Error clearing all threads: {e}")

        await ctx.respond(f"Cleared {len(db_dict)} thread(s)!", ephemeral=True)

def setup(bot: commands.Bot) -> None:
    bot.add_cog(Misc(bot))

