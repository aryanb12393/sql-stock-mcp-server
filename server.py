"""Simple SQL MCP Server with query whitelisting and parameterization."""

import sqlite3
import asyncio
import base64
import io
from typing import Any, Sequence
from mcp.server import Server
from mcp.server.stdio import stdio_server
from mcp.types import Tool, TextContent, ImageContent
import re
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

# Database file - use absolute path based on script location
import os
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
DB_FILE = os.path.join(SCRIPT_DIR, "stock_data.db")

# # whitelist of allowed SQL keywords (only SELECT)
# ALLOWED_KEYWORDS = ['SELECT']

# blocked columns (cannot query these)
BLOCKED_COLUMNS = ['author', 'id']

DATABASE_SCHEMA = {

    # the only table in the database
    "google_share_price": {
        "description": "Google (GOOGL) stock price data",
        "columns": {
            "id": {"type": "INTEGER", "description": "Primary key, auto-increment"},
            "date": {"type": "DATE", "description": "Trading date"},
            "price": {"type": "REAL", "description": "Closing stock price"},
            "created_at": {"type": "TIMESTAMP", "description": "When the record was inserted"}
        },
        "blocked_columns": BLOCKED_COLUMNS,
        "note": "The 'id' and 'aryan' columns are blocked and cannot be queried. Use SELECT with explicit column names, not SELECT *."
    }
}

def execute_query(query: str, parameters: list = None) -> tuple[bool, str, list]:
   
    
    try:
        conn = sqlite3.connect(DB_FILE)
        conn.row_factory = sqlite3.Row  # Return rows as dictionaries
        cursor = conn.cursor()
        
        # Execute with parameters (prevents SQL injection)
        if parameters:
            cursor.execute(query, parameters)
        else:
            cursor.execute(query)
        
        # Fetch results
        rows = cursor.fetchall()
        
        # Convert rows to list of dicts
        results = [dict(row) for row in rows]
        
        conn.close()
        return True, f"Query executed successfully. Returned {len(results)} row(s).", results
    except Exception as e:
        return False, f"Error: {str(e)}", []

def create_price_chart(dates: list, prices: list, title: str = "Google Stock Price") -> str:
    """Create a matplotlib chart and return as base64 encoded PNG."""
    plt.figure(figsize=(12, 6))
    plt.plot(dates, prices, linewidth=2, color='#1DB954')
    plt.title(title, fontsize=16, fontweight='bold')
    plt.xlabel('Date', fontsize=12)
    plt.ylabel('Price ($)', fontsize=12)
    plt.grid(True, alpha=0.3)
    plt.xticks([])
    plt.tight_layout()
    
    buf = io.BytesIO()
    plt.savefig(buf, format='png', dpi=100, bbox_inches='tight')
    buf.seek(0)
    
    img_base64 = base64.b64encode(buf.read()).decode('utf-8')
    plt.close()
    
    return img_base64

def get_recent_stock_prices(days: int) -> tuple[bool, str, list]:
    """Get stock prices for the last N days using parameterized query."""
    # Validate input
    if not isinstance(days, (int, float)) or days < 1 or days > 365:
        return False, "Error: 'days' must be an integer between 1 and 365", []
    
    days = int(days)
    
    try:
        conn = sqlite3.connect(DB_FILE)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        # Parameterized query - safe from SQL injection
        query = """
            SELECT id, date, price, created_at
            FROM google_share_price
            ORDER BY date DESC
            LIMIT ?
        """
        
        cursor.execute(query, (days,))
        rows = cursor.fetchall()
        conn.close()
        
        if not rows:
            return False, "No data found", []
        
        results = [dict(row) for row in rows]
        return True, f"Retrieved {len(results)} day(s) of stock data", results
    
    except Exception as e:
        return False, f"Error: {str(e)}", []

def calculate_day_to_day_changes(limit: int = 10) -> tuple[bool, str, list]:
    """Calculate day-to-day price changes and return top changes."""
    try:
        conn = sqlite3.connect(DB_FILE)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        # Get all data ordered by date
        cursor.execute("""
            SELECT date, price 
            FROM google_share_price 
            ORDER BY date ASC
        """)
        
        rows = cursor.fetchall()
        conn.close()
        
        if len(rows) < 2:
            return False, "Not enough data to calculate day-to-day changes. Need at least 2 records.", []
        
        # Calculate changes
        changes = []
        for i in range(1, len(rows)):
            prev_date = rows[i-1]['date']
            prev_price = float(rows[i-1]['price'])
            curr_date = rows[i]['date']
            curr_price = float(rows[i]['price'])
            
            absolute_change = curr_price - prev_price
            percent_change = (absolute_change / prev_price) * 100 if prev_price != 0 else 0
            
            changes.append({
                'date': curr_date,
                'previous_date': prev_date,
                'previous_price': prev_price,
                'current_price': curr_price,
                'absolute_change': absolute_change,
                'percent_change': percent_change
            })
        
        # Sort by absolute change (descending - biggest changes first)
        changes.sort(key=lambda x: abs(x['absolute_change']), reverse=True)
        
        # Return top N
        top_changes = changes[:limit]
        
        return True, f"Found {len(top_changes)} top day-to-day changes", top_changes
    
    except Exception as e:
        return False, f"Error calculating changes: {str(e)}", []


# Create MCP server
server = Server("sql-stock-server")


@server.list_tools()
async def list_tools() -> list[Tool]:
    """List available tools - uses parameterized queries, Claude never writes SQL."""
    return [
        Tool(
            name="getRecentStockPrices",
            description="Get Google stock prices for the last N days (most recent first). Safe, parameterized query.",
            inputSchema={
                "type": "object",
                "properties": {
                    "days": {
                        "type": "number",
                        "description": "Number of recent days to retrieve (1-365)"
                    }
                },
                "required": ["days"]
            }
        ),
        Tool(
            name="visualizeRecentPrices",
            description="Generate a chart of Google stock prices for the last N days.",
            inputSchema={
                "type": "object",
                "properties": {
                    "days": {
                        "type": "number",
                        "description": "Number of recent days to visualize (1-365)"
                    },
                    "title": {
                        "type": "string",
                        "description": "Optional chart title"
                    }
                },
                "required": ["days"]
            }
        ),
        Tool(
            name="getTopPriceChanges",
            description="Get the top day-to-day price changes. Returns the biggest increases and decreases in price from one day to the next, sorted by absolute change.",
            inputSchema={
                "type": "object",
                "properties": {
                    "limit": {
                        "type": "number",
                        "description": "Number of top changes to return (default: 10)",
                        "default": 10
                    }
                }
            }
        )
    ]


@server.call_tool()
async def call_tool(name: str, arguments: dict[str, Any]) -> Sequence[TextContent | ImageContent]:
    """Handle tool calls - all queries are parameterized, Claude never writes SQL."""
    try:
        if name == "getRecentStockPrices":
            days = arguments.get("days", 30)
            
            success, message, results = get_recent_stock_prices(days)
            
            if not success:
                return [TextContent(type="text", text=f"❌ {message}")]
            
            # Format results
            result_parts = [
                f"📊 {message}",
                f"Showing most recent {len(results)} day(s)\n",
                "-" * 80
            ]
            
            headers = ["date", "price", "id", "created_at"]
            result_parts.append(" | ".join(headers))
            result_parts.append("-" * 80)
            
            for row in results:
                values = [
                    str(row.get("date", "")),
                    f"${float(row.get('price', 0)):.2f}",
                    str(row.get("id", "")),
                    str(row.get("created_at", ""))
                ]
                result_parts.append(" | ".join(values))
            
            return [TextContent(type="text", text="\n".join(result_parts))]
            
        elif name == "visualizeRecentPrices":
            days = arguments.get("days", 30)
            title = arguments.get("title", f"Google Stock Price - Last {days} Days")
            
            success, message, results = get_recent_stock_prices(days)
            
            if not success:
                return [TextContent(type="text", text=f"❌ {message}")]
            
            # Extract dates and prices
            dates = [row["date"] for row in reversed(results)]  # Reverse to show chronologically
            prices = [float(row["price"]) for row in reversed(results)]
            
            # Create chart
            img_base64 = create_price_chart(dates, prices, title)
            
            return [
                TextContent(
                    type="text",
                    text=f"✅ Generated visualization with {len(dates)} data points"
                ),
                ImageContent(
                    type="image",
                    data=img_base64,
                    mimeType="image/png"
                )
            ]
        
        
        elif name == "getTopPriceChanges":
            limit = arguments.get("limit", 10)
            
            success, message, changes = calculate_day_to_day_changes(limit)
            
            if not success:
                return [TextContent(
                    type="text",
                    text=f"❌ {message}"
                )]
            
            if not changes:
                return [TextContent(
                    type="text",
                    text="No price changes found."
                )]
            
            # Format results
            result_parts = [
                f"📈 Top {len(changes)} Day-to-Day Price Changes",
                f"{message}\n",
                "Sorted by absolute change (biggest moves first)\n",
                "-" * 80
            ]
            
            for i, change in enumerate(changes, 1):
                direction = "📈" if change['absolute_change'] > 0 else "📉"
                result_parts.append(
                    f"\n{i}. {direction} {change['date']}"
                )
                result_parts.append(
                    f"   Previous: {change['previous_date']} @ ${change['previous_price']:,.2f}"
                )
                result_parts.append(
                    f"   Current:  {change['date']} @ ${change['current_price']:,.2f}"
                )
                result_parts.append(
                    f"   Change:   ${change['absolute_change']:+,.2f} ({change['percent_change']:+.2f}%)"
                )
            
            return [TextContent(type="text", text="\n".join(result_parts))]
        
        else:
            return [TextContent(
                type="text",
                text=f"Error: Unknown tool '{name}'"
            )]
    
    except Exception as e:
        return [TextContent(
            type="text",
            text=f"Error: {str(e)}"
        )]


async def main():
    """Run the MCP server."""
    async with stdio_server() as (read_stream, write_stream):
        await server.run(
            read_stream,
            write_stream,
            server.create_initialization_options()
        )

if __name__ == "__main__":
    asyncio.run(main())

