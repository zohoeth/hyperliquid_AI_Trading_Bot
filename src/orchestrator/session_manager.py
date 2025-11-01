"""Session state manager for trading system."""

import json
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional

from src.config.settings import settings
from src.storage.database import get_trade_database


class SessionManager:
    """Manages trading session state, invocations, and performance history using database."""

    def __init__(self, session_file: Optional[str] = None):
        """
        Initialize session manager with database backend.

        Args:
            session_file: Deprecated - kept for backwards compatibility
        """
        self.db = get_trade_database()

        # Initialize session in database if needed
        session_state = self.db.get_session_state()
        if session_state is None:
            # Create new session
            self.db.init_session(initial_balance=0.0)

        self.state = self._load_state_from_db()

    def _load_state_from_db(self) -> dict:
        """Load session state from database."""
        db_state = self.db.get_session_state()
        if db_state is None:
            # Shouldn't happen, but just in case
            return self._create_new_state()

        # Convert ISO strings to datetime
        return {
            "start_time": datetime.fromisoformat(db_state["start_time"]),
            "last_invocation": datetime.fromisoformat(db_state["last_cycle_time"]),
            "invocation_count": db_state["cycle_count"],
            "total_return_pct": db_state["total_return_pct"],
            "initial_balance": db_state["initial_balance"],
            "sharpe_ratio": db_state["sharpe_ratio"],
            "win_rate": db_state["win_rate"],
            "total_trades": db_state["total_trades"],
            "winning_trades": db_state["winning_trades"],
        }

    def _create_new_state(self) -> dict:
        """Create new session state (fallback)."""
        now = datetime.now()
        return {
            "start_time": now,
            "last_invocation": now,
            "invocation_count": 0,
            "total_return_pct": 0.0,
            "initial_balance": 0.0,
            "sharpe_ratio": 0.0,
            "win_rate": 0.0,
            "total_trades": 0,
            "winning_trades": 0,
        }

    def _save_state(self):
        """Save session state to database."""
        self.db.update_session(
            cycle_count=self.state["invocation_count"],
            current_balance=self.state.get("current_balance", self.state["initial_balance"]),
            sharpe_ratio=self.state["sharpe_ratio"],
            win_rate=self.state["win_rate"],
            total_trades=self.state["total_trades"],
            winning_trades=self.state["winning_trades"],
        )

    def increment_invocation(self):
        """Increment invocation counter and update last invocation time."""
        self.state["invocation_count"] += 1
        self.state["last_invocation"] = datetime.now()
        self._save_state()

    def get_minutes_trading(self) -> int:
        """Get total minutes since trading started."""
        delta = datetime.now() - self.state["start_time"]
        return int(delta.total_seconds() / 60)

    def get_invocation_count(self) -> int:
        """Get total number of invocations."""
        return self.state["invocation_count"]

    def get_current_time(self) -> str:
        """Get current time as formatted string."""
        return datetime.now().strftime("%Y-%m-%d %H:%M:%S.%f")

    def set_initial_balance(self, balance: float):
        """Set initial account balance."""
        if self.state["initial_balance"] == 0.0:
            self.state["initial_balance"] = balance
            self._save_state()

    def update_performance(
        self,
        current_account_value: float,
        sharpe_ratio: float,
        win_rate: float,
    ):
        """
        Update performance metrics.

        Args:
            current_account_value: Current total account value
            sharpe_ratio: Sharpe ratio
            win_rate: Win rate (0.0 to 1.0)
        """
        if self.state["initial_balance"] > 0:
            self.state["total_return_pct"] = (
                (current_account_value - self.state["initial_balance"])
                / self.state["initial_balance"]
                * 100
            )
        else:
            self.state["total_return_pct"] = 0.0

        self.state["sharpe_ratio"] = sharpe_ratio
        self.state["win_rate"] = win_rate
        self._save_state()

    def record_trade(
        self,
        coin: str,
        signal: str,
        side: str,
        entry_price: float,
        exit_price: Optional[float],
        quantity: float,
        leverage: int,
        pnl: Optional[float],
        is_closed: bool = False,
        sl_order_id: Optional[int] = None,
        tp_order_id: Optional[int] = None,
        stop_loss: Optional[float] = None,
        take_profit: Optional[float] = None,
    ):
        """
        Record a trade in database.

        Args:
            coin: Coin symbol
            signal: ENTRY, CLOSE
            side: LONG or SHORT
            entry_price: Entry price
            exit_price: Exit price (if closed)
            quantity: Position size (always positive)
            leverage: Leverage used
            pnl: Profit/loss (if closed)
            is_closed: Whether trade is closed
            sl_order_id: Stop loss order ID from exchange
            tp_order_id: Take profit order ID from exchange
            stop_loss: Stop loss price
            take_profit: Take profit price
        """

        if not is_closed:
            # New trade (ENTRY)
            self.db.record_trade(
                coin=coin,
                signal=signal,
                side=side,
                entry_price=entry_price,
                quantity=quantity,  # Already positive from orchestrator
                leverage=leverage,
                stop_loss=stop_loss,
                take_profit=take_profit,
                sl_order_id=sl_order_id,
                tp_order_id=tp_order_id,
            )
        else:
            # Trade closed - find open trade and close it
            open_trades = self.db.get_open_trades(coin=coin)
            if open_trades:
                trade_id = open_trades[0]["id"]
                trade_entry_price = open_trades[0]["entry_price"]
                trade_quantity = open_trades[0]["quantity"]

                # Calculate PnL if not provided
                if pnl is None and exit_price is not None and trade_entry_price is not None:
                    price_diff = exit_price - trade_entry_price
                    pnl = price_diff * trade_quantity * leverage if leverage else price_diff * trade_quantity

                # Calculate PnL percentage
                if trade_entry_price and trade_entry_price > 0 and trade_quantity > 0:
                    pnl_pct = ((exit_price or trade_entry_price) - trade_entry_price) / trade_entry_price * 100
                else:
                    pnl_pct = 0.0

                # Determine close reason by checking which TP/SL order triggered
                close_reason = self._determine_close_reason(
                    coin=coin,
                    sl_order_id=open_trades[0].get("sl_order_id"),
                    tp_order_id=open_trades[0].get("tp_order_id"),
                )

                self.db.close_trade(
                    trade_id=trade_id,
                    exit_price=exit_price or trade_entry_price,
                    pnl=pnl or 0.0,
                    pnl_pct=pnl_pct,
                    close_reason=close_reason,
                )

                # Update stats
                if pnl and pnl > 0:
                    self.state["winning_trades"] += 1
                self.state["total_trades"] += 1

        self._save_state()

    def get_trade_history(self, limit: int = 100) -> list[dict]:
        """
        Get recent trade history from database.

        Args:
            limit: Maximum number of trades to return

        Returns:
            List of trade records
        """
        return self.db.get_recent_trades(limit=limit)

    def get_session_context(self) -> str:
        """
        Get formatted session context for agent prompt.

        Returns:
            Formatted string with session information
        """
        minutes = self.get_minutes_trading()
        current_time = self.get_current_time()
        invocations = self.get_invocation_count()

        return (
            f"It has been {minutes} minutes since you started trading.\n"
            f"The current time is {current_time} and you've been invoked {invocations} times."
        )

    def get_performance_summary(self) -> dict:
        """
        Get performance summary.

        Returns:
            Dictionary with performance metrics
        """
        return {
            "total_return_pct": self.state["total_return_pct"],
            "sharpe_ratio": self.state["sharpe_ratio"],
            "win_rate": self.state["win_rate"],
            "total_trades": self.state["total_trades"],
            "winning_trades": self.state["winning_trades"],
            "initial_balance": self.state["initial_balance"],
            "current_balance": self.state.get("current_balance", 0.0),
            "total_pnl": self.state.get("total_pnl", 0.0),
        }

    def reset_session(self):
        """Reset session state (start new trading session)."""
        self.state = self._create_new_state()
        self._save_state()

    def _determine_close_reason(
        self,
        coin: str,
        sl_order_id: Optional[int],
        tp_order_id: Optional[int],
    ) -> str:
        """
        Determine why trade was closed by checking which order triggered.

        Args:
            coin: Coin symbol
            sl_order_id: Stop loss order ID
            tp_order_id: Take profit order ID

        Returns:
            "SL", "TP", or "MANUAL"
        """
        from src.integrations.hyperliquid import get_hyperliquid_client
        import asyncio

        try:
            client = get_hyperliquid_client()

            # Get recent fills for this coin
            loop = asyncio.get_event_loop()
            fills = loop.run_until_complete(client.get_user_fills())

            # Check last few fills for this coin
            for fill in fills[:10]:  # Check last 10 fills
                if fill.get("coin") != coin:
                    continue

                fill_oid = fill.get("oid")

                # Check if this fill matches our SL or TP order
                if sl_order_id and fill_oid == sl_order_id:
                    logger.info(f"Position closed by Stop Loss (oid={sl_order_id})")
                    return "SL"
                elif tp_order_id and fill_oid == tp_order_id:
                    logger.info(f"Position closed by Take Profit (oid={tp_order_id})")
                    return "TP"

            # If no match found, assume manual close
            logger.info(f"Position closed manually (no TP/SL match found)")
            return "MANUAL"

        except Exception as e:
            logger.error(f"Error determining close reason: {e}")
            return "MANUAL"


# Global session manager instance
_session_manager: Optional[SessionManager] = None


def get_session_manager() -> SessionManager:
    """Get or create session manager instance (singleton)."""
    global _session_manager
    if _session_manager is None:
        _session_manager = SessionManager()
    return _session_manager
