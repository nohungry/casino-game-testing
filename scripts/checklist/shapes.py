#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""shapes.py — 檢查 AI 寫的 JSON 有沒有缺欄位、型態對不對。不是命令列程式，由其他程式以 import 使用。

一個 shape 是 {鍵: 檢查函式}；檢查函式收到值，回傳對不對。has_shape() 要求每個鍵都有而且都對，多出來的鍵不管。
"""


def is_text(value):
    return isinstance(value, str)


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


def has_shape(value, shape):
    """value 是物件，而且 shape 列的每個鍵都有、值都通過檢查。"""
    return isinstance(value, dict) and all(key in value and check(value[key]) for key, check in shape.items())
