# MicroFreak Presets

Backup and organisation of Arturia MicroFreak preset banks.

## Contents

### Factory Presets

`factory/all_factory_merged.mfprojz` — 448 unique factory presets (merged from firmware 5.0 and 6.0 banks), sorted by category and deduplicated.

### Free Packs

`free_packs/` — all 20 free sound packs from Arturia's website, merged and sorted into two banks:

- `all_free_packs_sorted_1.mfprojz` — first 512 presets
- `all_free_packs_sorted_2.mfprojz` — remaining presets

Original unmodified packs are in `free_packs/originals/`.

## Tool

`mfprojz_tool.py` — Python script for reading, sorting, merging, and exporting MicroFreak `.mfprojz` backup files.

```
python3 mfprojz_tool.py list <input.mfprojz>
python3 mfprojz_tool.py sort <input.mfprojz> <output.mfprojz>
python3 mfprojz_tool.py merge <file1.mfprojz> [file2...] -o <output.mfprojz>
python3 mfprojz_tool.py export-csv <input.mfprojz> [output.csv]
```
