"""HTTP 接口层。"""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from ..adapters.registry import AllProvidersFailed, registry
from ..core.cache import cache
from ..core.calendar import market_phase
from ..core.code import InvalidCodeError
from ..services import alert as alert_svc
from ..services import compare as compare_svc
from ..services import dca as dca_svc
from ..services import journal as journal_svc
from ..services import dataapi as dataapi_svc
from ..services import backtest as backtest_svc
from ..services import board as board_svc
from ..services import dupont as dupont_svc
from ..services import etf as etf_svc
from ..services import export as export_svc
from ..services import events as events_svc
from ..services import fund as fund_svc
from ..services import growth as growth_svc
from ..services import holders as holders_svc
from ..services import intraday as intraday_svc
from ..services import lhb as lhb_svc
from ..services import portfolio as portfolio_svc
from ..services import limitup as limitup_svc
from ..services import profile as profile_svc
from ..services import report as report_svc
from ..services import screener as screen_svc
from ..services import spot as spot_svc
from ..services import valuation as valuation_svc
from ..jobs import snapshot as snapshot_job
from ..services.kline import get_indexes, get_kline
from ..store.duck import store

router = APIRouter(prefix="/api")


class WatchIn(BaseModel):
    code: str = Field(..., description="600519 / sh600519 / 600519.SH 均可")
    group: str = Field("观察池", description="红利池 / 动量池 / 观察池")


class WatchGroupIn(BaseModel):
    key: str = Field(..., description="600519.SH")
    group: str = Field(..., description="红利池 / 动量池 / 观察池")


@router.get("/health")
def health() -> dict:
    return {
        "status": "ok",
        "phase": market_phase(),
        "providers": registry.status(),
        "snapshot_job": snapshot_job.state(),
        "cache": {k: v for k, v in cache.stats().items() if k != "keys"},
        "db": store.summary(),
    }


@router.get("/spot")
def spot(
    sort: str = Query("amount"),
    order: str = Query("desc", pattern="^(asc|desc)$"),
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
    market: str | None = Query(None, description="SH / SZ / BJ"),
    board: str | None = Query(None, description="主板 / 创业板 / 科创板 / 北交所"),
    q: str | None = Query(None, description="代码或名称模糊匹配"),
    force: bool = Query(False),
    with_finance: bool = Query(False, description="是否关联 ROE/行业等财务字段"),
):
    try:
        return spot_svc.query_spot(
            sort=sort, order=order, limit=limit, offset=offset,
            market=market, board=board, q=q, force=force, with_finance=with_finance,
        )
    except AllProvidersFailed as exc:
        raise HTTPException(status_code=503, detail={"message": "行情源全部不可用", "detail": exc.details}) from exc


@router.get("/summary")
def summary(force: bool = Query(False)):
    try:
        return spot_svc.market_summary(force=force)
    except AllProvidersFailed as exc:
        raise HTTPException(status_code=503, detail={"message": "行情源全部不可用", "detail": exc.details}) from exc


@router.get("/board")
def board(
    kind: str = Query("concept", pattern="^(concept|industry)$"),
    sort: str = Query("pct_chg"),
    order: str = Query("desc", pattern="^(asc|desc)$"),
    limit: int | None = Query(None, ge=1, le=500),
    force: bool = Query(False),
):
    """板块列表（概念 / 行业），按涨跌幅或资金流排序。"""
    try:
        return board_svc.get_board(kind=kind, sort=sort, order=order, limit=limit, force=force)
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


class ScreenIn(BaseModel):
    filters: list[dict] = Field(default_factory=list, description='如 [{"field":"roe","op":"gte","value":15}]')
    sort: str = "roe"
    order: str = "desc"
    limit: int = 50
    offset: int = 0
    period: str | None = None
    force: bool = False


@router.get("/etf/{code}/holdings")
def etf_holdings(code: str, force: bool = Query(False)):
    """ETF 持仓穿透（PCF 口径，以权重为准）。"""
    try:
        return etf_svc.get_etf_holdings(code, force=force)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/fund/rank")
def fund_rank(
    type: str = Query("全部", description="全部/股票型/混合型/债券型/指数型/QDII"),
    sort: str = Query("y1"),
    order: str = Query("desc", pattern="^(asc|desc)$"),
    q: str | None = Query(None, description="代码或名称"),
    share: str = Query("全部", description="A / C / 全部"),
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    force: bool = Query(False),
):
    """场外基金排行。注意：数据源不含规模，无法按规模筛选。"""
    try:
        return fund_svc.get_fund_rank(
            fund_type=type, sort=sort, order=order, q=q,
            share=share, limit=limit, offset=offset, force=force,
        )
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=503, detail=f"基金排行不可用: {exc}") from exc


class PositionIn(BaseModel):
    asset_type: str = Field(..., description="stock / etf / fund")
    code: str = Field(..., description="6 位代码")
    quantity: float = Field(..., gt=0, description="股数（股票/ETF）或份额（基金）")
    cost_price: float = Field(..., gt=0, description="成本单价")


class PositionUpdate(BaseModel):
    quantity: float = Field(..., gt=0)
    cost_price: float = Field(..., gt=0)


@router.get("/portfolio")
def portfolio(force: bool = Query(False)):
    """组合持仓与实时盈亏。"""
    try:
        return portfolio_svc.get_portfolio()
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=f"持仓计算失败: {exc}") from exc


@router.post("/portfolio")
def add_position(body: PositionIn):
    try:
        return portfolio_svc.add_position(
            body.asset_type, body.code, body.quantity, body.cost_price
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.put("/portfolio/{pid}")
def update_position(pid: int, body: PositionUpdate):
    try:
        return portfolio_svc.update_position(pid, body.quantity, body.cost_price)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.delete("/portfolio/{pid}")
def delete_position(pid: int):
    return portfolio_svc.remove_position(pid)


@router.get("/dca")
def dca_list():
    try:
        return dca_svc.get_dca_plans()
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.post("/dca")
def dca_add(payload: dict):
    try:
        return dca_svc.add_dca_plan(
            payload.get("asset_type", "etf"),
            payload.get("code", ""),
            payload.get("monthly_amount", 0),
            payload.get("day_of_month", 15),
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/dca/{pid}/record")
def dca_record_add(pid: int, payload: dict):
    try:
        return dca_svc.add_dca_record(
            pid,
            payload.get("amount", 0),
            payload.get("price", 0),
            payload.get("executed_at"),
            payload.get("note"),
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.delete("/dca/record/{rid}")
def dca_record_remove(rid: int):
    return dca_svc.remove_dca_record(rid)


@router.delete("/dca/{pid}")
def dca_remove(pid: int):
    return dca_svc.remove_dca_plan(pid)


@router.get("/data/{dataset}")
def data_export(
    dataset: str,
    format: str = Query("json"),
    date: str | None = Query(None),
    start: str | None = Query(None),
    end: str | None = Query(None),
    kind: str | None = Query(None),
    type: str | None = Query(None),
    q: str | None = Query(None),
    share: str | None = Query(None),
    sort: str | None = Query(None),
    order: str | None = Query(None),
):
    """对外数据接口：spot / daily / finance / board / fund_rank，format=json|csv"""
    args = {k: v for k, v in {
        "date": date, "start": start, "end": end, "kind": kind,
        "type": type, "q": q, "share": share, "sort": sort, "order": order,
    }.items() if v is not None}
    try:
        res = dataapi_svc.get_dataset(dataset, fmt=format, args=args)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=f"数据集获取失败: {exc}") from exc

    if format.lower() == "csv":
        from fastapi.responses import Response

        return Response(
            content=res["csv"],
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="{dataset}.csv"'},
        )
    return res


@router.get("/journal")
def journal_list(
    code: str | None = Query(None),
    only_pending: bool = Query(False, description="只看未复盘"),
):
    try:
        return journal_svc.get_journal(code=code, only_pending=only_pending)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.post("/journal")
def journal_add(payload: dict):
    try:
        return journal_svc.add_journal(
            payload.get("trade_date"),
            payload.get("code", ""),
            payload.get("direction", "buy"),
            payload.get("reason"),
            payload.get("expectation"),
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.put("/journal/{jid}/review")
def journal_review(jid: int, payload: dict):
    try:
        return journal_svc.review_journal(jid, payload.get("result", ""), payload.get("review"))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.delete("/journal/{jid}")
def journal_remove(jid: int):
    return journal_svc.remove_journal(jid)


@router.get("/compare")
def compare_stocks(codes: str = Query(..., description="逗号分隔，2~4 只，如 600519,300308")):
    try:
        return compare_svc.compare_stocks(codes)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/backtest")
def backtest_run(payload: dict):
    try:
        return backtest_svc.run_backtest(
            filters=payload.get("filters"),
            hold_days=payload.get("hold_days", 30),
            top=payload.get("top", 20),
            sort=payload.get("sort", "roe"),
            force=bool(payload.get("force", False)),
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/alerts")
def alerts_list():
    try:
        return alert_svc.get_alerts()
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.post("/alerts")
def alerts_add(payload: dict):
    try:
        return alert_svc.add_alert(
            payload.get("asset_type", "stock"),
            payload.get("code", ""),
            payload.get("kind", "take_profit"),
            payload.get("price", 0),
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.delete("/alerts/{aid}")
def alerts_remove(aid: int):
    return alert_svc.remove_alert(aid)


@router.get("/fund/{code}")
def fund_detail(
    code: str,
    days: int = Query(365, ge=30, le=5000),
    force: bool = Query(False),
):
    """场外基金净值曲线与风险收益指标。"""
    try:
        return fund_svc.get_fund(code, days=days, force=force)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/export/{dataset}")
def export_data(
    dataset: str,
    type: str | None = Query(None),
    sort: str | None = Query(None),
    order: str | None = Query(None),
    q: str | None = Query(None),
    share: str | None = Query(None),
    days: int | None = Query(None),
    kind: str | None = Query(None),
):
    """数据集导出为 Excel。可用: spot / fund_rank / industry / lhb / board / etf / watchlist"""
    params = {k: v for k, v in {
        "type": type, "sort": sort, "order": order, "q": q,
        "share": share, "days": days, "kind": kind,
    }.items() if v is not None}
    try:
        buf, filename = export_svc.export_dataset(dataset, params)
        return StreamingResponse(
            buf,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": export_svc.content_disposition(filename)},
        )
    except HTTPException:
        raise
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=f"导出失败: {exc}") from exc


@router.get("/etf")
def etf_list(
    q: str | None = Query(None, description="代码或名称模糊匹配"),
    sort: str = Query("amount"),
    order: str = Query("desc", pattern="^(asc|desc)$"),
    limit: int | None = Query(None, ge=1, le=2000),
    force: bool = Query(False),
):
    """ETF 行情列表（约 1700 只）。"""
    try:
        return etf_svc.get_etf_list(q=q, sort=sort, order=order, limit=limit, force=force)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=503, detail=f"ETF 数据不可用: {exc}") from exc


@router.get("/etf/{code}/kline")
def etf_kline(
    code: str,
    days: int = Query(250, ge=20, le=3000),
    force: bool = Query(False),
):
    """ETF 历史行情。"""
    try:
        return etf_svc.get_etf_kline(code, days=days, force=force)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/lhb")
def lhb(
    days: int = Query(7, ge=1, le=90),
    limit: int = Query(200, ge=1, le=500),
    force: bool = Query(False),
):
    """全市场龙虎榜，按股票聚合（含上榜次数），按净买入降序。"""
    try:
        return lhb_svc.get_lhb(days=days, limit=limit, force=force)
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.get("/valuation/dates")
def valuation_dates():
    """fact_spot 已积累的快照日期（回放选择器用）。"""
    return {"dates": valuation_svc.get_history_dates()}


@router.get("/valuation/index")
def valuation_index(symbol: str = Query("沪深300"), force: bool = Query(False)):
    """指数 PE 历史分位（月频、20 年）。"""
    try:
        return valuation_svc.get_index_valuation(symbol, force=force)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/valuation/industry")
def valuation_industry(
    min_count: int = Query(5, ge=1, le=100),
    force: bool = Query(False),
    date: str | None = Query(None, description="回放模式：YYYY-MM-DD 的历史快照"),
):
    """行业估值排行（横向对比，已剔除亏损样本）。date 给定时回放当日快照。"""
    return valuation_svc.get_industry_valuation(
        min_count=min_count, force=force, trade_date=date or None,
    )


@router.get("/valuation/distribution")
def valuation_distribution(
    force: bool = Query(False),
    date: str | None = Query(None, description="回放模式：YYYY-MM-DD 的历史快照"),
):
    """全市场 PE 分布直方图。date 给定时回放当日快照。"""
    return valuation_svc.get_pe_distribution(force=force, trade_date=date or None)


@router.get("/stock/{code}/valuation")
def stock_valuation(code: str, force: bool = Query(False)):
    """个股在全市场与同行业中的估值水位。"""
    try:
        return valuation_svc.get_stock_valuation(code, force=force)
    except InvalidCodeError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/stock/{code}/growth")
def stock_growth(
    code: str,
    periods: int = Query(8, ge=1, le=20),
    force: bool = Query(False),
):
    """成长性：营收与净利润的同比（累计口径）与环比（单季口径）。"""
    try:
        return growth_svc.get_growth(code, periods=periods, force=force)
    except InvalidCodeError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/stock/{code}/dupont")
def stock_dupont(
    code: str,
    periods: int = Query(8, ge=1, le=20),
    force: bool = Query(False),
):
    """杜邦分析：ROE = 净利率 × 资产周转率 × 权益乘数。"""
    try:
        return dupont_svc.get_dupont(code, periods=periods, force=force)
    except InvalidCodeError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/stock/{code}/holders")
def stock_holders(
    code: str,
    period: str | None = Query(None, description="报告期 YYYYMMDD，默认最近一期"),
    force: bool = Query(False),
):
    """股东户数变化 + 十大流通股东。"""
    try:
        return holders_svc.get_holders(code, period=period, force=force)
    except InvalidCodeError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/stock/{code}/financials")
def stock_financials(
    code: str,
    periods: int = Query(8, ge=1, le=40),
    force: bool = Query(False),
):
    """三大报表：资产负债表 / 利润表 / 现金流量表。"""
    try:
        return report_svc.get_financials(code, periods=periods, force=force)
    except InvalidCodeError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/stock/{code}/events")
def stock_events(code: str, days: int = Query(90, ge=7, le=365)):
    """个股事件：资金快照 + 研报 + 公告 + 龙虎榜 + 分红。"""
    try:
        return events_svc.get_events(code, days=days)
    except InvalidCodeError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/stock/{code}/intraday")
def stock_intraday(code: str, force: bool = Query(False)):
    """当日分时：价格线 + 均价线 + 分钟成交量。"""
    try:
        return intraday_svc.get_intraday(code, force=force)
    except InvalidCodeError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/stock/{code}/profile")
def stock_profile(code: str, force: bool = Query(False)):
    """个股概况：基本信息 + 主营业务 + 上市信息 + 主营构成。"""
    try:
        return profile_svc.get_profile(code, force=force)
    except InvalidCodeError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/screen/fields")
def screen_fields() -> dict:
    """可筛选字段清单，供前端渲染条件构建器。"""
    return {"fields": [{"name": n, "label": lb, "unit": u, "group": g}
                       for n, lb, u, g in screen_svc.FIELDS]}


@router.post("/screen")
def screen(body: ScreenIn):
    """条件选股。所有条件按 AND 组合。"""
    try:
        return screen_svc.screen(
            filters=body.filters, sort=body.sort, order=body.order,
            limit=body.limit, offset=body.offset, period=body.period, force=body.force,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except AllProvidersFailed as exc:
        raise HTTPException(status_code=503, detail={"message": "选股数据源不可用", "detail": exc.details}) from exc


@router.get("/limitup")
def limitup(
    day: str | None = Query(None, description="YYYY-MM-DD，默认最近交易日"),
    force: bool = Query(False),
):
    """涨停池 + 炸板池 + 连板梯队。"""
    target = None
    if day:
        try:
            target = date.fromisoformat(day)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="日期格式应为 YYYY-MM-DD") from exc
    try:
        return limitup_svc.get_limitup(target, force=force)
    except AllProvidersFailed as exc:
        raise HTTPException(status_code=503, detail={"message": "涨停数据不可用", "detail": exc.details}) from exc


@router.get("/rank")
def rank(limit: int = Query(20, ge=1, le=100), force: bool = Query(False)):
    """四类榜单一次返回：涨幅 / 跌幅 / 主力净流入 / 成交额。"""
    try:
        return spot_svc.rankings(limit=limit, force=force)
    except AllProvidersFailed as exc:
        raise HTTPException(status_code=503, detail={"message": "行情源全部不可用", "detail": exc.details}) from exc


@router.get("/watchlist")
def watchlist(force: bool = Query(False), group: str | None = Query(None)):
    try:
        return spot_svc.watchlist_quotes(force=force, group=group)
    except AllProvidersFailed as exc:
        raise HTTPException(status_code=503, detail={"message": "行情源全部不可用", "detail": exc.details}) from exc


@router.post("/watchlist")
def add_watch(body: WatchIn):
    try:
        return spot_svc.add_watch(body.code, body.group)
    except InvalidCodeError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.put("/watchlist/group")
def watch_set_group(body: WatchGroupIn):
    try:
        return spot_svc.set_watch_group(body.key, body.group)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.delete("/watchlist/{key}")
def delete_watch(key: str):
    return spot_svc.remove_watch(key)


@router.get("/kline/{code}")
def kline(
    code: str,
    days: int = Query(120, ge=20, le=1000),
    adjust: str = Query("qfq", pattern="^(qfq|hfq|)$"),
):
    try:
        return get_kline(code, days=days, adjust=adjust)
    except InvalidCodeError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except AllProvidersFailed as exc:
        raise HTTPException(status_code=503, detail={"message": "K线源全部不可用", "detail": exc.details}) from exc


@router.get("/index")
def indexes():
    try:
        return get_indexes()
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=503, detail=f"指数行情不可用: {exc}") from exc


@router.post("/snapshot")
def snapshot():
    """把当前快照落一份到 DuckDB，用于盘后复盘与历史截面。"""
    df, meta = spot_svc.get_spot(force=True)
    written = store.save_spot(df, trade_date=date.today())
    return {"written": written, "trade_date": date.today().isoformat(), "meta": meta}


@router.get("/db/summary")
def db_summary():
    return {"summary": store.summary(), "dates": [d.isoformat() for d in store.spot_dates()]}
