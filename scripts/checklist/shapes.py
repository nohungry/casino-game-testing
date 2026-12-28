#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""shapes.py — 檢查 AI 寫的 JSON 有沒有缺欄位、型態對不對。不是命令列程式，由其他程式以 import 使用。

一個 shape 是 {鍵: 檢查函式}；檢查函式收到值，回傳對不對。has_shape() 要求每個鍵都有而且都對，多出來的鍵不管；wrong_keys() 說出是哪幾個鍵不對。
"""
import re

import common

# 證據檔的路徑：直接放在 evidence/ 裡。檔名最後的點與空格 Windows 會去掉，同一個檔案就有兩種寫法，所以不能用
EVIDENCE_PATH = re.compile(r"evidence/[^/\\:]*[^/\\:. ]")


def is_text(value):
    return isinstance(value, str)


def is_one_line(value):
    """有內容、沒有換行與多餘空白的文字；拿來當名稱或編號，印出來一定在同一行。"""
    return isinstance(value, str) and value != "" and common.norm(value) == value


def is_evidence_path(value):
    return isinstance(value, str) and EVIDENCE_PATH.fullmatch(value) is not None


def is_text_or_none(value):
    return value is None or isinstance(value, str)


def is_flag(value):
    return isinstance(value, bool)


def is_count(value):
    return type(value) is int  # True 與 False 不算數字


def is_texts(value):
    return isinstance(value, list) and all(isinstance(text, str) for text in value)


def one_of(allowed):
    return lambda value: isinstance(value, str) and value in allowed


def is_list_of(shape=None):
    """清單；有給 shape 時，每一個都要符合。"""
    return lambda value: isinstance(value, list) and all(shape is None or has_shape(item, shape) for item in value)


def wrong_keys(value, shape):
    """shape 列的鍵裡，value 缺少的、或值不對的。value 不是物件時是全部。"""
    found = value if isinstance(value, dict) else {}
    return [key for key, check in shape.items() if key not in found or not check(found[key])]


def has_shape(value, shape):
    """value 是物件，而且 shape 列的每個鍵都有、值都通過檢查。"""
    return isinstance(value, dict) and not wrong_keys(value, shape)
