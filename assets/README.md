# assets

图形界面工具用到的图像资源。

| 文件 | 来源 | 用途 |
|---|---|---|
| `github.png` | GitHub 官方标志（https://github.githubassets.com/images/modules/logos_page/GitHub-Mark.png） | 界面右上角的按钮，点击打开本项目仓库 |
| `app.ico` | 本项目生成：蓝色圆角方块加白色 `Z8`，含 16、32、48、64、256 五个尺寸 | 程序图标 |

GitHub 标志是 GitHub 的商标。这里只按原样使用它来链接到本项目在 GitHub 上的仓库，
不改色、不改形，也不用于其它用途。

`app.ico` 的生成方式（Pillow 一次性命令，产物已提交）：

```bash
uv run --no-project --with pillow python -c "<画 256 像素的圆角方块和 Z8，导出 ICO>"
```