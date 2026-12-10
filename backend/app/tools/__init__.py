from app.tools.analysis_tools import get_annual_reports
from app.tools.news_tools import get_company_news, get_corporate_announcements
from app.tools.stock_tools import (
    calculate_returns,
    compare_companies,
    get_financial_metrics,
    get_stock_price,
)

RESEARCH_TOOLS = [
    get_stock_price,
    get_financial_metrics,
    calculate_returns,
    compare_companies,
    get_company_news,
    get_corporate_announcements,
    get_annual_reports,
]

__all__ = [
    "RESEARCH_TOOLS",
    "get_stock_price",
    "get_financial_metrics",
    "calculate_returns",
    "compare_companies",
    "get_company_news",
    "get_corporate_announcements",
    "get_annual_reports",
]
