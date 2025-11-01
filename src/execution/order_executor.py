"""
Real order execution on HyperLiquid with advanced order management.

This module handles:
- Market entry/exit order placement
- Stop loss and take profit trigger orders
- Order confirmation monitoring
- Retry logic for failed orders
- Position health monitoring
- Automatic trailing stop loss updates
"""

import asyncio
from typing import Optional, Dict
from loguru import logger

from src.integrations.hyperliquid import get_hyperliquid_client
from src.config.settings import settings


class OrderExecutor:
    """
    Advanced order executor for HyperLiquid with full order management.

    Features:
    - Market order execution (instant fills)
    - Stop loss and take profit trigger orders
    - Order confirmation monitoring with retries
    - Position health tracking
    - Trailing stop loss updates
    """

    def __init__(self):
        """Initialize order executor."""
        self.client = get_hyperliquid_client()
        self.max_retries = 3
        self.retry_delay = 2.0  # seconds

    async def execute_entry(
        self,
        coin: str,
        quantity: float,
        leverage: int,
        stop_loss: Optional[float] = None,
        take_profit: Optional[float] = None,
        with_confirmation: bool = True,
    ) -> dict:
        """
        Execute ENTRY order using MARKET order for instant fill.

        Args:
            coin: Coin symbol (e.g., 'BTC', 'ETH')
            quantity: Position size (positive for long, negative for short)
            leverage: Leverage to use (1-50x)
            stop_loss: Stop loss price (optional)
            take_profit: Take profit price (optional)
            with_confirmation: Wait for order confirmation (default: True)

        Returns:
            Execution result with status and details
        """
        try:
            # Determine if long or short
            is_buy = quantity > 0
            abs_quantity = abs(quantity)
            direction = "LONG" if is_buy else "SHORT"

            logger.info(
                f"Executing ENTRY for {coin}: direction={direction}, quantity={abs_quantity}, "
                f"leverage={leverage}x, SL={stop_loss}, TP={take_profit}"
            )

            # Ensure leverage is integer (AI might return float like 5.0)
            leverage = int(leverage)

            # Validate leverage: minimum 10x, maximum from API
            MIN_LEVERAGE = 10
            max_leverage = await self.client.get_max_leverage(coin)

            if leverage < MIN_LEVERAGE:
                logger.warning(
                    f"Leverage {leverage}x is below minimum {MIN_LEVERAGE}x. "
                    f"Adjusting to {MIN_LEVERAGE}x"
                )
                leverage = MIN_LEVERAGE
            elif leverage > max_leverage:
                logger.warning(
                    f"Leverage {leverage}x exceeds maximum {max_leverage}x for {coin}. "
                    f"Adjusting to {max_leverage}x"
                )
                leverage = max_leverage

            # Set leverage
            logger.info(f"Setting leverage to {leverage}x for {coin} (min={MIN_LEVERAGE}x, max={max_leverage}x)")
            leverage_result = await self.client.update_leverage(leverage, coin)
            logger.info(f"Leverage set result: {leverage_result}")

            # Place MARKET order with retry logic
            order_result = await self._place_market_order_with_retry(
                coin=coin,
                is_buy=is_buy,
                size=abs_quantity,
            )

            if order_result.get("status") != "ok":
                return {
                    "status": "error",
                    "message": f"Market order failed: {order_result}",
                    "coin": coin,
                    "order_result": order_result,
                }

            logger.info(f"Market entry order filled: {order_result}")

            # Get fill price and ACTUAL filled size from result
            fill_price = self._extract_fill_price(order_result)
            actual_filled_size = self._extract_filled_size(order_result)

            if actual_filled_size != abs_quantity:
                logger.warning(
                    f"⚠️  Partial fill! Requested: {abs_quantity}, Filled: {actual_filled_size} {coin}"
                )

            # Wait for confirmation if requested
            if with_confirmation:
                confirmed = await self._confirm_order_execution(coin, order_result)
                if not confirmed:
                    logger.warning(f"Could not confirm order execution for {coin}")

            # Validate and place stop loss if specified
            sl_order_id = None
            if stop_loss:
                # Validate stop loss logic
                if not self._validate_stop_loss(fill_price, stop_loss, is_buy):
                    logger.error(
                        f"❌ Invalid stop loss for {coin} {'LONG' if is_buy else 'SHORT'}: "
                        f"Entry=${fill_price}, SL=${stop_loss}. "
                        f"For LONG, SL must be < Entry. For SHORT, SL must be > Entry. "
                        f"SKIPPING STOP LOSS!"
                    )
                else:
                    # Use the actual filled quantity with correct sign
                    actual_quantity = actual_filled_size if is_buy else -actual_filled_size
                    sl_result = await self._place_stop_loss(coin, actual_quantity, stop_loss)
                    logger.info(f"Stop loss placed: {sl_result}")
                    # Extract order ID
                    sl_order_id = self._extract_order_id(sl_result)

            # Validate and place take profit if specified
            tp_order_id = None
            if take_profit:
                # Validate take profit logic
                if not self._validate_take_profit(fill_price, take_profit, is_buy):
                    logger.error(
                        f"❌ Invalid take profit for {coin} {'LONG' if is_buy else 'SHORT'}: "
                        f"Entry=${fill_price}, TP=${take_profit}. "
                        f"For LONG, TP must be > Entry. For SHORT, TP must be < Entry. "
                        f"SKIPPING TAKE PROFIT!"
                    )
                else:
                    # Use the actual filled quantity with correct sign
                    actual_quantity = actual_filled_size if is_buy else -actual_filled_size
                    tp_result = await self._place_take_profit(coin, actual_quantity, take_profit)
                    logger.info(f"Take profit placed: {tp_result}")
                    # Extract order ID
                    tp_order_id = self._extract_order_id(tp_result)

            return {
                "status": "success",
                "message": f"Opened {actual_filled_size} {coin} at ${fill_price}" +
                          (f" (requested {quantity})" if actual_filled_size != abs_quantity else ""),
                "coin": coin,
                "quantity": actual_filled_size,  # Return actual filled size
                "requested_quantity": quantity,  # Keep original request for reference
                "price": fill_price,
                "leverage": leverage,
                "stop_loss": stop_loss,
                "take_profit": take_profit,
                "sl_order_id": sl_order_id,  # For tracking
                "tp_order_id": tp_order_id,  # For tracking
                "order_result": order_result,
            }

        except Exception as e:
            logger.error(f"Error executing ENTRY for {coin}: {e}")
            return {
                "status": "error",
                "message": f"Exception: {str(e)}",
                "coin": coin,
            }

    async def execute_close(
        self,
        coin: str,
        quantity: Optional[float] = None,
        with_confirmation: bool = True,
    ) -> dict:
        """
        Execute CLOSE order using MARKET order for instant fill.

        Args:
            coin: Coin symbol
            quantity: Amount to close (if None, closes full position)
            with_confirmation: Wait for order confirmation (default: True)

        Returns:
            Execution result
        """
        try:
            logger.info(f"Executing CLOSE for {coin}: quantity={quantity}")

            # Cancel any existing stop loss / take profit orders first
            await self.cancel_all_orders(coin)

            # Get current position
            position = await self.client.get_position(coin)

            if not position:
                return {
                    "status": "error",
                    "message": f"No open position for {coin}",
                    "coin": coin,
                }

            # Get position details
            position_size = float(position["szi"])
            if position_size == 0:
                return {
                    "status": "error",
                    "message": f"Position size is 0 for {coin}",
                    "coin": coin,
                }

            # Determine close quantity
            if quantity is None:
                close_quantity = abs(position_size)
            else:
                close_quantity = min(abs(quantity), abs(position_size))

            # Use market_close method for closing positions
            logger.info(f"Closing {close_quantity} {coin} with market order")

            order_result = await self._close_position_with_retry(
                coin=coin,
                size=close_quantity if quantity else None,  # None = close all
            )

            if order_result.get("status") != "ok":
                return {
                    "status": "error",
                    "message": f"Market close failed: {order_result}",
                    "coin": coin,
                    "order_result": order_result,
                }

            logger.info(f"Market close order filled: {order_result}")

            # Get fill price from result
            fill_price = self._extract_fill_price(order_result)

            # Wait for confirmation if requested
            if with_confirmation:
                confirmed = await self._confirm_order_execution(coin, order_result)
                if not confirmed:
                    logger.warning(f"Could not confirm close order for {coin}")

            # Get actual PnL, entry price, and side from fills
            pnl = None
            entry_price = None
            side = None

            try:
                # Get recent fills to find the close fill
                fills = await self.client.get_user_fills()

                # Find the most recent fill for this coin with closedPnl
                for fill in reversed(fills):  # Most recent first
                    if fill.get("coin") == coin:
                        closed_pnl_str = fill.get("closedPnl", "0")
                        if closed_pnl_str and float(closed_pnl_str) != 0:
                            # This is the close fill!
                            pnl = float(closed_pnl_str)

                            # Determine side from fill direction
                            # If closing a long, we sell (side="A")
                            # If closing a short, we buy (side="B")
                            fill_side = fill.get("side", "")
                            side = "SHORT" if fill_side == "B" else "LONG"

                            logger.info(f"Found close fill: PnL=${pnl:.2f}, side={side}")
                            break

                # Try to get entry price from position before it was closed
                # We saved it earlier in position variable
                entry_price = float(position.get("entryPx", 0))

            except Exception as e:
                logger.warning(f"Could not get PnL/side from fills: {e}")

            return {
                "status": "success",
                "message": f"Closed {close_quantity} {coin} at ${fill_price}",
                "coin": coin,
                "quantity": close_quantity,
                "price": fill_price,
                "entry_price": entry_price,  # ← ADDED
                "pnl": pnl,  # ← ADDED: Real PnL from exchange
                "side": side,  # ← ADDED: Position side
                "order_result": order_result,
            }

        except Exception as e:
            logger.error(f"Error executing CLOSE for {coin}: {e}")
            return {
                "status": "error",
                "message": f"Exception: {str(e)}",
                "coin": coin,
            }

    async def _place_stop_loss(
        self, coin: str, position_size: float, stop_price: float
    ) -> dict:
        """
        Place stop loss order using trigger order.

        Args:
            coin: Coin symbol
            position_size: Current position size (positive for long, negative for short)
            stop_price: Stop loss trigger price

        Returns:
            Order result
        """
        try:
            # Stop loss is reverse side of position
            is_buy = position_size < 0  # If short, buy to close; if long, sell to close

            # Use size=0 to close entire position (like UI)
            order_size = 0.0

            # Ensure stop_price is float and properly rounded
            stop_price = float(stop_price)

            # Round triggerPx: max 5 significant figures, max 6 decimals for perp
            # This is critical - HyperLiquid rejects improperly rounded prices
            stop_price_rounded = round(float(f"{stop_price:.5g}"), 6)

            logger.info(
                f"Placing stop loss for {coin}: "
                f"trigger=${stop_price_rounded}, side={'BUY' if is_buy else 'SELL'}, size=0 (close all)"
            )

            # Create trigger order type for stop loss
            # Use isMarket=True like in official example, with very aggressive limit_px
            order_type = {
                "trigger": {
                    "triggerPx": stop_price_rounded,  # Must be properly rounded float
                    "isMarket": True,  # Market order when triggered (like official example)
                    "tpsl": "sl",  # Stop loss type
                }
            }

            # For stop loss with isMarket=True: limit_px should be very aggressive
            # to allow execution with slippage
            if is_buy:
                # Buying to close short: set limit much higher
                limit_px = stop_price_rounded * 2.0
            else:
                # Selling to close long: set limit much lower (but > 0)
                limit_px = stop_price_rounded * 0.5

            # Round limit_px too
            limit_px = round(float(f"{limit_px:.5g}"), 6)

            # Place stop loss order with size=0 (close entire position)
            result = await self.client.place_order(
                coin=coin,
                is_buy=is_buy,
                size=order_size,
                price=limit_px,  # Limit price (worse than trigger for slippage protection)
                order_type=order_type,
                reduce_only=True,  # Only close position
            )

            logger.info(f"Stop loss order placed: {result}")
            return result

        except Exception as e:
            logger.error(f"Error placing stop loss for {coin}: {e}")
            raise

    async def _place_take_profit(
        self, coin: str, position_size: float, tp_price: float
    ) -> dict:
        """
        Place take profit order using trigger order.

        Args:
            coin: Coin symbol
            position_size: Current position size (positive for long, negative for short)
            tp_price: Take profit trigger price

        Returns:
            Order result
        """
        try:
            # Take profit is reverse side of position
            is_buy = position_size < 0  # If short, buy to close; if long, sell to close

            # Use size=0 to close entire position (like UI)
            order_size = 0.0

            # Ensure tp_price is float and properly rounded
            tp_price = float(tp_price)

            # Round triggerPx: max 5 significant figures, max 6 decimals for perp
            # This is critical - HyperLiquid rejects improperly rounded prices
            tp_price_rounded = round(float(f"{tp_price:.5g}"), 6)

            logger.info(
                f"Placing take profit for {coin}: "
                f"trigger=${tp_price_rounded}, side={'BUY' if is_buy else 'SELL'}, size=0 (close all)"
            )

            # Create trigger order type for take profit
            # Use isMarket=True like in official example, with very aggressive limit_px
            order_type = {
                "trigger": {
                    "triggerPx": tp_price_rounded,  # Must be properly rounded float
                    "isMarket": True,  # Market order when triggered (like official example)
                    "tpsl": "tp",  # Take profit type
                }
            }

            # For take profit with isMarket=True: limit_px should be very aggressive
            # to allow execution with slippage
            if is_buy:
                # Buying to close short: set limit much higher
                limit_px = tp_price_rounded * 2.0
            else:
                # Selling to close long: set limit much lower (but > 0)
                limit_px = tp_price_rounded * 0.5

            # Round limit_px too
            limit_px = round(float(f"{limit_px:.5g}"), 6)

            # Place take profit order with size=0 (close entire position)
            result = await self.client.place_order(
                coin=coin,
                is_buy=is_buy,
                size=order_size,
                price=limit_px,  # Limit price (better than trigger to ensure profit)
                order_type=order_type,
                reduce_only=True,  # Only close position
            )

            logger.info(f"Take profit order placed: {result}")
            return result

        except Exception as e:
            logger.error(f"Error placing take profit for {coin}: {e}")
            raise

    async def _place_market_order_with_retry(
        self,
        coin: str,
        is_buy: bool,
        size: float,
    ) -> dict:
        """
        Place market order with retry logic for failed attempts.

        Args:
            coin: Coin symbol
            is_buy: True for buy, False for sell
            size: Order size

        Returns:
            Order result
        """
        last_error = None

        for attempt in range(self.max_retries):
            try:
                logger.info(
                    f"Placing MARKET {'BUY' if is_buy else 'SELL'} for {coin}: "
                    f"size={size} (attempt {attempt + 1}/{self.max_retries})"
                )

                result = await self.client.place_market_order(
                    coin=coin,
                    is_buy=is_buy,
                    size=size,
                    slippage=settings.default_slippage / 100.0,
                )

                if result.get("status") == "ok":
                    logger.info(f"Market order filled successfully on attempt {attempt + 1}")
                    return result
                else:
                    last_error = result
                    logger.warning(
                        f"Market order attempt {attempt + 1} failed: {result}. "
                        f"Retrying in {self.retry_delay}s..."
                    )

            except Exception as e:
                last_error = {"status": "error", "message": str(e)}
                logger.error(
                    f"Exception on market order attempt {attempt + 1}: {e}. "
                    f"Retrying in {self.retry_delay}s..."
                )

            # Wait before retry (except on last attempt)
            if attempt < self.max_retries - 1:
                await asyncio.sleep(self.retry_delay)

        # All retries failed
        logger.error(f"All {self.max_retries} market order attempts failed for {coin}")
        return last_error or {"status": "error", "message": "All retries failed"}

    async def _close_position_with_retry(
        self,
        coin: str,
        size: Optional[float] = None,
    ) -> dict:
        """
        Close position with market order and retry logic.

        Args:
            coin: Coin symbol
            size: Size to close (None = close all)

        Returns:
            Order result
        """
        last_error = None

        for attempt in range(self.max_retries):
            try:
                logger.info(
                    f"Closing position for {coin}: "
                    f"size={size or 'ALL'} (attempt {attempt + 1}/{self.max_retries})"
                )

                result = await self.client.market_close(
                    coin=coin,
                    size=size,
                    slippage=settings.default_slippage / 100.0,
                )

                if result.get("status") == "ok":
                    logger.info(f"Position closed successfully on attempt {attempt + 1}")
                    return result
                else:
                    last_error = result
                    logger.warning(
                        f"Close attempt {attempt + 1} failed: {result}. "
                        f"Retrying in {self.retry_delay}s..."
                    )

            except Exception as e:
                last_error = {"status": "error", "message": str(e)}
                logger.error(
                    f"Exception on close attempt {attempt + 1}: {e}. "
                    f"Retrying in {self.retry_delay}s..."
                )

            # Wait before retry (except on last attempt)
            if attempt < self.max_retries - 1:
                await asyncio.sleep(self.retry_delay)

        # All retries failed
        logger.error(f"All {self.max_retries} close attempts failed for {coin}")
        return last_error or {"status": "error", "message": "All retries failed"}

    def _extract_fill_price(self, order_result: dict) -> float:
        """
        Extract fill price from order result.

        Args:
            order_result: Order result from API

        Returns:
            Fill price (or 0 if not found)
        """
        try:
            # Try to get fill price from result
            response = order_result.get("response", {})
            data = response.get("data", {})
            statuses = data.get("statuses", [])

            if statuses and "filled" in statuses[0]:
                filled = statuses[0]["filled"]
                avg_px = filled.get("avgPx")
                if avg_px:
                    return float(avg_px)

            return 0.0

        except Exception as e:
            logger.warning(f"Could not extract fill price: {e}")
            return 0.0

    def _extract_filled_size(self, order_result: dict) -> float:
        """
        Extract actual filled size from order result.

        Args:
            order_result: Order result from API

        Returns:
            Filled size (or 0 if not found)
        """
        try:
            # Try to get filled size from result
            response = order_result.get("response", {})
            data = response.get("data", {})
            statuses = data.get("statuses", [])

            if statuses and "filled" in statuses[0]:
                filled = statuses[0]["filled"]
                total_sz = filled.get("totalSz")
                if total_sz:
                    return float(total_sz)

            return 0.0

        except Exception as e:
            logger.warning(f"Could not extract filled size: {e}")
            return 0.0

    async def _confirm_order_execution(
        self, coin: str, order_result: dict, timeout: float = 5.0
    ) -> bool:
        """
        Confirm order execution by checking user fills.

        Args:
            coin: Coin symbol
            order_result: Result from place_order
            timeout: Timeout in seconds

        Returns:
            True if order confirmed, False otherwise
        """
        try:
            logger.info(f"Confirming order execution for {coin}...")

            # Get order ID from result if available
            statuses = (
                order_result.get("response", {})
                .get("data", {})
                .get("statuses", [])
            )

            if not statuses:
                logger.warning("No status in order result, cannot confirm")
                return False

            # Check if order was filled immediately
            status = statuses[0]
            if "filled" in status:
                logger.info(f"Order filled immediately for {coin}")
                return True

            # For market orders, they should fill immediately
            # If we get here, something may be wrong
            logger.warning(f"Market order for {coin} not filled immediately")

            start_time = asyncio.get_event_loop().time()

            # Poll for fills with timeout
            while (asyncio.get_event_loop().time() - start_time) < timeout:
                # Get recent fills
                fills = await self.client.get_user_fills()

                # Check if our coin has recent fills
                recent_fills = [
                    f for f in fills[:10] if f.get("coin") == coin
                ]

                if recent_fills:
                    logger.info(f"Order confirmed for {coin} via fills")
                    return True

                # Wait before next check
                await asyncio.sleep(0.5)

            logger.warning(f"Order confirmation timeout for {coin}")
            return False

        except Exception as e:
            logger.error(f"Error confirming order for {coin}: {e}")
            return False

    async def cancel_all_orders(self, coin: Optional[str] = None) -> dict:
        """
        Cancel all open orders for coin or all coins.

        Args:
            coin: If specified, cancel only orders for this coin

        Returns:
            Cancellation result
        """
        try:
            logger.info(f"Cancelling all orders{f' for {coin}' if coin else ''}")

            results = await self.client.cancel_all_orders(coin)

            return {
                "status": "success",
                "message": f"Cancelled {len(results)} orders",
                "coin": coin,
                "results": results,
            }

        except Exception as e:
            logger.error(f"Error cancelling orders: {e}")
            return {
                "status": "error",
                "message": f"Exception: {str(e)}",
            }

    async def get_position_health(self, coin: str) -> dict:
        """
        Get position health metrics for monitoring.

        Args:
            coin: Coin symbol

        Returns:
            Position health metrics
        """
        try:
            position = await self.client.get_position(coin)

            if not position:
                return {
                    "coin": coin,
                    "has_position": False,
                    "health": "N/A",
                }

            # Calculate health metrics
            entry_price = float(position["entryPx"])
            size = float(position["szi"])
            unrealized_pnl = float(position["unrealizedPnl"])
            leverage_value = float(position["leverage"]["value"])
            margin_used = float(position["marginUsed"])

            # Get current price
            l2 = await self.client.get_l2_snapshot(coin)
            current_price = float(l2["levels"][0][0]["px"]) if l2["levels"][0] else 0

            # Calculate PnL percentage
            pnl_pct = (unrealized_pnl / margin_used * 100) if margin_used > 0 else 0

            # Determine health status
            if pnl_pct < -10:
                health = "critical"
            elif pnl_pct < -5:
                health = "warning"
            elif pnl_pct > 10:
                health = "excellent"
            elif pnl_pct > 5:
                health = "good"
            else:
                health = "neutral"

            return {
                "coin": coin,
                "has_position": True,
                "health": health,
                "entry_price": entry_price,
                "current_price": current_price,
                "size": size,
                "leverage": leverage_value,
                "unrealized_pnl": unrealized_pnl,
                "pnl_pct": pnl_pct,
                "margin_used": margin_used,
            }

        except Exception as e:
            logger.error(f"Error getting position health for {coin}: {e}")
            return {
                "coin": coin,
                "has_position": False,
                "health": "error",
                "error": str(e),
            }

    async def update_trailing_stop(
        self, coin: str, trailing_pct: float = 2.0
    ) -> dict:
        """
        Update stop loss to trail price by specified percentage.

        Args:
            coin: Coin symbol
            trailing_pct: Trailing percentage (default: 2%)

        Returns:
            Update result
        """
        try:
            # Get current position
            position = await self.client.get_position(coin)

            if not position:
                return {
                    "status": "error",
                    "message": f"No position for {coin}",
                }

            size = float(position["szi"])
            entry_price = float(position["entryPx"])

            # Get current price
            l2 = await self.client.get_l2_snapshot(coin)
            current_price = float(l2["levels"][0][0]["px"]) if l2["levels"][0] else 0

            if current_price == 0:
                return {"status": "error", "message": "Could not get current price"}

            # Calculate trailing stop price
            if size > 0:  # Long position
                # Stop loss below current price
                new_stop_price = current_price * (1 - trailing_pct / 100)
            else:  # Short position
                # Stop loss above current price
                new_stop_price = current_price * (1 + trailing_pct / 100)

            logger.info(
                f"Updating trailing stop for {coin}: "
                f"current={current_price}, new_stop={new_stop_price}"
            )

            # Get existing stop loss order ID from database
            # (HyperLiquid SDK doesn't return full order structure with orderType)
            existing_sl_oid = self._get_sl_order_id_from_db(coin)

            if existing_sl_oid:
                logger.info(f"Found existing stop loss order from DB: oid={existing_sl_oid}")
            else:
                logger.warning(f"No existing SL order found for {coin} in database (will create new one)")

            # Determine if closing long or short
            is_buy = size < 0  # If short, buy to close; if long, sell to close

            # Use size=0 to close entire position (like UI)
            order_size = 0.0

            # Round the new stop price properly
            new_stop_price_rounded = round(float(f"{new_stop_price:.5g}"), 6)

            # Create trigger order type for stop loss
            order_type = {
                "trigger": {
                    "triggerPx": new_stop_price_rounded,
                    "isMarket": True,
                    "tpsl": "sl",
                }
            }

            # Calculate limit_px (same logic as _place_stop_loss)
            if is_buy:
                limit_px = new_stop_price_rounded * 2.0
            else:
                limit_px = new_stop_price_rounded * 0.5
            limit_px = round(float(f"{limit_px:.5g}"), 6)

            if existing_sl_oid:
                # Cancel existing stop loss order first to avoid duplicates
                logger.info(f"Canceling existing stop loss order {existing_sl_oid}")
                try:
                    cancel_result = await self.client.cancel_order(coin=coin, oid=existing_sl_oid)
                    logger.info(f"Canceled stop loss order: {cancel_result}")
                except Exception as cancel_error:
                    logger.warning(f"Failed to cancel existing SL order {existing_sl_oid}: {cancel_error}")
                    # Continue anyway - the old order might have already triggered

            # Create new stop loss order
            logger.info(f"Creating new stop loss order at ${new_stop_price_rounded}")
            sl_result = await self._place_stop_loss(coin, size, new_stop_price)
            new_sl_oid = self._extract_order_id(sl_result)

            # Update order ID in database if we created a new order
            if new_sl_oid and new_sl_oid != existing_sl_oid:
                self._update_sl_order_id_in_db(coin, new_sl_oid)

            return {
                "status": "success",
                "message": f"Trailing stop updated to ${new_stop_price:.2f}",
                "new_sl_order_id": new_sl_oid,
                "coin": coin,
                "new_stop_price": new_stop_price,
                "current_price": current_price,
                "trailing_pct": trailing_pct,
                "order_result": sl_result,
            }

        except Exception as e:
            logger.error(f"Error updating trailing stop for {coin}: {e}")
            return {
                "status": "error",
                "message": f"Exception: {str(e)}",
                "coin": coin,
            }

    def _validate_stop_loss(self, entry_price: float, stop_loss: float, is_long: bool) -> bool:
        """
        Validate stop loss logic.

        Args:
            entry_price: Entry price
            stop_loss: Stop loss price
            is_long: True for LONG, False for SHORT

        Returns:
            True if valid, False otherwise
        """
        if is_long:
            # LONG: stop loss must be BELOW entry (protect from downside)
            return stop_loss < entry_price
        else:
            # SHORT: stop loss must be ABOVE entry (protect from upside)
            return stop_loss > entry_price

    def _validate_take_profit(self, entry_price: float, take_profit: float, is_long: bool) -> bool:
        """
        Validate take profit logic.

        Args:
            entry_price: Entry price
            take_profit: Take profit price
            is_long: True for LONG, False for SHORT

        Returns:
            True if valid, False otherwise
        """
        if is_long:
            # LONG: take profit must be ABOVE entry (profit from upside)
            return take_profit > entry_price
        else:
            # SHORT: take profit must be BELOW entry (profit from downside)
            return take_profit < entry_price

    def _extract_order_id(self, order_result: dict) -> Optional[int]:
        """
        Extract order ID from HyperLiquid order result.

        Args:
            order_result: Result from place_order

        Returns:
            Order ID (oid) or None if not found
        """
        try:
            if order_result.get("status") == "ok":
                response = order_result.get("response", {})
                data = response.get("data", {})
                statuses = data.get("statuses", [])

                if statuses:
                    status = statuses[0]
                    # Check for resting order (limit/trigger)
                    if "resting" in status:
                        return status["resting"].get("oid")
                    # Check for filled order
                    elif "filled" in status:
                        return status["filled"].get("oid")

            return None
        except Exception as e:
            logger.warning(f"Could not extract order ID from result: {e}")
            return None

    def _get_sl_order_id_from_db(self, coin: str) -> Optional[int]:
        """
        Get stop loss order ID from database for open trade.

        Args:
            coin: Coin symbol

        Returns:
            Stop loss order ID or None if not found
        """
        try:
            from src.storage.database import get_trade_database

            db = get_trade_database()
            conn = db.conn
            cursor = conn.cursor()

            # Get the open trade for this coin
            cursor.execute("""
                SELECT sl_order_id
                FROM trades
                WHERE coin = ? AND is_closed = 0
                LIMIT 1
            """, (coin,))

            row = cursor.fetchone()
            if row and row[0]:
                return int(row[0])
            return None

        except Exception as e:
            logger.error(f"❌ Error getting SL order ID from database: {e}")
            return None

    def _update_sl_order_id_in_db(self, coin: str, new_sl_oid: int):
        """
        Update stop loss order ID in database for open trade.

        Args:
            coin: Coin symbol
            new_sl_oid: New stop loss order ID
        """
        try:
            from src.storage.database import get_trade_database

            db = get_trade_database()
            conn = db.conn
            cursor = conn.cursor()

            # Update the open trade for this coin
            cursor.execute("""
                UPDATE trades
                SET sl_order_id = ?
                WHERE coin = ? AND is_closed = 0
            """, (new_sl_oid, coin))

            conn.commit()
            logger.info(f"✅ Updated SL order ID in database: {coin} → oid={new_sl_oid}")

        except Exception as e:
            logger.error(f"❌ Error updating SL order ID in database: {e}")


# Singleton instance
_executor: Optional[OrderExecutor] = None


def get_order_executor() -> OrderExecutor:
    """Get or create order executor instance."""
    global _executor
    if _executor is None:
        _executor = OrderExecutor()
    return _executor
