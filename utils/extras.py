import os
import random
import string
from collections.abc import Sequence
from utils.constants import EMBED_DESC_LIMIT

def generate_random_string(length: int) -> str:
    characters = string.ascii_letters + string.digits
    random_string = "".join(random.choice(characters) for _ in range(length))
    return random_string

def randify_path(rand_str: str, p: str) -> str:
    stem, ext = os.path.splitext(p)
    if ext == ".bin":
        s = f"{stem}_{rand_str}{ext}"
    else:
        s = f"{p}_{rand_str}"
    return s

def derandify_path(p: str) -> str:
    stem, ext = os.path.splitext(p)
    if ext == ".bin":
        s = stem.rsplit("_", 1)[0] + ext
    else:
        s = p.rsplit("_", 1)[0]
    return s

def completed_print(names: Sequence[Sequence[str]] | Sequence[str], pos: int = EMBED_DESC_LIMIT // 4) -> str:
    assert pos > 0

    if isinstance(names[0], str):
        pass
    else:
        names = [x[0] for x in names]

    if len(names) == 1:
        return names[0]

    delim = ", "
    finished_files = delim.join(names)
    strlen = len(finished_files)
    i = len(names) - 1
    while strlen > pos and pos != 0:
        strlen -= (len(names[i]) + len(delim))
        finished_files = finished_files[:strlen]
        i -= 1
    if i != len(names) - 1:
        finished_files += ", ..."

    return finished_files

