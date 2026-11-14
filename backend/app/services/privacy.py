import re

# Python 正则里中文字符也算 \w，所以“号”和数字之间不存在 \b 边界。
# 改用“前后不是字母数字”的环视，标识符紧贴中文书写时也能被识别。
_NO_ALNUM_BEFORE = r"(?<![0-9A-Za-z])"
_NO_ALNUM_AFTER = r"(?![0-9A-Za-z])"


class PrivacySanitizer:
    """在文本进入模型、记忆、轨迹和日志之前遮盖直接身份标识。

    同时覆盖中国大陆与新加坡（PDPA）常见格式。顺序有意义：先处理邮箱、18 位身份证这类
    整体标识，避免较短的号码规则把它们拆开。
    """

    patterns = [
        # 邮箱，包括 u2312345a@e.ntu.edu.sg 这类 NTU 学生邮箱。
        re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+"),
        # 大陆居民身份证：17 位数字 + 数字或 X。
        re.compile(_NO_ALNUM_BEFORE + r"\d{17}[\dXx]" + _NO_ALNUM_AFTER),
        # 大陆手机号：13-19 开头的 11 位数字。
        re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)"),
        # 新加坡 NRIC/FIN（S/T/F/G/M + 7 位数字 + 校验字母）与
        # NTU 学号（U/G + 7 位数字 + 字母）形状相同，合并为一条规则。
        re.compile(_NO_ALNUM_BEFORE + r"[STFGMU]\d{7}[A-Z]" + _NO_ALNUM_AFTER, re.IGNORECASE),
        # 新加坡电话：可选 +65/65 前缀，3/6/8/9 开头的 8 位数字，中间可有空格或连字符。
        re.compile(r"(?<![\d+])(?:\+?65[\s-]?)?[3689]\d{3}[\s-]?\d{4}(?!\d)"),
    ]

    def sanitize(self, text: str) -> str:
        sanitized = text or ""
        for pattern in self.patterns:
            sanitized = pattern.sub("[已脱敏]", sanitized)
        return sanitized
