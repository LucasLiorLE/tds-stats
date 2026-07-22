#!/usr/bin/env python3

from __future__ import annotations

import argparse
import json
import re
import time
from pathlib import Path
from typing import Any

import requests

WIKI_API = "https://tds.fandom.com/api.php"
USER_AGENT = "TDSStatsFetcher/1.0 (contact@example.com)"
REQUEST_DELAY = 0.5

SECTION_HEADING_RE = re.compile(r"^==\s*(.*?)\s*==\s*$", re.MULTILINE)
STATISTICS_BLOCK_RE = re.compile(r"\{\{neow\|<nowiki>\s*(.*?)\s*</nowiki>\}\}", re.DOTALL)
STATISTICS_TABS_RE = re.compile(r"(?ms)^\|-\|([^=\n]+?)\s*=\s*\n(.*?)(?=^\|-\|[^=\n]+?\s*=\s*$|\Z)")
NUMBER_RE = re.compile(r"-?\d+(?:,\d{3})*(?:\.\d+)?")
LEVEL_RE = re.compile(r"Level\s*(\d+(?:\.\d+)?)\+")
PLACEHOLDER_RE = re.compile(r"^\$[A-Za-z0-9_]+\$$")

GENERIC_MAIN_TITLES = ("neutral stats", "top path stats", "bottom path stats", "pvp stats", "regular stats")
ENTRY_KEY_ORDER = ("name", "cost", "damage", "firerate", "range", "total_price")


# ---------------------------------------------------------------------------
# Fetching
# ---------------------------------------------------------------------------


def fetch_page(title: str) -> str | None:
    params = {
        "action": "query",
        "prop": "revisions",
        "titles": title,
        "rvprop": "content",
        "format": "json",
        "formatversion": "2",
    }
    response = requests.get(WIKI_API, headers={"User-Agent": USER_AGENT}, params=params)

    if response.status_code != 200:
        print(f"HTTP {response.status_code} for {title}")
        return None

    pages = response.json().get("query", {}).get("pages", [])
    if not pages or "revisions" not in pages[0]:
        print(f"page not found: {title}")
        return None

    return pages[0]["revisions"][0]["content"]


def fetch_all(scan_path: Path, raw_path: Path, delay: float = REQUEST_DELAY) -> None:
    tower_names = [line.strip() for line in scan_path.read_text(encoding="utf-8").splitlines() if line.strip()]

    with raw_path.open("w", encoding="utf-8") as out:
        for name in tower_names:
            content = fetch_page(name)
            if content is not None:
                out.write(f"=== {name} ===\n{content}\n\n")
                print(f"fetched {name}")
            time.sleep(delay)


# ---------------------------------------------------------------------------
# Small text/wikitext helpers
# ---------------------------------------------------------------------------


def is_placeholder_value(value: str | None) -> bool:
    # e.g. "$RU$" or "$TDPS$" - a formula the wiki fills in client-side that
    # we have no way to compute, so it gets dropped instead of kept literally.
    if not value:
        return False
    return bool(PLACEHOLDER_RE.match(value.strip()))


def extract_balanced_template(text: str, marker: str) -> str:
    start = text.find(marker)
    if start == -1:
        return ""

    depth = 0
    index = start
    while index < len(text):
        if text.startswith("{{", index):
            depth += 1
            index += 2
            continue
        if text.startswith("}}", index):
            depth -= 1
            index += 2
            if depth == 0:
                return text[start:index]
            continue
        index += 1

    return text[start:]


def extract_all_balanced_templates(text: str, marker: str) -> list[str]:
    blocks: list[str] = []
    position = 0
    while True:
        start = text.find(marker, position)
        if start == -1:
            break
        block = extract_balanced_template(text[start:], marker)
        if not block:
            break
        blocks.append(block)
        position = start + len(block)
    return blocks


def split_top_level(text: str, separator: str = "|") -> list[str]:
    # splits on separator but skips anything nested inside {{ }} or [[ ]]
    parts: list[str] = []
    current: list[str] = []
    depth = 0
    index = 0

    while index < len(text):
        if text.startswith("{{", index) or text.startswith("[[", index):
            depth += 1
            current.append(text[index : index + 2])
            index += 2
            continue
        if text.startswith("}}", index) or text.startswith("]]", index):
            depth = max(0, depth - 1)
            current.append(text[index : index + 2])
            index += 2
            continue
        if text[index] == separator and depth == 0:
            parts.append("".join(current))
            current = []
            index += 1
            continue
        current.append(text[index])
        index += 1

    parts.append("".join(current))
    return parts


def parse_template_fields(block: str) -> dict[str, str]:
    inner = block.strip()
    if inner.startswith("{{") and inner.endswith("}}"):
        inner = inner[2:-2]

    fields: dict[str, str] = {}
    for part in split_top_level(inner)[1:]:
        if "=" not in part:
            continue
        key, value = part.split("=", 1)
        fields[key.strip()] = value.strip()
    return fields


def snake_case(text: str) -> str:
    cleaned = re.sub(r"[^0-9A-Za-z]+", "_", text.strip().lower())
    return cleaned.strip("_")


def parse_number(text: str) -> int | float | None:
    if not text:
        return None
    stripped = text.strip()
    if stripped in {"N/A", "None", ""}:
        return None
    match = NUMBER_RE.search(stripped)
    if not match:
        return None
    value_text = match.group(0).replace(",", "")
    return float(value_text) if "." in value_text else int(value_text)


def parse_template_value(text: str) -> int | float | None:
    return parse_number(text)


def parse_number_list(text: str | None) -> list[int | float]:
    if not text:
        return []
    values: list[int | float] = []
    for part in text.split(";"):
        number = parse_number(part)
        if number is not None:
            values.append(number)
    return values


def cleanup_wiki_text(text: str) -> str:
    cleaned = text.strip()
    cleaned = cleaned.replace("<br/>", ", ").replace("<br />", ", ").replace("<br>", ", ")
    cleaned = cleaned.replace("'''", "").replace("''", "")
    cleaned = re.sub(r"<ref[^>]*>.*?</ref>", "", cleaned, flags=re.DOTALL)
    cleaned = re.sub(r"<ref[^/]*/>", "", cleaned)
    cleaned = re.sub(r"!\[[^\]]*\]\([^)]+\)", "", cleaned)
    cleaned = re.sub(r"\[!\[[^\]]*\]\([^)]+\)\]\([^)]+\)", "", cleaned)
    cleaned = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", cleaned)
    cleaned = re.sub(r"\[\[File:[^\]]+\]\]", "", cleaned)
    cleaned = re.sub(r"\[\[(?:[^\]|]+\|)?([^\]]+)\]\]", r"\1", cleaned)
    cleaned = re.sub(r"\{\{[^{}]+\|([^{}]+)\}\}", r"\1", cleaned)
    cleaned = re.sub(r"\{\{[^{}]+\}\}", "", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned)
    return cleaned.strip()


def normalize_text(text: str | None) -> str:
    if not text:
        return ""
    return cleanup_wiki_text(text)


def parse_unlock_cost(text: str | None) -> dict[str, int] | None:
    if not text:
        return None
    cleaned = text.strip()
    if cleaned in {"N/A", "None", "{{Color|00FF00|Free}}"}:
        return None

    currency = None
    if "Coins" in cleaned:
        currency = "coins"
    elif "Gems" in cleaned:
        currency = "gems"
    elif "Robux" in cleaned:
        currency = "robux"
    elif "Money" in cleaned:
        currency = "coins"

    value = parse_number(cleaned)
    if currency is None or value is None:
        return None
    return {currency: int(value)}


def parse_detection_requirement(text: str | None) -> int | None:
    if not text:
        return None
    match = LEVEL_RE.search(text)
    if match is None:
        return None
    level_value = float(match.group(1))
    return int(level_value) if level_value.is_integer() else None


def parse_detection_list(fields: dict[str, str]) -> list[tuple[str, int]]:
    detection_fields = [
        ("hidden_detection", "hidden"),
        ("lead_detection", "lead"),
        ("flying_detection", "flying"),
    ]
    detections: list[tuple[str, int]] = []
    for field_name, detection_name in detection_fields:
        requirement = parse_detection_requirement(fields.get(field_name))
        if requirement is not None:
            detections.append((detection_name, requirement))
    return detections


def parse_immunities(text: str | None) -> list[str]:
    if not text:
        return []
    cleaned = cleanup_wiki_text(text.replace("<br/>", ", ").replace("<br />", ", ").replace("<br>", ", "))
    if cleaned in {"None", "N/A"}:
        return []

    if "," in cleaned:
        parts = [part.strip() for part in cleaned.split(",")]
    elif " and " in cleaned:
        parts = [part.strip() for part in cleaned.split(" and ")]
    else:
        parts = [cleaned]

    return [part for part in parts if part and part not in {"None", "N/A"}]


def parse_stat_line(line: str) -> tuple[str, int | float | str | None] | None:
    cleaned = cleanup_wiki_text(line).lstrip("•").strip()
    if not cleaned:
        return None

    match = re.match(r"^(?P<before>.+?)\s*>\s*(?P<after>.+?)\s+(?P<label>[A-Za-z][A-Za-z ]+?)$", cleaned)
    if match:
        key = snake_case(match.group("label"))
        after_value = parse_number(match.group("after"))
        before_value = parse_number(match.group("before"))
        if after_value is not None:
            return key, after_value
        if before_value is not None:
            return key, before_value
        return key, match.group("after").strip()

    match = re.match(r"^(?P<sign>[+-])?(?P<value>-?\d+(?:\.\d+)?)\s+(?P<label>[A-Za-z][A-Za-z ]+?)$", cleaned)
    if match:
        key = snake_case(match.group("label"))
        value = parse_number(match.group("value"))
        if value is None:
            return None
        if match.group("sign") == "-":
            value = -value
        return key, value

    match = re.match(r"^(?P<value>\d+(?:\.\d+)?)\s+(?P<label>[A-Za-z][A-Za-z ]+?)$", cleaned)
    if match:
        key = snake_case(match.group("label"))
        value = parse_number(match.group("value"))
        if value is not None:
            return key, value

    return None


def parse_abilities(section_text: str | None) -> list[dict[str, Any]] | None:
    if not section_text:
        return None

    blocks = extract_all_balanced_templates(section_text, "{{Ability")
    if not blocks:
        return None

    parsed = [parse_template_fields(block) for block in blocks]

    def build_ability(fields: dict[str, str]) -> dict[str, Any]:
        ability: dict[str, Any] = {
            "name": normalize_text(fields.get("Ability Title")),
            "level_unlock": normalize_text(fields.get("Level Unlock")),
            "cooldown": normalize_text(fields.get("Cooldown Time")),
            "initial_cooldown": normalize_text(fields.get("Initial Cooldown Time")),
            "description": normalize_text(fields.get("Information")),
        }
        cost = parse_template_value(fields.get("Cost", ""))
        if cost is not None:
            ability["cost"] = cost
        return {key: value for key, value in ability.items() if value not in (None, "")}

    # abilities wrapped in {{PVPTabber|...|...}} come as [regular..., pvp...]
    if "{{PVPTabber" in section_text and len(parsed) % 2 == 0 and len(parsed) >= 2:
        half = len(parsed) // 2
        abilities = []
        for regular_fields, pvp_fields in zip(parsed[:half], parsed[half:]):
            ability = build_ability(regular_fields)
            pvp_ability = build_ability(pvp_fields)
            if pvp_ability and pvp_ability != ability:
                ability["pvp"] = pvp_ability
            abilities.append(ability)
        return abilities

    return [build_ability(fields) for fields in parsed]


def parse_information_block(text: str | None) -> dict[str, Any]:
    if not text:
        return {}

    unit_blocks = extract_all_balanced_templates(text, "{{CollapsibleUpgrade")
    text_without_units = text
    for block in unit_blocks:
        text_without_units = text_without_units.replace(block, "")

    summary = normalize_text(text_without_units)
    details: dict[str, Any] = {"summary": summary} if summary else {}
    effects: dict[str, Any] = {}
    units: dict[str, dict[str, Any]] = {}

    for block in unit_blocks:
        title_match = re.search(r"Title\s*=\s*(.*?)\|Description\s*=\s*(.*)", block, re.DOTALL)
        if not title_match:
            continue

        title = normalize_text(title_match.group(1))
        key = snake_case(title.replace("Upgraded ", "")) or snake_case(title)
        unit_stats: dict[str, Any] = {}

        for raw_line in title_match.group(2).splitlines():
            parsed = parse_stat_line(raw_line)
            if parsed is None:
                continue
            stat_name, stat_value = parsed
            unit_stats[stat_name] = stat_value
            effects[stat_name] = stat_value

        if unit_stats:
            units[key] = {"title": title, "stats": unit_stats}

    for raw_line in text_without_units.splitlines():
        parsed = parse_stat_line(raw_line)
        if parsed is None:
            continue
        stat_name, stat_value = parsed
        effects[stat_name] = stat_value

    if effects:
        details["effects"] = effects
    if units:
        details["units"] = units

    return details


def parse_description(section_text: str) -> str:
    paragraph = section_text.strip().split("\n\n", 1)[0]
    return normalize_text(paragraph)


def load_tower_names(scan_path: Path) -> list[str]:
    if not scan_path.exists():
        return []
    return [line.strip() for line in scan_path.read_text(encoding="utf-8").splitlines() if line.strip()]


def split_towers(text: str, tower_names: list[str]) -> list[dict[str, str]]:
    towers: list[dict[str, str]] = []
    positions: list[tuple[str, int, int]] = []

    for name in tower_names:
        marker = f"==={name}==="
        start = text.find(marker)
        if start == -1:
            marker = f"=== {name} ==="
            start = text.find(marker)
        if start == -1:
            continue
        positions.append((name, start, start + len(marker)))

    for index, (title, _, content_start) in enumerate(positions):
        content_end = positions[index + 1][1] if index + 1 < len(positions) else len(text)
        towers.append({"title": title, "content": text[content_start:content_end].strip()})

    return towers


def split_sections(text: str) -> dict[str, str]:
    matches = list(SECTION_HEADING_RE.finditer(text))
    sections: dict[str, str] = {}
    for index, match in enumerate(matches):
        name = match.group(1).strip()
        start = match.end()
        end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
        sections[name] = text[start:end].strip()
    return sections


def parse_infobox(page_text: str) -> dict[str, str]:
    block = extract_balanced_template(page_text, "{{TowerInfobox")
    if not block:
        return {}

    fields: dict[str, str] = {}
    for raw_line in block.splitlines()[1:-1]:
        line = raw_line.strip()
        if not line.startswith("|") or "=" not in line:
            continue
        key, value = line[1:].split("=", 1)
        fields[key.strip()] = value.strip()
    return fields


def parse_var_block(var_block: str) -> dict[str, str]:
    variables: dict[str, str] = {}
    for raw_line in var_block.splitlines():
        line = raw_line.strip()
        if not line.startswith("$") or "=" not in line:
            continue
        name_part, value = line.split("=", 1)
        variables[name_part.strip().strip("$")] = value.strip()
    return variables


def parse_wikitable_block(table_text: str) -> dict[str, Any]:
    headers: list[str] = []
    rows: list[list[str]] = []
    current_row: list[str] = []
    title = ""

    for raw_line in table_text.splitlines():
        line = raw_line.strip()

        if line.startswith("! colspan") and "|" in line:
            title = normalize_text(line.split("|", 1)[1])
            continue

        if line.startswith("!") and "!!" in line:
            headers = [cell.strip() for cell in line[1:].strip().split("!!")]
            continue

        if line.startswith("|-"):
            if current_row:
                rows.append(current_row)
                current_row = []
            continue

        if line.startswith("|}"):
            # closing marker - flush first, or the last row gets clobbered
            # by the generic "starts with |" branch below and silently lost
            if current_row:
                rows.append(current_row)
                current_row = []
            continue

        if line.startswith("|"):
            current_row = [cell.strip() for cell in line[1:].split("||")]

    if current_row:
        rows.append(current_row)

    filtered_rows = [row for row in rows if not (len(row) == 1 and row[0].strip() in {"}", "}}"})]

    parsed_rows: list[dict[str, str]] | list[list[str]]
    if headers and filtered_rows and all(len(row) == len(headers) for row in filtered_rows):
        parsed_rows = [dict(zip(headers, row)) for row in filtered_rows]
    else:
        parsed_rows = filtered_rows

    return {"title": title, "headers": headers, "rows": parsed_rows}


def parse_wikitable_tables(tab_text: str) -> list[dict[str, Any]]:
    tables: list[dict[str, Any]] = []
    current_lines: list[str] = []
    in_table = False

    for raw_line in tab_text.splitlines():
        line = raw_line.rstrip()
        if line.strip().startswith("{|"):
            in_table = True
            current_lines = [line]
            continue
        if not in_table:
            continue

        current_lines.append(line)
        if line.strip() == "|}":
            tables.append(parse_wikitable_block("\n".join(current_lines)))
            current_lines = []
            in_table = False

    return tables


def parse_statistics(section_text: str) -> dict[str, Any]:
    result: dict[str, Any] = {}
    match = STATISTICS_BLOCK_RE.search(section_text)
    if not match:
        return result

    stats_block = match.group(1)
    var_match = re.search(r"<var>\s*(.*?)\s*</var>", stats_block, re.DOTALL)
    if var_match:
        result["variables"] = parse_var_block(var_match.group(1))

    tabs: dict[str, Any] = {}
    for tab_match in STATISTICS_TABS_RE.finditer(stats_block):
        tabs[tab_match.group(1).strip()] = {"tables": parse_wikitable_tables(tab_match.group(2).strip())}
    if tabs:
        result["tabs"] = tabs

    return result


def is_main_stat_table(title: str, tower_name: str) -> bool:
    lowered = title.lower().strip()
    if not lowered:
        return True
    tower_lowered = tower_name.replace("_", " ").strip().lower()
    return lowered == f"{tower_lowered} stats" or lowered in GENERIC_MAIN_TITLES


def is_unit_stat_table(title: str, tower_name: str) -> bool:
    lowered = title.lower().strip()
    if not lowered or "stats" not in lowered:
        return False
    # anything titled "<X> Stats" that isn't the tower's own table is a
    # spawned unit (Lackey, Rifleman, Grenadier, etc.) - no keyword list needed
    return not is_main_stat_table(title, tower_name)


def normalize_row_values(row: dict[str, Any]) -> dict[str, Any]:
    normalized: dict[str, Any] = {}
    for key, value in row.items():
        normalized_key = snake_case(key)
        if isinstance(value, str):
            if normalized_key == "level":
                # ranges like "0-2" or "3-5" are meaningful, keep as text
                normalized[normalized_key] = normalize_text(value)
                continue
            if is_placeholder_value(value.strip()):
                continue

            parsed_number = parse_template_value(value)
            if parsed_number is not None:
                normalized[normalized_key] = parsed_number
                continue

            cleaned = normalize_text(value)
            if not cleaned or is_placeholder_value(cleaned):
                continue
            normalized[normalized_key] = cleaned
        else:
            normalized[normalized_key] = value
    return normalized


def reorder_entry(entry: dict[str, Any]) -> dict[str, Any]:
    ordered: dict[str, Any] = {}
    for key in ENTRY_KEY_ORDER:
        if key in entry:
            ordered[key] = entry[key]
    for key, value in entry.items():
        if key not in ordered:
            ordered[key] = value
    return ordered


def build_level_entry(
    level: int,
    row: dict[str, Any],
    costs: list[int | float],
    names: list[str],
    detections: list[tuple[str, int]],
    immunities: list[str],
) -> dict[str, Any]:
    entry: dict[str, Any] = {}

    for key, value in row.items():
        normalized_key = snake_case(key)
        if normalized_key == "level":
            continue

        parsed_value = value
        if isinstance(value, str):
            if normalized_key == "information":
                information = parse_information_block(value)
                if information:
                    entry["information"] = information
                    if "units" in information:
                        entry["units"] = information["units"]
                continue

            if is_placeholder_value(value.strip()):
                continue

            parsed_number = parse_template_value(value)
            if parsed_number is not None:
                parsed_value = parsed_number
            else:
                cleaned = normalize_text(value)
                if cleaned in {"", "N/A", "None"} or is_placeholder_value(cleaned):
                    continue
                parsed_value = cleaned

        entry[normalized_key] = parsed_value

    if level == 0:
        entry["name"] = "Placement"
    elif level - 1 < len(names) and names[level - 1]:
        entry["name"] = normalize_text(names[level - 1])
    else:
        entry["name"] = f"Level {level}"

    if level < len(costs):
        entry["cost"] = costs[level]
    if costs and level < len(costs):
        entry["total_price"] = sum(costs[: level + 1])

    entry["detections"] = [name for name, minimum_level in detections if level >= minimum_level]
    entry["immunities"] = immunities

    if entry.get("damage") is None and "splash_damage" in entry:
        entry["damage"] = entry["splash_damage"]

    raw_dps = None
    if isinstance(entry.get("damage"), (int, float)) and isinstance(entry.get("firerate"), (int, float)):
        raw_dps = entry["damage"] / entry["firerate"]
        entry["dps"] = round(raw_dps, 4)

    if isinstance(entry.get("total_price"), (int, float)) and raw_dps:
        entry["cost_efficiency"] = round(entry["total_price"] / raw_dps, 4)

    # keep the schema consistent even for towers without direct combat stats
    for required_key in ("range", "firerate", "damage"):
        entry.setdefault(required_key, None)

    return reorder_entry(entry)


def build_mode_entries(
    mode_tables: list[dict[str, Any]],
    costs: list[int | float],
    names: list[str],
    detections: list[tuple[str, int]],
    immunities: list[str],
    tower_name: str,
) -> dict[str, dict[str, Any]]:
    entries: dict[str, dict[str, Any]] = {}
    for table in mode_tables:
        title = normalize_text(table.get("title", ""))
        if not is_main_stat_table(title, tower_name):
            continue

        for row in table.get("rows", []):
            if not isinstance(row, dict):
                continue
            level_value = parse_template_value(row.get("Level", ""))
            if level_value is None:
                continue
            level = int(level_value)
            entries[str(level)] = build_level_entry(level, row, costs, names, detections, immunities)

    return entries


def collect_unit_tables(tables: list[dict[str, Any]], tower_name: str) -> dict[str, dict[str, Any]]:
    result: dict[str, dict[str, Any]] = {}
    for table in tables:
        title = normalize_text(table.get("title", ""))
        if not is_unit_stat_table(title, tower_name):
            continue

        unit_name = title.removesuffix(" Stats").strip()
        key = snake_case(unit_name)
        rows = [normalize_row_values(row) for row in table.get("rows", []) if isinstance(row, dict)]
        if not rows:
            continue

        existing = result.setdefault(key, {"title": unit_name, "rows": []})
        existing["rows"].extend(rows)

    return result


def build_unit_entries(
    regular_tables: list[dict[str, Any]],
    pvp_tables: list[dict[str, Any]],
    tower_name: str,
) -> dict[str, Any]:
    # Regular and PVP tabs list the same level bands in the same order, so
    # we pair rows by position rather than dumping both tabs into one list.
    regular_units = collect_unit_tables(regular_tables, tower_name)
    pvp_units = collect_unit_tables(pvp_tables, tower_name)

    units: dict[str, Any] = {}
    for key in {**regular_units, **pvp_units}:
        regular_entry = regular_units.get(key)
        pvp_entry = pvp_units.get(key)
        title = (regular_entry or pvp_entry)["title"]
        regular_rows = regular_entry["rows"] if regular_entry else []
        pvp_rows = pvp_entry["rows"] if pvp_entry else []

        stats: list[dict[str, Any]] = []
        for index in range(max(len(regular_rows), len(pvp_rows))):
            row = dict(regular_rows[index]) if index < len(regular_rows) else {}
            if index < len(pvp_rows) and pvp_rows[index] != row:
                row["pvp"] = pvp_rows[index]
            stats.append(row)

        units[key] = {"title": title, "stats": stats}

    return units


def parse_bullet_list(text: str | None) -> list[dict[str, Any]]:
    if not text:
        return []

    root: list[dict[str, Any]] = []
    stack: list[tuple[int, list[dict[str, Any]]]] = [(0, root)]

    for raw_line in text.splitlines():
        line = raw_line.rstrip()
        stripped = line.lstrip("*")
        depth = len(line) - len(stripped)
        if depth == 0:
            continue

        content = cleanup_wiki_text(stripped.strip())
        if not content:
            continue

        node: dict[str, Any] = {"text": content, "children": []}
        while len(stack) > 1 and stack[-1][0] >= depth:
            stack.pop()
        stack[-1][1].append(node)
        stack.append((depth, node["children"]))

    def prune(nodes: list[dict[str, Any]]) -> list[dict[str, Any]]:
        for node in nodes:
            if node["children"]:
                node["children"] = prune(node["children"])
            else:
                del node["children"]
        return nodes

    return prune(root)


def parse_update_history(section_text: str | None) -> list[dict[str, Any]]:
    if not section_text:
        return []

    # Update History is wrapped in {{Scroll|text=...}}; unwrap it first
    block = extract_balanced_template(section_text, "{{Scroll")
    body = section_text
    if block:
        inner_match = re.search(r"\|\s*text\s*=\s*(.*)\}\}\s*$", block, re.DOTALL)
        if inner_match:
            body = inner_match.group(1)

    return parse_bullet_list(body)


def parse_misc_sections(sections: dict[str, str]) -> dict[str, Any]:
    misc: dict[str, Any] = {}

    strategy = parse_bullet_list(sections.get("Strategy"))
    if strategy:
        misc["strategy"] = strategy

    trivia = parse_bullet_list(sections.get("Trivia"))
    if trivia:
        misc["trivia"] = trivia

    history = parse_update_history(sections.get("Update History"))
    if history:
        misc["update_history"] = history

    return misc


def parse_page(page: dict[str, str]) -> tuple[str, dict[str, Any], dict[str, Any]]:
    content = page["content"]
    sections = split_sections(content)
    tower_name = page["title"]

    infobox = parse_infobox(content)
    statistics = parse_statistics(sections.get("Statistics", ""))
    variables = statistics.get("variables", {})
    tabs = statistics.get("tabs", {})

    description = parse_description(sections.get("Description", "")) if "Description" in sections else ""
    unlock_cost = parse_unlock_cost(infobox.get("unlockcost"))
    placement_cost = parse_template_value(infobox.get("basecost", ""))
    role = normalize_text(infobox.get("role")) if infobox.get("role") else None
    placement = normalize_text(infobox.get("placement")) if infobox.get("placement") else None
    footprint = parse_template_value(infobox.get("footprint", ""))
    damage_type = normalize_text(infobox.get("damagetype", "")) if infobox.get("damagetype") else None
    immunities = parse_immunities(infobox.get("immune"))
    detections = parse_detection_list(infobox)

    regular_costs = parse_number_list(variables.get("FNC-COST"))
    pvp_costs = parse_number_list(variables.get("FNC-PVP-COST"))
    regular_names = [normalize_text(name) for name in variables.get("FSE-UPGRADE", "").split(";") if name.strip()]
    pvp_names = [normalize_text(name) for name in variables.get("FSE-PVP-UPGRADE", "").split(";") if name.strip()]

    regular_tables = tabs.get("Regular", {}).get("tables", [])
    pvp_tables = tabs.get("PVP", {}).get("tables", [])

    regular_entries = build_mode_entries(regular_tables, regular_costs, regular_names, detections, immunities, tower_name)
    pvp_entries = build_mode_entries(pvp_tables, pvp_costs, pvp_names or regular_names, detections, immunities, tower_name)
    unit_entries = build_unit_entries(regular_tables, pvp_tables, tower_name)

    upgrades: dict[str, Any] = {}
    all_levels = sorted({int(level) for level in regular_entries} | {int(level) for level in pvp_entries})
    for level in all_levels:
        level_key = str(level)
        entry = dict(regular_entries.get(level_key, {}))

        if level == 0 and placement_cost is not None:
            entry["placement_cost"] = placement_cost
        if level_key in pvp_entries:
            entry["pvp"] = pvp_entries[level_key]

        upgrades[level_key] = entry

    tower_data: dict[str, Any] = {
        "info": {
            "description": description,
            "role": role,
            "placement": placement,
            "footprint": footprint,
        },
        "upgrades": upgrades,
    }

    if damage_type:
        tower_data["info"]["damage_type"] = damage_type
    if unit_entries:
        tower_data["units"] = unit_entries
    if unlock_cost:
        tower_data["info"]["cost"] = unlock_cost
    if placement_cost is not None:
        tower_data["info"]["placement_cost"] = placement_cost

    category = variables.get("FSE-CATEGORY")
    if category:
        tower_data["info"]["category"] = cleanup_wiki_text(category)

    abilities = parse_abilities(sections.get("Ability"))
    if abilities:
        tower_data["abilities"] = abilities

    misc_data = parse_misc_sections(sections)

    return page["title"], tower_data, misc_data


def build_output(input_text: str, scan_path: Path) -> tuple[dict[str, Any], dict[str, Any]]:
    tower_names = load_tower_names(scan_path)
    towers = split_towers(input_text, tower_names)

    stats_output: dict[str, Any] = {}
    misc_output: dict[str, Any] = {}
    for tower in towers:
        title, tower_data, misc_data = parse_page(tower)
        stats_output[title] = tower_data
        if misc_data:
            misc_output[title] = misc_data

    return stats_output, misc_output


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def main() -> None:
    parser = argparse.ArgumentParser(description="Fetch TDS wiki tower pages and turn them into JSON.")
    parser.add_argument("--scan", type=Path, default=Path("towers/scan.txt"), help="list of tower page titles")
    parser.add_argument("--raw", type=Path, default=Path("towers/stats.txt"), help="where the raw wiki dump goes")
    parser.add_argument("--stats-out", type=Path, default=Path("towers/stats.json"))
    parser.add_argument("--misc-out", type=Path, default=Path("towers/misc.json"))
    parser.add_argument("--skip-fetch", action="store_true", help="reuse an existing raw dump instead of hitting the wiki")
    parser.add_argument("--delay", type=float, default=REQUEST_DELAY, help="seconds between wiki requests")
    args = parser.parse_args()

    if not args.skip_fetch:
        args.raw.parent.mkdir(parents=True, exist_ok=True)
        fetch_all(args.scan, args.raw, args.delay)

    input_text = args.raw.read_text(encoding="utf-8")
    stats_data, misc_data = build_output(input_text, args.scan)

    args.stats_out.write_text(json.dumps(stats_data, indent=2, ensure_ascii=False), encoding="utf-8")
    args.misc_out.write_text(json.dumps(misc_data, indent=2, ensure_ascii=False), encoding="utf-8")

    print(f"wrote {len(stats_data)} towers to {args.stats_out}")
    print(f"wrote {len(misc_data)} misc entries to {args.misc_out}")


if __name__ == "__main__":
    main()