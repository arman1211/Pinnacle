import requests
import json
import time
import threading
from datetime import datetime, timezone
from typing import List, Dict, Optional, Set
import os
import hashlib
from pathlib import Path
import logging

class PinnacleLiveScraper:
    def __init__(self, data_dir: str = "live_data"):
        self.base_url = "https://guest.api.arcadia.pinnacle.com/0.1"
        self.session = requests.Session()
        self.data_dir = Path(data_dir)
        self.data_dir.mkdir(exist_ok=True)
        
        # Initialize logging
        self.setup_logging()
        
        # Track previous data for change detection
        self.previous_data = {}
        self.is_running = False
        
        # Headers for requests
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
    
    def setup_logging(self):
        """Setup logging configuration"""
        log_file = self.data_dir / "scraper.log"
        logging.basicConfig(
            level=logging.INFO,
            format='%(asctime)s - %(levelname)s - %(message)s',
            handlers=[
                logging.FileHandler(log_file),
                logging.StreamHandler()
            ]
        )
        self.logger = logging.getLogger(__name__)
    
    def get_timestamp(self) -> str:
        """Get current timestamp in ISO format"""
        return datetime.now(timezone.utc).isoformat()
    
    def _make_request(self, url: str, params: Dict = None) -> Optional[Dict]:
        """Make HTTP request with error handling"""
        try:
            response = self.session.get(url, params=params, timeout=15)
            if response.status_code == 200:
                return response.json()
            else:
                self.logger.warning(f"HTTP {response.status_code} for {url}")
                return None
        except Exception as e:
            self.logger.error(f"Request error for {url}: {e}")
            return None
    
    def fetch_live_matchups(self, sport_id: int = 29) -> List[Dict]:
        """Fetch live matchups"""
        url = f"{self.base_url}/sports/{sport_id}/matchups/live"
        params = {
            'withSpecials': 'false',
            'brandId': '0'
        }
        
        data = self._make_request(url, params)
        if data:
            self.logger.info(f"Fetched {len(data)} live matchups")
            return data
        return []
    
    def fetch_live_markets(self, sport_id: int = 29) -> List[Dict]:
        """Fetch live markets/odds"""
        url = f"{self.base_url}/sports/{sport_id}/markets/live/straight"
        params = {
            'primaryOnly': 'false',
            'withSpecials': 'false'
        }
        
        data = self._make_request(url, params)
        if data:
            self.logger.info(f"Fetched {len(data)} live markets")
            return data
        return []
    
    def structure_live_data(self, matchups: List[Dict], markets: List[Dict]) -> List[Dict]:
        """Structure live data with enhanced information"""
        # Create matchup lookup
        matchup_lookup = {matchup['id']: matchup for matchup in matchups}
        
        # Group markets by matchup
        market_groups = {}
        for market in markets:
            matchup_id = market.get('matchupId')
            if matchup_id not in market_groups:
                market_groups[matchup_id] = []
            market_groups[matchup_id].append(market)
        
        structured_data = []
        timestamp = self.get_timestamp()
        
        for matchup_id, market_list in market_groups.items():
            matchup_data = matchup_lookup.get(matchup_id)
            if not matchup_data:
                continue
            
            # Extract match information
            participants = matchup_data.get('participants', [])
            if len(participants) < 2:
                continue
            
            home_team = participants[0].get('name', 'Unknown')
            away_team = participants[1].get('name', 'Unknown')
            
            # Get live state information
            home_state = participants[0].get('state', {})
            away_state = participants[1].get('state', {})
            match_state = matchup_data.get('state', {})
            
            # Structure the data
            structured = {
                'matchId': matchup_id,
                'slug': self.generate_slug(home_team, away_team),
                'homeTeam': home_team,
                'awayTeam': away_team,
                'startTime': matchup_data.get('startTime'),
                'updatedAt': timestamp,
                'league': {
                    'name': matchup_data.get('league', {}).get('name', 'Unknown'),
                    'group': matchup_data.get('league', {}).get('group', ''),
                    'id': matchup_data.get('league', {}).get('id')
                },
                'sport': {
                    'name': matchup_data.get('league', {}).get('sport', {}).get('name', 'Soccer'),
                    'id': matchup_data.get('league', {}).get('sport', {}).get('id', 29)
                },
                'liveState': {
                    'isLive': matchup_data.get('isLive', False),
                    'status': matchup_data.get('status', 'unknown'),
                    'liveMode': matchup_data.get('liveMode'),
                    'minutes': match_state.get('minutes'),
                    'period': match_state.get('state'),
                    'homeScore': home_state.get('score', 0),
                    'awayScore': away_state.get('score', 0),
                    'homeCorners': home_state.get('corners'),
                    'awayCorners': away_state.get('corners'),
                    'homeYellowCards': home_state.get('yellowCards'),
                    'awayYellowCards': away_state.get('yellowCards'),
                    'homeRedCards': home_state.get('redCards'),
                    'awayRedCards': away_state.get('redCards')
                },
                'odds': self.extract_odds(market_list),
                'markets': {
                    'total': len(market_list),
                    'totalMarketCount': matchup_data.get('totalMarketCount', 0)
                },
                'rotation': matchup_data.get('rotation'),
                'units': matchup_data.get('units', 'Regular')
            }
            
            structured_data.append(structured)
        
        return structured_data
    
    def generate_slug(self, home_team: str, away_team: str) -> str:
        """Generate URL-friendly slug"""
        import re
        def clean_name(name):
            name = re.sub(r'[^\w\s-]', '', name.lower())
            name = re.sub(r'[-\s]+', '-', name)
            return name.strip('-')
        
        home_slug = clean_name(home_team)
        away_slug = clean_name(away_team)
        return f"{home_slug}-vs-{away_slug}"
    
    def extract_odds(self, markets: List[Dict]) -> Dict:
        """Extract and organize odds"""
        odds = {
            'moneyline': {},
            'spread': {},
            'total': {},
            'team_totals': {},
            'lastUpdated': self.get_timestamp()
        }
        
        for market in markets:
            market_type = market.get('type')
            prices = market.get('prices', [])
            
            if market_type == 'moneyline':
                for price in prices:
                    designation = price.get('designation')
                    odds['moneyline'][designation] = {
                        'price': price.get('price'),
                        'version': market.get('version')
                    }
            
            elif market_type == 'spread' and not market.get('isAlternate', False):
                for price in prices:
                    designation = price.get('designation')
                    odds['spread'][designation] = {
                        'price': price.get('price'),
                        'points': price.get('points'),
                        'version': market.get('version')
                    }
            
            elif market_type == 'total' and not market.get('isAlternate', False):
                for price in prices:
                    designation = price.get('designation')
                    odds['total'][designation] = {
                        'price': price.get('price'),
                        'points': price.get('points'),
                        'version': market.get('version')
                    }
            
            elif market_type == 'team_total':
                side = market.get('side', 'unknown')
                if side not in odds['team_totals']:
                    odds['team_totals'][side] = {}
                
                for price in prices:
                    designation = price.get('designation')
                    points = price.get('points', 0)
                    key = f"{designation}_{points}"
                    odds['team_totals'][side][key] = {
                        'price': price.get('price'),
                        'version': market.get('version')
                    }
        
        return odds
    
    def detect_changes(self, new_data: List[Dict]) -> Dict:
        """Detect changes from previous data"""
        changes = {
            'timestamp': self.get_timestamp(),
            'matches_with_changes': [],
            'new_matches': [],
            'removed_matches': [],
            'summary': {
                'total_changes': 0,
                'odds_changes': 0,
                'score_changes': 0,
                'status_changes': 0
            }
        }
        
        # Create lookup for new data
        new_lookup = {match['matchId']: match for match in new_data}
        current_ids = set(new_lookup.keys())
        previous_ids = set(self.previous_data.keys())
        
        # Find new and removed matches
        changes['new_matches'] = list(current_ids - previous_ids)
        changes['removed_matches'] = list(previous_ids - current_ids)
        
        # Check for changes in existing matches
        for match_id in current_ids.intersection(previous_ids):
            new_match = new_lookup[match_id]
            old_match = self.previous_data[match_id]
            
            match_changes = self.compare_matches(old_match, new_match)
            if match_changes['has_changes']:
                changes['matches_with_changes'].append({
                    'matchId': match_id,
                    'homeTeam': new_match['homeTeam'],
                    'awayTeam': new_match['awayTeam'],
                    'changes': match_changes['changes']
                })
                
                # Update summary
                changes['summary']['total_changes'] += 1
                if match_changes['changes'].get('odds'):
                    changes['summary']['odds_changes'] += 1
                if match_changes['changes'].get('score'):
                    changes['summary']['score_changes'] += 1
                if match_changes['changes'].get('status'):
                    changes['summary']['status_changes'] += 1
        
        return changes
    
    def compare_matches(self, old_match: Dict, new_match: Dict) -> Dict:
        """Compare two match objects for changes"""
        changes = {}
        has_changes = False
        
        # Check score changes
        old_home_score = old_match.get('liveState', {}).get('homeScore', 0)
        old_away_score = old_match.get('liveState', {}).get('awayScore', 0)
        new_home_score = new_match.get('liveState', {}).get('homeScore', 0)
        new_away_score = new_match.get('liveState', {}).get('awayScore', 0)
        
        if old_home_score != new_home_score or old_away_score != new_away_score:
            changes['score'] = {
                'old': f"{old_home_score}-{old_away_score}",
                'new': f"{new_home_score}-{new_away_score}"
            }
            has_changes = True
        
        # Check status changes
        old_status = old_match.get('liveState', {}).get('status')
        new_status = new_match.get('liveState', {}).get('status')
        if old_status != new_status:
            changes['status'] = {'old': old_status, 'new': new_status}
            has_changes = True
        
        # Check odds changes (simplified)
        old_moneyline = old_match.get('odds', {}).get('moneyline', {})
        new_moneyline = new_match.get('odds', {}).get('moneyline', {})
        if old_moneyline != new_moneyline:
            changes['odds'] = {
                'type': 'moneyline',
                'old': old_moneyline,
                'new': new_moneyline
            }
            has_changes = True
        
        return {'has_changes': has_changes, 'changes': changes}
    
    def save_data(self, data: List[Dict], changes: Dict = None):
        """Save data to files"""
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        
        # Save current snapshot
        snapshot_file = self.data_dir / f"live_snapshot_{timestamp}.json"
        with open(snapshot_file, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
        
        # Save latest data (overwrite)
        latest_file = self.data_dir / "latest_live_data.json"
        with open(latest_file, 'w', encoding='utf-8') as f:
            json.dump({
                'timestamp': self.get_timestamp(),
                'matches_count': len(data),
                'data': data
            }, f, indent=2, ensure_ascii=False)
        
        # Save changes if provided
        if changes:
            changes_file = self.data_dir / f"changes_{timestamp}.json"
            with open(changes_file, 'w', encoding='utf-8') as f:
                json.dump(changes, f, indent=2, ensure_ascii=False)
            
            # Log significant changes
            if changes['summary']['total_changes'] > 0:
                self.logger.info(f"Changes detected: {changes['summary']}")
        
        self.logger.info(f"Data saved: {len(data)} matches to {snapshot_file.name}")
    
    def scrape_live_once(self, sport_id: int = 29) -> List[Dict]:
        """Perform one scrape of live data"""
        try:
            # Fetch data
            matchups = self.fetch_live_matchups(sport_id)
            markets = self.fetch_live_markets(sport_id)
            
            if not matchups and not markets:
                self.logger.warning("No live data available")
                return []
            
            # Structure data
            structured_data = self.structure_live_data(matchups, markets)
            
            # Detect changes
            changes = self.detect_changes(structured_data)
            
            # Save data (always save, even if no changes)
            self.save_data(structured_data, changes)
            
            # Update previous data for next comparison
            self.previous_data = {match['matchId']: match for match in structured_data}
            
            return structured_data
            
        except Exception as e:
            self.logger.error(f"Error in scrape_live_once: {e}")
            return []
    
    def start_continuous_scraping(self, sport_id: int = 29, interval: int = 30):
        """Start continuous scraping with specified interval"""
        self.is_running = True
        self.logger.info(f"Starting continuous live scraping every {interval} seconds")
        
        def scrape_loop():
            while self.is_running:
                try:
                    self.scrape_live_once(sport_id)
                    time.sleep(interval)
                except KeyboardInterrupt:
                    self.logger.info("Scraping interrupted by user")
                    break
                except Exception as e:
                    self.logger.error(f"Error in scraping loop: {e}")
                    time.sleep(interval)  # Continue after error
        
        # Run in separate thread
        self.scrape_thread = threading.Thread(target=scrape_loop)
        self.scrape_thread.daemon = True
        self.scrape_thread.start()
        
        return self.scrape_thread
    
    def stop_scraping(self):
        """Stop continuous scraping"""
        self.is_running = False
        self.logger.info("Stopping live scraping")
    
    def get_stats(self) -> Dict:
        """Get scraping statistics"""
        data_files = list(self.data_dir.glob("live_snapshot_*.json"))
        changes_files = list(self.data_dir.glob("changes_*.json"))
        
        return {
            'data_directory': str(self.data_dir),
            'total_snapshots': len(data_files),
            'total_change_logs': len(changes_files),
            'latest_file': str(self.data_dir / "latest_live_data.json"),
            'log_file': str(self.data_dir / "scraper.log")
        }


# Example usage and CLI interface
if __name__ == "__main__":
    import argparse
    
    parser = argparse.ArgumentParser(description='Pinnacle Live Odds Scraper')
    parser.add_argument('--sport', type=int, default=29, help='Sport ID (default: 29 for Soccer)')
    parser.add_argument('--interval', type=int, default=30, help='Scraping interval in seconds (default: 30)')
    parser.add_argument('--once', action='store_true', help='Run once instead of continuously')
    parser.add_argument('--data-dir', type=str, default='live_data', help='Data directory (default: live_data)')
    
    args = parser.parse_args()
    
    # Initialize scraper
    scraper = PinnacleLiveScraper(data_dir=args.data_dir)
    
    try:
        if args.once:
            # Run once
            print(f"Running single scrape for sport ID {args.sport}...")
            data = scraper.scrape_live_once(args.sport)
            print(f"Scraped {len(data)} live matches")
            print(f"Stats: {scraper.get_stats()}")
        else:
            # Run continuously
            print(f"Starting continuous scraping for sport ID {args.sport} every {args.interval} seconds...")
            print("Press Ctrl+C to stop")
            
            thread = scraper.start_continuous_scraping(args.sport, args.interval)
            
            try:
                # Keep main thread alive
                while scraper.is_running:
                    time.sleep(1)
            except KeyboardInterrupt:
                print("\nStopping scraper...")
                scraper.stop_scraping()
                thread.join(timeout=5)
                print("Scraper stopped successfully")
                print(f"Final stats: {scraper.get_stats()}")
    
    except Exception as e:
        print(f"Error: {e}")
        scraper.logger.error(f"Fatal error: {e}")