#!/usr/bin/env python3
"""将当前 WIKI 图鉴同步到独立赛季 Lua 和 Excel。

S5 起 WIKI 改用「按赛季压缩模块」：模块:精灵图鉴/S5/配置 指向 数据/{精灵,辅助,...}，
内容为 dragon-tuples-1 编码（字段名表 + [字段下标, 值] 元组）。本脚本负责解码。

用法:
    python3 tools/s5_sync.py --season        # 只生成 S5Season.lua
    python3 tools/s5_sync.py --xlsx          # 只同步 Excel
    python3 tools/s5_sync.py                 # 两者都做
    python3 tools/s5_sync.py --xlsx --dry-run # 打印单元格差异

依赖: 解析用标准库；写 Excel 需要 openpyxl（用 DSH 自带 Python 运行即可）。
"""

import argparse
import json
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from luatab import array, lua_literal, parse_lua  # noqa: E402
from workbook_sync import sync_workbook  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
S5_DIR = os.path.join(ROOT, "data", "wiki_modules", "精灵图鉴", "S5")
XLSX = os.path.join(ROOT, "data", "spreadsheets", "洛克王国世界图鉴Lite.xlsx")

EGG_GROUPS = {
    1: "未发现", 2: "巨灵组", 3: "两栖组", 4: "昆虫组", 5: "天空组",
    6: "动物组", 7: "妖精组", 8: "植物组", 9: "拟人组", 10: "软体组",
    11: "大地组", 12: "魔力组", 13: "海洋组", 14: "飞龙组", 15: "机械组",
}

SEASON_LABELS = {
    "none": "常驻精灵", "S1": "S1 暗夜拾光", "S2": "S2 狂欢怪谈",
    "S3": "S3 铅字幻梦", "S4": "S4月涌狂想", "S5": "S5 圣龙宝藏",
}


def decode_packed(packed, object_tag=1, array_tag=2):
    """解码 dragon-tuples-1：{codec, 字段名表, 数据}。"""
    codec = packed[1]
    if codec != "dragon-tuples-1":
        raise ValueError(f"不支持的赛季编码: {codec!r}")
    fields = {k: v for k, v in packed[2].items() if isinstance(k, int)}

    def dec(value):
        if not isinstance(value, dict):
            return value
        tag = value.get(1)
        if tag == object_tag:
            out = {}
            for _, entry in sorted(value[2].items()):
                if not isinstance(entry, dict):
                    continue
                out[fields[entry[1]]] = dec(entry[2])
            return out
        if tag == array_tag:
            return [dec(child) for _, child in sorted(value[2].items())]
        # 空表 / 非标记表按数组处理
        return [dec(child) for _, child in sorted(value.items(), key=lambda kv: kv[0])]

    return dec(packed[3])


def load_s5():
    config = parse_lua((Path(S5_DIR) / "配置.lua").read_text(encoding="utf-8"))
    season = config["seasons"][1] if isinstance(config["seasons"], dict) else config["seasons"][0]
    modules = season["modules"]
    object_tag = season.get("object_tag", 1)
    array_tag = season.get("array_tag", 2)

    def shard(key):
        path = os.path.join(S5_DIR, "数据", modules[key] + ".lua")
        return decode_packed(parse_lua(Path(path).read_text(encoding="utf-8")), object_tag, array_tag)

    return config, shard("Roster"), shard("Aux"), shard("Arts"), shard("Gifts")


def build_chains(aux):
    chains = {}
    aliases = aux.get("LegacyEvolutionAliases") or {}
    for evo_id, rows in (aux.get("Evolutions") or {}).items():
        rows = array(rows) if isinstance(rows, dict) else rows
        if not rows:
            continue
        chain = rows[0].get("chain") or []
        chain = array(chain) if isinstance(chain, dict) else chain
        if chain:
            chains[evo_id] = chain
    for old, new in aliases.items():
        if new in chains:
            chains[old] = chains[new]
    return chains


def family_name(record, chains):
    chain = chains.get(record.get("evolution_id"))
    if chain:
        return str(chain[0].get("name")) + "家族"
    return str(record.get("name")) + "家族"


def classify_direct(record):
    """按获取方式判定；无获取信息返回 None，交给同进化链继承。"""
    num = str(record.get("number"))
    if num in ("245", "254"):
        return "典藏精灵"
    text = []
    for egg in array((record.get("ecology") or {}).get("eggs") or []):
        text.append(str(egg.get("description", "")))
        text.extend(str(s) for s in array(egg.get("sources") or []))
    blob = " ".join(text)
    if "赛季作业" in blob:
        return "传说精灵"
    if "通行证" in blob or "闪耀契约" in blob:
        return "通行证精灵"
    if "代币商店" in blob or "挑战课题" in blob:
        return "赛季奇遇"
    if "活动" in blob:
        return "活动限定"
    return None


def classify_roster(roster):
    direct = {pid: classify_direct(pet) for pid, pet in roster.items()}
    cats = {pid: cat for pid, cat in direct.items() if cat}
    for pid in roster:
        if pid in cats:
            continue
        pet = roster[pid]
        peers = [cats[q] for q, other in roster.items()
                 if q in cats and other.get("evolution_id") == pet.get("evolution_id")]
        if peers:
            cats[pid] = peers[0]
        elif pet.get("is_lord_evolution"):
            cats[pid] = "典藏精灵"
        else:
            cats[pid] = "赛季奇遇"
    return cats


def parse_range(text):
    m = re.match(r"([\d.]+)\s*[~-]\s*([\d.]+)", str(text or ""))
    if not m:
        return None, None
    return float(m.group(1)), float(m.group(2))


def num(value):
    if value is None or value == "":
        return None
    if isinstance(value, float) and value.is_integer():
        return int(value)
    return value


def gender_text(record):
    g = record.get("gender_ratio")
    if not isinstance(g, dict):
        return None
    return f"{g.get('female')}:{g.get('male')}"


def make_row(record, family, season, category):
    types = [str(t).replace("系", "") for t in array(record.get("types") or [])]
    eggs = [EGG_GROUPS.get(g, "") for g in array(record.get("egg_group") or [])]
    hmin, hmax = parse_range(record.get("height"))
    wmin, wmax = parse_range(record.get("weight"))
    egg_size = record.get("egg_size") or {}
    starlight = record.get("starlight")
    gold = starlight * 75 if isinstance(starlight, (int, float)) else None
    return [
        int(record["number"]),
        record.get("title") or record.get("name"),
        family,
        "/".join(types),
        num(starlight),
        num(gold),
        "/".join(eggs),
        season,
        category,
        eggs[0] if eggs else "",
        eggs[1] if len(eggs) > 1 else "",
        types[0] if types else "",
        types[1] if len(types) > 1 else "",
        gender_text(record),
        num(hmax), num(hmin),
        num(wmax), num(wmin),
        num(egg_size.get("min")) if egg_size.get("min") is not None else "-",
        num(egg_size.get("max")) if egg_size.get("max") is not None else "-",
    ]


PETS = Path(ROOT) / "data/wiki_modules/Pets"
SEASON_PATH = Path(ROOT) / "data/seasons/S5Season.lua"


def read_catalog():
    catalog = parse_lua((PETS / "EditableCatalog.lua").read_text(encoding="utf-8"))
    for pid, pet in catalog.items():
        if pet.get("id") != pid or not pet.get("number"):
            raise ValueError(f"Wiki 图鉴编号或 ID 异常: {pid}")
    return catalog


def build_rows():
    config, legacy, aux, _, _ = load_s5()
    catalog = read_catalog()
    overview = parse_lua((PETS / "EditableOverview.lua").read_text(encoding="utf-8"))
    ids = {pid for pid, meta in overview.items() if meta.get("season") == "S5"}
    previous = parse_lua(SEASON_PATH.read_text(encoding="utf-8")) if SEASON_PATH.exists() else {}
    missing = (previous.keys() - ids) | (ids - catalog.keys())
    if not ids or missing:
        raise ValueError(f"S5 数据不完整，需核验: {sorted(missing)}")
    chains = build_chains(aux)
    roster = {}
    for pid in sorted(ids):
        pet = catalog[pid]
        # 现行图鉴优先，旧赛季与压缩包仅补足 Wiki 没有的字段。
        roster[pid] = {**legacy.get(pid, {}), **previous.get(pid, {}), **pet}
        starlight = roster[pid].get("starlight")
        if starlight is not None:
            roster[pid]["review_gold"] = starlight * 50
        if pet.get("stage") == 1 and pet.get("evolution_id"):
            chains[pet["evolution_id"]] = [pet]
    cats = classify_roster(roster)
    label = f"S5 {config['current']['name']}"
    rows = {pid: make_row(pet, family_name(pet, chains), label, cats[pid])
            for pid, pet in roster.items()}
    return rows, roster


def write_season(roster):
    header = [
        "-- S5 圣龙宝藏 赛季新增/改版精灵数据（对应图鉴 Excel 的 S5 行）",
        "-- 来源: 洛克王国世界WIKI 模块:Pets/EditableCatalog + EditableOverview，旧 S5 压缩包补充关联",
        "-- 范围: EditableOverview 标记为 S5 的形态",
        "-- 维护: Wiki 明确值优先，Wiki 缺项沿用既有记录",
        "-- 口径: review_gold = 星光值 ×50（数据仓口径）；Excel 基础洛克贝按 ×75 换算",
        "-- 版权: 数据来自洛克王国世界WIKI，遵循 CC BY-NC-SA 4.0",
        "",
        "return {",
    ]
    for pid, pet in sorted(roster.items(), key=lambda kv: (int(kv[1]["number"]), kv[0])):
        header.append(f"{pid}={lua_literal(pet)},")
    out = "\n".join(header + ["}", ""])
    data = parse_lua(out)
    if data.keys() != roster.keys() or any(
        pet["review_gold"] != pet["starlight"] * 50
        for pet in data.values() if pet.get("starlight") is not None
    ):
        raise ValueError("S5 序列化或 review_gold 口径校验失败")
    if not SEASON_PATH.exists() or SEASON_PATH.read_text(encoding="utf-8") != out:
        SEASON_PATH.write_text(out, encoding="utf-8")
    print(f"S5 形态 {len(roster)}，有星光值 {sum('starlight' in pet for pet in data.values())}")


def write_s4():
    """刷新原有 S4 收录，Wiki 缺项保留既有数据。"""
    path = Path(ROOT) / "data/seasons/S4Season.lua"
    original = path.read_text(encoding="utf-8")
    previous = parse_lua(original)
    catalog = read_catalog()
    if previous.keys() - catalog.keys():
        raise ValueError("S4 有历史记录未出现在现行图鉴，需先核验")
    header = [
        "-- S4 月涌狂想 赛季精灵数据（与 洛克王国世界图鉴Lite.xlsx 对齐）",
        "-- 来源: 洛克王国世界WIKI Module:Pets/EditableCatalog；保留既有 S4 收录范围",
        "-- 字段: Wiki 明确值优先，缺项沿用既有数据；review_gold 按星光值 ×50",
        "-- 版权: 数据来自洛克王国世界WIKI + 手工补全, 遵循 CC BY-NC-SA 4.0",
        "",
        "return {",
    ]
    for pid in sorted(previous, key=lambda pid: (int(catalog[pid]["number"]), pid)):
        pet = {**previous[pid], **catalog[pid]}
        if pet.get("starlight") is not None:
            pet["review_gold"] = pet["starlight"] * 50
        header.append(f"{pid}={lua_literal(pet)},")
    out = "\n".join(header + ["}", ""])
    if parse_lua(out).keys() != previous.keys():
        raise ValueError("S4 序列化后 ID 不一致")
    if original != out:
        path.write_text(out, encoding="utf-8")
    print(f"S4 形态 {len(previous)}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--season", action="store_true", help="生成 S5Season.lua")
    ap.add_argument("--s4", action="store_true", help="按当前 Catalog 重建 S4Season.lua（443-468）")
    ap.add_argument("--xlsx", action="store_true", help="按 Wiki 更新 Excel")
    ap.add_argument("--dry-run", action="store_true", help="只打印，不写文件")
    args = ap.parse_args()
    if args.s4 and not args.dry_run:
        write_s4()
    if args.s4 and not (args.season or args.xlsx):
        return
    do_season = args.season or not args.xlsx
    do_xlsx = args.xlsx or not args.season

    rows, roster = build_rows()
    if do_xlsx:
        overview = parse_lua((PETS / "EditableOverview.lua").read_text(encoding="utf-8"))
        sync_workbook(Path(XLSX), read_catalog(), overview, rows, EGG_GROUPS, args.dry_run)
    if do_season and not args.dry_run:
        write_season(roster)


if __name__ == "__main__":
    main()
