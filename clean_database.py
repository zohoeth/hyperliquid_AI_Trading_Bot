#!/usr/bin/env python3
"""Clean database - remove all trades and AI decisions."""

import sqlite3
import sys


def clean_database():
    """Clean all data from database."""
    print("=" * 80)
    print("🗑️  DATABASE CLEANUP")
    print("=" * 80)

    conn = sqlite3.connect('data/trading.db')
    cursor = conn.cursor()

    # Show current state
    cursor.execute('SELECT COUNT(*) FROM trades')
    trades_count = cursor.fetchone()[0]

    cursor.execute('SELECT COUNT(*) FROM trades WHERE is_closed = 0')
    open_count = cursor.fetchone()[0]

    cursor.execute('SELECT COUNT(*) FROM decisions')
    decisions_count = cursor.fetchone()[0]

    cursor.execute('SELECT COUNT(*) FROM market_conditions')
    market_conditions_count = cursor.fetchone()[0]

    print(f"\n📊 ТЕКУЩЕЕ СОСТОЯНИЕ:")
    print(f"   Trades: {trades_count} (open: {open_count})")
    print(f"   Decisions: {decisions_count}")
    print(f"   Market Conditions: {market_conditions_count}")

    # Ask for confirmation
    print(f"\n⚠️  ВЫ УВЕРЕНЫ? Это удалит:")
    print(f"   - {trades_count} сделок")
    print(f"   - {decisions_count} AI решений")
    print(f"   - {market_conditions_count} рыночных условий")
    print(f"   - Все статистики")
    print(f"\n   Действие НЕОБРАТИМО!")

    response = input("\nВведите 'YES' для подтверждения: ")

    if response.strip() != "YES":
        print("\n❌ Отменено")
        conn.close()
        return False

    print("\n🗑️  Очистка...")

    # Delete all trades
    cursor.execute('DELETE FROM trades')
    deleted_trades = cursor.rowcount
    print(f"   ✅ Удалено {deleted_trades} сделок")

    # Delete all decisions
    cursor.execute('DELETE FROM decisions')
    deleted_decisions = cursor.rowcount
    print(f"   ✅ Удалено {deleted_decisions} решений")

    # Delete all market conditions
    cursor.execute('DELETE FROM market_conditions')
    deleted_market_conditions = cursor.rowcount
    print(f"   ✅ Удалено {deleted_market_conditions} рыночных условий")

    # Reset session state
    cursor.execute('DELETE FROM session_state')
    print(f"   ✅ Сброшено состояние сессии")

    # Reset auto-increment counters
    cursor.execute('DELETE FROM sqlite_sequence')
    print(f"   ✅ Сброшены счетчики")

    # Commit changes
    conn.commit()

    # Verify cleanup
    cursor.execute('SELECT COUNT(*) FROM trades')
    remaining_trades = cursor.fetchone()[0]

    cursor.execute('SELECT COUNT(*) FROM decisions')
    remaining_decisions = cursor.fetchone()[0]

    cursor.execute('SELECT COUNT(*) FROM market_conditions')
    remaining_market_conditions = cursor.fetchone()[0]

    print(f"\n✅ ОЧИСТКА ЗАВЕРШЕНА!")
    print(f"   Trades: {remaining_trades}")
    print(f"   Decisions: {remaining_decisions}")
    print(f"   Market Conditions: {remaining_market_conditions}")

    # Vacuum to reclaim space
    print(f"\n🔧 Оптимизация базы данных...")
    cursor.execute('VACUUM')
    print(f"   ✅ База оптимизирована")

    conn.close()

    print("\n" + "=" * 80)
    print("✅ БАЗА ДАННЫХ ОЧИЩЕНА!")
    print("=" * 80)

    return True


if __name__ == "__main__":
    try:
        success = clean_database()
        sys.exit(0 if success else 1)
    except KeyboardInterrupt:
        print("\n\n❌ Прервано пользователем")
        sys.exit(1)
    except Exception as e:
        print(f"\n\n❌ Ошибка: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
