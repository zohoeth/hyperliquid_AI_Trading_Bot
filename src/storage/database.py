"""
SQLite database for storing trading history, decisions, and AI memory.

This module replaces JSON file storage with a proper database for:
- Trade history with full details
- AI decision history with reasoning
- Performance metrics over time
- Strategy effectiveness tracking
"""

import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Optional, List, Dict, Any
from loguru import logger

from src.config.settings import settings


class TradeDatabase:
    """
    SQLite database for trading system memory and history.

    Tables:
    - trades: All executed trades with full details
    - decisions: AI decisions with reasoning (even HOLD decisions)
    - market_conditions: Market state when decisions were made
    - session_state: Current session metadata
    - performance_metrics: Performance snapshots over time
    """

    def __init__(self, db_path: Optional[str] = None):
        """
        Initialize database connection and create tables.

        Args:
            db_path: Path to SQLite database file (default: data/trading.db)
        """
        if db_path is None:
            db_path = settings.base_dir / "data" / "trading.db"

        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)

        self.conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        self.conn.row_factory = sqlite3.Row  # Return rows as dictionaries

        self._create_tables()
        logger.info(f"Database initialized at {self.db_path}")

    def _create_tables(self):
        """Create database tables if they don't exist."""
        cursor = self.conn.cursor()

        # Trades table - executed trades
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS trades (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp TEXT NOT NULL,
                coin TEXT NOT NULL,
                signal TEXT NOT NULL,  -- ENTRY, CLOSE
                side TEXT NOT NULL,  -- LONG, SHORT
                entry_price REAL NOT NULL,
                exit_price REAL,
                quantity REAL NOT NULL,
                leverage INTEGER NOT NULL,
                stop_loss REAL,
                take_profit REAL,
                sl_order_id INTEGER,  -- HyperLiquid order ID for SL
                tp_order_id INTEGER,  -- HyperLiquid order ID for TP
                pnl REAL,
                pnl_pct REAL,
                is_closed INTEGER DEFAULT 0,  -- 0=open, 1=closed
                close_reason TEXT,  -- TP, SL, MANUAL
                duration_minutes INTEGER,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)

        # Decisions table - ALL AI decisions (including HOLD)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS decisions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp TEXT NOT NULL,
                cycle_number INTEGER NOT NULL,
                coin TEXT NOT NULL,
                signal TEXT NOT NULL,  -- ENTRY, CLOSE, HOLD
                confidence REAL NOT NULL,
                reasoning TEXT NOT NULL,  -- Full Chain of Thought

                -- Market conditions at decision time
                price REAL NOT NULL,
                rsi_7 REAL,
                rsi_14 REAL,
                macd REAL,
                ema_20 REAL,
                ema_50 REAL,

                -- Decision details (if ENTRY)
                quantity REAL,
                leverage INTEGER,
                stop_loss REAL,
                take_profit REAL,

                -- Outcome tracking (updated later)
                was_executed INTEGER DEFAULT 0,  -- Was trade actually executed?
                outcome_pnl REAL,  -- Final PnL if executed
                outcome_status TEXT,  -- SUCCESS, FAILED, STOPPED_OUT, etc.

                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)

        # Market conditions table - snapshot of market state per cycle
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS market_conditions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp TEXT NOT NULL,
                cycle_number INTEGER NOT NULL,
                coin TEXT NOT NULL,

                -- Price data
                price REAL NOT NULL,
                ema_20 REAL,
                ema_50 REAL,

                -- Momentum
                rsi_7 REAL,
                rsi_14 REAL,
                macd REAL,

                -- Volatility
                atr_14 REAL,

                -- Sentiment
                funding_rate REAL,
                open_interest REAL,

                -- Volume
                volume_24h REAL,

                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)

        # Session state table - current session info
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS session_state (
                id INTEGER PRIMARY KEY CHECK (id = 1),  -- Only one row
                start_time TEXT NOT NULL,
                last_cycle_time TEXT NOT NULL,
                cycle_count INTEGER DEFAULT 0,
                initial_balance REAL NOT NULL,
                current_balance REAL NOT NULL,
                total_return_pct REAL DEFAULT 0.0,
                sharpe_ratio REAL DEFAULT 0.0,
                win_rate REAL DEFAULT 0.0,
                total_trades INTEGER DEFAULT 0,
                winning_trades INTEGER DEFAULT 0,
                updated_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)

        # Performance metrics table - snapshots over time
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS performance_snapshots (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp TEXT NOT NULL,
                cycle_number INTEGER NOT NULL,
                account_value REAL NOT NULL,
                total_return_pct REAL NOT NULL,
                sharpe_ratio REAL NOT NULL,
                win_rate REAL NOT NULL,
                total_trades INTEGER NOT NULL,
                open_positions INTEGER NOT NULL,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)

        # Conversation history table - for multi-round DeepSeek API
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS conversation_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                coin TEXT NOT NULL,
                cycle_number INTEGER NOT NULL,
                role TEXT NOT NULL,  -- 'user' or 'assistant'
                content TEXT NOT NULL,  -- Final answer (without reasoning_content)
                timestamp TEXT NOT NULL,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)

        # Create indexes for faster queries
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_trades_coin ON trades(coin)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_trades_timestamp ON trades(timestamp)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_decisions_coin ON decisions(coin)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_decisions_cycle ON decisions(cycle_number)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_conversation_coin ON conversation_history(coin)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_conversation_cycle ON conversation_history(cycle_number)")

        self.conn.commit()

    # ==================== Trade Operations ====================

    def record_trade(
        self,
        coin: str,
        signal: str,
        side: str,
        entry_price: float,
        quantity: float,
        leverage: int,
        stop_loss: Optional[float] = None,
        take_profit: Optional[float] = None,
        sl_order_id: Optional[int] = None,
        tp_order_id: Optional[int] = None,
    ) -> int:
        """
        Record a new trade (ENTRY).

        Args:
            sl_order_id: Stop loss order ID from exchange
            tp_order_id: Take profit order ID from exchange

        Returns:
            Trade ID
        """
        cursor = self.conn.cursor()
        cursor.execute("""
            INSERT INTO trades (
                timestamp, coin, signal, side, entry_price, quantity,
                leverage, stop_loss, take_profit, sl_order_id, tp_order_id, is_closed
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0)
        """, (
            datetime.now().isoformat(),
            coin,
            signal,
            side,
            entry_price,
            quantity,
            leverage,
            stop_loss,
            take_profit,
            sl_order_id,
            tp_order_id,
        ))
        self.conn.commit()
        return cursor.lastrowid

    def close_trade(
        self,
        trade_id: int,
        exit_price: float,
        pnl: float,
        pnl_pct: float,
        close_reason: str,
    ):
        """Close an existing trade and record outcome."""
        cursor = self.conn.cursor()

        # Get trade start time to calculate duration
        cursor.execute("SELECT timestamp FROM trades WHERE id = ?", (trade_id,))
        row = cursor.fetchone()
        if row:
            start_time = datetime.fromisoformat(row['timestamp'])
            duration = int((datetime.now() - start_time).total_seconds() / 60)
        else:
            duration = 0

        cursor.execute("""
            UPDATE trades SET
                exit_price = ?,
                pnl = ?,
                pnl_pct = ?,
                is_closed = 1,
                close_reason = ?,
                duration_minutes = ?
            WHERE id = ?
        """, (exit_price, pnl, pnl_pct, close_reason, duration, trade_id))
        self.conn.commit()

    def get_open_trades(self, coin: Optional[str] = None) -> List[Dict[str, Any]]:
        """Get all open trades (optionally filtered by coin)."""
        cursor = self.conn.cursor()
        if coin:
            cursor.execute("SELECT * FROM trades WHERE is_closed = 0 AND coin = ?", (coin,))
        else:
            cursor.execute("SELECT * FROM trades WHERE is_closed = 0")
        return [dict(row) for row in cursor.fetchall()]

    def get_recent_trades(self, limit: int = 20) -> List[Dict[str, Any]]:
        """Get recent trades (open and closed)."""
        cursor = self.conn.cursor()
        cursor.execute("""
            SELECT * FROM trades
            ORDER BY timestamp DESC
            LIMIT ?
        """, (limit,))
        return [dict(row) for row in cursor.fetchall()]

    # ==================== Decision History ====================

    def record_decision(
        self,
        cycle_number: int,
        coin: str,
        signal: str,
        confidence: float,
        reasoning: str,
        price: float,
        rsi_7: Optional[float],
        rsi_14: Optional[float],
        macd: Optional[float],
        ema_20: Optional[float],
        ema_50: Optional[float],
        quantity: Optional[float] = None,
        leverage: Optional[int] = None,
        stop_loss: Optional[float] = None,
        take_profit: Optional[float] = None,
        was_executed: bool = False,
    ) -> int:
        """
        Record AI decision (ENTRY, CLOSE, or HOLD).

        Returns:
            Decision ID
        """
        cursor = self.conn.cursor()
        cursor.execute("""
            INSERT INTO decisions (
                timestamp, cycle_number, coin, signal, confidence, reasoning,
                price, rsi_7, rsi_14, macd, ema_20, ema_50,
                quantity, leverage, stop_loss, take_profit, was_executed
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            datetime.now().isoformat(),
            cycle_number,
            coin,
            signal,
            confidence,
            reasoning,
            price,
            rsi_7,
            rsi_14,
            macd,
            ema_20,
            ema_50,
            quantity,
            leverage,
            stop_loss,
            take_profit,
            1 if was_executed else 0,
        ))
        self.conn.commit()
        return cursor.lastrowid

    def record_market_condition(
        self,
        cycle_number: int,
        coin: str,
        price: float,
        ema_20: Optional[float],
        ema_50: Optional[float],
        rsi_7: Optional[float],
        rsi_14: Optional[float],
        macd: Optional[float],
        atr_14: Optional[float],
        funding_rate: Optional[float],
        open_interest: Optional[float],
        volume_24h: Optional[float],
    ) -> int:
        """
        Record market conditions for analysis and backtesting.

        Returns:
            Market condition ID
        """
        cursor = self.conn.cursor()
        cursor.execute("""
            INSERT INTO market_conditions (
                timestamp, cycle_number, coin, price,
                ema_20, ema_50, rsi_7, rsi_14, macd, atr_14,
                funding_rate, open_interest, volume_24h
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            datetime.now().isoformat(),
            cycle_number,
            coin,
            price,
            ema_20,
            ema_50,
            rsi_7,
            rsi_14,
            macd,
            atr_14,
            funding_rate,
            open_interest,
            volume_24h,
        ))
        self.conn.commit()
        return cursor.lastrowid

    def update_decision_outcome(
        self,
        decision_id: int,
        outcome_pnl: float,
        outcome_status: str,
    ):
        """Update decision with actual outcome."""
        cursor = self.conn.cursor()
        cursor.execute("""
            UPDATE decisions SET
                outcome_pnl = ?,
                outcome_status = ?
            WHERE id = ?
        """, (outcome_pnl, outcome_status, decision_id))
        self.conn.commit()

    def get_recent_decisions(
        self,
        coin: Optional[str] = None,
        limit: int = 10,
    ) -> List[Dict[str, Any]]:
        """Get recent AI decisions with outcomes."""
        cursor = self.conn.cursor()
        if coin:
            cursor.execute("""
                SELECT * FROM decisions
                WHERE coin = ?
                ORDER BY cycle_number DESC
                LIMIT ?
            """, (coin, limit))
        else:
            cursor.execute("""
                SELECT * FROM decisions
                ORDER BY cycle_number DESC
                LIMIT ?
            """, (limit,))
        return [dict(row) for row in cursor.fetchall()]

    def get_decision_stats(self, coin: Optional[str] = None) -> Dict[str, Any]:
        """Get statistics about AI decision accuracy."""
        cursor = self.conn.cursor()

        where_clause = "WHERE coin = ?" if coin else ""
        params = (coin,) if coin else ()

        # Total decisions
        cursor.execute(f"SELECT COUNT(*) as total FROM decisions {where_clause}", params)
        total = cursor.fetchone()['total']

        # Executed decisions
        cursor.execute(f"""
            SELECT COUNT(*) as executed FROM decisions
            {where_clause} {'AND' if coin else 'WHERE'} was_executed = 1
        """, params)
        executed = cursor.fetchone()['executed']

        # Profitable decisions
        cursor.execute(f"""
            SELECT COUNT(*) as profitable FROM decisions
            {where_clause} {'AND' if coin else 'WHERE'} outcome_pnl > 0
        """, params)
        profitable = cursor.fetchone()['profitable']

        # Average PnL
        cursor.execute(f"""
            SELECT AVG(outcome_pnl) as avg_pnl FROM decisions
            {where_clause} {'AND' if coin else 'WHERE'} outcome_pnl IS NOT NULL
        """, params)
        avg_pnl = cursor.fetchone()['avg_pnl'] or 0.0

        return {
            "total_decisions": total,
            "executed_decisions": executed,
            "profitable_decisions": profitable,
            "win_rate": profitable / executed if executed > 0 else 0.0,
            "avg_pnl": avg_pnl,
        }

    # ==================== Session Management ====================

    def init_session(self, initial_balance: float):
        """Initialize or reset session state."""
        cursor = self.conn.cursor()
        now = datetime.now().isoformat()

        # Delete existing session
        cursor.execute("DELETE FROM session_state")

        # Create new session
        cursor.execute("""
            INSERT INTO session_state (
                id, start_time, last_cycle_time, cycle_count,
                initial_balance, current_balance
            ) VALUES (1, ?, ?, 0, ?, ?)
        """, (now, now, initial_balance, initial_balance))
        self.conn.commit()

    def update_session(
        self,
        cycle_count: int,
        current_balance: float,
        sharpe_ratio: float,
        win_rate: float,
        total_trades: int,
        winning_trades: int,
    ):
        """Update session state."""
        cursor = self.conn.cursor()

        # Calculate return %
        cursor.execute("SELECT initial_balance FROM session_state WHERE id = 1")
        row = cursor.fetchone()
        initial_balance = row['initial_balance'] if row else current_balance
        total_return_pct = ((current_balance - initial_balance) / initial_balance * 100) if initial_balance > 0 else 0.0

        cursor.execute("""
            UPDATE session_state SET
                last_cycle_time = ?,
                cycle_count = ?,
                current_balance = ?,
                total_return_pct = ?,
                sharpe_ratio = ?,
                win_rate = ?,
                total_trades = ?,
                winning_trades = ?,
                updated_at = ?
            WHERE id = 1
        """, (
            datetime.now().isoformat(),
            cycle_count,
            current_balance,
            total_return_pct,
            sharpe_ratio,
            win_rate,
            total_trades,
            winning_trades,
            datetime.now().isoformat(),
        ))
        self.conn.commit()

    def get_session_state(self) -> Optional[Dict[str, Any]]:
        """Get current session state."""
        cursor = self.conn.cursor()
        cursor.execute("SELECT * FROM session_state WHERE id = 1")
        row = cursor.fetchone()
        return dict(row) if row else None

    # ==================== AI Memory Context ====================

    def get_ai_memory_context(self, coin: str, lookback: int = 5) -> str:
        """
        Get formatted memory context for AI prompt.

        This provides the AI with:
        - Recent decisions for this coin
        - Outcomes of those decisions
        - What worked and what didn't

        Args:
            coin: Coin symbol
            lookback: Number of recent decisions to include

        Returns:
            Formatted string for AI prompt
        """
        decisions = self.get_recent_decisions(coin=coin, limit=lookback)

        if not decisions:
            return f"No previous decisions for {coin}."

        lines = [f"\n**YOUR RECENT {coin} DECISIONS:**"]

        for dec in decisions:
            cycle = dec['cycle_number']
            signal = dec['signal']
            confidence = dec['confidence']
            price = dec['price']

            # For CLOSE signals, try to get actual exit price from trades
            if signal == 'CLOSE' and price == 0.0 and dec['was_executed']:
                # Get most recent closed trade for this coin
                cursor = self.conn.cursor()
                cursor.execute("""
                    SELECT exit_price FROM trades
                    WHERE coin = ? AND is_closed = 1
                    ORDER BY created_at DESC LIMIT 1
                """, (coin,))
                result = cursor.fetchone()
                if result and result['exit_price']:
                    price = result['exit_price']

            # Basic decision info
            line = f"Cycle #{cycle}: {signal} (confidence {confidence:.0%}) at ${price:.2f}"

            # Add outcome if available
            if dec['outcome_pnl'] is not None:
                pnl = dec['outcome_pnl']
                status = dec['outcome_status']
                outcome_emoji = "✅" if pnl > 0 else "❌"
                line += f" → {outcome_emoji} {status}: ${pnl:+.2f}"
            elif dec['was_executed']:
                line += " → Executed"
            else:
                line += " → Not executed"

            lines.append(f"  {line}")

            # Add brief reasoning snippet (first 100 chars)
            if dec['reasoning']:
                reasoning_snippet = dec['reasoning'][:100]
                lines.append(f"    Reason: {reasoning_snippet}...")

        return "\n".join(lines)

    # ==================== Conversation History (Multi-round DeepSeek API) ====================

    def add_conversation_message(
        self,
        coin: str,
        cycle_number: int,
        role: str,
        content: str,
    ):
        """
        Add message to conversation history.

        Args:
            coin: Coin symbol
            cycle_number: Trading cycle number
            role: 'user' or 'assistant'
            content: Message content (WITHOUT reasoning_content for assistant)
        """
        cursor = self.conn.cursor()
        cursor.execute("""
            INSERT INTO conversation_history (coin, cycle_number, role, content, timestamp)
            VALUES (?, ?, ?, ?, ?)
        """, (coin, cycle_number, role, content, datetime.now().isoformat()))
        self.conn.commit()

    def get_conversation_history(
        self,
        coin: str,
        max_rounds: int = 5,
    ) -> List[Dict[str, str]]:
        """
        Get conversation history for DeepSeek multi-round API.

        Returns messages in format:
        [
            {"role": "user", "content": "..."},
            {"role": "assistant", "content": "..."},  # NO reasoning_content!
            ...
        ]

        Args:
            coin: Coin symbol
            max_rounds: Maximum number of rounds to include (default: 5)

        Returns:
            List of messages for DeepSeek API
        """
        cursor = self.conn.cursor()

        # Get last N*2 messages (user + assistant per round)
        cursor.execute("""
            SELECT role, content FROM conversation_history
            WHERE coin = ?
            ORDER BY cycle_number DESC, id DESC
            LIMIT ?
        """, (coin, max_rounds * 2))

        rows = cursor.fetchall()

        # Reverse to get chronological order
        messages = [{"role": row["role"], "content": row["content"]} for row in reversed(rows)]

        return messages

    def clear_conversation_history(self, coin: Optional[str] = None):
        """
        Clear conversation history.

        Args:
            coin: If specified, clear only for this coin. Otherwise clear all.
        """
        cursor = self.conn.cursor()
        if coin:
            cursor.execute("DELETE FROM conversation_history WHERE coin = ?", (coin,))
        else:
            cursor.execute("DELETE FROM conversation_history")
        self.conn.commit()

    def close(self):
        """Close database connection."""
        self.conn.close()
        logger.info("Database connection closed")


# Global database instance
_database: Optional[TradeDatabase] = None


def get_trade_database() -> TradeDatabase:
    """Get or create database instance (singleton)."""
    global _database
    if _database is None:
        _database = TradeDatabase()
    return _database


def close_trade_database():
    """Close database connection."""
    global _database
    if _database is not None:
        _database.close()
        _database = None
