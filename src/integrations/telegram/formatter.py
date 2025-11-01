"""
Message formatting utilities for Telegram notifications.
"""

from datetime import datetime
from typing import Any


def format_trade_opened(trade_info: dict[str, Any]) -> str:
    """
    Format message for newly opened position.

    Args:
        trade_info: Dictionary with trade details
            - coin: str (e.g., "BTC")
            - side: str ("long" or "short")
            - size: float
            - entry_price: float
            - leverage: int (optional)
            - reason: str (optional)

    Returns:
        Formatted message string
    """
    coin = trade_info.get("coin", "UNKNOWN")
    side = trade_info.get("side", "").upper()
    size = trade_info.get("size", 0.0)
    entry_price = trade_info.get("entry_price", 0.0)
    leverage = trade_info.get("leverage", 1)
    reason = trade_info.get("reason", "AI decision")

    # Choose emoji based on side
    emoji = "🟢" if side == "LONG" else "🔴"

    message = f"""{emoji} <b>NEW POSITION OPENED</b>

<b>{coin}-PERP</b>
Side: {side}
Size: {size} {coin}
Entry: ${entry_price:,.2f}
Leverage: {leverage}x

Reason: {reason}

Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"""

    return message


def format_trade_closed(trade_info: dict[str, Any]) -> str:
    """
    Format message for closed position.

    Args:
        trade_info: Dictionary with trade details
            - coin: str
            - side: str
            - size: float
            - entry_price: float
            - exit_price: float
            - pnl: float (dollar amount)
            - pnl_pct: float (percentage)
            - duration: str (optional, e.g., "2h 15m")
            - reason: str (optional)

    Returns:
        Formatted message string
    """
    coin = trade_info.get("coin", "UNKNOWN")
    side = trade_info.get("side", "").upper()
    size = trade_info.get("size", 0.0)
    entry_price = trade_info.get("entry_price", 0.0)
    exit_price = trade_info.get("exit_price", 0.0)
    pnl = trade_info.get("pnl", 0.0)
    pnl_pct = trade_info.get("pnl_pct", 0.0)
    duration = trade_info.get("duration", "N/A")
    reason = trade_info.get("reason", "AI decision")

    # Choose emoji based on PnL
    if pnl > 0:
        result_emoji = "✅"
        result_text = "Winning trade"
        pnl_sign = "+"
    else:
        result_emoji = "❌"
        result_text = "Losing trade"
        pnl_sign = ""

    message = f"""🔴 <b>POSITION CLOSED</b>

<b>{coin}-PERP</b>
Side: {side}
Entry: ${entry_price:,.2f} → Exit: ${exit_price:,.2f}
Size: {size} {coin}
PnL: {pnl_sign}${pnl:.2f} ({pnl_sign}{pnl_pct:.2f}%)
Duration: {duration}

{result_emoji} {result_text}

Reason: {reason}

Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"""

    return message


def format_status(account_data: dict[str, Any], positions: list[dict[str, Any]]) -> str:
    """
    Format status message with account and position info.

    Args:
        account_data: Dictionary with account metrics
            - current_balance: float
            - initial_balance: float
            - total_pnl: float
            - total_return_pct: float
            - total_trades: int
            - winning_trades: int
            - win_rate: float
        positions: List of open positions, each with:
            - coin: str
            - side: str
            - size: float
            - entry_price: float
            - unrealized_pnl: float

    Returns:
        Formatted status message
    """
    current_balance = account_data.get("current_balance", 0.0)
    initial_balance = account_data.get("initial_balance", 0.0)
    total_pnl = account_data.get("total_pnl", 0.0)
    total_return_pct = account_data.get("total_return_pct", 0.0)
    total_trades = account_data.get("total_trades", 0)
    winning_trades = account_data.get("winning_trades", 0)
    win_rate = account_data.get("win_rate", 0.0)

    # Format PnL with sign
    pnl_sign = "+" if total_pnl >= 0 else ""
    return_sign = "+" if total_return_pct >= 0 else ""

    message = f"""📊 <b>TRADING BOT STATUS</b>

💰 <b>Account:</b>
Balance: ${current_balance:,.2f}
Total PnL: {pnl_sign}${total_pnl:,.2f} ({return_sign}{total_return_pct:.2f}%)
Initial: ${initial_balance:,.2f}

📈 <b>Performance:</b>
Total Trades: {total_trades}
Win Rate: {win_rate:.1%}
Winning Trades: {winning_trades}

🎯 <b>Open Positions: {len(positions)}</b>"""

    if positions:
        for pos in positions:
            coin = pos.get("coin", "UNKNOWN")
            side = pos.get("side", "").upper()
            size = pos.get("size", 0.0)
            entry_price = pos.get("entry_price", 0.0)
            unrealized_pnl = pos.get("unrealized_pnl", 0.0)

            pnl_emoji = "🟢" if unrealized_pnl >= 0 else "🔴"
            upnl_sign = "+" if unrealized_pnl >= 0 else ""

            message += f"\n{pnl_emoji} {coin}-PERP: {side} {size} @ ${entry_price:,.2f} (Unrealized: {upnl_sign}${unrealized_pnl:.2f})"
    else:
        message += "\nNo open positions"

    message += f"\n\nLast Update: {datetime.now().strftime('%H:%M:%S')}"

    return message


def format_error(error_msg: str) -> str:
    """
    Format error notification message.

    Args:
        error_msg: Error description

    Returns:
        Formatted error message
    """
    return f"""⚠️ <b>BOT ERROR</b>

{error_msg}

Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"""


def format_bot_started() -> str:
    """Format bot startup notification."""
    return f"""✅ <b>TRADING BOT STARTED</b>

Bot is now running and monitoring markets.

Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"""


def format_bot_stopped() -> str:
    """Format bot shutdown notification."""
    return f"""🛑 <b>TRADING BOT STOPPED</b>

Bot has been shut down.

Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"""
