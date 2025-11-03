# AI Trading Bot for HyperLiquid

Automated trading bot powered by AI agents (DeepSeek) for cryptocurrency trading on HyperLiquid DEX.

## Features

- 🤖 **AI-Powered**: DeepSeek Reasoner for deep analysis and decision making
- 📊 **Multi-Timeframe Analysis**: 5 timeframes (3m, 1h, 4h, 1d, 1w)
- 🎯 **Profit Maximization**: AI agents optimized to make money
- 🛡️ **Risk Management**: Automatic Stop Loss, Take Profit and position sizing
- 📱 **Telegram Notifications**: Real-time alerts for trades and status
- 💾 **Full History**: Database of all trades and AI decisions
- 🔄 **Automated Trading**: 24/7 market monitoring and execution

## Quick Start

### 1. Installation

#### Linux / macOS

```bash
# Clone repository
git clone <your-repo-url>
cd ai_trading

# Create virtual environment
python3 -m venv venv
source venv/bin/activate

# Install dependencies
pip install -r requirements.txt
```

#### Windows

```cmd
# Clone repository
git clone <your-repo-url>
cd ai_trading

# Create virtual environment
python -m venv venv
venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt
```

### 2. Configuration

#### Linux / macOS

```bash
# Copy example configuration
cp .env.example .env

# Edit configuration
nano .env
```

#### Windows

```cmd
# Copy example configuration
copy .env.example .env

# Edit configuration
notepad .env
```

Required parameters:
- `HYPERLIQUID_PRIVATE_KEY` - wallet private key
- `DEEPSEEK_API_KEY` - API key for AI

### 3. Getting Keys

#### HyperLiquid Private Key

1. Open MetaMask
2. Select trading account
3. Menu → Account Details → Show Private Key
4. Enter password and copy key
5. Paste into `.env` → `HYPERLIQUID_PRIVATE_KEY`

#### DeepSeek API Key

1. Go to https://platform.deepseek.com
2. Register and login
3. Navigate to API Keys section
4. Create new API key
5. Paste into `.env` → `DEEPSEEK_API_KEY`

### 4. Telegram Notifications (Optional)

To receive trade notifications:

1. Find @BotFather in Telegram
2. Send `/newbot` and follow instructions
3. Copy bot token
4. Start chat with your bot
5. Get chat ID via https://api.telegram.org/bot<YOUR_TOKEN>/getUpdates
6. Fill in `.env`:

```bash
ENABLE_TELEGRAM_ALERTS=true
TELEGRAM_BOT_TOKEN=<token from BotFather>
TELEGRAM_CHAT_ID=<your chat ID>
```

### 5. Launch

#### Linux / macOS

```bash
# Activate environment (auto-activates venv)
source activate.sh

# Run the bot
python run_trading_system.py
```

#### Windows

```cmd
# Activate virtual environment
venv\Scripts\activate

# Run the bot
python run_trading_system.py
```

The bot will start analyzing markets and trading automatically.

## Built With

- **[CrewAI](https://www.crewai.com/)** - Multi-agent orchestration framework
- **[DeepSeek AI](https://www.deepseek.com/)** - LLM for market analysis and trading decisions
- **[HyperLiquid](https://hyperliquid.xyz/)** - Decentralized perpetual futures exchange
- **Python** - Core programming language
- **SQLite** - Local database for trade history and analytics
- **Telegram Bot API** - Real-time notifications and monitoring

## System Architecture

### AI Agents

The system uses several specialized AI agents powered by **[CrewAI](https://www.crewai.com/)** framework for multi-agent coordination:

1. **Market Analyst**
   - Analyzes technical indicators
   - Identifies trends across timeframes
   - Finds high-probability profit opportunities
   - Evaluates trend strength and momentum

2. **Risk Manager**
   - Calculates optimal position size
   - Determines Stop Loss and Take Profit levels
   - Selects appropriate leverage
   - Controls overall portfolio exposure
   - Only approves trades with R:R > 2:1

3. **Trading Strategist** (DeepSeek Reasoner)
   - Receives analysis from Market Analyst
   - Gets parameters from Risk Manager
   - Makes final entry/exit decisions
   - Determines direction (Long/Short)
   - Uses Chain of Thought for deep analysis

### Database

SQLite database contains:

- **trades** - All trades history with PnL, entry/exit prices, duration
- **decisions** - All AI decisions with full reasoning
- **market_conditions** - Market snapshots (prices, indicators, volumes)
- **session_state** - Current session state and statistics

### Technical Indicators

The bot analyzes:
- EMA (20, 50 period)
- RSI (7, 14 period)
- MACD
- ATR (volatility)
- Funding Rate
- Open Interest
- Order Book Depth

## Configuration

### Main Parameters (.env)

```bash
# Network
HYPERLIQUID_NETWORK=testnet  # or mainnet

# Trading pairs
TRADING_COINS=BTC,ETH,SOL,BNB,DOGE

# Risk limits
MAX_LEVERAGE=50              # Maximum leverage
MAX_POSITION_SIZE=10000      # Max position size in USD
MAX_DAILY_LOSS=10000         # Max daily loss in USD

# Timeframes
SHORT_INTERVAL=3m            # Short timeframe (1m, 3m, 5m, 15m)
LONG_INTERVAL=4h             # Long timeframe (1h, 4h, 1d)
```

### How AI Works

1. **Data Collection**: Every 60 seconds collects data for all coins
2. **Analysis**: Market Analyst analyzes each coin in parallel
3. **Risk Assessment**: Risk Manager calculates parameters for potential trades
4. **Decision**: Trading Strategist makes final decision
5. **Execution**: If approved, opens position with SL/TP
6. **Monitoring**: Open positions tracked every 60 seconds
7. **Closing**: AI decides when to close or SL/TP triggers

## Telegram Bot

### Commands

Send to bot in chat:

- `/status` - Full system status (balance, positions, performance)
- `/positions` - List of open positions
- `/performance` - Trading statistics

### Notifications

Bot automatically sends:
- 🟢 Position opened (coin, direction, size, price, leverage)
- 🔴 Position closed (PnL, duration, close reason)
- ⚠️ Order execution errors

## Utilities

```bash
# Clean database (delete all trades and history)
python clean_database.py

# Check database status
sqlite3 data/trading.db "SELECT COUNT(*) FROM trades"
```

## Project Structure

```
ai_trading/
├── src/
│   ├── agents/              # AI agents (Market Analyst, Risk Manager, Strategist)
│   │   ├── agents.py        # Agent creation
│   │   ├── crew.py          # Agent coordination
│   │   └── roles.py         # Roles and prompts
│   ├── data/                # Market data collection
│   │   ├── market_data.py   # HyperLiquid data fetching
│   │   └── multi_asset_collector.py  # Multi-coin collection
│   ├── execution/           # Order execution
│   │   └── order_executor.py  # Order placement and management
│   ├── integrations/        # Exchange integrations
│   │   └── hyperliquid/     # HyperLiquid API client
│   ├── orchestrator/        # Main system logic
│   │   ├── trading_orchestrator.py  # Trading coordination
│   │   └── session_manager.py       # Session management
│   ├── storage/             # Database
│   │   └── database.py      # SQLite operations
│   └── config/              # Configuration
│       └── settings.py      # Settings from .env
├── data/                    # Database folder
│   └── trading.db           # SQLite database
├── run_trading_system.py   # 🚀 Main launch file
├── clean_database.py        # DB cleanup utility
├── activate.sh              # Environment activation
├── requirements.txt         # Python dependencies
├── .env                     # Configuration (DO NOT commit!)
├── .env.example             # Configuration example
└── README.md               # This documentation
```

## Monitoring

### Logs

Bot outputs detailed logs to console:
- Market data collection
- Analysis for each coin
- AI decisions with reasoning
- Position opening/closing
- Errors and warnings

### Database

View recent trades:

```bash
sqlite3 data/trading.db "SELECT coin, side, entry_price, exit_price, pnl FROM trades ORDER BY timestamp DESC LIMIT 10"
```

View statistics:

```bash
sqlite3 data/trading.db "SELECT COUNT(*) as total, SUM(CASE WHEN pnl > 0 THEN 1 ELSE 0 END) as wins FROM trades WHERE is_closed = 1"
```

## Operating Modes

### Testnet (recommended for start)

```bash
HYPERLIQUID_NETWORK=testnet
```

- Test funds (not real money)
- Full exchange functionality
- Perfect for strategy testing
- Get testnet tokens at https://app.hyperliquid-testnet.xyz

### Mainnet (real trading)

```bash
HYPERLIQUID_NETWORK=mainnet
```

- Real funds
- Recommended to start with small amounts
- Carefully check all settings
- Set reasonable limits (MAX_POSITION_SIZE, MAX_DAILY_LOSS)

## FAQ

### How to stop the bot?

Press `Ctrl+C` in the terminal where bot is running.

### Where is data stored?

All data in `data/trading.db` (SQLite database).

### How to change trading coins?

Edit in `.env`:
```bash
TRADING_COINS=BTC,ETH,SOL  # add coins separated by comma
```

### Bot is not opening trades

Possible reasons:
1. AI doesn't find good opportunities (this is normal)
2. Risk Manager rejects trades (R:R < 2:1)
3. Limits reached (MAX_POSITION_SIZE, MAX_DAILY_LOSS)
4. Check logs for the reason

### How to increase trading frequency?

AI is specifically tuned to trade only with HIGH probability of profit.
Frequent trading = more fees and risks.

## Performance

System tracks metrics:
- **Win Rate** - percentage of profitable trades
- **Total PnL** - total profit/loss
- **Sharpe Ratio** - efficiency accounting for volatility
- **Average Duration** - average trade duration
- **R:R Ratio** - risk to reward ratio

View via Telegram: `/performance`

## License

MIT License - use freely for personal and commercial purposes.

---

**Happy Trading!** 🚀📈
