#!/usr/bin/env python3
"""把单个文件推送到团队仓库的分步操作手册。

这个脚本只做两件事：
1. 打印需要你手动复制执行的 git / gh 命令；
2. 用只读命令检查当前仓库状态，告诉你「现在能不能推」。

它不会 add、commit、push，也不会调用任何会改动仓库的命令。

用法：
    python push_guide.py                # 打印完整操作步骤
    python push_guide.py --check        # 只读体检：当前状态是否适合推送
    python push_guide.py --file a.py    # 指定要推送的文件（默认就是本文件）
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
from pathlib import Path

REPO = "donglerence/agentscope-demo"
REMOTE = "origin"
BASE_BRANCH = "main"
DEFAULT_FILE = Path(__file__).name
BRANCH_PREFIX = "feature/"


def run(*cmd: str) -> tuple[int, str]:
    """只用于只读命令。"""
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    except FileNotFoundError:
        return 127, f"{cmd[0]} 未安装"
    output = (proc.stdout or proc.stderr).strip()
    return proc.returncode, output


def git(*args: str) -> tuple[int, str]:
    return run("git", *args)


def file_state(path: str) -> str:
    code, porcelain = git("status", "--porcelain", "--", path)
    if code != 0:
        return "无法读取 git 状态"
    if porcelain.startswith("??"):
        return "未跟踪（需要 git add）"
    if porcelain.startswith(("A ", "M ", "MM", "AM")):
        return "已暂存，等待 commit"
    if porcelain:
        return "已修改但未暂存"
    code, _ = git("ls-files", "--error-unmatch", path)
    if code == 0:
        return "已提交，工作区无新改动（没什么可推的）"
    return "文件不存在，或没被 git 跟踪"


def gh_account() -> str:
    if shutil.which("gh") is None:
        return "未安装 gh（可改用网页开 PR，见第 4 步的备选方案）"
    code, output = run("gh", "auth", "status")
    if code != 0:
        return "gh 未登录（执行 gh auth login）"
    for line in output.splitlines():
        if "Logged in to" in line:
            return line.strip().lstrip("✓ ").strip()
    return "已登录"


def check(path: str) -> int:
    problems: list[str] = []
    tips: list[str] = []

    _, branch = git("rev-parse", "--abbrev-ref", "HEAD")
    _, remote_url = git("remote", "get-url", REMOTE)
    _, dirty = git("status", "--porcelain")

    print("== 只读体检 ==")
    print(f"当前分支   : {branch or '未知'}")
    print(f"远程 {REMOTE:<7}: {remote_url or '未配置'}")
    print(f"目标文件   : {path} -> {file_state(path)}")
    print(f"gh 登录    : {gh_account()}")

    if branch == BASE_BRANCH:
        problems.append(
            f"你正处在 {BASE_BRANCH} 上。团队仓库不能直推 {BASE_BRANCH}，请先执行第 1 步建分支。"
        )

    if not dirty:
        tips.append("工作区是干净的，说明改动可能已经提交过，先确认文件内容确实改过。")

    others = [
        line
        for line in dirty.splitlines()
        if line.strip() and path not in line
    ]
    if others:
        tips.append(
            f"除了 {path} 还有 {len(others)} 处改动。第 2 步请按文件名逐个 add，"
            "不要用 git add -A / git add ."
        )

    code, _ = git("ls-files", "--error-unmatch", ".env")
    if code == 0:
        problems.append(".env 已被 git 跟踪，里面有密钥风险，先把它移出版本库并加进 .gitignore。")

    if not remote_url:
        problems.append(f"没有名为 {REMOTE} 的远程仓库，先 git remote add origin <url>。")

    if problems:
        print("\n[需要先处理]")
        for item in problems:
            print(f"  - {item}")
    if tips:
        print("\n[提醒]")
        for item in tips:
            print(f"  - {item}")
    if not problems:
        print("\n[可以推送] 执行 python push_guide.py 查看具体命令。")

    return 1 if problems else 0


def guide(path: str) -> None:
    branch = f"{BRANCH_PREFIX}{Path(path).stem.replace('_', '-')}"

    print(
        f"""把文件推送到 GitHub 的完整流程
仓库：{REPO}
远程：{REMOTE}
禁止直推：{BASE_BRANCH} 是保护分支，所有改动走「分支 + PR」。

本次要推的文件：{path}
下面每条命令都在仓库根目录执行，一条一条来，看完输出再走下一条。


第 0 步｜确认起点是干净的 main
    git switch {BASE_BRANCH}
    git pull --ff-only {REMOTE} {BASE_BRANCH}
    git status
  期望：提示 "Your branch is up to date" 且工作区无未提交内容。
  有本地改动就先 stash：git stash push -u -m wip，之后再 git stash pop。


第 1 步｜新开一个分支（关键，绝不能留在 main 上提交）
    git switch -c {branch}
    git branch --show-current
  期望：最后一条输出 {branch}，不是 {BASE_BRANCH}。
  切记：此刻已经离开 {BASE_BRANCH}，之后的提交都落在新分支上。


第 2 步｜只暂存这一个文件
    git add {path}
    git status
    git diff --cached {path}
  期望：暂存区里只有 {path} 一个文件，diff 内容就是你要推的改动。
  使用 git add 文件名而不是 git add -A，避免把 .env、__pycache__ 一起带上去。
  如果 diff 里出现不该有的文件，用 git restore --staged <文件名> 撤回。


第 3 步｜提交
    git commit -m "新增 push_guide：GitHub 推送操作手册"
  提交信息用一句话说清做了什么，中英文都行，和仓库已有风格保持一致。
  提交后可以再确认一次：git log --oneline -1


第 4 步｜推送到自己的远程分支
    git push -u {REMOTE} {branch}
  -u 只在第一次推送时需要，它会让本地分支记住上游，之后直接 git push。
  若报 "rejected / non-fast-forward"，先 git pull --rebase {REMOTE} {branch} 再推。
  若报 403，说明当前账号没有该仓库写权限，找仓库管理员加 collaborator。


第 5 步｜发起 Pull Request（目标 = {BASE_BRANCH}）
  方式 A：gh 命令行（已安装并登录）
    gh pr create --base {BASE_BRANCH} --head {branch} \\
      --title "新增 push_guide：GitHub 推送操作手册" \\
      --body "这个 PR 做了什么、怎么验证"
    gh pr view --web        # 浏览器打开，确认改动的文件和 diff 正确

  方式 B：网页
  推送成功后终端会打印一条 https://github.com/{REPO}/pull/new/{branch} 链接，
  点开填标题和描述，Base 选 {BASE_BRANCH}，Compare 选 {branch}，然后 Create pull request。

  之后把链接发给同事 review。不要自己点 Merge，除非团队约定允许。


第 6 步｜合并后清理本地分支
    git switch {BASE_BRANCH}
    git pull --ff-only {REMOTE} {BASE_BRANCH}
    git branch -d {branch}
    git push {REMOTE} --delete {branch}    # 若远端分支没被自动删除


自查清单
  [ ] 提交在 {branch} 上，不是 {BASE_BRANCH}
  [ ] 暂存区只有 {path}
  [ ] 没有 .env / 密钥 / __pycache__ 混进来
  [ ] PR 的 base 是 {BASE_BRANCH}，compare 是 {branch}


常见错误对照
  push 被拒 "protected branch"      -> 你还在 {BASE_BRANCH}，回到第 1 步建分支。
  "Updates were rejected"           -> 远端有新提交，git pull --rebase 后再推。
  "src refspec does not match"      -> 分支名打错或还没 commit，先 git log 确认。
  "Support for password auth..."    -> 用 gh auth login 登录，或改用 SSH remote。
  "nothing to commit"               -> 文件内容没变化，确认你真的改过再继续。
"""
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="打印 GitHub 推送操作步骤（不会改动仓库）")
    parser.add_argument("--file", default=DEFAULT_FILE, help="要推送的文件路径")
    parser.add_argument("--check", action="store_true", help="只做只读体检")
    args = parser.parse_args()

    if args.check:
        return check(args.file)

    guide(args.file)
    return 0


if __name__ == "__main__":
    sys.exit(main())
