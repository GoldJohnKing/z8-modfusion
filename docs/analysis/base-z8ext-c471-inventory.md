# 底座盘点：z8-extended C 4.71 底座（`04.71.p3`）

本文由 `scripts/z8ext_inventory.py` 生成。输入是底座的 MAIN、构建 manifest 和两份回执，NFP 重定位包的 `manifest.json`，spaf 的 `core-lite-hooks.json`，以及上游的 `compat/nfp/apply_nfp.py`。同样的输入生成同样的本文：本文不写时间戳，也不写随机器变化的路径。同目录的 `base-z8ext-c471-inventory.json` 是同一份内容的 JSON。

「底座现状」一列有两个值：等于原厂对应 JSON 里的 `STOCK`，已改对应 `CHANGED`。

## 底座

| 项 | 值 |
|---|---|
| 底座 MAIN 的 SHA-256 | `01a896610072074a35af3be948bd7fca1db1cfb5f787c88dee196e7bb1b210c9` |
| Build ID | `0x592e983b` |
| 与原厂不同的字节数 | 2,929,906 |

## bank 与零区

bank 表来自构建 manifest 的 `plan.banks`，共 67 个。「底座上全零」表示这个 bank 的每个字节在底座里都是 0。

| 归属 | 名称 | 起 VA | 止 VA（不含） | 字节数 | 底座上全零 | 与原厂不同的字节数 |
|---|---|---|---|---|---|---|
| module:ai-af | core2_hd | `0x4018E000` | `0x40195000` | 28,672 | 否 | 9,561 |
| core | pb_fix37 | `0x40196000` | `0x4019F020` | 36,896 | 否 | 31,539 |
| module:live-photo | live_shutter | `0x4019F020` | `0x4019FF40` | 3,872 | 否 | 3,488 |
| module:portrait-video | crop_aspect | `0x4019FF40` | `0x401A0000` | 192 | 否 | 149 |
| core | z8_disp_lib | `0x401A0000` | `0x401A3000` | 12,288 | 否 | 9,222 |
| module:face-priority | ai_core | `0x401A3000` | `0x401B0000` | 53,248 | 否 | 47,156 |
| core | ext_menu | `0x401B0000` | `0x401E1000` | 200,704 | 否 | 162,734 |
| module:ai-af | auto_hd_aux | `0x401E1000` | `0x401E2000` | 4,096 | 否 | 3,475 |
| module:live-photo | live_primary | `0x401E2000` | `0x401FCD00` | 109,824 | 否 | 94,700 |
| module:portrait-video | portrait_pb | `0x401FCD00` | `0x401FD000` | 768 | 否 | 344 |
| module:live-photo | live_plan | `0x401FD000` | `0x401FD218` | 536 | 否 | 236 |
| module:live-photo | live_extra | `0x401FD218` | `0x401FE000` | 3,560 | 否 | 3,135 |
| module:portrait-video | portrait_gate | `0x401FE264` | `0x401FE2A8` | 68 | 否 | 65 |
| core | cardslot | `0x401FE300` | `0x401FEB00` | 2,048 | 否 | 1,788 |
| core | boot_zone | `0x401FEB00` | `0x401FEF00` | 1,024 | 否 | 584 |
| core | font_zh | `0x401FEF00` | `0x401FFF80` | 4,224 | 否 | 457 |
| core | cjk_ext_1 | `0x408C6000` | `0x4093E000` | 491,520 | 否 | 367,917 |
| core | reserve_font_a | `0x4094B000` | `0x40951000` | 24,576 | 否 | 14,786 |
| compat:nfp | nfp_q3_stash | `0x40952000` | `0x40953000` | 4,096 | 是 | 0 |
| compat:nfp | nfp_heif_base | `0x40955000` | `0x40957000` | 8,192 | 否 | 4,557 |
| module:face-priority | face_ux | `0x40958000` | `0x40960000` | 32,768 | 否 | 29,114 |
| module:ai-af | core2_hd_aux | `0x40965000` | `0x40966000` | 4,096 | 否 | 2,397 |
| compat:nfp | nfp_framing_fixes | `0x40968000` | `0x40969000` | 4,096 | 否 | 1,393 |
| compat:nfp | nfp_area_geom_menu | `0x40969000` | `0x4096F000` | 24,576 | 否 | 6,176 |
| compat:nfp | nfp_area_rawfx | `0x40971000` | `0x40974000` | 12,288 | 否 | 7,467 |
| module:ai-af | ai_ext | `0x40976000` | `0x4097F000` | 36,864 | 否 | 33,093 |
| core | lut_menu | `0x40981000` | `0x40990000` | 61,440 | 否 | 47,468 |
| module:filmsim-hdf | filmsim_rx | `0x409B0000` | `0x409D8000` | 163,840 | 否 | 147,607 |
| compat:nfp | nfp_area_marks | `0x409D9000` | `0x409DA000` | 4,096 | 否 | 2,763 |
| core | lut_core | `0x409DB000` | `0x409EC000` | 69,632 | 否 | 61,034 |
| compat:nfp | nfp_heif_retouch | `0x409FC000` | `0x409FE000` | 8,192 | 否 | 4,955 |
| compat:nfp | nfp_area_overlay | `0x40A11000` | `0x40A12000` | 4,096 | 否 | 3,066 |
| module:face-priority | face_vault | `0x40A14000` | `0x40A20000` | 49,152 | 否 | 41,318 |
| module:ai-af | af_aux | `0x40A24000` | `0x40A2F000` | 45,056 | 否 | 37,808 |
| core | cardslot_paths | `0x40A2F000` | `0x40A30000` | 4,096 | 否 | 1,911 |
| module:ai-af | af_r113 | `0x40A32000` | `0x40A40000` | 57,344 | 否 | 49,070 |
| module:ai-af | birdnp_v2 | `0x40A42000` | `0x40A50000` | 57,344 | 否 | 47,253 |
| module:ai-af | menu_aux | `0x40A78000` | `0x40A80000` | 32,768 | 否 | 23,986 |
| core | reserve_lang_a | `0x40ACFB00` | `0x40AD2E00` | 13,056 | 否 | 11,010 |
| core | reserve_lang_b | `0x40AD9400` | `0x40ADD000` | 15,360 | 否 | 12,964 |
| core | reserve_lang_c | `0x40AEF900` | `0x40AF2C00` | 13,056 | 否 | 11,553 |
| module:ai-af | core2_hd_ext | `0x40AF3000` | `0x40AF4000` | 4,096 | 否 | 3,098 |
| compat:nfp | nfp_area_p2_hlg | `0x40AF4000` | `0x40AFA000` | 24,576 | 否 | 9,287 |
| module:face-priority | face_ux_grid | `0x40AFA000` | `0x40B00000` | 24,576 | 否 | 21,992 |
| module:face-priority | face_reid_p0 | `0x40B01000` | `0x40B08000` | 28,672 | 否 | 25,658 |
| compat:nfp | nfp_area_retouch | `0x40B0B000` | `0x40B0E000` | 12,288 | 否 | 6,714 |
| compat:nfp | nfp_area_af_tables | `0x40B11000` | `0x40B19000` | 32,768 | 否 | 17,252 |
| module:ai-af | auto_hd_dec | `0x40B19000` | `0x40B1B000` | 8,192 | 否 | 8,037 |
| module:face-priority | face_ux_font | `0x40B1B000` | `0x40B20000` | 20,480 | 否 | 16,971 |
| compat:nfp | nfp_area_icons | `0x40B45000` | `0x40B48000` | 12,288 | 否 | 8,588 |
| module:face-priority | face_ux_p0 | `0x40B49000` | `0x40B50000` | 28,672 | 否 | 25,160 |
| module:c64-slots | c64_moved | `0x40B50000` | `0x40B55000` | 20,480 | 否 | 3,570 |
| core | reserve_slot_a | `0x40B55000` | `0x40B58000` | 12,288 | 否 | 10,563 |
| module:c64-slots | c64_moved_a | `0x40B58000` | `0x40B5B000` | 12,288 | 否 | 2,199 |
| core | reserve_slot_b | `0x40B5B000` | `0x40B5C000` | 4,096 | 否 | 3,288 |
| module:c64-slots | c64_moved_b | `0x40B5C000` | `0x40B5E000` | 8,192 | 否 | 2,078 |
| core | reserve_slot_c | `0x40B5E000` | `0x40B5F000` | 4,096 | 否 | 2,783 |
| module:face-priority | r463_ext | `0x40B5F000` | `0x40B62000` | 12,288 | 否 | 10,858 |
| module:c64-slots | c64_moved_hi | `0x40B62000` | `0x40B63000` | 4,096 | 否 | 271 |
| core | reserve_slot_d | `0x40B63000` | `0x40B64000` | 4,096 | 否 | 2,945 |
| module:c64-slots | c64_moved_hi_d | `0x40B64000` | `0x40B6B000` | 28,672 | 否 | 11,194 |
| module:face-priority | fp_f2_menu | `0x40B6B000` | `0x40B70000` | 20,480 | 否 | 14,620 |
| core | cjk_ext_2 | `0x40B8A000` | `0x40BFB000` | 462,848 | 否 | 346,857 |
| core | reserve_font_b | `0x40BFB000` | `0x40C00000` | 20,480 | 否 | 9,711 |
| core | feature_zone_trial | `0x412C2000` | `0x412D0000` | 57,344 | 是 | 0 |
| core | feature_tail_reserved | `0x412D0000` | `0x41360000` | 589,824 | 是 | 0 |
| core | feature_zone | `0x41360000` | `0x41600000` | 2,752,512 | 否 | 183,180 |

零区表只看 `0x408BF8F0..0x40C00000`。每个零字节连续区去掉头尾不足一页的部分，剩下至少 4,096 字节的才列入，共 14 处、278,528 字节。「起点所在的 bank」是「无」时，bank 表里没有 bank 覆盖这个起点，本文不说明它的归属。

拷贝终点以下没有一段零区可以给 ModFusion 自有单元使用，没有 bank 归属的零区段同样不能用。

| 起 VA | 止 VA（不含） | 字节数 | 起点所在的 bank |
|---|---|---|---|
| `0x40938000` | `0x4094B000` | 77,824 | core/cjk_ext_1 |
| `0x40950000` | `0x40951000` | 4,096 | core/reserve_font_a |
| `0x40952000` | `0x40953000` | 4,096 | compat:nfp/nfp_q3_stash |
| `0x4096F000` | `0x40970000` | 4,096 | 无 |
| `0x4097F000` | `0x40980000` | 4,096 | 无 |
| `0x409ED000` | `0x409F0000` | 12,288 | 无 |
| `0x409FE000` | `0x409FF000` | 4,096 | 无 |
| `0x40A06000` | `0x40A10000` | 40,960 | 无 |
| `0x40A4F000` | `0x40A50000` | 4,096 | module:ai-af/birdnp_v2 |
| `0x40A7E000` | `0x40A7F000` | 4,096 | module:ai-af/menu_aux |
| `0x40ADD000` | `0x40AE6000` | 36,864 | 无 |
| `0x40B0E000` | `0x40B10000` | 8,192 | 无 |
| `0x40B7E000` | `0x40B8A000` | 49,152 | 无 |
| `0x40BF5000` | `0x40BFB000` | 24,576 | core/cjk_ext_2 |

## 位点

位点共 37 个，名字和顺序与 `z8ext_facts.SITES` 一致。宽度是参与比较的字节数。

| 名称 | VA | 宽度（字节） | 底座现状 |
|---|---|---|---|
| cardwav-api | `0x40E3133C` | 4 | 等于原厂 |
| cardwav-pcm | `0x40D23C4C` | 4 | 等于原厂 |
| cardwav-flags | `0x40F9C5CC` | 4 | 等于原厂 |
| cardwav-terminal | `0x40F9CDA0` | 4 | 等于原厂 |
| cardwav-fast-timer | `0x40F9CC64` | 4 | 等于原厂 |
| cardwav-composite | `0x40F9CFA4` | 4 | 等于原厂 |
| cardwav-cxx-stop | `0x40F9D00C` | 4 | 等于原厂 |
| cardwav-notice-sync | `0x40E35420` | 4 | 等于原厂 |
| cardwav-notice-async | `0x40E35590` | 4 | 等于原厂 |
| cwburst-release | `0x40F9D06C` | 4 | 等于原厂 |
| bss-size-field | `0x401680E8` | 8 | 等于原厂 |
| cardwav-menu-ptr-1 | `0x43D9EE68` | 8 | 等于原厂 |
| cardwav-menu-ptr-2 | `0x43D9EE88` | 8 | 等于原厂 |
| cardwav-menu-ptr-3 | `0x43D9EF28` | 8 | 等于原厂 |
| cardwav-outer-text-bl | `0x405A5618` | 4 | 等于原厂 |
| spaf-eq-store | `0x40F3D814` | 4 | 等于原厂 |
| spaf-blob-exit | `0x40F4101C` | 4 | 等于原厂 |
| spaf-defaults-hook-1 | `0x40F411E8` | 4 | 等于原厂 |
| spaf-defaults-hook-2 | `0x40F413B0` | 4 | 等于原厂 |
| spaf-defaults-hook-3 | `0x40F41468` | 4 | 等于原厂 |
| extbank-ds-1 | `0x4400B838` | 4 | 等于原厂 |
| extbank-ds-2 | `0x44013788` | 4 | 等于原厂 |
| extbank-table | `0x4400A5C0` | 4 | 等于原厂 |
| extbank-acquire | `0x41014524` | 4 | 等于原厂 |
| spaf-defaults-switch-1 | `0x4327A528` | 4 | 等于原厂 |
| spaf-defaults-switch-2 | `0x4327A92C` | 4 | 等于原厂 |
| chain-continuation | `0x4032E134` | 4 | 等于原厂 |
| about-dispatch | `0x403AF654` | 4 | 等于原厂 |
| chain-head | `0x4032E130` | 4 | 已改 |
| nraw-site | `0x40F3E78C` | 4 | 已改 |
| about-lookup | `0x403DB694` | 4 | 已改 |
| z8ext-dispatch | `0x40D60EC8` | 4 | 已改 |
| liveguard-dispatch | `0x40E30E3C` | 4 | 已改 |
| imenu-tile | `0x404CC4C8` | 4 | 已改 |
| imenu-banner | `0x404D3128` | 4 | 已改 |
| live-writer | `0x40EA3638` | 4 | 已改 |
| loader-copy-end | `0x41184D8C` | 8 | 已改 |

## 区域

区域共 11 个（`z8ext_facts.REGIONS`），每一个都与原厂逐字节相同。

| 名称 | 起 VA | 长度（字节） | 与原厂相同 |
|---|---|---|---|
| qdata-vehicle | `0x41D10E30` | 1,042,864 | 是 |
| qdata-animal | `0x41E0F7E0` | 1,083,248 | 是 |
| pcnnp-700 | `0x42030000` | 1,310,720 | 是 |
| pcnnp-740 | `0x421F0000` | 1,179,648 | 是 |
| pcnnp-744 | `0x42310000` | 1,572,864 | 是 |
| pcnnp-750 | `0x42490000` | 1,179,648 | 是 |
| pcnnp-754 | `0x425B0000` | 1,572,864 | 是 |
| pcnnp-descriptor-table | `0x44C7E258` | 216 | 是 |
| label-class-table | `0x4320A3CC` | 3,136 | 是 |
| menus-window | `0x403AF53C` | 8,192 | 是 |
| main-tail-without-identity | `0x44F58BA5` | 48,559 | 是 |

## NFP 窗口

窗口来自 NFP 重定位包的 `manifest.json`。`apply` 是应用窗口（`apply_v050`），`revert` 是回退窗口（`revert_v040`）。

| 组 | 数量 |
|---|---|
| apply | 1,576 |
| revert | 451 |

| 组 | VA | 字节数 | 用途 |
|---|---|---|---|
| apply | `0x402CE18C` | 4 | log: 402CE18C: c9764539 -> bl lg_va_cmp_a |
| apply | `0x402CE1F0` | 4 | log: 402CE1F0: ca760539 -> bl lg_va_store_a |
| apply | `0x402D1AA4` | 4 | log: 402D1AA4: d1ffff17 -> b lg_va_sel0 |
| apply | `0x402D1CF8` | 4 | log: 402D1CF8: a6ffff17 -> b lg_va_sel1 |
| apply | `0x402D5DBC` | 4 | log: 402D5DBC: e8764539 -> bl lg_va_cmp_b |
| apply | `0x402D5E10` | 4 | log: 402D5E10: e8760539 -> bl lg_va_store_b |
| apply | `0x402F3360` | 4 | h265: H.265 bitrate selector |
| apply | `0x402F6124` | 4 | h265: HB2 protection timer |
| apply | `0x402F6128` | 4 | h265: HB2 protection timer |
| apply | `0x402F6158` | 4 | h265: HB2 protection timer |
| apply | `0x40325D48` | 4 | stars: shared star tier_star_set |
| apply | `0x4032DC64` | 4 | photo-areas: icon accessor 0x4032dc64: mov x9, #0xcd58 -> b 0x40b45000 (A12 numbers 0x7110+) |
| apply | `0x4032DC7C` | 4 | opengate-nraw: og_icon_idx_hook |
| apply | `0x4032DD34` | 4 | photo-areas: icon accessor 0x4032dd34: mov x8, #0xcd58 -> b 0x40b45080 (A12 numbers 0x7110+) |
| apply | `0x4032DD5C` | 4 | opengate-nraw: og_icon_val_hook |
| apply | `0x40386BA4` | 4 | anamorphic: GUI AF display: bl 40387648 -> bl ap_af_rect_hook |
| apply | `0x40386BE8` | 4 | anamorphic: GUI AF display, lit AF points: bl 403EB928 -> bl ap_af_points_hook |
| apply | `0x40386D54` | 4 | anamorphic: GUI AF display: bl 40387648 -> bl ap_af_rect_hook |
| apply | `0x40386E30` | 4 | anamorphic: GUI AF display: bl 40387648 -> bl ap_af_rect_hook |
| apply | `0x40387890` | 4 | anamorphic: GUI AF display: bl 40387648 -> bl ap_af_rect_hook |
| apply | `0x40388508` | 4 | sdr-heif: button group getter 0x40388508 (mov x8,#0x1c58) -> b f7_group: group 198 = [3140, ABDh] |
| apply | `0x40389B68` | 4 | opengate-nraw: zoom_display_bounds_hook |
| apply | `0x403A036C` | 4 | joint condition entry |
| apply | `0x403A993C` | 4 | photo-areas: Uncropped RAW marks: marks_rows at 0x403a993c |
| apply | `0x403ACCE8` | 4 | pre-capture hook/data 0x24cce8 |
| apply | `0x403D950C` | 4 | sdr-heif: control builder event-key lookup (bl 0x403EB6A8) -> bl f7_key: string 3140 -> key 7CBh |
| apply | `0x403EB934` | 4 | photo-areas: GUI corner box trampoline: b 41186FE4 -> b corner front cave (then A2h cave) |
| apply | `0x403EC398` | 4 | opengate-nraw: Q3: hook gui_get: b 410D5EC8: GUI property get; 05001261h reads Fine as High and Basic as Normal |
| apply | `0x403EC39C` | 4 | sdr-heif: reject unsafe mode enables via the stock setting thunk while SDR HEIF is selected |
| apply | `0x403EE56C` | 8 | log: icon table address (403EE56C, 4032DC34 stores it) -> L1 copy |
| apply | `0x40413504` | 4 | opengate-nraw: nav_class_a_hook |
| apply | `0x40413530` | 4 | opengate-nraw: nav_aspect_a_hook |
| apply | `0x40413574` | 4 | opengate-nraw: nav_class_b_hook |
| apply | `0x404135C0` | 4 | opengate-nraw: nav_aspect_b_hook |
| apply | `0x40413724` | 4 | anamorphic: zoom navigator 4041333C background: str x9,[sp,#0x48] -> bl ap_nav_bg_x9 |
| apply | `0x40413878` | 4 | opengate-nraw: zoom_area_hook |
| apply | `0x40413B58` | 4 | anamorphic: zoom navigator 4041333C background: str x8,[sp,#0x48] -> bl ap_nav_bg_x8 |
| apply | `0x40415B7C` | 4 | anamorphic: corner marks 404158D4, fixed-table bars: tbz w20,#0,40415E08 -> b ap_corner_table_tail |
| apply | `0x40416294` | 4 | anamorphic: corner marks 404158D4, computed bars: tbnz w20,#0,40415B80 -> b ap_corner_calc_tail |
| apply | `0x4041A868` | 4 | log: 4041A868: 3b000014 -> b lg_icon_tail |
| apply | `0x4041A9C0` | 4 | photo-areas: LV image-area icon updater 0x4041a9ac bound: cmp x8,#6 -> #7 (index 7 = area 6) |
| apply | `0x4041A9D8` | 4 | photo-areas: Uncropped RAW marks: marks_lv at 0x4041a9d8 |
| apply | `0x4041E1F0` | 4 | opengate-nraw: lv_icon_hook |
| apply | `0x4043BED4` | 4 | anamorphic: touch gesture handler: bl 4043C234 -> bl ap_touch_point_hook |
| apply | `0x4043BFA0` | 4 | anamorphic: touch gesture handler: bl 4043C234 -> bl ap_touch_point_hook |
| apply | `0x4043BFB8` | 4 | anamorphic: touch gesture handler: bl 4043C234 -> bl ap_touch_point_hook |
| apply | `0x4043BFC4` | 4 | anamorphic: touch gesture handler: bl 4043C234 -> bl ap_touch_point_hook |
| apply | `0x4043C0E8` | 4 | anamorphic: touch gesture handler: bl 4043C234 -> bl ap_touch_point_hook |
| apply | `0x4043FEE8` | 4 | photo-areas: quick crop controls |
| apply | `0x4043FEF4` | 4 | photo-areas: quick crop controls |
| apply | `0x4043FF7C` | 4 | photo-areas: quick crop controls |
| apply | `0x4043FF88` | 4 | photo-areas: quick crop controls |
| apply | `0x4043FFA8` | 4 | photo-areas: quick crop controls |
| apply | `0x40440008` | 8 | photo-areas: quick crop controls |
| apply | `0x40441104` | 4 | pre-capture RAW recording menu |
| apply | `0x40443630` | 4 | photo-areas: quick crop controls |
| apply | `0x404437B4` | 4 | photo-areas: quick crop controls |
| apply | `0x40446DDC` | 4 | photo-areas: quick crop controls |
| apply | `0x40446DE4` | 4 | photo-areas: quick crop controls |
| apply | `0x40446DFC` | 4 | photo-areas: quick crop controls |
| apply | `0x4045134C` | 4 | photo-areas: quick crop controls |
| apply | `0x40451350` | 4 | photo-areas: quick crop controls |
| apply | `0x40451370` | 4 | photo-areas: quick crop controls |
| apply | `0x404513F4` | 4 | photo-areas: quick crop controls |
| apply | `0x404513F8` | 4 | photo-areas: quick crop controls |
| apply | `0x40451400` | 4 | photo-areas: quick crop controls |
| apply | `0x40458EA0` | 4 | opengate-nraw: strip32_hook |
| apply | `0x40464D18` | 4 | opengate-nraw: zoom_area_hook |
| apply | `0x40464F34` | 4 | opengate-nraw: zoom_area_hook |
| apply | `0x40465960` | 4 | opengate-nraw: zoom_area_hook |
| apply | `0x40466520` | 4 | opengate-nraw: zoom_area_hook |
| apply | `0x4048CD30` | 4 | photo-areas: quick crop controls |
| apply | `0x4048CD34` | 4 | photo-areas: quick crop controls |
| apply | `0x4048CD54` | 4 | photo-areas: quick crop controls |
| apply | `0x4048CDE0` | 4 | photo-areas: quick crop controls |
| apply | `0x4048CDE4` | 4 | photo-areas: quick crop controls |
| apply | `0x4048CDEC` | 4 | photo-areas: quick crop controls |
| apply | `0x4049AAD4` | 4 | photo-areas: quick crop controls |
| apply | `0x4049AC98` | 4 | photo-areas: quick crop controls |
| apply | `0x4049ACA8` | 4 | photo-areas: quick crop controls |
| apply | `0x4049ACB0` | 4 | photo-areas: quick crop controls |
| apply | `0x4049ACCC` | 4 | photo-areas: quick crop controls |
| apply | `0x4049C9CC` | 4 | photo-areas: quick crop controls |
| apply | `0x4049C9D0` | 4 | photo-areas: quick crop controls |
| apply | `0x4049C9D8` | 4 | photo-areas: quick crop controls |
| apply | `0x4049CA74` | 4 | photo-areas: quick crop controls |
| apply | `0x4049CA80` | 8 | photo-areas: quick crop controls |
| apply | `0x4049D370` | 4 | photo-areas: quick crop controls |
| apply | `0x4049D374` | 4 | photo-areas: quick crop controls |
| apply | `0x4049D674` | 4 | pre-capture RAW recording menu |
| apply | `0x4049EFC0` | 4 | photo-areas: quick crop controls |
| apply | `0x4049EFC4` | 4 | photo-areas: quick crop controls |
| apply | `0x4049EFCC` | 4 | photo-areas: quick crop controls |
| apply | `0x404CA1D0` | 4 | opengate-nraw: im_ft_icon_hook |
| apply | `0x404CC4C8` | 4 | photo-areas: Uncropped RAW marks: marks_i_cell at 0x404cc4c8 |
| apply | `0x404CD24C` | 4 | sdr-heif: image-size icon 404CD220: JPEG L/M/S 91Bh/91Ch/91Dh or HEIF 1566h/1567h/1568h (id read at 404CD244) |
| apply | `0x404CD90C` | 4 | sdr-heif: small slot badge 404CD8C4: 156Ah HEIF or 9D3h JPEG; reads the derived setting 040021E7h (built at 404CD904), 0 in SDR |
| apply | `0x404CDA34` | 4 | sdr-heif: small slot badge 404CD9EC: same choice, same derived setting (built at 404CDA2C) |
| apply | `0x404CFA14` | 4 | photo-areas: quick crop controls |
| apply | `0x404CFA1C` | 4 | photo-areas: quick crop controls |
| apply | `0x404CFAA4` | 4 | photo-areas: quick crop controls |
| apply | `0x404D3128` | 4 | photo-areas: Uncropped RAW marks: marks_i_refresh at 0x404d3128 |
| apply | `0x404D38C0` | 4 | photo-areas: Uncropped RAW marks: marks_i_build at 0x404d38c0 |
| apply | `0x404D6D84` | 4 | photo-areas: Uncropped RAW marks: marks_i_cells_6a30 at 0x404d6d84 |
| apply | `0x404D748C` | 4 | photo-areas: Uncropped RAW marks: marks_i_cells at 0x404d748c |
| apply | `0x404D7F4C` | 4 | photo-areas: Uncropped RAW marks: marks_i_cells_7c78 at 0x404d7f4c |
| apply | `0x404D9994` | 4 | opengate-nraw: N-RAW i-menu reader -> active table codes_n |
| apply | `0x404D9998` | 4 | opengate-nraw: N-RAW i-menu reader -> active table codes_h |
| apply | `0x404D999C` | 4 | opengate-nraw: N-RAW i-menu reader -> active table codes_n |
| apply | `0x404D99A0` | 4 | opengate-nraw: N-RAW i-menu reader -> active table codes_h |
| apply | `0x404D99A4` | 4 | opengate-nraw: N-RAW i-menu reader -> active table codes_n |
| apply | `0x404D99A8` | 4 | opengate-nraw: N-RAW i-menu reader -> active table codes_h |
| apply | `0x404D99AC` | 4 | opengate-nraw: N-RAW i-menu reader -> active table codes_n |
| apply | `0x404D99B0` | 4 | opengate-nraw: N-RAW i-menu reader -> active table codes_h |
| apply | `0x404D9AC4` | 4 | opengate-nraw: N-RAW i-menu reader -> active table rows_n |
| apply | `0x404D9AC8` | 4 | opengate-nraw: N-RAW i-menu reader -> active table rows_h |
| apply | `0x404D9ACC` | 4 | opengate-nraw: N-RAW i-menu reader -> active table rows_n |
| apply | `0x404D9AD0` | 4 | opengate-nraw: N-RAW i-menu reader -> active table rows_h |
| apply | `0x404D9AD4` | 4 | opengate-nraw: N-RAW i-menu reader -> active table rows_n |
| apply | `0x404D9AD8` | 4 | opengate-nraw: N-RAW i-menu reader -> active table rows_h |
| apply | `0x404D9ADC` | 4 | opengate-nraw: N-RAW i-menu reader -> active table rows_n |
| apply | `0x404D9AE0` | 4 | opengate-nraw: N-RAW i-menu reader -> active table rows_h |
| apply | `0x404D9B98` | 4 | opengate-nraw: i_apply_q3_list_hook |
| apply | `0x404DC2A0` | 4 | opengate-nraw: N-RAW i-menu reader -> active table rows_n |
| apply | `0x404DC2A4` | 4 | opengate-nraw: N-RAW i-menu reader -> active table rows_h |
| apply | `0x404DC2A8` | 4 | opengate-nraw: N-RAW i-menu reader -> active table rows_n |
| apply | `0x404DC2AC` | 4 | opengate-nraw: N-RAW i-menu reader -> active table rows_h |
| apply | `0x404DC2B0` | 4 | opengate-nraw: N-RAW i-menu reader -> active table rows_n |
| apply | `0x404DC2B4` | 4 | opengate-nraw: N-RAW i-menu reader -> active table rows_h |
| apply | `0x404DC2B8` | 4 | opengate-nraw: N-RAW i-menu reader -> active table rows_n |
| apply | `0x404DC2BC` | 4 | opengate-nraw: N-RAW i-menu reader -> active table rows_h |
| apply | `0x404E49B8` | 4 | opengate-nraw: N-RAW i-menu reader -> active table rows_n |
| apply | `0x404E49BC` | 4 | opengate-nraw: N-RAW i-menu reader -> active table rows_h |
| apply | `0x404E49C0` | 4 | opengate-nraw: N-RAW i-menu reader -> active table rows_n |
| apply | `0x404E49C4` | 4 | opengate-nraw: N-RAW i-menu reader -> active table rows_h |
| apply | `0x404E49C8` | 4 | opengate-nraw: N-RAW i-menu reader -> active table cond |
| apply | `0x404E49CC` | 4 | opengate-nraw: N-RAW i-menu reader -> active table rows_n |
| apply | `0x404E49D0` | 4 | opengate-nraw: N-RAW i-menu reader -> active table rows_h |
| apply | `0x404E49D4` | 4 | opengate-nraw: N-RAW i-menu reader -> active table cond |
| apply | `0x404E49D8` | 4 | opengate-nraw: N-RAW i-menu reader -> active table rows_n |
| apply | `0x404E49DC` | 4 | opengate-nraw: N-RAW i-menu reader -> active table rows_h |
| apply | `0x404E49E4` | 4 | opengate-nraw: N-RAW i-menu reader -> active table cond |
| apply | `0x404E49EC` | 4 | opengate-nraw: N-RAW i-menu reader -> active table cond |
| apply | `0x404E49F0` | 4 | opengate-nraw: im_dial_count_hook |
| apply | `0x404E4AB0` | 4 | opengate-nraw: i_apply_q3_dial_hook |
| apply | `0x404E4AE8` | 4 | opengate-nraw: im_wrap_count_hook |
| apply | `0x404E4C10` | 4 | opengate-nraw: N-RAW i-menu reader -> active table rows_n |
| apply | `0x404E4C14` | 4 | opengate-nraw: N-RAW i-menu reader -> active table rows_h |
| apply | `0x404E4C18` | 4 | opengate-nraw: N-RAW i-menu reader -> active table rows_n |
| apply | `0x404E4C1C` | 4 | opengate-nraw: N-RAW i-menu reader -> active table rows_h |
| apply | `0x404E4C20` | 4 | opengate-nraw: N-RAW i-menu reader -> active table rows_n |
| apply | `0x404E4C24` | 4 | opengate-nraw: N-RAW i-menu reader -> active table rows_h |
| apply | `0x404E4C28` | 4 | opengate-nraw: N-RAW i-menu reader -> active table rows_n |
| apply | `0x404E4C2C` | 4 | opengate-nraw: N-RAW i-menu reader -> active table rows_h |
| apply | `0x404E9EB0` | 4 | photo-areas: quick crop controls |
| apply | `0x404EA4B0` | 4 | photo-areas: quick crop controls |
| apply | `0x404EA600` | 4 | photo-areas: quick crop controls |
| apply | `0x404EA660` | 4 | photo-areas: quick crop controls |
| apply | `0x404EA6F0` | 4 | photo-areas: quick crop controls |
| apply | `0x404EA6F8` | 4 | photo-areas: quick crop controls |
| apply | `0x404EA738` | 12 | photo-areas: quick crop controls |
| apply | `0x404EABEC` | 4 | photo-areas: quick crop controls |
| apply | `0x404EABF0` | 4 | photo-areas: quick crop controls |
| apply | `0x404EABFC` | 4 | photo-areas: quick crop controls |
| apply | `0x404F49E0` | 4 | sdr-heif: slot badge 404F5678, first read: 9F5h JPEG or 156Bh HEIF (id built at 404F59B4) |
| apply | `0x404F4AEC` | 4 | sdr-heif: slot badge 404F5678, second read: same two badges |
| apply | `0x404F8C48` | 4 | opengate-nraw: lv_diff_hook |
| apply | `0x404F8DA0` | 4 | prores: shooting display: CODEC name by the stored choice |
| apply | `0x4052B018` | 4 | photo-areas: quick crop controls |
| apply | `0x4052B040` | 4 | photo-areas: quick crop controls |
| apply | `0x40535924` | 4 | photo-areas: Uncropped RAW marks: marks_f2 at 0x40535924 |
| apply | `0x4054180C` | 4 | photo-areas: GUI box category index 0x4054180c: (cat - 5) < 2 -> < 3 (categories 5, 6, 7 -> entry 0; 7 would read past the 6-entry table) |
| apply | `0x40551360` | 4 | sdr-heif: NEF processing main page Picture Control row label (ldrb w8,[x8]) -> SDR NEF reads JPEG (0x33F) |
| apply | `0x40551BAC` | 4 | sdr-heif: Picture Control table load (ldrb w8,[x26]; HEIF: HLG slots 28Ah..28Ch) -> SDR NEF loads the SDR list |
| apply | `0x4055232C` | 4 | sdr-heif: NEF processing main page preview format U+104 (ldrb w8,[x8]) -> SDR NEF previews as JPEG; save keeps HEIF |
| apply | `0x405525B4` | 4 | sdr-heif: Use S in the C120 size label and page parameters |
| apply | `0x40553448` | 4 | sdr-heif: clear-original rule, source format class (ldr w8,[x0,#0x1ef4]) -> SDR NEF reads class 1 (JPEG source) |
| apply | `0x405534A8` | 4 | sdr-heif: Picture Control row value, format branch (ldrb w23,[x27]) -> SDR NEF reads JPEG (1E29 / 1001E28) |
| apply | `0x4055398C` | 4 | sdr-heif: Picture Control row value, key of the JPEG branch (ldrb w8,[x27]) -> SDR NEF reads 1001E28 |
| apply | `0x40553AE0` | 4 | sdr-heif: retouch page colour space value (ldrb w8,[x27]) -> SDR NEF reads JPEG |
| apply | `0x40553C7C` | 4 | sdr-heif: retouch page ADL value keys (ldrb w8,[x27]) -> SDR NEF reads JPEG |
| apply | `0x40553C94` | 4 | sdr-heif: retouch page ADL Off for HEIF / explicit keys (ldrb w8,[x27]) -> SDR NEF reads JPEG |
| apply | `0x405543A0` | 4 | sdr-heif: retouch page refresh: colour space / ADL rows grey for HEIF (ldrb w8,[x8]) -> SDR NEF reads JPEG |
| apply | `0x40554570` | 4 | sdr-heif: Disable L/M and position the C120 size cursor at S |
| apply | `0x40555D90` | 4 | sdr-heif: Picture Control sub-page title (ldrb w8,[x25]; HEIF: "(HLG)") -> SDR NEF reads JPEG |
| apply | `0x40555E18` | 4 | sdr-heif: Picture Control sub-page cursor, format branch (ldrb w21,[x25]) -> SDR NEF reads JPEG |
| apply | `0x40556078` | 4 | sdr-heif: Picture Control sub-page list (ldrb w8,[x24]; HEIF: original/SD/MC/FL) -> SDR NEF lists all |
| apply | `0x405560E0` | 4 | sdr-heif: sub-page hides "original", source format class (ldr w8,[x0,#0x1ef4]) -> SDR NEF reads class 1 |
| apply | `0x40556130` | 4 | sdr-heif: Picture Control sub-page cursor key (ldrb w8,[x25]) -> SDR NEF reads 1001E28 |
| apply | `0x405567B8` | 4 | sdr-heif: ADL sub-page cursor: use-source key (ldrb w8,[x20]) -> SDR NEF reads JPEG |
| apply | `0x405567D0` | 4 | sdr-heif: ADL sub-page cursor: explicit key (ldrb w8,[x20]) -> SDR NEF reads JPEG |
| apply | `0x4055A33C` | 4 | sdr-heif: Keep the stored JPEG and HEIF sizes unchanged when confirming C120 S |
| apply | `0x4055A810` | 4 | sdr-heif: ADL choice: DS keys (ldrb w8,[x8]) -> SDR NEF reads JPEG |
| apply | `0x4055B640` | 4 | sdr-heif: Picture Control edit saved (ldrb w10,[x10]; HEIF: to slot 28Ah..28Ch) -> SDR NEF saves the SDR slot |
| apply | `0x4055B7CC` | 4 | sdr-heif: Picture Control choice from the edit list, format branch (ldrb w10,[x21]) -> SDR NEF reads JPEG |
| apply | `0x4055B818` | 4 | sdr-heif: Picture Control choice from the edit list, key (ldrb w21,[x21]) -> SDR NEF writes 1001E28 |
| apply | `0x4055C6B0` | 4 | sdr-heif: multiple NEF processing, 1E29 == 0 (cbz w0,4055C944) -> b rt_batch_pc: HEIF output, Picture Control of the picture tone |
| apply | `0x4055C9D0` | 4 | sdr-heif: multiple NEF processing: per-picture ADL key (ldrb w8,[x23]) -> SDR picture reads JPEG |
| apply | `0x4055C9E8` | 4 | sdr-heif: multiple NEF processing, ADL key == 0 (cbz w0,4055CA10) -> b rt_batch_adl: HEIF output, ADL of the picture tone |
| apply | `0x4055EBA4` | 4 | sdr-heif: Picture Control source name, source format class (ldr w8,[x0,#0x1ef4]) -> SDR NEF reads class 1 |
| apply | `0x4055EDA4` | 4 | sdr-heif: retouch value switch, ADL case (ldrb w8,[x8]) -> SDR NEF reads JPEG |
| apply | `0x4056346C` | 4 | sdr-heif: Picture Control choice keys (ldrb w9,[x9]) -> SDR NEF writes 1E29 / 1001E28 |
| apply | `0x405673BC` | 4 | photo-areas: Trim table address low |
| apply | `0x405673C4` | 4 | photo-areas: Trim table address high |
| apply | `0x405673FC` | 4 | photo-areas: Trim source lookup count |
| apply | `0x40567410` | 4 | photo-areas: Trim initial target ratio for added shooting areas |
| apply | `0x40567B28` | 4 | photo-areas: Trim source-index bound |
| apply | `0x40567B30` | 4 | photo-areas: Trim table address low |
| apply | `0x40567B34` | 4 | photo-areas: Trim table address high |
| apply | `0x40567B38` | 4 | photo-areas: Trim orientation stride |
| apply | `0x405685BC` | 4 | photo-areas: Trim source-index bound |
| apply | `0x405685C4` | 4 | photo-areas: Trim table address low |
| apply | `0x405685C8` | 4 | photo-areas: Trim table address high |
| apply | `0x405685CC` | 4 | photo-areas: Trim orientation stride |
| apply | `0x405691E0` | 4 | photo-areas: Trim source-index bound |
| apply | `0x405691E8` | 4 | photo-areas: Trim table address low |
| apply | `0x405691EC` | 4 | photo-areas: Trim table address high |
| apply | `0x405691F0` | 4 | photo-areas: Trim orientation stride |
| apply | `0x40569680` | 4 | photo-areas: Trim source-index bound |
| apply | `0x40569688` | 4 | photo-areas: Trim table address low |
| apply | `0x4056968C` | 4 | photo-areas: Trim table address high |
| apply | `0x40569690` | 4 | photo-areas: Trim orientation stride |
| apply | `0x4056C64C` | 4 | opengate-nraw: fs_title_hook |
| apply | `0x4056C654` | 4 | opengate-nraw: menu_list_base_hook |
| apply | `0x4056C688` | 4 | opengate-nraw: list_hide_hook |
| apply | `0x4056C734` | 4 | opengate-nraw: menu_list_match_hook |
| apply | `0x4056C73C` | 4 | opengate-nraw: list bound = 16 + 90*24 |
| apply | `0x4056C8E4` | 4 | opengate-nraw: ft_star_hook |
| apply | `0x4056C9DC` | 4 | opengate-nraw: ft_cursor_hook |
| apply | `0x4056CB80` | 4 | opengate-nraw: ft_ctrl_w22_hook |
| apply | `0x4056CC80` | 4 | opengate-nraw: ft_ctrl_w22_hook |
| apply | `0x4056CDE4` | 4 | log: 4056CDE4: file type row value "N-Log" -> "Log": movz w9,#0x2d4e -> #0x6f4c ("Lo") |
| apply | `0x4056CDEC` | 4 | log: 4056CDEC: movk w9,#0x6f4c,lsl #16 -> #0x67 ("g", NUL) |
| apply | `0x4056CE58` | 4 | log: 4056CE58: file type row value "N-Log" -> "Log": movz w9,#0x2d4e -> #0x6f4c ("Lo") |
| apply | `0x4056CE60` | 4 | log: 4056CE60: movk w9,#0x6f4c,lsl #16 -> #0x67 ("g", NUL) |
| apply | `0x4056CED4` | 4 | log: 4056CED4: file type row value "N-Log" -> "Log": movz w9,#0x2d4e -> #0x6f4c ("Lo") |
| apply | `0x4056CEDC` | 4 | log: 4056CEDC: movk w9,#0x6f4c,lsl #16 -> #0x67 ("g", NUL) |
| apply | `0x4056CF50` | 4 | log: 4056CF50: file type row value "N-Log" -> "Log": movz w9,#0x2d4e -> #0x6f4c ("Lo") |
| apply | `0x4056CF58` | 4 | log: 4056CF58: movk w9,#0x6f4c,lsl #16 -> #0x67 ("g", NUL) |
| apply | `0x4056D0F0` | 4 | opengate-nraw: ft_ctrl_w8_hook |
| apply | `0x4056D1A8` | 4 | opengate-nraw: ft_ctrl_w8_hook |
| apply | `0x4056D2B0` | 4 | opengate-nraw: ft_ok_hook |
| apply | `0x4056D3C8` | 4 | opengate-nraw: ft_ctrl_w21_hook |
| apply | `0x4056D66C` | 4 | opengate-nraw: tone_cursor_hook |
| apply | `0x4056DAE0` | 4 | opengate-nraw: tone_ok_ctrl_hook |
| apply | `0x40570324` | 4 | opengate-nraw: menu_select_base_hook |
| apply | `0x40570334` | 4 | opengate-nraw: selection table count 90 |
| apply | `0x40572940` | 4 | show selected menu item 0x2e38 |
| apply | `0x4057295C` | 4 | show selected menu item 0x311b |
| apply | `0x40572978` | 4 | show selected menu item 0x310f |
| apply | `0x40572CF0` | 4 | opengate-nraw: Q3: exact 05001261h value for the menu row text (bypass the GUI projection) |
| apply | `0x40572D20` | 4 | opengate-nraw: Q3: hook list: strb wzr,[sp,#0xc]: video menu list, row 3118h value text for values other than 0/1 |
| apply | `0x40572E10` | 4 | opengate-nraw: menu_summary_base_hook |
| apply | `0x40572E44` | 4 | opengate-nraw: summary counter starts -90 |
| apply | `0x40572EA0` | 4 | opengate-nraw: menu_summary_match_hook |
| apply | `0x40572FA0` | 4 | opengate-nraw: menu_icon_hook |
| apply | `0x405D9714` | 4 | pixelshift: P3 photo menu entry: hide only 0x2CAA (mov w2,#1) |
| apply | `0x405D9998` | 4 | sdr-heif: photo menu refresh 405D9808, secondary slot value 3: icon 145Bh JPEG+JPEG or 1578h HEIF+HEIF (control 2CFDh) |
| apply | `0x405D99B0` | 4 | sdr-heif: photo menu refresh 405D9808, secondary slot value 2: icon D30h RAW+JPEG or 1579h RAW+HEIF (control 2CFDh) |
| apply | `0x405D99F4` | 52 | photo-areas: "Choose image area" value icon switch at 0x405d99f4 (A12): table 0x40b45120 by value 0..8 (3 -> 0x7110, 6 -> 0x7111; 2 -> D22h as A2h), > 8 -> D25h / Uncropped RAW marks: marks_value_refresh (back to 0x405d9a28) |
| apply | `0x405D9B08` | 4 | sdr-heif: photo menu Tone mode value (add x0,sp,#0x8) -> bl f6_tone_text: SDR-J / SDR-H |
| apply | `0x405D9B40` | 4 | pre-capture RAW recording menu |
| apply | `0x405DAA58` | 4 | sdr-heif: secondary slot function page 405DAA40: labels 15Eh/867h, 88Fh/868h and icons D30h/1579h, 145Bh/1578h |
| apply | `0x405DB4BC` | 4 | photo-areas: lms_menu_hook |
| apply | `0x405DB6CC` | 4 | pre-capture RAW recording menu |
| apply | `0x405DBD24` | 4 | photo-areas: page 1068 callback 0x405DBCD0: 16:9 grey call bl 0x403b1a5c -> bl cave_grey 0x4096d620 |
| apply | `0x405DBD78` | 52 | photo-areas: "Choose image area" value icon switch at 0x405dbd78 (A12): table 0x40b45120 by value 0..8 (3 -> 0x7110, 6 -> 0x7111; 2 -> D22h as A2h), > 8 -> D25h / Uncropped RAW marks: marks_value_enter (back to 0x405dbdac) |
| apply | `0x405DBDC4` | 4 | photo-areas: Uncropped RAW rawfx_enter at 0x405dbdc4 |
| apply | `0x405DBE24` | 80 | photo-areas: choose-image-area entry 0x405DBE0C (A12): cursor by value 1/2/4/8/3/6, default FX; stock hide of 0x2be9 removed (as A2) |
| apply | `0x405E20FC` | 4 | sdr-heif: interval movie page: file type source (040006AEh vs 06000559h) |
| apply | `0x405E2134` | 4 | sdr-heif: interval movie page: icon 128Ch H.265 10-bit |
| apply | `0x405E21BC` | 4 | sdr-heif: interval movie page: frame size source |
| apply | `0x405E2348` | 4 | sdr-heif: interval frame-size page: file type source |
| apply | `0x405E23B0` | 4 | sdr-heif: interval frame-size page: title 7A5h "H.265 10-bit (MOV)" |
| apply | `0x405E2408` | 4 | sdr-heif: interval frame-size page: frame-size ids |
| apply | `0x405E24E0` | 4 | sdr-heif: interval frame-size page: hide the rows of the other tone |
| apply | `0x405E3C54` | 4 | sdr-heif: time-lapse frame-size page 405E3C10: file type source (040006AFh vs 0600055Ch) |
| apply | `0x405E3CB8` | 4 | sdr-heif: time-lapse frame-size page: title node 5DBh = 7A5h "H.265 10-bit (MOV)" |
| apply | `0x405E3D10` | 4 | sdr-heif: time-lapse frame-size page: frame-size ids |
| apply | `0x405E3D50` | 4 | sdr-heif: time-lapse frame-size page: rows of the tone |
| apply | `0x405E3F90` | 4 | sdr-heif: time-lapse movie page 405E3ED0: file type source |
| apply | `0x405E3FC8` | 4 | sdr-heif: time-lapse movie page: icon 128Ch H.265 10-bit (control 2D5Fh) |
| apply | `0x405E4044` | 4 | sdr-heif: time-lapse movie page: frame size source |
| apply | `0x405E5CC8` | 4 | photo-areas: lms_alt_l_hook |
| apply | `0x405E5D68` | 4 | photo-areas: lms_alt_m_hook |
| apply | `0x405E5E08` | 4 | photo-areas: lms_alt_s_hook |
| apply | `0x405E5E98` | 4 | sdr-heif: 2ry slot image size page 405E5C78: title 866h (JPEG basic) or 869h (HEIF basic) |
| apply | `0x405E6990` | 4 | pre-capture RAW recording menu |
| apply | `0x405E69A0` | 4 | pre-capture RAW recording menu |
| apply | `0x405F8F1C` | 4 | sdr-heif: interval frame-size select action: table |
| apply | `0x405F8F60` | 4 | sdr-heif: interval frame-size select action: file type id |
| apply | `0x405F9090` | 4 | sdr-heif: time-lapse frame-size select action 405F903C: table |
| apply | `0x405F90D4` | 4 | sdr-heif: time-lapse frame-size select action: file type id (040006AFh) |
| apply | `0x4061323C` | 4 | sdr-heif: help screen 406131C0, help A12h -> A06h (RAW+HEIF) |
| apply | `0x4061325C` | 4 | sdr-heif: help screen 406131C0, help A05h -> A07h (HEIF+HEIF) |
| apply | `0x4061327C` | 4 | sdr-heif: help 9DFh -> A0Ah "H.265 10-bit" |
| apply | `0x406387C4` | 4 | photo-areas: 0x42b346c8 reader: table low half -> 0x4096bea0 |
| apply | `0x406387C8` | 4 | photo-areas: 0x42b346c8 reader: table high half -> 0x4096bea0 |
| apply | `0x406387D4` | 4 | photo-areas: 0x42b346c8 reader: count 24 -> 48 |
| apply | `0x4063CA34` | 4 | photo-areas: Compare an Uncropped NEF group as FX when publishing the overlay reference |
| apply | `0x4063CAF4` | 4 | photo-areas: Use matching FX geometry for Uncropped NEFs in the overlay picker |
| apply | `0x4063CD10` | 4 | photo-areas: Use matching FX geometry for Uncropped NEFs in the motion blend picker |
| apply | `0x4063D468` | 4 | sdr-heif: playback HLG decision reads the tone class +0x1EF8 (0059 +4) instead of the format class +0x1EF4 |
| apply | `0x4063D4E4` | 4 | sdr-heif: playback HLG decision reads the tone class +0x1EF8 (0059 +4) instead of the format class +0x1EF4 |
| apply | `0x4063F5F8` | 4 | sdr-heif: playback HLG decision reads the tone class +0x1EF8 (0059 +4) instead of the format class +0x1EF4 |
| apply | `0x4064D054` | 4 | prores: playback information: name by the remembered grade |
| apply | `0x4064D718` | 4 | log: 4064D718: c9a98552 -> b lg_pb_label |
| apply | `0x4064D960` | 4 | opengate-nraw: Q3: hook play: mov w9,#0x2d4e: playback detail page, N-RAW codec name |
| apply | `0x4064E86C` | 4 | photo-areas: Uncropped RAW uncrop_draw at 0x4064e86c |
| apply | `0x40651470` | 4 | photo-areas: af_grid_page |
| apply | `0x4065FAA8` | 64 | photo-areas: resize cursor of page 1429 (0x4065faa4): category 0..7 -> group 0x4096c850 + 32 x category; 3, 6, > 7 leave the cursor (stock) |
| apply | `0x4065FB58` | 72 | photo-areas: resize show helper 0x4065FB54: category (> 7 -> 0) -> group 0x4096c750 + 32 x category |
| apply | `0x4065FBF8` | 64 | photo-areas: resize cursor of page 1430 (0x4065fbf4): category 0..7 -> group 0x4096c950 + 32 x category; 3, 6, > 7 leave the cursor (stock) |
| apply | `0x4067E860` | 4 | sdr-heif: thumbnail grids (4, 9, 72) HLG badge reads the entry tone class +0x118 instead of the format class +0x114 |
| apply | `0x406820F4` | 4 | log: 406820F4: bl 403FB4AC -> bl lg_pb_info |
| apply | `0x4068E9B4` | 4 | photo-areas: zoom navigator size 0x4068e95c: table low half -> 0x4096b1e0 |
| apply | `0x4068E9BC` | 4 | photo-areas: zoom navigator size 0x4068e95c: table high half -> 0x4096b1e0 |
| apply | `0x4068E9C4` | 4 | photo-areas: zoom navigator size 0x4068e95c: stride 0x120 -> 0x180 (w10) |
| apply | `0x4068E9D0` | 4 | photo-areas: zoom navigator size 0x4068e95c: stride 0x60 -> 0x80 (w11) |
| apply | `0x4068E9D4` | 4 | photo-areas: zoom navigator size 0x4068e95c: stride 0x30 -> 0x40 (w12) |
| apply | `0x4068E9DC` | 4 | photo-areas: zoom navigator size 0x4068e95c: cmp w24,#2 (cat - 5 < 2) -> cmp w22,#7 (only categories above 7 clamp) |
| apply | `0x4068E9E4` | 4 | photo-areas: zoom navigator size 0x4068e95c: csel x10,xzr,x10,lo -> hi (item = category 0..7) |
| apply | `0x4068EA48` | 4 | photo-areas: zoom navigator size 0x4068e95c: stride 0x120 -> 0x180 (w12) |
| apply | `0x4068EA4C` | 4 | photo-areas: zoom navigator size 0x4068e95c: stride 0x60 -> 0x80 (w13) |
| apply | `0x4068EA54` | 4 | photo-areas: zoom navigator size 0x4068e95c: stride 0x30 -> 0x40 (w11) |
| apply | `0x40693868` | 4 | photo-areas: af_grid_zoom |
| apply | `0x40693B8C` | 4 | photo-areas: 0x42b3c2d8 reader: table low half -> 0x4096c0e0 |
| apply | `0x40693B90` | 4 | photo-areas: 0x42b3c2d8 reader: table high half -> 0x4096c0e0 |
| apply | `0x40693B98` | 4 | photo-areas: 0x42b3c2d8 reader: count 79 -> 103 |
| apply | `0x406AAD0C` | 4 | stars: shared star tier_star_force |
| apply | `0x406C0280` | 4 | opengate-nraw: fx_icon_e2_hook |
| apply | `0x406C0390` | 4 | opengate-nraw: Q3: hook attr: bl 406BCD34: DCF attribute builder, last field (RAW flag); then the tier byte |
| apply | `0x406C196C` | 4 | log: 406C196C: 013d0054 -> b lg_keyclass_hook |
| apply | `0x406C1988` | 4 | log: 406C1988: 3515891a -> b lg_keycount_hook |
| apply | `0x406C1FA4` | 4 | log: 406C1FA4: bl 4127A900 -> bl lg_cc_copy_hook |
| apply | `0x406C1FA8` | 4 | log: 406C1FA8: 68ba0011 -> b lg_cc_next_hook |
| apply | `0x406C2258` | 4 | photo-areas: Uncropped RAW uncrop_capture at 0x406c2258 |
| apply | `0x406C2300` | 4 | sdr-heif: f9_capture_colour |
| apply | `0x406C2304` | 4 | sdr-heif: file colour setter call (bl 0x406BC450) -> bl rt_register: SDR NEF-processing HEIF 1/2; else srgb_register |
| apply | `0x406C2508` | 4 | photo-areas: lms_metadata_hook |
| apply | `0x406C367C` | 4 | sdr-heif: SDR Adobe RGB JPEG embeds Nikon ICC |
| apply | `0x406C92D0` | 4 | photo-areas: Uncropped RAW uncrop_p at 0x406c92d0 |
| apply | `0x406CB384` | 4 | photo-areas: Uncropped RAW uncrop_m at 0x406cb384 |
| apply | `0x406CB788` | 4 | photo-areas: Uncropped RAW uncrop_cold at 0x406cb788 |
| apply | `0x406D05FC` | 4 | log: 406D05FC: a1ffff17 -> b lg_pc_parse_tail |
| apply | `0x406D2C8C` | 4 | opengate-nraw: h14_nctg_height_hook |
| apply | `0x406D2C9C` | 4 | opengate-nraw: nctg_height_hook |
| apply | `0x406D2D00` | 4 | opengate-nraw: Q3: hook label: ldr w8,[x0,#0x1c]: NCTG tag 24h writer, N-RAW case |
| apply | `0x406D2D94` | 4 | log: 406D2D94: e0030032 -> b lg_tag26_tail |
| apply | `0x406D30BC` | 4 | opengate-nraw: Q3: hook link: ldr w8,[x0,#0x1c]: NCTG tag 1015h writer, RAW partner quality class (N-RAW file type) |
| apply | `0x406D3138` | 4 | opengate-nraw: h14_main_height_hook |
| apply | `0x406D3150` | 4 | opengate-nraw: proxy_main_height_hook |
| apply | `0x406D3824` | 4 | opengate-nraw: nctg_crop_e1_hook |
| apply | `0x406D3994` | 4 | log: 406D3994: ff0301d1 -> b lg_pc_write |
| apply | `0x406E5124` | 4 | photo-areas: Uncropped RAW xmp_nef at 0x406e5124 |
| apply | `0x406E5F1C` | 4 | sdr-heif: Exif ColorSpace writer (ldr w9,[x9,#0x2fc]) -> b f2_exif |
| apply | `0x406E7444` | 4 | photo-areas: Uncropped RAW crop_tag_000b at 0x406e7444 |
| apply | `0x406E79E0` | 4 | sdr-heif: NEFInfo 0x11: select calibration by captured tone and ISO |
| apply | `0x406E8988` | 4 | sdr-heif: MakerNote 0x001e writer (ldr w9,[x9,#0x2fc]) -> b f2_cs1e |
| apply | `0x406E8F60` | 4 | sdr-heif: Nikon ISOInfo: use the captured tone for the ISO range |
| apply | `0x406E9BB8` | 4 | photo-areas: Uncropped RAW crop_tag_0045 at 0x406e9bb8 |
| apply | `0x406EA85C` | 4 | sdr-heif: MakerNote 0x0059 writer (ldr w8,[x8,#0x2fc]) -> bl f2_l59 |
| apply | `0x406EA878` | 4 | sdr-heif: 0059 offset 5 retains the format flag independently of SDR tone byte |
| apply | `0x406ED45C` | 4 | photo-areas: Map a DX coordinate AF box into its full-frame NEF Processing output |
| apply | `0x406ED8C4` | 4 | sdr-heif: Nikon ISO limits: use the captured tone |
| apply | `0x4071131C` | 4 | opengate-nraw: playback_begin_hook |
| apply | `0x40711530` | 4 | opengate-nraw: playback_capture_e2_hook |
| apply | `0x4071F5CC` | 4 | log: 4071F5CC: 1f0d0071 -> b lg_keys_gate |
| apply | `0x40722F9C` | 4 | sdr-heif: movie service 40722ED0 mode 2 tone load (ldr w8,[sp,#0x1ec]) -> bl f7_m2tone: file type |
| apply | `0x40722FC0` | 4 | sdr-heif: movie service 40722ED0 mode 1 (time-lapse) tone load -> bl f7_m2tone: file type |
| apply | `0x40723198` | 4 | sdr-heif: movie service 40722ED0 mode 2 tone load (ldr w8,[sp,#0x1ec]) -> bl f7_m2tone |
| apply | `0x407231B8` | 4 | sdr-heif: movie service 40722ED0 mode 1 (time-lapse) tone load -> bl f7_m2tone |
| apply | `0x407232B4` | 4 | sdr-heif: movie service 40722ED0 mode 1 (time-lapse) tone load -> bl f7_m2tone |
| apply | `0x407232E8` | 4 | sdr-heif: movie service 40722ED0 mode 2 tone load (ldr w8,[sp,#0x1ec]) -> bl f7_m2tone |
| apply | `0x40723528` | 4 | sdr-heif: movie service 40722ED0 cached 10-bit setting (ldr w8,[x8]) -> bl f8_depth: out+0x2C 10-bit for file type 3 with SDR HEIF |
| apply | `0x40747E7C` | 4 | log: HDMI 8-bit message id BB2h -> L1 copy (w2) |
| apply | `0x4074C2E8` | 4 | log: HDMI 8-bit message id BB2h -> L1 copy (w3) |
| apply | `0x4078E150` | 4 | opengate-nraw: og_aspect_class_hook |
| apply | `0x4078E1DC` | 4 | opengate-nraw: og_aspect_class_thumb_hook |
| apply | `0x4079029C` | 4 | photo-areas: NEF overlay pair_fit |
| apply | `0x40790350` | 4 | photo-areas: P4: NEF processing (mode 6) display-box aspect fit uses FX 3:2 copy of O for Uncropped L NEFs |
| apply | `0x40790DF4` | 4 | photo-areas: 0x40790bac set A: cmp w0,#3 -> b front cave (5, 7; then A2e cave) |
| apply | `0x40790E3C` | 4 | photo-areas: 0x40790bac set B: cmp w0,#3 -> b front cave (5, 7; then A2e cave) |
| apply | `0x407953D4` | 4 | photo-areas: Uncropped RAW pair_class at 0x407953d4 |
| apply | `0x407953E0` | 4 | photo-areas: Uncropped RAW pair_area at 0x407953e0 |
| apply | `0x40795510` | 4 | photo-areas: Uncropped RAW pair_width at 0x40795510 |
| apply | `0x4079551C` | 4 | photo-areas: Uncropped RAW pair_height at 0x4079551c |
| apply | `0x40795AAC` | 4 | photo-areas: decode-size selection 0x40795a9c: category bound 4 -> 7 (rows 5 and 7 present) |
| apply | `0x40795AB4` | 4 | photo-areas: decode-size selection 0x40795a9c: cmp w0,#2 -> cmp w0,#6 (the stock b.eq then rejects only 6; A2e nop dropped) |
| apply | `0x40795ABC` | 4 | photo-areas: decode-size lookup 0x40795a9c: table low half -> 0x4096b000 |
| apply | `0x40795AC4` | 4 | photo-areas: decode-size lookup 0x40795a9c: table high half -> 0x4096b000 |
| apply | `0x40796358` | 4 | photo-areas: Uncropped RAW pair_class at 0x40796358 |
| apply | `0x40796364` | 4 | photo-areas: Uncropped RAW pair_area at 0x40796364 |
| apply | `0x407963C0` | 4 | photo-areas: Uncropped RAW pair_class at 0x407963c0 |
| apply | `0x407963D4` | 4 | photo-areas: Uncropped RAW pair_area at 0x407963d4 |
| apply | `0x407963E0` | 4 | photo-areas: Uncropped RAW pair_width at 0x407963e0 |
| apply | `0x407963EC` | 4 | photo-areas: Uncropped RAW pair_height at 0x407963ec |
| apply | `0x407964DC` | 4 | photo-areas: Uncropped RAW pair_width at 0x407964dc |
| apply | `0x407964F8` | 4 | photo-areas: Uncropped RAW pair_height at 0x407964f8 |
| apply | `0x40797058` | 4 | pre-capture hook/data 0x637058 |
| apply | `0x40797088` | 4 | opengate-nraw: film_icon_e2_hook |
| apply | `0x407970E8` | 4 | photo-areas: lms_playback_hook |
| apply | `0x40797218` | 4 | pre-capture hook/data 0x637218 |
| apply | `0x407995D0` | 4 | opengate-nraw: Q3: hook codec: bl 407B6958: playback movie block, codec class of the shown file; then the stash word |
| apply | `0x4079F180` | 4 | photo-areas: 0x4079f124 fit: cmp w0,#6; b.eq generic -> b.hs (category 7 takes the generic fit like 6) |
| apply | `0x407A1FD8` | 4 | photo-areas: Uncropped RAW xpan_list_class at 0x407a1fd8 |
| apply | `0x407A2898` | 4 | photo-areas: Uncropped RAW xpan_mode_class at 0x407a2898 |
| apply | `0x407A8154` | 4 | photo-areas: Uncropped RAW uncrop_ui at 0x407a8154 |
| apply | `0x407A831C` | 4 | log: 407A831C: f37b48a9 -> b lg_pb_build |
| apply | `0x407AB6D8` | 4 | sdr-heif: Identify the actual C120 NEF in the single RAW processing reply |
| apply | `0x407ABB98` | 4 | sdr-heif: 3F/0 reply last field (str w0,[x26,#0x114]) -> bl rt_snap: file id and 0059 tone of the retouch page reply |
| apply | `0x407C0B2C` | 4 | photo-areas: Uncropped RAW raw_area_x25_w1 at 0x407c0b2c |
| apply | `0x407C32E0` | 4 | photo-areas: Uncropped RAW stride_req at 0x407c32e0 |
| apply | `0x407C6538` | 4 | photo-areas: Uncropped RAW class_6538 at 0x407c6538 |
| apply | `0x407C66D4` | 4 | sdr-heif: playback request colour, HEIF kinds 5/7 (orr w8,wzr,#3) -> bl f8_pbcs_x20: Adobe RGB file record -> 1 |
| apply | `0x407C6A58` | 4 | photo-areas: Uncropped RAW raw_job_cmd at 0x407c6a58 |
| apply | `0x407C6A60` | 4 | photo-areas: C120 single NEF small_cmd |
| apply | `0x407C6B60` | 4 | photo-areas: Uncropped RAW raw_area_x23_w1 at 0x407c6b60 |
| apply | `0x407C6FE8` | 4 | photo-areas: Uncropped RAW raw_area_x20_w1 at 0x407c6fe8 |
| apply | `0x407C7108` | 4 | photo-areas: Uncropped RAW raw_job_save at 0x407c7108 |
| apply | `0x407C7F18` | 4 | photo-areas: Uncropped RAW class_7f18 at 0x407c7f18 |
| apply | `0x407C8188` | 4 | photo-areas: C120 single NEF small_slot |
| apply | `0x407C81D4` | 4 | photo-areas: C120 single NEF small_plan |
| apply | `0x407C8200` | 4 | photo-areas: C120 single NEF small_read |
| apply | `0x407C8640` | 4 | sdr-heif: playback request colour, HEIF kinds 5/7 (orr w8,wzr,#3) -> bl f8_pbcs_x20: Adobe RGB file record -> 1 |
| apply | `0x407C8F4C` | 4 | photo-areas: Verify requested and returned full-size lossless RAW source and strip length before single retouch |
| apply | `0x407C8F98` | 4 | photo-areas: Clear stale preview flag for full-resolution SDR Trim |
| apply | `0x407C8FEC` | 4 | photo-areas: Single HLG hlg_effect |
| apply | `0x407C93C8` | 4 | sdr-heif: playback request colour, HEIF kinds 5/7 (orr w8,wzr,#3) -> bl f8_pbcs_x26: Adobe RGB file record -> 1 |
| apply | `0x407CA634` | 4 | photo-areas: Single HLG hlg_save |
| apply | `0x407CC8D4` | 4 | photo-areas: Uncropped RAW class_c8d4 at 0x407cc8d4 |
| apply | `0x407CC8E8` | 4 | photo-areas: P3 (Option B): crop completed FX develop plane to shooting area before single-picture retouch effect |
| apply | `0x407CD540` | 4 | photo-areas: playback preview record of area slot 2 (code 3): thumbnail height 256 -> 240 (320x240) |
| apply | `0x407CD554` | 4 | photo-areas: playback preview record of area slot 2 (code 3): small preview width 600 -> 640 (640x480) |
| apply | `0x407CD5F0` | 4 | photo-areas: playback preview record of area slot 2 (code 3): large preview width 1350 -> 1440 (1440x1080) |
| apply | `0x407CF3B8` | 4 | photo-areas: Uncropped RAW exp_hif at 0x407cf3b8 |
| apply | `0x407CF440` | 4 | photo-areas: Uncropped RAW exp_size at 0x407cf440 |
| apply | `0x407CFE14` | 4 | photo-areas: Uncropped RAW op_fe14 at 0x407cfe14 |
| apply | `0x407CFF54` | 4 | photo-areas: Uncropped RAW raw_area_x22_w1 at 0x407cff54 |
| apply | `0x407CFFE4` | 4 | photo-areas: NEF overlay read_a |
| apply | `0x407D0028` | 4 | photo-areas: NEF overlay decode_a |
| apply | `0x407D0060` | 4 | photo-areas: Uncropped RAW op_0060 at 0x407d0060 |
| apply | `0x407D02E8` | 4 | photo-areas: Uncropped RAW raw_area_x23_w1 at 0x407d02e8 |
| apply | `0x407D0380` | 4 | photo-areas: Uncropped RAW op_0380 at 0x407d0380 |
| apply | `0x407D06CC` | 4 | photo-areas: Uncropped RAW raw_area_x21_w1 at 0x407d06cc |
| apply | `0x407D0B20` | 4 | photo-areas: Uncropped RAW op_0b20 at 0x407d0b20 |
| apply | `0x407D0C14` | 4 | photo-areas: Uncropped RAW raw_area_x24_w1 at 0x407d0c14 |
| apply | `0x407D0CA0` | 4 | photo-areas: NEF overlay read_b |
| apply | `0x407D0CD0` | 4 | photo-areas: NEF overlay decode_b |
| apply | `0x407D1170` | 4 | photo-areas: NEF overlay bind_map |
| apply | `0x407D123C` | 4 | photo-areas: NEF overlay develop_a |
| apply | `0x407D1390` | 4 | photo-areas: NEF overlay bind_map |
| apply | `0x407D1458` | 4 | photo-areas: NEF overlay develop_b |
| apply | `0x407D15C0` | 4 | photo-areas: NEF overlay require_both |
| apply | `0x407D18E0` | 4 | photo-areas: Uncropped RAW slot_18e0 at 0x407d18e0 |
| apply | `0x407D19E0` | 4 | photo-areas: P2: separate tight-UV buffer during 15E2 JPEG preview decode when MCU-padded height > visible height |
| apply | `0x407D2598` | 4 | photo-areas: Uncropped RAW raw_area_x21_w1 at 0x407d2598 |
| apply | `0x407D2EA8` | 4 | opengate-nraw: preview_full_page_hook |
| apply | `0x407D46AC` | 4 | photo-areas: Uncropped RAW stride_multi at 0x407d46ac |
| apply | `0x407D56CC` | 4 | photo-areas: Uncropped RAW raw_area_x20_w1 at 0x407d56cc |
| apply | `0x407D5D34` | 4 | photo-areas: Uncropped RAW stride_slot at 0x407d5d34 |
| apply | `0x407D5F9C` | 4 | photo-areas: Uncropped RAW class_5f9c at 0x407d5f9c |
| apply | `0x407D60FC` | 4 | photo-areas: NEF overlay preview_a |
| apply | `0x407D62B8` | 4 | photo-areas: NEF overlay preview_b |
| apply | `0x407D6724` | 4 | photo-areas: Uncropped RAW slot_6724 at 0x407d6724 |
| apply | `0x407D69E4` | 4 | photo-areas: Uncropped RAW class_69e4 at 0x407d69e4 |
| apply | `0x407D7098` | 4 | photo-areas: Uncropped RAW op_7098 at 0x407d7098 |
| apply | `0x407D723C` | 4 | photo-areas: Uncropped RAW raw_area_x21_w1 at 0x407d723c |
| apply | `0x407D7C9C` | 4 | photo-areas: Uncropped RAW op_7c9c at 0x407d7c9c |
| apply | `0x407D7DE0` | 4 | photo-areas: Uncropped RAW raw_area_x21_w1 at 0x407d7de0 |
| apply | `0x407D8408` | 4 | photo-areas: Uncropped RAW class_8408 at 0x407d8408 |
| apply | `0x40841224` | 4 | opengate-nraw: Q3: PTP property read of 05001261h: report Fine as High, Basic as Normal |
| apply | `0x40841274` | 4 | opengate-nraw: Q3: PTP property read of 05001261h: report Fine as High, Basic as Normal |
| apply | `0x4084130C` | 4 | opengate-nraw: Q3: PTP property read of 05001261h: report Fine as High, Basic as Normal |
| apply | `0x4084138C` | 4 | opengate-nraw: Q3: PTP property read of 05001261h: report Fine as High, Basic as Normal |
| apply | `0x40864938` | 4 | pre-capture hook/data 0x704938 |
| apply | `0x4086E908` | 4 | pre-capture hook/data 0x70e908 |
| apply | `0x4086E918` | 4 | pre-capture hook/data 0x70e918 |
| apply | `0x4086E94C` | 4 | pre-capture hook/data 0x70e94c |
| apply | `0x408703E4` | 4 | pre-capture hook/data 0x7103e4 |
| apply | `0x408C0000` | 2160 | opengate-nraw: ten 3:2 rows first (flag column 1), then all 80 factory mappings |
| apply | `0x408C1000` | 1008 | opengate-nraw: private remaining-time records, six low-rate full-height budgets |
| apply | `0x408C2000` | 3960 | opengate-nraw: 90 menu rows, 3:2 first; original 80 row bytes retained |
| apply | `0x408C3000` | 720 | opengate-nraw: 90 row event pointers; 3:2 rows share the events of the same size/rate |
| apply | `0x408C3800` | 484 | opengate-nraw: video file type page: 11 rows, N-RAW 3:2 below N-RAW; help page with the 3:2 heading; rows rebuilt from the composed table (other groups' row edits carried over) |
| apply | `0x408C3A00` | 88 | opengate-nraw: video file type page: row events (3:2 row shares N-RAW events) |
| apply | `0x408C4000` | 2840 | opengate-nraw: N-RAW i-menu source block: the 19 stock choices (active layout) |
| apply | `0x408C5000` | 2840 | opengate-nraw: N-RAW i-menu source block: the 10 3:2 choices (active layout) |
| apply | `0x40951000` | 1336 | opengate-nraw: Q3: Q3 code: sub-page entry/OK, list text, selector, bit rate, label, PTP, GUI get, 1015h class, attribute tier, movie block stash, playback, derived value |
| apply | `0x40953000` | 2112 | opengate-nraw: Q3: Q3 data: Fine/Basic bit-rate record tables, row items, texts |
| apply | `0x40954000` | 176 | opengate-nraw: Q3: N-RAW quality sub-page rows: High, Fine, Normal, Basic |
| apply | `0x409540B0` | 1792 | opengate-nraw: Q3: sub-page transition tables, one per row (stock table, OK action -> new OK) |
| apply | `0x409547B0` | 32 | opengate-nraw: Q3: sub-page transition table pointers |
| apply | `0x409547D0` | 40 | opengate-nraw: Q3: sub-page state callbacks (new entry, stock others) |
| apply | `0x409547F8` | 80 | opengate-nraw: Q3: sub-page page record (stock layout, four rows) |
| apply | `0x40955000` | 3104 | sdr-heif: HEIF capture, conversion, playback and UI code |
| apply | `0x40955C20` | 3240 | sdr-heif: menu data: Tone mode rows (SDR = arrow row), SDR and HLG transition tables (moves -> f6_move, 303h -> f6_touch), pointers, 2Bh callbacks, layout (help box above the bottom bar, button group 198 = File format + OK); sub-page layout (title), 2 rows, 2 option tables (OK -> f5_sub_ok, 68Eh), pointers, callbacks, page record |
| apply | `0x409568D0` | 124 | sdr-heif: heif-capture |
| apply | `0x40956950` | 92 | sdr-heif: heif-srgb |
| apply | `0x40956A00` | 24 | joint E4 and still HEIF menu conditions |
| apply | `0x40956A20` | 184 | sdr-heif: RAW-only interval and time-lapse movie format |
| apply | `0x40956B00` | 472 | sdr-heif: SDR JPEG fallback for high-speed frame capture |
| apply | `0x40956D00` | 264 | sdr-heif: JPEG ICC header writer |
| apply | `0x40957000` | 2016 | opengate-nraw: open-gate copies of the Q3 Fine/Basic record tables (8.3K 30/25/24p: 8268x5512, full-height rates) |
| apply | `0x40960000` | 32576 | opengate-nraw: D3 core, D4 policy/menu/time/icon, D5/D6 display, D7 cancel (unreferenced), Q3 joins, E1 file type, i menu and icons; anamorphic: open-gate view_commit_hook, snapshot +0x1B8: bl 411871AC -> bl ap_window_hook; anamorphic: open-gate og_leave_display_hook: bl 411871AC -> bl ap_window_hook; anamorphic: paused movie page, end of C3 full-page static preview hooks: b 407D2EAC -> b ap_preview_tail |
| apply | `0x40968000` | 2096 | framing-fixes: 3:2 AF geometry, playback fit, AF points |
| apply | `0x40969000` | 896 | photo-areas: 4:3 parameter blocks (kind 0/1 of 0x410622d4 and 0x410627f4) |
| apply | `0x40969400` | 36 | photo-areas: cave_a: photo LCD live-view size of area 2 = 1152x864 (0x41067078 tail) |
| apply | `0x40969440` | 36 | photo-areas: cave_b: photo EVF live-view size of area 2 = 1136x852 (0x410670f8 tail) |
| apply | `0x40969480` | 64 | photo-areas: box rule set A cave: category 2 (4:3) box w = floor(4H/3) & 0xfff0, h = H (like 5:4) |
| apply | `0x409694C0` | 64 | photo-areas: box rule set B cave: category 2 (4:3) box w = floor(4H/3) & 0xfff0, h = H (like 5:4) |
| apply | `0x40969580` | 184 | photo-areas: cave_points43v2: 41186ABC, then x0/x1 of each rect + D[-58, -72, -58] when 0x219E == 2, 0x218C != 1, idx 0, +8 = 0, layout <= 2 |
| apply | `0x40969700` | 227 | photo-areas: icon 0x5a0 (1-bit 46x36) PNG 4:3 in the loader-copied cave (227 bytes) |
| apply | `0x40969800` | 12 | photo-areas: cave_max43: custom wide-area maximum for area 2 = 25x17 (largest size with a 4:3 grid record) |
| apply | `0x40969840` | 196 | photo-areas: cave_corner43v2: 41186FE4 into a stack temporary; x0 + [6, 8, 6], x1 + [-122, -152, -122] (layouts 0..2) when 0x219E == 2, 0x218C != 1, idx 0, +8 = 0; one 64-bit store to the output |
| apply | `0x40969920` | 124 | photo-areas: cave_geom43: 41065194 type-1 case for area 2 = stock 1:1 case with 4:3 display values (EVF 1136x852, LCD 1152x864, side pad 72); sensor fields as FX |
| apply | `0x4096A000` | 52 | photo-areas: ratio classifier cave: r > 91 -> 6 (65:24), r > 75 -> 5 (2.39:1), else the stock chain |
| apply | `0x4096A040` | 44 | photo-areas: lcd live-view size front cave: areas 3/6 -> [(1296, 542), (1296, 478)], else A2c cave 0x40969400 |
| apply | `0x4096A070` | 44 | photo-areas: evf live-view size front cave: areas 3/6 -> [(1280, 536), (1280, 472)], else A2c cave 0x40969440 |
| apply | `0x4096A0A0` | 120 | photo-areas: geometry 41065194 case for area 3 (2.39:1) = stock 16:9 case with LCD (1296, 542), EVF (1280, 536), top pad 161, rows 3 |
| apply | `0x4096A120` | 120 | photo-areas: geometry 41065194 case for area 6 (65:24) = stock 16:9 case with LCD (1296, 478), EVF (1280, 472), top pad 193, rows 3 |
| apply | `0x4096A1A0` | 12 | photo-areas: custom wide-area maximum for area 3 = 29x11 (largest size with a 2.39:1 grid record) |
| apply | `0x4096A1B0` | 12 | photo-areas: custom wide-area maximum for area 6 = 29x9 (largest size with a 65:24 grid record) |
| apply | `0x4096A1C0` | 256 | photo-areas: corner box front cave: areas 3/6 (0x219E), photo, idx 0, layout <= 2: y0/y1 + D + k*cell / D - k*cell {3: {'D': [-128, -158, -128], 'k': 3, 'y0': [-20, -26, -20], 'y1': [-236, -290, -236]}, 6: {'D': [-154, -190, -154], 'k': 4, 'y0': [-10, -14, -10], 'y1': [-298, -366, -298]}}; else A2h cave |
| apply | `0x4096A2C0` | 284 | photo-areas: lit points front cave: areas 3/6, photo: 41186ABC then y0/y1 of each rect + D (idx 0, +8 = 0, layout <= 2); else A2h points cave |
| apply | `0x4096A800` | 464 | photo-areas: C-low formula and photo AF coordinate transforms for 2.39, 4:3 and XPan |
| apply | `0x4096B000` | 128 | photo-areas: playback decode-size table 0x440e3a78 moved to 0x4096b000: rows 0..4 as before, 5 (65:24) [(2304, 848), (1920, 712), (1280, 472), (960, 352)], 7 (2.39:1) [(2304, 968), (1920, 800), (1280, 536), (960, 400)] |
| apply | `0x4096B080` | 76 | photo-areas: box rule set A front cave: categories 5 (65:24) and 7 (2.39:1) -> w = W, h = W x H/W (floor), else A2e cave 0x40969480 |
| apply | `0x4096B100` | 76 | photo-areas: box rule set B front cave: categories 5 (65:24) and 7 (2.39:1) -> w = W, h = W x H/W (floor), else A2e cave 0x409694c0 |
| apply | `0x4096B180` | 12 | photo-areas: preview record (thumb) of slot 3 (2.39:1): 320x132 |
| apply | `0x4096B190` | 12 | photo-areas: preview record (thumb) of slot 6 (65:24): 320x116 |
| apply | `0x4096B1A0` | 12 | photo-areas: preview record (small) of slot 3 (2.39:1): 640x264 |
| apply | `0x4096B1B0` | 12 | photo-areas: preview record (small) of slot 6 (65:24): 640x236 |
| apply | `0x4096B1C0` | 12 | photo-areas: preview record (large) of slot 3 (2.39:1): 1920x800 |
| apply | `0x4096B1D0` | 12 | photo-areas: preview record (large) of slot 6 (65:24): 1920x708 |
| apply | `0x4096B1E0` | 768 | photo-areas: zoom navigator box table 0x42b3be18 moved to 0x4096b1e0, 8 items per group (5 = 65:24, 6 = item 0, 7 = 2.39:1) |
| apply | `0x4096B4E0` | 1056 | photo-areas: resize page 1429 row table (24 rows): stock 0..11, then 4:3 / 65:24 / 2.39:1 rows (labels 3251..3262, items 0x29fd, 0x2ecb, 0x3903, 0x3995, 0x3b9d, 0x3ba6, 0x3bb1, 0x3bb3, 0x3bbc, 0x3bc1, 0x3cc3, 0x3ccc) as copies of the 3:2 rows |
| apply | `0x4096B900` | 192 | photo-areas: resize page 1429 event-table pointers (new rows: the 3:2 row of the same value) |
| apply | `0x4096B9C0` | 1056 | photo-areas: resize page 1430 row table (24 rows): stock 0..11, then 4:3 / 65:24 / 2.39:1 rows (labels 3251..3262, items 0x3ccd, 0x3f29, 0x3f2a, 0x40b7, 0x41fa, 0x43c7, 0x4437, 0x4439, 0x4451, 0x4463, 0x4464, 0x44dd) as copies of the 3:2 rows |
| apply | `0x4096BDE0` | 192 | photo-areas: resize page 1430 event-table pointers (new rows: the 3:2 row of the same value) |
| apply | `0x4096BEA0` | 576 | photo-areas: resize item -> (value, set) table 0x42b346c8 moved to 0x4096bea0 with the 24 new items |
| apply | `0x4096C0E0` | 1648 | photo-areas: disabled-row item -> handler table 0x42b3c2d8 moved to 0x4096c0e0 with the 24 new items (handler of their 3:2 row) |
| apply | `0x4096C750` | 256 | photo-areas: resize show groups by category 0..7 (0, 3, 6: 3:2; 1: 16:9; 4: 1:1; 2: 4:3; 5: 65:24; 7: 2.39:1) |
| apply | `0x4096C850` | 256 | photo-areas: resize cursor groups of page 1429 by category 0..7 ((value, item) x 4; 3, 6 unused) |
| apply | `0x4096C950` | 256 | photo-areas: resize cursor groups of page 1430 by category 0..7 ((value, item) x 4; 3, 6 unused) |
| apply | `0x4096D000` | 308 | photo-areas: A12 page 1068 row table (7 rows): FX, DX, 4:3 (3137), 1:1, 16:9, 2.39:1 (3138, item 0x2c35), 65:24 (3139, item 0x2c37) |
| apply | `0x4096D140` | 16 | photo-areas: A12 OK cave: choose image area row value 3 (as stock 0x405E6A10 with w1 = 3) |
| apply | `0x4096D150` | 576 | photo-areas: A12 event table of the value-3 row: 16:9 row table 0x43E30FE0 with OK 0x286/0x28B/0x2AE -> 0x4096d140 |
| apply | `0x4096D390` | 16 | photo-areas: A12 OK cave: choose image area row value 6 (as stock 0x405E6A10 with w1 = 6) |
| apply | `0x4096D3A0` | 576 | photo-areas: A12 event table of the value-6 row: 16:9 row table 0x43E30FE0 with OK 0x286/0x28B/0x2AE -> 0x4096d390 |
| apply | `0x4096D5E0` | 56 | photo-areas: A12 page 1068 per-row event-table pointers (rows 0..4 stock, rows 5/6 new) |
| apply | `0x4096D620` | 100 | photo-areas: A12 cave_grey: stock 16:9 grey call, then rows 0x2be9 / 0x2c35 / 0x2c37 greyed by restriction code 0x1a (as 1:1) |
| apply | `0x4096E000` | 400 | photo-areas: localized image sizes and native playback size rules |
| apply | `0x40970000` | 3200 | anamorphic: AP4 code (ap4_hooks.S); framing-fixes: 3:2 AF point cells |
| apply | `0x40971000` | 8192 | photo-areas: Uncropped RAW: geometry helpers, descriptor wrappers, menu row handlers |
| apply | `0x40973000` | 680 | photo-areas: Uncropped RAW: page 1067 rows (FX/DX area, DX crop alert, Uncropped RAW), the new row event table (OK -> rawfx_ok) and the row event pointers |
| apply | `0x40974000` | 5832 | anamorphic: submenu tables: layout (stock N-RAW, title 3153), 8 rows, 8 option tables (OK -> ap_sub_ok_hook), their pointers, B6h callbacks, page record, row 12 transition table |
| apply | `0x40980000` | 248 | shared bank and refresh code |
| apply | `0x40980F00` | 40 | shared feature mask and row callbacks |
| apply | `0x40990000` | 130664 | pixelshift: P1 PS3 code and read-only tables (merge, NEF decoder, NEFX writer, native adapter) |
| apply | `0x409D8000` | 968 | pixelshift: PS11 AF kernel |
| apply | `0x409D9000` | 3616 | photo-areas: Uncropped RAW shooting-screen marks: menu / live view / i menu / f2 hooks, pair tables and the 64 mark columns of the Fn + dial strip |
| apply | `0x409DA000` | 2520 | pixelshift: P5 private progress events; P6 submenu page (layout, rows, row tables, page record) |
| apply | `0x409EC800` | 1156 | pixelshift: P7 PS11 review copy of the progress layout (title resource 2 -> "Last merge result") |
| apply | `0x409F0000` | 46824 | pre-capture code |
| apply | `0x409FC000` | 5728 | sdr-heif: NEF processing HEIF: SDR job test, develop format, colour labels, encoder/container colour by the job, settings page rows (ADL, colour space, Picture Control), per-picture Picture Control and ADL in multiple NEF processing; snapshot at 0x40B73F00 stays zero (private RAM) |
| apply | `0x409FDF00` | 8 | sdr-heif: NEF processing HEIF: settings-page source snapshot, private RAM A10173F00 (written at run time only; zero in the package) |
| apply | `0x409FF000` | 436 | pre-capture RAW recording menu |
| apply | `0x40A00000` | 316 | prores: code: sub-page entry, OK, refresh wrapper, value texts |
| apply | `0x40A0013C` | 1228 | prores: code and tables: hardware type, bit-rate table, container label, playback check, shooting and playback display names |
| apply | `0x40A01000` | 272 | prores: sub-page layout (stock N-RAW quality layout, new title id) |
| apply | `0x40A01110` | 176 | prores: sub-page rows: four options |
| apply | `0x40A011C0` | 1792 | prores: sub-page transition tables, one per row |
| apply | `0x40A018C0` | 32 | prores: sub-page transition table pointers |
| apply | `0x40A018E0` | 40 | prores: sub-page state callbacks |
| apply | `0x40A01908` | 80 | prores: sub-page page record |
| apply | `0x40A10000` | 2048 | h265: H.265 code and mode tables |
| apply | `0x40A11000` | 3436 | photo-areas: NEF pair verification, development and common preview field |
| apply | `0x40A11F80` | 24 | photo-areas: Overlay first preview dimensions and key |
| apply | `0x40A12000` | 7336 | h265: menu data: submenu layout, 11 x 5 rows, 5 option tables (OK -> tier_ok_hook), pointers, 17Dh callbacks, 11 page records; row 45 transition table; 45-row video menu table (new row at index 10) and pointers |
| apply | `0x40A20000` | 14752 | stars: derived H.265 plain icon PNGs |
| apply | `0x40A30000` | 1980 | shared final video menu rows |
| apply | `0x40A31000` | 360 | shared final video menu transition pointers |
| apply | `0x40A40F00` | 16 | stars: native H.265 and ProRes OK actions |
| apply | `0x40A41000` | 1676 | stars: combined star code and icon maps |
| apply | `0x40A50000` | 193732 | shared selected-feature strings |
| apply | `0x40A80000` | 470016 | shared 36 language offset tables |
| apply | `0x40AF4000` | 28 | photo-areas: class table 0xa02a947dc moved to 0x40af4000 with classes 5 (2.39:1) (640, 264), 6 (65:24) (640, 236) |
| apply | `0x40AF401C` | 28 | photo-areas: class table 0xa02a947f0 moved to 0x40af401c with classes 5 (2.39:1) (320, 132), 6 (65:24) (320, 116) |
| apply | `0x40AF4038` | 28 | photo-areas: class table 0xa02a94804 moved to 0x40af4038 with classes 5 (2.39:1) (1920, 800), 6 (65:24) (1920, 708) |
| apply | `0x40AF4054` | 28 | photo-areas: class table 0xa02a94818 moved to 0x40af4054 with classes 5 (2.39:1) (160, 66), 6 (65:24) (160, 58) |
| apply | `0x40AF4070` | 28 | photo-areas: class table 0xa02a94c1c moved to 0x40af4070 with classes 5 (2.39:1) (3840, 1604), 6 (65:24) (3840, 1416) |
| apply | `0x40AF408C` | 84 | photo-areas: preview JPEG capacity table 0xa02a24c0c moved to 0x40af408c: classes 5 [110080, 55296, 27648], 6 [98304, 49152, 24576] |
| apply | `0x40AF40E0` | 84 | photo-areas: preview JPEG capacity table 0xa02a24c48 moved to 0x40af40e0: classes 5 [998400, 499200, 249856], 6 [883712, 441856, 221184] |
| apply | `0x40AF4134` | 84 | photo-areas: preview JPEG capacity table 0xa02a24c84 moved to 0x40af4134: classes 5 [27648, 13824, 7168], 6 [24576, 12288, 6144] / XPan HIF small preview and buffer reservation |
| apply | `0x40AF4188` | 672 | photo-areas: live-view window table 0x44b7fd68 moved to 0x40af4188: 12 layouts x 7 classes, stride 0x38 |
| apply | `0x40AF4428` | 672 | photo-areas: live-view window table 0x44b7ff48 moved to 0x40af4428: 12 layouts x 7 classes, stride 0x38 |
| apply | `0x40AF46D0` | 376 | photo-areas: area 3 (2.39:1) parameter block k0 (0x178 bytes) |
| apply | `0x40AF4850` | 376 | photo-areas: area 3 (2.39:1) parameter block k1 (0x178 bytes) / single-arm geometry / crop metadata / single-arm geometry / crop metadata / single-arm geometry / crop metadata / single-arm geometry / crop metadata |
| apply | `0x40AF49D0` | 56 | photo-areas: area 3 (2.39:1) parameter block s0 (0x38 bytes) |
| apply | `0x40AF4A10` | 56 | photo-areas: area 3 (2.39:1) parameter block s1 (0x38 bytes) / single-arm geometry / crop metadata / single-arm geometry / crop metadata / single-arm geometry / crop metadata |
| apply | `0x40AF4A50` | 376 | photo-areas: area 6 (65:24) parameter block k0 (0x178 bytes) |
| apply | `0x40AF4BD0` | 376 | photo-areas: area 6 (65:24) parameter block k1 (0x178 bytes) |
| apply | `0x40AF4D50` | 56 | photo-areas: area 6 (65:24) parameter block s0 (0x38 bytes) |
| apply | `0x40AF4D90` | 56 | photo-areas: area 6 (65:24) parameter block s1 (0x38 bytes) |
| apply | `0x40AF5040` | 56 | photo-areas: C-low descriptor for every quality |
| apply | `0x40AF5200` | 44 | photo-areas: XPan HIF small preview and buffer reservation |
| apply | `0x40AF5400` | 308 | photo-areas: quick crop controls |
| apply | `0x40AF5540` | 56 | photo-areas: quick crop controls |
| apply | `0x40AF5580` | 544 | photo-areas: quick crop controls |
| apply | `0x40AF5800` | 1464 | photo-areas: quick crop controls / Uncropped RAW marks: quick icon column published by marks_col_live (then 0x404437a0) |
| apply | `0x40AF6000` | 512 | photo-areas: quick crop controls / Uncropped RAW marks: quick icon column published by marks_col_451374 (then 0x40451374) / Uncropped RAW marks: quick icon column published by marks_col_48cd58 (then 0x4048cd58) / Uncropped RAW marks: quick icon column published by marks_col_49acb4 (then 0x4049acb4) |
| apply | `0x40AF6800` | 1824 | photo-areas: quick crop controls |
| apply | `0x40AF7000` | 8192 | photo-areas: quick crop controls |
| apply | `0x40AF9400` | 2288 | photo-areas: HLG uncropped NEF full development and completion check |
| apply | `0x40AF9F80` | 24 | photo-areas: HLG in-flight job and completion latch |
| apply | `0x40B00000` | 2728 | log: Log code: three-choice recording and per-clip playback |
| apply | `0x40B08000` | 7936 | log: L1 colour tables (unchanged): RGB, NLG, M2 row, M1 base, Cpxs for S-Log3 (1) and Log3G10 (2); S-Log3 customcolor |
| apply | `0x40B0A000` | 768 | log: view assist: matrix / curve-B pointer tables of S-Log3 and Log3G10, 4 matrices, 4 curves (l2-data.json) |
| apply | `0x40B0B000` | 7740 | photo-areas: Retouch preview geometry and Uncropped single-picture retouch fixes |
| apply | `0x40B0D000` | 24 | photo-areas: Trim active request, command and member |
| apply | `0x40B0D020` | 1436 | photo-areas: C120 NEF processing dimensions, visible window and S output |
| apply | `0x40B0D800` | 216 | photo-areas: Trim source dimensions and indices |
| apply | `0x40B0D900` | 1080 | photo-areas: Trim per-source maximum boxes, two orientations |
| apply | `0x40B10000` | 3336 | log: submenu tables: layout (stock N-RAW, title "Log settings"), 3 rows, 3 option tables (OK -> lg_sub_ok_hook), their pointers, B5h callbacks, page record, Log row transition table |
| apply | `0x40B11000` | 29184 | photo-areas: Playback and focus zoom AF grids for 4:3, 2.39 and XPan |
| apply | `0x40B20000` | 149928 | log: icon table: stock 6242 entries + 4 L2 icons (6242..6245) + end record |
| apply | `0x40B45000` | 84 | photo-areas: A12 icon accessor hook for 0x4032dc64: numbers 0x7110..0x712d -> A12 records, else the displaced "mov x9, #0xcd58" and b 0x4032dc68 / fall through to video icons |
| apply | `0x40B45080` | 72 | photo-areas: A12 icon accessor hook for 0x4032dd34: numbers 0x7110..0x712d -> A12 records, else the displaced "mov x8, #0xcd58" and b 0x4032dd38 / fall through to video icons |
| apply | `0x40B45100` | 8 | photo-areas: A12 playback icon case area 3: mov w1,#0x7114; b 0x4064e86c |
| apply | `0x40B45108` | 8 | photo-areas: A12 playback icon case area 6: mov w1,#0x7115; b 0x4064e86c |
| apply | `0x40B45120` | 18 | photo-areas: A12 "Choose image area" value icon table u16[9] by value 0..8 |
| apply | `0x40B45140` | 192 | photo-areas: A12 icon records 0x7110..0x711b (u16 flags 100h, u16 0, u32 bytes, u64 PNG) |
| apply | `0x40B45200` | 9088 | photo-areas: A12 icon PNGs (2.39 / XPan / DX / 4:3 / 16:9 / 1:1 for menu 36x36, LV 36x32, playback 28x28, the playback Uncropped RAW marks, and the shooting-screen marks menu 36x36 / LV 36x32 / f2 72x36; wide.json eb12f6d7a630) |
| apply | `0x40B47580` | 288 | photo-areas: A12 icon records 0x711c..0x712d (shooting-screen Uncropped RAW marks; u16 flags 100h, u16 0, u32 bytes, u64 PNG) |
| apply | `0x40B48000` | 2256 | log: L2 icon PNGs: S-Log3 and Log3G10 fill/outline (icons/make_icons.py) |
| apply | `0x40C96DA0` | 4 | sdr-heif: HEVCSTL receiver 40C96D80 (ldr x0,[x19,#0x28]) -> bl rt_recv: E+24 into its frame +8 |
| apply | `0x40C98DD4` | 4 | sdr-heif: encoder template (2,1) (mov x1,#0xdd90) -> b rt_tmpl: by the sent job colour; else f2_tmpl |
| apply | `0x40CB9D8C` | 4 | sdr-heif: conversion-record copy (mov x8,#0x5b14) -> b rt_rec: job M from the STGRSZ stack; else f7_rec |
| apply | `0x40CCE6E0` | 4 | sdr-heif: HEIF header parser after the thmb loop (mov x22,#0xd70d) -> bl f7_small: empty small slot <- item 8194 if small |
| apply | `0x40CCF368` | 4 | sdr-heif: HEIF item builder nclx call (bl 0x40C977A0) -> bl rt_nclx: job M from the header stack; else f2_nclx |
| apply | `0x40CCF440` | 4 | sdr-heif: colr call (bl 0x40CD343C) -> bl rt_colr; else f5_colr |
| apply | `0x40CCFBB8` | 4 | sdr-heif: iref thmb of 8194 (bl 0x40CD44C4) -> bl rt_thmb; else f8_thmb |
| apply | `0x40CD3E84` | 4 | sdr-heif: ipma writer call (bl 0x40CD3A60) -> bl rt_ipma: job M from the serialiser stack; else f7_ipma |
| apply | `0x40CD4974` | 32 | sdr-heif: HEIF colr parser 40CD48A0 |
| apply | `0x40CE9ACC` | 4 | prores: playback: accept apch, apcn, apcs, apco and remember the grade |
| apply | `0x40CED8EC` | 4 | opengate-nraw: proxy_sps_e4_hook |
| apply | `0x40CEE4D0` | 4 | prores: sample-description writer: FourCC and encoder name by the stored choice |
| apply | `0x40CEEF10` | 4 | opengate-nraw: writer_close_hook |
| apply | `0x40D09384` | 4 | log: 40D09384: e2031faa -> bl lg_keys_close |
| apply | `0x40D1E5F4` | 4 | prores: bit-rate lookup: table by the stored choice |
| apply | `0x40D1E60C` | 4 | opengate-nraw: Q3: hook rate: add x1,sp,#4: RAW branch of the movie bit-rate record lookup |
| apply | `0x40D1E614` | 4 | opengate-nraw: remaining_table_hook |
| apply | `0x40D1E650` | 4 | opengate-nraw: RAW bit-rate record join -> tier_table_hook |
| apply | `0x40D1E664` | 4 | opengate-nraw: record_hook |
| apply | `0x40D1EB88` | 4 | prores: record service: type from the stored choice |
| apply | `0x40D1EB90` | 4 | prores: record service: accept types 0..3 (cmp w8,#4) |
| apply | `0x40D424F0` | 4 | pre-capture hook/data 0xbe24f0 |
| apply | `0x40D49044` | 4 | pre-capture hook/data 0xbe9044 |
| apply | `0x40D497E0` | 4 | photo-areas: quick crop controls |
| apply | `0x40DB3304` | 4 | photo-areas: A14 AF window caller 40DB2C3C, w9: preserve preview classes 1..6, else 0 |
| apply | `0x40DB5614` | 4 | photo-areas: A14 AF sensor-plane caller 40DB55C4, w9: preserve preview classes 1..6, else 0 |
| apply | `0x40E81E08` | 4 | sdr-heif: HEVCSTL sender 40E81DCC (add x8,x21,#0x50) -> bl rt_send: job colour into message E+24 |
| apply | `0x40E8DB88` | 4 | opengate-nraw: Q3: hook selector: ldr w9,[x8,#0x398]: Tenc rate selector, N-RAW quality of the image info |
| apply | `0x40E8DBAC` | 4 | opengate-nraw: rate_hook |
| apply | `0x40E8DD14` | 4 | pre-capture hook/data 0xd2dd14 |
| apply | `0x40E99798` | 4 | pre-capture hook/data 0xd39798 |
| apply | `0x40E997C8` | 4 | pre-capture hook/data 0xd397c8 |
| apply | `0x40EA3638` | 4 | pre-capture hook/data 0xd43638 |
| apply | `0x40EA43A8` | 4 | sdr-heif: Use the captured movie packing for the video buffer |
| apply | `0x40EA58D4` | 4 | photo-areas: C120 single NEF small_output |
| apply | `0x40EA597C` | 4 | sdr-heif: job setup M+0x4d4 store (str w9,[x10,#0x4d4]) -> bl rt_hlgcs: HLG NEF to HEIF keeps colour space 0 |
| apply | `0x40EA7ED0` | 4 | sdr-heif: develop HLG external retouch sources with the stock curve before the effect is selected; otherwise f6_dev |
| apply | `0x40EA9048` | 4 | pre-capture hook/data 0xd49048 |
| apply | `0x40EA915C` | 12 | pre-capture hook/data 0xd4915c |
| apply | `0x40EA9BBC` | 4 | photo-areas: Latch failed SFLT completion |
| apply | `0x40EA9C0C` | 4 | photo-areas: Retain SFLT job beside LR in existing 16-byte frame |
| apply | `0x40EA9C28` | 4 | photo-areas: Retain SFLT job beside LR in existing 16-byte frame |
| apply | `0x40EA9FAC` | 4 | pre-capture hook/data 0xd49fac |
| apply | `0x40EAA4EC` | 4 | photo-areas: Single HLG hlg_submit |
| apply | `0x40EAA4F0` | 4 | photo-areas: Latch failed MIPU completion |
| apply | `0x40EAA6D0` | 4 | sdr-heif: Use the captured movie packing for the video buffer |
| apply | `0x40EAA864` | 4 | sdr-heif: Use the captured movie packing for the video buffer |
| apply | `0x40EAD184` | 4 | sdr-heif: time-lapse movie request builder 40EACFC8 frame mode (csinc w8,w25,wzr,eq) -> bl f8_mvmode: SDR HEIF frames mode 1 (601->709) |
| apply | `0x40EAD6E0` | 4 | sdr-heif: interval movie request builder 40EAD4B0 frame mode (csinc w8,w25,wzr,eq) -> bl f8_mvmode: SDR HEIF frames mode 1 (601->709) |
| apply | `0x40EAE514` | 4 | photo-areas: Single HLG hlg_transfer_fail |
| apply | `0x40EAE564` | 4 | photo-areas: Single HLG hlg_transfer_fail |
| apply | `0x40EAEB60` | 4 | pre-capture hook/data 0xd4eb60 |
| apply | `0x40EAEEEC` | 4 | pre-capture hook/data 0xd4eeec |
| apply | `0x40EAEF10` | 4 | pre-capture hook/data 0xd4ef10 |
| apply | `0x40EB4EC0` | 4 | photo-areas: Latch final transfer timeout |
| apply | `0x40EB4F20` | 4 | photo-areas: Latch intermediate transfer timeout |
| apply | `0x40EC4640` | 4 | pre-capture hook/data 0xd64640 |
| apply | `0x40EC6A8C` | 4 | pre-capture hook/data 0xd66a8c |
| apply | `0x40EC78D0` | 4 | log: 40EC78D0: ee820114 -> b lg_lv_clear |
| apply | `0x40EC8D10` | 4 | photo-areas: Uncropped RAW desc_shot at 0x40ec8d10 |
| apply | `0x40EC8D24` | 4 | sdr-heif: snapshot M+0x2fc store (str w8,[x19,#0x2fc]) -> bl f2_snap (F6: time-lapse frames excluded) |
| apply | `0x40EC8D28` | 4 | sdr-heif: srgb_shutter |
| apply | `0x40ED04A8` | 4 | sdr-heif: movie file-type selector call in 40ED0310 -> bl f8_ftype: interval and time-lapse movies HLG family with SDR HEIF |
| apply | `0x40ED0D7C` | 4 | sdr-heif: f9_movie_info |
| apply | `0x40ED1590` | 4 | sdr-heif: movie file-type selector call in 40ED0E70 -> bl f8_ftype: interval and time-lapse movies HLG family with SDR HEIF |
| apply | `0x40F24E08` | 4 | pre-capture hook/data 0xdc4e08 |
| apply | `0x40F25C50` | 4 | opengate-nraw: menu_capture_cache_hook |
| apply | `0x40F2870C` | 4 | anamorphic: LV snapshot 40F28488: per-frame copy of the display object bl 4127A900 -> bl ap_frame_hook |
| apply | `0x40F28924` | 4 | opengate-nraw: af_class1_hook |
| apply | `0x40F302F8` | 4 | opengate-nraw: af_local_area_hook |
| apply | `0x40F32E34` | 4 | opengate-nraw: display_class_hook |
| apply | `0x40F32E58` | 4 | anamorphic: stock LV recompute 40F30108, first display: bl 411871AC -> bl ap_window_hook |
| apply | `0x40F32E74` | 4 | opengate-nraw: display_place_hook |
| apply | `0x40F349BC` | 4 | opengate-nraw: af_custom_grid_hook |
| apply | `0x40F34A48` | 4 | opengate-nraw: af_grid_hook |
| apply | `0x40F350E8` | 4 | opengate-nraw: af_class2_hook |
| apply | `0x40F35148` | 4 | opengate-nraw: display_class_hook |
| apply | `0x40F35174` | 4 | anamorphic: stock LV rebuild 40F35040, first display: bl 411871AC -> bl ap_window_hook |
| apply | `0x40F35190` | 4 | opengate-nraw: display_place_hook |
| apply | `0x40F35FD0` | 4 | photo-areas: A14 LV display category, w8: preserve preview classes 1..6, else 0 |
| apply | `0x40F38EA8` | 4 | opengate-nraw: Q3: hook derived_snapshot: bl 41012CF0: normalize only the capture capability snapshot after its complete table read |
| apply | `0x40F3E78C` | 4 | opengate-nraw: Q3: hook derived_update: str w0,[x19,#0x378]: normalize the capture snapshot single-item update for 05001261h |
| apply | `0x40F6F9E8` | 4 | pre-capture hook/data 0xe0f9e8 |
| apply | `0x40F6FE90` | 4 | pre-capture hook/data 0xe0fe90 |
| apply | `0x40F6FF38` | 4 | pre-capture hook/data 0xe0ff38 |
| apply | `0x40F7938C` | 4 | opengate-nraw: configuration_e4_hook |
| apply | `0x40F7A08C` | 4 | opengate-nraw: view_commit_e1_hook |
| apply | `0x40F88A68` | 4 | pre-capture hook/data 0xe28a68 |
| apply | `0x40F96C90` | 4 | pre-capture hook/data 0xe36c90 |
| apply | `0x40F98C4C` | 4 | pre-capture hook/data 0xe38c4c |
| apply | `0x40F9A0B4` | 4 | pre-capture hook/data 0xe3a0b4 |
| apply | `0x41014B1C` | 4 | pre-capture hook/data 0xeb4b1c |
| apply | `0x41015D6C` | 4 | opengate-nraw: setting_normal_e1_hook |
| apply | `0x41015F80` | 4 | opengate-nraw: setting_bank_normal_e2_hook |
| apply | `0x410162C4` | 4 | sdr-heif: per-item bank copy 410161F0, type 3/7/9 case (ldp x10,x8,[sp]) -> b f5_bank |
| apply | `0x410162EC` | 4 | shared menu-bank copy dispatcher |
| apply | `0x41016804` | 4 | sdr-heif: per-item current reset 41016760, type-9 case (ldr w9,[x1]) -> b f5_rcur |
| apply | `0x41016940` | 4 | sdr-heif: per-item bank reset 41016888, type-9 case (ldr w8,[x1]) -> b f5_rbank |
| apply | `0x41045854` | 12 | photo-areas: preview capacity getter 0x41045854: table 0xa02a24c0c -> 0x40af408c |
| apply | `0x41045874` | 12 | photo-areas: preview capacity getter 0x41045874: table 0xa02a24c48 -> 0x40af40e0 |
| apply | `0x41045894` | 12 | photo-areas: preview capacity getter 0x41045894: table 0xa02a24c84 -> 0x40af4134 |
| apply | `0x41047448` | 4 | pre-capture hook/data 0xee7448 |
| apply | `0x4104762C` | 4 | pre-capture hook/data 0xee762c |
| apply | `0x41047710` | 4 | pre-capture hook/data 0xee7710 |
| apply | `0x4104778C` | 4 | pre-capture hook/data 0xee778c |
| apply | `0x41048A58` | 4 | photo-areas: Uncropped RAW raw_area_param at 0x41048a58 |
| apply | `0x41048AD4` | 4 | photo-areas: Uncropped RAW raw_area_param at 0x41048ad4 |
| apply | `0x41048E1C` | 4 | pre-capture hook/data 0xee8e1c |
| apply | `0x4104908C` | 4 | photo-areas: Uncropped RAW raw_area_x19_w0 at 0x4104908c |
| apply | `0x4104DF14` | 4 | pre-capture hook/data 0xeedf14 |
| apply | `0x4104DF38` | 4 | pre-capture hook/data 0xeedf38 |
| apply | `0x41053674` | 4 | sdr-heif: develop-source builder 41053348 format load (ldr w8,[x1,#0x2fc]) -> bl rt_devfmt: NEF processing of a non-HLG NEF to HEIF develops as SDR (JPEG input) |
| apply | `0x41055AC0` | 4 | opengate-nraw: af_geometry_hook; framing-fixes: 3:2 AF planes |
| apply | `0x41055B38` | 4 | opengate-nraw: af_forward_hook; framing-fixes: 3:2 AF forward |
| apply | `0x41055B3C` | 4 | photo-areas: af_photo_xpan_height |
| apply | `0x41055B64` | 4 | photo-areas: crop_tracking_from_sensor |
| apply | `0x41055B74` | 4 | photo-areas: af_photo_43_width |
| apply | `0x410567DC` | 4 | opengate-nraw: af_geometry_hook; framing-fixes: 3:2 AF planes |
| apply | `0x4105693C` | 4 | opengate-nraw: af_inverse_hook; framing-fixes: 3:2 AF inverse |
| apply | `0x41056978` | 4 | photo-areas: crop_tracking_to_sensor |
| apply | `0x41059858` | 4 | photo-areas: Uncropped RAW desc_entry at 0x41059858 |
| apply | `0x41059D18` | 4 | photo-areas: ratio classifier 0x41059d04: cmp w8,#0x3b -> b cave (classes 5, 6 before 16:9) |
| apply | `0x4105BCE0` | 4 | pre-capture hook/data 0xefbce0 |
| apply | `0x4105C6EC` | 4 | photo-areas: C120 single NEF small_reduce |
| apply | `0x4105C704` | 4 | photo-areas: Uncropped RAW raw_area_x1_w0 at 0x4105c704 |
| apply | `0x4105C724` | 4 | photo-areas: Uncropped RAW raw_area_x1_w1 at 0x4105c724 |
| apply | `0x4105D2A4` | 4 | photo-areas: C120 single NEF small_raw |
| apply | `0x4105D2B4` | 4 | photo-areas: Uncropped RAW raw_area_x1_w1 at 0x4105d2b4 |
| apply | `0x4105D40C` | 4 | pre-capture hook/data 0xefd40c |
| apply | `0x4105D480` | 4 | photo-areas: Uncropped RAW sflt_quarter at 0x4105d480 |
| apply | `0x4105D484` | 4 | photo-areas: C120 single NEF small_plane4 |
| apply | `0x4105D5CC` | 4 | photo-areas: Uncropped RAW sflt_eighth at 0x4105d5cc |
| apply | `0x4105D5D0` | 4 | photo-areas: C120 single NEF small_plane8 |
| apply | `0x4105D664` | 4 | pre-capture hook/data 0xefd664 |
| apply | `0x4105DBA8` | 4 | pre-capture hook/data 0xefdba8 |
| apply | `0x4105DCF8` | 4 | photo-areas: C120 single NEF small_visible |
| apply | `0x4105DD3C` | 4 | photo-areas: Uncropped RAW raw_area_x20_w0 at 0x4105dd3c |
| apply | `0x4105DD60` | 4 | photo-areas: Uncropped RAW raw_area_x20_w1 at 0x4105dd60 |
| apply | `0x4105DD70` | 4 | photo-areas: C120 single NEF small_origin |
| apply | `0x4105DE90` | 4 | photo-areas: Uncropped RAW raw_area_x20_w1 at 0x4105de90 |
| apply | `0x4105EFFC` | 4 | photo-areas: Uncropped RAW raw_area_x1_w1 at 0x4105effc |
| apply | `0x4105F164` | 4 | photo-areas: C120 single NEF small_second_preview |
| apply | `0x4105F26C` | 4 | photo-areas: C120 single NEF small_second |
| apply | `0x4105F9E8` | 4 | photo-areas: XPan HIF small preview and buffer reservation |
| apply | `0x4105FE58` | 4 | opengate-nraw: display_size_hook |
| apply | `0x41060678` | 8 | photo-areas: XPan HIF small preview and buffer reservation |
| apply | `0x41060724` | 8 | photo-areas: XPan HIF small preview and buffer reservation |
| apply | `0x410619D8` | 16 | photo-areas: class getter 0x410619d8: table 0xa02a947dc -> 0x40af4000 |
| apply | `0x410619F0` | 16 | photo-areas: class getter 0x410619f0: table 0xa02a947f0 -> 0x40af401c |
| apply | `0x41061A08` | 16 | photo-areas: class getter 0x41061a08: table 0xa02a94804 -> 0x40af4038 |
| apply | `0x41061A20` | 16 | photo-areas: class getter 0x41061a20: table 0xa02a94818 -> 0x40af4054 |
| apply | `0x41062070` | 8 | opengate-nraw: half_plan_e1_hook |
| apply | `0x41062100` | 4 | opengate-nraw: plan_height_hook |
| apply | `0x41062148` | 4 | opengate-nraw: og_front_e4_hook |
| apply | `0x41062268` | 4 | opengate-nraw: frontend_block_hook |
| apply | `0x41063CE4` | 4 | pre-capture hook/data 0xf03ce4 |
| apply | `0x41064FA4` | 4 | opengate-nraw: coordinate_family_hook |
| apply | `0x41065194` | 4 | opengate-nraw: h14_coordinates_e4_hook |
| apply | `0x4106578C` | 4 | opengate-nraw: half_size_hook |
| apply | `0x410658D0` | 4 | opengate-nraw: size_hook |
| apply | `0x410665F0` | 4 | opengate-nraw: half_extent_hook |
| apply | `0x410666F8` | 4 | opengate-nraw: h14_readout_e4_hook |
| apply | `0x41066978` | 4 | opengate-nraw: raw_source_e4_hook |
| apply | `0x41066A10` | 4 | opengate-nraw: h14_inner_e4_hook |
| apply | `0x41066A98` | 4 | opengate-nraw: inner_hook |
| apply | `0x41066AA8` | 4 | opengate-nraw: h14_active_e4_hook |
| apply | `0x41066ADC` | 4 | photo-areas: 0x41066aa8 photo readout window: area mask 0x111 -> 0x15d (areas 2, 3, 6 on the FX readout) |
| apply | `0x410670E4` | 4 | photo-areas: 0x41067078: b.ne 0x41067080 -> b lcd front cave (areas 3/6, then A2c cave_a) |
| apply | `0x410671C0` | 4 | photo-areas: 0x410670f8: b.ne 0x4106711c -> b evf front cave (areas 3/6, then A2c cave_b) |
| apply | `0x41067274` | 4 | opengate-nraw: h14_route_hook |
| apply | `0x410A58E4` | 4 | opengate-nraw: h14_frame_height_hook |
| apply | `0x410A590C` | 4 | opengate-nraw: nrmt_hook |
| apply | `0x410A6C88` | 4 | opengate-nraw: h14_crop_hook |
| apply | `0x410A6D0C` | 4 | opengate-nraw: crop_hook |
| apply | `0x410B7C64` | 4 | photo-areas: C-low formula dispatch |
| apply | `0x410E71F8` | 4 | pre-capture hook/data 0xf871f8 |
| apply | `0x41116010` | 4 | log: 41116010: 0e00e0f2 -> b lg_m1_hook |
| apply | `0x41116CB4` | 4 | log: 41116CB4: 0b250b9b -> b lg_m2_hook |
| apply | `0x4111A198` | 4 | log: 4111A198: 75a24039 -> b lg_cpxs_hook |
| apply | `0x4111A508` | 4 | log: 4111A508: 0800e0f2 -> b lg_rgb_hook |
| apply | `0x4111A6D4` | 4 | log: 4111A6D4: 2129029b -> b lg_nlg_hook |
| apply | `0x4117185C` | 4 | opengate-nraw: driver_hook |
| apply | `0x4117190C` | 4 | opengate-nraw: driver_class2_e4_hook |
| apply | `0x41184DE8` | 4 | opengate-nraw: boot_reset_e1_hook |
| apply | `0x41186CA4` | 4 | photo-areas: GUI lit points 41186C68: bl 41186ABC -> bl points front cave (then A2h cave) |
| apply | `0x411871B0` | 16 | photo-areas: live-view window lookup 0x411871ac: table addresses -> 0x40af4188 (flag set) / 0x40af4428 (clear) |
| apply | `0x411871D4` | 4 | photo-areas: live-view window lookup 0x411871ac: layout stride 0x28 -> 0x38 (7 classes) |
| apply | `0x42AE72B4` | 4 | photo-areas: LV image-area icon table 0x42ae72a0[5] (GUI 0x2507 = 5 = area 3): 0 -> 2.39 icon |
| apply | `0x42AE72BC` | 4 | photo-areas: LV image-area icon table 0x42ae72a0[7] (0x2507 = 7 = area 6; stock padding): 0 -> 65:24 icon |
| apply | `0x42AEA178` | 8 | pre-capture RAW recording menu |
| apply | `0x42AF6460` | 8 | pre-capture RAW recording menu |
| apply | `0x42B01EF8` | 8 | photo-areas: quick crop controls |
| apply | `0x42B022A8` | 8 | photo-areas: quick crop controls |
| apply | `0x42B02658` | 8 | photo-areas: quick crop controls |
| apply | `0x42B03098` | 8 | opengate-nraw: N-RAW selected-row availability -> active table |
| apply | `0x42B1FAB4` | 4 | prores: Video file type page, value-to-string table: entry of value 4 |
| apply | `0x42B352A8` | 8 | photo-areas: playback image-area icon jump table 0x42b35290[3] (area 3 files): 0x4064e8d4 -> 0x40b45100 |
| apply | `0x42B352C8` | 8 | photo-areas: playback image-area icon jump table 0x42b35290[7] (area 6 files): 0x4064e798 -> 0x40b45108 |
| apply | `0x42EDFBD5` | 233 | photo-areas: icon 0x59f (1-bit 42x36) PNG 5:4 -> 4:3 in place, 233 -> 230 bytes (tail zero) |
| apply | `0x42F2219C` | 305 | photo-areas: icon 0x84a (live view 36x32) PNG 5:4 -> 4:3 in place, 305 -> 287 bytes (tail zero) |
| apply | `0x42FC9C14` | 314 | photo-areas: icon 0xd22 (menu 36x36) PNG 5:4 -> 4:3 in place, 314 -> 295 bytes (tail zero) |
| apply | `0x430E7A41` | 254 | photo-areas: icon 0x13c8 (playback 28x28) PNG 5:4 -> 4:3 in place, 254 -> 229 bytes (tail zero) |
| apply | `0x431E1DBC` | 4 | photo-areas: icon 0x59f resource record: size 233 -> 230 |
| apply | `0x431E1DD4` | 20 | photo-areas: icon 0x5a0 resource record: size 223 -> 227, ptr 0x42edfcbe -> 0x40969700 |
| apply | `0x431E5DC4` | 4 | photo-areas: icon 0x84a resource record: size 305 -> 287 |
| apply | `0x431ED204` | 4 | photo-areas: icon 0xd22 resource record: size 314 -> 295 |
| apply | `0x431F7194` | 4 | photo-areas: icon 0x13c8 resource record: size 254 -> 229 |
| apply | `0x4327C5A0` | 8 | shared language directory 0 |
| apply | `0x4327C5A8` | 8 | shared language directory 1 |
| apply | `0x4327C5B0` | 8 | shared language directory 2 |
| apply | `0x4327C5B8` | 8 | shared language directory 3 |
| apply | `0x4327C5C0` | 8 | shared language directory 4 |
| apply | `0x4327C5C8` | 8 | shared language directory 5 |
| apply | `0x4327C5D0` | 8 | shared language directory 6 |
| apply | `0x4327C5D8` | 8 | shared language directory 7 |
| apply | `0x4327C5E0` | 8 | shared language directory 8 |
| apply | `0x4327C5E8` | 8 | shared language directory 9 |
| apply | `0x4327C5F0` | 8 | shared language directory 10 |
| apply | `0x4327C5F8` | 8 | shared language directory 11 |
| apply | `0x4327C600` | 8 | shared language directory 12 |
| apply | `0x4327C608` | 8 | shared language directory 13 |
| apply | `0x4327C610` | 8 | shared language directory 14 |
| apply | `0x4327C618` | 8 | shared language directory 15 |
| apply | `0x4327C620` | 8 | shared language directory 16 |
| apply | `0x4327C628` | 8 | shared language directory 17 |
| apply | `0x4327C630` | 8 | shared language directory 18 |
| apply | `0x4327C638` | 8 | shared language directory 19 |
| apply | `0x4327C640` | 8 | shared language directory 20 |
| apply | `0x4327C648` | 8 | shared language directory 21 |
| apply | `0x4327C650` | 8 | shared language directory 22 |
| apply | `0x4327C658` | 8 | shared language directory 23 |
| apply | `0x4327C660` | 8 | shared language directory 24 |
| apply | `0x4327C668` | 8 | shared language directory 25 |
| apply | `0x4327C670` | 8 | shared language directory 26 |
| apply | `0x4327C678` | 8 | shared language directory 27 |
| apply | `0x4327C680` | 8 | shared language directory 28 |
| apply | `0x4327C688` | 8 | shared language directory 29 |
| apply | `0x4327C690` | 8 | shared language directory 30 |
| apply | `0x4327C698` | 8 | shared language directory 31 |
| apply | `0x4327C6A0` | 8 | shared language directory 32 |
| apply | `0x4327C6A8` | 8 | shared language directory 33 |
| apply | `0x4327C6B0` | 8 | shared language directory 34 |
| apply | `0x4327C6B8` | 8 | shared language directory 35 |
| apply | `0x43292FF2` | 26 | prores: ProRes 422 family in video file-type help |
| apply | `0x432C4B64` | 54 | prores: ProRes 422 family in video file-type help |
| apply | `0x43307796` | 54 | prores: ProRes 422 family in video file-type help |
| apply | `0x4334EBE6` | 42 | prores: ProRes 422 family in video file-type help |
| apply | `0x4339210E` | 56 | prores: ProRes 422 family in video file-type help |
| apply | `0x433D5786` | 54 | prores: ProRes 422 family in video file-type help |
| apply | `0x43413A52` | 44 | prores: ProRes 422 family in video file-type help |
| apply | `0x43453346` | 56 | prores: ProRes 422 family in video file-type help |
| apply | `0x43472B9E` | 34 | prores: ProRes 422 family in video file-type help |
| apply | `0x43488270` | 26 | prores: ProRes 422 family in video file-type help |
| apply | `0x434A3832` | 34 | prores: ProRes 422 family in video file-type help |
| apply | `0x434DAA16` | 54 | prores: ProRes 422 family in video file-type help |
| apply | `0x43511DA8` | 54 | prores: ProRes 422 family in video file-type help |
| apply | `0x4354C590` | 54 | prores: ProRes 422 family in video file-type help |
| apply | `0x4358DFBE` | 48 | prores: ProRes 422 family in video file-type help |
| apply | `0x435CF91E` | 46 | prores: ProRes 422 family in video file-type help |
| apply | `0x4360D086` | 50 | prores: ProRes 422 family in video file-type help |
| apply | `0x4364A0DE` | 54 | prores: ProRes 422 family in video file-type help |
| apply | `0x4368531A` | 56 | prores: ProRes 422 family in video file-type help |
| apply | `0x436C455E` | 42 | prores: ProRes 422 family in video file-type help |
| apply | `0x43700F96` | 54 | prores: ProRes 422 family in video file-type help |
| apply | `0x43740744` | 44 | prores: ProRes 422 family in video file-type help |
| apply | `0x43784FDE` | 54 | prores: ProRes 422 family in video file-type help |
| apply | `0x437C823A` | 48 | prores: ProRes 422 family in video file-type help |
| apply | `0x43808DFA` | 46 | prores: ProRes 422 family in video file-type help |
| apply | `0x4382EECC` | 26 | prores: ProRes 422 family in video file-type help |
| apply | `0x4384C934` | 26 | prores: ProRes 422 family in video file-type help |
| apply | `0x4387F2FC` | 54 | prores: ProRes 422 family in video file-type help |
| apply | `0x438A3D6E` | 26 | prores: ProRes 422 family in video file-type help |
| apply | `0x438C17DA` | 26 | prores: ProRes 422 family in video file-type help |
| apply | `0x438DF246` | 26 | prores: ProRes 422 family in video file-type help |
| apply | `0x438FCCB2` | 26 | prores: ProRes 422 family in video file-type help |
| apply | `0x43936B60` | 46 | prores: ProRes 422 family in video file-type help |
| apply | `0x439774AC` | 44 | prores: ProRes 422 family in video file-type help |
| apply | `0x439B08CC` | 54 | prores: ProRes 422 family in video file-type help |
| apply | `0x439D3E18` | 26 | prores: ProRes 422 family in video file-type help |
| apply | `0x43A18350` | 16 | photo-areas: quick crop controls |
| apply | `0x43A18890` | 16 | photo-areas: quick crop controls |
| apply | `0x43A1D418` | 8 | photo-areas: quick crop controls |
| apply | `0x43A1E830` | 8 | opengate-nraw: N-RAW i-menu option set -> active {pointer, count} |
| apply | `0x43A1E838` | 8 | opengate-nraw: N-RAW i-menu descriptor -> im_dial_hook |
| apply | `0x43A1E840` | 8 | opengate-nraw: N-RAW i-menu descriptor -> im_grid_hook |
| apply | `0x43A1E848` | 8 | opengate-nraw: N-RAW i-menu descriptor -> im_selected_hook |
| apply | `0x43A1E858` | 8 | opengate-nraw: N-RAW i-menu descriptor -> im_cancel_hook |
| apply | `0x43A20150` | 16 | photo-areas: quick crop controls |
| apply | `0x43C06AD8` | 4 | prores: Video file type page, option row at 0x3aa6ad8: label id |
| apply | `0x43C06B04` | 4 | prores: Video file type page, option row at 0x3aa6b04: label id |
| apply | `0x43C06E64` | 396 | log: tone page 495: N-Log rows labelled "Log", help 9AC/9AD -> L1 copies |
| apply | `0x43C2A650` | 1472 | prores: transition table of the reused row: enter the new state instead of the file type page |
| apply | `0x43DCFF4C` | 44 | pixelshift: P3 photo menu row 45 (item 0x2C13): PS3 label and help; PS11 no value column (as row 46) |
| apply | `0x43DD2AE4` | 4 | photo-areas: page 1068 row 2 label: 0x43a "Disable" -> 0x784 "4:3" |
| apply | `0x43DD2AF4` | 4 | photo-areas: page 1068 row 2 flags 0x101000 -> 0x101001 (as the other rows) |
| apply | `0x43DD2AF8` | 4 | photo-areas: menu page 1068 row 2 (4:3, item 2be9): icon 0xffff -> 0xd22 (4:3 after the PNG swap) |
| apply | `0x43E27BE0` | 32 | pixelshift: P3 item 0x2C13 OK transition 0x286 -> psm_menu_action, target 0x1d (submenu) |
| apply | `0x43E27C00` | 32 | pixelshift: P3 item 0x2C13 OK transition 0x28b -> psm_menu_action, target 0x1d (submenu) |
| apply | `0x43E27C60` | 32 | pixelshift: P3 item 0x2C13 OK transition 0x29f -> psm_menu_action, target 0x1d (submenu) |
| apply | `0x43E27CA0` | 32 | pixelshift: P3 item 0x2C13 OK transition 0x2ae -> psm_menu_action, target 0x1d (submenu) |
| apply | `0x44004818` | 4 | photo-areas: area code table 0x44004810 slot 3: 1 -> 7 (FX 16:9; full width) |
| apply | `0x44004824` | 4 | photo-areas: area code table 0x44004810 slot 6: 9 -> 7 (FX 16:9; full width) |
| apply | `0x440C7B58` | 8 | stars: NCTG 24h: tier_star_nctg |
| apply | `0x440C7B60` | 8 | stars: NCTG 24h: tier_star_nctg |
| apply | `0x440C7B68` | 8 | stars: NCTG 24h: tier_hq_nctg |
| apply | `0x440CA83C` | 4 | photo-areas: crop factor pair (area 3): 12 -> 11 (FX diagonal / 36x15.07 diagonal) |
| apply | `0x440CA854` | 4 | photo-areas: crop factor pair (area 6): 30 -> 11 (FX diagonal / 36x13.29 diagonal) |
| apply | `0x440E3400` | 12 | photo-areas: playback ratio table 0x440e3398 r 104..115: 6 -> 7 (2.39:1) |
| apply | `0x440E3A98` | 16 | photo-areas: playback decode-size table 0x440e3a78 row 2 (category 2, 4:3): zero -> 2304x1728, 1920x1440, 1280x960, 960x720 |
| apply | `0x440E4F84` | 4 | photo-areas: playback pan table 0x440e4f70[5] (category 5 = 65:24): 0.375 (8:3) -> 0.369186 |
| apply | `0x440E92C8` | 8 | photo-areas: preview record jump table 0x440e92c0 [1] (slot 3): 0x407cd568 -> 0x4096b1a0 |
| apply | `0x440E92E0` | 8 | photo-areas: preview record jump table 0x440e92c0 [4] (slot 6): 0x407cd364 -> 0x4096b1b0 |
| apply | `0x440E9300` | 8 | photo-areas: preview record jump table 0x440e92f8 [1] (slot 3): 0x407cd568 -> 0x4096b180 |
| apply | `0x440E9318` | 8 | photo-areas: preview record jump table 0x440e92f8 [4] (slot 6): 0x407cd32c -> 0x4096b190 |
| apply | `0x440E9348` | 8 | photo-areas: preview record jump table 0x440e9330 [3] (slot 3): 0x407cd5e8 -> 0x4096b1c0 |
| apply | `0x440E9360` | 8 | photo-areas: preview record jump table 0x440e9330 [6] (slot 6): 0x407cd5cc -> 0x4096b1d0 |
| apply | `0x44B7FD80` | 8 | photo-areas: LV window table 0x44b7fd68 layout 0 category 3 (4:3): (0,0,0,0) -> (58, 0, 968, 682) |
| apply | `0x44B7FDA8` | 8 | photo-areas: LV window table 0x44b7fd68 layout 1 category 3 (4:3): (0,0,0,0) -> (72, 54, 1208, 906) |
| apply | `0x44B7FDD0` | 8 | photo-areas: LV window table 0x44b7fd68 layout 2 category 3 (4:3): (0,0,0,0) -> (186, 138, 1096, 820) |
| apply | `0x44B7FDF8` | 8 | photo-areas: LV window table 0x44b7fd68 layout 3 category 3 (4:3): (0,0,0,0) -> (456, 0, 7800, 5504) |
| apply | `0x44B7FE20` | 8 | photo-areas: LV window table 0x44b7fd68 layout 4 category 3 (4:3): (0,0,0,0) -> (90, 0, 630, 480) |
| apply | `0x44B7FE48` | 8 | photo-areas: LV window table 0x44b7fd68 layout 5 category 3 (4:3): (0,0,0,0) -> (160, 0, 1120, 720) |
| apply | `0x44B7FE70` | 8 | photo-areas: LV window table 0x44b7fd68 layout 6 category 3 (4:3): (0,0,0,0) -> (240, 0, 1680, 1080) |
| apply | `0x44B7FE98` | 8 | photo-areas: LV window table 0x44b7fd68 layout 7 category 3 (4:3): (0,0,0,0) -> (480, 0, 3360, 2160) |
| apply | `0x44B7FEC0` | 8 | photo-areas: LV window table 0x44b7fd68 layout 8 category 3 (4:3): (0,0,0,0) -> (960, 0, 6720, 4320) |
| apply | `0x44B7FEE8` | 8 | photo-areas: LV window table 0x44b7fd68 layout 9 category 3 (4:3): (0,0,0,0) -> (58, 0, 968, 682) |
| apply | `0x44B7FF10` | 8 | photo-areas: LV window table 0x44b7fd68 layout 10 category 3 (4:3): (0,0,0,0) -> (36, 0, 604, 426) |
| apply | `0x44B7FF38` | 8 | photo-areas: LV window table 0x44b7fd68 layout 11 category 3 (4:3): (0,0,0,0) -> (18, 0, 304, 214) |
| apply | `0x44B7FF60` | 8 | photo-areas: LV window table 0x44b7ff48 layout 0 category 3 (4:3): (0,0,0,0) -> (58, 0, 968, 682) |
| apply | `0x44B7FF88` | 8 | photo-areas: LV window table 0x44b7ff48 layout 1 category 3 (4:3): (0,0,0,0) -> (72, 54, 1208, 906) |
| apply | `0x44B7FFB0` | 8 | photo-areas: LV window table 0x44b7ff48 layout 2 category 3 (4:3): (0,0,0,0) -> (186, 138, 1096, 820) |
| apply | `0x44B7FFD8` | 8 | photo-areas: LV window table 0x44b7ff48 layout 3 category 3 (4:3): (0,0,0,0) -> (456, 0, 7800, 5504) |
| apply | `0x44B80000` | 8 | photo-areas: LV window table 0x44b7ff48 layout 4 category 3 (4:3): (0,0,0,0) -> (90, 0, 630, 480) |
| apply | `0x44B80028` | 8 | photo-areas: LV window table 0x44b7ff48 layout 5 category 3 (4:3): (0,0,0,0) -> (160, 0, 1120, 720) |
| apply | `0x44B80050` | 8 | photo-areas: LV window table 0x44b7ff48 layout 6 category 3 (4:3): (0,0,0,0) -> (240, 0, 1680, 1080) |
| apply | `0x44B80078` | 8 | photo-areas: LV window table 0x44b7ff48 layout 7 category 3 (4:3): (0,0,0,0) -> (480, 0, 3360, 2160) |
| apply | `0x44B800A0` | 8 | photo-areas: LV window table 0x44b7ff48 layout 8 category 3 (4:3): (0,0,0,0) -> (960, 0, 6720, 4320) |
| apply | `0x44B800C8` | 8 | photo-areas: LV window table 0x44b7ff48 layout 9 category 3 (4:3): (0,0,0,0) -> (58, 0, 968, 682) |
| apply | `0x44B800F0` | 8 | photo-areas: LV window table 0x44b7ff48 layout 10 category 3 (4:3): (0,0,0,0) -> (36, 0, 604, 426) |
| apply | `0x44B80118` | 8 | photo-areas: LV window table 0x44b7ff48 layout 11 category 3 (4:3): (0,0,0,0) -> (18, 0, 304, 214) |
| apply | `0x44CBA778` | 16 | photo-areas: quick crop controls |
| apply | `0x44CBA788` | 16 | photo-areas: quick crop controls |
| apply | `0x44CBA798` | 16 | photo-areas: quick crop controls |
| apply | `0x44CBA7A8` | 16 | photo-areas: quick crop controls |
| apply | `0x44CBA7B8` | 16 | photo-areas: quick crop controls |
| apply | `0x44CBA7C8` | 16 | photo-areas: quick crop controls |
| apply | `0x44CBA7D8` | 16 | photo-areas: quick crop controls |
| apply | `0x44CC0838` | 16 | photo-areas: quick crop controls |
| apply | `0x44CC0848` | 16 | photo-areas: quick crop controls |
| apply | `0x44CC0858` | 16 | photo-areas: quick crop controls |
| apply | `0x44CC0868` | 16 | photo-areas: quick crop controls |
| apply | `0x44CC0878` | 16 | photo-areas: quick crop controls |
| apply | `0x44CC0888` | 16 | photo-areas: quick crop controls |
| apply | `0x44CC0898` | 16 | photo-areas: quick crop controls |
| apply | `0x44CCE0A8` | 16 | photo-areas: quick crop controls |
| apply | `0x44CCE0B8` | 16 | photo-areas: quick crop controls |
| apply | `0x44CCE0C8` | 16 | photo-areas: quick crop controls |
| apply | `0x44CCE0D8` | 16 | photo-areas: quick crop controls |
| apply | `0x44CCE0E8` | 16 | photo-areas: quick crop controls |
| apply | `0x44CCE0F8` | 16 | photo-areas: quick crop controls |
| apply | `0x44CCE108` | 16 | photo-areas: quick crop controls |
| apply | `0x44CE1018` | 16 | photo-areas: quick crop controls |
| apply | `0x44CF5110` | 16 | opengate-nraw: N-RAW i-menu title selectors -> active |
| apply | `0x44CF5320` | 16 | opengate-nraw: N-RAW i-menu cell selectors -> active |
| apply | `0x44CF5358` | 16 | opengate-nraw: N-RAW i-menu cell selectors -> active |
| apply | `0x44CF5390` | 16 | opengate-nraw: N-RAW i-menu cell selectors -> active |
| apply | `0x44CF53C8` | 16 | opengate-nraw: N-RAW i-menu cell selectors -> active |
| apply | `0x44CF5400` | 16 | opengate-nraw: N-RAW i-menu cell selectors -> active |
| apply | `0x44CF5438` | 16 | opengate-nraw: N-RAW i-menu cell selectors -> active |
| apply | `0x44CF5470` | 16 | opengate-nraw: N-RAW i-menu cell selectors -> active |
| apply | `0x44CF54A8` | 16 | opengate-nraw: N-RAW i-menu cell selectors -> active |
| apply | `0x44CF54E0` | 16 | opengate-nraw: N-RAW i-menu cell selectors -> active |
| apply | `0x44CF5518` | 16 | opengate-nraw: N-RAW i-menu cell selectors -> active |
| apply | `0x44CF5550` | 16 | opengate-nraw: N-RAW i-menu cell selectors -> active |
| apply | `0x44CF5588` | 16 | opengate-nraw: N-RAW i-menu cell selectors -> active |
| apply | `0x44CF55C0` | 16 | opengate-nraw: N-RAW i-menu cell selectors -> active |
| apply | `0x44CF55F8` | 16 | opengate-nraw: N-RAW i-menu cell selectors -> active |
| apply | `0x44CF5630` | 16 | opengate-nraw: N-RAW i-menu cell selectors -> active |
| apply | `0x44CF5668` | 16 | opengate-nraw: N-RAW i-menu cell selectors -> active |
| apply | `0x44CF56A0` | 16 | opengate-nraw: N-RAW i-menu cell selectors -> active |
| apply | `0x44CF56D8` | 16 | opengate-nraw: N-RAW i-menu cell selectors -> active |
| apply | `0x44CF5710` | 16 | opengate-nraw: N-RAW i-menu cell selectors -> active |
| apply | `0x44CF5748` | 16 | opengate-nraw: N-RAW i-menu cell selectors -> active |
| apply | `0x44CF5780` | 16 | opengate-nraw: N-RAW i-menu cell selectors -> active |
| apply | `0x44CF57B8` | 16 | opengate-nraw: N-RAW i-menu cell selectors -> active |
| apply | `0x44CF57F0` | 16 | opengate-nraw: N-RAW i-menu cell selectors -> active |
| apply | `0x44CF5828` | 16 | opengate-nraw: N-RAW i-menu cell selectors -> active |
| apply | `0x44CF5860` | 16 | opengate-nraw: N-RAW i-menu cell selectors -> active |
| apply | `0x44CF5898` | 16 | opengate-nraw: N-RAW i-menu cell selectors -> active |
| apply | `0x44CF58D0` | 16 | opengate-nraw: N-RAW i-menu cell selectors -> active |
| apply | `0x44CF5908` | 16 | opengate-nraw: N-RAW i-menu cell selectors -> active |
| apply | `0x44CF5940` | 16 | opengate-nraw: N-RAW i-menu cell selectors -> active |
| apply | `0x44CF5978` | 16 | opengate-nraw: N-RAW i-menu cell selectors -> active |
| apply | `0x44CF59B0` | 16 | opengate-nraw: N-RAW i-menu cell selectors -> active |
| apply | `0x44CF59E8` | 16 | opengate-nraw: N-RAW i-menu cell selectors -> active |
| apply | `0x44CF5A20` | 16 | opengate-nraw: N-RAW i-menu cell selectors -> active |
| apply | `0x44CF5A58` | 16 | opengate-nraw: N-RAW i-menu cell selectors -> active |
| apply | `0x44CF5A90` | 16 | opengate-nraw: N-RAW i-menu cell selectors -> active |
| apply | `0x44CF5AC8` | 16 | opengate-nraw: N-RAW i-menu cell selectors -> active |
| apply | `0x44CF5B00` | 16 | opengate-nraw: N-RAW i-menu cell selectors -> active |
| apply | `0x44CF5B38` | 16 | opengate-nraw: N-RAW i-menu cell selectors -> active |
| apply | `0x44D03C40` | 16 | photo-areas: quick crop controls |
| apply | `0x44D11770` | 16 | opengate-nraw: N-RAW i-menu title selectors -> active |
| apply | `0x44D117B8` | 16 | opengate-nraw: N-RAW i-menu cell selectors -> active |
| apply | `0x44D117F0` | 16 | opengate-nraw: N-RAW i-menu cell selectors -> active |
| apply | `0x44D11828` | 16 | opengate-nraw: N-RAW i-menu cell selectors -> active |
| apply | `0x44D11860` | 16 | opengate-nraw: N-RAW i-menu cell selectors -> active |
| apply | `0x44D11898` | 16 | opengate-nraw: N-RAW i-menu cell selectors -> active |
| apply | `0x44D118D0` | 16 | opengate-nraw: N-RAW i-menu cell selectors -> active |
| apply | `0x44D11908` | 16 | opengate-nraw: N-RAW i-menu cell selectors -> active |
| apply | `0x44D11940` | 16 | opengate-nraw: N-RAW i-menu cell selectors -> active |
| apply | `0x44D11978` | 16 | opengate-nraw: N-RAW i-menu cell selectors -> active |
| apply | `0x44D119B0` | 16 | opengate-nraw: N-RAW i-menu cell selectors -> active |
| apply | `0x44D119E8` | 16 | opengate-nraw: N-RAW i-menu cell selectors -> active |
| apply | `0x44D11A20` | 16 | opengate-nraw: N-RAW i-menu cell selectors -> active |
| apply | `0x44D11A58` | 16 | opengate-nraw: N-RAW i-menu cell selectors -> active |
| apply | `0x44D11A90` | 16 | opengate-nraw: N-RAW i-menu cell selectors -> active |
| apply | `0x44D11AC8` | 16 | opengate-nraw: N-RAW i-menu cell selectors -> active |
| apply | `0x44D11B00` | 16 | opengate-nraw: N-RAW i-menu cell selectors -> active |
| apply | `0x44D11B38` | 16 | opengate-nraw: N-RAW i-menu cell selectors -> active |
| apply | `0x44D11B70` | 16 | opengate-nraw: N-RAW i-menu cell selectors -> active |
| apply | `0x44D11BA8` | 16 | opengate-nraw: N-RAW i-menu cell selectors -> active |
| apply | `0x44D11BE0` | 16 | opengate-nraw: N-RAW i-menu cell selectors -> active |
| apply | `0x44D11C18` | 16 | opengate-nraw: N-RAW i-menu cell selectors -> active |
| apply | `0x44D11C50` | 16 | opengate-nraw: N-RAW i-menu cell selectors -> active |
| apply | `0x44D11C88` | 16 | opengate-nraw: N-RAW i-menu cell selectors -> active |
| apply | `0x44D11CC0` | 16 | opengate-nraw: N-RAW i-menu cell selectors -> active |
| apply | `0x44D11CF8` | 16 | opengate-nraw: N-RAW i-menu cell selectors -> active |
| apply | `0x44D11D30` | 16 | opengate-nraw: N-RAW i-menu cell selectors -> active |
| apply | `0x44D11D68` | 16 | opengate-nraw: N-RAW i-menu cell selectors -> active |
| apply | `0x44D11DA0` | 16 | opengate-nraw: N-RAW i-menu cell selectors -> active |
| apply | `0x44D11DD8` | 16 | opengate-nraw: N-RAW i-menu cell selectors -> active |
| apply | `0x44D11E10` | 16 | opengate-nraw: N-RAW i-menu cell selectors -> active |
| apply | `0x44D11E48` | 16 | opengate-nraw: N-RAW i-menu cell selectors -> active |
| apply | `0x44D11E80` | 16 | opengate-nraw: N-RAW i-menu cell selectors -> active |
| apply | `0x44D11EB8` | 16 | opengate-nraw: N-RAW i-menu cell selectors -> active |
| apply | `0x44D11EF0` | 16 | opengate-nraw: N-RAW i-menu cell selectors -> active |
| apply | `0x44D11F28` | 16 | opengate-nraw: N-RAW i-menu cell selectors -> active |
| apply | `0x44D11F60` | 16 | opengate-nraw: N-RAW i-menu cell selectors -> active |
| apply | `0x44D11F98` | 16 | opengate-nraw: N-RAW i-menu cell selectors -> active |
| apply | `0x44D11FD0` | 16 | opengate-nraw: N-RAW i-menu cell selectors -> active |
| apply | `0x44D24570` | 18 | photo-areas: quick crop controls |
| apply | `0x44D2C2C0` | 18 | shared video menu page: final rows and count |
| apply | `0x44D2C680` | 16 | opengate-nraw: video file type page rows and events |
| apply | `0x44D2C690` | 2 | opengate-nraw: video file type page: 11 rows |
| apply | `0x44D2C720` | 16 | opengate-nraw: frame-size page row and event pointer relocation |
| apply | `0x44D2C730` | 2 | opengate-nraw: frame-size page 90 rows |
| apply | `0x44D37990` | 18 | photo-areas: page 1067 record +0x10/+0x18/+0x20: row table, event pointers and 3 rows |
| apply | `0x44D379E0` | 16 | photo-areas: page 1068 record +0x10/+0x18: row table and event pointers -> A12 copies |
| apply | `0x44D379F0` | 2 | photo-areas: page 1068 record +0x20 row count 5 -> 7 |
| apply | `0x44D37A28` | 24 | sdr-heif: Tone mode page record (init data): layout with footer, rows, transition pointers |
| apply | `0x44D37A48` | 16 | sdr-heif: Tone mode page record: list bottom 232 (help panel top - 2, as the factory file-type page) |
| apply | `0x44D37A60` | 16 | sdr-heif: Tone mode: factory secondary-action touch rectangles |
| apply | `0x44D3AA40` | 80 | pixelshift: P5 hidden C5 page becomes modal progress page |
| apply | `0x44D3EAB0` | 16 | photo-areas: page 1429 record +0x10/+0x18: row table and event pointers -> 0x4096b4e0 / 0x4096b900 |
| apply | `0x44D3EAC0` | 2 | photo-areas: page 1429 record +0x20 row count 12 -> 24 |
| apply | `0x44D3EB00` | 16 | photo-areas: page 1430 record +0x10/+0x18: row table and event pointers -> 0x4096b9c0 / 0x4096bde0 |
| apply | `0x44D3EB10` | 2 | photo-areas: page 1430 record +0x20 row count 12 -> 24 |
| apply | `0x44D51670` | 8 | pixelshift: P3 photo menu callback -> psm_photo_entry |
| apply | `0x44D51690` | 8 | pixelshift: P3 photo menu callback -> psm_photo_refresh |
| apply | `0x44D51850` | 40 | pixelshift: P6 PS8 browser state callbacks |
| apply | `0x44D53380` | 40 | pixelshift: P5 private modal state callbacks |
| apply | `0x44D53A80` | 8 | shared video refresh dispatcher |
| apply | `0x44D53DF0` | 8 | opengate-nraw: video file type page refresh -> ft_refresh3_hook (E3: each N-RAW mode shows its own tone) |
| apply | `0x44D55808` | 8 | photo-areas: quick crop controls |
| apply | `0x44D607F0` | 8 | pixelshift: P6 state 0x1d page -> the new submenu page 0x409da988 |
| apply | `0x44D60D08` | 8 | sdr-heif: state 2Bh: callbacks -> copy with value refresh f5_tone_refresh |
| apply | `0x44D63D08` | 8 | sdr-heif: state 0xab: callbacks -> JPEG / HEIF sub-page |
| apply | `0x44D63D30` | 8 | sdr-heif: state 0xab: page record -> JPEG / HEIF sub-page |
| apply | `0x44D640C8` | 8 | log: state B5h: callbacks -> Log settings submenu |
| apply | `0x44D640F0` | 8 | log: state B5h: page record -> Log settings submenu |
| apply | `0x44D64128` | 8 | anamorphic: state 0xb6: callbacks -> desqueeze submenu |
| apply | `0x44D64150` | 8 | anamorphic: state 0xb6: page record -> desqueeze submenu |
| apply | `0x44D65DA8` | 8 | prores: state 0x102: callbacks -> ProRes quality sub-page |
| apply | `0x44D65DD0` | 8 | prores: state 0x102: page record -> ProRes quality sub-page |
| apply | `0x44D661C8` | 8 | opengate-nraw: Q3: state 10Dh: callbacks -> four-row sub-page |
| apply | `0x44D661F0` | 8 | opengate-nraw: Q3: state 10Dh: page record -> four-row sub-page |
| apply | `0x44D68BC8` | 8 | h265: state 17Dh: callbacks -> tier submenu |
| apply | `0x44D68BF0` | 8 | h265: state 17Dh: page record -> percent page (tier_refresh_hook rewrites it in RAM) |
| apply | `0x44DC9B50` | 8 | pre-capture hook/data 0x4c69b50 |
| apply | `0x44DCA308` | 8 | pre-capture hook/data 0x4c6a308 |
| apply | `0x44DCA370` | 8 | pre-capture hook/data 0x4c6a370 |
| apply | `0x44DCA3D8` | 8 | pre-capture hook/data 0x4c6a3d8 |
| apply | `0x44DCA440` | 8 | pre-capture hook/data 0x4c6a440 |
| apply | `0x44DCA4A8` | 8 | pre-capture hook/data 0x4c6a4a8 |
| apply | `0x44DCA510` | 8 | pre-capture hook/data 0x4c6a510 |
| apply | `0x44DCA578` | 8 | pre-capture hook/data 0x4c6a578 |
| apply | `0x44DCA648` | 8 | pre-capture hook/data 0x4c6a648 |
| apply | `0x44DCA9F0` | 8 | pre-capture hook/data 0x4c6a9f0 |
| apply | `0x44DCAA58` | 8 | pre-capture hook/data 0x4c6aa58 |
| apply | `0x44DE57A0` | 24 | photo-areas: class pointer table 0xa0297a7a0 (getter 0x41061d54): 3 pointers -> moved tables |
| apply | `0x44E35B80` | 4 | photo-areas: capture blackout category table 0xa029cab80 area 2: 2 (5:4) -> 3 (4:3) |
| apply | `0x44E35B84` | 4 | photo-areas: capture blackout class table 0xa029cab80 area 3: 0 -> 5 (2.39:1) |
| apply | `0x44E35B90` | 4 | photo-areas: capture blackout class table 0xa029cab80 area 6: 1 -> 6 (65:24) |
| apply | `0x44E3668C` | 4 | photo-areas: single-arm geometry / crop metadata |
| apply | `0x44E372CC` | 2 | photo-areas: distortion: nominal half height / half diagonal x 4096 (floor), area 2 = 4:3 = 2457 |
| apply | `0x44E372CE` | 2 | photo-areas: distortion: nominal half height / half diagonal x 4096, area 3 = 1581 |
| apply | `0x44E372D4` | 2 | photo-areas: distortion: nominal half height / half diagonal x 4096, area 6 = 1418 |
| apply | `0x44E4182C` | 2 | photo-areas: distortion: JPEG-L diagonal / FX diagonal x 4096 (floor), area 2 = 4:3 7344x5504 = 3788 |
| apply | `0x44E4182E` | 2 | photo-areas: distortion: JPEG-L diagonal / FX diagonal x 4096, area 3 = 3694 |
| apply | `0x44E41834` | 2 | photo-areas: distortion: JPEG-L diagonal / FX diagonal x 4096, area 6 = 3632 |
| apply | `0x44E4183E` | 2 | photo-areas: distortion variant (mode 6): estimate 3788 x min stock ratio 0.998444 (no exact rule) = 3782 |
| apply | `0x44E41840` | 2 | photo-areas: distortion variant (mode 6): estimate 3694 x min stock ratio 0.998444, area 3 = 3688 |
| apply | `0x44E41846` | 2 | photo-areas: distortion variant (mode 6): estimate 3632 x min stock ratio 0.998444, area 6 = 3626 |
| apply | `0x44E8F4F4` | 40 | photo-areas: RAW output size table 0xa02a244a4 (getter 0x410457a4) area 2: 4:3 7360x5520 |
| apply | `0x44E8F51C` | 40 | photo-areas: RAW output size table 0xa02a244a4 area 3: 8280x3472 |
| apply | `0x44E8F594` | 40 | photo-areas: RAW output size table 0xa02a244a4 area 6: 8280x3064 |
| apply | `0x44E8F69C` | 72 | photo-areas: JPEG size estimate T1 slot 2 (18 words) |
| apply | `0x44E8F6E4` | 72 | photo-areas: JPEG size estimate T1 slot 3 (18 words) |
| apply | `0x44E8F7BC` | 72 | photo-areas: JPEG size estimate T1 slot 6 (18 words) |
| apply | `0x44E8FFC0` | 16 | pre-capture hook/data 0x4d2ffc0 |
| apply | `0x44E92FB0` | 8 | photo-areas: custom wide-area maximum jump table A02A27FA0 slot 2: 0x40f1cc40 (no write -> 1x1) -> cave_max43 |
| apply | `0x44E92FB8` | 8 | photo-areas: custom wide-area maximum jump table 0xa02a27fa0 slot 3: 0x40f1cc40 (no write -> 1x1) -> cave |
| apply | `0x44E92FD0` | 8 | photo-areas: custom wide-area maximum jump table 0xa02a27fa0 slot 6: 0x40f1cc40 (no write -> 1x1) -> cave |
| apply | `0x44EB74A8` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 0 record 2 (4:3): (875, 263)-(7382, 5242) 25x17 |
| apply | `0x44EB74C4` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 0 record 3 (2.39:1): (357, 1136)-(7900, 4369) 29x11 |
| apply | `0x44EB7518` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 0 record 6 (65:24): (357, 1427)-(7900, 4078) 29x9 |
| apply | `0x44EB75A4` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 1 record 2 (4:3): (875, 263)-(7382, 5242) 25x15 |
| apply | `0x44EB75C0` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 1 record 3 (2.39:1): (357, 1136)-(7900, 4369) 29x9 |
| apply | `0x44EB7614` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 1 record 6 (65:24): (357, 1427)-(7900, 4078) 29x7 |
| apply | `0x44EB76A0` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 2 record 2 (4:3): (875, 263)-(7382, 5242) 25x13 |
| apply | `0x44EB76BC` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 2 record 3 (2.39:1): (357, 1136)-(7900, 4369) 29x7 |
| apply | `0x44EB7710` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 2 record 6 (65:24): (357, 1427)-(7900, 4078) 29x5 |
| apply | `0x44EB779C` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 3 record 2 (4:3): (875, 263)-(7382, 5242) 25x11 |
| apply | `0x44EB77B8` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 3 record 3 (2.39:1): (357, 1136)-(7900, 4369) 29x5 |
| apply | `0x44EB780C` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 3 record 6 (65:24): (357, 1427)-(7900, 4078) 29x3 |
| apply | `0x44EB7898` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 4 record 2 (4:3): (875, 263)-(7382, 5242) 25x9 |
| apply | `0x44EB78B4` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 4 record 3 (2.39:1): (357, 1136)-(7900, 4369) 29x3 |
| apply | `0x44EB7908` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 4 record 6 (65:24): (357, 1427)-(7900, 4078) 29x1 |
| apply | `0x44EB7994` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 5 record 2 (4:3): (875, 263)-(7382, 5242) 25x7 |
| apply | `0x44EB79B0` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 5 record 3 (2.39:1): (357, 1136)-(7900, 4369) 29x1 |
| apply | `0x44EB7A04` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 5 record 6 (65:24): (0, 0)-(0, 0) 0x0 |
| apply | `0x44EB7A90` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 6 record 2 (4:3): (875, 263)-(7382, 5242) 25x5 |
| apply | `0x44EB7B00` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 6 record 6 (65:24): (0, 0)-(0, 0) 0x0 |
| apply | `0x44EB7B8C` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 7 record 2 (4:3): (875, 263)-(7382, 5242) 25x3 |
| apply | `0x44EB7BFC` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 7 record 6 (65:24): (0, 0)-(0, 0) 0x0 |
| apply | `0x44EB7C88` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 8 record 2 (4:3): (875, 263)-(7382, 5242) 25x1 |
| apply | `0x44EB7D84` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 9 record 2 (4:3): (875, 263)-(7382, 5242) 23x17 |
| apply | `0x44EB7DA0` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 9 record 3 (2.39:1): (357, 1136)-(7900, 4369) 27x11 |
| apply | `0x44EB7DF4` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 9 record 6 (65:24): (357, 1427)-(7900, 4078) 27x9 |
| apply | `0x44EB7E80` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 10 record 2 (4:3): (875, 263)-(7382, 5242) 23x15 |
| apply | `0x44EB7E9C` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 10 record 3 (2.39:1): (357, 1136)-(7900, 4369) 27x9 |
| apply | `0x44EB7EF0` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 10 record 6 (65:24): (357, 1427)-(7900, 4078) 27x7 |
| apply | `0x44EB7F7C` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 11 record 2 (4:3): (875, 263)-(7382, 5242) 23x13 |
| apply | `0x44EB7F98` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 11 record 3 (2.39:1): (357, 1136)-(7900, 4369) 27x7 |
| apply | `0x44EB7FEC` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 11 record 6 (65:24): (357, 1427)-(7900, 4078) 27x5 |
| apply | `0x44EB8078` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 12 record 2 (4:3): (875, 263)-(7382, 5242) 23x11 |
| apply | `0x44EB8094` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 12 record 3 (2.39:1): (357, 1136)-(7900, 4369) 27x5 |
| apply | `0x44EB80E8` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 12 record 6 (65:24): (357, 1427)-(7900, 4078) 27x3 |
| apply | `0x44EB8174` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 13 record 2 (4:3): (875, 263)-(7382, 5242) 23x9 |
| apply | `0x44EB8190` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 13 record 3 (2.39:1): (357, 1136)-(7900, 4369) 27x3 |
| apply | `0x44EB81E4` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 13 record 6 (65:24): (357, 1427)-(7900, 4078) 27x1 |
| apply | `0x44EB8270` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 14 record 2 (4:3): (875, 263)-(7382, 5242) 23x7 |
| apply | `0x44EB828C` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 14 record 3 (2.39:1): (357, 1136)-(7900, 4369) 27x1 |
| apply | `0x44EB82E0` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 14 record 6 (65:24): (0, 0)-(0, 0) 0x0 |
| apply | `0x44EB836C` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 15 record 2 (4:3): (875, 263)-(7382, 5242) 23x5 |
| apply | `0x44EB83DC` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 15 record 6 (65:24): (0, 0)-(0, 0) 0x0 |
| apply | `0x44EB8468` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 16 record 2 (4:3): (875, 263)-(7382, 5242) 23x3 |
| apply | `0x44EB84D8` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 16 record 6 (65:24): (0, 0)-(0, 0) 0x0 |
| apply | `0x44EB8564` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 17 record 2 (4:3): (875, 263)-(7382, 5242) 23x1 |
| apply | `0x44EB8660` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 18 record 2 (4:3): (875, 263)-(7382, 5242) 21x17 |
| apply | `0x44EB867C` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 18 record 3 (2.39:1): (357, 1136)-(7900, 4369) 25x11 |
| apply | `0x44EB86D0` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 18 record 6 (65:24): (357, 1427)-(7900, 4078) 25x9 |
| apply | `0x44EB875C` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 19 record 2 (4:3): (875, 263)-(7382, 5242) 21x15 |
| apply | `0x44EB8778` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 19 record 3 (2.39:1): (357, 1136)-(7900, 4369) 25x9 |
| apply | `0x44EB87CC` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 19 record 6 (65:24): (357, 1427)-(7900, 4078) 25x7 |
| apply | `0x44EB8858` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 20 record 2 (4:3): (875, 263)-(7382, 5242) 21x13 |
| apply | `0x44EB8874` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 20 record 3 (2.39:1): (357, 1136)-(7900, 4369) 25x7 |
| apply | `0x44EB88C8` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 20 record 6 (65:24): (357, 1427)-(7900, 4078) 25x5 |
| apply | `0x44EB8954` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 21 record 2 (4:3): (875, 263)-(7382, 5242) 21x11 |
| apply | `0x44EB8970` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 21 record 3 (2.39:1): (357, 1136)-(7900, 4369) 25x5 |
| apply | `0x44EB89C4` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 21 record 6 (65:24): (357, 1427)-(7900, 4078) 25x3 |
| apply | `0x44EB8A50` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 22 record 2 (4:3): (875, 263)-(7382, 5242) 21x9 |
| apply | `0x44EB8A6C` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 22 record 3 (2.39:1): (357, 1136)-(7900, 4369) 25x3 |
| apply | `0x44EB8AC0` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 22 record 6 (65:24): (357, 1427)-(7900, 4078) 25x1 |
| apply | `0x44EB8B4C` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 23 record 2 (4:3): (875, 263)-(7382, 5242) 21x7 |
| apply | `0x44EB8B68` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 23 record 3 (2.39:1): (357, 1136)-(7900, 4369) 25x1 |
| apply | `0x44EB8BBC` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 23 record 6 (65:24): (0, 0)-(0, 0) 0x0 |
| apply | `0x44EB8C48` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 24 record 2 (4:3): (875, 263)-(7382, 5242) 21x5 |
| apply | `0x44EB8CB8` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 24 record 6 (65:24): (0, 0)-(0, 0) 0x0 |
| apply | `0x44EB8D44` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 25 record 2 (4:3): (875, 263)-(7382, 5242) 21x3 |
| apply | `0x44EB8DB4` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 25 record 6 (65:24): (0, 0)-(0, 0) 0x0 |
| apply | `0x44EB8E40` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 26 record 2 (4:3): (875, 263)-(7382, 5242) 21x1 |
| apply | `0x44EB8F3C` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 27 record 2 (4:3): (875, 263)-(7382, 5242) 19x17 |
| apply | `0x44EB8F58` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 27 record 3 (2.39:1): (357, 1136)-(7900, 4369) 23x11 |
| apply | `0x44EB8FAC` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 27 record 6 (65:24): (357, 1427)-(7900, 4078) 23x9 |
| apply | `0x44EB9038` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 28 record 2 (4:3): (875, 263)-(7382, 5242) 19x15 |
| apply | `0x44EB9054` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 28 record 3 (2.39:1): (357, 1136)-(7900, 4369) 23x9 |
| apply | `0x44EB90A8` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 28 record 6 (65:24): (357, 1427)-(7900, 4078) 23x7 |
| apply | `0x44EB9134` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 29 record 2 (4:3): (875, 263)-(7382, 5242) 19x13 |
| apply | `0x44EB9150` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 29 record 3 (2.39:1): (357, 1136)-(7900, 4369) 23x7 |
| apply | `0x44EB91A4` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 29 record 6 (65:24): (357, 1427)-(7900, 4078) 23x5 |
| apply | `0x44EB9230` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 30 record 2 (4:3): (875, 263)-(7382, 5242) 19x11 |
| apply | `0x44EB924C` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 30 record 3 (2.39:1): (357, 1136)-(7900, 4369) 23x5 |
| apply | `0x44EB92A0` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 30 record 6 (65:24): (357, 1427)-(7900, 4078) 23x3 |
| apply | `0x44EB932C` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 31 record 2 (4:3): (875, 263)-(7382, 5242) 19x9 |
| apply | `0x44EB9348` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 31 record 3 (2.39:1): (357, 1136)-(7900, 4369) 23x3 |
| apply | `0x44EB939C` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 31 record 6 (65:24): (357, 1427)-(7900, 4078) 23x1 |
| apply | `0x44EB9428` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 32 record 2 (4:3): (875, 263)-(7382, 5242) 19x7 |
| apply | `0x44EB9444` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 32 record 3 (2.39:1): (357, 1136)-(7900, 4369) 23x1 |
| apply | `0x44EB9498` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 32 record 6 (65:24): (0, 0)-(0, 0) 0x0 |
| apply | `0x44EB9524` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 33 record 2 (4:3): (875, 263)-(7382, 5242) 19x5 |
| apply | `0x44EB9594` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 33 record 6 (65:24): (0, 0)-(0, 0) 0x0 |
| apply | `0x44EB9620` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 34 record 2 (4:3): (875, 263)-(7382, 5242) 19x3 |
| apply | `0x44EB9690` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 34 record 6 (65:24): (0, 0)-(0, 0) 0x0 |
| apply | `0x44EB971C` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 35 record 2 (4:3): (875, 263)-(7382, 5242) 19x1 |
| apply | `0x44EB9818` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 36 record 2 (4:3): (875, 263)-(7382, 5242) 17x17 |
| apply | `0x44EB9834` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 36 record 3 (2.39:1): (357, 1136)-(7900, 4369) 21x11 |
| apply | `0x44EB9888` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 36 record 6 (65:24): (357, 1427)-(7900, 4078) 21x9 |
| apply | `0x44EB9914` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 37 record 2 (4:3): (875, 263)-(7382, 5242) 17x15 |
| apply | `0x44EB9930` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 37 record 3 (2.39:1): (357, 1136)-(7900, 4369) 21x9 |
| apply | `0x44EB9984` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 37 record 6 (65:24): (357, 1427)-(7900, 4078) 21x7 |
| apply | `0x44EB9A10` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 38 record 2 (4:3): (875, 263)-(7382, 5242) 17x13 |
| apply | `0x44EB9A2C` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 38 record 3 (2.39:1): (357, 1136)-(7900, 4369) 21x7 |
| apply | `0x44EB9A80` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 38 record 6 (65:24): (357, 1427)-(7900, 4078) 21x5 |
| apply | `0x44EB9B0C` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 39 record 2 (4:3): (875, 263)-(7382, 5242) 17x11 |
| apply | `0x44EB9B28` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 39 record 3 (2.39:1): (357, 1136)-(7900, 4369) 21x5 |
| apply | `0x44EB9B7C` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 39 record 6 (65:24): (357, 1427)-(7900, 4078) 21x3 |
| apply | `0x44EB9C08` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 40 record 2 (4:3): (875, 263)-(7382, 5242) 17x9 |
| apply | `0x44EB9C24` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 40 record 3 (2.39:1): (357, 1136)-(7900, 4369) 21x3 |
| apply | `0x44EB9C78` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 40 record 6 (65:24): (357, 1427)-(7900, 4078) 21x1 |
| apply | `0x44EB9D04` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 41 record 2 (4:3): (875, 263)-(7382, 5242) 17x7 |
| apply | `0x44EB9D20` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 41 record 3 (2.39:1): (357, 1136)-(7900, 4369) 21x1 |
| apply | `0x44EB9D74` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 41 record 6 (65:24): (0, 0)-(0, 0) 0x0 |
| apply | `0x44EB9E00` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 42 record 2 (4:3): (875, 263)-(7382, 5242) 17x5 |
| apply | `0x44EB9E70` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 42 record 6 (65:24): (0, 0)-(0, 0) 0x0 |
| apply | `0x44EB9EFC` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 43 record 2 (4:3): (875, 263)-(7382, 5242) 17x3 |
| apply | `0x44EB9F6C` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 43 record 6 (65:24): (0, 0)-(0, 0) 0x0 |
| apply | `0x44EB9FF8` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 44 record 2 (4:3): (875, 263)-(7382, 5242) 17x1 |
| apply | `0x44EBA0F4` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 45 record 2 (4:3): (875, 263)-(7382, 5242) 15x17 |
| apply | `0x44EBA110` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 45 record 3 (2.39:1): (357, 1136)-(7900, 4369) 19x11 |
| apply | `0x44EBA164` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 45 record 6 (65:24): (357, 1427)-(7900, 4078) 19x9 |
| apply | `0x44EBA1F0` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 46 record 2 (4:3): (875, 263)-(7382, 5242) 15x15 |
| apply | `0x44EBA20C` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 46 record 3 (2.39:1): (357, 1136)-(7900, 4369) 19x9 |
| apply | `0x44EBA260` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 46 record 6 (65:24): (357, 1427)-(7900, 4078) 19x7 |
| apply | `0x44EBA2EC` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 47 record 2 (4:3): (875, 263)-(7382, 5242) 15x13 |
| apply | `0x44EBA308` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 47 record 3 (2.39:1): (357, 1136)-(7900, 4369) 19x7 |
| apply | `0x44EBA35C` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 47 record 6 (65:24): (357, 1427)-(7900, 4078) 19x5 |
| apply | `0x44EBA3E8` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 48 record 2 (4:3): (875, 263)-(7382, 5242) 15x11 |
| apply | `0x44EBA404` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 48 record 3 (2.39:1): (357, 1136)-(7900, 4369) 19x5 |
| apply | `0x44EBA458` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 48 record 6 (65:24): (357, 1427)-(7900, 4078) 19x3 |
| apply | `0x44EBA4E4` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 49 record 2 (4:3): (875, 263)-(7382, 5242) 15x9 |
| apply | `0x44EBA500` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 49 record 3 (2.39:1): (357, 1136)-(7900, 4369) 19x3 |
| apply | `0x44EBA554` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 49 record 6 (65:24): (357, 1427)-(7900, 4078) 19x1 |
| apply | `0x44EBA5E0` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 50 record 2 (4:3): (875, 263)-(7382, 5242) 15x7 |
| apply | `0x44EBA5FC` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 50 record 3 (2.39:1): (357, 1136)-(7900, 4369) 19x1 |
| apply | `0x44EBA650` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 50 record 6 (65:24): (0, 0)-(0, 0) 0x0 |
| apply | `0x44EBA6DC` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 51 record 2 (4:3): (875, 263)-(7382, 5242) 15x5 |
| apply | `0x44EBA74C` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 51 record 6 (65:24): (0, 0)-(0, 0) 0x0 |
| apply | `0x44EBA7D8` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 52 record 2 (4:3): (875, 263)-(7382, 5242) 15x3 |
| apply | `0x44EBA848` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 52 record 6 (65:24): (0, 0)-(0, 0) 0x0 |
| apply | `0x44EBA8D4` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 53 record 2 (4:3): (875, 263)-(7382, 5242) 15x1 |
| apply | `0x44EBA9D0` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 54 record 2 (4:3): (875, 263)-(7382, 5242) 13x17 |
| apply | `0x44EBA9EC` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 54 record 3 (2.39:1): (357, 1136)-(7900, 4369) 17x11 |
| apply | `0x44EBAA40` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 54 record 6 (65:24): (357, 1427)-(7900, 4078) 17x9 |
| apply | `0x44EBAACC` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 55 record 2 (4:3): (875, 263)-(7382, 5242) 13x15 |
| apply | `0x44EBAAE8` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 55 record 3 (2.39:1): (357, 1136)-(7900, 4369) 17x9 |
| apply | `0x44EBAB3C` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 55 record 6 (65:24): (357, 1427)-(7900, 4078) 17x7 |
| apply | `0x44EBABC8` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 56 record 2 (4:3): (875, 263)-(7382, 5242) 13x13 |
| apply | `0x44EBABE4` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 56 record 3 (2.39:1): (357, 1136)-(7900, 4369) 17x7 |
| apply | `0x44EBAC38` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 56 record 6 (65:24): (357, 1427)-(7900, 4078) 17x5 |
| apply | `0x44EBACC4` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 57 record 2 (4:3): (875, 263)-(7382, 5242) 13x11 |
| apply | `0x44EBACE0` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 57 record 3 (2.39:1): (357, 1136)-(7900, 4369) 17x5 |
| apply | `0x44EBAD34` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 57 record 6 (65:24): (357, 1427)-(7900, 4078) 17x3 |
| apply | `0x44EBADC0` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 58 record 2 (4:3): (875, 263)-(7382, 5242) 13x9 |
| apply | `0x44EBADDC` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 58 record 3 (2.39:1): (357, 1136)-(7900, 4369) 17x3 |
| apply | `0x44EBAE30` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 58 record 6 (65:24): (357, 1427)-(7900, 4078) 17x1 |
| apply | `0x44EBAEBC` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 59 record 2 (4:3): (875, 263)-(7382, 5242) 13x7 |
| apply | `0x44EBAED8` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 59 record 3 (2.39:1): (357, 1136)-(7900, 4369) 17x1 |
| apply | `0x44EBAF2C` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 59 record 6 (65:24): (0, 0)-(0, 0) 0x0 |
| apply | `0x44EBAFB8` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 60 record 2 (4:3): (875, 263)-(7382, 5242) 13x5 |
| apply | `0x44EBB028` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 60 record 6 (65:24): (0, 0)-(0, 0) 0x0 |
| apply | `0x44EBB0B4` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 61 record 2 (4:3): (875, 263)-(7382, 5242) 13x3 |
| apply | `0x44EBB124` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 61 record 6 (65:24): (0, 0)-(0, 0) 0x0 |
| apply | `0x44EBB1B0` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 62 record 2 (4:3): (875, 263)-(7382, 5242) 13x1 |
| apply | `0x44EBB2AC` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 63 record 2 (4:3): (875, 263)-(7382, 5242) 11x17 |
| apply | `0x44EBB2C8` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 63 record 3 (2.39:1): (357, 1136)-(7900, 4369) 15x11 |
| apply | `0x44EBB31C` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 63 record 6 (65:24): (357, 1427)-(7900, 4078) 15x9 |
| apply | `0x44EBB3A8` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 64 record 2 (4:3): (875, 263)-(7382, 5242) 11x15 |
| apply | `0x44EBB3C4` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 64 record 3 (2.39:1): (357, 1136)-(7900, 4369) 15x9 |
| apply | `0x44EBB418` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 64 record 6 (65:24): (357, 1427)-(7900, 4078) 15x7 |
| apply | `0x44EBB4A4` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 65 record 2 (4:3): (875, 263)-(7382, 5242) 11x13 |
| apply | `0x44EBB4C0` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 65 record 3 (2.39:1): (357, 1136)-(7900, 4369) 15x7 |
| apply | `0x44EBB514` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 65 record 6 (65:24): (357, 1427)-(7900, 4078) 15x5 |
| apply | `0x44EBB5A0` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 66 record 2 (4:3): (875, 263)-(7382, 5242) 11x11 |
| apply | `0x44EBB5BC` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 66 record 3 (2.39:1): (357, 1136)-(7900, 4369) 15x5 |
| apply | `0x44EBB610` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 66 record 6 (65:24): (357, 1427)-(7900, 4078) 15x3 |
| apply | `0x44EBB69C` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 67 record 2 (4:3): (875, 263)-(7382, 5242) 11x9 |
| apply | `0x44EBB6B8` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 67 record 3 (2.39:1): (357, 1136)-(7900, 4369) 15x3 |
| apply | `0x44EBB70C` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 67 record 6 (65:24): (357, 1427)-(7900, 4078) 15x1 |
| apply | `0x44EBB798` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 68 record 2 (4:3): (875, 263)-(7382, 5242) 11x7 |
| apply | `0x44EBB7B4` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 68 record 3 (2.39:1): (357, 1136)-(7900, 4369) 15x1 |
| apply | `0x44EBB808` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 68 record 6 (65:24): (0, 0)-(0, 0) 0x0 |
| apply | `0x44EBB894` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 69 record 2 (4:3): (875, 263)-(7382, 5242) 11x5 |
| apply | `0x44EBB904` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 69 record 6 (65:24): (0, 0)-(0, 0) 0x0 |
| apply | `0x44EBB990` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 70 record 2 (4:3): (875, 263)-(7382, 5242) 11x3 |
| apply | `0x44EBBA00` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 70 record 6 (65:24): (0, 0)-(0, 0) 0x0 |
| apply | `0x44EBBA8C` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 71 record 2 (4:3): (875, 263)-(7382, 5242) 11x1 |
| apply | `0x44EBBB88` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 72 record 2 (4:3): (875, 263)-(7382, 5242) 9x17 |
| apply | `0x44EBBBA4` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 72 record 3 (2.39:1): (357, 1136)-(7900, 4369) 13x11 |
| apply | `0x44EBBBF8` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 72 record 6 (65:24): (357, 1427)-(7900, 4078) 13x9 |
| apply | `0x44EBBC84` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 73 record 2 (4:3): (875, 263)-(7382, 5242) 9x15 |
| apply | `0x44EBBCA0` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 73 record 3 (2.39:1): (357, 1136)-(7900, 4369) 13x9 |
| apply | `0x44EBBCF4` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 73 record 6 (65:24): (357, 1427)-(7900, 4078) 13x7 |
| apply | `0x44EBBD80` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 74 record 2 (4:3): (875, 263)-(7382, 5242) 9x13 |
| apply | `0x44EBBD9C` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 74 record 3 (2.39:1): (357, 1136)-(7900, 4369) 13x7 |
| apply | `0x44EBBDF0` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 74 record 6 (65:24): (357, 1427)-(7900, 4078) 13x5 |
| apply | `0x44EBBE7C` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 75 record 2 (4:3): (875, 263)-(7382, 5242) 9x11 |
| apply | `0x44EBBE98` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 75 record 3 (2.39:1): (357, 1136)-(7900, 4369) 13x5 |
| apply | `0x44EBBEEC` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 75 record 6 (65:24): (357, 1427)-(7900, 4078) 13x3 |
| apply | `0x44EBBF78` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 76 record 2 (4:3): (875, 263)-(7382, 5242) 9x9 |
| apply | `0x44EBBF94` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 76 record 3 (2.39:1): (357, 1136)-(7900, 4369) 13x3 |
| apply | `0x44EBBFE8` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 76 record 6 (65:24): (357, 1427)-(7900, 4078) 13x1 |
| apply | `0x44EBC074` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 77 record 2 (4:3): (875, 263)-(7382, 5242) 9x7 |
| apply | `0x44EBC090` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 77 record 3 (2.39:1): (357, 1136)-(7900, 4369) 13x1 |
| apply | `0x44EBC0E4` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 77 record 6 (65:24): (0, 0)-(0, 0) 0x0 |
| apply | `0x44EBC170` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 78 record 2 (4:3): (875, 263)-(7382, 5242) 9x5 |
| apply | `0x44EBC1E0` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 78 record 6 (65:24): (0, 0)-(0, 0) 0x0 |
| apply | `0x44EBC26C` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 79 record 2 (4:3): (875, 263)-(7382, 5242) 9x3 |
| apply | `0x44EBC2DC` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 79 record 6 (65:24): (0, 0)-(0, 0) 0x0 |
| apply | `0x44EBC368` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 80 record 2 (4:3): (875, 263)-(7382, 5242) 9x1 |
| apply | `0x44EBC464` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 81 record 2 (4:3): (875, 263)-(7382, 5242) 7x17 |
| apply | `0x44EBC480` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 81 record 3 (2.39:1): (357, 1136)-(7900, 4369) 11x11 |
| apply | `0x44EBC4D4` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 81 record 6 (65:24): (357, 1427)-(7900, 4078) 11x9 |
| apply | `0x44EBC560` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 82 record 2 (4:3): (875, 263)-(7382, 5242) 7x15 |
| apply | `0x44EBC57C` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 82 record 3 (2.39:1): (357, 1136)-(7900, 4369) 11x9 |
| apply | `0x44EBC5D0` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 82 record 6 (65:24): (357, 1427)-(7900, 4078) 11x7 |
| apply | `0x44EBC65C` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 83 record 2 (4:3): (875, 263)-(7382, 5242) 7x13 |
| apply | `0x44EBC678` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 83 record 3 (2.39:1): (357, 1136)-(7900, 4369) 11x7 |
| apply | `0x44EBC6CC` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 83 record 6 (65:24): (357, 1427)-(7900, 4078) 11x5 |
| apply | `0x44EBC758` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 84 record 2 (4:3): (875, 263)-(7382, 5242) 7x11 |
| apply | `0x44EBC774` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 84 record 3 (2.39:1): (357, 1136)-(7900, 4369) 11x5 |
| apply | `0x44EBC7C8` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 84 record 6 (65:24): (357, 1427)-(7900, 4078) 11x3 |
| apply | `0x44EBC854` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 85 record 2 (4:3): (875, 263)-(7382, 5242) 7x9 |
| apply | `0x44EBC870` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 85 record 3 (2.39:1): (357, 1136)-(7900, 4369) 11x3 |
| apply | `0x44EBC8C4` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 85 record 6 (65:24): (357, 1427)-(7900, 4078) 11x1 |
| apply | `0x44EBC950` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 86 record 2 (4:3): (875, 263)-(7382, 5242) 7x7 |
| apply | `0x44EBC96C` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 86 record 3 (2.39:1): (357, 1136)-(7900, 4369) 11x1 |
| apply | `0x44EBC9C0` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 86 record 6 (65:24): (0, 0)-(0, 0) 0x0 |
| apply | `0x44EBCA4C` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 87 record 2 (4:3): (875, 263)-(7382, 5242) 7x5 |
| apply | `0x44EBCABC` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 87 record 6 (65:24): (0, 0)-(0, 0) 0x0 |
| apply | `0x44EBCB48` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 88 record 2 (4:3): (875, 263)-(7382, 5242) 7x3 |
| apply | `0x44EBCBB8` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 88 record 6 (65:24): (0, 0)-(0, 0) 0x0 |
| apply | `0x44EBCC44` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 89 record 2 (4:3): (875, 263)-(7382, 5242) 7x1 |
| apply | `0x44EBCD40` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 90 record 2 (4:3): (875, 263)-(7382, 5242) 5x17 |
| apply | `0x44EBCD5C` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 90 record 3 (2.39:1): (357, 1136)-(7900, 4369) 9x11 |
| apply | `0x44EBCDB0` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 90 record 6 (65:24): (357, 1427)-(7900, 4078) 9x9 |
| apply | `0x44EBCE3C` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 91 record 2 (4:3): (875, 263)-(7382, 5242) 5x15 |
| apply | `0x44EBCE58` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 91 record 3 (2.39:1): (357, 1136)-(7900, 4369) 9x9 |
| apply | `0x44EBCEAC` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 91 record 6 (65:24): (357, 1427)-(7900, 4078) 9x7 |
| apply | `0x44EBCF38` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 92 record 2 (4:3): (875, 263)-(7382, 5242) 5x13 |
| apply | `0x44EBCF54` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 92 record 3 (2.39:1): (357, 1136)-(7900, 4369) 9x7 |
| apply | `0x44EBCFA8` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 92 record 6 (65:24): (357, 1427)-(7900, 4078) 9x5 |
| apply | `0x44EBD034` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 93 record 2 (4:3): (875, 263)-(7382, 5242) 5x11 |
| apply | `0x44EBD050` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 93 record 3 (2.39:1): (357, 1136)-(7900, 4369) 9x5 |
| apply | `0x44EBD0A4` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 93 record 6 (65:24): (357, 1427)-(7900, 4078) 9x3 |
| apply | `0x44EBD130` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 94 record 2 (4:3): (875, 263)-(7382, 5242) 5x9 |
| apply | `0x44EBD14C` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 94 record 3 (2.39:1): (357, 1136)-(7900, 4369) 9x3 |
| apply | `0x44EBD1A0` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 94 record 6 (65:24): (357, 1427)-(7900, 4078) 9x1 |
| apply | `0x44EBD22C` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 95 record 2 (4:3): (875, 263)-(7382, 5242) 5x7 |
| apply | `0x44EBD248` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 95 record 3 (2.39:1): (357, 1136)-(7900, 4369) 9x1 |
| apply | `0x44EBD29C` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 95 record 6 (65:24): (0, 0)-(0, 0) 0x0 |
| apply | `0x44EBD328` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 96 record 2 (4:3): (875, 263)-(7382, 5242) 5x5 |
| apply | `0x44EBD398` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 96 record 6 (65:24): (0, 0)-(0, 0) 0x0 |
| apply | `0x44EBD424` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 97 record 2 (4:3): (875, 263)-(7382, 5242) 5x3 |
| apply | `0x44EBD494` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 97 record 6 (65:24): (0, 0)-(0, 0) 0x0 |
| apply | `0x44EBD520` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 98 record 2 (4:3): (875, 263)-(7382, 5242) 5x1 |
| apply | `0x44EBD61C` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 99 record 2 (4:3): (875, 263)-(7382, 5242) 3x17 |
| apply | `0x44EBD638` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 99 record 3 (2.39:1): (357, 1136)-(7900, 4369) 7x11 |
| apply | `0x44EBD68C` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 99 record 6 (65:24): (357, 1427)-(7900, 4078) 7x9 |
| apply | `0x44EBD718` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 100 record 2 (4:3): (875, 263)-(7382, 5242) 3x15 |
| apply | `0x44EBD734` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 100 record 3 (2.39:1): (357, 1136)-(7900, 4369) 7x9 |
| apply | `0x44EBD788` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 100 record 6 (65:24): (357, 1427)-(7900, 4078) 7x7 |
| apply | `0x44EBD814` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 101 record 2 (4:3): (875, 263)-(7382, 5242) 3x13 |
| apply | `0x44EBD830` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 101 record 3 (2.39:1): (357, 1136)-(7900, 4369) 7x7 |
| apply | `0x44EBD884` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 101 record 6 (65:24): (357, 1427)-(7900, 4078) 7x5 |
| apply | `0x44EBD910` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 102 record 2 (4:3): (875, 263)-(7382, 5242) 3x11 |
| apply | `0x44EBD92C` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 102 record 3 (2.39:1): (357, 1136)-(7900, 4369) 7x5 |
| apply | `0x44EBD980` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 102 record 6 (65:24): (357, 1427)-(7900, 4078) 7x3 |
| apply | `0x44EBDA0C` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 103 record 2 (4:3): (875, 263)-(7382, 5242) 3x9 |
| apply | `0x44EBDA28` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 103 record 3 (2.39:1): (357, 1136)-(7900, 4369) 7x3 |
| apply | `0x44EBDA7C` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 103 record 6 (65:24): (357, 1427)-(7900, 4078) 7x1 |
| apply | `0x44EBDB08` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 104 record 2 (4:3): (875, 263)-(7382, 5242) 3x7 |
| apply | `0x44EBDB24` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 104 record 3 (2.39:1): (357, 1136)-(7900, 4369) 7x1 |
| apply | `0x44EBDB78` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 104 record 6 (65:24): (0, 0)-(0, 0) 0x0 |
| apply | `0x44EBDC04` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 105 record 2 (4:3): (875, 263)-(7382, 5242) 3x5 |
| apply | `0x44EBDC74` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 105 record 6 (65:24): (0, 0)-(0, 0) 0x0 |
| apply | `0x44EBDD00` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 106 record 2 (4:3): (875, 263)-(7382, 5242) 3x3 |
| apply | `0x44EBDD70` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 106 record 6 (65:24): (0, 0)-(0, 0) 0x0 |
| apply | `0x44EBDDFC` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 107 record 2 (4:3): (875, 263)-(7382, 5242) 3x1 |
| apply | `0x44EBDEF8` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 108 record 2 (4:3): (875, 263)-(7382, 5242) 1x17 |
| apply | `0x44EBDF14` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 108 record 3 (2.39:1): (357, 1136)-(7900, 4369) 5x11 |
| apply | `0x44EBDF68` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 108 record 6 (65:24): (357, 1427)-(7900, 4078) 5x9 |
| apply | `0x44EBDFF4` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 109 record 2 (4:3): (875, 263)-(7382, 5242) 1x15 |
| apply | `0x44EBE010` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 109 record 3 (2.39:1): (357, 1136)-(7900, 4369) 5x9 |
| apply | `0x44EBE064` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 109 record 6 (65:24): (357, 1427)-(7900, 4078) 5x7 |
| apply | `0x44EBE0F0` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 110 record 2 (4:3): (875, 263)-(7382, 5242) 1x13 |
| apply | `0x44EBE10C` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 110 record 3 (2.39:1): (357, 1136)-(7900, 4369) 5x7 |
| apply | `0x44EBE160` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 110 record 6 (65:24): (357, 1427)-(7900, 4078) 5x5 |
| apply | `0x44EBE1EC` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 111 record 2 (4:3): (875, 263)-(7382, 5242) 1x11 |
| apply | `0x44EBE208` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 111 record 3 (2.39:1): (357, 1136)-(7900, 4369) 5x5 |
| apply | `0x44EBE25C` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 111 record 6 (65:24): (357, 1427)-(7900, 4078) 5x3 |
| apply | `0x44EBE2E8` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 112 record 2 (4:3): (875, 263)-(7382, 5242) 1x9 |
| apply | `0x44EBE304` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 112 record 3 (2.39:1): (357, 1136)-(7900, 4369) 5x3 |
| apply | `0x44EBE358` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 112 record 6 (65:24): (357, 1427)-(7900, 4078) 5x1 |
| apply | `0x44EBE3E4` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 113 record 2 (4:3): (875, 263)-(7382, 5242) 1x7 |
| apply | `0x44EBE400` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 113 record 3 (2.39:1): (357, 1136)-(7900, 4369) 5x1 |
| apply | `0x44EBE454` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 113 record 6 (65:24): (0, 0)-(0, 0) 0x0 |
| apply | `0x44EBE4E0` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 114 record 2 (4:3): (875, 263)-(7382, 5242) 1x5 |
| apply | `0x44EBE550` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 114 record 6 (65:24): (0, 0)-(0, 0) 0x0 |
| apply | `0x44EBE5DC` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 115 record 2 (4:3): (875, 263)-(7382, 5242) 1x3 |
| apply | `0x44EBE64C` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 115 record 6 (65:24): (0, 0)-(0, 0) 0x0 |
| apply | `0x44EBE6D8` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 116 record 2 (4:3): (875, 263)-(7382, 5242) 1x1 |
| apply | `0x44EBE7F0` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 117 record 3 (2.39:1): (357, 1136)-(7900, 4369) 3x11 |
| apply | `0x44EBE844` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 117 record 6 (65:24): (357, 1427)-(7900, 4078) 3x9 |
| apply | `0x44EBE8EC` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 118 record 3 (2.39:1): (357, 1136)-(7900, 4369) 3x9 |
| apply | `0x44EBE940` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 118 record 6 (65:24): (357, 1427)-(7900, 4078) 3x7 |
| apply | `0x44EBE9E8` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 119 record 3 (2.39:1): (357, 1136)-(7900, 4369) 3x7 |
| apply | `0x44EBEA3C` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 119 record 6 (65:24): (357, 1427)-(7900, 4078) 3x5 |
| apply | `0x44EBEAE4` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 120 record 3 (2.39:1): (357, 1136)-(7900, 4369) 3x5 |
| apply | `0x44EBEB38` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 120 record 6 (65:24): (357, 1427)-(7900, 4078) 3x3 |
| apply | `0x44EBEBE0` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 121 record 3 (2.39:1): (357, 1136)-(7900, 4369) 3x3 |
| apply | `0x44EBEC34` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 121 record 6 (65:24): (357, 1427)-(7900, 4078) 3x1 |
| apply | `0x44EBECDC` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 122 record 3 (2.39:1): (357, 1136)-(7900, 4369) 3x1 |
| apply | `0x44EBED30` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 122 record 6 (65:24): (0, 0)-(0, 0) 0x0 |
| apply | `0x44EBEE2C` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 123 record 6 (65:24): (0, 0)-(0, 0) 0x0 |
| apply | `0x44EBEF28` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 124 record 6 (65:24): (0, 0)-(0, 0) 0x0 |
| apply | `0x44EBF0CC` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 126 record 3 (2.39:1): (357, 1136)-(7900, 4369) 1x11 |
| apply | `0x44EBF120` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 126 record 6 (65:24): (357, 1427)-(7900, 4078) 1x9 |
| apply | `0x44EBF1C8` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 127 record 3 (2.39:1): (357, 1136)-(7900, 4369) 1x9 |
| apply | `0x44EBF21C` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 127 record 6 (65:24): (357, 1427)-(7900, 4078) 1x7 |
| apply | `0x44EBF2C4` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 128 record 3 (2.39:1): (357, 1136)-(7900, 4369) 1x7 |
| apply | `0x44EBF318` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 128 record 6 (65:24): (357, 1427)-(7900, 4078) 1x5 |
| apply | `0x44EBF3C0` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 129 record 3 (2.39:1): (357, 1136)-(7900, 4369) 1x5 |
| apply | `0x44EBF414` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 129 record 6 (65:24): (357, 1427)-(7900, 4078) 1x3 |
| apply | `0x44EBF4BC` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 130 record 3 (2.39:1): (357, 1136)-(7900, 4369) 1x3 |
| apply | `0x44EBF510` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 130 record 6 (65:24): (357, 1427)-(7900, 4078) 1x1 |
| apply | `0x44EBF5B8` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 131 record 3 (2.39:1): (357, 1136)-(7900, 4369) 1x1 |
| apply | `0x44EBF60C` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 131 record 6 (65:24): (0, 0)-(0, 0) 0x0 |
| apply | `0x44EBF708` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 132 record 6 (65:24): (0, 0)-(0, 0) 0x0 |
| apply | `0x44EBF804` | 28 | photo-areas: focus-point grid 0xa02a4c470 set 133 record 6 (65:24): (0, 0)-(0, 0) 0x0 |
| apply | `0x44EC7E70` | 28 | photo-areas: focus-point grid 0xa02a5ce38 set 0 record 2 (4:3): (1187, 619)-(7069, 4885) 45x29 |
| apply | `0x44EC7E8C` | 28 | photo-areas: focus-point grid 0xa02a5ce38 set 0 record 3 (2.39:1): (797, 1057)-(7459, 4447) 51x23 |
| apply | `0x44EC7EE0` | 28 | photo-areas: focus-point grid 0xa02a5ce38 set 0 record 6 (65:24): (797, 1349)-(7459, 4155) 51x19 |
| apply | `0x44EC7F6C` | 28 | photo-areas: focus-point grid 0xa02a5ce38 set 1 record 2 (4:3): (875, 263)-(7383, 5243) 25x17 |
| apply | `0x44EC7F88` | 28 | photo-areas: focus-point grid 0xa02a5ce38 set 1 record 3 (2.39:1): (357, 1136)-(7901, 4370) 29x11 |
| apply | `0x44EC7FDC` | 28 | photo-areas: focus-point grid 0xa02a5ce38 set 1 record 6 (65:24): (357, 1427)-(7901, 4079) 29x9 |
| apply | `0x44EC8068` | 28 | photo-areas: focus-point grid 0xa02a5ce38 set 2 record 2 (4:3): (875, 263)-(7383, 5243) 25x17 |
| apply | `0x44EC8084` | 28 | photo-areas: focus-point grid 0xa02a5ce38 set 2 record 3 (2.39:1): (357, 1136)-(7901, 4370) 29x11 |
| apply | `0x44EC80D8` | 28 | photo-areas: focus-point grid 0xa02a5ce38 set 2 record 6 (65:24): (357, 1427)-(7901, 4079) 29x9 |
| apply | `0x44EC8164` | 28 | photo-areas: focus-point grid 0xa02a5ce38 set 3 record 2 (4:3): (875, 263)-(7383, 5243) 25x17 |
| apply | `0x44EC8180` | 28 | photo-areas: focus-point grid 0xa02a5ce38 set 3 record 3 (2.39:1): (357, 1136)-(7901, 4370) 29x11 |
| apply | `0x44EC81D4` | 28 | photo-areas: focus-point grid 0xa02a5ce38 set 3 record 6 (65:24): (357, 1427)-(7901, 4079) 29x9 |
| apply | `0x44EC8260` | 28 | photo-areas: focus-point grid 0xa02a5ce38 set 4 record 2 (4:3): (875, 263)-(7382, 5243) 23x15 |
| apply | `0x44EC827C` | 28 | photo-areas: focus-point grid 0xa02a5ce38 set 4 record 3 (2.39:1): (357, 1136)-(7900, 4370) 27x9 |
| apply | `0x44EC82D0` | 28 | photo-areas: focus-point grid 0xa02a5ce38 set 4 record 6 (65:24): (357, 1427)-(7900, 4079) 27x7 |
| apply | `0x44EC835C` | 28 | photo-areas: focus-point grid 0xa02a5ce38 set 5 record 2 (4:3): (876, 263)-(7383, 5242) 23x15 |
| apply | `0x44EC8378` | 28 | photo-areas: focus-point grid 0xa02a5ce38 set 5 record 3 (2.39:1): (358, 1136)-(7901, 4369) 27x9 |
| apply | `0x44EC83CC` | 28 | photo-areas: focus-point grid 0xa02a5ce38 set 5 record 6 (65:24): (358, 1427)-(7901, 4078) 27x7 |
| apply | `0x44EC8458` | 28 | photo-areas: focus-point grid 0xa02a5ce38 set 6 record 2 (4:3): (875, 263)-(7383, 5243) 17x13 |
| apply | `0x44EC8474` | 28 | photo-areas: focus-point grid 0xa02a5ce38 set 6 record 3 (2.39:1): (357, 1136)-(7901, 4370) 21x7 |
| apply | `0x44EC84C8` | 28 | photo-areas: focus-point grid 0xa02a5ce38 set 6 record 6 (65:24): (357, 1427)-(7901, 4079) 21x5 |
| apply | `0x44EC8554` | 28 | photo-areas: focus-point grid 0xa02a5ce38 set 7 record 2 (4:3): (810, 214)-(7446, 5290) 25x17 |
| apply | `0x44EC8570` | 28 | photo-areas: focus-point grid 0xa02a5ce38 set 7 record 3 (2.39:1): (292, 1087)-(7964, 4417) 29x11 |
| apply | `0x44EC85C4` | 28 | photo-areas: focus-point grid 0xa02a5ce38 set 7 record 6 (65:24): (292, 1378)-(7964, 4126) 29x9 |
| apply | `0x44EC8650` | 28 | photo-areas: focus-point grid 0xa02a5ce38 set 8 record 2 (4:3): (810, 214)-(7446, 5290) 25x17 |
| apply | `0x44EC866C` | 28 | photo-areas: focus-point grid 0xa02a5ce38 set 8 record 3 (2.39:1): (292, 1087)-(7964, 4417) 29x11 |
| apply | `0x44EC86C0` | 28 | photo-areas: focus-point grid 0xa02a5ce38 set 8 record 6 (65:24): (292, 1378)-(7964, 4126) 29x9 |
| apply | `0x44EC9490` | 4 | photo-areas: area -> preview class table, area 2: 2 (5:4) -> 3 (4:3) |
| apply | `0x44EC9494` | 4 | photo-areas: area -> preview class table 0xa02a5e490 area 3: 0 -> 5 (2.39:1) |
| apply | `0x44EC94A0` | 4 | photo-areas: area -> preview class table 0xa02a5e490 area 6: 1 -> 6 (65:24) |
| apply | `0x44EFF6C0` | 12 | photo-areas: raw table 0xa0297a520 slot 2 |
| apply | `0x44EFF6CC` | 12 | photo-areas: raw table 0xa0297a520 slot 3 (2.39:1) |
| apply | `0x44EFF6F0` | 12 | photo-areas: raw table 0xa0297a520 slot 6 (65:24) |
| apply | `0x44EFF72C` | 12 | photo-areas: jpeg_lms table 0xa0297a568 slot 2 |
| apply | `0x44EFF738` | 12 | photo-areas: jpeg_lms table 0xa0297a568 slot 3 (2.39:1) |
| apply | `0x44EFF75C` | 12 | photo-areas: jpeg_lms table 0xa0297a568 slot 6 (65:24) |
| apply | `0x44EFF84C` | 12 | photo-areas: window table 0xa0297a5b0 slot 2 |
| apply | `0x44EFF858` | 12 | photo-areas: window table 0xa0297a5b0 slot 3 (2.39:1) |
| apply | `0x44EFF87C` | 12 | photo-areas: window table 0xa0297a5b0 slot 6 (65:24) |
| apply | `0x44EFF8A8` | 4 | photo-areas: origin table slot 2: (460, 0) |
| apply | `0x44EFF8AC` | 4 | photo-areas: origin table slot 3: (0, 1024) |
| apply | `0x44EFF8B8` | 4 | photo-areas: origin table slot 6: (0, 1228) |
| apply | `0x44EFF8CC` | 4 | photo-areas: quarter_raw table 0xa0297a5f8 slot 2 |
| apply | `0x44EFF8D0` | 4 | photo-areas: quarter_raw table 0xa0297a5f8 slot 3 (2.39:1) |
| apply | `0x44EFF8DC` | 4 | photo-areas: quarter_raw table 0xa0297a5f8 slot 6 (65:24) |
| apply | `0x44EFF8F0` | 4 | photo-areas: quarter_jpeg table 0xa0297a640 slot 2 |
| apply | `0x44EFF8F4` | 4 | photo-areas: quarter_jpeg table 0xa0297a640 slot 3 (2.39:1) |
| apply | `0x44EFF900` | 4 | photo-areas: quarter_jpeg table 0xa0297a640 slot 6 (65:24) |
| apply | `0x44EFF940` | 24 | photo-areas: jpeg_out table 0xa0297a688 slot 2 |
| apply | `0x44EFF958` | 24 | photo-areas: jpeg_out table 0xa0297a688 slot 3 (2.39:1) |
| apply | `0x44EFF9A0` | 24 | photo-areas: jpeg_out table 0xa0297a688 slot 6 (65:24) |
| apply | `0x44EFFA1C` | 24 | photo-areas: crop-edge tables 0xa0297a6d0/0xa0297a718 slot 2 (shared entry) |
| apply | `0x44EFFA34` | 24 | photo-areas: crop-edge tables 0xa0297a6d0/0xa0297a718 slot 3 (shared entry) |
| apply | `0x44EFFA7C` | 24 | photo-areas: crop-edge tables 0xa0297a6d0/0xa0297a718 slot 6 (shared entry) |
| apply | `0x44EFFAE4` | 4 | photo-areas: display-size row 2 area 2: (960, 768) -> (1024, 768) |
| apply | `0x44EFFAE8` | 4 | photo-areas: display-size row 2 area 3: (1024, 680) -> (1024, 428) |
| apply | `0x44EFFAF4` | 4 | photo-areas: display-size row 2 area 6: (1024, 576) -> (1024, 376) |
| apply | `0x44EFFB08` | 4 | photo-areas: display-size row 0 area 2: (600, 480) -> (640, 480) |
| apply | `0x44EFFB0C` | 4 | photo-areas: display-size row 0 area 3: (640, 424) -> (640, 264) |
| apply | `0x44EFFB18` | 4 | photo-areas: display-size row 0 area 6: (640, 360) -> (640, 236) |
| apply | `0x44EFFB2C` | 4 | photo-areas: display-size row 1 area 2: (300, 240) -> (320, 240) |
| apply | `0x44EFFB30` | 4 | photo-areas: display-size row 1 area 3: (320, 212) -> (320, 132) |
| apply | `0x44EFFB3C` | 4 | photo-areas: display-size row 1 area 6: (320, 180) -> (320, 116) |
| apply | `0x44EFFB50` | 4 | photo-areas: display-size row 3 area 2: (1200, 960) -> (1280, 960) |
| apply | `0x44EFFB54` | 4 | photo-areas: display-size row 3 area 3: (1280, 852) -> (1280, 532) |
| apply | `0x44EFFB60` | 4 | photo-areas: display-size row 3 area 6: (1280, 720) -> (1280, 472) |
| apply | `0x44EFFB74` | 4 | photo-areas: display-size row 4 area 2: (1320, 1056) -> (1440, 1080) |
| apply | `0x44EFFB78` | 4 | photo-areas: display-size row 4 area 3: (1608, 1072) -> (1920, 800) |
| apply | `0x44EFFB84` | 4 | photo-areas: display-size row 4 area 6: (1920, 1080) -> (1920, 708) |
| apply | `0x44EFFB98` | 4 | photo-areas: display-size row 5 area 2: (880, 704) -> (960, 720) |
| apply | `0x44EFFB9C` | 4 | photo-areas: display-size row 5 area 3: (1080, 720) -> (1280, 532) |
| apply | `0x44EFFBA8` | 4 | photo-areas: display-size row 5 area 6: (1280, 720) -> (1280, 472) |
| apply | `0x44EFFBBC` | 4 | photo-areas: display-size row 6 area 2: (440, 352) -> (480, 360) |
| apply | `0x44EFFBC0` | 4 | photo-areas: display-size row 6 area 3: (552, 368) -> (640, 264) |
| apply | `0x44EFFBCC` | 4 | photo-areas: display-size row 6 area 6: (640, 360) -> (640, 236) |
| apply | `0x44EFFBE0` | 4 | photo-areas: display-size row 7 area 2: (240, 192) -> (256, 192) |
| apply | `0x44EFFBE4` | 4 | photo-areas: display-size row 7 area 3: (288, 192) -> (384, 160) |
| apply | `0x44EFFBF0` | 4 | photo-areas: display-size row 7 area 6: (384, 216) -> (384, 140) |
| apply | `0x44F010B0` | 8 | photo-areas: block table 0xa02a960a0 slot 2 -> k0_still_178 |
| apply | `0x44F010B8` | 8 | photo-areas: block table 0xa02a960a0 slot 3 -> k0 |
| apply | `0x44F010D0` | 8 | photo-areas: block table 0xa02a960a0 slot 6 -> k0 |
| apply | `0x44F01120` | 8 | photo-areas: kind 0x18 table 0xa02a96110 slot 2 -> FX block 0xa0297cc48 |
| apply | `0x44F01128` | 8 | photo-areas: kind 0x18 table 0xa02a96110 slot 3 -> FX block 0xa0297cc48 (as 16:9) |
| apply | `0x44F01140` | 8 | photo-areas: kind 0x18 table 0xa02a96110 slot 6 -> FX block 0xa0297cc48 (as 16:9) |
| apply | `0x44F01170` | 8 | photo-areas: block table 0xa02a96160 slot 2 -> k1_live_178 |
| apply | `0x44F01178` | 8 | photo-areas: block table 0xa02a96160 slot 3 -> k1 |
| apply | `0x44F01190` | 8 | photo-areas: block table 0xa02a96160 slot 6 -> k1 |
| apply | `0x44F011C0` | 8 | photo-areas: block table 0xa02a961b0 slot 2 -> s0_still_38 |
| apply | `0x44F011C8` | 8 | photo-areas: block table 0xa02a961b0 slot 3 -> s0 |
| apply | `0x44F011E0` | 8 | photo-areas: block table 0xa02a961b0 slot 6 -> s0 |
| apply | `0x44F01230` | 8 | photo-areas: kind 0x18 table 0xa02a96220 slot 2 -> FX block 0xa0297dd04 |
| apply | `0x44F01238` | 8 | photo-areas: kind 0x18 table 0xa02a96220 slot 3 -> FX block 0xa0297dd04 (as 16:9) |
| apply | `0x44F01250` | 8 | photo-areas: kind 0x18 table 0xa02a96220 slot 6 -> FX block 0xa0297dd04 (as 16:9) |
| apply | `0x44F01280` | 8 | photo-areas: block table 0xa02a96270 slot 2 -> s1_live_38 |
| apply | `0x44F01288` | 8 | photo-areas: block table 0xa02a96270 slot 3 -> s1 / single-arm geometry / crop metadata |
| apply | `0x44F012A0` | 8 | photo-areas: block table 0xa02a96270 slot 6 -> s1 |
| apply | `0x44F027C8` | 8 | photo-areas: live-view geometry jump table A02A977B8 slot 2: 0x410664ec (all-zero descriptor) -> cave_geom43 |
| apply | `0x44F027D0` | 8 | photo-areas: live-view geometry jump table 0xa02a977b8 slot 3: 0x410664ec (all-zero descriptor) -> case |
| apply | `0x44F027E8` | 8 | photo-areas: live-view geometry jump table 0xa02a977b8 slot 6: 0x410664ec (all-zero descriptor) -> case |
| revert | `0x402CE18C` | 4 | log: 402CE18C: c9764539 -> bl lg_va_cmp_a |
| revert | `0x402CE1F0` | 4 | log: 402CE1F0: ca760539 -> bl lg_va_store_a |
| revert | `0x402D1AA4` | 4 | log: 402D1AA4: d1ffff17 -> b lg_va_sel0 |
| revert | `0x402D1CF8` | 4 | log: 402D1CF8: a6ffff17 -> b lg_va_sel1 |
| revert | `0x402D5DBC` | 4 | log: 402D5DBC: e8764539 -> bl lg_va_cmp_b |
| revert | `0x402D5E10` | 4 | log: 402D5E10: e8760539 -> bl lg_va_store_b |
| revert | `0x402F3360` | 4 | h265: H.265 bitrate selector |
| revert | `0x402F6124` | 4 | h265: HB2 protection timer |
| revert | `0x402F6128` | 4 | h265: HB2 protection timer |
| revert | `0x402F6158` | 4 | h265: HB2 protection timer |
| revert | `0x40325D48` | 4 | stars: shared star tier_star_set |
| revert | `0x4032DC64` | 4 | stars: shared star tier_star_res_idx |
| revert | `0x4032DD34` | 4 | stars: shared star tier_star_res_val |
| revert | `0x40386BA4` | 4 | anamorphic: GUI AF display: bl 40387648 -> bl ap_af_rect_hook |
| revert | `0x40386BE8` | 4 | anamorphic: GUI AF display, lit AF points: bl 403EB928 -> bl ap_af_points_hook |
| revert | `0x40386D54` | 4 | anamorphic: GUI AF display: bl 40387648 -> bl ap_af_rect_hook |
| revert | `0x40386E30` | 4 | anamorphic: GUI AF display: bl 40387648 -> bl ap_af_rect_hook |
| revert | `0x40387890` | 4 | anamorphic: GUI AF display: bl 40387648 -> bl ap_af_rect_hook |
| revert | `0x40389B68` | 4 | opengate-nraw: zoom_display_bounds_hook |
| revert | `0x403ACCE8` | 4 | pre-capture hook/data 0x24cce8 |
| revert | `0x403EC398` | 4 | opengate-nraw: Q3: hook gui_get: b 410D5EC8: GUI property get; 05001261h reads Fine as High and Basic as Normal |
| revert | `0x403EC594` | 4 | opengate-nraw: data-store session end -> ds_session_end_hook |
| revert | `0x403EC5C8` | 4 | opengate-nraw: data-store session end -> ds_session_end_hook |
| revert | `0x403EE56C` | 8 | log: icon table address (403EE56C, 4032DC34 stores it) -> L1 copy |
| revert | `0x40413504` | 4 | opengate-nraw: nav_class_a_hook |
| revert | `0x40413530` | 4 | opengate-nraw: nav_aspect_a_hook |
| revert | `0x40413574` | 4 | opengate-nraw: nav_class_b_hook |
| revert | `0x404135C0` | 4 | opengate-nraw: nav_aspect_b_hook |
| revert | `0x40413724` | 4 | anamorphic: zoom navigator 4041333C background: str x9,[sp,#0x48] -> bl ap_nav_bg_x9 |
| revert | `0x40413878` | 4 | opengate-nraw: zoom_area_hook |
| revert | `0x40413B58` | 4 | anamorphic: zoom navigator 4041333C background: str x8,[sp,#0x48] -> bl ap_nav_bg_x8 |
| revert | `0x40415B7C` | 4 | anamorphic: corner marks 404158D4, fixed-table bars: tbz w20,#0,40415E08 -> b ap_corner_table_tail |
| revert | `0x40416294` | 4 | anamorphic: corner marks 404158D4, computed bars: tbnz w20,#0,40415B80 -> b ap_corner_calc_tail |
| revert | `0x4041A868` | 4 | log: 4041A868: 3b000014 -> b lg_icon_tail |
| revert | `0x4043BED4` | 4 | anamorphic: touch gesture handler: bl 4043C234 -> bl ap_touch_point_hook |
| revert | `0x4043BFA0` | 4 | anamorphic: touch gesture handler: bl 4043C234 -> bl ap_touch_point_hook |
| revert | `0x4043BFB8` | 4 | anamorphic: touch gesture handler: bl 4043C234 -> bl ap_touch_point_hook |
| revert | `0x4043BFC4` | 4 | anamorphic: touch gesture handler: bl 4043C234 -> bl ap_touch_point_hook |
| revert | `0x4043C0E8` | 4 | anamorphic: touch gesture handler: bl 4043C234 -> bl ap_touch_point_hook |
| revert | `0x40464D18` | 4 | opengate-nraw: zoom_area_hook |
| revert | `0x40464F34` | 4 | opengate-nraw: zoom_area_hook |
| revert | `0x40465960` | 4 | opengate-nraw: zoom_area_hook |
| revert | `0x40466520` | 4 | opengate-nraw: zoom_area_hook |
| revert | `0x404D9994` | 4 | opengate-nraw: relocate i-menu constant |
| revert | `0x404D9998` | 4 | opengate-nraw: relocate i-menu constant |
| revert | `0x404D999C` | 4 | opengate-nraw: relocate i-menu constant |
| revert | `0x404D99A0` | 4 | opengate-nraw: relocate i-menu constant |
| revert | `0x404D99BC` | 4 | opengate-nraw: relocate i-menu constant |
| revert | `0x404D9AC4` | 4 | opengate-nraw: relocate i-menu constant |
| revert | `0x404D9AC8` | 4 | opengate-nraw: relocate i-menu constant |
| revert | `0x404D9ACC` | 4 | opengate-nraw: relocate i-menu constant |
| revert | `0x404D9AD0` | 4 | opengate-nraw: relocate i-menu constant |
| revert | `0x404D9B98` | 4 | opengate-nraw: i_list_apply_hook |
| revert | `0x404DC334` | 4 | opengate-nraw: i_current_hook |
| revert | `0x404E49B8` | 4 | opengate-nraw: relocate i-menu constant |
| revert | `0x404E49BC` | 4 | opengate-nraw: relocate i-menu constant |
| revert | `0x404E49C0` | 4 | opengate-nraw: relocate i-menu constant |
| revert | `0x404E49C4` | 4 | opengate-nraw: relocate i-menu constant |
| revert | `0x404E49C8` | 4 | opengate-nraw: relocate i-menu constant |
| revert | `0x404E49D4` | 4 | opengate-nraw: relocate i-menu constant |
| revert | `0x404E49F0` | 4 | opengate-nraw: relocate i-menu constant |
| revert | `0x404E4AB0` | 4 | opengate-nraw: i_dial_apply_hook |
| revert | `0x404E4CB0` | 4 | opengate-nraw: i_dial_current_hook |
| revert | `0x404F8DA0` | 4 | prores: shooting display: CODEC name by the stored choice |
| revert | `0x4056C654` | 4 | opengate-nraw: menu_list_base_hook |
| revert | `0x4056C734` | 4 | opengate-nraw: menu_list_match_hook |
| revert | `0x4056C73C` | 4 | opengate-nraw: list bound = 16 + 83*24 |
| revert | `0x4056CDE4` | 4 | log: 4056CDE4: file type row value "N-Log" -> "Log": movz w9,#0x2d4e -> #0x6f4c ("Lo") |
| revert | `0x4056CDEC` | 4 | log: 4056CDEC: movk w9,#0x6f4c,lsl #16 -> #0x67 ("g", NUL) |
| revert | `0x4056CE58` | 4 | log: 4056CE58: file type row value "N-Log" -> "Log": movz w9,#0x2d4e -> #0x6f4c ("Lo") |
| revert | `0x4056CE60` | 4 | log: 4056CE60: movk w9,#0x6f4c,lsl #16 -> #0x67 ("g", NUL) |
| revert | `0x4056CED4` | 4 | log: 4056CED4: file type row value "N-Log" -> "Log": movz w9,#0x2d4e -> #0x6f4c ("Lo") |
| revert | `0x4056CEDC` | 4 | log: 4056CEDC: movk w9,#0x6f4c,lsl #16 -> #0x67 ("g", NUL) |
| revert | `0x4056CF50` | 4 | log: 4056CF50: file type row value "N-Log" -> "Log": movz w9,#0x2d4e -> #0x6f4c ("Lo") |
| revert | `0x4056CF58` | 4 | log: 4056CF58: movk w9,#0x6f4c,lsl #16 -> #0x67 ("g", NUL) |
| revert | `0x40570324` | 4 | opengate-nraw: menu_select_base_hook |
| revert | `0x40570334` | 4 | opengate-nraw: selection table count 83 |
| revert | `0x4057038C` | 4 | opengate-nraw: menu_apply_hook |
| revert | `0x40572940` | 4 | show selected menu item 0x2e38 |
| revert | `0x4057295C` | 4 | show selected menu item 0x311b |
| revert | `0x40572978` | 4 | show selected menu item 0x310f |
| revert | `0x40572CF0` | 4 | opengate-nraw: Q3: exact 05001261h value for the menu row text (bypass the GUI projection) |
| revert | `0x40572D20` | 4 | opengate-nraw: Q3: hook list: strb wzr,[sp,#0xc]: video menu list, row 3118h value text for values other than 0/1 |
| revert | `0x40572E10` | 4 | opengate-nraw: menu_summary_base_hook |
| revert | `0x40572E44` | 4 | opengate-nraw: summary counter starts -83 |
| revert | `0x40572EA0` | 4 | opengate-nraw: menu_summary_match_hook |
| revert | `0x405D9714` | 4 | pixelshift: P3 photo menu entry: hide only 0x2CAA (mov w2,#1) |
| revert | `0x4064D054` | 4 | prores: playback information: name by the remembered grade |
| revert | `0x4064D718` | 4 | log: 4064D718: c9a98552 -> b lg_pb_label |
| revert | `0x4064D960` | 4 | opengate-nraw: Q3: hook play: mov w9,#0x2d4e: playback detail page, N-RAW codec name |
| revert | `0x406820F4` | 4 | log: 406820F4: bl 403FB4AC -> bl lg_pb_info |
| revert | `0x406AAD0C` | 4 | stars: shared star tier_star_force |
| revert | `0x406C0280` | 4 | opengate-nraw: fx_icon_hook |
| revert | `0x406C0390` | 4 | opengate-nraw: Q3: hook attr: bl 406BCD34: DCF attribute builder, last field (RAW flag); then the tier byte |
| revert | `0x406C196C` | 4 | log: 406C196C: 013d0054 -> b lg_keyclass_hook |
| revert | `0x406C1988` | 4 | log: 406C1988: 3515891a -> b lg_keycount_hook |
| revert | `0x406C1FA4` | 4 | log: 406C1FA4: bl 4127A900 -> bl lg_cc_copy_hook |
| revert | `0x406C1FA8` | 4 | log: 406C1FA8: 68ba0011 -> b lg_cc_next_hook |
| revert | `0x406D05FC` | 4 | log: 406D05FC: a1ffff17 -> b lg_pc_parse_tail |
| revert | `0x406D2C9C` | 4 | opengate-nraw: nctg_height_hook |
| revert | `0x406D2D00` | 4 | opengate-nraw: Q3: hook label: ldr w8,[x0,#0x1c]: NCTG tag 24h writer, N-RAW case |
| revert | `0x406D2D94` | 4 | log: 406D2D94: e0030032 -> b lg_tag26_tail |
| revert | `0x406D30BC` | 4 | opengate-nraw: Q3: hook link: ldr w8,[x0,#0x1c]: NCTG tag 1015h writer, RAW partner quality class (N-RAW file type) |
| revert | `0x406D3150` | 4 | opengate-nraw: proxy_main_height_hook |
| revert | `0x406D3824` | 4 | opengate-nraw: nctg_crop_hook |
| revert | `0x406D3994` | 4 | log: 406D3994: ff0301d1 -> b lg_pc_write |
| revert | `0x4071131C` | 4 | opengate-nraw: playback_begin_hook |
| revert | `0x40711530` | 4 | opengate-nraw: playback_capture_hook |
| revert | `0x4071F5CC` | 4 | log: 4071F5CC: 1f0d0071 -> b lg_keys_gate |
| revert | `0x40747E7C` | 4 | log: HDMI 8-bit message id BB2h -> L1 copy (w2) |
| revert | `0x4074C2E8` | 4 | log: HDMI 8-bit message id BB2h -> L1 copy (w3) |
| revert | `0x4078E150` | 4 | opengate-nraw: og_aspect_class_hook |
| revert | `0x4078E1DC` | 4 | opengate-nraw: og_aspect_class_thumb_hook |
| revert | `0x40797088` | 4 | opengate-nraw: film_icon_hook |
| revert | `0x407995D0` | 4 | opengate-nraw: Q3: hook codec: bl 407B6958: playback movie block, codec class of the shown file; then the stash word |
| revert | `0x407A831C` | 4 | log: 407A831C: f37b48a9 -> b lg_pb_build |
| revert | `0x407D2EA8` | 4 | opengate-nraw: preview_full_page_hook |
| revert | `0x40841224` | 4 | opengate-nraw: Q3: PTP property read of 05001261h: report Fine as High, Basic as Normal |
| revert | `0x40841274` | 4 | opengate-nraw: Q3: PTP property read of 05001261h: report Fine as High, Basic as Normal |
| revert | `0x4084130C` | 4 | opengate-nraw: Q3: PTP property read of 05001261h: report Fine as High, Basic as Normal |
| revert | `0x4084138C` | 4 | opengate-nraw: Q3: PTP property read of 05001261h: report Fine as High, Basic as Normal |
| revert | `0x40864938` | 4 | pre-capture hook/data 0x704938 |
| revert | `0x4086E908` | 4 | pre-capture hook/data 0x70e908 |
| revert | `0x4086E918` | 4 | pre-capture hook/data 0x70e918 |
| revert | `0x4086E94C` | 4 | pre-capture hook/data 0x70e94c |
| revert | `0x408703E4` | 4 | pre-capture hook/data 0x7103e4 |
| revert | `0x408C0000` | 1992 | opengate-nraw: three independent full-height rows first, then all 80 factory mappings |
| revert | `0x408C1000` | 1008 | opengate-nraw: private remaining-time records, six low-rate full-height budgets |
| revert | `0x408C2000` | 3652 | opengate-nraw: 83 menu rows, OG first; original 80 row bytes retained |
| revert | `0x408C3000` | 664 | opengate-nraw: 83 row event pointers; three rows share the original corresponding-rate events |
| revert | `0x408C4000` | 528 | opengate-nraw: N-RAW 1 rows: OG first, then all 19 factory choices |
| revert | `0x408C4210` | 176 | opengate-nraw: Native inhibition codes; OG uses matching 30/25/24p code |
| revert | `0x408C42C0` | 528 | opengate-nraw: N-RAW 0 rows: OG first, then all 19 factory choices |
| revert | `0x408C44D0` | 176 | opengate-nraw: Native inhibition codes; OG uses matching 30/25/24p code |
| revert | `0x408C4580` | 88 | opengate-nraw: 22 native availability predicates, OG first |
| revert | `0x408C45D8` | 176 | opengate-nraw: 22 independent i-menu option indexes |
| revert | `0x408C4688` | 528 | opengate-nraw: 22 resource selectors, OG first; native paired star/no-star icons retained |
| revert | `0x408C4898` | 528 | opengate-nraw: 22 resource selectors, OG first; native paired star/no-star icons retained |
| revert | `0x408C4AA8` | 528 | opengate-nraw: 22 resource selectors, OG first; native paired star/no-star icons retained |
| revert | `0x408C4CB8` | 56 | opengate-nraw: N-RAW native reserved widget 0x48cd |
| revert | `0x408C4CF0` | 56 | opengate-nraw: N-RAW native reserved widget 0x48cd |
| revert | `0x408C4D28` | 80 | opengate-nraw: N-RAW row 19 widget records |
| revert | `0x408C4D78` | 56 | opengate-nraw: N-RAW native reserved widget 0x48ce |
| revert | `0x408C4DB0` | 56 | opengate-nraw: N-RAW native reserved widget 0x48ce |
| revert | `0x408C4DE8` | 80 | opengate-nraw: N-RAW row 20 widget records |
| revert | `0x408C4E38` | 56 | opengate-nraw: N-RAW native reserved widget 0x48cf |
| revert | `0x408C4E70` | 56 | opengate-nraw: N-RAW native reserved widget 0x48cf |
| revert | `0x408C4EA8` | 80 | opengate-nraw: N-RAW row 21 widget records |
| revert | `0x408C4EF8` | 56 | opengate-nraw: N-RAW native reserved widget 0x49c2 |
| revert | `0x408C4F30` | 56 | opengate-nraw: N-RAW native reserved widget 0x49c2 |
| revert | `0x408C4F68` | 80 | opengate-nraw: N-RAW row 19 widget records |
| revert | `0x408C4FB8` | 56 | opengate-nraw: N-RAW native reserved widget 0x49c3 |
| revert | `0x408C4FF0` | 56 | opengate-nraw: N-RAW native reserved widget 0x49c3 |
| revert | `0x408C5028` | 80 | opengate-nraw: N-RAW row 20 widget records |
| revert | `0x408C5078` | 56 | opengate-nraw: N-RAW native reserved widget 0x49c4 |
| revert | `0x408C50B0` | 56 | opengate-nraw: N-RAW native reserved widget 0x49c4 |
| revert | `0x408C50E8` | 80 | opengate-nraw: N-RAW row 21 widget records |
| revert | `0x40951000` | 1336 | opengate-nraw: Q3: Q3 code: sub-page entry/OK, list text, selector, bit rate, label, PTP, GUI get, 1015h class, attribute tier, movie block stash, playback, derived value |
| revert | `0x40953000` | 2112 | opengate-nraw: Q3: Q3 data: Fine/Basic bit-rate record tables, row items, texts |
| revert | `0x40954000` | 176 | opengate-nraw: Q3: N-RAW quality sub-page rows: High, Fine, Normal, Basic |
| revert | `0x409540B0` | 1792 | opengate-nraw: Q3: sub-page transition tables, one per row (stock table, OK action -> new OK) |
| revert | `0x409547B0` | 32 | opengate-nraw: Q3: sub-page transition table pointers |
| revert | `0x409547D0` | 40 | opengate-nraw: Q3: sub-page state callbacks (new entry, stock others) |
| revert | `0x409547F8` | 80 | opengate-nraw: Q3: sub-page page record (stock layout, four rows) |
| revert | `0x40957000` | 2016 | opengate-nraw: open-gate copies of the Q3 Fine/Basic record tables (8.3K 30/25/24p: 8268x5512, full-height rates) |
| revert | `0x40960000` | 11568 | opengate-nraw: D3 core, D4 policy/menu/time/icon, D5/D6 display, D7 cancel and Q3 joins; anamorphic: open-gate view_commit_hook, snapshot +0x1B8: bl 411871AC -> bl ap_window_hook; anamorphic: open-gate og_leave_display_hook: bl 411871AC -> bl ap_window_hook; anamorphic: paused movie page, end of C3 full-page static preview hooks: b 407D2EAC -> b ap_preview_tail |
| revert | `0x40970000` | 3200 | anamorphic: AP4 code (ap4_hooks.S) |
| revert | `0x40974000` | 5832 | anamorphic: submenu tables: layout (stock N-RAW, title 3153), 8 rows, 8 option tables (OK -> ap_sub_ok_hook), their pointers, B6h callbacks, page record, row 12 transition table |
| revert | `0x40980000` | 248 | shared bank and refresh code |
| revert | `0x40980F00` | 40 | shared feature mask and row callbacks |
| revert | `0x40990000` | 130520 | pixelshift: P1 PS3 code and read-only tables (merge, NEF decoder, NEFX writer, native adapter) |
| revert | `0x409D8000` | 968 | pixelshift: PS11 AF kernel |
| revert | `0x409DA000` | 2588 | pixelshift: P5 private progress events; P6 submenu page (layout, rows, row tables, page record) |
| revert | `0x409EC800` | 1156 | pixelshift: P7 PS11 review copy of the progress layout (title resource 2 -> "Last merge result") |
| revert | `0x409F0000` | 33917 | pre-capture code |
| revert | `0x40A00000` | 316 | prores: code: sub-page entry, OK, refresh wrapper, value texts |
| revert | `0x40A0013C` | 1228 | prores: code and tables: hardware type, bit-rate table, container label, playback check, shooting and playback display names |
| revert | `0x40A01000` | 272 | prores: sub-page layout (stock N-RAW quality layout, new title id) |
| revert | `0x40A01110` | 176 | prores: sub-page rows: four options |
| revert | `0x40A011C0` | 1792 | prores: sub-page transition tables, one per row |
| revert | `0x40A018C0` | 32 | prores: sub-page transition table pointers |
| revert | `0x40A018E0` | 40 | prores: sub-page state callbacks |
| revert | `0x40A01908` | 80 | prores: sub-page page record |
| revert | `0x40A10000` | 2048 | h265: H.265 code and mode tables |
| revert | `0x40A12000` | 7336 | h265: menu data: submenu layout, 11 x 5 rows, 5 option tables (OK -> tier_ok_hook), pointers, 17Dh callbacks, 11 page records; row 45 transition table; 45-row video menu table (new row at index 10) and pointers |
| revert | `0x40A20000` | 14752 | stars: derived H.265 plain icon PNGs |
| revert | `0x40A30000` | 1980 | shared final video menu rows |
| revert | `0x40A31000` | 360 | shared final video menu transition pointers |
| revert | `0x40A40F00` | 16 | stars: native H.265 and ProRes OK actions |
| revert | `0x40A41000` | 1676 | stars: combined star code and icon maps |
| revert | `0x40A50000` | 105802 | shared selected-feature strings |
| revert | `0x40A70000` | 464544 | shared 36 language offset tables |
| revert | `0x40B00000` | 2728 | log: Log code: three-choice recording and per-clip playback |
| revert | `0x40B08000` | 7936 | log: L1 colour tables (unchanged): RGB, NLG, M2 row, M1 base, Cpxs for S-Log3 (1) and Log3G10 (2); S-Log3 customcolor |
| revert | `0x40B0A000` | 768 | log: view assist: matrix / curve-B pointer tables of S-Log3 and Log3G10, 4 matrices, 4 curves (l2-data.json) |
| revert | `0x40B10000` | 3336 | log: submenu tables: layout (stock N-RAW, title "Log settings"), 3 rows, 3 option tables (OK -> lg_sub_ok_hook), their pointers, B5h callbacks, page record, Log row transition table |
| revert | `0x40B20000` | 149928 | log: icon table: stock 6242 entries + 4 L2 icons (6242..6245) + end record |
| revert | `0x40B48000` | 2256 | log: L2 icon PNGs: S-Log3 and Log3G10 fill/outline (icons/make_icons.py) |
| revert | `0x40CE9ACC` | 4 | prores: playback: accept apch, apcn, apcs, apco and remember the grade |
| revert | `0x40CED8EC` | 4 | opengate-nraw: proxy_sps_hook |
| revert | `0x40CEE4D0` | 4 | prores: sample-description writer: FourCC and encoder name by the stored choice |
| revert | `0x40CEEF10` | 4 | opengate-nraw: writer_close_hook |
| revert | `0x40D09384` | 4 | log: 40D09384: e2031faa -> bl lg_keys_close |
| revert | `0x40D1E5F4` | 4 | prores: bit-rate lookup: table by the stored choice |
| revert | `0x40D1E60C` | 4 | opengate-nraw: Q3: hook rate: add x1,sp,#4: RAW branch of the movie bit-rate record lookup |
| revert | `0x40D1E614` | 4 | opengate-nraw: remaining_table_hook |
| revert | `0x40D1E650` | 4 | opengate-nraw: RAW bit-rate record join -> tier_table_hook |
| revert | `0x40D1E664` | 4 | opengate-nraw: record_hook |
| revert | `0x40D1EB88` | 4 | prores: record service: type from the stored choice |
| revert | `0x40D1EB90` | 4 | prores: record service: accept types 0..3 (cmp w8,#4) |
| revert | `0x40D424F0` | 4 | pre-capture hook/data 0xbe24f0 |
| revert | `0x40D49044` | 4 | pre-capture hook/data 0xbe9044 |
| revert | `0x40E8DB88` | 4 | opengate-nraw: Q3: hook selector: ldr w9,[x8,#0x398]: Tenc rate selector, N-RAW quality of the image info |
| revert | `0x40E8DBAC` | 4 | opengate-nraw: rate_hook |
| revert | `0x40E99798` | 4 | pre-capture hook/data 0xd39798 |
| revert | `0x40E997C8` | 4 | pre-capture hook/data 0xd397c8 |
| revert | `0x40EA3638` | 4 | pre-capture hook/data 0xd43638 |
| revert | `0x40EA9048` | 4 | pre-capture hook/data 0xd49048 |
| revert | `0x40EA915C` | 12 | pre-capture hook/data 0xd4915c |
| revert | `0x40EA9FAC` | 4 | pre-capture hook/data 0xd49fac |
| revert | `0x40EAEB60` | 4 | pre-capture hook/data 0xd4eb60 |
| revert | `0x40EAEEEC` | 4 | pre-capture hook/data 0xd4eeec |
| revert | `0x40EAEF10` | 4 | pre-capture hook/data 0xd4ef10 |
| revert | `0x40EC4640` | 4 | pre-capture hook/data 0xd64640 |
| revert | `0x40EC6A8C` | 4 | pre-capture hook/data 0xd66a8c |
| revert | `0x40EC78D0` | 4 | log: 40EC78D0: ee820114 -> b lg_lv_clear |
| revert | `0x40F24E08` | 4 | pre-capture hook/data 0xdc4e08 |
| revert | `0x40F25C50` | 4 | opengate-nraw: menu_capture_cache_hook |
| revert | `0x40F2870C` | 4 | anamorphic: LV snapshot 40F28488: per-frame copy of the display object bl 4127A900 -> bl ap_frame_hook |
| revert | `0x40F28924` | 4 | opengate-nraw: af_class1_hook |
| revert | `0x40F302F8` | 4 | opengate-nraw: af_local_area_hook |
| revert | `0x40F32E34` | 4 | opengate-nraw: display_class_hook |
| revert | `0x40F32E58` | 4 | anamorphic: stock LV recompute 40F30108, first display: bl 411871AC -> bl ap_window_hook |
| revert | `0x40F32E74` | 4 | opengate-nraw: display_place_hook |
| revert | `0x40F349BC` | 4 | opengate-nraw: af_custom_grid_hook |
| revert | `0x40F34A48` | 4 | opengate-nraw: af_grid_hook |
| revert | `0x40F350E8` | 4 | opengate-nraw: af_class2_hook |
| revert | `0x40F35148` | 4 | opengate-nraw: display_class_hook |
| revert | `0x40F35174` | 4 | anamorphic: stock LV rebuild 40F35040, first display: bl 411871AC -> bl ap_window_hook |
| revert | `0x40F35190` | 4 | opengate-nraw: display_place_hook |
| revert | `0x40F38EA8` | 4 | opengate-nraw: Q3: hook derived_snapshot: bl 41012CF0: normalize only the capture capability snapshot after its complete table read |
| revert | `0x40F3E78C` | 4 | opengate-nraw: Q3: hook derived_update: str w0,[x19,#0x378]: normalize the capture snapshot single-item update for 05001261h |
| revert | `0x40F6FE90` | 4 | pre-capture hook/data 0xe0fe90 |
| revert | `0x40F6FF38` | 4 | pre-capture hook/data 0xe0ff38 |
| revert | `0x40F7938C` | 4 | opengate-nraw: configuration_hook |
| revert | `0x40F7A08C` | 4 | opengate-nraw: view_commit_hook |
| revert | `0x40F7BF9C` | 4 | opengate-nraw: og_apply_hook |
| revert | `0x40F7CC08` | 4 | opengate-nraw: og_apply_hook |
| revert | `0x40F815F4` | 4 | opengate-nraw: og_compare_exit_hook |
| revert | `0x40F96C90` | 4 | pre-capture hook/data 0xe36c90 |
| revert | `0x40F98C4C` | 4 | pre-capture hook/data 0xe38c4c |
| revert | `0x40F9A0B4` | 4 | pre-capture hook/data 0xe3a0b4 |
| revert | `0x41014B1C` | 4 | pre-capture hook/data 0xeb4b1c |
| revert | `0x41015D6C` | 4 | opengate-nraw: setting_normal_hook |
| revert | `0x41015F80` | 4 | opengate-nraw: setting_bank_normal_hook |
| revert | `0x410162EC` | 4 | shared menu-bank copy dispatcher |
| revert | `0x41048E1C` | 4 | pre-capture hook/data 0xee8e1c |
| revert | `0x4104DF14` | 4 | pre-capture hook/data 0xeedf14 |
| revert | `0x41055AC0` | 4 | opengate-nraw: af_geometry_hook |
| revert | `0x41055B38` | 4 | opengate-nraw: af_forward_hook |
| revert | `0x410567DC` | 4 | opengate-nraw: af_geometry_hook |
| revert | `0x4105693C` | 4 | opengate-nraw: af_inverse_hook |
| revert | `0x41059C60` | 4 | pre-capture hook/data 0xef9c60 |
| revert | `0x4105FE58` | 4 | opengate-nraw: display_size_hook |
| revert | `0x41062070` | 8 | opengate-nraw: half_plan_hook |
| revert | `0x41062100` | 4 | opengate-nraw: plan_height_hook |
| revert | `0x41062268` | 4 | opengate-nraw: frontend_block_hook |
| revert | `0x41064FA4` | 4 | opengate-nraw: coordinate_family_hook |
| revert | `0x4106578C` | 4 | opengate-nraw: half_size_hook |
| revert | `0x410658D0` | 4 | opengate-nraw: size_hook |
| revert | `0x410665F0` | 4 | opengate-nraw: half_extent_hook |
| revert | `0x41066A98` | 4 | opengate-nraw: inner_hook |
| revert | `0x410A590C` | 4 | opengate-nraw: nrmt_hook |
| revert | `0x410A6D0C` | 4 | opengate-nraw: crop_hook |
| revert | `0x410E71F8` | 4 | pre-capture hook/data 0xf871f8 |
| revert | `0x410E764C` | 4 | opengate-nraw: data-store session end -> ds_session_end_hook |
| revert | `0x410E7EE8` | 4 | opengate-nraw: data-store session end -> ds_session_end_hook |
| revert | `0x41116010` | 4 | log: 41116010: 0e00e0f2 -> b lg_m1_hook |
| revert | `0x41116CB4` | 4 | log: 41116CB4: 0b250b9b -> b lg_m2_hook |
| revert | `0x4111A198` | 4 | log: 4111A198: 75a24039 -> b lg_cpxs_hook |
| revert | `0x4111A508` | 4 | log: 4111A508: 0800e0f2 -> b lg_rgb_hook |
| revert | `0x4111A6D4` | 4 | log: 4111A6D4: 2129029b -> b lg_nlg_hook |
| revert | `0x4117185C` | 4 | opengate-nraw: driver_hook |
| revert | `0x41184DE8` | 4 | opengate-nraw: boot_reset_d8_hook |
| revert | `0x42B03034` | 4 | opengate-nraw: N-RAW dial wrap count |
| revert | `0x42B03098` | 8 | opengate-nraw: N-RAW selected-row availability table |
| revert | `0x42B1FAB4` | 4 | prores: Video file type page, value-to-string table: entry of value 4 |
| revert | `0x4327C5A0` | 8 | shared language directory 0 |
| revert | `0x4327C5A8` | 8 | shared language directory 1 |
| revert | `0x4327C5B0` | 8 | shared language directory 2 |
| revert | `0x4327C5B8` | 8 | shared language directory 3 |
| revert | `0x4327C5C0` | 8 | shared language directory 4 |
| revert | `0x4327C5C8` | 8 | shared language directory 5 |
| revert | `0x4327C5D0` | 8 | shared language directory 6 |
| revert | `0x4327C5D8` | 8 | shared language directory 7 |
| revert | `0x4327C5E0` | 8 | shared language directory 8 |
| revert | `0x4327C5E8` | 8 | shared language directory 9 |
| revert | `0x4327C5F0` | 8 | shared language directory 10 |
| revert | `0x4327C5F8` | 8 | shared language directory 11 |
| revert | `0x4327C600` | 8 | shared language directory 12 |
| revert | `0x4327C608` | 8 | shared language directory 13 |
| revert | `0x4327C610` | 8 | shared language directory 14 |
| revert | `0x4327C618` | 8 | shared language directory 15 |
| revert | `0x4327C620` | 8 | shared language directory 16 |
| revert | `0x4327C628` | 8 | shared language directory 17 |
| revert | `0x4327C630` | 8 | shared language directory 18 |
| revert | `0x4327C638` | 8 | shared language directory 19 |
| revert | `0x4327C640` | 8 | shared language directory 20 |
| revert | `0x4327C648` | 8 | shared language directory 21 |
| revert | `0x4327C650` | 8 | shared language directory 22 |
| revert | `0x4327C658` | 8 | shared language directory 23 |
| revert | `0x4327C660` | 8 | shared language directory 24 |
| revert | `0x4327C668` | 8 | shared language directory 25 |
| revert | `0x4327C670` | 8 | shared language directory 26 |
| revert | `0x4327C678` | 8 | shared language directory 27 |
| revert | `0x4327C680` | 8 | shared language directory 28 |
| revert | `0x4327C688` | 8 | shared language directory 29 |
| revert | `0x4327C690` | 8 | shared language directory 30 |
| revert | `0x4327C698` | 8 | shared language directory 31 |
| revert | `0x4327C6A0` | 8 | shared language directory 32 |
| revert | `0x4327C6A8` | 8 | shared language directory 33 |
| revert | `0x4327C6B0` | 8 | shared language directory 34 |
| revert | `0x4327C6B8` | 8 | shared language directory 35 |
| revert | `0x43A20EF8` | 16 | opengate-nraw: N-RAW option set: 22 entries |
| revert | `0x43C06AD8` | 4 | prores: Video file type page, option row at 0x3aa6ad8: label id |
| revert | `0x43C06B04` | 4 | prores: Video file type page, option row at 0x3aa6b04: label id |
| revert | `0x43C06E64` | 396 | log: tone page 495: N-Log rows labelled "Log", help 9AC/9AD -> L1 copies |
| revert | `0x43C2A650` | 1472 | prores: transition table of the reused row: enter the new state instead of the file type page |
| revert | `0x43DCFF4C` | 44 | pixelshift: P3 photo menu row 45 (item 0x2C13): PS3 label and help; PS11 no value column (as row 46) |
| revert | `0x43E27BE0` | 32 | pixelshift: P3 item 0x2C13 OK transition 0x286 -> psm_menu_action, target 0x1d (submenu) |
| revert | `0x43E27C00` | 32 | pixelshift: P3 item 0x2C13 OK transition 0x28b -> psm_menu_action, target 0x1d (submenu) |
| revert | `0x43E27C60` | 32 | pixelshift: P3 item 0x2C13 OK transition 0x29f -> psm_menu_action, target 0x1d (submenu) |
| revert | `0x43E27CA0` | 32 | pixelshift: P3 item 0x2C13 OK transition 0x2ae -> psm_menu_action, target 0x1d (submenu) |
| revert | `0x440C7B58` | 8 | stars: NCTG 24h: tier_star_nctg |
| revert | `0x440C7B60` | 8 | stars: NCTG 24h: tier_star_nctg |
| revert | `0x440C7B68` | 8 | stars: NCTG 24h: tier_hq_nctg |
| revert | `0x44CC8258` | 16 | opengate-nraw: populate existing spare N-RAW group 22 |
| revert | `0x44CC8268` | 16 | opengate-nraw: populate existing spare N-RAW group 23 |
| revert | `0x44CC8278` | 16 | opengate-nraw: populate existing spare N-RAW group 24 |
| revert | `0x44CD5AC8` | 16 | opengate-nraw: populate existing spare N-RAW group 22 |
| revert | `0x44CD5AD8` | 16 | opengate-nraw: populate existing spare N-RAW group 23 |
| revert | `0x44CD5AE8` | 16 | opengate-nraw: populate existing spare N-RAW group 24 |
| revert | `0x44CF5110` | 16 | opengate-nraw: N-RAW i-menu title: 22 localized resources |
| revert | `0x44CF5320` | 16 | opengate-nraw: existing N-RAW widget: 22 selectors |
| revert | `0x44CF5358` | 16 | opengate-nraw: existing N-RAW widget: 22 selectors |
| revert | `0x44CF5390` | 16 | opengate-nraw: existing N-RAW widget: 22 selectors |
| revert | `0x44CF53C8` | 16 | opengate-nraw: existing N-RAW widget: 22 selectors |
| revert | `0x44CF5400` | 16 | opengate-nraw: existing N-RAW widget: 22 selectors |
| revert | `0x44CF5438` | 16 | opengate-nraw: existing N-RAW widget: 22 selectors |
| revert | `0x44CF5470` | 16 | opengate-nraw: existing N-RAW widget: 22 selectors |
| revert | `0x44CF54A8` | 16 | opengate-nraw: existing N-RAW widget: 22 selectors |
| revert | `0x44CF54E0` | 16 | opengate-nraw: existing N-RAW widget: 22 selectors |
| revert | `0x44CF5518` | 16 | opengate-nraw: existing N-RAW widget: 22 selectors |
| revert | `0x44CF5550` | 16 | opengate-nraw: existing N-RAW widget: 22 selectors |
| revert | `0x44CF5588` | 16 | opengate-nraw: existing N-RAW widget: 22 selectors |
| revert | `0x44CF55C0` | 16 | opengate-nraw: existing N-RAW widget: 22 selectors |
| revert | `0x44CF55F8` | 16 | opengate-nraw: existing N-RAW widget: 22 selectors |
| revert | `0x44CF5630` | 16 | opengate-nraw: existing N-RAW widget: 22 selectors |
| revert | `0x44CF5668` | 16 | opengate-nraw: existing N-RAW widget: 22 selectors |
| revert | `0x44CF56A0` | 16 | opengate-nraw: existing N-RAW widget: 22 selectors |
| revert | `0x44CF56D8` | 16 | opengate-nraw: existing N-RAW widget: 22 selectors |
| revert | `0x44CF5710` | 16 | opengate-nraw: existing N-RAW widget: 22 selectors |
| revert | `0x44CF5748` | 16 | opengate-nraw: existing N-RAW widget: 22 selectors |
| revert | `0x44CF5780` | 16 | opengate-nraw: existing N-RAW widget: 22 selectors |
| revert | `0x44CF57B8` | 16 | opengate-nraw: existing N-RAW widget: 22 selectors |
| revert | `0x44CF57F0` | 16 | opengate-nraw: existing N-RAW widget: 22 selectors |
| revert | `0x44CF5828` | 16 | opengate-nraw: existing N-RAW widget: 22 selectors |
| revert | `0x44CF5860` | 16 | opengate-nraw: existing N-RAW widget: 22 selectors |
| revert | `0x44CF5898` | 16 | opengate-nraw: existing N-RAW widget: 22 selectors |
| revert | `0x44CF58D0` | 16 | opengate-nraw: existing N-RAW widget: 22 selectors |
| revert | `0x44CF5908` | 16 | opengate-nraw: existing N-RAW widget: 22 selectors |
| revert | `0x44CF5940` | 16 | opengate-nraw: existing N-RAW widget: 22 selectors |
| revert | `0x44CF5978` | 16 | opengate-nraw: existing N-RAW widget: 22 selectors |
| revert | `0x44CF59B0` | 16 | opengate-nraw: existing N-RAW widget: 22 selectors |
| revert | `0x44CF59E8` | 16 | opengate-nraw: existing N-RAW widget: 22 selectors |
| revert | `0x44CF5A20` | 16 | opengate-nraw: existing N-RAW widget: 22 selectors |
| revert | `0x44CF5A58` | 16 | opengate-nraw: existing N-RAW widget: 22 selectors |
| revert | `0x44CF5A90` | 16 | opengate-nraw: existing N-RAW widget: 22 selectors |
| revert | `0x44CF5AC8` | 16 | opengate-nraw: existing N-RAW widget: 22 selectors |
| revert | `0x44CF5B00` | 16 | opengate-nraw: existing N-RAW widget: 22 selectors |
| revert | `0x44CF5B38` | 16 | opengate-nraw: existing N-RAW widget: 22 selectors |
| revert | `0x44D11770` | 16 | opengate-nraw: N-RAW i-menu title: 22 localized resources |
| revert | `0x44D117B8` | 16 | opengate-nraw: existing N-RAW widget: 22 selectors |
| revert | `0x44D117F0` | 16 | opengate-nraw: existing N-RAW widget: 22 selectors |
| revert | `0x44D11828` | 16 | opengate-nraw: existing N-RAW widget: 22 selectors |
| revert | `0x44D11860` | 16 | opengate-nraw: existing N-RAW widget: 22 selectors |
| revert | `0x44D11898` | 16 | opengate-nraw: existing N-RAW widget: 22 selectors |
| revert | `0x44D118D0` | 16 | opengate-nraw: existing N-RAW widget: 22 selectors |
| revert | `0x44D11908` | 16 | opengate-nraw: existing N-RAW widget: 22 selectors |
| revert | `0x44D11940` | 16 | opengate-nraw: existing N-RAW widget: 22 selectors |
| revert | `0x44D11978` | 16 | opengate-nraw: existing N-RAW widget: 22 selectors |
| revert | `0x44D119B0` | 16 | opengate-nraw: existing N-RAW widget: 22 selectors |
| revert | `0x44D119E8` | 16 | opengate-nraw: existing N-RAW widget: 22 selectors |
| revert | `0x44D11A20` | 16 | opengate-nraw: existing N-RAW widget: 22 selectors |
| revert | `0x44D11A58` | 16 | opengate-nraw: existing N-RAW widget: 22 selectors |
| revert | `0x44D11A90` | 16 | opengate-nraw: existing N-RAW widget: 22 selectors |
| revert | `0x44D11AC8` | 16 | opengate-nraw: existing N-RAW widget: 22 selectors |
| revert | `0x44D11B00` | 16 | opengate-nraw: existing N-RAW widget: 22 selectors |
| revert | `0x44D11B38` | 16 | opengate-nraw: existing N-RAW widget: 22 selectors |
| revert | `0x44D11B70` | 16 | opengate-nraw: existing N-RAW widget: 22 selectors |
| revert | `0x44D11BA8` | 16 | opengate-nraw: existing N-RAW widget: 22 selectors |
| revert | `0x44D11BE0` | 16 | opengate-nraw: existing N-RAW widget: 22 selectors |
| revert | `0x44D11C18` | 16 | opengate-nraw: existing N-RAW widget: 22 selectors |
| revert | `0x44D11C50` | 16 | opengate-nraw: existing N-RAW widget: 22 selectors |
| revert | `0x44D11C88` | 16 | opengate-nraw: existing N-RAW widget: 22 selectors |
| revert | `0x44D11CC0` | 16 | opengate-nraw: existing N-RAW widget: 22 selectors |
| revert | `0x44D11CF8` | 16 | opengate-nraw: existing N-RAW widget: 22 selectors |
| revert | `0x44D11D30` | 16 | opengate-nraw: existing N-RAW widget: 22 selectors |
| revert | `0x44D11D68` | 16 | opengate-nraw: existing N-RAW widget: 22 selectors |
| revert | `0x44D11DA0` | 16 | opengate-nraw: existing N-RAW widget: 22 selectors |
| revert | `0x44D11DD8` | 16 | opengate-nraw: existing N-RAW widget: 22 selectors |
| revert | `0x44D11E10` | 16 | opengate-nraw: existing N-RAW widget: 22 selectors |
| revert | `0x44D11E48` | 16 | opengate-nraw: existing N-RAW widget: 22 selectors |
| revert | `0x44D11E80` | 16 | opengate-nraw: existing N-RAW widget: 22 selectors |
| revert | `0x44D11EB8` | 16 | opengate-nraw: existing N-RAW widget: 22 selectors |
| revert | `0x44D11EF0` | 16 | opengate-nraw: existing N-RAW widget: 22 selectors |
| revert | `0x44D11F28` | 16 | opengate-nraw: existing N-RAW widget: 22 selectors |
| revert | `0x44D11F60` | 16 | opengate-nraw: existing N-RAW widget: 22 selectors |
| revert | `0x44D11F98` | 16 | opengate-nraw: existing N-RAW widget: 22 selectors |
| revert | `0x44D11FD0` | 16 | opengate-nraw: existing N-RAW widget: 22 selectors |
| revert | `0x44D2C2C0` | 18 | shared video menu page: final rows and count |
| revert | `0x44D2C720` | 16 | opengate-nraw: frame-size page row and event pointer relocation |
| revert | `0x44D2C730` | 2 | opengate-nraw: frame-size page 83 rows |
| revert | `0x44D3AA40` | 80 | pixelshift: P5 hidden C5 page becomes modal progress page |
| revert | `0x44D51670` | 8 | pixelshift: P3 photo menu callback -> psm_photo_entry |
| revert | `0x44D51690` | 8 | pixelshift: P3 photo menu callback -> psm_photo_refresh |
| revert | `0x44D51850` | 40 | pixelshift: P6 PS8 browser state callbacks |
| revert | `0x44D53380` | 40 | pixelshift: P5 private modal state callbacks |
| revert | `0x44D53A80` | 8 | shared video refresh dispatcher |
| revert | `0x44D607F0` | 8 | pixelshift: P6 state 0x1d page -> the new submenu page 0x409da9cc |
| revert | `0x44D640C8` | 8 | log: state B5h: callbacks -> Log settings submenu |
| revert | `0x44D640F0` | 8 | log: state B5h: page record -> Log settings submenu |
| revert | `0x44D64128` | 8 | anamorphic: state 0xb6: callbacks -> desqueeze submenu |
| revert | `0x44D64150` | 8 | anamorphic: state 0xb6: page record -> desqueeze submenu |
| revert | `0x44D65DA8` | 8 | prores: state 0x102: callbacks -> ProRes quality sub-page |
| revert | `0x44D65DD0` | 8 | prores: state 0x102: page record -> ProRes quality sub-page |
| revert | `0x44D661C8` | 8 | opengate-nraw: Q3: state 10Dh: callbacks -> four-row sub-page |
| revert | `0x44D661F0` | 8 | opengate-nraw: Q3: state 10Dh: page record -> four-row sub-page |
| revert | `0x44D68BC8` | 8 | h265: state 17Dh: callbacks -> tier submenu |
| revert | `0x44D68BF0` | 8 | h265: state 17Dh: page record -> percent page (tier_refresh_hook rewrites it in RAM) |
| revert | `0x44DC9B50` | 8 | pre-capture hook/data 0x4c69b50 |
| revert | `0x44DCA308` | 8 | pre-capture hook/data 0x4c6a308 |
| revert | `0x44DCA370` | 8 | pre-capture hook/data 0x4c6a370 |
| revert | `0x44DCA3D8` | 8 | pre-capture hook/data 0x4c6a3d8 |
| revert | `0x44DCA440` | 8 | pre-capture hook/data 0x4c6a440 |
| revert | `0x44DCA4A8` | 8 | pre-capture hook/data 0x4c6a4a8 |
| revert | `0x44DCA510` | 8 | pre-capture hook/data 0x4c6a510 |
| revert | `0x44DCA9F0` | 8 | pre-capture hook/data 0x4c6a9f0 |
| revert | `0x44DCAA58` | 8 | pre-capture hook/data 0x4c6aa58 |
| revert | `0x44E8FFC0` | 4 | pre-capture hook/data 0x4d2ffc0 |
| revert | `0x44E8FFCC` | 4 | pre-capture hook/data 0x4d2ffcc |

## spaf 被剔除的钩子

`compose()` 按 `menus.py` 的规则剔除 spaf 的 32 个直通钩子，也就是 `core-lite-hooks.json` 里除 `0x4032E130` 以外的全部钩子，并且不写入它们。其中 28 处在底座上等于原厂，4 处已被底座改动。「归属」一列是覆盖这个位点的 bank（归属/名称），没有 bank 覆盖时是 `z8ext`。

| VA | 底座现状 | 原厂字节 | 底座字节 | 归属 |
|---|---|---|---|---|
| `0x403DB694` | 已改 | `1f180071` | `b53d3e14` | z8ext |
| `0x40D60EC8` | 已改 | `f963bca9` | `a1fe1714` | z8ext |
| `0x403AF53C` | 等于原厂 | `f60f1df8` | `f60f1df8` | 无 |
| `0x403FE284` | 等于原厂 | `3364ff97` | `3364ff97` | 无 |
| `0x403FE2DC` | 等于原厂 | `be63ff97` | `be63ff97` | 无 |
| `0x40401264` | 等于原厂 | `3b58ff97` | `3b58ff97` | 无 |
| `0x404012B0` | 等于原厂 | `c957ff97` | `c957ff97` | 无 |
| `0x40507274` | 等于原厂 | `3740fb97` | `3740fb97` | 无 |
| `0x405072B8` | 等于原厂 | `c73ffb97` | `c73ffb97` | 无 |
| `0x40616888` | 等于原厂 | `b202f797` | `b202f797` | 无 |
| `0x4061694C` | 等于原厂 | `2202f797` | `2202f797` | 无 |
| `0x40618B84` | 已改 | `f3f9f697` | `26faed97` | z8ext |
| `0x40618BE0` | 已改 | `7df9f697` | `12f8ed97` | z8ext |
| `0x402EDE28` | 等于原厂 | `caddff97` | `caddff97` | 无 |
| `0x402EDE44` | 等于原厂 | `c8ddff97` | `c8ddff97` | 无 |
| `0x402EE174` | 等于原厂 | `f7dcff97` | `f7dcff97` | 无 |
| `0x402EE190` | 等于原厂 | `f5dcff97` | `f5dcff97` | 无 |
| `0x402EE28C` | 等于原厂 | `b1dcff97` | `b1dcff97` | 无 |
| `0x402EE2A8` | 等于原厂 | `afdcff97` | `afdcff97` | 无 |
| `0x402EF13C` | 等于原厂 | `05d9ff97` | `05d9ff97` | 无 |
| `0x402EF158` | 等于原厂 | `03d9ff97` | `03d9ff97` | 无 |
| `0x402EF284` | 等于原厂 | `b3d8ff97` | `b3d8ff97` | 无 |
| `0x402EF2A0` | 等于原厂 | `b1d8ff97` | `b1d8ff97` | 无 |
| `0x402EF3E0` | 等于原厂 | `5cd8ff97` | `5cd8ff97` | 无 |
| `0x402EF3FC` | 等于原厂 | `5ad8ff97` | `5ad8ff97` | 无 |
| `0x402EF598` | 等于原厂 | `eed7ff97` | `eed7ff97` | 无 |
| `0x402EF5B4` | 等于原厂 | `ecd7ff97` | `ecd7ff97` | 无 |
| `0x402EF7E4` | 等于原厂 | `5bd7ff97` | `5bd7ff97` | 无 |
| `0x402EF800` | 等于原厂 | `59d7ff97` | `59d7ff97` | 无 |
| `0x402EF8A0` | 等于原厂 | `2cd7ff97` | `2cd7ff97` | 无 |
| `0x402EF8BC` | 等于原厂 | `2ad7ff97` | `2ad7ff97` | 无 |
| `0x402EEB38` | 等于原厂 | `ba761694` | `ba761694` | 无 |

## 底座回执里的钩子

回执里的钩子来自 `stage0/cardslot/manifest.json`（位点是 `entry`）和 `stage2/stage2-portrait.json`（位点是 `address`）。z8-extended 的主钩子表（70 项）和它的 20 个 pb 钩子写在 `core/pipeline/builder.py` 的源码里而不在回执里，调查报告 `agent-a` 第 6 节列出了它们。这份调查报告只在本机的 `/tmp/opencode/agent-a/report.md`（设计文档附录 A），不在任何仓库里。

| 阶段 | 名称 | VA | 底座现状 |
|---|---|---|---|
| stage0 | open | `0x402DD4F8` | 已改 |
| stage0 | remove | `0x402DDA4C` | 已改 |
| stage0 | rename | `0x402DD9FC` | 已改 |
| stage0 | opendir | `0x402DDC6C` | 已改 |
| stage0 | mkdir | `0x402DDBDC` | 已改 |
| stage0 | read | `0x402DD6C8` | 已改 |
| stage0 | write | `0x402DD78C` | 已改 |
| stage2 | tkhd_latch | `0x401FE280` | 已改 |
| stage2 | nctg_0018 | `0x406D2A60` | 已改 |
| stage2 | dcf_mov | `0x406BFF7C` | 已改 |
| stage2 | item_orient | `0x407B5AE8` | 已改 |
| stage2 | backend_rot | `0x4079F738` | 已改 |
| stage2 | backend_rot_2 | `0x4079F798` | 已改 |
| stage2 | thumb_orient | `0x407CADF4` | 已改 |
| stage2 | ui_orient | `0x4068D658` | 已改 |

## 文本处理器区间

`live_ui_menu_text`（`0x401EE070`）处理下表两个 id 区间，两端都含。区间从 `0x401EE08C`、`0x401EE098`、`0x401EE0B0`、`0x401EE0B8` 四个指令字的立即数解码得到。

| 起 id | 止 id |
|---|---|
| `0x1F40` | `0x1F4A` |
| `0x1F50` | `0x1F6F` |

## 扩展菜单 bank 里的 id 字面量

bank `0x401B0000..0x401E1000` 里 `movz wN, #imm` 装入的 id 落在 `0x1F00..0x1FFF` 的有下表 7 个，去重后从小到大排列。

| id |
|---|
| `0x1F50` |
| `0x1F51` |
| `0x1F53` |
| `0x1F54` |
| `0x1F60` |
| `0x1F6C` |
| `0x1F6D` |

同一个 bank 里，`movn w8`、`add w8, wN, w8`、`cmp w8, #len` 三条指令连在一起，判断 id 是否落在起 id 到起 id 加 len 之间（两端都含）。起 id 落在 `0x1F00..0x1FFF` 的有下表 4 组。

| VA | 起 id | len |
|---|---|---|
| `0x401B7B88` | `0x1F5D` | 1 |
| `0x401B7BA4` | `0x1F54` | 6 |
| `0x401B7C18` | `0x1F52` | 14 |
| `0x401B7C74` | `0x1F60` | 11 |

## NFP 字符串 id 区间

上游 `compat/nfp/apply_nfp.py` 定义 `STRING_ENTRIES` 的那一行，注释里最后一对 `a..b` 是下表的区间，两端都含。

| 起 id | 止 id |
|---|---|
| 3137 | 3262 |
