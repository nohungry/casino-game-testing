#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""mark_image.py — 在截圖的複本上畫紅框，標出 Bug 的圖裡異常的地方。原圖不動。

用法：
  python3 scripts/checklist/mark_image.py --session <測試階段資料夾> --shot evidence/<檔名>.png --box <x>,<y>,<寬>,<高> [--box …] [--out evidence/<新檔名>.png]

什麼時候用：畫面已經不在、只剩截圖的時候。畫面還在就先在畫面上加框再截圖，做法見 .claude/skills/test-checklist/bugs.md「紅框」。
框在哪裡由 AI 看圖決定。這支程式只照給的位置畫，不看圖片的內容、不判定任何結果。
畫完用 Read 看一次輸出的那張圖：框有沒有框到說明講的地方。沒有框到就換一個 --out 的檔名，改 --box 再畫一次。

規則：
  - --shot 是 --session 那一站 evidence/ 裡的 png，寫成 evidence/<檔名>.png。只讀，不改。
  - --box 是框的左、上、寬、高，單位是圖上的像素，左上角是 0,0。可以給好幾個，每個各畫一個框。
  - 框線是紅色（#FF0000），畫在框的內側，不會超出給的範圍。粗細是圖片短邊的 0.4%（四捨五入），至少 3 個像素。
    所以框要比異常的地方大一點，框線才不會蓋到它。
  - 新的圖存成 --out；沒有寫就是原檔名後面加 -marked（evidence/a.png 存成 evidence/a-marked.png）。
    框線以外的像素跟原圖相同；原圖裡圖片以外的資料（色彩設定、文字註記）照抄。
  - 只收 8 位元的 RGB 與 RGBA、沒有交錯的 png：瀏覽器截的 png 就是這一種。
會擋下的（什麼都不寫）：
  - --shot 或 --out 不是 evidence/<檔名>.png 的寫法；沒有這個資料夾、沒有這張截圖。
  - 不是 png（看副檔名與內容）、交錯的、其他色彩格式的、動畫的、壞掉讀不出來的：會說怎麼重新截一張。被別的程式開著、打不開的也擋下。
  - 框超出圖片（會說圖片的寬與高），或小到框線會把裡面蓋滿。
  - 輸出檔已經存在：不蓋掉，用 --out 換一個檔名。

最後一行輸出 {"ok": true, "out": "evidence/<新檔名>.png", "file": 那張圖的絕對路徑, "size": [寬, 高], "line": 框線的粗細, "boxes": [[x, y, 寬, 高], …]}。
退出碼：0 成功；2 輸入不對，或不能做（沒有寫入任何東西）。
"""
import argparse
import functools
import itertools
import operator
import os
import re
import struct
import sys
import zlib

import common
from common import Refused
from shapes import is_evidence_path

SIGNATURE = b"\x89PNG\r\n\x1a\n"  # png 檔固定的開頭
RED = {2: b"\xff\x00\x00", 6: b"\xff\x00\x00\xff"}  # 色彩格式的代碼 → 一個紅色的像素；2 是 RGB，6 是 RGBA（不透明）
LINE_PER_MILLE, LINE_LEAST = 4, 3  # 框線的粗細：圖片短邊的千分之幾，與最少幾個像素
MOST_BYTES = 2 ** 31  # 解開以後超過這麼多的不讀；一般的截圖是幾百萬到幾千萬
MARKED = "-marked"
BOX = re.compile(r"(\d+),(\d+),(\d+),(\d+)")
RESHOOT = ("Bug 的截圖存成 png（browser_take_screenshot 的 type 寫 png）；已經是 jpg 的，在畫面上重現以後，"
           "照 .claude/skills/test-checklist/bugs.md「紅框」的「畫面還在」重新截一張")
low_byte = functools.partial(operator.and_, 0xFF)


class Unreadable(Exception):
    """png 檔的內容不對，讀不出圖片。參數是原因。"""


def box_of(text):
    """命令列的一個框 "x,y,寬,高" → (x, y, 寬, 高)。"""
    found = BOX.fullmatch(text)
    box = tuple(map(int, found.groups())) if found else None
    if not box or not (box[2] and box[3]):
        raise argparse.ArgumentTypeError(f"要寫成 <x>,<y>,<寬>,<高>，四個都是整數、中間沒有空格，寬與高至少是 1，例如 120,340,400,90（收到的是 {text}）")
    return box


def png_name(value):
    """evidence/<檔名>.png 的寫法。"""
    return is_evidence_path(value) and value.lower().endswith(".png")


# ---- 讀 png ----


def chunks_of(data):
    """png 檔裡的每一段 [(名稱, 內容), …]，到 IEND 為止。"""
    found, at = [], len(SIGNATURE)
    while not found or found[-1][0] != b"IEND":
        try:
            size, kind = struct.unpack(">I4s", data[at:at + 8])
            body, (check,) = data[at + 8:at + 8 + size], struct.unpack(">I", data[at + 8 + size:at + 12 + size])
        except struct.error:
            raise Unreadable("檔案不完整") from None
        if check != zlib.crc32(kind + body):
            raise Unreadable("內容跟核對碼不符")
        found.append((kind, body))
        at += 12 + size
    return found


def sub(line, above):
    """濾鏡 1：每個位元組加上左邊那個像素的。"""
    return bytes(map(low_byte, itertools.accumulate(line)))


def average(line, above):
    """濾鏡 3：加上左邊與上面的平均。"""
    left, row = 0, bytearray()
    for value, up in zip(line, above):
        left = (value + ((left + up) >> 1)) & 0xFF
        row.append(left)
    return row


def paeth(line, above):
    """濾鏡 4：左邊、上面、左上三個裡面，加上最接近「左＋上－左上」的那一個。"""
    left, corner, row = 0, 0, bytearray()
    for value, up in zip(line, above):
        to_left, to_up = abs(up - corner), abs(left - corner)
        to_corner = abs(left + up - 2 * corner)
        left = (value + (left if to_left <= to_up and to_left <= to_corner else up if to_up <= to_corner else corner)) & 0xFF
        corner = up
        row.append(left)
    return row


BY_CHANNEL = {1: sub, 3: average, 4: paeth}  # 要從左算到右的濾鏡：一個色版一個色版算，比一個位元組一個位元組找左邊的快


def unfilter(kind, line, prior, size):
    """一列的像素。line 是檔案裡濾過的那一列，prior 是上一列的像素（第一列的上一列全是 0），size 是一個像素幾個位元組。"""
    if kind == 0:
        return line
    if kind == 2:  # 加上正上方的
        return bytes(map(low_byte, map(operator.add, line, prior)))
    if kind not in BY_CHANNEL:
        raise Unreadable(f"沒有第 {kind} 種濾鏡")
    row = bytearray(len(line))
    for channel in range(size):
        row[channel::size] = BY_CHANNEL[kind](line[channel::size], prior[channel::size])
    return bytes(row)


class Image:
    """一張 png：寬、高、每一列的像素。讀不了的丟 Refused；name 是說明裡給人看的檔名。"""

    def __init__(self, path, name):
        try:
            with open(path, "rb") as f:
                data = f.read()
        except OSError as e:
            raise Refused(f"{name} 打不開（{e.strerror or e}）；被別的程式開著就先關掉，再執行一次") from None
        if not name.lower().endswith(".png") or not data.startswith(SIGNATURE):
            raise Refused(f"{name} 不是 png，這支程式只能在 png 上畫框。{RESHOOT}")
        try:
            odd = self.read(chunks_of(data))
        except Unreadable as e:
            raise Refused(f"{name} 壞了，讀不出來（{e}）：重新截一張。{RESHOOT}") from None
        if odd:
            raise Refused(f"{name} 是{odd}，這支程式畫不了。{RESHOOT}")

    def read(self, chunks):
        """讀出寬高與每一列。這支程式不收的格式，回傳它是哪一種，不讀像素。"""
        (first, header), kinds = chunks[0], [kind for kind, _ in chunks]
        if first != b"IHDR" or len(header) != 13 or b"IDAT" not in kinds:
            raise Unreadable("少了檔頭或圖片的資料")
        self.width, self.height, depth, color, packing, filtering, interlaced = struct.unpack(">IIBBBBB", header)
        if packing or filtering or not (self.width and self.height):
            raise Unreadable("檔頭的內容不對")
        if interlaced:
            return "交錯的 png"
        if b"acTL" in kinds:
            return "動畫的 png"
        if depth != 8 or color not in RED or (color == 2 and b"tRNS" in kinds):  # RGB 加 tRNS：指定一種顏色當透明，可能剛好是紅色
            return "色彩格式不是 8 位元 RGB 或 RGBA 的 png"
        start = kinds.index(b"IDAT")
        self.pixel, self.before, self.after = RED[color], chunks[:start], [chunk for chunk in chunks[start:] if chunk[0] != b"IDAT"]
        self.read_rows(b"".join(body for kind, body in chunks if kind == b"IDAT"))

    def read_rows(self, packed):
        """解開圖片的資料。lines 是檔案裡原本的每一列（第一個位元組是濾鏡的代碼），rows 是每一列的像素。"""
        size, wide = len(self.pixel), len(self.pixel) * self.width
        whole = self.height * (wide + 1)
        if whole > MOST_BYTES:
            raise Unreadable(f"寬 {self.width}、高 {self.height}，太大了")
        try:
            data = zlib.decompressobj().decompress(packed, whole + 1)  # 多要一個位元組：比寬高算出來的長，也是壞的
        except zlib.error:
            raise Unreadable("圖片的資料解不開") from None
        if len(data) != whole:
            raise Unreadable("圖片的資料跟寬高對不起來")
        self.lines, self.rows, prior = [], [], bytes(wide)
        for start in range(0, whole, wide + 1):
            prior = unfilter(data[start], data[start + 1:start + 1 + wide], prior, size)
            self.lines.append(data[start:start + 1 + wide])
            self.rows.append(prior)

    @property
    def line(self):
        """框線的粗細。"""
        return max(LINE_LEAST, (min(self.width, self.height) * LINE_PER_MILLE + 500) // 1000)

    def box_problems(self, boxes):
        """哪幾個框不能畫。"""
        for number, (x, y, wide, high) in enumerate(boxes, 1):
            which = f"第 {number} 個框（{x},{y},{wide},{high}）"
            if x + wide > self.width or y + high > self.height:
                yield (f"{which}超出圖片：圖片寬 {self.width}、高 {self.height}，這個框的右邊到 {x + wide}、下面到 {y + high}。"
                       "位置用圖上的像素，左上角是 0,0")
            elif min(wide, high) <= 2 * self.line:
                yield (f"{which}太小：框線粗 {self.line} 個像素、畫在框的內側，寬與高都要超過 {2 * self.line}，裡面才看得到東西。"
                       "把框放大，把異常的地方整個框在裡面")

    def draw(self, boxes):
        """把每個框的框線塗成紅色。"""
        size, line, self.drawn = len(self.pixel), self.line, set()
        for x, y, wide, high in boxes:
            for at in range(y, y + high):
                whole_row = at < y + line or at >= y + high - line  # 上下兩條框線整段塗，中間只塗左右兩段
                row = bytearray(self.rows[at])
                for left, count in [(x, wide)] if whole_row else [(x, line), (x + wide - line, line)]:
                    row[left * size:(left + count) * size] = self.pixel * count
                self.rows[at] = bytes(row)
                self.drawn.add(at)

    def packed(self):
        """png 檔的內容。沒有畫到的列照原本的寫；畫到的列、與上一列被畫到的列（它的濾鏡是跟上一列比的），直接寫像素。"""
        lines = [b"\x00" + row if at in self.drawn or at - 1 in self.drawn else self.lines[at] for at, row in enumerate(self.rows)]
        chunks = [*self.before, (b"IDAT", zlib.compress(b"".join(lines))), *self.after]
        return SIGNATURE + b"".join(struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body)) for kind, body in chunks)


# ---- 命令列 ----


def save_new(path, data):
    """存成新的檔案。已經有同名的就丟 FileExistsError，不蓋掉；沒寫完的不留下（它打不開，下次又會被當成已經有了）。"""
    with open(path, "xb") as f:
        try:
            f.write(data)
            f.flush()
        except OSError:
            try:
                f.close()
            finally:
                os.unlink(path)
            raise


def mark(a):
    if not is_evidence_path(a.shot):
        raise Refused(f"--shot 要寫成 evidence/<檔名>.png，是 --session 那一站 evidence/ 裡的截圖（收到的是 {a.shot}）")
    if not os.path.isdir(a.session):
        raise Refused(f"沒有這個資料夾：{common.absolute(a.session)}")
    if not os.path.isfile(os.path.join(a.session, a.shot)):
        raise Refused(f"沒有這張截圖：{a.shot}（在 {common.absolute(a.session)} 裡找）")
    image = Image(os.path.join(a.session, a.shot), a.shot)
    out = f"evidence/{os.path.splitext(os.path.basename(a.shot))[0]}{MARKED}.png" if a.out is None else a.out
    target, taken = os.path.join(a.session, out), f"{out} 已經有了，不蓋掉：用 --out 換一個檔名"
    problems = list(image.box_problems(a.box))
    if not png_name(out):
        problems.append(f"--out 要寫成 evidence/<新檔名>.png，存在同一站的 evidence/ 裡（收到的是 {out}）")
    elif os.path.lexists(target):
        problems.append(taken)
    if problems:
        raise Refused(*problems)
    image.draw(a.box)
    try:
        save_new(target, image.packed())
    except FileExistsError:  # 剛好有人先存了同名的
        raise Refused(taken) from None
    except OSError as e:
        raise Refused(f"寫不進 {common.absolute(target)}（{e.strerror or e}）；磁碟滿了就先清出空間，再執行一次") from None
    return {"out": out, "file": common.absolute(target), "size": [image.width, image.height], "line": image.line, "boxes": [list(box) for box in a.box]}


def build_parser():
    ap = common.ArgParser(description=__doc__.split("\n")[0])
    ap.add_argument("--session", required=True, help="測試階段資料夾（截圖所在的那一站）")
    ap.add_argument("--shot", required=True, help="要畫框的截圖：evidence/<檔名>.png")
    ap.add_argument("--box", required=True, action="append", type=box_of, metavar="X,Y,寬,高", help="框的左、上、寬、高（圖上的像素）；可以給好幾個")
    ap.add_argument("--out", help=f"新的圖存成 evidence/<新檔名>.png；沒有寫就是原檔名後面加 {MARKED}")
    return ap


def main(argv=None):
    common.setup_io()
    a = build_parser().parse_args(argv)
    try:
        result = mark(a)
    except Refused as e:
        return common.fail(list(e.args))
    common.emit({"ok": True, **result})
    return common.EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
