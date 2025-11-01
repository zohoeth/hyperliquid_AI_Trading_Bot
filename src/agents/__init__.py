"""Trading agents module for multi-agent trading system.

This module contains AI agents that work together to analyze markets,
manage risk, make trading decisions, execute orders, and monitor performance.
"""

from src.agents.agents import (
    create_all_agents,
    create_execution_agent,
    create_market_analyst,
    create_performance_monitor,
    create_risk_manager,
    create_strategy_agent,
)
from src.agents.crew import TradingCrew, get_trading_crew
from src.agents.roles import (
    ALL_ROLES,
    EXECUTION_AGENT_ROLE,
    MARKET_ANALYST_ROLE,
    PERFORMANCE_MONITOR_ROLE,
    RISK_MANAGER_ROLE,
    STRATEGY_AGENT_ROLE,
)
from src.agents.tools import (
    ALL_TOOLS,
    EXECUTION_AGENT_TOOLS,
    MARKET_ANALYST_TOOLS,
    PERFORMANCE_MONITOR_TOOLS,
    RISK_MANAGER_TOOLS,
    STRATEGY_AGENT_TOOLS,
)

__all__ = [
    # Agent creators
    "create_all_agents",
    "create_market_analyst",
    "create_risk_manager",
    "create_strategy_agent",
    "create_execution_agent",
    "create_performance_monitor",
    # Crew
    "TradingCrew",
    "get_trading_crew",
    # Roles
    "ALL_ROLES",
    "MARKET_ANALYST_ROLE",
    "RISK_MANAGER_ROLE",
    "STRATEGY_AGENT_ROLE",
    "EXECUTION_AGENT_ROLE",
    "PERFORMANCE_MONITOR_ROLE",
    # Tools
    "ALL_TOOLS",
    "MARKET_ANALYST_TOOLS",
    "RISK_MANAGER_TOOLS",
    "STRATEGY_AGENT_TOOLS",
    "EXECUTION_AGENT_TOOLS",
    "PERFORMANCE_MONITOR_TOOLS",
]
