"""
Telegram notifier for trading bot.

Sends notifications about trades, errors, and responds to commands.
"""

import asyncio
import os
from typing import Any, Optional

from loguru import logger
from telegram import Bot, Update
from telegram.constants import ParseMode
from telegram.ext import Application, CommandHandler, ContextTypes

from .formatter import (
    format_bot_started,
    format_bot_stopped,
    format_error,
    format_status,
    format_trade_closed,
    format_trade_opened,
)


class TelegramNotifier:
    """
    Manages Telegram notifications and bot commands.

    Provides methods to send notifications about trades and errors,
    and handles user commands like /status.
    """

    def __init__(
        self,
        bot_token: Optional[str] = None,
        chat_id: Optional[str] = None,
        enable_commands: bool = True,
    ):
        """
        Initialize Telegram notifier.

        Args:
            bot_token: Telegram bot token (from @BotFather)
            chat_id: Chat ID where to send notifications
            enable_commands: Whether to enable command handling
        """
        self.bot_token = bot_token or os.getenv("TELEGRAM_BOT_TOKEN")
        self.chat_id = chat_id or os.getenv("TELEGRAM_CHAT_ID")

        if not self.bot_token or not self.chat_id:
            logger.warning(
                "Telegram credentials not configured. Notifications disabled."
            )
            self.enabled = False
            self.bot = None
            self.application = None
        else:
            self.enabled = True
            self.bot = Bot(token=self.bot_token)
            self.application = None
            self.enable_commands = enable_commands
            self._command_task = None

            # Store reference to orchestrator for status commands
            self.orchestrator = None

            logger.info(f"Telegram notifier initialized. Chat ID: {self.chat_id}")

    def set_orchestrator(self, orchestrator):
        """Set reference to trading orchestrator for status queries."""
        self.orchestrator = orchestrator

    async def send_message(self, text: str, parse_mode: str = ParseMode.HTML) -> bool:
        """
        Send a message to the configured chat.

        Args:
            text: Message text
            parse_mode: Parse mode (HTML or Markdown)

        Returns:
            True if sent successfully, False otherwise
        """
        if not self.enabled:
            logger.debug("Telegram notifications disabled, skipping message")
            return False

        try:
            await self.bot.send_message(
                chat_id=self.chat_id, text=text, parse_mode=parse_mode
            )
            logger.debug(f"Sent Telegram message: {text[:100]}...")
            return True
        except Exception as e:
            logger.error(f"Failed to send Telegram message: {e}")
            return False

    async def notify_trade_opened(self, trade_info: dict[str, Any]) -> bool:
        """
        Send notification about newly opened position.

        Args:
            trade_info: Trade details dictionary

        Returns:
            True if sent successfully
        """
        message = format_trade_opened(trade_info)
        return await self.send_message(message)

    async def notify_trade_closed(self, trade_info: dict[str, Any]) -> bool:
        """
        Send notification about closed position.

        Args:
            trade_info: Trade details dictionary

        Returns:
            True if sent successfully
        """
        message = format_trade_closed(trade_info)
        return await self.send_message(message)

    async def notify_status(
        self, account_data: dict[str, Any], positions: list[dict[str, Any]]
    ) -> bool:
        """
        Send status notification with account and positions.

        Args:
            account_data: Account metrics
            positions: List of open positions

        Returns:
            True if sent successfully
        """
        message = format_status(account_data, positions)
        return await self.send_message(message)

    async def notify_error(self, error_msg: str) -> bool:
        """
        Send error notification.

        Args:
            error_msg: Error description

        Returns:
            True if sent successfully
        """
        message = format_error(error_msg)
        return await self.send_message(message)

    async def notify_bot_started(self) -> bool:
        """Send notification that bot has started."""
        message = format_bot_started()
        return await self.send_message(message)

    async def notify_bot_stopped(self) -> bool:
        """Send notification that bot has stopped."""
        message = format_bot_stopped()
        return await self.send_message(message)

    # Command handlers
    async def _handle_status_command(
        self, update: Update, context: ContextTypes.DEFAULT_TYPE
    ):
        """Handle /status command."""
        logger.info(f"Received /status command from {update.effective_user.username}")

        if not self.orchestrator:
            await update.message.reply_text(
                "⚠️ Bot orchestrator not available", parse_mode=ParseMode.HTML
            )
            return

        try:
            # Get account data from orchestrator
            from src.integrations.hyperliquid import get_hyperliquid_client

            client = get_hyperliquid_client()

            # Get performance data
            perf_data = await client.get_portfolio_performance()

            # Get open positions from user_state
            user_state = await client.get_user_state()
            positions_data = user_state.get("assetPositions", [])

            # Format positions for status message
            positions = []
            for pos_data in positions_data:
                pos = pos_data.get("position", {})
                coin = pos.get("coin", "")
                szi = float(pos.get("szi", 0))

                if abs(szi) > 0:  # Only include non-zero positions
                    side = "LONG" if szi > 0 else "SHORT"
                    positions.append(
                        {
                            "coin": coin,
                            "side": side,
                            "size": abs(szi),
                            "entry_price": float(pos.get("entryPx", 0)),
                            "unrealized_pnl": float(pos.get("unrealizedPnl", 0)),
                        }
                    )

            # Send status
            message = format_status(perf_data, positions)
            await update.message.reply_text(message, parse_mode=ParseMode.HTML)

        except Exception as e:
            logger.error(f"Error handling /status command: {e}")
            await update.message.reply_text(
                f"⚠️ Error getting status: {str(e)}", parse_mode=ParseMode.HTML
            )

    async def _handle_positions_command(
        self, update: Update, context: ContextTypes.DEFAULT_TYPE
    ):
        """Handle /positions command - show only open positions."""
        logger.info(
            f"Received /positions command from {update.effective_user.username}"
        )

        try:
            from src.integrations.hyperliquid import get_hyperliquid_client

            client = get_hyperliquid_client()

            # Get open positions from user_state
            user_state = await client.get_user_state()
            positions_data = user_state.get("assetPositions", [])

            # Filter to only open positions
            open_positions = []
            for pos_data in positions_data:
                pos = pos_data.get("position", {})
                szi = float(pos.get("szi", 0))
                if abs(szi) > 0:
                    open_positions.append(pos)

            if not open_positions:
                await update.message.reply_text(
                    "📊 <b>Open Positions</b>\n\nNo open positions",
                    parse_mode=ParseMode.HTML,
                )
                return

            message = "📊 <b>Open Positions</b>\n\n"
            for pos in open_positions:
                coin = pos.get("coin", "")
                szi = float(pos.get("szi", 0))
                side = "LONG" if szi > 0 else "SHORT"
                size = abs(szi)
                entry_price = float(pos.get("entryPx", 0))
                unrealized_pnl = float(pos.get("unrealizedPnl", 0))

                pnl_emoji = "🟢" if unrealized_pnl >= 0 else "🔴"
                upnl_sign = "+" if unrealized_pnl >= 0 else ""

                message += f"{pnl_emoji} <b>{coin}-PERP</b>\n"
                message += f"Side: {side}\n"
                message += f"Size: {size}\n"
                message += f"Entry: ${entry_price:,.2f}\n"
                message += f"Unrealized PnL: {upnl_sign}${unrealized_pnl:.2f}\n\n"

            await update.message.reply_text(message, parse_mode=ParseMode.HTML)

        except Exception as e:
            logger.error(f"Error handling /positions command: {e}")
            await update.message.reply_text(
                f"⚠️ Error getting positions: {str(e)}", parse_mode=ParseMode.HTML
            )

    async def _handle_performance_command(
        self, update: Update, context: ContextTypes.DEFAULT_TYPE
    ):
        """Handle /performance command - show only performance metrics."""
        logger.info(
            f"Received /performance command from {update.effective_user.username}"
        )

        try:
            from src.integrations.hyperliquid import get_hyperliquid_client

            client = get_hyperliquid_client()
            perf_data = await client.get_portfolio_performance()

            current_balance = perf_data.get("current_balance", 0.0)
            initial_balance = perf_data.get("initial_balance", 0.0)
            total_pnl = perf_data.get("total_pnl", 0.0)
            total_return_pct = perf_data.get("total_return_pct", 0.0)
            total_trades = perf_data.get("total_trades", 0)
            winning_trades = perf_data.get("winning_trades", 0)
            win_rate = perf_data.get("win_rate", 0.0)

            pnl_sign = "+" if total_pnl >= 0 else ""
            return_sign = "+" if total_return_pct >= 0 else ""

            message = f"""📈 <b>Performance Metrics</b>

💰 <b>Account:</b>
Balance: ${current_balance:,.2f}
Total PnL: {pnl_sign}${total_pnl:,.2f} ({return_sign}{total_return_pct:.2f}%)
Initial: ${initial_balance:,.2f}

📊 <b>Statistics:</b>
Total Trades: {total_trades}
Winning Trades: {winning_trades}
Win Rate: {win_rate:.1%}"""

            await update.message.reply_text(message, parse_mode=ParseMode.HTML)

        except Exception as e:
            logger.error(f"Error handling /performance command: {e}")
            await update.message.reply_text(
                f"⚠️ Error getting performance: {str(e)}", parse_mode=ParseMode.HTML
            )

    async def _handle_help_command(
        self, update: Update, context: ContextTypes.DEFAULT_TYPE
    ):
        """Handle /help command."""
        message = """🤖 <b>Trading Bot Commands</b>

/status - Full status (account + positions)
/positions - Show open positions only
/performance - Show performance metrics only
/help - Show this help message

Bot will automatically notify you about:
🟢 New positions opened
🔴 Positions closed
⚠️ Errors and issues"""

        await update.message.reply_text(message, parse_mode=ParseMode.HTML)

    async def start_command_handler(self):
        """Start listening for commands in background."""
        if not self.enabled or not self.enable_commands:
            logger.info("Command handler disabled")
            return

        try:
            # Create application
            self.application = (
                Application.builder().token(self.bot_token).build()
            )

            # Add command handlers
            self.application.add_handler(
                CommandHandler("status", self._handle_status_command)
            )
            self.application.add_handler(
                CommandHandler("positions", self._handle_positions_command)
            )
            self.application.add_handler(
                CommandHandler("performance", self._handle_performance_command)
            )
            self.application.add_handler(
                CommandHandler("help", self._handle_help_command)
            )

            # Start polling in background
            logger.info("Starting Telegram command handler...")
            await self.application.initialize()
            await self.application.start()
            await self.application.updater.start_polling()

            logger.info("Telegram command handler started")

        except Exception as e:
            logger.error(f"Failed to start command handler: {e}")

    async def stop_command_handler(self):
        """Stop command handler."""
        if self.application:
            try:
                logger.info("Stopping Telegram command handler...")
                await self.application.updater.stop()
                await self.application.stop()
                await self.application.shutdown()
                logger.info("Telegram command handler stopped")
            except Exception as e:
                logger.error(f"Error stopping command handler: {e}")


# Global instance
_notifier: Optional[TelegramNotifier] = None


def get_telegram_notifier() -> TelegramNotifier:
    """Get or create global Telegram notifier instance."""
    global _notifier
    if _notifier is None:
        _notifier = TelegramNotifier()
    return _notifier
