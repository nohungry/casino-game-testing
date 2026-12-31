# -*- coding: utf-8 -*-
"""測試共用：在測試內產生合法的最小 PNG／JPEG bytes（絕不把圖檔放進 repo），並替 fixture 的列補上有效截圖。

截圖證據檢查（screenshot_evidence）要求每列 screenshots 為非空陣列且檔案有效。既有 fixture 一律用 give_shots()
補上有效截圖，而不是放寬檢查；要測紅燈的列自己明寫 screenshots（或用 shots=False 不補）。
"""
import os
import struct
import zlib


def png_bytes():
    def chunk(t, d):
        c = struct.pack(">I", len(d)) + t + d
        return c + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
    ihdr = struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
            + chunk(b"IDAT", zlib.compress(b"\x00\xff\x00\x00")) + chunk(b"IEND", b""))


def jpeg_bytes():
    return b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00\xff\xd9"


def write_shot(rd, name, data=None):
    d = os.path.join(rd, "screenshots")
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, name), "wb") as f:
        f.write(png_bytes() if data is None else data)


def materialize_shots(rd, rows):
    """替每列 screenshots 裡列出的每個檔名都寫出有效檔（供「文件範例列」這類自帶 screenshots 的 fixture）。"""
    for r in rows:
        if isinstance(r, dict) and isinstance(r.get("screenshots"), list):
            for n in r["screenshots"]:
                if isinstance(n, str) and n and "/" not in n and "\\" not in n:
                    write_shot(rd, n)
    return rows


def give_shots(rd, rows):
    """回傳新列表（不改原 dict，因為 fixture 常跨多個暫存目錄重用同一列）：沒有 screenshots 鍵的 dict 列補
    ["auto-<序>.png"] 並在 rd 寫出有效檔；已有 screenshots 鍵的列原樣保留。"""
    out = []
    for n, r in enumerate(rows, 1):
        if isinstance(r, dict) and "screenshots" not in r:
            r = dict(r, screenshots=[f"auto-{n}.png"])
            write_shot(rd, f"auto-{n}.png")
        out.append(r)
    return out
