"""Tools for trading agents to interact with HyperLiquid."""

import asyncio
from typing import Any, Optional

from crewai.tools import BaseTool
from pydantic import BaseModel, Field

from src.integrations.hyperliquid import get_hyperliquid_client


# ==================== Market Data Tools ====================


class GetMarketDataInput(BaseModel):
    """Input for GetMarketDataTool."""

    coin: str = Field(..., description="Coin symbol (e.g., 'BTC', 'ETH', 'SOL')")


class GetMarketDataTool(BaseTool):
    """Tool to get current market data for a coin."""

    name: str = "get_market_data"
    description: str = """Get current market data for a cryptocurrency.
    Returns: price, 24h change, volume, funding rate, open interest."""
    args_schema: type[BaseModel] = GetMarketDataInput

    def _run(self, coin: str) -> str:
        """Execute the tool synchronously."""
        return asyncio.run(self._arun(coin))

    async def _arun(self, coin: str) -> str:
        """Execute the tool asynchronously."""
        try:
            client = get_hyperliquid_client()

            # Get metadata
            meta = await client.get_meta()

            # Find coin in universe
            coin_data = None
            for asset in meta["universe"]:
                if asset["name"] == coin:
                    coin_data = asset
                    break

            if not coin_data:
                return f"Error: Asset {coin} not found"

            # Get L2 snapshot for current price
            l2 = await client.get_l2_snapshot(coin)

            best_bid = l2["levels"][0][0]["px"] if l2["levels"][0] else "N/A"
            best_ask = l2["levels"][1][0]["px"] if l2["levels"][1] else "N/A"

            result = f"""
📊 Market data for {coin}:
- Best Bid: ${best_bid}
- Best Ask: ${best_ask}
- Spread: {float(best_ask) - float(best_bid) if best_ask != "N/A" and best_bid != "N/A" else "N/A"}
- Max Leverage: {coin_data.get('maxLeverage', 'N/A')}
- Size Decimals: {coin_data.get('szDecimals', 'N/A')}
"""
            return result.strip()

        except Exception as e:
            return f"Error fetching data: {str(e)}"


class GetOrderbookInput(BaseModel):
    """Input for GetOrderbookTool."""

    coin: str = Field(..., description="Coin symbol (e.g., 'BTC', 'ETH', 'SOL')")


class GetOrderbookTool(BaseTool):
    """Tool to get orderbook depth for a coin."""

    name: str = "get_orderbook"
    description: str = """Get orderbook for a cryptocurrency.
    Shows top-5 bid and ask levels with volumes."""
    args_schema: type[BaseModel] = GetOrderbookInput

    def _run(self, coin: str) -> str:
        """Execute the tool synchronously."""
        return asyncio.run(self._arun(coin))

    async def _arun(self, coin: str) -> str:
        """Execute the tool asynchronously."""
        try:
            client = get_hyperliquid_client()
            l2 = await client.get_l2_snapshot(coin)

            bids = l2["levels"][0][:5] if l2["levels"][0] else []
            asks = l2["levels"][1][:5] if l2["levels"][1] else []

            result = f"📖 Orderbook for {coin}:\n\n"
            result += "ASKS (sells):\n"
            for ask in reversed(asks):
                result += f"  ${ask['px']}: {ask['sz']} ({ask['n']} orders)\n"

            result += "\n"
            result += "BIDS (buys):\n"
            for bid in bids:
                result += f"  ${bid['px']}: {bid['sz']} ({bid['n']} orders)\n"

            return result

        except Exception as e:
            return f"Error fetching orderbook: {str(e)}"


# ==================== Account Tools ====================


class GetAccountStateTool(BaseTool):
    """Tool to get current account state."""

    name: str = "get_account_state"
    description: str = """Get current trading account state.
    Returns: balance, open positions, margin used, available funds."""
    args_schema: type[BaseModel] = BaseModel

    def _run(self) -> str:
        """Execute the tool synchronously."""
        return asyncio.run(self._arun())

    async def _arun(self) -> str:
        """Execute the tool asynchronously."""
        try:
            client = get_hyperliquid_client()
            user_state = await client.get_user_state()

            margin_summary = user_state.get("marginSummary", {})
            account_value = margin_summary.get("accountValue", "0")
            withdrawable = user_state.get("withdrawable", "0")
            total_margin_used = margin_summary.get("totalMarginUsed", "0")
            total_position_value = margin_summary.get("totalNtlPos", "0")

            positions = user_state.get("assetPositions", [])

            result = f"""
💰 Account State:
- Account Value: ${account_value}
- Withdrawable: ${withdrawable}
- Margin Used: ${total_margin_used}
- Total Position Value: ${total_position_value}
- Open Positions: {len(positions)}
"""

            if positions:
                result += "\n📍 Open Positions:\n"
                for pos in positions:
                    p = pos["position"]
                    coin = p["coin"]
                    size = float(p["szi"])
                    entry_px = p.get("entryPx", "N/A")
                    unrealized_pnl = p.get("unrealizedPnl", "0")
                    leverage = p["leverage"]["value"]

                    side = "LONG" if size > 0 else "SHORT"
                    result += f"  {coin}: {side} {abs(size)} @ ${entry_px} | PnL: ${unrealized_pnl} | Leverage: {leverage}x\n"

            return result.strip()

        except Exception as e:
            return f"Error fetching account state: {str(e)}"


class GetOpenOrdersTool(BaseTool):
    """Tool to get open orders."""

    name: str = "get_open_orders"
    description: str = "Get list of all open orders"
    args_schema: type[BaseModel] = BaseModel

    def _run(self) -> str:
        """Execute the tool synchronously."""
        return asyncio.run(self._arun())

    async def _arun(self) -> str:
        """Execute the tool asynchronously."""
        try:
            client = get_hyperliquid_client()
            orders = await client.get_open_orders()

            if not orders:
                return "📋 No open orders"

            result = f"📋 Open Orders ({len(orders)}):\n\n"
            for order in orders:
                coin = order["coin"]
                side = "BUY" if order["side"] == "B" else "SELL"
                size = order["sz"]
                price = order["limitPx"]
                oid = order["oid"]

                result += f"  {coin}: {side} {size} @ ${price} (ID: {oid})\n"

            return result

        except Exception as e:
            return f"Error fetching orders: {str(e)}"


# ==================== Trading Tools ====================


class PlaceOrderInput(BaseModel):
    """Input for PlaceOrderTool."""

    coin: str = Field(..., description="Coin symbol (e.g., 'BTC', 'ETH')")
    is_buy: bool = Field(..., description="True for buy, False for sell")
    size: float = Field(..., description="Position size")
    price: Optional[float] = Field(None, description="Limit price (None for market order)")
    reduce_only: bool = Field(False, description="Reduce only flag")


class PlaceOrderTool(BaseTool):
    """Tool to place an order."""

    name: str = "place_order"
    description: str = """Place a buy or sell order.
    Parameters: coin, is_buy (True/False), size, price (optional for limit orders), reduce_only."""
    args_schema: type[BaseModel] = PlaceOrderInput

    def _run(self, coin: str, is_buy: bool, size: float, price: Optional[float] = None, reduce_only: bool = False) -> str:
        """Execute the tool synchronously."""
        return asyncio.run(self._arun(coin, is_buy, size, price, reduce_only))

    async def _arun(self, coin: str, is_buy: bool, size: float, price: Optional[float] = None, reduce_only: bool = False) -> str:
        """Execute the tool asynchronously."""
        try:
            client = get_hyperliquid_client()

            if price is None:
                # Market order
                result = await client.market_order(coin, is_buy, size, reduce_only=reduce_only)
            else:
                # Limit order
                result = await client.place_order(coin, is_buy, size, price, reduce_only=reduce_only)

            status = result.get("status", "unknown")
            if status == "ok":
                data = result.get("response", {}).get("data", {})
                statuses = data.get("statuses", [])
                if statuses and statuses[0].get("filled"):
                    return f"✅ Order filled: {coin} {'BUY' if is_buy else 'SELL'} {size}"
                else:
                    return f"✅ Order placed: {coin} {'BUY' if is_buy else 'SELL'} {size} @ ${price}"
            else:
                return f"❌ Order placement error: {status}"

        except Exception as e:
            return f"❌ Error: {str(e)}"


class CancelOrderInput(BaseModel):
    """Input for CancelOrderTool."""

    coin: str = Field(..., description="Coin symbol")
    oid: int = Field(..., description="Order ID")


class CancelOrderTool(BaseTool):
    """Tool to cancel an order."""

    name: str = "cancel_order"
    description: str = "Cancel order by ID"
    args_schema: type[BaseModel] = CancelOrderInput

    def _run(self, coin: str, oid: int) -> str:
        """Execute the tool synchronously."""
        return asyncio.run(self._arun(coin, oid))

    async def _arun(self, coin: str, oid: int) -> str:
        """Execute the tool asynchronously."""
        try:
            client = get_hyperliquid_client()
            result = await client.cancel_order(coin, oid)

            status = result.get("status", "unknown")
            if status == "ok":
                return f"✅ Order cancelled: {coin} (ID: {oid})"
            else:
                return f"❌ Order cancellation error: {status}"

        except Exception as e:
            return f"❌ Error: {str(e)}"


# ==================== Export all tools ====================

ALL_TOOLS = {
    "market_data": [GetMarketDataTool(), GetOrderbookTool()],
    "account": [GetAccountStateTool(), GetOpenOrdersTool()],
    "trading": [PlaceOrderTool(), CancelOrderTool()],
}

# Tools for each agent type
MARKET_ANALYST_TOOLS = [
    GetMarketDataTool(),
    GetOrderbookTool(),
]

RISK_MANAGER_TOOLS = [
    GetAccountStateTool(),
    GetOpenOrdersTool(),
    GetMarketDataTool(),
]

STRATEGY_AGENT_TOOLS = [
    GetMarketDataTool(),
    GetAccountStateTool(),
]

EXECUTION_AGENT_TOOLS = [
    PlaceOrderTool(),
    CancelOrderTool(),
    GetOpenOrdersTool(),
    GetAccountStateTool(),
]

PERFORMANCE_MONITOR_TOOLS = [
    GetAccountStateTool(),
    GetOpenOrdersTool(),
]
