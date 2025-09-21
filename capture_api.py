import json
import traceback
from playwright.sync_api import sync_playwright, Error as PlaywrightError

def capture_filtered_json_responses():
    """
    Visits Pinnacle highlights page, captures JSON responses only from Arcadia API endpoints,
    saves up to 20 results to a file.
    """
    all_responses = []
    output_filename = "pinnacle_api_responses.json"
    max_responses = 20  # limit

    # Define which endpoints we care about
    allowed_patterns = [
        "guest.api.arcadia.pinnacle.com/0.1/sports/29/matchups/highlighted",
        "guest.api.arcadia.pinnacle.com/0.1/sports/29/leagues",
        "guest.api.arcadia.pinnacle.com/0.1/sports/29/markets/highlighted/straight",
        "guest.api.arcadia.pinnacle.com/0.1/matchups/",
    ]

    def url_matches(url: str) -> bool:
        return any(pattern in url for pattern in allowed_patterns)

    def save_partial_results():
        """Save whatever has been captured so far."""
        if all_responses:
            try:
                with open(output_filename, "w", encoding="utf-8") as f:
                    json.dump(all_responses, f, ensure_ascii=False, indent=4)
                print(
                    f"\n💾 Results saved to '{output_filename}' "
                    f"({len(all_responses)} responses)."
                )
            except Exception as e:
                print(f"⚠️ Failed to save results: {e}")

    def handle_response(response):
        """Capture JSON only if URL matches our filters."""
        try:
            if len(all_responses) >= max_responses:
                return

            content_type = response.headers.get("content-type", "")
            if "application/json" in content_type and response.ok:
                if url_matches(response.url):
                    try:
                        data = response.json()
                        all_responses.append({"url": response.url, "data": data})
                        print(f"✅ Captured JSON from: {response.url}")

                        if len(all_responses) >= max_responses:
                            print(f"🎯 Limit of {max_responses} reached. Closing browser...")
                            response.request.frame.page.context.browser.close()

                    except Exception as parse_err:
                        print(f"⚠️ Could not parse JSON from {response.url}: {parse_err}")
        except Exception as handler_err:
            print(f"⚠️ Error handling response: {handler_err}")

    try:
        with sync_playwright() as p:
            try:
                browser = p.chromium.launch(headless=False)
                page = browser.new_page()
                page.on("response", handle_response)
                print("🚀 Navigating to Pinnacle highlights page and listening for API calls...")
                page.goto(
                    "https://www.pinnacle.com/en/soccer/matchups/highlights/",
                    wait_until="networkidle",
                    timeout=60000,
                )
                # Allow extra time for API calls to load
                page.wait_for_timeout(8000)
                browser.close()
            except PlaywrightError as pw_err:
                print(f"❌ Playwright error: {pw_err}")
                traceback.print_exc()
            except Exception as e:
                print(f"❌ Unexpected error during page operations: {e}")
                traceback.print_exc()
    except Exception as e:
        print(f"❌ Failed to start Playwright: {e}")
        traceback.print_exc()
    finally:
        save_partial_results()

if __name__ == "__main__":
    capture_filtered_json_responses()
