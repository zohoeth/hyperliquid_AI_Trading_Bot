"""Main trading orchestrator that coordinates multi-agent workflow."""

import asyncio
import json
from typing import Optional
from datetime import datetime

from crewai import Agent, Crew, Task

from src.agents.crew import TradingCrew
from src.data.multi_asset_collector import (
    collect_full_market_snapshot,
    MultiAssetCollector,
)
from src.integrations.hyperliquid import get_hyperliquid_client
from src.integrations.telegram import TelegramNotifier
from src.orchestrator.session_manager import get_session_manager
from src.storage.database import get_trade_database
from src.config.settings import settings
from loguru import logger


class TradingOrchestrator:
    """
    Main orchestrator for autonomous trading system.

    Coordinates:
    1. Data collection (market data + portfolio state)
    2. Market analysis (per-coin parallel)
    3. Portfolio risk assessment
    4. Trading decisions (DeepSeek Reasoner with Chain of Thought)
    5. Order execution
    6. Performance tracking
    """

    def __init__(self):
        """Initialize trading orchestrator."""
        self.session_manager = get_session_manager()
        self.trading_crew = TradingCrew()
        self.client = get_hyperliquid_client()
        self.hyperliquid_client = self.client  # Alias for consistency
        self.db = get_trade_database()  # AI memory database
        self.telegram = TelegramNotifier()  # Telegram notifications
        self.telegram.set_orchestrator(self)  # For status commands

        # Track positions for detecting closes
        self._previous_positions = {}

    async def run_trading_cycle(self, coins: Optional[list[str]] = None):
        """
        Execute one complete trading cycle.

        Args:
            coins: List of coins to trade. If None, uses settings.get_trading_coins

        Returns:
            Dictionary with cycle results
        """
        if coins is None:
            coins = settings.get_trading_coins

        print("\n" + "=" * 80)
        print("TRADING CYCLE START")
        print("=" * 80)

        # Increment invocation counter
        self.session_manager.increment_invocation()

        # Step 1: Collect market data for all coins
        print("\n[STEP 1] Collecting market data for all coins...")
        snapshot = await collect_full_market_snapshot(coins)

        market_data = snapshot["market_data"]
        portfolio = snapshot["portfolio"]

        # Step 1.5: Check for closed positions and send notifications
        print("\n[STEP 1.5] Checking for closed positions...")
        await self._check_closed_positions(portfolio)

        # Note: initial_balance will be set from API in Step 3.5

        # Step 2: Parallel market analysis for each coin
        print("\n[STEP 2] Running market analysis for each coin...")
        market_analyses = {}
        for coin in coins:
            if coin in market_data:
                analysis = self.trading_crew.analyze_market(coin, market_data[coin])
                analysis_str = str(analysis)
                market_analyses[coin] = analysis_str
                print(f"\n{coin}: {analysis_str[:200]}...")

        # Step 3: Portfolio risk assessment
        print("\n[STEP 3] Assessing portfolio risk...")
        portfolio_risk_report = self._assess_portfolio_risk(portfolio, market_data)

        # Step 3.5: Update performance metrics BEFORE making decisions
        print("\n[STEP 3.5] Updating performance metrics from API...")
        await self._update_performance(portfolio, {})

        # Step 4: Trading decision (DeepSeek Reasoner)
        print("\n[STEP 4] Making trading decisions with Chain of Thought...")
        trading_decision = await self._make_trading_decision(
            market_data, market_analyses, portfolio, portfolio_risk_report
        )

        # Step 5: Parse and validate decisions
        print("\n[STEP 5] Parsing trading decisions...")
        decisions = self._parse_decisions(trading_decision)

        # Step 5.5: Record AI decisions in database for learning
        self._record_decisions_to_database(decisions, market_data)

        # Step 6: Execute trades (if any)
        print("\n[STEP 6] Executing trades...")
        execution_results = await self._execute_trades(decisions)

        print("\n" + "=" * 80)
        print("TRADING CYCLE COMPLETE")
        print("=" * 80)

        return {
            "market_data": market_data,
            "market_analyses": market_analyses,
            "portfolio": portfolio,
            "portfolio_risk": portfolio_risk_report,
            "trading_decision": trading_decision,
            "decisions": decisions,
            "execution_results": execution_results,
        }

    def _assess_portfolio_risk(self, portfolio: dict, market_data: dict) -> str:
        """
        Assess portfolio-level risk.

        Args:
            portfolio: Portfolio state with positions
            market_data: Current market data for all coins

        Returns:
            Risk assessment report
        """
        positions = portfolio.get("assetPositions", [])

        if not positions:
            return "**Portfolio Risk Assessment:** No open positions. Risk exposure: 0%"

        # Build risk assessment prompt
        risk_details = []
        total_exposure = 0.0
        account_value = float(portfolio["account_value"])

        for pos in positions:
            coin = pos["position"]["coin"]
            size = float(pos["position"]["szi"])
            entry_price = float(pos["position"]["entryPx"])
            leverage = float(pos["position"]["leverage"]["value"])
            unrealized_pnl = float(pos["position"]["unrealizedPnl"])

            current_price = market_data.get(coin, {}).get("current_price", entry_price)
            position_value = abs(size) * current_price
            total_exposure += position_value

            risk_details.append(
                f"{coin}: Size={size:.4f}, Entry={entry_price:.2f}, "
                f"Current={current_price:.2f}, Leverage={leverage:.0f}x, "
                f"UnrealizedPnL=${unrealized_pnl:.2f}"
            )

        exposure_pct = (total_exposure / account_value * 100) if account_value > 0 else 0

        # Use Portfolio Risk Manager agent
        task = Task(
            description=f"""Assess portfolio risk based on current positions:

Account Value: ${account_value:.2f}
Total Exposure: ${total_exposure:.2f} ({exposure_pct:.1f}% of account)

Open Positions:
{chr(10).join(risk_details)}

Provide a CONCISE risk assessment (2-3 sentences):
- Overall portfolio health
- Positions that need attention
- Risk level (low/medium/high)

Output format:
**Portfolio Risk Assessment:**
[Your assessment here]""",
            agent=self.trading_crew.agents["portfolio_risk_manager"],
            expected_output="Concise portfolio risk assessment",
        )

        crew = Crew(
            agents=[self.trading_crew.agents["portfolio_risk_manager"]],
            tasks=[task],
            verbose=True,
        )

        result = crew.kickoff()
        return str(result)

    async def _make_trading_decision(
        self,
        market_data: dict,
        market_analyses: dict,
        portfolio: dict,
        portfolio_risk: str,
    ) -> str:
        """
        Make trading decision using Strategy Agent (DeepSeek Reasoner).

        Args:
            market_data: Market data for all coins
            market_analyses: Market analysis summaries
            portfolio: Portfolio state
            portfolio_risk: Portfolio risk assessment

        Returns:
            Trading decision with Chain of Thought reasoning
        """
        # Format comprehensive prompt
        session_context = self.session_manager.get_session_context()
        performance = self.session_manager.get_performance_summary()

        # Create temporary collector for formatting
        temp_collector = MultiAssetCollector(coins=list(market_data.keys()))

        # Format market data section
        market_data_formatted = temp_collector.format_market_data_for_agent(market_data)

        # Format portfolio section
        portfolio_formatted = temp_collector.format_portfolio_for_agent(portfolio)

        # Format market analyses section
        analyses_formatted = "\n\n".join(
            [f"{coin}: {analysis}" for coin, analysis in market_analyses.items()]
        )

        # Get leverage limits for each coin
        leverage_info = {}
        for coin in market_data.keys():
            max_lev = await self.hyperliquid_client.get_max_leverage(coin)
            leverage_info[coin] = max_lev

        leverage_info_formatted = ", ".join(
            [f"{coin}={lev}x" for coin, lev in leverage_info.items()]
        )

        # Get AI memory context for each coin
        ai_memory = {}
        for coin in market_data.keys():
            memory_context = self.db.get_ai_memory_context(coin=coin, lookback=3)
            if memory_context:
                ai_memory[coin] = memory_context

        ai_memory_formatted = ""
        if ai_memory:
            memory_lines = []
            for coin, memory in ai_memory.items():
                memory_lines.append(f"{coin}:\n{memory}")
            ai_memory_formatted = "\n\n".join(memory_lines)

        # Build full prompt
        prompt = f"""{session_context}

{market_data_formatted}

{portfolio_formatted}

**PERFORMANCE METRICS:**
Initial Balance: ${performance['initial_balance']:.2f}
Current Balance: ${performance['current_balance']:.2f}
Total PnL: ${performance['total_pnl']:.2f}
Total Return: {performance['total_return_pct']:.2f}%
Sharpe Ratio: {performance['sharpe_ratio']:.2f}
Win Rate: {performance['win_rate']:.1%}
Total Trades: {performance['total_trades']} (Winning: {performance['winning_trades']})

**LEVERAGE LIMITS BY COIN:**
MINIMUM for ALL coins: 10x (strictly enforced)
MAXIMUM by coin: {leverage_info_formatted}

**MARKET ANALYSES:**
{analyses_formatted}

{portfolio_risk}

================================================================================
⚡ TRADE QUALITY FILTER - STRICT ENTRY RULES
================================================================================
BEFORE OPENING ANY NEW POSITION, YOU MUST CHECK ALL 6 CONDITIONS:

1. AI CONFIDENCE > 75%
   - Your confidence score must be above 75%
   - Lower confidence = higher risk of loss

2. TREND CONFIRMATION (EMA Alignment)
   - LONG: Price > EMA-20 > EMA-50 (uptrend)
   - SHORT: Price < EMA-20 < EMA-50 (downtrend)
   - Mixed EMAs = no clear trend = DO NOT TRADE

3. RSI IN SAFE RANGE (30-70)
   - RSI < 30 = oversold (good for LONG, bad for SHORT)
   - RSI > 70 = overbought (good for SHORT, bad for LONG)
   - Extreme RSI = reversal risk = AVOID

4. ORDER BOOK IMBALANCE > 0.3
   - Imbalance shows real buying/selling pressure
   - |Imbalance| > 0.3 = strong directional bias
   - Weak imbalance = no conviction = SKIP

5. VOLUME > 24H AVERAGE
   - High volume confirms price movement is real
   - Low volume = weak signal = DO NOT TRADE

6. MACD CONFIRMS DIRECTION
   - LONG: MACD line > Signal line (bullish momentum)
   - SHORT: MACD line < Signal line (bearish momentum)
   - Conflicting MACD = mixed signals = HOLD

**CRITICAL RULE: MINIMUM 4 OUT OF 6 CONDITIONS MUST BE MET**

If fewer than 4 conditions are satisfied → ACTION = "HOLD"
Do not force trades when conditions are unclear!

Quality over quantity. Better to skip trades than lose money on weak setups.
================================================================================
"""

        # Add AI memory if available
        if ai_memory_formatted:
            prompt += f"""

================================================================================
🧠 YOUR DECISION HISTORY & LEARNING
================================================================================
Below are your recent decisions for each coin with their outcomes.
Learn from your successes and mistakes!

{ai_memory_formatted}
================================================================================

"""

        # Continue with task description
        prompt += """


**YOUR TASK:**
For each coin, decide one of:
- HOLD: Keep current position or stay out
- ENTRY: Open new position (LONG or SHORT)
- CLOSE: Close existing position

For each decision, provide:
1. Signal (hold/entry/close)
2. Confidence (0.0 to 1.0)
3. Quantity (if entry/close)
4. Profit target (if entry)
5. Stop loss (if entry)
6. Leverage (if entry, MINIMUM 10x, max {settings.max_leverage}x)
7. Invalidation condition

⚠️ CRITICAL: LONG vs SHORT DIRECTION
- For LONG (buy) positions: use POSITIVE quantity (e.g., 0.01)
- For SHORT (sell) positions: use NEGATIVE quantity (e.g., -0.01)
- The SIGN of quantity determines direction: positive = LONG, negative = SHORT
- You can open SHORT positions when you expect price to decrease!

⚠️ CRITICAL LEVERAGE REQUIREMENT:
- MINIMUM leverage is 10x - you MUST use at least 10x leverage for ALL entries
- When calculating position size and risk, ALWAYS assume minimum 10x leverage
- If you want lower risk, reduce position SIZE, not leverage
- Example: For $100 risk at 10x leverage → position size = $10 notional
- System will automatically adjust leverage if you specify less than 10x

Output MUST be valid JSON:
{{
  "reasoning": "<your full chain of thought reasoning>",
  "decisions": {{
    "BTC": {{
      "signal": "entry",
      "confidence": 0.85,
      "quantity": 0.01,
      "profit_target": 95000.0,
      "stop_loss": 89000.0,
      "invalidation_condition": "Break below EMA50",
      "leverage": 10,
      "risk_usd": 50.0
    }},
    "ETH": {{
      "signal": "entry",
      "confidence": 0.80,
      "quantity": -0.5,
      "profit_target": 3200.0,
      "stop_loss": 3500.0,
      "invalidation_condition": "Break above resistance",
      "leverage": 10,
      "risk_usd": 75.0
    }},
    "SOL": {{
      "signal": "hold",
      "confidence": 0.60,
      "quantity": 0.0,
      "profit_target": null,
      "stop_loss": null,
      "invalidation_condition": null,
      "leverage": null,
      "risk_usd": 0.0
    }}
  }}
}}

Note: BTC example shows LONG (positive quantity), ETH shows SHORT (negative quantity), SOL shows HOLD.
"""

        # Use Strategy Agent (DeepSeek Reasoner)
        task = Task(
            description=prompt,
            agent=self.trading_crew.agents["strategy_agent"],
            expected_output="JSON with trading decisions and reasoning",
        )

        crew = Crew(
            agents=[self.trading_crew.agents["strategy_agent"]],
            tasks=[task],
            verbose=True,
        )

        result = crew.kickoff()
        return str(result)

    def _parse_decisions(self, trading_decision: str) -> dict:
        """
        Parse trading decision JSON.

        Args:
            trading_decision: JSON string with decisions

        Returns:
            Parsed decision dictionary
        """
        try:
            # Try to extract JSON from the response
            # Sometimes the agent wraps JSON in markdown code blocks
            if "```json" in trading_decision:
                json_start = trading_decision.find("```json") + 7
                json_end = trading_decision.find("```", json_start)
                json_str = trading_decision[json_start:json_end].strip()
            elif "```" in trading_decision:
                json_start = trading_decision.find("```") + 3
                json_end = trading_decision.find("```", json_start)
                json_str = trading_decision[json_start:json_end].strip()
            else:
                json_str = trading_decision

            decisions = json.loads(json_str)
            return decisions
        except Exception as e:
            print(f"Warning: Failed to parse trading decision JSON: {e}")
            print(f"Raw decision: {trading_decision[:500]}...")
            return {"reasoning": trading_decision, "decisions": {}}

    async def _execute_trades(self, decisions: dict) -> dict:
        """
        Execute trades based on decisions.

        Args:
            decisions: Parsed decision dictionary

        Returns:
            Execution results
        """
        from src.execution.order_executor import get_order_executor

        executor = get_order_executor()
        results = {}
        decision_dict = decisions.get("decisions", {})

        for coin, decision in decision_dict.items():
            signal = decision.get("signal", "hold").lower()

            if signal == "entry":
                # Determine direction from quantity sign
                quantity = decision.get("quantity", 0)
                direction = "LONG" if quantity > 0 else "SHORT"
                print(f"\n[EXECUTION] Entering {coin} {direction} position...")

                try:
                    # Execute real order
                    result = await executor.execute_entry(
                        coin=coin,
                        quantity=quantity,
                        leverage=decision.get("leverage", 1),
                        stop_loss=decision.get("stop_loss"),
                        take_profit=decision.get("profit_target"),
                    )
                    results[coin] = result

                    # Record trade if successful
                    if result.get("status") == "success":
                        self.session_manager.record_trade(
                            coin=coin,
                            signal="ENTRY",
                            side=direction,
                            entry_price=result.get("price"),
                            exit_price=None,
                            quantity=abs(quantity),
                            leverage=decision.get("leverage", 1),
                            pnl=None,
                            is_closed=False,
                            sl_order_id=result.get("sl_order_id"),
                            tp_order_id=result.get("tp_order_id"),
                            stop_loss=result.get("stop_loss"),  # Save SL price
                            take_profit=result.get("take_profit"),  # Save TP price
                        )

                        # Send Telegram notification for opened position
                        try:
                            await self.telegram.notify_trade_opened({
                                "coin": coin,
                                "side": direction.lower(),
                                "size": abs(quantity),
                                "entry_price": result.get("price", 0.0),
                                "leverage": decision.get("leverage", 1),
                                "reason": decision.get("reason", "AI decision"),
                            })
                        except Exception as e:
                            logger.error(f"Failed to send Telegram notification: {e}")
                except Exception as e:
                    print(f"Error executing entry for {coin}: {e}")
                    results[coin] = {
                        "status": "error",
                        "signal": "entry",
                        "message": f"Failed to enter {coin}: {str(e)}",
                    }

            elif signal == "close":
                print(f"\n[EXECUTION] Closing {coin} position...")
                try:
                    # Execute real close order
                    result = await executor.execute_close(
                        coin=coin,
                        quantity=decision.get("quantity"),
                    )
                    results[coin] = result

                    # Record trade if successful
                    if result.get("status") == "success":
                        # Get data from executor (includes real PnL from exchange)
                        entry_price = result.get("entry_price")
                        exit_price = result.get("price")
                        quantity = result.get("quantity", 0)
                        pnl = result.get("pnl")  # Real PnL from exchange!
                        side = result.get("side", "LONG")

                        # Calculate PnL percentage if we have entry price
                        pnl_pct = 0.0
                        if entry_price and entry_price > 0 and pnl is not None:
                            pnl_pct = (pnl / (entry_price * abs(quantity))) * 100

                        self.session_manager.record_trade(
                            coin=coin,
                            signal="CLOSE",
                            side=side,  # ← FIXED: Added missing side parameter
                            entry_price=entry_price,
                            exit_price=exit_price,
                            quantity=quantity,
                            leverage=None,
                            pnl=pnl,  # ← FIXED: Real PnL from exchange
                            is_closed=True,
                        )

                        # Send Telegram notification for closed position
                        try:
                            # Get duration from database
                            duration_str = "N/A"
                            try:
                                from src.storage.trade_helpers import calculate_position_duration
                                cursor = self.db.conn.cursor()
                                cursor.execute("""
                                    SELECT created_at
                                    FROM trades
                                    WHERE coin = ? AND is_closed = 0
                                    ORDER BY created_at DESC
                                    LIMIT 1
                                """, (coin,))
                                row = cursor.fetchone()
                                if row and row[0]:
                                    duration_info = calculate_position_duration(row[0])
                                    duration_str = duration_info.get("duration_str", "N/A")
                            except Exception as e:
                                logger.warning(f"Could not calculate duration: {e}")

                            await self.telegram.notify_trade_closed({
                                "coin": coin,
                                "side": side,
                                "size": abs(quantity),
                                "entry_price": entry_price or 0.0,
                                "exit_price": exit_price or 0.0,
                                "pnl": pnl or 0.0,
                                "pnl_pct": pnl_pct,
                                "duration": duration_str,
                                "reason": decision.get("reason", "AI decision"),
                            })
                        except Exception as e:
                            logger.error(f"Failed to send Telegram notification: {e}")
                            import traceback
                            traceback.print_exc()
                except Exception as e:
                    print(f"Error executing close for {coin}: {e}")
                    results[coin] = {
                        "status": "error",
                        "signal": "close",
                        "message": f"Failed to close {coin}: {str(e)}",
                    }

            else:  # hold
                results[coin] = {
                    "status": "hold",
                    "signal": "hold",
                    "message": f"Holding {coin}",
                }

        return results

    async def _update_performance(self, portfolio: dict, execution_results: dict):
        """
        Update performance metrics from HyperLiquid API.

        Args:
            portfolio: Current portfolio state
            execution_results: Results from trade execution
        """
        from src.integrations.hyperliquid import get_hyperliquid_client

        try:
            # Get real performance data from HyperLiquid API
            client = get_hyperliquid_client()
            perf_data = await client.get_portfolio_performance()

            # Update session state with real data
            account_value = perf_data["current_balance"]
            win_rate = perf_data["win_rate"]
            sharpe_ratio = 0.0  # TODO: Calculate from returns history

            # Update state
            self.session_manager.state["initial_balance"] = perf_data["initial_balance"]
            self.session_manager.state["total_trades"] = perf_data["total_trades"]
            self.session_manager.state["winning_trades"] = perf_data["winning_trades"]
            self.session_manager.state["current_balance"] = perf_data["current_balance"]
            self.session_manager.state["total_pnl"] = perf_data["total_pnl"]

            self.session_manager.update_performance(account_value, sharpe_ratio, win_rate)

        except Exception as e:
            logger.error(f"Error updating performance from API: {e}")
            # Fallback to basic account value
            account_value = float(portfolio["account_value"])
            self.session_manager.update_performance(account_value, 0.0, 0.0)

    def _record_decisions_to_database(self, decisions: dict, market_data: dict):
        """
        Record AI decisions to database for learning and memory.

        Args:
            decisions: Parsed decision dictionary with reasoning
            market_data: Market data at time of decision
        """
        try:
            cycle_num = self.session_manager.get_invocation_count()
            reasoning = decisions.get("reasoning", "")
            decision_dict = decisions.get("decisions", {})

            for coin, decision in decision_dict.items():
                # Get market data for this coin
                coin_data = market_data.get(coin, {})
                price = coin_data.get("current_price", 0.0)

                # Get indicators from coin_data (not from nested "indicators" key)
                # The data comes from get_multi_timeframe_data() which returns:
                # current_ema20, current_ema50, current_macd, current_rsi_7, current_rsi_14, current_atr_14
                rsi_7 = coin_data.get("current_rsi_7")
                rsi_14 = coin_data.get("current_rsi_14")
                macd = coin_data.get("current_macd")
                ema_20 = coin_data.get("current_ema20")
                ema_50 = coin_data.get("current_ema50")
                atr_14 = coin_data.get("current_atr_14")

                # Also get additional market conditions
                funding_rate = coin_data.get("funding_rate")
                open_interest = coin_data.get("open_interest", {}).get("latest") if isinstance(coin_data.get("open_interest"), dict) else None

                # Get volume from orderbook metrics or timeframes
                volume_24h = None
                orderbook = coin_data.get("orderbook", {})
                if isinstance(orderbook, dict):
                    volume_24h = orderbook.get("volume_24h")

                # Record decision
                signal = decision.get("signal", "hold").upper()
                confidence = decision.get("confidence", 0.0)

                logger.info(f"Recording {coin} decision: {signal} (confidence {confidence:.0%})")
                logger.debug(f"  Indicators: RSI7={rsi_7}, RSI14={rsi_14}, MACD={macd}, EMA20={ema_20}, EMA50={ema_50}")

                self.db.record_decision(
                    cycle_number=cycle_num,
                    coin=coin,
                    signal=signal,
                    confidence=confidence,
                    reasoning=reasoning,  # Full CoT reasoning
                    price=price,
                    rsi_7=rsi_7,
                    rsi_14=rsi_14,
                    macd=macd,
                    ema_20=ema_20,
                    ema_50=ema_50,
                    quantity=decision.get("quantity"),
                    leverage=decision.get("leverage"),
                    stop_loss=decision.get("stop_loss"),
                    take_profit=decision.get("profit_target"),
                    was_executed=False,  # Will be updated after execution
                )

                # Also record to market_conditions table for historical tracking
                self.db.record_market_condition(
                    cycle_number=cycle_num,
                    coin=coin,
                    price=price,
                    ema_20=ema_20,
                    ema_50=ema_50,
                    rsi_7=rsi_7,
                    rsi_14=rsi_14,
                    macd=macd,
                    atr_14=atr_14,
                    funding_rate=funding_rate,
                    open_interest=open_interest,
                    volume_24h=volume_24h,
                )

        except Exception as e:
            logger.error(f"Error recording decisions to database: {e}")

    async def _check_closed_positions(self, portfolio: dict):
        """
        Check for positions that were closed since last cycle and send notifications.

        Args:
            portfolio: Current portfolio state
        """
        try:
            # Get current open positions
            current_positions = {}
            for pos_data in portfolio.get("assetPositions", []):
                pos = pos_data.get("position", {})
                coin = pos.get("coin", "")
                szi = float(pos.get("szi", 0))

                if abs(szi) > 0:  # Only track open positions
                    current_positions[coin] = pos

            # Find closed positions (was open before, now closed)
            closed_coins = set(self._previous_positions.keys()) - set(current_positions.keys())

            for coin in closed_coins:
                prev_pos = self._previous_positions[coin]

                # Get fills to calculate PnL and duration
                fills = await self.client.get_user_fills()

                # Find the most recent close fill for this coin
                close_fill = None
                entry_time = None
                for fill in reversed(fills):  # Most recent first
                    if fill.get("coin") == coin:
                        if fill.get("closedPnl") and fill.get("closedPnl") != "0.0":
                            close_fill = fill
                            break

                # Calculate position details
                entry_price = float(prev_pos.get("entryPx", 0))
                szi = float(prev_pos.get("szi", 0))
                side = "long" if szi > 0 else "short"
                size = abs(szi)

                # Get exit price and PnL from fill or estimate
                if close_fill:
                    exit_price = float(close_fill.get("px", entry_price))
                    pnl = float(close_fill.get("closedPnl", 0))
                    entry_timestamp = int(close_fill.get("time", 0))
                    exit_timestamp = int(close_fill.get("time", 0))

                    # Calculate duration
                    duration_seconds = (exit_timestamp - entry_timestamp) / 1000
                    hours = int(duration_seconds // 3600)
                    minutes = int((duration_seconds % 3600) // 60)
                    duration_str = f"{hours}h {minutes}m" if hours > 0 else f"{minutes}m"
                else:
                    # Estimate from last known price
                    exit_price = entry_price  # Unknown
                    pnl = 0.0
                    duration_str = "N/A"

                # Calculate PnL percentage
                pnl_pct = 0.0
                if entry_price > 0 and exit_price > 0:
                    if side == "long":
                        pnl_pct = ((exit_price - entry_price) / entry_price) * 100
                    else:  # short
                        pnl_pct = ((entry_price - exit_price) / entry_price) * 100

                # Send Telegram notification
                logger.info(f"Detected closed position: {coin} {side.upper()} - PnL: ${pnl:.2f} ({pnl_pct:+.2f}%)")

                # Update trade record in database with PnL
                try:
                    self.session_manager.record_trade(
                        coin=coin,
                        signal="CLOSE",
                        side=side.upper(),
                        entry_price=entry_price,
                        exit_price=exit_price,
                        quantity=size,
                        leverage=None,
                        pnl=pnl,
                        is_closed=True,
                    )
                    logger.debug(f"Updated trade record for closed {coin} position in database")
                except Exception as e:
                    logger.error(f"Failed to update trade record in database: {e}")

                # Send Telegram notification
                try:
                    await self.telegram.notify_trade_closed({
                        "coin": coin,
                        "side": side,
                        "size": size,
                        "entry_price": entry_price,
                        "exit_price": exit_price,
                        "pnl": pnl,
                        "pnl_pct": pnl_pct,
                        "duration": duration_str,
                        "reason": "Position closed (SL/TP or manual)",
                    })
                except Exception as e:
                    logger.error(f"Failed to send closed position notification for {coin}: {e}")

            # Update tracked positions for next cycle
            self._previous_positions = current_positions

        except Exception as e:
            logger.error(f"Error checking closed positions: {e}")


# Global orchestrator instance
_orchestrator: Optional[TradingOrchestrator] = None


def get_trading_orchestrator() -> TradingOrchestrator:
    """Get or create trading orchestrator instance (singleton)."""
    global _orchestrator
    if _orchestrator is None:
        _orchestrator = TradingOrchestrator()
    return _orchestrator
