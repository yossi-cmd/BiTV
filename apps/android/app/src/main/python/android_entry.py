from __future__ import annotations

import os


def start(data_dir: str, port: int) -> int:
    os.environ["BITV_DATA_DIR"] = str(data_dir)
    os.environ["HOME"] = str(data_dir)
    os.environ["BITV_API_PORT"] = str(port)
    from bitv_server import start_server

    return start_server(str(data_dir), int(port))
