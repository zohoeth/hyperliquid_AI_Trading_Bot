"""Trading agents for the multi-agent trading system."""

from crewai import Agent

from src.agents.roles import (
    EXECUTION_AGENT_ROLE,
    MARKET_ANALYST_ROLE,
    PERFORMANCE_MONITOR_ROLE,
    PORTFOLIO_RISK_MANAGER_ROLE,
    RISK_MANAGER_ROLE,
    STRATEGY_AGENT_ROLE,
)
from src.agents.tools import (
    EXECUTION_AGENT_TOOLS,
    MARKET_ANALYST_TOOLS,
    PERFORMANCE_MONITOR_TOOLS,
    RISK_MANAGER_TOOLS,
    STRATEGY_AGENT_TOOLS,
)
from src.config.settings import settings


def create_market_analyst() -> Agent:
    """Create Market Analyst agent."""
    return Agent(
        role=MARKET_ANALYST_ROLE["role"],
        goal=MARKET_ANALYST_ROLE["goal"],
        backstory=MARKET_ANALYST_ROLE["backstory"],
        verbose=MARKET_ANALYST_ROLE["verbose"],
        allow_delegation=MARKET_ANALYST_ROLE["allow_delegation"],
        tools=[],  # No tools needed - all data provided in prompt
        llm=settings.get_deepseek_llm(),
    )


def create_risk_manager() -> Agent:
    """Create Risk Manager agent."""
    return Agent(
        role=RISK_MANAGER_ROLE["role"],
        goal=RISK_MANAGER_ROLE["goal"],
        backstory=RISK_MANAGER_ROLE["backstory"],
        verbose=RISK_MANAGER_ROLE["verbose"],
        allow_delegation=RISK_MANAGER_ROLE["allow_delegation"],
        tools=[],  # No tools needed - all data provided in prompt
        llm=settings.get_deepseek_llm(),
    )


def create_strategy_agent() -> Agent:
    """
    Create Strategy Agent using DeepSeek Reasoner model.

    This agent uses the deepseek-reasoner model for deep logical analysis
    and decision-making.
    """
    return Agent(
        role=STRATEGY_AGENT_ROLE["role"],
        goal=STRATEGY_AGENT_ROLE["goal"],
        backstory=STRATEGY_AGENT_ROLE["backstory"],
        verbose=STRATEGY_AGENT_ROLE["verbose"],
        allow_delegation=STRATEGY_AGENT_ROLE["allow_delegation"],
        tools=[],  # No tools needed - all data provided in prompt
        llm=settings.get_deepseek_reasoner_llm(),  # Uses Reasoner model
    )


def create_execution_agent() -> Agent:
    """Create Execution Agent."""
    return Agent(
        role=EXECUTION_AGENT_ROLE["role"],
        goal=EXECUTION_AGENT_ROLE["goal"],
        backstory=EXECUTION_AGENT_ROLE["backstory"],
        verbose=EXECUTION_AGENT_ROLE["verbose"],
        allow_delegation=EXECUTION_AGENT_ROLE["allow_delegation"],
        tools=[],  # No tools needed - all data provided in prompt
        llm=settings.get_deepseek_llm(),
    )


def create_performance_monitor() -> Agent:
    """Create Performance Monitor agent."""
    return Agent(
        role=PERFORMANCE_MONITOR_ROLE["role"],
        goal=PERFORMANCE_MONITOR_ROLE["goal"],
        backstory=PERFORMANCE_MONITOR_ROLE["backstory"],
        verbose=PERFORMANCE_MONITOR_ROLE["verbose"],
        allow_delegation=PERFORMANCE_MONITOR_ROLE["allow_delegation"],
        tools=[],  # No tools needed - all data provided in prompt
        llm=settings.get_deepseek_llm(),
    )


def create_portfolio_risk_manager() -> Agent:
    """Create Portfolio Risk Manager agent."""
    return Agent(
        role=PORTFOLIO_RISK_MANAGER_ROLE["role"],
        goal=PORTFOLIO_RISK_MANAGER_ROLE["goal"],
        backstory=PORTFOLIO_RISK_MANAGER_ROLE["backstory"],
        verbose=PORTFOLIO_RISK_MANAGER_ROLE["verbose"],
        allow_delegation=PORTFOLIO_RISK_MANAGER_ROLE["allow_delegation"],
        tools=[],  # No tools needed - all data provided in prompt
        llm=settings.get_deepseek_llm(),
    )


# Factory function to create all agents
def create_all_agents() -> dict[str, Agent]:
    """Create all trading agents."""
    return {
        "market_analyst": create_market_analyst(),
        "risk_manager": create_risk_manager(),
        "strategy_agent": create_strategy_agent(),
        "execution_agent": create_execution_agent(),
        "performance_monitor": create_performance_monitor(),
        "portfolio_risk_manager": create_portfolio_risk_manager(),
    }
