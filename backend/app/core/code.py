"""证券代码归一化。

各数据源对代码格式的要求互不相同，全部收敛到这里：

    腾讯      sh600000 / sz000001 / bj920001
    新浪      sh600000
    东财      600000
    聚宽      600000.XSHG

内部统一表示为 ``Security(code="600000", market=Market.SH)``，
``key`` 形如 ``600000.SH``，可直接作为主键。

需要特别注意：``000001`` 作为股票是深市平安银行，作为指数是上证指数，
两者同码不同市场，因此所有解析都必须显式传入 ``kind``。
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from enum import Enum

__all__ = ["Market", "Security", "normalize", "normalize_many", "InvalidCodeError"]


class InvalidCodeError(ValueError):
    """代码无法解析时抛出。"""


class Market(str, Enum):
    SH = "SH"
    SZ = "SZ"
    BJ = "BJ"


# 显式市场前缀/后缀的别名表，统一大写比较
_PREFIX_ALIAS: dict[str, Market] = {
    "SH": Market.SH,
    "SS": Market.SH,
    "XSHG": Market.SH,
    "SZ": Market.SZ,
    "XSHE": Market.SZ,
    "BJ": Market.BJ,
    "BSE": Market.BJ,
    "NEEQ": Market.BJ,
}

_RAW_RE = re.compile(
    r"^(?:(?P<pre>[A-Za-z]+)[.\-_]?)?(?P<num>\d{6})(?:[.\-_](?P<suf>[A-Za-z]+))?$"
)

# 股票按首位判断，指数按前缀判断；顺序即优先级
_SH_STOCK_HEADS = frozenset("6")
_SZ_STOCK_HEADS = frozenset("03")
_BJ_STOCK_HEADS = frozenset("489")

_SH_INDEX_PREFIX = ("000", "880", "881")
_SZ_INDEX_PREFIX = ("399",)
_BJ_INDEX_PREFIX = ("899",)


@dataclass(frozen=True, slots=True)
class Security:
    """一只股票或一个指数。"""

    code: str
    market: Market
    kind: str = "stock"  # stock | index

    def __post_init__(self) -> None:
        if not (len(self.code) == 6 and self.code.isdigit()):
            raise InvalidCodeError(f"代码须为 6 位数字，收到 {self.code!r}")

    @property
    def key(self) -> str:
        """全局唯一键，用作数据库主键。"""
        return f"{self.code}.{self.market.value}"

    def to_tx(self) -> str:
        """腾讯：sh600000"""
        return f"{self.market.value.lower()}{self.code}"

    def to_sina(self) -> str:
        """新浪：sh600000"""
        return self.to_tx()

    def to_em(self) -> str:
        """东方财富：600000（不带市场前缀）"""
        return self.code

    def to_jq(self) -> str:
        """聚宽：600000.XSHG / 000001.XSHE / 920001.BJSE"""
        suffix = {"SH": "XSHG", "SZ": "XSHE", "BJ": "BJSE"}[self.market.value]
        return f"{self.code}.{suffix}"

    def __str__(self) -> str:  # pragma: no cover - 仅用于日志
        return self.key


def _infer_stock_market(num: str) -> Market:
    head = num[0]
    if head in _SH_STOCK_HEADS:
        return Market.SH
    if head in _SZ_STOCK_HEADS:
        return Market.SZ
    if head in _BJ_STOCK_HEADS:
        return Market.BJ
    raise InvalidCodeError(f"无法根据首位推断市场：{num}")


def _infer_index_market(num: str) -> Market:
    for prefix in _SH_INDEX_PREFIX:
        if num.startswith(prefix):
            return Market.SH
    for prefix in _SZ_INDEX_PREFIX:
        if num.startswith(prefix):
            return Market.SZ
    for prefix in _BJ_INDEX_PREFIX:
        if num.startswith(prefix):
            return Market.BJ
    # 指数代码不在已知段时，回退到股票规则
    return _infer_stock_market(num)


def normalize(raw: str, kind: str = "stock") -> Security:
    """把任意常见格式的代码解析成 Security。

    >>> normalize("sh600000").key
    '600000.SH'
    >>> normalize("000001.SZ").key
    '000001.SZ'
    >>> normalize("000001", kind="index").market.value
    'SH'
    >>> normalize(600000).to_em()
    '600000'
    """
    if raw is None:
        raise InvalidCodeError("代码不能为空")

    text = str(raw).strip()
    if not text:
        raise InvalidCodeError("代码不能为空")

    match = _RAW_RE.match(text)
    if not match:
        raise InvalidCodeError(f"无法解析的代码格式：{raw!r}")

    num = match.group("num")
    explicit = match.group("pre") or match.group("suf")

    if explicit:
        market = _PREFIX_ALIAS.get(explicit.upper())
        if market is None:
            raise InvalidCodeError(f"未知的市场标识：{explicit!r}")
    else:
        market = _infer_index_market(num) if kind == "index" else _infer_stock_market(num)

    return Security(code=num, market=market, kind=kind)


def normalize_many(raws, kind: str = "stock") -> list[Security]:
    """批量归一化，遇到非法代码直接抛出，便于尽早暴露脏数据。"""
    return [normalize(r, kind=kind) for r in raws]
