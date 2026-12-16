"""pytest 插件：打印实际导入的 z8aio_gui 模块路径，用来确认变异体运行的是副本而不是被跟踪的源码。"""


def pytest_sessionfinish(session, exitstatus):
    import hashlib

    import z8aio_gui.app as a
    import z8aio_gui.model_catalog as m
    import z8aio_gui.widgets as w

    parts = []
    for mod in (w, m, a):
        path = mod.__file__
        digest = hashlib.sha256(open(path, "rb").read()).hexdigest()[:12]
        parts.append(f"{mod.__name__}={path} sha256={digest}")
    print("\nWHEREAMI " + " | ".join(parts))
