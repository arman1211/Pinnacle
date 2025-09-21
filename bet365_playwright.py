import asyncio
import re
import json
from playwright.async_api import async_playwright, Error, WebSocket
from typing import Dict
import time

# --- 1. The Parser (Same as before) ---
def parse_message(message: str):
    """
    Parses the proprietary WebSocket message format into a structured dictionary.
    """
    try:
        # The pipe '|' character separates the Topic ID from the payload
        parts = message.split('|')
        if len(parts) < 2:
            return None

        # The Topic ID is the "address" for the data update
        # We remove the unreadable control characters
        topic_id = re.sub(r'[^\w\d\-=_\^\.]', '', parts[0])
        payload = parts[1]

        # This dictionary will hold the structured data
        update_data = {}

        # Regex to find all key-value pairs separated by semicolons
        pairs = re.findall(r'(\w+)=([^;]+);', payload)
        for key, value in pairs:
            update_data[key] = value

        if not update_data:
            return None

        return {"topic": topic_id, "update": update_data}
    except Exception:
        # Ignore messages that don't fit the expected format
        return None

# --- 2. In-Memory Data Store ---
# This dictionary will hold the current state of all received data.
live_data_store: Dict[str, dict] = {}


# --- 3. The Main Logic ---
async def main():
    """
    Launches a browser, navigates to the site to establish a session,
    and intercepts WebSocket messages, saving the data periodically.
    """
    async with async_playwright() as p:
        print("Launching browser...")
        browser = await p.chromium.launch(headless=False)
        page = await browser.new_page()

        print("Setting up WebSocket listener...")
        page.on("websocket", lambda ws: asyncio.ensure_future(handle_websocket_frames(ws)))

        output_filepath = "live_odds_data.json"
        save_interval_seconds = 10
        asyncio.create_task(save_periodically(output_filepath, save_interval_seconds))

        try:
            print("Navigating to the website to trigger the connection...")
            await page.goto("https://www.bet365.com/", timeout=90000)
            
            print(f"\n--- Listening for live data and saving to '{output_filepath}' every {save_interval_seconds} seconds. Press CTRL+C to stop. ---")
            while True:
                await asyncio.sleep(1)

        except Error as e:
            print(f"A Playwright error occurred: {e}")
        except KeyboardInterrupt:
            print("\nScript stopped by user.")
        finally:
            print("Closing browser...")
            await browser.close()


async def handle_websocket_frames(websocket: WebSocket):
    """
    This function is called whenever a WebSocket connection is made.
    It attaches listeners for incoming messages and connection closure.
    """
    if "premws-pt2.365lpodds.com" in websocket.url:
        print(f"\n+++ WebSocket connection to {websocket.url} established! +++\n")

        websocket.on("framereceived", lambda payload: update_data_store(payload))
        websocket.on("close", lambda: print("\n--- WebSocket connection closed. ---\n"))


def update_data_store(payload: str):
    """
    Callback function to parse each message and update the in-memory data store.
    """
    messages = payload.split('')
    for message in messages:
        if not message:
            continue
        
        parsed_data = parse_message(message)
        if parsed_data:
            topic = parsed_data.get("topic")
            if topic:
                if topic not in live_data_store:
                    live_data_store[topic] = {}
                live_data_store[topic].update(parsed_data.get("update", {}))
                live_data_store[topic]['last_updated'] = time.time()


async def save_periodically(filepath: str, interval: int):
    """
    Saves the content of the live_data_store to a JSON file at regular intervals.
    """
    while True:
        await asyncio.sleep(interval)
        print(f"\n💾 Saving {len(live_data_store)} records to {filepath}...")
        try:
            with open(filepath, 'w', encoding='utf-8') as f:
                json.dump(live_data_store, f, indent=4)
            print("✅ Save complete.")
        except Exception as e:
            print(f"❌ Error saving to file: {e}")


# --- 4. Run the Application ---
if __name__ == "__main__":
    asyncio.run(main())

