"""z8aio：Z8 ModFusion 整合与发布工具包。"""


def main() -> None:
    """z8aio 命令入口：转发到发布工具（z8aio.release）。"""
    from .release import cli

    raise SystemExit(cli())
