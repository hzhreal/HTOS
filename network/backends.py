from utils.constants import LOCAL_EXECUTOR

if LOCAL_EXECUTOR:
    from network.local_executor import LocalFTPps as FTPps, LocalSocketPS

    C1socket = LocalSocketPS()
else:
    from network.ftp_functions import FTPps
    from network.socket_functions import C1socket

__all__ = ["C1socket", "FTPps"]
