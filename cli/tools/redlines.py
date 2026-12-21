# 红线的机器检查（只由 cli/lib/gate.zsh 调；只用标准库）：
#   files            仓库里的文件（已跟踪的，加上没被忽略的新文件）：不带本机路径、公网 IP、公钥，
#                    footage/ 和大文件不进 git
# 每条问题打一行「位置: 说明」，有问题以 1 退出。密钥（token、私钥）交给 gitleaks，这里管它不管的
from __future__ import annotations  # macOS 自带的 python3 是 3.9，不认 X | None 的写法

import ipaddress
import os
import re
import subprocess
import sys
from dataclasses import dataclass

# 只在本机有效的路径：家目录、系统给每个用户的临时目录。样本里的占位名放过
LOCAL_PATH = re.compile(
    r"(?<![\w.])(/Users/(?!(?:Shared|someone|user|username|you|name|xxx)\b)[\w.-]+"
    r"|/home/(?!(?:user|username|you|name|xxx)\b)[\w.-]+"
    r"|/private/tmp/|/private/var/folders/|/var/folders/)")

IPV4 = re.compile(r"(?<![\w.])((?:\d{1,3}\.){3}\d{1,3})(?!\w|\.\d)")
# 长得像公网 IP 的四段数字，登记在这里放过，写明是什么
NOT_IPS = {
    "2.0.1.4": "VersionTests：不合法的四段版本号样本",
    "4.3.9.2": "连连控安卓端的版本号",
    "5.4.1.0": "ToDesk 安卓端的版本号",
    "5.5.0.0": "ToDesk Mac 端的版本号",
}

KEY_SHAPES = [
    (re.compile(r"-----BEGIN [A-Z0-9 ]*KEY-----"), "PEM 格式的密钥"),
    (re.compile(r"\b(ssh-(rsa|ed25519|dss)|ecdsa-sha2-nistp\d+|sk-ssh-ed25519@openssh\.com) AAAA"), "SSH 公钥"),
]
# 32 字节的 base64（RustDesk 服务器的 key、WireGuard 公钥都是这个长度）；大小写字母、数字都有才算，长标识符不算
BASE64_32 = re.compile(r"(?<![A-Za-z0-9+/])[A-Za-z0-9+/]{43}=(?![A-Za-z0-9+/=])")

MAX_BYTES = 2 * 1024 * 1024  # 现在最大的是 App 图标（1.3 MB）；截图、录屏放国内源 media/，素材在 footage/
# 规则和样本本身，不查内容
RULE_FILES = {"cli/tools/redlines.py", "cli/tools/test_redlines.py"}


@dataclass(frozen=True)
class Finding:
    where: str
    message: str

    def __str__(self) -> str:
        return f"{self.where}: {self.message}"


def is_key(candidate: str) -> bool:
    return all(re.search(chars, candidate) for chars in ("[a-z]", "[A-Z]", "[0-9]"))


def scan_line(line: str) -> list[str]:
    problems = []
    problems += [f"只在本机有效的路径「{m.group(1)}」" for m in LOCAL_PATH.finditer(line)]
    for m in IPV4.finditer(line):
        text = m.group(1)
        try:
            address = ipaddress.IPv4Address(text)
        except ValueError:
            continue
        if address.is_global and text not in NOT_IPS:
            problems.append(f"公网 IP「{text}」（示例地址用文档专用的 192.0.2.x、198.51.100.x、203.0.113.x；"
                            f"确实不是 IP 的登记进 redlines.py 的 NOT_IPS）")
    problems += [what for pattern, what in KEY_SHAPES if pattern.search(line)]
    if any(is_key(m.group(0)) for m in BASE64_32.finditer(line)):
        problems.append("疑似 32 字节的公钥（base64）")
    return problems


def scan_text(path: str, text: str) -> list[Finding]:
    if path in RULE_FILES:
        return []
    return [Finding(f"{path}:{number}", problem)
            for number, line in enumerate(text.splitlines(), 1)
            for problem in scan_line(line)]


def scan_sizes(entries: list[tuple[str, int]]) -> list[Finding]:
    found = []
    for path, size in entries:
        if path.startswith("footage/"):
            found.append(Finding(path, "footage/ 是本机素材，不进 git"))
        elif size > MAX_BYTES:
            found.append(Finding(path, f"{size / 1024 / 1024:.1f} MiB，超过 {MAX_BYTES // 1024 // 1024} MiB"
                                       "（截图、录屏放国内源 media/）"))
    return found


def git(*args: str) -> str:
    return subprocess.run(["git", *args], check=True, capture_output=True, text=True).stdout


def repo_files() -> list[str]:
    paths = git("ls-files", "-z", "--cached", "--others", "--exclude-standard").split("\0")
    return [p for p in paths if p and os.path.lexists(p)]


def check_files() -> list[Finding]:
    found, sizes = [], []
    for path in repo_files():
        sizes.append((path, os.lstat(path).st_size))
        if os.path.islink(path):
            continue
        with open(path, "rb") as f:
            data = f.read()
        if b"\0" not in data[:8000]:
            found += scan_text(path, data.decode("utf-8", errors="replace"))
    return found + scan_sizes(sizes)


def main(argv: list[str]) -> int:
    try:
        if argv[:1] == ["files"] and len(argv) == 1:
            found = check_files()
        else:
            print("用法：redlines.py files", file=sys.stderr)
            return 2
    except subprocess.CalledProcessError as error:
        print(f"git {' '.join(error.cmd[1:])} 出错：{error.stderr.strip()}", file=sys.stderr)
        return 2
    for finding in found:
        print(finding)
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
