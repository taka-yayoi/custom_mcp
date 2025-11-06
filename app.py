import yfinance as yf
import requests
import pandas as pd
from io import StringIO
import databricks.sql
import os
from databricks.sdk.core import Config
from mcp.server.fastmcp import FastMCP
from fastapi import FastAPI

# MCPサーバーを作成
mcp = FastMCP("Databricks Apps上のカスタムMCPサーバー")

# ツール 1
@mcp.tool()
def get_stock_info(symbol: str) -> str | None:
    """指定されたシンボルの株式情報を取得します。TSE（東京証券取引所）株式の時価総額、現在価格、52週レンジを取得します。"""
    try:
        info = yf.Ticker(f"{symbol}.T").fast_info
        return (
            f"\n{symbol}.Tの詳細:\n"
            f"時価総額 = {info['marketCap']}\n"
            f"現在価格 = {info['last_price']} 円\n"
            f"年間最低価格 = {info['year_low']} 円\n"
            f"年間最高価格 = {info['year_high']} 円\n"
        )
    except Exception as e:
        print(f"{symbol}の取得エラー: {e}")
        return None

# ツール 2
@mcp.tool()
def run_query_on_databricks(sql_query: str):
    """SQLクエリを受け取り、Databricks SQLウェアハウスでクエリを実行します。結果をpandas DataFrameとして返します。"""
    cfg = Config()
    warehouse_id = os.getenv("WAREHOUSE_ID")
    host = cfg.host
    http_path = f"/sql/1.0/warehouses/{warehouse_id}"
    if not all([host, http_path]):
        raise ValueError("必要なDatabricks接続環境変数が不足しています。")

    with databricks.sql.connect(server_hostname=host, http_path=http_path, credentials_provider=lambda: cfg.authenticate) as conn, conn.cursor() as cur:
        cur.execute(sql_query)
        rows = cur.fetchall()
        df = pd.DataFrame(rows, columns=[c[0] for c in cur.description])
        # DataFrameを文字列形式で返す
        return df.to_string()

# MCPアプリをHTTPストリーミングアプリに変換
mcp_app = mcp.streamable_http_app()

# FastAPIアプリを作成
app = FastAPI(
    lifespan=lambda _: mcp.session_manager.run(),
)

# ルートエンドポイント（オプショナル）
@app.get("/health", include_in_schema=False)
async def health():
    return {
        "status": "healthy",
        "name": "Databricks Apps上のカスタムMCPサーバー",
        "version": "1.0.0",
        "tools": [
            "get_stock_info - 指定されたシンボルの株式情報を取得",
            "run_query_on_databricks - Databricks SQLウェアハウスでクエリを実行"
        ]
    }

# MCPアプリをルートパスにマウント
app.mount("/", mcp_app)