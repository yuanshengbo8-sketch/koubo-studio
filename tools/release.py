"""发版助手。两步走：先检查，再发布。

    python tools/release.py check      # 只检查，不改任何东西
    python tools/release.py publish    # 检查通过后：打 tag、推送、创建 GitHub Release

发布前要先自己做完的事：改 app/__init__.py 的版本号、在 CHANGELOG.md 顶部写这一版的记录、提交。
Release 一发布，GitHub 会自动打 Windows 安装包并挂上去（.github/workflows/windows-installer.yml），
大约几分钟。之后还要做的事见 CLAUDE.md 的「发版」一节（装一次、核对数据）。
"""
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REPO = "yuanshengbo8-sketch/koubo-studio"
NAME = "口播工作台"


def run(*cmd, check=True):
    r = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if check and r.returncode:
        raise SystemExit(f"命令失败：{' '.join(cmd)}\n{r.stderr.strip()}")
    return r.stdout.strip()


def changelog_entry(version):
    """CHANGELOG.md 里这一版的那一段（标题下面，到下一个版本标题之前）。"""
    text = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    m = re.search(rf"^## {re.escape(version)}\b.*?\n(.*?)(?=^## |\Z)", text, re.S | re.M)
    return m.group(1).strip() if m else ""


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else "check"
    version = re.search(r'__version__\s*=\s*"([^"]+)"', (ROOT / "app/__init__.py").read_text(encoding="utf-8")).group(1)
    tag = f"v{version}"
    problems = []

    entry = changelog_entry(version)
    first = re.search(r"^## (\S+)", (ROOT / "CHANGELOG.md").read_text(encoding="utf-8"), re.M)
    if not entry:
        problems.append(f"CHANGELOG.md 里没有 {version} 这一版的记录")
    elif first and first.group(1) != version:
        problems.append(f"CHANGELOG.md 最上面是 {first.group(1)}，不是 {version}")
    if run("git", "status", "--porcelain"):
        problems.append("还有没提交的改动")
    if tag in run("git", "tag").split():
        problems.append(f"{tag} 这个 tag 已经有了，是不是忘了改版本号")
    smoke = subprocess.run([sys.executable, "tools/smoke_test.py"], cwd=ROOT, capture_output=True, text=True,
                           encoding="utf-8", errors="replace")
    if smoke.returncode:
        problems.append("冒烟测试没过：\n" + smoke.stdout[-800:])

    print(f"{NAME} {tag}")
    # 别人提的问题和修改，发版前看一眼，别让人等
    for what in ("issue", "pr"):
        out = run("gh", what, "list", "--repo", REPO, "--limit", "20", check=False)
        if out:
            print(f"\n还没处理的 {what}：\n{out}")
    if problems:
        print("\n先解决这些再发：")
        for p in problems:
            print(" -", p)
        sys.exit(1)
    print("\n检查通过。发布说明会用 CHANGELOG 里这一版的内容，再加上「怎么升级」。")
    if mode != "publish":
        return

    notes = entry + (
        "\n\n**怎么升级**\n"
        f"- 用安装包的：下载下面的 `KouboStudio-Setup-{version}.exe` 覆盖安装，数据会保留（安装包由自动打包生成，发布后几分钟内出现）\n"
        "- 用脚本的：下载 Source code (zip)，覆盖旧版文件（保留 data 文件夹）\n\n"
        "完整记录见 CHANGELOG。\n")
    notes_file = ROOT / "build" / "release-notes.md"
    notes_file.parent.mkdir(exist_ok=True)
    notes_file.write_text(notes, encoding="utf-8")
    run("git", "tag", tag)
    run("git", "push", "origin", "HEAD")
    run("git", "push", "origin", tag)
    print(run("gh", "release", "create", tag, "--repo", REPO, "--title", f"{NAME} {tag}",
              "--notes-file", str(notes_file), "--latest"))
    print("已发布。几分钟后用 gh release view 确认安装包挂上了，再在自己电脑上装一次。")


if __name__ == "__main__":
    main()
