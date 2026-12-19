import os
import discord
import logging.config
import re
import errno
import time
from sys import argv
from discord.ext import commands
from psnawp_api import PSNAWP
from utils.conversions import gb_to_bytes, mb_to_bytes, saveblocks_to_bytes, minutes_to_seconds, bytes_to_mb, hours_to_seconds

VERSION = "v4.0.0"

# LOGGER
def setup_logger(path: str, logger_type: str, level: str) -> logging.Logger:
    dirname = os.path.dirname(path)

    if not os.path.exists(dirname):
        os.makedirs(dirname)
    if not os.path.exists(path):
        with open(path, "w"):
            ...

    logger = logging.getLogger(logger_type)

    logging_config = {
        "version": 1,
        "disable_existing_loggers": False,
        "formatters": {
            "detailed": {
                "format": "[%(levelname)s|%(module)s|L%(lineno)d] %(asctime)s: %(message)s",
                "datefmt": "%Y-%m-%d - %H:%M:%S%z"
            }
        },
        "handlers": {
            logger_type: {
                "class": "logging.handlers.RotatingFileHandler",
                "level": level,
                "formatter": "detailed",
                "filename": path,
                "maxBytes": 25 * 1024 * 1024,
                "backupCount": 3
            }
        },
        "loggers": {
            logger_type: {
                "level": level,
                "handlers": [
                    logger_type
                ]
            }
        }
    }
    logging.config.dictConfig(config=logging_config)

    return logger

script_name = os.path.splitext(os.path.basename(argv[0]))[0]

if script_name == "bot" or script_name == "app":
    logger = setup_logger(os.path.join("logs", "HTOS.log"), "HTOS_LOGS", "ERROR")
    blacklist_logger = setup_logger(os.path.join("logs", "BLACKLIST.log"), "BLACKLIST_LOGS", "INFO")
else:
    logger = logging.getLogger("null")
    logger.addHandler(logging.NullHandler())
    blacklist_logger = logger

# CONFIG
LOCAL_EXECUTOR = os.getenv("LOCAL_EXECUTOR", "").lower() in {"1", "true", "yes"}
LOCAL_EXECUTOR_ROOT = os.getenv("LOCAL_EXECUTOR_ROOT", os.path.join("UserSaves", "local_executor"))
LOCAL_EXECUTOR_TIMEOUT = int(os.getenv("LOCAL_EXECUTOR_TIMEOUT", "300"))
PS4SAVE_RS = os.getenv("PS4SAVE_RS", "ps4save-rs")
PS4SAVE_RS_CWD = os.getenv("PS4SAVE_RS_CWD")
IP = os.getenv("IP") or ("127.0.0.1" if LOCAL_EXECUTOR else None)
PORT_FTP = int(os.getenv("FTP_PORT") or "0") if LOCAL_EXECUTOR else int(os.getenv("FTP_PORT"))
PORT_CECIE = int(os.getenv("CECIE_PORT") or "0") if LOCAL_EXECUTOR else int(os.getenv("CECIE_PORT"))
MOUNT_LOCATION = os.getenv("MOUNT_PATH") or ("/data/htos/mount" if LOCAL_EXECUTOR else None)
PS_UPLOADDIR = os.getenv("UPLOAD_PATH") or ("/data/htos/upload" if LOCAL_EXECUTOR else None)
STORED_SAVES_FOLDER = os.getenv("STORED_SAVES_FOLDER_PATH")
APP_PROFILES_PATH = "profiles.json"
APP_SETTINGS_PATH = "settings.json"
UPLOAD_ENCRYPTED = os.path.join("UserSaves", "uploadencrypted")
UPLOAD_DECRYPTED = os.path.join("UserSaves", "uploaddecrypted")
DOWNLOAD_ENCRYPTED = os.path.join("UserSaves", "downloadencrypted")
PNG_PATH = os.path.join("UserSaves", "png")
PARAM_PATH = os.path.join("UserSaves", "param")
DOWNLOAD_DECRYPTED = os.path.join("UserSaves", "downloaddecrypted")
KEYSTONE_PATH = os.path.join("UserSaves", "keystone")
RANDOMSTRING_LENGTH = 10
DATABASENAME_THREADS = "valid_threads.db"
DATABASENAME_ACCIDS = "account_ids.db"
DATABASENAME_BLACKLIST = "blacklist.db"
TOKEN = os.getenv("TOKEN")

class NPSSO:
    def __init__(self) -> None:
        self.val: str = os.getenv("NPSSO")
NPSSO_global = NPSSO()

psnawp: PSNAWP | None
if os.path.basename(argv[0]) == "bot.py":
    if NPSSO_global.val:
        psnawp = PSNAWP(NPSSO_global.val)
        print("psnawp initialized")
    else:
        psnawp = None
        print("It is recommended that you register a NPSSO token.")
        time.sleep(3)
else:
    psnawp = None

# BOT INITIALIZATION
activity = discord.Activity(type=discord.ActivityType.listening, name="HTOS database")
intents = discord.Intents.default()

bot = commands.Bot(command_prefix=">", activity=activity, intents=intents)

# TITLE IDS FOR CRYPT HANDLING
GTAV_TITLEID = frozenset(["CUSA00411", "CUSA00419", "CUSA00880"])
RDR2_TITLEID = frozenset(["CUSA03041", "CUSA08519", "CUSA08568", "CUSA15698", "CUSA11081"])
XENO2_TITLEID = frozenset(["CUSA05350", "CUSA05088", "CUSA04904", "CUSA05085", "CUSA05774"])
BL3_TITLEID = frozenset(["CUSA07823", "CUSA08025", "CUSA07823"])
WONDERLANDS_TITLEID = frozenset(["CUSA23766", "CUSA23767"])
NDOG_TITLEID = frozenset([
    "CUSA00557", "CUSA00559", "CUSA00552", "CUSA00556", "CUSA00554", # tlou remastered
    "CUSA00341", "CUSA00917", "CUSA00918", "CUSA04529", "CUSA00912", # uncharted 4
    "CUSA07875", "CUSA09564", "CUSA07737", "CUSA08347", "CUSA08352", # uncharted the lost legacy
    "CUSA03281", "CUSA03335", "CUSA03268", "CUSA03259", # uncharted 2 remastered
    "CUSA03282", "CUSA03260", "CUSA03271", "CUSA03336" # uncharted 3 remastered
])
NDOG_COL_TITLEID = frozenset(["CUSA02344", "CUSA02343", "CUSA02826", "CUSA02320", "CUSA01399"]) # the nathan drake collection
NDOG_TLOU2_TITLEID = frozenset([
    "CUSA07820", "CUSA10249", "CUSA13986", "CUSA14006", "CUSA17954",
    "CUSA17962" # tlou part 2
])
MGSV_TPP_TITLEID = frozenset(["CUSA01140", "CUSA01154", "CUSA01099"])
MGSV_GZ_TITLEID = frozenset(["CUSA00218", "CUSA00211", "CUSA00225"])
MGSV_DE_TITLEID = frozenset(["CUSA05597", "CUSA05610", "CUSA05707", "CUSA05662"])
REV2_TITLEID = frozenset(["CUSA00924", "CUSA01133", "CUSA01141", "CUSA00804", "CUSA00901", "CUSA00999"])
RE7_TITLEID = frozenset([
    "CUSA03842", "CUSA03962", "CUSA09473", "CUSA09643", "CUSA09993",
    "CUSA03839", "CUSA04927", "CUSA09443", "CUSA09470"
])
RERES_TITLEID = frozenset(["CUSA14122", "CUSA14169", "CUSA16725"])
DL1_TITLEID = frozenset([
    "CUSA00050", "CUSA02010", "CUSA03991", "CUSA03946", "CUSA00078", "CUSA01090", "CUSA01473",
    "CUSA03977", "CUSA04298"
])
DL2_TITLEID = frozenset(["CUSA12555", "CUSA12584", "CUSA28617", "CUSA28743"])
RGG_TITLEID = frozenset(["CUSA32173", "CUSA32174", "CUSA32171"])
DI1_TITLEID = frozenset(["CUSA03291", "CUSA03290", "CUSA03684", "CUSA03685", "CUSA05688"])
DI2_TITLEID = frozenset(["CUSA27043", "CUSA01014", "CUSA35681"])
NMS_TITLEID = frozenset(["CUSA03952", "CUSA04841", "CUSA05777", "CUSA05965"])
TERRARIA_TITLEID = frozenset(["CUSA00737", "CUSA00740", "CUSA01616"])
SMT5_TITLEID = frozenset(["CUSA42697", "CUSA42698", "CUSA42502", "CUSA42315"])
RCUBE_TITLEID = frozenset(["CUSA16074", "CUSA27390"])
DSR_TITLEID = frozenset(["CUSA08432", "CUSA08692", "CUSA08495", "CUSA08526"])
RE4R_TITLEID = frozenset(["CUSA33388", "CUSA33387", "CUSA35714", "CUSA33389", "CUSA40600", "CUSA35714", "CUSA40603"])
RE3R_TITLEID = frozenset(["CUSA14278", "CUSA14168", "CUSA14123", "CUSA14129", "CUSA14881", "CUSA16723", "CUSA16724"])
RE2R_TITLEID = frozenset(["CUSA09171", "CUSA12590", "CUSA12497", "CUSA09171", "CUSA09161", "CUSA09193"])
DIGIMON_TITLEID = frozenset(["CUSA06263", "CUSA05392", "CUSA05469"])
SDEW_TITLEID = frozenset(["CUSA06829", "CUSA13911", "CUSA06840", "CUSA26625"])
NIOH2_TITLEID = frozenset(["CUSA15532", "CUSA15526", "CUSA16157"])
MINECRAFT_TITLEID = frozenset([
    "CUSA17401", "CUSA20050", "CUSA17472", "CUSA19622", "CUSA17382", "CUSA00744", "CUSA00265",
    "CUSA00283", "CUSA02169", "CUSA17908"
])
MHWI_TITLEID = frozenset([
    "CUSA15919", "CUSA15825", "CUSA09554", "CUSA07708", "CUSA06027", "CUSA07713"
])
RE_VILLAGE_TITLEID = frozenset([
    "CUSA35037", "CUSA35040", "CUSA18017", "CUSA18008", "CUSA18023",
    "CUSA26891", "CUSA18468", "CUSA18045"
])
LA_NOIRE_TITLEID = frozenset(["CUSA09084", "CUSA10021", "CUSA09172"])
LOH_TRAILS_CS4_TITLEID = frozenset(["CUSA20034", "CUSA19637"])
LOH_TRAILS_ZERO_AZURE = frozenset([
    # The Legend of Heroes: Trails from Zero
    "CUSA28934", "CUSA28935", "CUSA19220", "CUSA18052", "CUSA19221",
    # The Legend of Heroes: Trails to Azure
    "CUSA29189", "CUSA29190"
])
LOH_TRAILS_DAYBREAK_TITLEID = frozenset([
    # The Legend of Heroes: Trails Through Daybreak
    "CUSA45506", "CUSA47787", "CUSA45505", "CUSA47786",
    # The Legend of Heroes: Trails Through Daybreak II
    "CUSA49813", "CUSA49814",
    # The Legend of Heroes: Beyond The Horizon
    "CUSA51533", "CUSA51534"
])
FF7CC_TITLEID = frozenset([
    "CUSA31351", "CUSA31348", "CUSA31350", "CUSA31349"
])
TOSR_TITLEID = frozenset([
    "CUSA29101", "CUSA29102", "CUSA29214", "CUSA29738"
])
RE5_TITLEID = frozenset([
    "CUSA04290", "CUSA09845", "CUSA04284", "CUSA04437"
])
CCR_TITLEID = frozenset([
    "CUSA14537", "CUSA14409"
])
TOB_TITLEID = frozenset([
    "CUSA05105", "CUSA05258", "CUSA03931", "CUSA04986"
])
TR6R_TITLEID = frozenset([
    "CUSA44837", "CUSA44839"
])
STRIDER_TITLEID = frozenset([
    "CUSA00057", "CUSA00087", "CUSA00164"
])
DIABLO3_TITLEID = frozenset([
    "CUSA00242", "CUSA00433", "CUSA00243", "CUSA00630", "CUSA00434",
    "CUSA12532", "CUSA12531", "CUSA12777"
])
ALIEN_ISO_TITLEID = frozenset([
    "CUSA00362", "CUSA00363", "CUSA01485"
])
SHANTAE_SCURSE_TITLEID = frozenset([
    "CUSA01609", "CUSA03199", "CUSA04931"
])
MAFIA3_TITLEID = frozenset([
    "CUSA03617", "CUSA03652", "CUSA03680",
    "CUSA09669", "CUSA09739", "CUSA09722"
])
DEADRISING_TITLEID = frozenset([
    "CUSA04513", "CUSA04671", "CUSA04825"
])
KH3_TITLEID = frozenset([
    "CUSA12025", "CUSA12031", "CUSA15072", "CUSA11060"
])
PO_PERSIA_TITLEID = frozenset([
    "CUSA36581", "CUSA36582", "CUSA36583"
])
LUNAR_R_TITLEID = frozenset([
    "CUSA48262", "CUSA52898"
])
DSTRANDING_TITLEID = frozenset([
    "CUSA12605", "CUSA11260", "CUSA12607", "CUSA12613", "CUSA12612",
    "CUSA12606"
])
FC5_TITLEID = frozenset([
    "CUSA05904", "CUSA05849", "CUSA05863", "CUSA05847", "CUSA05848",
])
FF_PIXEL_TITLEID = frozenset([
    "CUSA33816", "CUSA33818", "CUSA33817", # I
    "CUSA33821", "CUSA33823", "CUSA33820", "CUSA33822", # II
    "CUSA33825", "CUSA33827", "CUSA33826", "CUSA33824", # III
    "CUSA33831", "CUSA33828", "CUSA33829", "CUSA33830", # IV
    "CUSA33832", "CUSA33834", "CUSA33833", "CUSA33835", # V
    "CUSA33837", "CUSA33838", "CUSA33839", "CUSA33836", # VI
])
SAO_FB_TITLEID = frozenset([
    "CUSA10168", "CUSA10093", "CUSA09152", "CUSA10733", "CUSA08969"
])
MHR_TITLEID = frozenset([
    "CUSA40262", "CUSA34121", "CUSA34118", "CUSA34120", "CUSA34119"
])
DOA5_LR_TITLEID = frozenset([
    "CUSA01627", "CUSA01778", "CUSA01665", "CUSA01207"
])
RE6_TITLEID = frozenset([
    "CUSA09846", "CUSA03838", "CUSA03856", "CUSA03840"
])
MEARTH_SOM_TITLEID = frozenset([
    "CUSA00102", "CUSA00053", "CUSA00969", "CUSA02152", "CUSA01939",
    "CUSA00725", "CUSA01940"
])
MEARTH_SOW_TITLEID = frozenset([
    "CUSA04402", "CUSA04439", "CUSA04408", "CUSA06908", "CUSA13088",
    "CUSA13078", "CUSA13077", "CUSA13087"
])
GS3_TITLEID = frozenset(["CUSA46679", "CUSA46680"])
JFORCE_TITLEID = frozenset(["CUSA11638", "CUSA11625", "CUSA10830", "CUSA11685"])
BALATRO_TITLEID = frozenset(["CUSA47499", "CUSA47498"])
WWE_2K25_TITLEID = frozenset(["CUSA48576", "CUSA48575"])
BO1_TITLEID = frozenset(["CUSA58530", "CUSA59244", "CUSA57547"])
BO2_TITLEID = frozenset(["CUSA59279", "CUSA57548"])
JOJO_ASBR_TITLEID = frozenset([
    "CUSA34974", "CUSA34973", "CUSA24177", "CUSA24176", "CUSA28770",
    "CUSA34976", "CUSA32541", "CUSA34975", "CUSA28972", "CUSA32542",
    "CUSA32550", "CUSA32551"
])
KCD1_TITLEID = frozenset([
    "CUSA07238", "CUSA07180", "CUSA09682", "CUSA15643", "CUSA26113",
    "CUSA15610", "CUSA15436"
])
TSUSHIMA_TITLEID = frozenset([
    "CUSA32709", "CUSA16972", "CUSA11456", "CUSA16981", "CUSA13323",
    "CUSA28704", "CUSA28706"
])
DC_UNIVERSE_TITLEID = frozenset(["CUSA00249", "CUSA00012"])
GREEDFALL_TITLEID = frozenset(["CUSA14211", "CUSA14208", "CUSA18480"])
EVIL_WITHIN_TITLEID = frozenset([
    "CUSA00203", "CUSA01082", "CUSA00375", "CUSA00356", "CUSA01190",
    "CUSA01191"
])
STAR_OCEAN_TITLEID = frozenset(["CUSA09440", "CUSA09485", "CUSA09481"])
DOA6_TITLEID = frozenset([
    "CUSA12116", "CUSA11472", "CUSA12153", "CUSA12152", "CUSA12040"
])
LEGO_MSH_TITLEID = frozenset(["CUSA00083", "CUSA00044", "CUSA00538", "CUSA01091"])
SW4_TITLEID = frozenset(["CUSA00783", "CUSA00919", "CUSA00771", "CUSA14824"])
SW4_2_TITLEID = frozenset(["CUSA01506", "CUSA02860", "CUSA02855", "CUSA02540"])
SW_SOS_TITLEID = frozenset(["CUSA05992", "CUSA07931", "CUSA08011", "CUSA07830"])
PD2_TITLEID = frozenset([
    "CUSA01770", "CUSA01761", "CUSA06512", "CUSA06544", "CUSA50542",
    "CUSA50541"
])
SW4_E_TITLEID = frozenset(["CUSA03858", "CUSA03984", "CUSA02898"])
INJUSTICE_TITLEID = frozenset(["CUSA00051", "CUSA00079"])

def verify_titleids() -> None:
    from utils.orbis import check_titleid
    title_ids = frozenset([
        GTAV_TITLEID, RDR2_TITLEID, XENO2_TITLEID, BL3_TITLEID, WONDERLANDS_TITLEID, NDOG_TITLEID, NDOG_COL_TITLEID, NDOG_TLOU2_TITLEID,
        MGSV_TPP_TITLEID, MGSV_GZ_TITLEID, MGSV_DE_TITLEID, REV2_TITLEID, RE7_TITLEID, RERES_TITLEID, DL1_TITLEID, DL2_TITLEID, RGG_TITLEID, DI1_TITLEID,
        DI2_TITLEID, NMS_TITLEID, TERRARIA_TITLEID, SMT5_TITLEID, RCUBE_TITLEID, DSR_TITLEID, RE4R_TITLEID, RE3R_TITLEID, RE2R_TITLEID,
        DIGIMON_TITLEID, SDEW_TITLEID, NIOH2_TITLEID, MINECRAFT_TITLEID, MHWI_TITLEID, RE_VILLAGE_TITLEID, LA_NOIRE_TITLEID, LOH_TRAILS_CS4_TITLEID,
        LOH_TRAILS_ZERO_AZURE, LOH_TRAILS_DAYBREAK_TITLEID, FF7CC_TITLEID, TOSR_TITLEID, CCR_TITLEID, TOB_TITLEID, TR6R_TITLEID, STRIDER_TITLEID,
        DIABLO3_TITLEID, ALIEN_ISO_TITLEID, SHANTAE_SCURSE_TITLEID, MAFIA3_TITLEID, DEADRISING_TITLEID, KH3_TITLEID, PO_PERSIA_TITLEID,
        LUNAR_R_TITLEID, DSTRANDING_TITLEID, FC5_TITLEID, FF_PIXEL_TITLEID, SAO_FB_TITLEID, MHR_TITLEID, DOA5_LR_TITLEID, RE6_TITLEID,
        MEARTH_SOM_TITLEID, MEARTH_SOW_TITLEID, GS3_TITLEID, JFORCE_TITLEID, BALATRO_TITLEID, WWE_2K25_TITLEID, BO1_TITLEID, BO2_TITLEID,
        JOJO_ASBR_TITLEID, KCD1_TITLEID, TSUSHIMA_TITLEID, DC_UNIVERSE_TITLEID, GREEDFALL_TITLEID, EVIL_WITHIN_TITLEID, STAR_OCEAN_TITLEID,
        DOA6_TITLEID, LEGO_MSH_TITLEID, SW4_TITLEID, SW4_2_TITLEID, SW_SOS_TITLEID, PD2_TITLEID, SW4_E_TITLEID, INJUSTICE_TITLEID
    ])
    for ts in title_ids:
        for t in ts:
            assert check_titleid(t), t
SPECIAL_REREGION_TITLEIDS = frozenset.union(
    XENO2_TITLEID,
    MGSV_TPP_TITLEID, MGSV_GZ_TITLEID, MGSV_DE_TITLEID,
    REV2_TITLEID,
    DSR_TITLEID,
    INJUSTICE_TITLEID
)

# BOT CONFIG
DISCORD_SAVEGAME_MAX = gb_to_bytes(1) # discord file size limit for nitro users
DISCORD_TOTAL_SIZE_LIMIT = gb_to_bytes(1) # discord file size limit for nitro users
SYS_FILE_MAX = mb_to_bytes(1) # sce_sys files are not that big so 1 MB, keep this low
MAX_FILES = 100
MAX_FILES_MOUNTPOINT = 1000
UPLOAD_TIMEOUT = minutes_to_seconds(10) # how long the user has to upload files or send google drive folder link
OTHER_TIMEOUT = minutes_to_seconds(5) # how long the user has for button clicks, responding to quickresign command, and responding with account id
GENERAL_TIMEOUT = hours_to_seconds(1) # how long files can actually be downloaded and uploaded for, before timing out
MISC_TIMEOUT = minutes_to_seconds(1) # how long single operations like cleaning up a folder, or requesting keyset from the console can take
GENERAL_CHUNKSIZE = mb_to_bytes(32)
COMMAND_COOLDOWN = 30 # seconds, for all general commands
BOT_DISCORD_UPLOAD_LIMIT = mb_to_bytes(20) # 20 mb maximum when not considering boost levels

PS_ID_DESC = "Your Playstation Network username. Do not include if you want to use the previous one."
IGNORE_SECONDLAYER_DESC = "If you want the bot to neglect checking if the files inside your save can be encrypted/compressed."
SHARED_GD_LINK_DESC = "A link to your shared Google Drive folder, if you want the bot to upload the file to your drive."

BASE_ERROR_MSG = "An unexpected server-side error has occurred! Try again, and if it occurs multiple times, please contact the host."

BLACKLIST_MESSAGE = "YOU HAVE BEEN DENIED!"

ZIPOUT_NAME = ("PS4", ".zip") # name, ext

# ORBIS CONSTANTS THAT DOES NOT NEED TO BE IN orbis.py

SCE_SYS_CONTENTS = frozenset(
    ["param.sfo", "icon0.png", "keystone"] +
    ["sce_icon0png" + str(i) for i in range(10)] +
    ["sce_paramsfo" + str(i) for i in range(10)]
)
MANDATORY_SCE_SYS_CONTENTS = frozenset(["param.sfo", "keystone"])

ICON0_MAXSIZE = 0x1C800
ICON0_FORMAT = (228, 128)
ICON0_NAME = "icon0.png"

KEYSTONE_SIZE = SEALED_KEY_ENC_SIZE = SAVEBLOCKS_MIN = 0x60
KEYSTONE_NAME = "keystone"

PARAM_NAME = "param.sfo"
SCE_SYS_NAME = "sce_sys"

SAVEBLOCKS_MAX = 32768 # SAVESIZE WILL BE SAVEBLOCKS * 2¹⁵
SAVESIZE_MAX = saveblocks_to_bytes(SAVEBLOCKS_MAX)
SAVESIZE_MB_MIN = bytes_to_mb(saveblocks_to_bytes(SAVEBLOCKS_MIN))
SAVESIZE_MB_MAX = bytes_to_mb(SAVESIZE_MAX)

MAX_PATH_LEN = 1024
MAX_FILENAME_LEN = 255

# regex
PSN_USERNAME_RE = re.compile(r"^[a-zA-Z0-9_-]+$")

# ERRNO
CON_FAIL = frozenset([errno.ECONNREFUSED, errno.ETIMEDOUT, errno.EHOSTUNREACH, errno.ENETUNREACH])
CON_FAIL_MSG = "PS4 not connected!"

# EMBEDS
EMBED_TITLE_LIMIT = 256
EMBED_DESC_LIMIT = 4096
EMBED_FIELD_LIMIT = 25
EMBED_FIELD_VALUE_LIMIT = 1024

