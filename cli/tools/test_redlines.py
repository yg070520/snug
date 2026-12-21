# cli/tools/redlines.py 的单测：snug dev check 会跑
#   python3 -B -m unittest discover -s cli/tools -p 'test_*.py'
# 样本照真实写法造：日志里的路径和版本号、密钥形状和提交署名
import unittest

import redlines


def wheres(findings):
    return [f.where for f in findings]


class TextTests(unittest.TestCase):
    def scan(self, text, path="docs/x.md"):
        return redlines.scan_text(path, text)

    def test_clean(self):
        text = "# 标题\n\n连接 `127.0.0.1:21116`，示例服务器 203.0.113.5、198.51.100.7。\n"
        self.assertEqual(self.scan(text), [])

    def test_ai_trailer(self):
        self.assertEqual(self.scan("说明\n\nCo-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>\n"), [])

    def test_human_trailer_allowed(self):
        self.assertEqual(self.scan("合并 PR #57\n\nCo-authored-by: rangerTao <someone@example.com>\n"), [])

    def test_generated_footer(self):
        self.assertEqual(self.scan("正文\n\n\U0001F916 Generated with [Claude Code](https://claude.com/claude-code)\n"), [])

    def test_generated_in_prose_allowed(self):
        self.assertEqual(self.scan('说明已由 Claude 或 Copilot 协助完成\n'), [])

    def test_robot_emoji(self):
        self.assertEqual(self.scan("好了 \U0001F916\n"), [])

    def test_local_paths(self):
        text = "\n".join([
            "日志在 /Users/alice/Library/Logs/Snug.log",
            "草稿 /private/tmp/claude-501/x",
            "临时 /var/folders/ab/cd/T/x",
            "服务器上 /home/bob/rustdesk",
        ])
        self.assertEqual(wheres(self.scan(text)), ["docs/x.md:1", "docs/x.md:2", "docs/x.md:3", "docs/x.md:4"])

    def test_placeholder_paths_allowed(self):
        text = "样本 /Users/someone/x、/Users/Shared/y、~/Library/Logs、/tmp/out、/private/var/db、https://a.com/Users/b"
        self.assertEqual(self.scan(text), [])

    def test_public_ip(self):
        found = self.scan("服务器 8.8.4.4:21116，局域网 192.168.1.5，代理 198.18.0.1，回环 127.0.0.1。\n")
        self.assertEqual(len(found), 1)
        self.assertIn("8.8.4.4", found[0].message)

    def test_ip_at_sentence_end(self):
        self.assertEqual(len(self.scan("地址是 8.8.4.4。\n地址是 8.8.4.4.\n")), 2)

    def test_version_like_allowed(self):
        """四段版本号长得像 IP：登记过的放过，五段的不是 IP"""
        self.assertEqual(self.scan("安卓端 4.3.9.2，样本 2.0.1.4，构建 1.7.8.2026.1201，越界 300.1.1.1\n"), [])

    def test_key_shapes(self):
        text = "\n".join([
            "-----BEGIN PUBLIC KEY-----",
            "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIGq server",
            "key=Ab3dEfGhIjKlMnOpQrStUvWxYz0123456789AbCdEfG=",  # gitleaks:allow（编的样本）
        ])
        self.assertEqual(wheres(self.scan(text)), ["docs/x.md:1", "docs/x.md:2", "docs/x.md:3"])

    def test_base64_needs_mixed_case_and_digits(self):
        """43 个字母加等号的长标识符不当成公钥"""
        self.assertEqual(self.scan("abcdefghijklmnopqrstuvwxyzabcdefghijklmnopq=\n"), [])

    def test_rule_files_skipped(self):
        self.assertEqual(redlines.scan_text("cli/tools/test_redlines.py", "Co-Authored-By: Claude\n"), [])


class SizeTests(unittest.TestCase):
    def test_footage_and_large(self):
        found = redlines.scan_sizes([
            ("footage/raw/a.mov", 10),
            ("Assets/AppIcon/AppIcon.icns", 1_310_830),
            ("docs/demo.gif", 5 * 1024 * 1024),
        ])
        self.assertEqual(wheres(found), ["footage/raw/a.mov", "docs/demo.gif"])


if __name__ == "__main__":
    unittest.main()
