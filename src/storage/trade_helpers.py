"""Helper functions for trade tracking and duration calculation."""

from datetime import datetime
from typing import Dict, Any, Optional


def calculate_position_duration(created_at: str) -> Dict[str, Any]:
    """
    Calculate duration of an open position.

    Args:
        created_at: ISO timestamp string when position was opened

    Returns:
        {
            "duration_minutes": int,
            "duration_str": str (e.g., "2h 15m"),
            "duration_seconds": int,
        }
    """
    try:
        start_time = datetime.fromisoformat(created_at.replace('Z', '+00:00'))
        now = datetime.now(start_time.tzinfo) if start_time.tzinfo else datetime.now()

        duration_seconds = int((now - start_time).total_seconds())
        duration_minutes = duration_seconds // 60

        # Format as readable string
        hours = duration_minutes // 60
        minutes = duration_minutes % 60

        if hours > 24:
            days = hours // 24
            hours = hours % 24
            duration_str = f"{days}d {hours}h {minutes}m"
        elif hours > 0:
            duration_str = f"{hours}h {minutes}m"
        else:
            duration_str = f"{minutes}m"

        return {
            "duration_minutes": duration_minutes,
            "duration_str": duration_str,
            "duration_seconds": duration_seconds,
        }

    except Exception as e:
        return {
            "duration_minutes": 0,
            "duration_str": "N/A",
            "duration_seconds": 0,
            "error": str(e),
        }


def format_duration(minutes: Optional[int]) -> str:
    """
    Format duration minutes into readable string.

    Args:
        minutes: Duration in minutes

    Returns:
        Formatted string (e.g., "2h 15m", "45m", "3d 5h 30m")
    """
    if minutes is None or minutes == 0:
        return "N/A"

    hours = minutes // 60
    mins = minutes % 60

    if hours > 24:
        days = hours // 24
        hours = hours % 24
        return f"{days}d {hours}h {mins}m"
    elif hours > 0:
        return f"{hours}h {mins}m"
    else:
        return f"{mins}m"
