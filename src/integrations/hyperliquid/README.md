# HyperLiquid Integration

Official Python SDK integration for HyperLiquid exchange.

## Overview

This integration uses the **official hyperliquid-python-sdk** with an async wrapper for seamless integration with the FastAPI application.

### Key Features

✅ **Official SDK** - Uses `hyperliquid-python-sdk` (no manual EIP-712 signing!)
✅ **Agent Wallet** - Secure trading without withdrawal permissions
✅ **Async Interface** - All methods are async-compatible
✅ **Rate Limiting** - Built-in rate limiting (2 req/s default)
✅ **Auto Rounding** - Automatic price/size rounding per coin
✅ **Caching** - Metadata caching for performance
✅ **Singleton Pattern** - Single client instance across application

## Quick Start

### 1. Configuration

Add to `.env`:
```bash
HYPERLIQUID_AGENT_KEY=0x...  # Created via UI
HYPERLIQUID_NETWORK=testnet  # or mainnet
```

### 2. Usage

```python
from src.integrations.hyperliquid import get_hyperliquid_client

# Get singleton client
client = get_hyperliquid_client()

# Get market data
mids = await client.get_all_mids()
print(f"BTC price: ${mids['BTC']}")

# Place order
result = await client.place_order(
    coin="BTC",
    is_buy=True,
    size=0.01,
    price=45000.0
)

# Market order
result = await client.place_market_order(
    coin="ETH",
    is_buy=True,
    size=0.1
)

# Close position
result = await client.market_close(coin="BTC")
```

## Complete Documentation

See [HYPERLIQUID_SDK_GUIDE.md](../../../docs/HYPERLIQUID_SDK_GUIDE.md) for complete API reference and examples.
