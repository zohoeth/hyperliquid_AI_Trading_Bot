#!/usr/bin/env python3
"""
Multi-Agent AI Trading System - Main Entry Point

Запускает полную торговую систему на HyperLiquid DEX с:
- Multi-agent decision making (CrewAI + DeepSeek)
- Real-time position monitoring
- Automatic stop loss/take profit management
- Trailing stops
- Risk management
"""

import asyncio
import signal
import sys
from typing import Optional
from loguru import logger

from src.orchestrator.trading_orchestrator import get_trading_orchestrator
from src.execution.position_monitor import get_position_monitor
from src.config.settings import settings


class TradingSystem:
    """Main trading system controller."""

    def __init__(self):
        """Initialize trading system."""
        self.orchestrator = get_trading_orchestrator()
        self.monitor = get_position_monitor()
        self.running = False
        self.monitor_task: Optional[asyncio.Task] = None
        self.trading_task: Optional[asyncio.Task] = None
        self.telegram_task: Optional[asyncio.Task] = None

    async def start(self, interval_minutes: int = 15):
        """
        Start the trading system.

        Args:
            interval_minutes: Minutes between trading cycles (default: 15)
        """
        self.running = True
        logger.info("=" * 80)
        logger.info("🚀 MULTI-AGENT AI TRADING SYSTEM STARTING...")
        logger.info("=" * 80)

        logger.info(f"Configuration:")
        logger.info(f"  • Network: {settings.hyperliquid_network}")
        logger.info(f"  • Trading Coins: {', '.join(settings.get_trading_coins)}")
        logger.info(f"  • Max Leverage: {settings.max_leverage}x")
        logger.info(f"  • Trading Interval: {interval_minutes} minutes")
        logger.info(f"  • Position Monitoring: Every 60 seconds")
        logger.info(f"  • DeepSeek Model: {settings.deepseek_model}")
        logger.info(f"  • DeepSeek Reasoner: {settings.deepseek_reasoner_model}")

        # Check if Telegram is configured
        telegram_enabled = self.orchestrator.telegram.enabled
        if telegram_enabled:
            logger.info(f"  • Telegram: Enabled (chat_id: {self.orchestrator.telegram.chat_id})")
        else:
            logger.info(f"  • Telegram: Disabled (configure TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID in .env)")
        logger.info("")

        # Start Telegram command handler if enabled
        if telegram_enabled:
            logger.info("Starting Telegram command handler...")
            await self.orchestrator.telegram.notify_bot_started()
            self.telegram_task = asyncio.create_task(
                self.orchestrator.telegram.start_command_handler()
            )

        # Start position monitoring in background
        logger.info("Starting position monitoring service...")
        self.monitor_task = asyncio.create_task(self.monitor.start_monitoring())

        # Start trading loop
        logger.info("Starting trading cycle loop...")
        self.trading_task = asyncio.create_task(
            self._trading_loop(interval_minutes)
        )

        # Gather all tasks
        tasks = [self.monitor_task, self.trading_task]
        if self.telegram_task:
            tasks.append(self.telegram_task)

        # Wait for all tasks
        try:
            await asyncio.gather(*tasks)
        except asyncio.CancelledError:
            logger.info("Trading system cancelled")

    async def _trading_loop(self, interval_minutes: int):
        """
        Main trading loop - runs trading cycles at specified intervals.

        Args:
            interval_minutes: Minutes between cycles
        """
        cycle_number = 0

        while self.running:
            try:
                cycle_number += 1
                logger.info("")
                logger.info("=" * 80)
                logger.info(f"TRADING CYCLE #{cycle_number}")
                logger.info("=" * 80)

                # Run one trading cycle
                result = await self.orchestrator.run_trading_cycle()

                logger.success(f"Trading cycle #{cycle_number} completed successfully")

                # Wait before next cycle
                logger.info(f"Waiting {interval_minutes} minutes until next cycle...")
                await asyncio.sleep(interval_minutes * 60)

            except KeyboardInterrupt:
                logger.info("Keyboard interrupt received")
                break
            except Exception as e:
                logger.error(f"Error in trading cycle: {e}")
                logger.exception(e)
                # Wait a bit before retrying
                await asyncio.sleep(60)

    async def stop(self):
        """Stop the trading system gracefully."""
        logger.info("")
        logger.info("=" * 80)
        logger.info("🛑 STOPPING TRADING SYSTEM...")
        logger.info("=" * 80)

        self.running = False

        # Send Telegram notification if enabled
        if self.orchestrator.telegram.enabled:
            await self.orchestrator.telegram.notify_bot_stopped()

        # Stop Telegram command handler
        if self.telegram_task:
            logger.info("Stopping Telegram command handler...")
            await self.orchestrator.telegram.stop_command_handler()
            self.telegram_task.cancel()

        # Stop position monitoring
        if self.monitor_task:
            logger.info("Stopping position monitoring...")
            await self.monitor.stop_monitoring()
            self.monitor_task.cancel()

        # Stop trading loop
        if self.trading_task:
            logger.info("Stopping trading loop...")
            self.trading_task.cancel()

        logger.success("Trading system stopped successfully")


# Global system instance
_system: Optional[TradingSystem] = None


def signal_handler(sig, frame):
    """Handle Ctrl+C gracefully."""
    global _system
    logger.info("\n\nReceived interrupt signal...")
    if _system:
        asyncio.create_task(_system.stop())
    sys.exit(0)


async def main():
    """Main entry point."""
    global _system

    # Register signal handler
    signal.signal(signal.SIGINT, signal_handler)

    # Print banner
    print("\n")
    print("╔════════════════════════════════════════════════════════════════════╗")
    print("║                                                                    ║")
    print("║        🤖 MULTI-AGENT AI TRADING SYSTEM FOR HYPERLIQUID 🤖        ║")
    print("║                                                                    ║")
    print("║              Powered by CrewAI + DeepSeek Reasoner                ║")
    print("║                                                                    ║")
    print("╚════════════════════════════════════════════════════════════════════╝")
    print("\n")

    # Ask for interval
    print("Выберите интервал торговых циклов:")
    print("  1. Быстрый режим (5 минут)")
    print("  2. Стандартный режим (15 минут)")
    print("  3. Медленный режим (30 минут)")
    print("  4. Очень медленный режим (60 минут)")
    print("")

    choice = input("Ваш выбор (1-4) [default: 2]: ").strip() or "2"

    intervals = {
        "1": 5,
        "2": 15,
        "3": 30,
        "4": 60,
    }

    interval = intervals.get(choice, 15)

    # Create and start system
    _system = TradingSystem()

    try:
        await _system.start(interval_minutes=interval)
    except KeyboardInterrupt:
        logger.info("Keyboard interrupt in main")
    except Exception as e:
        logger.error(f"Fatal error: {e}")
        logger.exception(e)
    finally:
        if _system:
            await _system.stop()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("Exiting...")
