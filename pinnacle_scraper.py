import requests
import json
from datetime import datetime
from typing import List, Dict, Optional
import re
import time
import random

class PinnacleScraper:
    def __init__(self):
        self.base_url = "https://guest.api.arcadia.pinnacle.com/0.1"
        self.session = requests.Session()
        self.headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            'Accept': 'application/json, text/plain, */*',
            'Accept-Language': 'en-US,en;q=0.9',
            'Accept-Encoding': 'gzip, deflate, br',
            'Connection': 'keep-alive',
            'Sec-Ch-Ua': '"Not_A Brand";v="8", "Chromium";v="120", "Google Chrome";v="120"',
            'Sec-Ch-Ua-Mobile': '?0',
            'Sec-Ch-Ua-Platform': '"Windows"',
            'Sec-Fetch-Dest': 'empty',
            'Sec-Fetch-Mode': 'cors',
            'Sec-Fetch-Site': 'cross-site',
            'Referer': 'https://www.pinnacle.com/',
            'Origin': 'https://www.pinnacle.com'
        }
        self.session.headers.update(self.headers)
        
    def generate_slug(self, home_team: str, away_team: str) -> str:
        """Generate a URL-friendly slug from team names"""
        def clean_name(name):
            # Remove special characters and convert to lowercase
            name = re.sub(r'[^\w\s-]', '', name.lower())
            # Replace spaces and multiple hyphens with single hyphen
            name = re.sub(r'[-\s]+', '-', name)
            return name.strip('-')
        
        home_slug = clean_name(home_team)
        away_slug = clean_name(away_team)
        return f"{home_slug}-vs-{away_slug}"
    
    def extract_team_names_from_markets(self, markets_data: List[Dict]) -> tuple:
        """Extract team names from market data when matchup data is not available"""
        # This is a fallback method - ideally we get team names from matchup endpoint
        return "Team 1", "Team 2"
    
    def _make_request(self, url: str, params: Dict = None, max_retries: int = 3) -> Optional[Dict]:
        """Make HTTP request with retries and better error handling"""
        for attempt in range(max_retries):
            try:
                # Add random delay to avoid rate limiting
                if attempt > 0:
                    time.sleep(random.uniform(1, 3))
                
                response = self.session.get(url, params=params, timeout=30)
                
                if response.status_code == 200:
                    return response.json()
                elif response.status_code == 401:
                    print(f"Authentication error (401). Trying to refresh session...")
                    self._refresh_session()
                    continue
                elif response.status_code == 403:
                    print(f"Access forbidden (403). May need VPN or different approach.")
                    return None
                elif response.status_code == 429:
                    print(f"Rate limited (429). Waiting longer...")
                    time.sleep(random.uniform(5, 10))
                    continue
                else:
                    print(f"HTTP {response.status_code}: {response.text}")
                    
            except requests.exceptions.RequestException as e:
                print(f"Request error on attempt {attempt + 1}: {e}")
                if attempt == max_retries - 1:
                    return None
                time.sleep(random.uniform(2, 5))
        
        return None
    
    def _refresh_session(self):
        """Refresh session by visiting main site first"""
        try:
            # Visit main site first to get cookies
            main_response = self.session.get('https://www.pinnacle.com', timeout=10)
            if main_response.status_code == 200:
                print("Session refreshed successfully")
            else:
                print(f"Failed to refresh session: {main_response.status_code}")
        except Exception as e:
            print(f"Error refreshing session: {e}")

    def scrape_highlighted_markets(self, sport_id: int = 29) -> List[Dict]:
        """Scrape highlighted markets for a sport"""
        print(f"Attempting to scrape highlighted markets for sport {sport_id}...")
        
        # First try to refresh session
        self._refresh_session()
        
        url = f"{self.base_url}/sports/{sport_id}/markets/highlighted/straight"
        params = {
            'primaryOnly': 'false',
            'brandId': '0'
        }
        
        markets = self._make_request(url, params)
        if not markets:
            print("Failed to get markets data. Trying alternative approach...")
            return self._try_alternative_approach(sport_id)
        
        print(f"Successfully retrieved {len(markets)} market entries")
        
        # Group markets by matchupId
        matchup_groups = {}
        for market in markets:
            matchup_id = market.get('matchupId')
            if matchup_id not in matchup_groups:
                matchup_groups[matchup_id] = []
            matchup_groups[matchup_id].append(market)
        
        structured_data = []
        
        # For each matchup, get detailed info and structure the data
        for i, (matchup_id, market_list) in enumerate(matchup_groups.items(), 1):
            print(f"Processing match {i}/{len(matchup_groups)}: {matchup_id}")
            matchup_data = self.get_matchup_details(matchup_id)
            if matchup_data:
                structured_match = self.structure_match_data(matchup_data, market_list)
                if structured_match:
                    structured_data.append(structured_match)
            
            # Small delay between requests
            time.sleep(random.uniform(0.5, 1.5))
        
        return structured_data
    
    def _try_alternative_approach(self, sport_id: int) -> List[Dict]:
        """Try alternative endpoints if main one fails"""
        print("Trying alternative approaches...")
        
        # Try different endpoints that might work
        alternative_urls = [
            f"{self.base_url}/sports/{sport_id}/leagues",
            f"{self.base_url}/sports/{sport_id}/matchups",
        ]
        
        for url in alternative_urls:
            print(f"Trying: {url}")
            data = self._make_request(url)
            if data:
                print(f"Alternative endpoint successful: {url}")
                # You can process this data differently based on the endpoint
                return []  # Return empty for now, but you can adapt based on response
        
        print("All alternative approaches failed")
        return []
    
    def get_matchup_details(self, matchup_id: int) -> Optional[Dict]:
        """Get detailed matchup information"""
        url = f"{self.base_url}/matchups/{matchup_id}/related"
        data = self._make_request(url)
        
        # Return the main matchup (usually the first one)
        if data and len(data) > 0:
            return data[0]
        return None
    
    def get_matchup_markets(self, matchup_id: int) -> List[Dict]:
        """Get all straight markets for a specific matchup"""
        url = f"{self.base_url}/matchups/{matchup_id}/markets/related/straight"
        data = self._make_request(url)
        return data if data else []
    
    def structure_match_data(self, matchup_data: Dict, markets: List[Dict]) -> Optional[Dict]:
        """Structure match data into the desired format"""
        try:
            # Extract team names
            participants = matchup_data.get('participants', [])
            if len(participants) < 2:
                return None
            
            home_team = participants[0].get('name', 'Unknown')
            away_team = participants[1].get('name', 'Unknown')
            
            # Extract odds for different bet types
            odds = self.extract_odds(markets)
            
            # Structure the data
            structured = {
                'matchId': matchup_data.get('id'),
                'slug': self.generate_slug(home_team, away_team),
                'homeTeam': home_team,
                'awayTeam': away_team,
                'startTime': matchup_data.get('startTime'),
                'league': {
                    'name': matchup_data.get('league', {}).get('name', 'Unknown League'),
                    'group': matchup_data.get('league', {}).get('group', ''),
                    'id': matchup_data.get('league', {}).get('id')
                },
                'sport': {
                    'name': matchup_data.get('league', {}).get('sport', {}).get('name', 'Unknown Sport'),
                    'id': matchup_data.get('league', {}).get('sport', {}).get('id')
                },
                'odds': odds,
                'status': matchup_data.get('status', 'unknown'),
                'isLive': matchup_data.get('isLive', False),
                'rotation': matchup_data.get('rotation'),
                'cutoffTime': self.get_earliest_cutoff(markets)
            }
            
            return structured
            
        except Exception as e:
            print(f"Error structuring match data: {e}")
            return None
    
    def extract_odds(self, markets: List[Dict]) -> Dict:
        """Extract and organize odds from markets data"""
        odds = {
            'moneyline': {},
            'spread': {},
            'total': {},
            'team_totals': {}
        }
        
        for market in markets:
            market_type = market.get('type')
            prices = market.get('prices', [])
            
            if market_type == 'moneyline':
                for price in prices:
                    designation = price.get('designation')
                    odds['moneyline'][designation] = price.get('price')
            
            elif market_type == 'spread' and not market.get('isAlternate', False):
                for price in prices:
                    designation = price.get('designation')
                    odds['spread'][designation] = {
                        'price': price.get('price'),
                        'points': price.get('points')
                    }
            
            elif market_type == 'total' and not market.get('isAlternate', False):
                for price in prices:
                    designation = price.get('designation')
                    odds['total'][designation] = {
                        'price': price.get('price'),
                        'points': price.get('points')
                    }
            
            elif market_type == 'team_total':
                side = market.get('side', 'unknown')
                if side not in odds['team_totals']:
                    odds['team_totals'][side] = {}
                
                for price in prices:
                    designation = price.get('designation')
                    points = price.get('points')
                    key = f"{designation}_{points}"
                    odds['team_totals'][side][key] = price.get('price')
        
        return odds
    
    def get_earliest_cutoff(self, markets: List[Dict]) -> Optional[str]:
        """Get the earliest cutoff time from markets"""
        cutoff_times = []
        for market in markets:
            cutoff = market.get('cutoffAt')
            if cutoff:
                cutoff_times.append(cutoff)
        
        return min(cutoff_times) if cutoff_times else None
    
    def scrape_all_data(self, sport_id: int = 29) -> List[Dict]:
        """Main method to scrape and structure all data"""
        print(f"Scraping data for sport ID: {sport_id}")
        structured_data = self.scrape_highlighted_markets(sport_id)
        print(f"Successfully scraped {len(structured_data)} matches")
        return structured_data
    
    def save_to_json(self, data: List[Dict], filename: str = 'pinnacle_data.json'):
        """Save structured data to JSON file"""
        with open(filename, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
        print(f"Data saved to {filename}")
    
    def print_summary(self, data: List[Dict]):
        """Print a summary of scraped data"""
        print(f"\n=== SCRAPING SUMMARY ===")
        print(f"Total matches: {len(data)}")
        
        leagues = set()
        sports = set()
        
        for match in data:
            leagues.add(match['league']['name'])
            sports.add(match['sport']['name'])
        
        print(f"Unique leagues: {len(leagues)}")
        print(f"Unique sports: {len(sports)}")
        
        print(f"\nSample match:")
        if data:
            sample = data[0]
            print(f"  {sample['homeTeam']} vs {sample['awayTeam']}")
            print(f"  League: {sample['league']['name']}")
            print(f"  Sport: {sample['sport']['name']}")
            print(f"  Start Time: {sample['startTime']}")
            print(f"  Match ID: {sample['matchId']}")
            print(f"  Slug: {sample['slug']}")
            if sample['odds']['moneyline']:
                print(f"  Moneyline: {sample['odds']['moneyline']}")


    def test_api_access(self) -> bool:
        """Test if we can access the API"""
        print("Testing API access...")
        
        # Try different endpoints to see what works
        test_endpoints = [
            f"{self.base_url}/sports",
            f"{self.base_url}/sports/29",
            f"{self.base_url}/sports/29/leagues",
        ]
        
        for endpoint in test_endpoints:
            print(f"Testing: {endpoint}")
            data = self._make_request(endpoint)
            if data:
                print(f"✓ Success: {endpoint}")
                print(f"Response type: {type(data)}, length: {len(data) if isinstance(data, (list, dict)) else 'N/A'}")
                return True
            else:
                print(f"✗ Failed: {endpoint}")
        
        return False

# Example usage with better error handling
if __name__ == "__main__":
    scraper = PinnacleScraper()
    
    # Test API access first
    if not scraper.test_api_access():
        print("\n❌ API access test failed. This could be due to:")
        print("1. IP-based restrictions (try using a VPN)")
        print("2. Need for authentication tokens")
        print("3. Changed API endpoints")
        print("4. Geolocation blocking")
        print("\nTrying to scrape anyway...")
    
    # Scrape soccer data (sport ID 29)
    soccer_data = scraper.scrape_all_data(sport_id=29)
    
    # Print summary
    scraper.print_summary(soccer_data)
    
    # Save to JSON file
    scraper.save_to_json(soccer_data, 'soccer_betting_data.json')
    
    if not soccer_data:
        print("\n🔍 Troubleshooting suggestions:")
        print("1. Try running with a VPN from a different country")
        print("2. Check if Pinnacle has changed their API")
        print("3. Look for authentication requirements")
        print("4. Try different sport IDs: Basketball (4), Tennis (33), etc.")