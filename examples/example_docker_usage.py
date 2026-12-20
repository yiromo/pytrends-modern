#!/usr/bin/env python3
"""
Example: Using pytrends-modern in Docker containers

Runs anonymously with headless=True and persistent_context=False, so it needs
no display server, Google login or saved profile.

See examples/README.md for the container build and run commands.
"""

import asyncio
from pytrends_modern import AsyncTrendReq, BrowserConfig


async def main():
    """Example async usage in Docker container"""
    
    # Configure for Docker environment
    config = BrowserConfig(
        headless=True,
        persistent_context=False,
        humanize=True,
        os='linux',
        geoip=True
    )

    print("🐳 Running pytrends-modern in Docker container...")

    async with AsyncTrendReq(browser_config=config) as pytrends:
        pytrends.kw_list = ["Docker"]
        
        # Get interest over time
        print("\n📊 Fetching interest_over_time...")
        df = await pytrends.interest_over_time()
        print(f"✓ Got {len(df)} rows")
        print(df.head())
        
        # Get interest by region
        print("\n🌍 Fetching interest_by_region...")
        df_region = await pytrends.interest_by_region()
        print(f"✓ Got {len(df_region)} rows")
        print(df_region.head())
    
    print("\n✅ Complete!")


if __name__ == "__main__":
    asyncio.run(main())
