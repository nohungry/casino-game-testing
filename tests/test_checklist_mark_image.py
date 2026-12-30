# -*- coding: utf-8 -*-
"""scripts/checklist/mark_image.py（在 Bug 截圖的複本上畫紅框）與 bugs.md 的測試。

圖片都在測試裡產生，repo 不放圖檔。
- 測試用自己的寫法產生與解讀 png：照 png 規格一個位元組一個位元組算，不用程式裡的函式。
- Anchor：這個寫法先跟外面的編碼器對過。ANCHOR 的兩張小圖是 Windows 內建的編碼器壓出來的，五種濾鏡都用到，
  Paeth 的列裡有兩種分得出來的平手；解出來要等於當初給它的像素。
- Marks：框線上的像素是紅的，其他像素與原圖相同，原圖沒有變。
- Refusals：每一種擋下各一個樣本；擋下時資料夾裡每一個檔案都跟原本一樣。
- Speed：一張全螢幕的截圖在幾秒內做完。
- Document：bugs.md 寫的指令與頁面片段，程式與頁面認得。
"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from checklist_samples import *  # noqa: E402,F403

import random  # noqa: E402
import struct  # noqa: E402
import zlib  # noqa: E402

SIGNATURE = b"\x89PNG\r\n\x1a\n"
RED = {3: b"\xff\x00\x00", 4: b"\xff\x00\x00\xff"}  # 一個像素幾個位元組 → 紅色
BUGS_MD = os.path.join(ROOT, ".claude", "skills", "test-checklist", "bugs.md")
BOX = (4, 5, 20, 12)  # 31×23 的樣本上畫得下的框；這個大小的圖，框線粗 3
INSIDE = 20 * 12 - 14 * 6  # 這個框的框線有幾個像素

# 6×8 的兩張小圖（RGBA 與 RGB，內容相同），由 Windows 內建的編碼器壓成 png；ANCHOR_PIXELS 是當初給它的 RGBA 像素
ANCHOR_RGBA = bytes.fromhex(
    "89504e470d0a1a0a0000000d4948445200000006000000080806000000dac68e38000000017352474200aece1ce900000004"
    "67414d410000b18f0bfc6105000000097048597300000ec300000ec301c76fa86400000086494441541857631050db5975bb"
    "de65c1f71d2f9fb18b55ddcfbcfef0c31bf7038a8cbfb78a2d63c002980533bfff4517646060606042178001c62b663d5e4f"
    "44bef07ce2fac5764dee9dd035b977426b6ceea8b0c8bce1f982ae9a8181818151776ff11e8937023f78be71fc517924f145"
    "e591c4178f23062f585e887ce04057cdc0c0c00000a2f22ebe8bf8e5170000000049454e44ae426082")
ANCHOR_RGB = bytes.fromhex(
    "89504e470d0a1a0a0000000d494844520000000600000008080200000055a4196f000000017352474200aece1ce900000004"
    "67414d410000b18f0bfc6105000000097048597300000ec300000ec301c76fa86400000062494441541857631050db79bbde"
    "e5fb8e97ec625599d71fbe713fc0f87bab18032a6016ccfc8e26c484c667606060bc62d6f344e4cb27ae5fd7e4de5d937bb7"
    "c6e60e8bcc1b1e7455ba7b8b25de08f07ce3507924a1f248c2e38801cb0b910f68aa00fab7220b79445e6b0000000049454e"
    "44ae426082")
ANCHOR_PIXELS = bytes.fromhex(
    "1026b97adb7f44a0f7b8e9e607167adf69d7e1f0ec47c021fbb516a6fbb516a6fbb516a6fbb516a6fbb516a6fbb516a68ec3"
    "0250c4bc0c7bdfb81190edb6139bf4b514a0f7b515a38ec30250c4bc0c7bdfb81190edb6139bf4b514a0f7b515a3d4368c4a"
    "b84a8056aa547a5c8072686e5690568002cc32a4f022983ed4368c4ad4368c4aaa547a5c8072686e02cc32a42dbd73bc45a9"
    "83b4519f8bb07581a3a49963bb98e127eb8015d163c42dbd73bc2dbd73bc519f8bb07581a3a4e127eb80")


# ---- 測試自己產生與解讀 png 的寫法 ----


def distances(left, up, corner):
    """Paeth：左、上、左上各離「左＋上－左上」多遠。"""
    guess = left + up - corner
    return abs(guess - left), abs(guess - up), abs(guess - corner)


def nearest(left, up, corner):
    """png 規格的 Paeth：三個裡面最近的；一樣近時先左、再上、最後左上。"""
    to_left, to_up, to_corner = distances(left, up, corner)
    return left if to_left <= to_up and to_left <= to_corner else up if to_up <= to_corner else corner


def guessed(kind, left, up, corner):
    """五種濾鏡各自預測的值。"""
    return (0, left, up, (left + up) // 2, nearest(left, up, corner))[kind]


def around(row, prior, at, size):
    """第 at 個位元組的（左, 上, 左上）；最左邊的像素沒有左與左上，當成 0。"""
    return (row[at - size], prior[at], prior[at - size]) if at >= size else (0, prior[at], 0)


def filtered(kind, row, prior, size):
    return bytes((value - guessed(kind, *around(row, prior, at, size))) & 255 for at, value in enumerate(row))


def unfiltered(kind, line, prior, size):
    row = bytearray()
    for at, value in enumerate(line):
        row.append((value + guessed(kind, *around(row, prior, at, size))) & 255)
    return bytes(row)


def chunk(kind, body):
    return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))


def header(width, height, size, depth=8, color=None, interlace=0):
    return chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, depth, {3: 2, 4: 6}[size] if color is None else color, 0, 0, interlace))


def lines_of(rows, size, kinds=(0,)):
    """每一列濾過以後的內容，前面是濾鏡的代碼；kinds 輪流用。"""
    prior, lines = bytes(len(rows[0])), []
    for at, row in enumerate(rows):
        kind = kinds[at % len(kinds)]
        lines.append(bytes([kind]) + (row if kind == 0 else filtered(kind, row, prior, size)))
        prior = row
    return b"".join(lines)


def png(rows, size, kinds=(0,), before=(), after=(), packed=None, pieces=2, end=True, **about):
    """一張 png。rows 是每一列的像素；before、after 是放在圖片資料前後的其他段；圖片資料分成 pieces 段。"""
    packed = zlib.compress(lines_of(rows, size, kinds)) if packed is None else packed
    cut = -(-len(packed) // pieces) if pieces else 0
    parts = [*before, *((b"IDAT", packed[cut * n:cut * (n + 1)]) for n in range(pieces)), *after, *([(b"IEND", b"")] if end else [])]
    return SIGNATURE + header(len(rows[0]) // size, len(rows), size, **about) + b"".join(chunk(kind, body) for kind, body in parts)


def chunks_in(data):
    found, at = [], len(SIGNATURE)
    while at < len(data):
        size, kind = struct.unpack(">I4s", data[at:at + 8])
        found.append((kind, data[at + 8:at + 8 + size]))
        at += 12 + size
    return found


def rows_in(data, size):
    """（每一列的像素, 每一列用的濾鏡）"""
    chunks = chunks_in(data)
    width, height = struct.unpack(">II", chunks[0][1][:8])
    wide = width * size
    raw = zlib.decompress(b"".join(body for kind, body in chunks if kind == b"IDAT"))
    assert len(raw) == height * (wide + 1), (len(raw), width, height)
    rows, kinds, prior = [], [], bytes(wide)
    for start in range(0, len(raw), wide + 1):
        kind, line = raw[start], raw[start + 1:start + 1 + wide]
        prior = line if kind == 0 else unfiltered(kind, line, prior, size)
        rows.append(prior)
        kinds.append(kind)
    return rows, kinds


def noise(width, height, size, seed=1):
    """沒有規則的像素：每一種濾鏡的每一種情況都會遇到。"""
    rnd = random.Random(seed)
    return [rnd.randbytes(width * size) for _ in range(height)]


def interlaced(rows, size):
    """交錯的圖片資料（Adam7）：分七次給，每次給一部分的像素。"""
    width, lines = len(rows[0]) // size, []
    for left, top, right, down in ((0, 0, 8, 8), (4, 0, 8, 8), (0, 4, 4, 8), (2, 0, 4, 4), (0, 2, 2, 4), (1, 0, 2, 2), (0, 1, 1, 2)):
        for y in range(top, len(rows), down):
            line = b"".join(rows[y][x * size:(x + 1) * size] for x in range(left, width, right))
            lines += [b"\x00" + line] if line else []
    return zlib.compress(b"".join(lines))


def on_line(x, y, boxes, line):
    """這個像素在不在某一個框的框線上：在框裡面，而且離框的邊不到 line。"""
    return any(left <= x < left + wide and top <= y < top + high
               and not (left + line <= x < left + wide - line and top + line <= y < top + high - line) for left, top, wide, high in boxes)


def differences(before, after, size, boxes, line):
    """（框線上有幾個像素, 不對的像素 [(x, y), …]）：框線上的要是紅的，其他的要跟原圖相同。"""
    count, wrong = 0, []
    for y, (old, new) in enumerate(zip(before, after, strict=True)):
        if not any(top <= y < top + high for _, top, _, high in boxes):
            wrong += [] if old == new else [("整列", y)]
            continue
        for x in range(len(old) // size):
            framed = on_line(x, y, boxes, line)
            count += framed
            if new[x * size:(x + 1) * size] != (RED[size] if framed else old[x * size:(x + 1) * size]):
                wrong.append((x, y))
    return count, wrong


class Shots(unittest.TestCase):
    """一個有 evidence/ 的資料夾，與執行程式的幾個寫法。"""

    def setUp(self):
        self.session = temp_dir(self)
        os.makedirs(os.path.join(self.session, "evidence"))

    def path(self, name):
        return os.path.join(self.session, *name.split("/"))

    def put(self, name, data):
        os.makedirs(os.path.dirname(self.path(name)), exist_ok=True)
        write_bytes(self.path(name), data)
        return name

    def mark(self, *args, session=None):
        return run("mark_image.py", "--session", session or self.session, *args)

    def marked(self, shot, *boxes, out=None):
        """畫框。回傳（最後一行, 新圖的內容）。"""
        r = self.mark("--shot", shot, *(arg for box in boxes for arg in ("--box", ",".join(map(str, box)))), *(("--out", out) if out else ()))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        result = last_json(r)
        return result, read_bytes(self.path(result["out"]))

    def files(self):
        """資料夾裡每一個檔案的內容。"""
        found = {}
        for folder, _, names in os.walk(self.session):
            found.update({os.path.relpath(os.path.join(folder, name), self.session): read_bytes(os.path.join(folder, name)) for name in names})
        return found


class Anchor(unittest.TestCase):
    """測試解讀 png 的寫法是對的：外面的編碼器壓的圖解得回原本的像素。這一段不過，後面的比對都不能信。"""

    SAMPLES = ((4, ANCHOR_RGBA, ANCHOR_PIXELS), (3, ANCHOR_RGB, bytes(value for at, value in enumerate(ANCHOR_PIXELS) if at % 4 != 3)))

    def test_reads_back_what_another_encoder_was_given(self):
        for size, data, pixels in self.SAMPLES:
            with self.subTest(size):
                rows, kinds = rows_in(data, size)
                self.assertEqual(b"".join(rows), pixels)
                self.assertEqual(sorted(set(kinds)), [0, 1, 2, 3, 4])  # 五種濾鏡都對過

    def test_the_other_encoders_image_has_both_kinds_of_tie(self):
        """Paeth 一樣近的時候選錯，只有這幾個像素看得出來：左與左上一樣近（選左）、上與左上一樣近（選上）。"""
        for size, data, _ in self.SAMPLES:
            rows, kinds = rows_in(data, size)
            ties = {"left": 0, "up": 0}
            for y in (y for y, kind in enumerate(kinds) if kind == 4):
                for at in range(size, len(rows[y])):
                    left, up, corner = around(rows[y], rows[y - 1], at, size)
                    to_left, to_up, to_corner = distances(left, up, corner)
                    ties["left"] += to_left == to_corner < to_up and left != corner
                    ties["up"] += to_up == to_corner < to_left and up != corner
            with self.subTest(size):
                self.assertGreaterEqual(min(ties.values()), 3, ties)

    def test_the_program_reads_the_same_pixels(self):
        import mark_image

        for size, data, pixels in self.SAMPLES:
            path = os.path.join(temp_dir(self), "a.png")
            write_bytes(path, data)
            image = mark_image.Image(path, "evidence/a.png")
            with self.subTest(size):
                self.assertEqual(((image.width, image.height), b"".join(image.rows)), ((6, 8), pixels))

    def test_what_this_test_writes_it_reads_back(self):
        for size in (3, 4):
            for kind in range(5):
                rows = noise(9, 7, size, seed=kind)
                with self.subTest(size=size, kind=kind):
                    self.assertEqual(rows_in(png(rows, size, (kind,)), size), (rows, [kind] * 7))


class Marks(Shots):
    def test_the_line_is_red_and_every_other_pixel_is_as_it_was(self):
        for size in (3, 4):
            for kinds in ((0,), (1,), (2,), (3,), (4,), (0, 1, 2, 3, 4), (4, 2, 3, 1)):
                with self.subTest(size=size, kinds=kinds):
                    rows, name = noise(31, 23, size, seed=size * 10 + len(kinds)), f"g{size}-{''.join(map(str, kinds))}"
                    data = png(rows, size, kinds)
                    self.assertEqual(set(rows_in(data, size)[1]), set(kinds))  # 樣本真的用了這幾種濾鏡
                    result, out = self.marked(self.put(f"evidence/{name}.png", data), BOX)
                    self.assertEqual(differences(rows, rows_in(out, size)[0], size, [BOX], 3), (INSIDE, []))
                    self.assertEqual(read_bytes(self.path(f"evidence/{name}.png")), data)  # 原圖沒有變
                    target = os.path.abspath(self.path(f"evidence/{name}-marked.png")).replace(os.sep, "/")
                    self.assertEqual(result, {"ok": True, "out": f"evidence/{name}-marked.png", "file": target, "size": [31, 23], "line": 3, "boxes": [list(BOX)]})

    def test_a_changed_pixel_anywhere_is_noticed(self):
        """比對的寫法自己要看得見：框線外面、框裡面改了一個像素，或框線上有一個不是紅的，都要列出來。"""
        rows = noise(31, 23, 3)
        after, _ = rows_in(self.marked(self.put("evidence/g.png", png(rows, 3, (4,))), BOX)[1], 3)
        for x, y in ((0, 0), (30, 22), (10, 10), (4, 5), (23, 16), (3, 5), (24, 16), (4, 17)):  # 外面、裡面、框線的角、剛好在框外一格的
            changed = [bytearray(row) for row in after]
            changed[y][x * 3 + 1] ^= 1
            with self.subTest((x, y)):
                self.assertEqual(differences(rows, list(map(bytes, changed)), 3, [BOX], 3), (INSIDE, [("整列", y) if not 5 <= y < 17 else (x, y)]))

    def test_the_line_is_thicker_on_a_larger_image(self):
        import mark_image

        rows, box = noise(900, 880, 3), (100, 200, 300, 150)
        result, out = self.marked(self.put("evidence/big.png", png(rows, 3)), box)
        self.assertEqual(result["line"], 4)
        self.assertEqual(differences(rows, rows_in(out, 3)[0], 3, [box], 4), (300 * 150 - 292 * 142, []))
        image = mark_image.Image.__new__(mark_image.Image)
        for short, line in ((23, 3), (874, 3), (875, 4), (1080, 4), (1125, 5), (2160, 9)):  # 短邊的 0.4%，四捨五入，至少 3
            image.width, image.height = short, short + 500
            with self.subTest(short):
                self.assertEqual(image.line, line)

    def test_several_boxes_may_overlap(self):
        rows, boxes = noise(40, 30, 4), [(2, 3, 20, 15), (10, 8, 25, 20), (30, 0, 10, 9)]
        result, out = self.marked(self.put("evidence/g.png", png(rows, 4, (3, 4))), *boxes)
        count, wrong = differences(rows, rows_in(out, 4)[0], 4, boxes, 3)
        self.assertEqual((wrong, result["boxes"]), ([], [list(box) for box in boxes]))
        self.assertLess(max(20 * 15 - 14 * 9, 25 * 20 - 19 * 14), count)  # 不只畫了一個
        self.assertLess(count, sum(wide * high - (wide - 6) * (high - 6) for _, _, wide, high in boxes))  # 重疊的地方只算一次

    def test_a_box_may_be_the_whole_image_or_just_wider_than_its_line(self):
        rows = noise(31, 23, 3)
        shot = self.put("evidence/g.png", png(rows, 3, (2,)))
        for number, box in enumerate(((0, 0, 31, 23), (0, 0, 7, 7), (24, 16, 7, 7))):
            with self.subTest(box):
                _, out = self.marked(shot, box, out=f"evidence/edge-{number}.png")
                wide, high = box[2:]
                self.assertEqual(differences(rows, rows_in(out, 3)[0], 3, [box], 3), (wide * high - (wide - 6) * (high - 6), []))

    def test_the_new_image_goes_where_out_says(self):
        data = png(noise(31, 23, 3), 3)
        for shot, out, saved in (("evidence/g.png", None, "evidence/g-marked.png"), ("evidence/大廳 1.PNG", None, "evidence/大廳 1-marked.png"),
                                 ("evidence/g.png", "evidence/甲_01.png", "evidence/甲_01.png"), ("evidence/g.png", "evidence/x.PNG", "evidence/x.PNG")):
            with self.subTest(shot=shot, out=out):
                before = self.files() | {os.path.normpath(shot): data}
                result, written = self.marked(self.put(shot, data), BOX, out=out)
                self.assertEqual(result["out"], saved)
                self.assertEqual(self.files(), before | {os.path.normpath(saved): written})  # 只多了這一個檔案

    def test_everything_else_in_the_file_is_kept(self):
        rows = noise(31, 23, 3)
        before = [(b"gAMA", struct.pack(">I", 45455)), (b"pHYs", struct.pack(">IIB", 3780, 3780, 1)), (b"tEXt", b"Software\x00sample")]
        after = [(b"tEXt", b"Comment\x00after the image")]
        for pieces, tail in ((1, b""), (5, b"left over after the end")):  # 圖片資料分幾段都可以；結尾後面多出來的不管
            data = png(rows, 3, (4,), before=before, after=after, pieces=pieces)
            with self.subTest(pieces):
                _, out = self.marked(self.put(f"evidence/p{pieces}.png", data + tail), BOX)
                self.assertEqual([part for part in chunks_in(out) if part[0] != b"IDAT"], [chunks_in(data)[0], *before, *after, (b"IEND", b"")])
                self.assertEqual(differences(rows, rows_in(out, 3)[0], 3, [BOX], 3), (INSIDE, []))


class Refusals(Shots):
    GOOD = ("--shot", "evidence/g.png", "--box", "4,5,20,12")

    def setUp(self):
        super().setUp()
        self.rows = noise(31, 23, 3)
        self.put("evidence/g.png", png(self.rows, 3, (4,)))

    def refused(self, *args, says=(), session=None):
        """被擋下：退出碼 2、最後一行 ok 是 false、資料夾裡每一個檔案都跟原本一樣。回傳說明。"""
        before = self.files()
        r = self.mark(*args, session=session)
        self.assertEqual((r.returncode, last_json(r)["ok"]), (2, False), r.stdout + r.stderr)
        self.assertEqual(self.files(), before)
        text = "\n".join(last_json(r)["problems"])
        self.assertEqual([word for word in says if word not in text], [], text)
        return last_json(r)["problems"]

    def not_read(self, name, data, *says):
        """這個內容的圖不收；同一個框，畫在好的圖上是可以的（見 test_the_same_call_on_a_good_image_passes）。"""
        self.refused("--shot", self.put(name, data), "--box", "4,5,20,12", says=says)

    def test_the_same_call_on_a_good_image_passes(self):
        self.assertEqual(self.mark(*self.GOOD).returncode, 0)

    def test_a_shot_that_is_not_written_as_a_file_in_evidence(self):
        self.put("evidence/sub/g.png", read_bytes(self.path("evidence/g.png")))
        self.put("g.png", read_bytes(self.path("evidence/g.png")))
        for shot in ("g.png", "evidence/sub/g.png", self.path("evidence/g.png"), "evidence/../evidence/g.png", "evidence\\g.png", "Evidence/g.png", "evidence/g.png."):
            with self.subTest(shot):
                self.refused("--shot", shot, "--box", "4,5,20,12", says=["--shot 要寫成 evidence/<檔名>.png"])

    def test_a_folder_or_a_shot_that_is_not_there(self):
        self.refused(*self.GOOD, session=os.path.join(self.session, "none"), says=["沒有這個資料夾"])
        self.refused("--shot", "evidence/none.png", "--box", "4,5,20,12", says=["沒有這張截圖：evidence/none.png"])
        os.makedirs(self.path("evidence/folder.png"))  # 是資料夾，不是檔案
        self.refused("--shot", "evidence/folder.png", "--box", "4,5,20,12", says=["沒有這張截圖"])

    def test_an_image_that_is_not_a_png(self):
        good, jpeg = read_bytes(self.path("evidence/g.png")), b"\xff\xd8\xff\xe0\x00\x10JFIF\x00" + bytes(200)
        for name, data in (("evidence/shot.jpg", jpeg), ("evidence/named-png.png", jpeg), ("evidence/named-jpg.jpg", good), ("evidence/empty.png", b""),
                           ("evidence/text.png", "不是圖片".encode("utf-8")), ("evidence/shot.webp", b"RIFF" + bytes(40))):
            with self.subTest(name):
                self.not_read(name, data, "不是 png", "Bug 的截圖存成 png", "已經是 jpg 的，在畫面上重現以後", "bugs.md")

    def test_an_interlaced_png(self):
        self.not_read("evidence/interlaced.png", png(self.rows, 3, packed=interlaced(self.rows, 3), interlace=1), "交錯的 png", "bugs.md")
        self.not_read("evidence/interlaced-4.png", png(noise(31, 23, 4), 4, packed=interlaced(noise(31, 23, 4), 4), interlace=1), "交錯的 png")

    def test_other_colour_formats(self):
        def other(size, **about):
            """寬 31、高 23，一個像素 size 個位元組的另一種格式；圖片資料照那一種格式寫。"""
            rows = [bytes(value % 16 for value in row) for row in noise(31, 23, size)] if about.get("color") == 3 else noise(31, 23, size)
            return png(self.rows, 3, packed=zlib.compress(lines_of(rows, size)), **about)

        samples = {
            "palette": other(1, color=3, before=[(b"PLTE", bytes(range(48)))]),
            "grey": other(1, color=0),
            "grey-alpha": other(2, color=4),
            "rgb-16": other(6, depth=16),
            "rgba-16": other(8, depth=16, color=6),
            "rgb-one-colour-transparent": png(self.rows, 3, before=[(b"tRNS", b"\x00\xff\x00\x00\x00\x00")]),
        }
        for name, data in samples.items():
            with self.subTest(name):
                self.assertEqual(struct.unpack(">II", chunks_in(data)[0][1][:8]), (31, 23))  # 樣本的寬高照 IHDR 是對的，被擋下只因為色彩格式
                self.not_read(f"evidence/{name}.png", data, "色彩格式不是 8 位元 RGB 或 RGBA", "bugs.md")

    def test_an_animated_png(self):
        self.not_read("evidence/animated.png", png(self.rows, 3, before=[(b"acTL", struct.pack(">II", 1, 0))]), "動畫的 png")

    def test_a_png_that_cannot_be_read(self):
        good = png(self.rows, 3, (1, 2), pieces=1)
        start = good.index(b"IDAT")
        flipped = bytearray(good)
        flipped[start + 20] ^= 0x40
        samples = {
            "cut-in-the-middle": (good[:len(good) // 2], "檔案不完整"),
            "cut-before-the-end": (png(self.rows, 3, end=False), "檔案不完整"),
            "only-the-start": (SIGNATURE, "檔案不完整"),
            "one-byte-changed": (bytes(flipped), "核對碼"),
            "not-compressed-data": (png(self.rows, 3, packed=b"not zlib data at all"), "解不開"),
            "data-cut-short": (png(self.rows, 3, packed=zlib.compress(lines_of(self.rows, 3))[:-40]), "對不起來"),
            "one-row-missing": (png(self.rows, 3, packed=zlib.compress(lines_of(self.rows[:-1], 3))), "對不起來"),
            "one-row-more": (png(self.rows, 3, packed=zlib.compress(lines_of(self.rows + self.rows[:1], 3))), "對不起來"),
            "filter-5": (png(self.rows, 3, packed=zlib.compress(b"".join(b"\x05" + row for row in self.rows))), "第 5 種濾鏡"),
            "no-image-data": (png(self.rows, 3, pieces=0), "少了檔頭或圖片的資料"),
            "header-not-first": (SIGNATURE + chunk(b"tEXt", b"a\x00b") + good[len(SIGNATURE):], "少了檔頭或圖片的資料"),
            "short-header": (SIGNATURE + chunk(b"IHDR", bytes(12)) + good[good.index(b"IDAT") - 4:], "少了檔頭或圖片的資料"),
            "no-width": (SIGNATURE + header(0, 23, 3) + good[good.index(b"IDAT") - 4:], "檔頭的內容不對"),
            "unknown-compression": (SIGNATURE + chunk(b"IHDR", struct.pack(">IIBBBBB", 31, 23, 8, 2, 1, 0, 0)) + good[good.index(b"IDAT") - 4:], "檔頭的內容不對"),
            "far-too-large": (SIGNATURE + header(2 ** 31 - 1, 2 ** 31 - 1, 3) + good[good.index(b"IDAT") - 4:], "太大了"),
        }
        for name, (data, why) in samples.items():
            with self.subTest(name):
                self.not_read(f"evidence/{name}.png", data, "壞了，讀不出來", why, "重新截一張")

    def test_a_box_that_is_not_four_numbers(self):
        for box in ("4,5,20", "4,5,20,12,1", "a,b,c,d", "4,5,0,12", "4,5,20,0", "4, 5, 20, 12", "4.5,5,20,12", "4，5，20，12", "", "4 5 20 12"):
            with self.subTest(box):
                self.refused("--shot", "evidence/g.png", "--box", box, says=["命令列參數不對", "<x>,<y>,<寬>,<高>"])
        self.refused("--shot", "evidence/g.png", "--box", "-4,5,20,12", says=["命令列參數不對"])
        self.refused("--shot", "evidence/g.png", "--box=-4,5,20,12", says=["命令列參數不對", "<x>,<y>,<寬>,<高>"])
        self.refused("--shot", "evidence/g.png", says=["命令列參數不對", "--box"])
        self.refused(*self.GOOD, "--box", "4,5,20", says=["命令列參數不對"])  # 好幾個框裡有一個不對

    def test_a_box_that_leaves_the_image(self):
        for box in ("12,5,20,12", "4,12,20,12", "31,5,7,7", "4,23,7,7", "0,0,32,23", "0,0,31,24", "4,5,99999999999,12"):
            with self.subTest(box):
                self.refused("--shot", "evidence/g.png", "--box", box, says=["超出圖片", "圖片寬 31、高 23", f"（{box}）"])
        problems = self.refused(*self.GOOD, "--box", "30,5,7,7", "--box", "0,20,7,7")  # 好的那一個也不畫
        self.assertEqual([problem[:6] for problem in problems], ["第 2 個框", "第 3 個框"])

    def test_a_box_that_its_own_line_would_fill(self):
        for box in ("4,5,6,12", "4,5,20,6", "4,5,1,1", "0,0,6,23"):
            with self.subTest(box):
                self.refused("--shot", "evidence/g.png", "--box", box, says=["太小", "框線粗 3 個像素", "都要超過 6"])

    def test_an_image_that_is_already_there_is_not_replaced(self):
        self.assertEqual(self.mark(*self.GOOD).returncode, 0)
        self.refused(*self.GOOD, says=["evidence/g-marked.png 已經有了，不蓋掉", "--out"])
        self.refused(*self.GOOD, "--out", "evidence/g.png", says=["evidence/g.png 已經有了，不蓋掉"])  # 原圖
        if os.name == "nt":  # Windows 的檔名不分大小寫
            self.refused(*self.GOOD, "--out", "evidence/G-MARKED.png", says=["已經有了"])
        os.makedirs(self.path("evidence/folder.png"))
        self.refused(*self.GOOD, "--out", "evidence/folder.png", says=["已經有了"])

    def test_an_out_that_is_not_written_as_a_png_in_evidence(self):
        for out in ("x.png", "evidence/x.jpg", "evidence/x", "evidence/sub/x.png", os.path.join(self.session, "evidence", "x.png"), "evidence/../x.png", "../x.png", "", "evidence/.png "):
            with self.subTest(out):
                self.refused(*self.GOOD, "--out", out, says=["--out 要寫成 evidence/<新檔名>.png"])

    def test_every_problem_is_said_at_once(self):
        self.assertEqual(self.mark(*self.GOOD).returncode, 0)
        problems = self.refused(*self.GOOD, "--box", "30,5,7,7", "--box", "4,5,6,6")
        self.assertEqual([re.match("第 [0-9] 個框|evidence/g-marked.png", problem)[0] for problem in problems], ["第 2 個框", "第 3 個框", "evidence/g-marked.png"])


class Saving(Shots):
    """存檔：不蓋掉已經有的，沒寫完的不留下。"""

    def setUp(self):
        super().setUp()
        self.put("evidence/g.png", png(noise(31, 23, 3), 3))
        self.args = ("--session", self.session, "--shot", "evidence/g.png", "--box", "4,5,20,12")

    def test_an_image_saved_by_someone_else_in_between_is_not_replaced(self):
        """檢查的時候還沒有，要寫的時候已經有了：別的程式剛好存了同名的。"""
        self.put("evidence/g-marked.png", b"saved by someone else")
        before = self.files()
        with mock.patch("os.path.lexists", return_value=False):
            r = call("mark_image.py", *self.args)
        self.assertEqual((r.returncode, last_json(r)["ok"]), (2, False), r.stdout + r.stderr)
        self.assertIn("evidence/g-marked.png 已經有了，不蓋掉", last_json(r)["problems"][0])
        self.assertEqual(self.files(), before)

    def test_an_image_that_could_not_be_written_whole_is_not_left(self):
        """磁碟滿了，只寫進一半：那個檔案打不開，留著的話下次又會被當成已經有了。"""
        real = open

        class Full:
            def __init__(self, file):
                self.file = file

            def __enter__(self):
                return self

            def __exit__(self, *error):
                self.file.close()

            def write(self, data):
                self.file.write(data[:10])
                raise OSError(28, "No space left on device")

            def __getattr__(self, name):
                return getattr(self.file, name)

        def opened(path, mode="r", *args, **more):
            return Full(real(path, mode, *args, **more)) if mode == "xb" else real(path, mode, *args, **more)

        before = self.files()
        with mock.patch("mark_image.open", opened, create=True):
            r = call("mark_image.py", *self.args)
        self.assertEqual((r.returncode, last_json(r)["ok"]), (2, False), r.stdout + r.stderr)
        problem, = last_json(r)["problems"]
        self.assertEqual([word for word in ("寫不進", "evidence/g-marked.png", "No space left on device") if word not in problem], [])
        self.assertEqual(self.files(), before)
        r = call("mark_image.py", *self.args)  # 同一個指令，寫得進去的時候是可以的
        self.assertEqual((r.returncode, sorted(set(self.files()) - set(before))), (0, [os.path.normpath("evidence/g-marked.png")]), r.stdout + r.stderr)


    def test_a_shot_that_cannot_be_opened_is_said(self):
        """被別的程式鎖住的截圖：說出原因，最後一行照樣是 JSON。"""
        real = open

        def opened(path, mode="r", *args, **more):
            if mode == "rb":
                raise PermissionError(13, "Permission denied", path)
            return real(path, mode, *args, **more)

        before = self.files()
        with mock.patch("mark_image.open", opened, create=True):
            r = call("mark_image.py", *self.args)
        self.assertEqual((r.returncode, last_json(r)["ok"]), (2, False), r.stdout + r.stderr)
        self.assertEqual([word for word in ("evidence/g.png 打不開", "Permission denied") if word not in last_json(r)["problems"][0]], [])
        self.assertEqual(self.files(), before)


class Speed(Shots):
    def test_a_full_screen_shot_takes_seconds(self):
        """1920×1080、RGBA、每一列都是最慢的濾鏡（Paeth）。量這支程式自己用掉的處理器時間：電腦忙的時候也差不多。"""
        width, height, rnd = 1920, 1080, random.Random(5)
        lines = b"".join(b"\x04" + rnd.randbytes(width * 4) for _ in range(height))  # 濾過的內容隨便給，解出來都是一張圖
        self.put("evidence/full.png", SIGNATURE + header(width, height, 4) + chunk(b"IDAT", zlib.compress(lines, 1)) + chunk(b"IEND", b""))
        started = time.process_time()
        r = call("mark_image.py", "--session", self.session, "--shot", "evidence/full.png", "--box", "600,300,420,180")
        spent = time.process_time() - started
        self.assertEqual((r.returncode, last_json(r)["size"], last_json(r)["line"]), (0, [1920, 1080], 4), r.stdout + r.stderr)
        self.assertLess(spent, 10, "一張全螢幕的截圖要在幾秒內畫完")


class Document(unittest.TestCase):
    """bugs.md 寫的指令與頁面片段，照抄就能用。"""

    def setUp(self):
        self.text = read_text(BUGS_MD)

    def test_every_command_line_is_accepted(self):
        commands = re.findall(r"python3 scripts/checklist/(\w+\.py)((?:[^`\n<]|<[^>\n]*>)*)", self.text)
        self.assertIn("mark_image.py", [script for script, _ in commands])
        for script, rest in commands:
            action = re.match(r"\s+([a-z][a-z-]*)", rest)
            help_text = run(script, *([action[1]] if action else []), "--help").stdout
            with self.subTest(script + rest):
                self.assertEqual([option for option in re.findall(r"--[a-z][a-z0-9-]*", rest) if option not in help_text], [])
                self.assertIn(f"{script} {action[1]}" if action else script, help_text)

    def test_values_in_commands_are_in_single_quotes(self):
        """雙引號裡的 $ 與反引號會被 shell 換掉：路徑與名稱都放在單引號裡。"""
        commands = re.findall(r"python3 scripts/checklist/[^`\n]*", self.text)
        self.assertEqual([command for command in commands if '"' in command], [])
        bare = {value for command in commands for value in re.findall(r"<[^<>\n]+>", re.sub(r"'[^']*'", "", command))}
        self.assertEqual(bare, {"<編號>"})  # 數字

    def test_the_program_points_to_sections_that_exist(self):
        import mark_image

        titles = [line.lstrip("# ") for line in self.text.splitlines() if line.startswith("#")]
        named = re.findall(r"「([^」]+)」", mark_image.RESHOOT)
        self.assertEqual(len(named), 2)
        self.assertEqual([name for name in named if not any(name in title for title in titles)], [])

    def test_the_example_is_what_the_program_does(self):
        """文件裡寫的框線粗細與輸出的檔名，跟程式的相同。"""
        import mark_image

        self.assertIn(f"至少 {mark_image.LINE_LEAST} 個像素", self.text)
        self.assertIn(f"短邊的 {mark_image.LINE_PER_MILLE / 10:g}%", self.text)
        self.assertIn(f"`{mark_image.MARKED}`", self.text)
        session = temp_dir(self)
        os.makedirs(os.path.join(session, "evidence"))
        write_bytes(os.path.join(session, "evidence", "g.png"), png(noise(31, 23, 3), 3))
        result = last_json(call("mark_image.py", "--session", session, "--shot", "evidence/g.png", "--box", "4,5,20,12"))
        section = self.text.split("### 畫面不在了")[1].split("\n## ")[0]
        self.assertEqual([key for key in ("out", "file", "size") if f"輸出的 `{key}`" not in section or key not in result], [])  # 文件叫人看的欄位，輸出裡真的有

    def test_the_examples_are_what_bugs_py_takes(self):
        """bug.json 的例子，bugs.py 認得每一欄；例子寫的「寫進表單的是」，就是程式排出來的。"""
        import bug_rules
        import bugs

        examples = [json.loads(block) for block in re.findall(r"```json\n(.*?)```", self.text, re.DOTALL)]
        self.assertEqual(len(examples), 2)
        for example in examples:
            path = os.path.join(temp_dir(self), "bug.json")
            write_json(path, example)
            request = bugs.read_request(path, bugs.WRITE, bugs.WRITE_OPTIONAL)
            self.assertEqual(list(bugs.text_problems("甲", request["text"])), [])
        lines = bug_rules.bet_lines(request["bill_nos"], request["round_nos"] or [], request["member"], bugs.date_of(request["bet_date"]))
        self.assertIn("```text\n" + bug_rules.full_text("甲", ["遊戲一", "遊戲二"], request["text"], lines) + "\n```", self.text)
        write_json(path, {**example, "games": ["遊戲一"]})  # 對照：不認得的欄位會被擋下，上面那一步不是什麼都收
        self.assertRaises(bugs.Refused, bugs.read_request, path, bugs.WRITE, bugs.WRITE_OPTIONAL)

    @unittest.skipUnless(shutil.which("node"), "node not installed")
    def test_the_page_snippets_add_and_remove_the_boxes(self):
        import mark_image

        image = mark_image.Image.__new__(mark_image.Image)
        image.width, image.height = 1920, 1080
        add, remove = re.findall(r"```js\n(.*?)```", self.text, re.DOTALL)
        page = r"""
        const made = [];
        globalThis.window = { innerWidth: 1920, innerHeight: 1080 };
        const element = () => ({ style: {}, className: "", remove() { made.splice(made.indexOf(this), 1); } });
        globalThis.document = {
          createElement: (tag) => ({ ...element(), tag }),
          documentElement: { appendChild: (e) => made.push(e) },
          querySelectorAll: (selector) => made.filter((e) => "." + e.className === selector),
        };
        const added = (__ADD__)();
        const styles = made.map((e) => [e.tag, e.style.cssText]);
        const removed = (__REMOVE__)();
        console.log(JSON.stringify({ added, styles, removed, left: made.length, again: (__REMOVE__)() }));
        """.replace("__ADD__", add.strip()).replace("__REMOVE__", remove.strip())
        r = subprocess.run(["node", "-e", page], capture_output=True)
        self.assertEqual(r.returncode, 0, r.stderr.decode("utf-8", "replace"))
        got = json.loads(r.stdout.decode("utf-8").strip().splitlines()[-1])
        self.assertEqual((got["added"], got["removed"], got["left"], got["again"]), (1, 1, 0, 0))
        (tag, style), = got["styles"]
        self.assertEqual(tag, "div")
        line = f"border:{image.line}px solid #FF0000"  # 粗細跟 mark_image.py 畫在同樣大小的圖上的相同
        for part in ("position:fixed", "left:120px", "top:340px", "width:400px", "height:90px", "box-sizing:border-box", line, "pointer-events:none"):
            self.assertIn(part, style.split(";"))


if __name__ == "__main__":
    unittest.main()
