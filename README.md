# New Super Mario Bros. U — Night Background Mod (Every Level!)

An SDCafiine mod and zero-dependency Python builder for **New Super Mario Bros. U (Wii U)** that replaces the background and environment lighting of **every single level** with a night theme.

> **No copyrighted game assets are included in this repository.**
> The repo ships all **107 plaintext `.envset` night lighting overrides** (ready to use immediately!) plus the Python generator script (`build_night_mod.py`) to clone any vanilla night `.szs` background from your own legally dumped copy of NSMBU into all 107 `dv_*.szs` background slots.

## Features

- Overrides all **107** vanilla NSMBU `distant_view` backgrounds (`bg_list.txt`, sourced from the [Miyamoto](https://github.com/aboood40091/Miyamoto) project).
- **4 verified vanilla night lighting presets**:
  - `starry_night` *(default)* — `e_Kumo_Yoru` / `m_Siro_Kougen` / `lm_Siro_Kougen`
  - `ghost_night` — `e_Obake` / `m_Obake_Soto` / `lm_Obake_Soto`
  - `painted_night` — `e_Kumo_Yoru` / `m_Shadow` / `lm_Shadow`
  - `dark_night` — `e_Kurayami_C` / `m_Tika` / `lm_Tika`
- **Zero-shift binary patching** for arbitrary background name lengths (4 to 15+ characters):
  - Updates `BAHS` (`.sharcfb`), `AAHS` (`.sharc`), and `FRES` (`.bfres`) internal archive names **in-place with null padding** when shorter/equal, and leaves internal offsets untouched when longer — preserving exact GX2 shader alignment and preventing black screens on Wii U hardware.
  - Repacks valid big-endian Wii U `SARC` archives (`0x65` hash multiplier, `0x2000` `.bfres` alignment) and `Yaz0`-compresses them.

## Quick Start (SDCafiine on Aroma)

### Option 1: Night Lighting Only (Ready Out of the Box)
Copy the included `NightBackgroundMod` folder to your Wii U SD card:

```text
sd:/wiiu/sdcafiine/<TITLE_ID>/NightBackgroundMod/content/Common/distant_view/*.envset
```

Common Title IDs for *New Super Mario Bros. U*:
- US (Digital / eShop): `0005000010101d00`
- US (Retail Disc): `0005000010101c00`
- EU (Retail Disc): `0005000010101e00`
- US (NSMBU + NSLU bundle): `000500001013ed00`

### Option 2: Full Night Skybox + Lighting (Every Single Level)
Supply any night `.szs` background from your own NSMBU dump (for example `dv_Siro_Kougen.szs`, `dv_Obake_Soto.szs`, or `dv_Shadow.szs`) and run:

```bash
python3 build_night_mod.py \
  --bg /path/to/dv_Siro_Kougen.szs \
  --preset starry_night \
  --out /path/to/WiiSD/wiiu/sdcafiine/0005000010101d00/NightBackgroundMod
```

Then eject your SD card, launch *New Super Mario Bros. U* on your Wii U with Aroma/SDCafiine enabled, and select **NightBackgroundMod**.

### Local build used for the SD card install (2026-12-29)

A full pack was built and verified locally with a moon-and-stars night
background template (`dv_KumoNi.szs`, from the locally installed
*Cloudy Super Mario Bros. U 2* Cemu pack — used only as a local template,
its files are **not** redistributed here; `*.szs` stays git-ignored) cloned
into all 107 `dv_*.szs` slots, paired with the matching `dark_night`
environment preset that template ships with. The built pack (107 `.szs` +
107 `.envset`) was installed to
`sd:/wiiu/sdcafiine/0005000010101d00/NightBackgroundMod/` (US digital title
ID; lighting-only copies were also placed under the disc/EU/bundle title
IDs). To reproduce it, supply any night `dv_*.szs` template you own:

```bash
python3 build_night_mod.py \
  --bg /path/to/your/dv_KumoNi.szs \
  --preset dark_night \
  --out ./sdcafiine/0005000010101d00/NightBackgroundMod
```

## Building Lighting-Only With Another Preset

```bash
python3 build_night_mod.py \
  --preset ghost_night \
  --out ./sdcafiine/0005000010101d00/NightBackgroundMod
```

## Credits & References

- Background list (`bg_list.txt`): [aboood40091/Miyamoto](https://github.com/aboood40091/Miyamoto)
- NSMBU filesystem documentation: [NSMBU Modding Wiki](https://nsmbu.net/)
- Reference for distant-view renaming: [Luminyx1/NSMBU-BG-Renamer](https://github.com/Luminyx1/NSMBU-BG-Renamer)

## License

MIT
