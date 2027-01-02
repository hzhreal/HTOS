import os

from nicegui import ui
from aiofiles.os import makedirs
from aiofiles.ospath import isdir

from app_core.models import Profiles, Settings, TabBase, Logger
from app_core.helpers import int_validation, get_files, get_files_nonrecursive, copy_files_dir
from data.crypto.helpers import extra_import
from network.socket_functions import C1socket
from network.ftp_functions import FTPps
from network.exceptions import SocketError, FTPError
from utils.constants import (
    IP, PORT_FTP, PS_UPLOADDIR, SAVESIZE_MB_MIN, SAVESIZE_MB_MAX,
    SCE_SYS_NAME, PARAM_NAME, RANDOMSTRING_LENGTH, MOUNT_LOCATION, PS_UPLOADDIR
)
from utils.workspace import cleanup, init_workspace
from utils.orbis import (
    is_valid_savedirname, validate_savedirname_path, sys_files_validator,
    sfo_ctx_create, sfo_ctx_write, sfo_format_has_bin, sfo_ctx_get_format, sfo_format_get_console,
    obtainCUSA, fix_pfs_auth_code_info, get_max_saveblocks, get_min_saveblocks,
    compute_total_blocks, compute_system_blocks, sfo_ctx_patch_blocks, resign
)
from utils.exceptions import OrbisError
from utils.conversions import mb_to_saveblocks, saveblocks_to_bytes, bytes_to_mb
from utils.extras import generate_random_string

class Createsave(TabBase):
    def __init__(self, profiles: Profiles, settings: Settings) -> None:
        super().__init__("Createsave", profiles, settings)

    def construct(self) -> None:
        with ui.row().style("align-items: center"):
            self.input_button = ui.button("Select folder of files", on_click=self.on_input)
            self.in_label = ui.input(on_change=self.on_input_label, value=self.in_folder).props("clearable")
        with ui.row().style("align-items: center"):
            self.output_button = ui.button("Select output folder", on_click=self.on_output)
            self.out_label = ui.input(on_change=self.on_output_label, value=self.out_folder).props("clearable")
        self.savename = ui.input(
            "save name",
            validation={"Invalid savename!": is_valid_savedirname}
        ).classes("w-64").props("clearable")
        self.saveblocks = ui.input(
            "Save size (save blocks) (priority)",
            validation={"Invalid save blocks!": lambda s: int_validation(s, 1, None)}
        ).classes("w-64").props("clearable")
        self.savesize_mb = ui.input(
            f"Save size (MB), min {SAVESIZE_MB_MIN}, max {SAVESIZE_MB_MAX}",
            validation={"Invalid save size!": lambda s: int_validation(s, SAVESIZE_MB_MIN, SAVESIZE_MB_MAX)}
        ).classes("w-64").props("clearable")
        self.system_blocks = ui.input(
            "System blocks (PS5 only)",
            validation={"Invalid system blocks!": lambda s: int_validation(s, 0, None)}
        )
        self.ignore_secondlayer_checks_checkbox = ui.checkbox("Ignore secondlayer checks")
        self.start_button = ui.button("Start", on_click=self.on_start)
        self.logger = Logger(self.settings)

    async def on_start(self) -> None:
        # saveblocks takes priority
        if int_validation(self.saveblocks.value, 1, None):
            if type(self.saveblocks.value) == str and self.saveblocks.value.lower().startswith("0x"):
                saveblocks = int(self.saveblocks.value[2:], 16)
            else:
                saveblocks = int(self.saveblocks.value)
            savesize_mb = None
        elif int_validation(self.savesize_mb.value, SAVESIZE_MB_MIN, SAVESIZE_MB_MAX):
            if type(self.savesize_mb.value) == str and self.savesize_mb.value.lower().startswith("0x"):
                savesize_mb = int(self.savesize_mb.value[2:], 16)
            else:
                savesize_mb = int(self.savesize_mb.value)
            saveblocks = None
        else:
            ui.notify("Save size is not set!")
            return
        if self.system_blocks.value:
            if int_validation(self.system_blocks.value, 0, None):
                if type(self.system_blocks.value) == str and self.system_blocks.value.lower().startswith("0x"):
                    system_blocks = int(self.system_blocks.value[2:], 16)
                else:
                    system_blocks = int(self.system_blocks.value)
            else:
                ui.notify("Invalid system blocks!")
                return
        else:
            system_blocks = 0
        if not is_valid_savedirname(self.savename.value):
            ui.notify("Arguments are not set!")
            return
        if not await self.validation():
            ui.notify("Invalid paths!")
            return
        if not self.profiles.is_selected():
            ui.notify("No profile selected!")
            return
        self.disable_buttons()

        savename = self.savename.value
        ignore_secondlayer_checks = self.ignore_secondlayer_checks_checkbox.value
        p = self.profiles.selected_profile.copy()
        recursivity = self.settings.recursivity.value

        self.logger.clear()
        self.logger.info("Creating save...")

        newUPLOAD_ENCRYPTED, newUPLOAD_DECRYPTED, newDOWNLOAD_ENCRYPTED, newPNG_PATH, newPARAM_PATH, newDOWNLOAD_DECRYPTED, newKEYSTONE_PATH = init_workspace()
        workspace_folders = [newUPLOAD_ENCRYPTED, newUPLOAD_DECRYPTED, newDOWNLOAD_ENCRYPTED,
                            newPNG_PATH, newPARAM_PATH, newDOWNLOAD_DECRYPTED, newKEYSTONE_PATH]
        for folder in workspace_folders:
            try:
                await makedirs(folder, exist_ok=True)
            except OSError:
                self.logger.exception("Failed to create workspace. Stopped.")
                self.enable_buttons()
                return

        C1ftp = FTPps(IP, PORT_FTP, PS_UPLOADDIR, "", "", "",
                    self.out_folder, "", "", "")
        mount_paths = []
        save = []
        rand_str = generate_random_string(RANDOMSTRING_LENGTH)

        try:
            files = await get_files(self.in_folder, recursivity)
            await copy_files_dir(files, self.in_folder, newUPLOAD_DECRYPTED)

            # length checks
            validate_savedirname_path(savename)

            sys_folder = os.path.join(newUPLOAD_DECRYPTED, SCE_SYS_NAME)
            if not await isdir(sys_folder):
                raise OrbisError("No sce_sys folder found!")
            sys_files = await get_files_nonrecursive(sys_folder)
            sys_files_validator(sys_files)
            sfo_path = os.path.join(sys_folder, PARAM_NAME)

            sfo_ctx = await sfo_ctx_create(sfo_path)
            format = sfo_ctx_get_format(sfo_ctx)
            if has_bin := sfo_format_has_bin(format):
                validate_savedirname_path(savename + ".bin")

            # now that we know the format we know the max saveblocks value
            # saveblocks arg takes priority
            if saveblocks:
                pass
            # elif savesize_mb:
            else:
                saveblocks = mb_to_saveblocks(savesize_mb, format)
            min_save_blocks = get_min_saveblocks(format)
            if saveblocks < min_save_blocks:
                raise OrbisError(f"Min save blocks is {min_save_blocks} ({SAVESIZE_MB_MIN} MB)!")
            total_blocks = compute_total_blocks(format, saveblocks, system_blocks, override=True)
            max_total_blocks = get_max_saveblocks(format)
            if total_blocks > max_total_blocks:
                raise OrbisError(f"Max total blocks is {max_total_blocks} ({SAVESIZE_MB_MAX} MB)!")
            system_blocks = compute_system_blocks(total_blocks, saveblocks)
            savesize = saveblocks_to_bytes(saveblocks, format)
            self.saveblocks.set_value(saveblocks)
            self.savesize_mb.set_value(bytes_to_mb(savesize))

            sfo_ctx_patch_blocks(sfo_ctx, format, saveblocks, system_blocks)
            resign(sfo_ctx, p.account_id)
            sfo_ctx.patch_parameter("SAVEDATA_DIRECTORY", savename)
            title_id = obtainCUSA(sfo_ctx)
            await sfo_ctx_write(sfo_ctx, sfo_path)

            if not ignore_secondlayer_checks:
                self.logger.info("Doing second layer checks...")
                await extra_import(title_id, newUPLOAD_DECRYPTED, savename)

            temp_savename = savename + f"_{rand_str}"
            mount_location_new = MOUNT_LOCATION + "/" + rand_str
            location_to_scesys = mount_location_new + f"/{SCE_SYS_NAME}"

            self.logger.info(f"Creating `{savename}` ({title_id}) ({total_blocks} total blocks) ({p}).")
            save.append(temp_savename)
            if has_bin:
                save.append(temp_savename + ".bin")
            await C1socket.socket_createsave(PS_UPLOADDIR, temp_savename, saveblocks, system_blocks, format)

            mount_paths.append(mount_location_new)
            await C1ftp.make1(mount_location_new)
            await C1ftp.make1(location_to_scesys)
            await C1socket.socket_dump(mount_location_new, temp_savename)

            if recursivity:
                await C1ftp.upload_folder(mount_location_new, newUPLOAD_DECRYPTED)
            else:
                for sys_file in sys_files:
                    remote_path = os.path.join(location_to_scesys, os.path.basename(sys_file))
                    await C1ftp.upload_file_streamed(sys_file, remote_path)
                for file in files:
                    remote_path = os.path.join(mount_location_new, os.path.basename(file))
                    await C1ftp.upload_file_streamed(file, remote_path)
            await C1socket.socket_update(mount_location_new, temp_savename)

            # make paths for save
            out_folder = os.path.join(self.out_folder, rand_str)
            console = sfo_format_get_console(format)
            save_dirs = os.path.join(out_folder, console, "SAVEDATA", p.account_id, title_id)
            await makedirs(save_dirs)

            # download save at real filename path
            savepath = os.path.join(save_dirs, savename)
            await C1ftp.download_file_streamed(PS_UPLOADDIR + "/" + temp_savename, savepath),
            if has_bin:
                await C1ftp.download_file_streamed(PS_UPLOADDIR + "/" + temp_savename + ".bin", savepath + ".bin")
            if console == "PS4":
                await fix_pfs_auth_code_info(savepath)
        except (SocketError, FTPError, OrbisError, OSError) as e:
            await cleanup(C1ftp, workspace_folders, save, mount_paths)
            self.logger.error(f"`{str(e)}` Stopping...")
            self.enable_buttons()
            return
        except Exception:
            await cleanup(C1ftp, workspace_folders, save, mount_paths)
            self.logger.exception("Unexpected error. Stopping...")
            self.enable_buttons()
            return

        await cleanup(C1ftp, workspace_folders, save, mount_paths)
        self.logger.info(f"Created `{savename}` ({title_id}) ({total_blocks} total blocks) ({p}).")
        self.logger.info(f"Save can be found at `{out_folder}`.")
        self.logger.info("Done!")
        self.enable_buttons()

    def disable_buttons(self) -> None:
        super().disable_buttons()
        self.savename.disable()
        self.saveblocks.disable()
        self.savesize_mb.disable()
        self.system_blocks.disable()
        self.ignore_secondlayer_checks_checkbox.disable()

    def enable_buttons(self) -> None:
        super().enable_buttons()
        self.savename.enable()
        self.saveblocks.enable()
        self.savesize_mb.enable()
        self.system_blocks.enable()
        self.ignore_secondlayer_checks_checkbox.enable()

