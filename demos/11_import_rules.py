"""Demo 11：Python import 规则 —— 到底能引用项目里的哪些 .py。

一句话：**import 只认 sys.path 上的「模块名」，不认「文件路径」。**
项目里的 .py 默认能不能被 import，取决于它在不在 sys.path 里、以及它所在的目录链

有没有被当成包。

本 demo 用你自己的仓库做实验，依次验证 6 件事：
    1. 同目录文件为什么能直接 import（common.py）
    2. 子目录里的包为什么默认 import 不到（file_ops）
    3. sys.path.insert 之后为什么就能 import 到
    4. 没有 __init__.py 的目录为什么也能当包用（命名空间包 PEP 420）
    5. 同一个文件被两个名字 import → 变成两个模块对象（最隐蔽的坑）
    6. importlib 按文件路径加载 → 第三份副本

运行：
    .venv/bin/python demos/11_import_rules.py
"""

import importlib
import importlib.util
import sys
from pathlib import Path

from common import banner  # 这一行本身就是实验 1 的结论：脚本目录在 sys.path[0]

DEMOS_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = DEMOS_DIR.parent
PACKAGES_DIR = DEMOS_DIR / "skill_packages"


def show(step: str, ok: bool, detail: str = "") -> None:
    print(f"  [{'OK ' if ok else 'FAIL'}] {step}" + (f"  → {detail}" if detail else ""))


def main() -> None:
    # ------------------------------------------------------------------
    banner("0. 先看现场：sys.path 决定一切")
    print(f"cwd          : {Path.cwd()}")
    print(f"sys.path[0]  : {sys.path[0] or '<空字符串，代表 cwd>'}")
    print(f"脚本所在目录 : {DEMOS_DIR}")
    print("\n结论：运行脚本时 Python 把「脚本所在目录」放进 sys.path[0]，")
    print("      所以 demos/ 下的 common.py 才能被直接 import。")

    # ------------------------------------------------------------------
    banner("1. 同目录文件：能 import")
    import common  # noqa: F401  已经由顶部 import 过，这里只是演示

    show("import common", True, f"{Path(common.__file__).name} 在 sys.path[0] 上")

    # ------------------------------------------------------------------
    banner("2. 子目录里的包：默认 import 不到")
    try:
        import file_ops as _unused  # noqa: F401
        show("import file_ops", True, "居然成功了？说明 PYTHONPATH 被改过")
    except ModuleNotFoundError as exc:
        show("import file_ops", False, f"ModuleNotFoundError: {exc}")
        print("        原因：demos/skill_packages 不在 sys.path 上。")
        print("        注意失败的是「路径」，不是「文件不存在」——文件明明就在那。")

    # ------------------------------------------------------------------
    banner("3. 把目录加进 sys.path 后：能 import")
    sys.path.insert(0, str(PACKAGES_DIR))
    print(f"  sys.path[0] 现在是：{sys.path[0]}")

    import file_ops

    names = [item["name"] for item in file_ops.load_manifest()["tools"]]
    show("import file_ops", True, f"模块名={file_ops.__name__}，工具={names}")

    # ------------------------------------------------------------------
    banner("4. 没有 __init__.py 也能当包：命名空间包")
    print("  demos/ 和 demos/skill_packages/ 都没有 __init__.py，")
    print("  但 Python 3.3+ 会把它们当成「命名空间包」，只要项目根在 sys.path 上。")

    sys.path.insert(0, str(PROJECT_ROOT))
    try:
        pkg_mod = importlib.import_module("demos.skill_packages.file_ops")
        show("import demos.skill_packages.file_ops", True, f"模块名={pkg_mod.__name__}")
    except ModuleNotFoundError as exc:
        show("import demos.skill_packages.file_ops", False, str(exc))

    # ------------------------------------------------------------------
    banner("5. 最隐蔽的坑：同一个文件，两个模块名 = 两份状态")
    print(f"  {Path(file_ops.__file__).relative_to(PROJECT_ROOT)} 只有一个文件")
    print(f"  但 sys.modules 里现在有两条记录：")
    print(f"    - {file_ops.__name__:<40} id={id(file_ops)}")
    print(f"    - {pkg_mod.__name__:<40} id={id(pkg_mod)}")
    print()
    print(f"  同一份文件？      {file_ops.__file__ == pkg_mod.__file__}")
    print(f"  同一个模块对象？  {file_ops is pkg_mod}")
    print(f"  函数是同一个？    {file_ops.register_tools is pkg_mod.register_tools}")
    print("\n  这就是为什么「类 A 不是类 A」「模块级变量不共享」——")
    print("  模块身份由 **模块名** 决定，跟磁盘上是同一个文件无关。")

    # ------------------------------------------------------------------
    banner("6. importlib 按文件路径加载 → 第三份副本")
    spec = importlib.util.spec_from_file_location(
        "file_ops_by_path",
        file_ops.__file__,
    )
    by_path = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(by_path)
    show("spec_from_file_location", True, f"模块名={by_path.__name__}")
    print(f"  和前面的是同一个对象吗？ {by_path is file_ops}")

    # ------------------------------------------------------------------
    banner("小结：5 条规则")
    print(
        "1. import 找的是「模块名」，搜索范围 = sys.path 上的目录；\n"
        "2. 运行脚本时，脚本所在目录自动进 sys.path[0]；cwd 不一定在里面；\n"
        "3. 「目录 + __init__.py」是常规包；没有 __init__.py 也可能是命名空间包；\n"
        "4. 包内用相对 import（from .tools import x），跨包用绝对 import；\n"
        "5. 模块身份由模块名决定 —— 同一文件用两个名字导入会得到两份独立状态。",
    )
    print("\n本仓库的三种做法：")
    print("  · demos/01~11  ：靠「脚本目录在 sys.path[0]」直接 from common import ...")
    print("  · skill_packages：显式 sys.path.insert(PACKAGES_DIR) 后 import file_ops")
    print("  · demos/test_*.py：同上，再加 sys.path.insert(DEMOS_DIR)")
    print("\n更规范的做法：项目根放 pyproject.toml 后 `pip install -e .`，")
    print("统一写成 from demos.common import ...，模块名只有一种写法，第 5 条坑自动消失。")


if __name__ == "__main__":
    main()
