#!/usr/bin/env python3
"""
MicroFreak .mfprojz File Reader/Editor

Reads Arturia MicroFreak .mfprojz backup files (ZIP archives of .mbp presets),
lists presets by category, exports to CSV, and can reorder presets by category.

Usage:
    python3 mfprojz_tool.py list <input.mfprojz>
    python3 mfprojz_tool.py sort <input.mfprojz> <output.mfprojz>
    python3 mfprojz_tool.py export-csv <input.mfprojz> [output.csv]
"""

import argparse
import csv
import io
import os
import re
import sys
import zipfile


CATEGORIES = [
    "Bass", "Brass", "Keys", "Lead", "Organ", "Pad",
    "Percussion", "Sequence", "SFX", "Strings", "Template", "Vocoder",
]


def parse_mbp(data: bytes, filename: str) -> dict | None:
    """Parse a .mbp preset file and return its metadata.

    Returns None for empty presets, otherwise a dict with:
        name, category_index, category, slot, filename, raw_data
    """
    text = data.decode("utf-8")
    tokens = text.split()

    if len(tokens) < 15:
        return None

    # Header: 22 serialization::archive 10 0 4
    # Token 5: class version, 6: unknown, 7: name length
    name_len = int(tokens[7])

    # Collect name words until we've got enough characters
    name_words = []
    char_count = 0
    i = 8
    while char_count < name_len and i < len(tokens):
        word = tokens[i]
        name_words.append(word)
        char_count = sum(len(w) for w in name_words) + max(0, len(name_words) - 1)
        i += 1

    name = " ".join(name_words)
    category_index = int(tokens[i])

    # After category: 0 0 18 000000000000000000 <is_empty>
    # The is_empty flag is 4 tokens after category
    is_empty_idx = i + 5
    if is_empty_idx < len(tokens) and tokens[is_empty_idx] == "1":
        return None

    # Extract slot number from -A<N> suffix — this is the actual preset position
    # (the leading digits in the filename can be unreliable due to missing separators)
    slot_match = re.search(r"-A(\d+)\.mbp$", filename)
    slot = int(slot_match.group(1)) if slot_match else 0

    return {
        "name": name,
        "category_index": category_index,
        "category": CATEGORIES[category_index] if category_index < len(CATEGORIES) else f"Unknown({category_index})",
        "slot": slot,
        "filename": filename,
        "raw_data": data,
    }


def read_mfprojz(path: str) -> tuple[list[dict], str, str]:
    """Read all presets from a .mfprojz file.

    Returns (presets, bank_folder, subfolder) where presets is a list of
    parsed preset dicts sorted by position.
    """
    presets = []
    bank_folder = ""
    subfolder = ""

    with zipfile.ZipFile(path, "r") as zf:
        for entry in zf.namelist():
            if not entry.endswith(".mbp"):
                continue

            # Track folder structure
            parts = entry.split("/")
            if len(parts) >= 2 and not bank_folder:
                bank_folder = parts[0]
            if len(parts) >= 3 and not subfolder:
                subfolder = parts[1]

            data = zf.read(entry)
            basename = os.path.basename(entry)
            preset = parse_mbp(data, basename)
            if preset is not None:
                presets.append(preset)

    presets.sort(key=lambda p: p["slot"])
    return presets, bank_folder, subfolder


def cmd_list(args):
    """List presets grouped by category."""
    presets, _, _ = read_mfprojz(args.input)

    # Group by category
    by_category = {}
    for p in presets:
        by_category.setdefault(p["category"], []).append(p)

    total = 0
    for cat in CATEGORIES:
        group = by_category.get(cat, [])
        if not group:
            continue
        print(f"\n{'─' * 60}")
        print(f"  {cat} ({len(group)} presets)")
        print(f"{'─' * 60}")
        for p in group:
            print(f"  {p['slot']:>3d}. {p['name']}")
        total += len(group)

    print(f"\n{'─' * 60}")
    print(f"  Total: {total} presets")
    print(f"{'─' * 60}")


def write_mfprojz(presets, output_path, bank_name="Sorted", sub_name="01-sorted-A"):
    """Write a sorted list of presets to a new .mfprojz file, padded to 512 slots."""
    with zipfile.ZipFile(output_path, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(f"{bank_name}/", "")
        zf.writestr(f"{bank_name}/{sub_name}/", "")

        pos = 1
        for p in presets:
            new_filename = f"{pos:02d}-sorted-A{pos}.mbp"
            zf.writestr(f"{bank_name}/{sub_name}/{new_filename}", p["raw_data"])
            pos += 1

        # Fill remaining slots with empty presets
        while pos <= 512:
            new_filename = f"{pos:02d}-sorted-A{pos}.mbp"
            empty_data = f"22 serialization::archive 10 0 4 2 94 14 test_empty-A{pos} 1 0 0 18 000000000000000000 1 0 1 0"
            zf.writestr(f"{bank_name}/{sub_name}/{new_filename}", empty_data.encode("utf-8"))
            pos += 1

    print(f"Wrote {len(presets)} presets to {output_path}")
    print(f"({512 - len(presets)} empty slots padded to fill 512)")

    # Print category summary
    print(f"\nCategory order:")
    cat_counts = {}
    for p in presets:
        cat_counts[p["category"]] = cat_counts.get(p["category"], 0) + 1
    slot = 1
    for cat in CATEGORIES:
        count = cat_counts.get(cat, 0)
        if count:
            print(f"  {slot:>3d}-{slot + count - 1:<3d}  {cat} ({count})")
            slot += count


def cmd_sort(args):
    """Create a new .mfprojz with presets sorted by category."""
    presets, bank_folder, subfolder = read_mfprojz(args.input)
    sorted_presets = sorted(presets, key=lambda p: (p["category_index"], p["name"].lower()))
    bank_name = bank_folder or "Sorted"
    sub_name = subfolder or "01-sorted-A"
    write_mfprojz(sorted_presets, args.output, bank_name, sub_name)


def cmd_merge(args):
    """Merge multiple .mfprojz files, deduplicate by name, sort by category."""
    all_presets = {}
    for path in args.inputs:
        presets, _, _ = read_mfprojz(path)
        for p in presets:
            if p["name"] not in all_presets:
                all_presets[p["name"]] = p
            # If duplicate name exists, keep the first one encountered

    merged = sorted(all_presets.values(), key=lambda p: (p["category_index"], p["name"].lower()))

    if len(merged) <= 512:
        write_mfprojz(merged, args.output, "Merged", "01-merged-A")
    else:
        # Split across multiple files, each up to 512 presets
        base, ext = os.path.splitext(args.output)
        num_banks = (len(merged) + 511) // 512
        print(f"{len(merged)} presets — splitting across {num_banks} banks:\n")
        for bank_num in range(num_banks):
            start = bank_num * 512
            end = min(start + 512, len(merged))
            chunk = merged[start:end]
            bank_path = f"{base}_{bank_num + 1}{ext}"
            bank_name = f"Merged{bank_num + 1}"
            sub_name = f"01-merged{bank_num + 1}-A"
            write_mfprojz(chunk, bank_path, bank_name, sub_name)
            print()


def cmd_export_csv(args):
    """Export preset list to CSV."""
    presets, _, _ = read_mfprojz(args.input)

    output = args.output or args.input.replace(".mfprojz", ".csv")

    with open(output, "w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["Slot", "Name", "Category", "Category Index"])
        for p in presets:
            writer.writerow([p["slot"], p["name"], p["category"], p["category_index"]])

    print(f"Exported {len(presets)} presets to {output}")


def main():
    parser = argparse.ArgumentParser(
        description="MicroFreak .mfprojz preset file reader/editor",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    # list
    p_list = subparsers.add_parser("list", help="List presets grouped by category")
    p_list.add_argument("input", help="Input .mfprojz file")
    p_list.set_defaults(func=cmd_list)

    # sort
    p_sort = subparsers.add_parser("sort", help="Create a new .mfprojz sorted by category")
    p_sort.add_argument("input", help="Input .mfprojz file")
    p_sort.add_argument("output", help="Output .mfprojz file")
    p_sort.set_defaults(func=cmd_sort)

    # merge
    p_merge = subparsers.add_parser("merge", help="Merge multiple .mfprojz files, dedupe, sort by category")
    p_merge.add_argument("inputs", nargs="+", help="Input .mfprojz files")
    p_merge.add_argument("-o", "--output", required=True, help="Output .mfprojz file")
    p_merge.set_defaults(func=cmd_merge)

    # export-csv
    p_csv = subparsers.add_parser("export-csv", help="Export preset list to CSV")
    p_csv.add_argument("input", help="Input .mfprojz file")
    p_csv.add_argument("output", nargs="?", help="Output CSV file (default: <input>.csv)")
    p_csv.set_defaults(func=cmd_export_csv)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
