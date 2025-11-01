"""
Position monitoring service for tracking health and updating stop losses.

This service:
- Monitors all open positions in real-time
- Tracks position health metrics (PnL, exposure, liquidation risk)
- Automatically updates trailing stop losses
- Alerts when positions are at risk
"""

import asyncio
from typing import Dict, List, Optional
from datetime import datetime
from loguru import logger

from src.integrations.hyperliquid import get_hyperliquid_client
from src.execution.order_executor import get_order_executor
from src.config.settings import settings


class PositionMonitor:
    """
    Real-time position monitoring and management service.

    Features:
    - Health monitoring (PnL, risk metrics)
    - Automatic trailing stop loss updates
    - Risk alerts and position warnings
    - Performance tracking per position
    """

    def __init__(
        self,
        update_interval: float = 60.0,  # Check every 60 seconds
        trailing_stop_enabled: bool = True,
        trailing_stop_pct: float = 2.0,  # 2% trailing stop
        update_stop_threshold: float = 1.0,  # Update if moved 1%
    ):
        """
        Initialize position monitor.

        Args:
            update_interval: Seconds between position checks
            trailing_stop_enabled: Enable automatic trailing stops
            trailing_stop_pct: Trailing stop percentage from current price
            update_stop_threshold: Min price movement to update stop (%)
        """
        self.client = get_hyperliquid_client()
        self.executor = get_order_executor()
        
        self.update_interval = update_interval
        self.trailing_stop_enabled = trailing_stop_enabled
        self.trailing_stop_pct = trailing_stop_pct
        self.update_stop_threshold = update_stop_threshold
        
        self.running = False
        self.last_stop_prices: Dict[str, float] = {}  # Track last stop loss prices
        
        logger.info(f"Position monitor initialized (interval={update_interval}s)")

    async def start_monitoring(self):
        """Start monitoring loop (runs indefinitely)."""
        self.running = True
        logger.info("Starting position monitoring...")
        
        try:
            while self.running:
                await self._monitoring_cycle()
                await asyncio.sleep(self.update_interval)
        
        except asyncio.CancelledError:
            logger.info("Position monitoring cancelled")
            raise
        except Exception as e:
            logger.error(f"Error in monitoring loop: {e}")
            raise

    async def stop_monitoring(self):
        """Stop monitoring loop."""
        logger.info("Stopping position monitoring...")
        self.running = False

    async def _monitoring_cycle(self):
        """Execute one monitoring cycle."""
        try:
            logger.debug("Running position monitoring cycle...")
            
            # Get all open positions
            user_state = await self.client.get_user_state()
            positions = user_state.get("assetPositions", [])
            
            if not positions:
                logger.debug("No open positions to monitor")
                return
            
            logger.info(f"Monitoring {len(positions)} open positions")
            
            # Check each position
            for asset_pos in positions:
                position = asset_pos["position"]
                coin = position["coin"]
                
                # Get position health
                health = await self.executor.get_position_health(coin)
                
                # Log health status
                self._log_position_health(health)
                
                # Check for risk alerts
                await self._check_risk_alerts(health)
                
                # Update trailing stop if enabled
                if self.trailing_stop_enabled:
                    await self._update_trailing_stop_if_needed(coin, health)
        
        except Exception as e:
            logger.error(f"Error in monitoring cycle: {e}")

    def _log_position_health(self, health: dict):
        """
        Log position health metrics.

        Args:
            health: Health metrics from executor
        """
        if not health.get("has_position"):
            return
        
        coin = health["coin"]
        health_status = health["health"]
        pnl = health["unrealized_pnl"]
        pnl_pct = health["pnl_pct"]
        
        # Color code based on health
        if health_status == "critical":
            log_level = "error"
        elif health_status == "warning":
            log_level = "warning"
        elif health_status in ["excellent", "good"]:
            log_level = "success"
        else:
            log_level = "info"
        
        msg = (
            f"[{coin}] Health: {health_status.upper()} | "
            f"PnL: ${pnl:.2f} ({pnl_pct:+.2f}%) | "
            f"Entry: ${health['entry_price']:.2f} | "
            f"Current: ${health['current_price']:.2f} | "
            f"Leverage: {health['leverage']:.0f}x"
        )
        
        getattr(logger, log_level)(msg)

    async def _check_risk_alerts(self, health: dict):
        """
        Check for risk alerts and log warnings.

        Args:
            health: Health metrics from executor
        """
        if not health.get("has_position"):
            return
        
        coin = health["coin"]
        health_status = health["health"]
        pnl_pct = health["pnl_pct"]
        leverage = health["leverage"]
        
        # Critical risk - position losing > 10%
        if health_status == "critical":
            logger.error(
                f"🚨 CRITICAL RISK for {coin}: "
                f"Position down {abs(pnl_pct):.2f}% with {leverage:.0f}x leverage! "
                f"Consider closing or adjusting stop loss."
            )
        
        # Warning risk - position losing > 5%
        elif health_status == "warning":
            logger.warning(
                f"⚠️  WARNING for {coin}: "
                f"Position down {abs(pnl_pct):.2f}%. Monitor closely."
            )

    async def _update_trailing_stop_if_needed(self, coin: str, health: dict):
        """
        Update trailing stop loss if price has moved favorably.

        Args:
            coin: Coin symbol
            health: Health metrics from executor
        """
        try:
            if not health.get("has_position"):
                return
            
            current_price = health["current_price"]
            size = health["size"]
            pnl_pct = health["pnl_pct"]
            
            # Only update trailing stop if position is profitable
            if pnl_pct <= 0:
                logger.debug(f"[{coin}] Position not profitable, skip trailing stop update")
                return
            
            # Calculate new stop loss price
            if size > 0:  # Long position
                new_stop_price = current_price * (1 - self.trailing_stop_pct / 100)
            else:  # Short position
                new_stop_price = current_price * (1 + self.trailing_stop_pct / 100)
            
            # Check if we should update (price moved enough)
            last_stop = self.last_stop_prices.get(coin)
            
            if last_stop:
                # Calculate price movement since last update
                if size > 0:  # Long
                    price_move_pct = ((new_stop_price - last_stop) / last_stop * 100)
                else:  # Short
                    price_move_pct = ((last_stop - new_stop_price) / last_stop * 100)
                
                if price_move_pct < self.update_stop_threshold:
                    logger.debug(
                        f"[{coin}] Price moved {price_move_pct:.2f}%, "
                        f"below threshold {self.update_stop_threshold}%. Skip update."
                    )
                    return
            
            # Update trailing stop
            logger.info(
                f"[{coin}] Updating trailing stop: ${new_stop_price:.2f} "
                f"(current: ${current_price:.2f}, PnL: {pnl_pct:+.2f}%)"
            )
            
            result = await self.executor.update_trailing_stop(
                coin=coin,
                trailing_pct=self.trailing_stop_pct,
            )
            
            if result.get("status") == "success":
                self.last_stop_prices[coin] = new_stop_price
                logger.success(f"[{coin}] Trailing stop updated successfully")
            else:
                logger.error(f"[{coin}] Failed to update trailing stop: {result}")
        
        except Exception as e:
            logger.error(f"Error updating trailing stop for {coin}: {e}")

    async def get_all_positions_summary(self) -> dict:
        """
        Get summary of all open positions.

        Returns:
            Summary dict with position details
        """
        try:
            user_state = await self.client.get_user_state()
            positions = user_state.get("assetPositions", [])
            
            if not positions:
                return {
                    "total_positions": 0,
                    "total_exposure": 0.0,
                    "total_unrealized_pnl": 0.0,
                    "total_pnl_pct": 0.0,
                    "account_value": float(user_state.get("marginSummary", {}).get("accountValue", 0)),
                    "positions": [],
                }
            
            # Collect position details
            position_details = []
            total_unrealized_pnl = 0.0
            total_exposure = 0.0
            
            for asset_pos in positions:
                pos = asset_pos["position"]
                coin = pos["coin"]
                
                # Get health metrics
                health = await self.executor.get_position_health(coin)
                
                position_details.append(health)
                
                if health.get("has_position"):
                    total_unrealized_pnl += health["unrealized_pnl"]
                    total_exposure += abs(health["size"]) * health["current_price"]
            
            account_value = float(user_state.get("marginSummary", {}).get("accountValue", 0))
            
            return {
                "total_positions": len(positions),
                "total_exposure": total_exposure,
                "total_unrealized_pnl": total_unrealized_pnl,
                "total_pnl_pct": (total_unrealized_pnl / account_value * 100) if account_value > 0 else 0,
                "account_value": account_value,
                "positions": position_details,
                "timestamp": datetime.now().isoformat(),
            }
        
        except Exception as e:
            logger.error(f"Error getting positions summary: {e}")
            return {
                "total_positions": 0,
                "total_exposure": 0.0,
                "total_unrealized_pnl": 0.0,
                    "total_pnl_pct": 0.0,
                "account_value": 0.0,
                "positions": [],
                "error": str(e),
            }


# Singleton instance
_monitor: Optional[PositionMonitor] = None


def get_position_monitor() -> PositionMonitor:
    """Get or create position monitor instance."""
    global _monitor
    if _monitor is None:
        _monitor = PositionMonitor()
    return _monitor


async def start_position_monitoring():
    """Start position monitoring in background."""
    monitor = get_position_monitor()
    await monitor.start_monitoring()
