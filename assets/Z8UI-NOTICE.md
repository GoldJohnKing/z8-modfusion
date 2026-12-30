# Z8UI 与 LVGL 声明

本固件底座启用 Z8UI 作为扩展菜单与取景叠加的界面后端。Z8UI 通过 z8-extended 的 `--ui-backend lvgl --with-z8ui` 参数编入固件，源码位于仓库子模块 `refs/Z8UI`。

- Z8UI 仓库：https://github.com/GoldJohnKing/Z8UI
- 作用：提供运行在 AArch64 EL1 环境的 LVGL 9 移植层、原生 OpenVG 绘制单元与界面适配器。
- 许可证：与链接的 z8-extended 底座保持一致，按 GPL-3.0-only 许可分发。完整 GPLv3 正文随程序暂存为 `z8ui-LICENSE`。
- 内嵌图形库：Z8UI 内嵌上游 LVGL（https://github.com/lvgl/lvgl，子模块 `refs/Z8UI/lvgl`），按 MIT 许可证授权。LVGL 许可原文随程序暂存为 `lvgl-LICENSE`。
