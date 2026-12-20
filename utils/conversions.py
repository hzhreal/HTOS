import math

def mb_to_bytes(n: int) -> int:
    return n << 20

def gb_to_bytes(n: int) -> int:
    return n << 30

def saveblocks_to_bytes_ps4(blocks: int) -> int:
    return blocks << 15
def saveblocks_to_bytes_ps5(blocks: int) -> int:
    return blocks << 16
def saveblocks_to_bytes(blocks: int, format: str) -> int:
    if format == "obs":
        return saveblocks_to_bytes_ps4(blocks)
    elif format == "ppr":
        return saveblocks_to_bytes_ps5(blocks)
    else:
        assert 0

def bytes_to_saveblocks_ps4(n: int) -> int:
    return n >> 15
def bytes_to_saveblocks_ps5(n: int) -> int:
    return n >> 16
def bytes_to_saveblocks(n: int, format: str) -> int:
    if format == "obs":
        return bytes_to_saveblocks_ps4(n)
    elif format == "ppr":
        return bytes_to_saveblocks_ps5(n)
    else:
        assert 0

def mb_to_saveblocks_ps4(n: int) -> int:
    return n << 5
def mb_to_saveblocks_ps5(n: int) -> int:
    return n << 4
def mb_to_saveblocks(n: int, format: str) -> int:
    if format == "obs":
        return mb_to_saveblocks_ps4(n)
    elif format == "ppr":
        return mb_to_saveblocks_ps5(n)
    else:
        assert 0

def bytes_to_mb(n: int) -> int:
    return n >> 20

def round_half_up(c: float) -> int:
    if c == 0.0:
        return 0

    negative = c < 0
    c = abs(c)

    if c - math.floor(c) < 0.5:
        n = math.floor(c)
    else:
        n = math.ceil(c)

    if negative:
        return -n
    return n

def hours_to_seconds(n: int) -> int:
    return n * 3600

def minutes_to_seconds(n: int) -> int:
    return n * 60

