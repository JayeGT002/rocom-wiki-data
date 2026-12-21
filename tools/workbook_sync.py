"""Synchronize the Lite workbook without dropping historical rows."""
from collections import defaultdict
from copy import copy
from pathlib import Path
import re
from tempfile import TemporaryDirectory

from openpyxl import load_workbook
from openpyxl.styles import Alignment

KEY_SHEET = "_wiki_pet_ids"
KEY_HEADER = ("图鉴编号", "精灵名称", "Wiki ID")
SEASONS = {"S1": "S1 暗夜拾光", "S2": "S2 狂欢怪谈", "S3": "S3 铅字幻梦",
           "S4": "S4月涌狂想", "S5": "S5 圣龙宝藏"}
FORM_ALIASES = {"（储水时的样子）": "（储水期的样子）",
                "（两只海葵的样子）": "（双只海葵的样子）"}


LEGACY_BASE_FORMS = {"梦游（穿旧睡衣的样子）": "梦游", "梦悠悠（穿旧睡衣的样子）": "梦悠悠"}


def labels(pet):
    title = pet.get("title") or pet["name"]
    yield title
    if title in LEGACY_BASE_FORMS:
        yield LEGACY_BASE_FORMS[title]
    if pet.get("form") == "本来的样子" and title == pet["name"]:
        yield title + "（本来的样子）"
    for current, historical in FORM_ALIASES.items():
        if title.endswith(current):
            yield title[:-len(current)] + historical


def explicit_fields(pet, season, family, egg_groups):
    fields = {1: int(pet["number"]), 2: pet.get("title") or pet["name"]}
    if family:
        fields[3] = family + "家族"
    starlight = pet.get("starlight")
    if type(starlight) in (int, float):
        fields.update({5: starlight, 6: starlight * 75})
    types = pet.get("types")
    if isinstance(types, list) and 1 <= len(types) <= 2 and all(
        isinstance(t, str) and t.endswith("系") for t in types
    ):
        names = [t.removesuffix("系") for t in types]
        fields.update({4: "/".join(names), 12: names[0], 13: next(iter(names[1:]), None)})
    eggs = pet.get("egg_group")
    if isinstance(eggs, list) and 1 <= len(eggs) <= 2 and all(e in egg_groups for e in eggs):
        names = [egg_groups[e] for e in eggs]
        fields.update({7: "/".join(names), 10: names[0], 11: next(iter(names[1:]), None)})
    # Overview 正向标记是收录赛季；none 无法证明旧赛季记录有误。
    if season in SEASONS:
        fields[8] = SEASONS[season]
    ratio = pet.get("gender_ratio")
    if isinstance(ratio, dict) and all(type(ratio.get(k)) is int for k in ("female", "male")):
        fields[14] = f"{ratio['female']}:{ratio['male']}"
    for attr, unit, first in (("height", "M", 15), ("weight", "KG", 17)):
        match = re.fullmatch(r"(\d+(?:\.\d+)?)\s*[~-]\s*(\d+(?:\.\d+)?)" + unit,
                             str(pet.get(attr, "")), re.IGNORECASE)
        if match:
            low, high = map(float, match.groups())
            if low > high:
                raise ValueError(f"{pet['id']}: {attr} 区间倒置")
            fields.update({first: high, first + 1: low})
    egg_size = pet.get("egg_size")
    if isinstance(egg_size, dict) and egg_size.get("unit") == "g":
        for col, key in ((19, "min"), (20, "max")):
            if type(egg_size.get(key)) in (int, float):
                fields[col] = egg_size[key]
    return fields


def row_index(sheet):
    index = {}
    for number, title, *rest in sheet.iter_rows(min_row=2, values_only=True):
        if number is None and title is None:
            continue
        key = (number, title)
        if type(number) is not int or not isinstance(title, str) or key in index:
            raise ValueError(f"{sheet.title}: 行键无效或重复: {key!r}")
        index[key] = rest
    return index


def sync_workbook(path, catalog, overview, additions, egg_groups, dry_run=False):
    workbook = load_workbook(path)
    sheet = workbook["工作表1"]
    index = row_index(sheet)
    old_keys = {}
    if KEY_SHEET in workbook:
        metadata = workbook[KEY_SHEET]
        if tuple(cell.value for cell in metadata[1]) != KEY_HEADER:
            raise ValueError("Excel 隐藏 Wiki ID 表头不匹配")
        old_keys = {key: rest[0] for key, rest in row_index(metadata).items()}
        if old_keys.keys() - index.keys():
            raise ValueError("Excel 中既有行已被改名或删除，请核对隐藏 Wiki ID 映射")
        if any(not isinstance(pid, str) or not re.fullmatch(r"pet_\d+", pid) for pid in old_keys.values()):
            raise ValueError("Excel 隐藏 Wiki ID 无效")
        if len(set(old_keys.values())) != len(old_keys):
            raise ValueError("Excel 隐藏 Wiki ID 重复")

    candidates = defaultdict(set)
    roots = defaultdict(set)
    for pid, pet in catalog.items():
        for name in labels(pet):
            candidates[(int(pet["number"]), name)].add(pid)
        if pet.get("stage") == 1 and pet.get("name") and pet.get("evolution_id"):
            roots[pet["evolution_id"]].add(pet["name"])

    used = set(old_keys.values())
    unmapped_numbers = set()
    changes, new_keys = [], {}
    for row in range(2, sheet.max_row + 1):
        key = (sheet.cell(row, 1).value, sheet.cell(row, 2).value)
        if key not in index:
            continue
        pid = old_keys.get(key)
        if pid is None:
            matches = candidates[key]
            if len(matches) == 1:
                pid, = matches
                if pid in used:
                    raise ValueError(f"多行对应同一 Wiki ID: {key!r} → {pid}")
                used.add(pid)
            else:
                unmapped_numbers.add(key[0])
                print(f"保留未匹配历史行: {key!r}")
        if pid and pid in catalog:
            pet = catalog[pid]
            families = roots[pet.get("evolution_id")]
            family = next(iter(families)) if len(families) == 1 else None
            fields = explicit_fields(pet, overview.get(pid, {}).get("season"), family, egg_groups)
            for column, value in fields.items():
                cell = sheet.cell(row, column)
                if cell.data_type == "f":
                    if column != 6 or cell.value.replace("$", "").replace(" ", "").upper() != f"=E{row}*75":
                        raise ValueError(f"{cell.coordinate}: 既有公式需要确认再同步")
                    continue
                if cell.value != value:
                    changes.append((pid, key, column, cell.value, value))
                    cell.value = value
        if pid:
            new_key = (sheet.cell(row, 1).value, sheet.cell(row, 2).value)
            if new_key in new_keys:
                raise ValueError(f"同步后行键重复: {new_key!r}")
            new_keys[new_key] = pid

    appended = 0
    for pid, values in sorted(additions.items(), key=lambda entry: (entry[1][0], entry[0])):
        if pid in used:
            continue
        number, name = values[:2]
        if number in unmapped_numbers:
            raise ValueError(f"新增 {pid} 前需确认编号 {number} 的未匹配历史行")
        new_keys[(number, name)] = pid
        used.add(pid)
        # Append to avoid shifting references in any existing worksheet formulas.
        template = sheet.max_row
        sheet.append([None if value == "" else value for value in values])
        for col in range(1, len(values) + 1):
            style = sheet.cell(template, col)._style
            target = sheet.cell(sheet.max_row, col)
            if style:
                target._style = copy(style)
            else:
                target.alignment = Alignment(horizontal="center", vertical="center")
        appended += 1

    if len(row_index(sheet)) != len(index) + appended or len(new_keys) != len(used):
        raise ValueError("同步后的行数、行键或 ID 校验失败")
    for change in changes:
        print("更新单元格", repr(change))
    print(f"Excel 行 {len(index) + appended}，关联 Wiki ID {len(new_keys)}，"
          f"新增 {appended}，变更单元格 {len(changes)}")
    if dry_run or (not changes and not appended and old_keys == new_keys):
        return

    if KEY_SHEET in workbook:
        del workbook[KEY_SHEET]
    metadata = workbook.create_sheet(KEY_SHEET)
    metadata.sheet_state = "hidden"
    metadata.append(KEY_HEADER)
    for (number, name), pid in sorted(new_keys.items()):
        metadata.append((number, name, pid))
    # Validate the saved package before replacing the original file.
    with TemporaryDirectory(dir=path.parent) as directory:
        staged = Path(directory) / path.name
        workbook.save(staged)
        reopened = load_workbook(staged)
        if (row_index(reopened[sheet.title]) != row_index(sheet)
                or row_index(reopened[KEY_SHEET]) != row_index(metadata)):
            raise ValueError("保存后的 Excel 校验失败")
        staged.replace(path)
