"""CrewAI crew orchestrator for trading agents."""

from typing import Optional

from crewai import Crew, Task

from src.agents.agents import create_all_agents


class TradingCrew:
    """Trading crew that orchestrates all agents."""

    def __init__(self):
        """Initialize trading crew with all agents."""
        self.agents = create_all_agents()

    def analyze_market(self, coin: str, market_data: dict) -> str:
        """
        Analyze market for a specific coin using enriched data.

        Args:
            coin: Coin symbol (e.g., 'BTC', 'ETH')
            market_data: Enriched market data with indicators

        Returns:
            Market analysis report
        """
        # Format market data for agent
        data_str = self._format_coin_data(coin, market_data)

        task = Task(
            description=f"""Analyze the current market conditions for {coin}.

{data_str}

Your analysis should include:
1. Price trend analysis (using EMA-20, EMA-50)
2. Momentum assessment (using RSI-7, RSI-14, MACD)
3. Volatility analysis (using ATR)
4. Market sentiment (using Funding Rate and Open Interest)
5. Key support and resistance levels
6. Trading opportunities (if any)

Provide a CONCISE analysis (3-5 sentences) focusing on:
- Current trend direction
- Momentum strength
- Key levels to watch
- Trading bias (bullish/bearish/neutral)

Output format:
**{coin} Analysis:**
[Your concise analysis here]""",
            agent=self.agents["market_analyst"],
            expected_output="Concise market analysis with trading bias",
        )

        crew = Crew(
            agents=[self.agents["market_analyst"]],
            tasks=[task],
            verbose=True,
        )

        result = crew.kickoff()
        return result

    def _format_coin_data(self, coin: str, data: dict) -> str:
        """Format coin data for agent prompt with full historical data."""
        output = []
        output.append(f"\n**{coin} MARKET DATA:**")

        # Current values
        output.append(f"Current Price: ${data['current_price']:.2f}")
        output.append(f"EMA-20: {data['current_ema20']:.2f}, EMA-50: {data['current_ema50']:.2f}")
        output.append(f"MACD: {data['current_macd']:.3f}")
        output.append(f"RSI-7: {data['current_rsi_7']:.2f}, RSI-14: {data['current_rsi_14']:.2f}")
        output.append(f"ATR-14: {data['current_atr_14']:.2f}")
        output.append(f"Funding Rate: {data['funding_rate']:.6e}")
        output.append(f"Open Interest: ${data['open_interest']['latest']:.2f}")

        # Add historical data for trend analysis
        intraday = data.get("intraday", {})
        if intraday:
            output.append(f"\n**HISTORICAL DATA (Intraday - 3m timeframe):**")

            # Prices
            prices = intraday.get("prices", [])
            if prices:
                prices_str = [f"{p:.2f}" for p in prices]
                output.append(f"Price series ({len(prices)} candles): [{', '.join(prices_str)}]")

            # EMA-20
            emas = intraday.get("ema_20", [])
            if emas:
                emas_str = [f"{e:.2f}" for e in emas]
                output.append(f"EMA-20 series ({len(emas)} candles): [{', '.join(emas_str)}]")

            # MACD
            macds = intraday.get("macd", [])
            if macds:
                macds_str = [f"{m:.2f}" for m in macds]
                output.append(f"MACD series ({len(macds)} candles): [{', '.join(macds_str)}]")

            # RSI-14
            rsis = intraday.get("rsi_14", [])
            if rsis:
                rsis_str = [f"{r:.2f}" for r in rsis]
                output.append(f"RSI-14 series ({len(rsis)} candles): [{', '.join(rsis_str)}]")

        # Add multi-timeframe data summary
        timeframes = data.get("timeframes", {})
        if timeframes:
            output.append(f"\n**MULTI-TIMEFRAME SUMMARY:**")
            for tf_key in ["3m", "1h", "4h", "1d", "1w"]:
                if tf_key in timeframes:
                    tf_data = timeframes[tf_key]
                    prices = tf_data.get("price_series", [])
                    if prices:
                        output.append(
                            f"{tf_key.upper()}: "
                            f"EMA20={tf_data.get('ema_20', 0):.2f}, "
                            f"RSI14={tf_data.get('rsi_14', 0):.2f}, "
                            f"MACD={tf_data.get('macd', 0):.2f}, "
                            f"Candles={len(prices)}"
                        )

        return "\n".join(output)

    def assess_risk(self, coin: str, direction: str, account_value: float) -> str:
        """
        Assess risk for a potential trade.

        Args:
            coin: Coin symbol
            direction: 'LONG' or 'SHORT'
            account_value: Current account value in USD

        Returns:
            Risk assessment report
        """
        task = Task(
            description=f"""Assess the risk for opening a {direction} position in {coin}.
            Current account value: ${account_value}

            Your assessment should include:
            1. Recommended position size (in USD and coin amount)
            2. Recommended leverage (within MAX_LEVERAGE limit)
            3. Stop Loss level
            4. Take Profit level(s)
            5. Risk/Reward ratio
            6. Maximum loss if stop loss is hit
            7. Whether the trade meets risk management criteria

            Use proper risk management principles and ensure the trade protects capital.""",
            agent=self.agents["risk_manager"],
            expected_output="Risk assessment with specific position parameters",
        )

        crew = Crew(
            agents=[self.agents["risk_manager"]],
            tasks=[task],
            verbose=True,
        )

        result = crew.kickoff()
        return result

    def make_trading_decision(self, coin: str, market_analysis: str, risk_assessment: str) -> str:
        """
        Make trading decision based on market analysis and risk assessment.

        Args:
            coin: Coin symbol
            market_analysis: Market analysis from Market Analyst
            risk_assessment: Risk assessment from Risk Manager

        Returns:
            Trading decision
        """
        task = Task(
            description=f"""Make a trading decision for {coin} based on the following information:

            MARKET ANALYSIS:
            {market_analysis}

            RISK ASSESSMENT:
            {risk_assessment}

            Your decision should:
            1. Decide whether to open a position (YES/NO)
            2. If YES:
               - Direction: LONG or SHORT
               - Entry strategy: Market order or Limit order (with price)
               - Position size (from Risk Manager)
               - Leverage (from Risk Manager)
               - Stop Loss level (from Risk Manager)
               - Take Profit level(s) (from Risk Manager)
               - Rationale for the trade
            3. If NO:
               - Clear explanation why the trade should not be taken

            Use deep logical reasoning (Chain of Thought) to make this decision.
            Only trade when there is a clear edge and risk/reward is favorable.""",
            agent=self.agents["strategy_agent"],
            expected_output="Clear trading decision with full parameters or rejection with reasons",
        )

        crew = Crew(
            agents=[self.agents["strategy_agent"]],
            tasks=[task],
            verbose=True,
        )

        result = crew.kickoff()
        return result

    def execute_trade(self, trading_decision: str) -> str:
        """
        Execute trade based on strategy decision.

        Args:
            trading_decision: Trading decision from Strategy Agent

        Returns:
            Execution report
        """
        task = Task(
            description=f"""Execute the following trading decision:

            {trading_decision}

            Your execution should:
            1. Parse the trading decision parameters
            2. Place the appropriate order(s) on HyperLiquid
            3. Set Stop Loss and Take Profit orders
            4. Confirm execution status
            5. Report any errors or issues

            Work efficiently and accurately to execute the trade as specified.""",
            agent=self.agents["execution_agent"],
            expected_output="Execution report with order details and confirmation",
        )

        crew = Crew(
            agents=[self.agents["execution_agent"]],
            tasks=[task],
            verbose=True,
        )

        result = crew.kickoff()
        return result

    def full_trading_workflow(self, coin: str) -> dict[str, str]:
        """
        Execute full trading workflow from analysis to execution.

        Args:
            coin: Coin symbol

        Returns:
            Dictionary with all workflow steps and results
        """
        # Step 1: Market Analysis
        print(f"\n{'='*60}")
        print(f"STEP 1: MARKET ANALYSIS FOR {coin}")
        print(f"{'='*60}\n")

        market_analysis = self.analyze_market(coin)

        # Step 2: Risk Assessment
        print(f"\n{'='*60}")
        print(f"STEP 2: RISK ASSESSMENT")
        print(f"{'='*60}\n")

        # Get current account value
        from src.integrations.hyperliquid import get_hyperliquid_client
        import asyncio
        client = get_hyperliquid_client()
        user_state = asyncio.run(client.get_user_state())
        account_value = float(user_state.get("marginSummary", {}).get("accountValue", "0"))

        # For now, assume LONG direction (can be made dynamic later)
        risk_assessment = self.assess_risk(coin, "LONG", account_value)

        # Step 3: Trading Decision
        print(f"\n{'='*60}")
        print(f"STEP 3: TRADING DECISION")
        print(f"{'='*60}\n")

        trading_decision = self.make_trading_decision(coin, market_analysis, risk_assessment)

        # Step 4: Execution (only if decision is to trade)
        execution_result = None
        if "YES" in trading_decision or "yes" in trading_decision.lower():
            print(f"\n{'='*60}")
            print(f"STEP 4: EXECUTION")
            print(f"{'='*60}\n")

            execution_result = self.execute_trade(trading_decision)
        else:
            print(f"\n{'='*60}")
            print(f"STEP 4: EXECUTION SKIPPED (No trade decision)")
            print(f"{'='*60}\n")

        return {
            "coin": coin,
            "market_analysis": market_analysis,
            "risk_assessment": risk_assessment,
            "trading_decision": trading_decision,
            "execution_result": execution_result,
        }

    def get_performance_report(self) -> str:
        """
        Get performance report from Performance Monitor.

        Returns:
            Performance report
        """
        task = Task(
            description="""Generate a performance report for the trading system.

            Your report should include:
            1. Current account state
            2. Open positions summary
            3. Realized P&L (if available)
            4. Unrealized P&L
            5. Key metrics and statistics
            6. Recommendations for improvement

            Provide actionable insights based on the data.""",
            agent=self.agents["performance_monitor"],
            expected_output="Comprehensive performance report with metrics and recommendations",
        )

        crew = Crew(
            agents=[self.agents["performance_monitor"]],
            tasks=[task],
            verbose=True,
        )

        result = crew.kickoff()
        return result


# Global crew instance
_crew: Optional[TradingCrew] = None


def get_trading_crew() -> TradingCrew:
    """Get or create trading crew instance (singleton)."""
    global _crew
    if _crew is None:
        _crew = TradingCrew()
    return _crew
