"""Seed the google_share_price table with data from Yahoo Finance."""

import sqlite3
import yfinance as yf
from datetime import datetime, timedelta

# Database file
DB_FILE = "stock_data.db"

def create_table():
    """Create the google_share_price table if it doesn't exist."""
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS google_share_price (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            date DATE NOT NULL,
            price REAL NOT NULL,
            author TEXT NOT NULL DEFAULT 'aryan',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    
    conn.commit()
    conn.close()
    print("✅ Table created successfully")

def seed_data():
    """Fetch Google stock data from Yahoo Finance and insert into database."""
    # Google's ticker symbol is GOOGL
    ticker = yf.Ticker("GOOGL")
    
    # Get historical data year-to-date (from January 1st of current year to today)
    end_date = datetime.now()
    start_date = datetime(end_date.year, 1, 1)  # January 1st of current year
    
    print(f"Fetching Google stock data from {start_date.date()} to {end_date.date()} (YTD)...")
    hist = ticker.history(start=start_date, end=end_date)
    
    if hist.empty:
        print("❌ No data retrieved from Yahoo Finance")
        return
    
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    
    # Clear existing data (optional - comment out if you want to keep old data)
    cursor.execute("DELETE FROM google_share_price")
    
    # Insert data
    inserted = 0
    for date, row in hist.iterrows():
        # Use closing price
        price = float(row['Close'])
        date_str = date.strftime('%Y-%m-%d')
        
        cursor.execute("""
            INSERT INTO google_share_price (date, price, author)
            VALUES (?, ?, ?)
        """, (date_str, price, 'aryan'))
        inserted += 1
    
    conn.commit()
    conn.close()
    
    print(f"✅ Successfully inserted {inserted} records")
    
    # Show sample data
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    cursor.execute("SELECT COUNT(*) FROM google_share_price")
    count = cursor.fetchone()[0]
    cursor.execute("SELECT date, price, author FROM google_share_price ORDER BY date DESC LIMIT 5")
    samples = cursor.fetchall()
    conn.close()
    
    print(f"\n📊 Total records in database: {count}")
    print("\n📋 Sample data (latest 5 records):")
    print("Date       | Price      | Author")
    print("-" * 35)
    for date, price, author in samples:
        print(f"{date} | ${price:,.2f} | {author}")

if __name__ == "__main__":
    print("🚀 Starting database seeding...\n")
    create_table()
    seed_data()
    print("\n✨ Done!")

