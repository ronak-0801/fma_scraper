#!/usr/bin/env python3
"""
FMA Page-wise Scraper - Downloads tracks from 2 pages with proper error handling
Saves tracks in separate folders per page with detailed logging
"""

import os
import time
import json
import random
import re
import logging
from datetime import datetime
import signal
import sys

import requests
from playwright.sync_api import sync_playwright

# ========== CONFIGURATION ==========
BASE_URL = "https://freemusicarchive.org"
DOWNLOAD_DIR = "fma_pagewise_downloads"
LOG_FILE = "fma_pagewise_scraper.log"

# Page settings
TEST_PAGES = 2  # Download 2 pages for testing
TEST_SECTION = "music/charts/all"  # All-time charts

# Robust timeout settings
BROWSER_TIMEOUT = 20000  # 20 seconds for page load
CLICK_TIMEOUT = 3000     # 3 seconds per click (short to avoid getting stuck)
BATCH_WAIT = 2          # Wait between click batches
FINAL_WAIT = 3          # Final wait for network requests

# Download settings
MIN_DELAY = 0.5
MAX_DELAY = 1.5
REQUEST_TIMEOUT = 30
MAX_RETRIES = 3

# Performance settings
BATCH_SIZE = 5          # Click 5 buttons at a time
MAX_BUTTONS = 25        # Don't click more than 25 buttons per page

USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"

HEADERS = {
    "User-Agent": USER_AGENT,
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.5",
    "Connection": "keep-alive",
}

# ============================

os.makedirs(DOWNLOAD_DIR, exist_ok=True)

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler(LOG_FILE),
        logging.StreamHandler(sys.stdout)
    ]
)
logger = logging.getLogger(__name__)

class FMAPagewiseScraper:
    """Page-wise FMA scraper with robust error handling"""
    
    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update(HEADERS)
        self.running = True
        self.stats = {
            'pages_processed': 0,
            'tracks_discovered': 0,
            'tracks_downloaded': 0,
            'tracks_failed': 0
        }
        
        # Setup signal handlers
        signal.signal(signal.SIGINT, self.signal_handler)
        signal.signal(signal.SIGTERM, self.signal_handler)
        
        logger.info("🚀 FMA Pagewise Scraper initialized")
        
    def signal_handler(self, signum, frame):
        """Handle shutdown signals gracefully"""
        logger.info("🛑 Shutdown signal received")
        self.running = False
        sys.exit(0)
    
    def create_page_folder(self, page_num):
        """Create folder for page downloads"""
        page_folder = os.path.join(DOWNLOAD_DIR, f"page_{page_num}")
        os.makedirs(page_folder, exist_ok=True)
        return page_folder
    
    def create_track_key(self, track_info):
        """Create a unique key for track deduplication"""
        title = track_info.get('title', '').lower().strip()
        artist = track_info.get('artist', '').lower().strip()
        
        # Clean up title for better matching
        title = re.sub(r'[^a-zA-Z0-9\s]', '', title)
        title = re.sub(r'\s+', ' ', title).strip()
        
        # Clean up artist
        artist = re.sub(r'[^a-zA-Z0-9\s]', '', artist)
        artist = re.sub(r'\s+', ' ', artist).strip()
        
        # Create unique key
        if artist and artist != "unknown artist":
            return f"{artist}|{title}"
        else:
            return f"unknown|{title}"
    
    def discover_tracks_from_page(self, page_url, page_num):
        """Discover tracks from a single page with robust error handling"""
        logger.info(f"🔍 PAGE {page_num}: Starting discovery")
        logger.info(f"   URL: {page_url}")
        
        discovered_tracks = []
        
        with sync_playwright() as p:
            browser = None
            try:
                # Launch browser
                logger.info(f"   🌐 Launching browser...")
                browser = p.chromium.launch(
                    headless=True,
                    args=['--no-sandbox', '--disable-dev-shm-usage']
                )
                page = browser.new_page()
                
                # Track network requests
                stream_urls = set()
                mp3_urls = set()
                
                def handle_request(request):
                    url = request.url
                    if '/track/' in url and '/stream/' in url:
                        stream_urls.add(url)
                    elif '.mp3' in url and 'files.freemusicarchive.org' in url:
                        mp3_urls.add(url)
                
                page.on('request', handle_request)
                
                # Load page
                logger.info(f"   📄 Loading page...")
                page.goto(page_url, wait_until="domcontentloaded", timeout=BROWSER_TIMEOUT)
                time.sleep(3)  # Wait for JavaScript
                
                # Find buttons
                logger.info(f"   🎮 Finding play buttons...")
                all_buttons = page.query_selector_all('button')
                logger.info(f"   📊 Found {len(all_buttons)} total buttons")
                
                # Limit buttons to avoid getting stuck
                buttons_to_try = all_buttons[:MAX_BUTTONS]
                
                # Click buttons in batches with error handling
                clicked_count = 0
                timeout_count = 0
                
                for i in range(0, len(buttons_to_try), BATCH_SIZE):
                    if not self.running:
                        break
                        
                    batch = buttons_to_try[i:i+BATCH_SIZE]
                    batch_num = i // BATCH_SIZE + 1
                    total_batches = (len(buttons_to_try) - 1) // BATCH_SIZE + 1
                    
                    logger.info(f"   🔄 Batch {batch_num}/{total_batches}: trying {len(batch)} buttons")
                    
                    for j, button in enumerate(batch):
                        try:
                            button.click(timeout=CLICK_TIMEOUT)
                            clicked_count += 1
                            time.sleep(0.3)  # Small delay between clicks
                        except Exception as e:
                            timeout_count += 1
                            # Don't log every timeout - just count them
                            continue
                    
                    # Wait for network requests after each batch
                    time.sleep(BATCH_WAIT)
                
                # Final wait for any remaining requests
                logger.info(f"   ⏳ Final wait for network requests...")
                time.sleep(FINAL_WAIT)
                
                # Log results
                logger.info(f"   📊 Click Results:")
                logger.info(f"      • Buttons clicked: {clicked_count}")
                logger.info(f"      • Timeouts (normal): {timeout_count}")
                logger.info(f"      • Stream URLs found: {len(stream_urls)}")
                logger.info(f"      • Direct MP3s found: {len(mp3_urls)}")
                
                # Process discovered URLs and deduplicate
                logger.info(f"   🔄 Processing discovered URLs...")
                
                unique_tracks = {}  # Use dict to avoid duplicates
                
                # Process stream URLs first (they're more reliable)
                for stream_url in stream_urls:
                    track_info = self.extract_track_info_from_stream_url(stream_url)
                    if track_info:
                        track_key = self.create_track_key(track_info)
                        if track_key not in unique_tracks:
                            track_info['page_num'] = page_num
                            track_info['discovery_method'] = 'stream'
                            unique_tracks[track_key] = track_info
                            logger.info(f"     ✅ Stream track: {track_info['title']}")
                        else:
                            logger.info(f"     🔄 Duplicate stream track: {track_info['title']}")
                
                # Process direct MP3 URLs (only add if not already found)
                for mp3_url in mp3_urls:
                    track_info = self.extract_track_info_from_mp3_url(mp3_url)
                    if track_info:
                        track_key = self.create_track_key(track_info)
                        if track_key not in unique_tracks:
                            track_info['page_num'] = page_num
                            track_info['discovery_method'] = 'direct_mp3'
                            unique_tracks[track_key] = track_info
                            logger.info(f"     ✅ Direct MP3 track: {track_info['title']}")
                        else:
                            # If we already have this track from stream, add the direct MP3 URL as backup
                            existing_track = unique_tracks[track_key]
                            if 'mp3_url' not in existing_track and 'mp3_url' in track_info:
                                existing_track['mp3_url'] = track_info['mp3_url']
                                logger.info(f"     🔄 Added MP3 URL to existing track: {track_info['title']}")
                            else:
                                logger.info(f"     🔄 Duplicate MP3 track: {track_info['title']}")
                
                # Convert to list and limit to 20 tracks per page (FMA standard)
                discovered_tracks = list(unique_tracks.values())
                
                # Limit to 20 tracks per page (FMA shows 20 per page)
                if len(discovered_tracks) > 20:
                    logger.warning(f"   ⚠️ Found {len(discovered_tracks)} tracks, limiting to 20 per page")
                    discovered_tracks = discovered_tracks[:20]
                
                logger.info(f"   ✅ PAGE {page_num} DISCOVERY COMPLETE: {len(discovered_tracks)} unique tracks")
                logger.info(f"     • Stream URLs found: {len(stream_urls)}")
                logger.info(f"     • Direct MP3s found: {len(mp3_urls)}")
                logger.info(f"     • Unique tracks after deduplication: {len(discovered_tracks)}")
                logger.info(f"     • Expected tracks per page: 20")
                
                if len(discovered_tracks) < 20:
                    missing = 20 - len(discovered_tracks)
                    logger.warning(f"     ⚠️ Missing {missing} tracks - some may not be playable/discoverable")
                elif len(discovered_tracks) == 20:
                    logger.info(f"     ✅ Perfect! Found exactly 20 tracks as expected")
                
                # Show track discovery breakdown
                stream_count = sum(1 for t in discovered_tracks if t.get('discovery_method') == 'stream')
                direct_count = sum(1 for t in discovered_tracks if t.get('discovery_method') == 'direct_mp3')
                logger.info(f"     • Tracks from stream URLs: {stream_count}")
                logger.info(f"     • Tracks from direct MP3s: {direct_count}")
                
            except Exception as e:
                logger.error(f"   ❌ Browser error on page {page_num}: {e}")
            
            finally:
                if browser:
                    try:
                        browser.close()
                    except:
                        pass
        
        return discovered_tracks
    
    def extract_track_info_from_stream_url(self, stream_url):
        """Extract track info from stream URL"""
        try:
            match = re.search(r'/track/([^/]+)/stream/', stream_url)
            if match:
                track_slug = match.group(1)
                track_title = track_slug.replace('-', ' ').replace('_', ' ')
                track_title = re.sub(r'\s+', ' ', track_title).strip().title()
                
                return {
                    'title': track_title,
                    'artist': "Unknown Artist",
                    'stream_url': stream_url,
                    'source': 'stream_discovery'
                }
        except:
            pass
        return None
    
    def extract_track_info_from_mp3_url(self, mp3_url):
        """Extract track info from direct MP3 URL"""
        try:
            parts = mp3_url.split('/')
            if len(parts) >= 7:
                artist = parts[-3].replace('_', ' ').title()
                track_file = parts[-1]
                track_name = track_file.replace('.mp3', '').split(' - ')[-1]
                track_name = re.sub(r'^\d+_?', '', track_name)
                track_name = track_name.replace('_', ' ').title()
                
                return {
                    'title': track_name,
                    'artist': artist,
                    'mp3_url': mp3_url,
                    'source': 'direct_mp3'
                }
        except:
            pass
        return None
    
    def get_mp3_url_from_stream(self, stream_url):
        """Convert stream URL to MP3 URL with detailed logging"""
        logger.info(f"   🔄 Converting stream URL: {stream_url}")
        
        for attempt in range(MAX_RETRIES):
            try:
                logger.info(f"   📡 Stream conversion attempt {attempt+1}/{MAX_RETRIES}...")
                
                response = self.session.get(
                    stream_url,
                    allow_redirects=True,
                    timeout=REQUEST_TIMEOUT
                )
                
                logger.info(f"   📊 Stream response: {response.status_code}")
                logger.info(f"   🔗 Final URL: {response.url}")
                
                if response.status_code == 200 and '.mp3' in response.url:
                    logger.info(f"   ✅ Stream converted successfully to: {response.url.split('/')[-1]}")
                    return response.url
                else:
                    logger.warning(f"   ❌ Stream conversion failed - Status: {response.status_code}, URL: {response.url}")
                
            except Exception as e:
                logger.error(f"   ❌ Stream conversion attempt {attempt+1} error: {str(e)[:100]}")
                if attempt < MAX_RETRIES - 1:
                    wait_time = 2 ** attempt
                    logger.info(f"   ⏳ Waiting {wait_time} seconds before retry...")
                    time.sleep(wait_time)
        
        logger.error(f"   ❌ All stream conversion attempts failed for: {stream_url}")
        return None
    
    def download_track(self, track_info, page_folder):
        """Download a single track with detailed logging"""
        logger.info(f"   📥 Starting download: {track_info['title']}")
        
        try:
            # Get MP3 URL
            logger.info(f"   🔄 Getting MP3 URL...")
            if 'mp3_url' in track_info:
                mp3_url = track_info['mp3_url']
                logger.info(f"   ✅ Using direct MP3 URL: {mp3_url.split('/')[-1]}")
            else:
                logger.info(f"   🔄 Converting stream URL to MP3...")
                logger.info(f"   📡 Stream URL: {track_info['stream_url']}")
                mp3_url = self.get_mp3_url_from_stream(track_info['stream_url'])
                if mp3_url:
                    logger.info(f"   ✅ Converted to MP3: {mp3_url.split('/')[-1]}")
                else:
                    logger.warning(f"   ❌ Stream conversion failed")
                
            if not mp3_url:
                logger.error(f"   ❌ No MP3 URL available for: {track_info['title']}")
                return False
            
            # Generate filename
            logger.info(f"   📝 Generating filename...")
            artist = track_info.get('artist', '')
            title = track_info.get('title', 'Unknown')
            
            if artist and artist != "Unknown Artist":
                filename_base = self.sanitize_filename(f"{artist} - {title}")
            else:
                filename_base = self.sanitize_filename(title)
            
            mp3_filename = filename_base + ".mp3"
            mp3_path = os.path.join(page_folder, mp3_filename)
            
            logger.info(f"   💾 Target file: {mp3_filename}")
            
            # Skip if exists
            if os.path.exists(mp3_path):
                file_size = os.path.getsize(mp3_path)
                logger.info(f"   📁 File already exists ({file_size} bytes), skipping")
                return True
            
            # Download with detailed logging
            logger.info(f"   ⬇️ Starting download from: {mp3_url}")
            for attempt in range(MAX_RETRIES):
                try:
                    logger.info(f"   🔄 Download attempt {attempt+1}/{MAX_RETRIES}...")
                    
                    # Start the request
                    logger.info(f"   📡 Making HTTP request...")
                    response = self.session.get(
                        mp3_url,
                        stream=True,
                        timeout=REQUEST_TIMEOUT
                    )
                    response.raise_for_status()
                    
                    # Check content
                    content_length = response.headers.get('content-length', 'unknown')
                    content_type = response.headers.get('content-type', 'unknown')
                    logger.info(f"   📊 Response: {response.status_code}, Size: {content_length}, Type: {content_type}")
                    
                    # Start writing file
                    logger.info(f"   💾 Writing to file: {mp3_path}")
                    bytes_downloaded = 0
                    with open(mp3_path, 'wb') as f:
                        for chunk_num, chunk in enumerate(response.iter_content(chunk_size=8192)):
                            if chunk:
                                f.write(chunk)
                                bytes_downloaded += len(chunk)
                                
                                # Progress every 100 chunks (about 800KB)
                                if chunk_num % 100 == 0 and chunk_num > 0:
                                    logger.info(f"   📈 Downloaded: {bytes_downloaded/1024/1024:.1f}MB")
                    
                    final_size = os.path.getsize(mp3_path)
                    logger.info(f"   ✅ Download complete: {final_size/1024/1024:.1f}MB")
                    return True
                    
                except Exception as e:
                    logger.error(f"   ❌ Download attempt {attempt+1} failed: {str(e)[:100]}")
                    if os.path.exists(mp3_path):
                        logger.info(f"   🗑️ Removing partial file")
                        os.remove(mp3_path)
                    
                    if attempt < MAX_RETRIES - 1:
                        wait_time = 2 ** attempt
                        logger.info(f"   ⏳ Waiting {wait_time} seconds before retry...")
                        time.sleep(wait_time)
            
            logger.error(f"   ❌ All {MAX_RETRIES} download attempts failed for: {track_info['title']}")
            return False
            
        except Exception as e:
            logger.error(f"   💥 Unexpected error downloading {track_info['title']}: {str(e)[:100]}")
            return False
    
    def sanitize_filename(self, s: str):
        """Create safe filename"""
        s = re.sub(r'[\\/*?:"<>|]', "_", s)
        s = re.sub(r'\s+', ' ', s).strip()
        if len(s) > 150:
            s = s[:150]
        return s
    
    def run_pagewise_scrape(self):
        """Main scraping function"""
        logger.info("🚀 FMA PAGEWISE SCRAPER")
        logger.info("=" * 60)
        logger.info(f"📄 Processing {TEST_PAGES} pages from {TEST_SECTION}")
        logger.info(f"📁 Downloads will be saved page-wise to: {DOWNLOAD_DIR}/")
        logger.info("=" * 60)
        
        start_time = datetime.now()
        
        # Process each page
        for page_num in range(1, TEST_PAGES + 1):
            if not self.running:
                break
            
            logger.info(f"\n🔥 PROCESSING PAGE {page_num}/{TEST_PAGES}")
            logger.info("=" * 40)
            
            # Generate URL
            if page_num == 1:
                page_url = f"{BASE_URL}/{TEST_SECTION}"
            else:
                page_url = f"{BASE_URL}/{TEST_SECTION}?page={page_num}"
            
            # Create page folder
            page_folder = self.create_page_folder(page_num)
            logger.info(f"📁 Page folder: {page_folder}")
            
            # Discover tracks
            discovered_tracks = self.discover_tracks_from_page(page_url, page_num)
            self.stats['tracks_discovered'] += len(discovered_tracks)
            
            if not discovered_tracks:
                logger.warning(f"⚠️ No tracks found on page {page_num}")
                continue
            
            # Download tracks
            logger.info(f"📥 DOWNLOADING {len(discovered_tracks)} TRACKS")
            logger.info("-" * 30)
            
            page_downloaded = 0
            page_failed = 0
            
            for i, track in enumerate(discovered_tracks):
                if not self.running:
                    break
                
                logger.info(f"🎧 [{i+1}/{len(discovered_tracks)}] {track['title']}")
                
                success = self.download_track(track, page_folder)
                
                if success:
                    page_downloaded += 1
                    self.stats['tracks_downloaded'] += 1
                    logger.info(f"   ✅ Downloaded")
                else:
                    page_failed += 1
                    self.stats['tracks_failed'] += 1
                    logger.info(f"   ❌ Failed")
                
                # Polite delay
                time.sleep(random.uniform(MIN_DELAY, MAX_DELAY))
            
            # Page summary
            success_rate = (page_downloaded / (page_downloaded + page_failed) * 100) if (page_downloaded + page_failed) > 0 else 0
            logger.info(f"\n📊 PAGE {page_num} COMPLETE:")
            logger.info(f"   • Discovered: {len(discovered_tracks)} tracks")
            logger.info(f"   • Downloaded: {page_downloaded} tracks")
            logger.info(f"   • Failed: {page_failed} tracks")
            logger.info(f"   • Success rate: {success_rate:.1f}%")
            
            self.stats['pages_processed'] += 1
        
        # Final summary
        end_time = datetime.now()
        duration = end_time - start_time
        
        logger.info(f"\n🎉 PAGEWISE SCRAPING COMPLETE!")
        logger.info("=" * 60)
        logger.info(f"📊 FINAL RESULTS:")
        logger.info(f"   • Pages processed: {self.stats['pages_processed']}")
        logger.info(f"   • Tracks discovered: {self.stats['tracks_discovered']}")
        logger.info(f"   • Tracks downloaded: {self.stats['tracks_downloaded']}")
        logger.info(f"   • Failed downloads: {self.stats['tracks_failed']}")
        
        if self.stats['tracks_downloaded'] + self.stats['tracks_failed'] > 0:
            overall_success = (self.stats['tracks_downloaded'] / (self.stats['tracks_downloaded'] + self.stats['tracks_failed']) * 100)
            logger.info(f"   • Overall success rate: {overall_success:.1f}%")
        
        logger.info(f"   • Total runtime: {duration}")
        
        # Show downloaded files
        logger.info(f"\n📂 DOWNLOADED FILES BY PAGE:")
        for page_num in range(1, TEST_PAGES + 1):
            page_folder = os.path.join(DOWNLOAD_DIR, f"page_{page_num}")
            if os.path.exists(page_folder):
                files = [f for f in os.listdir(page_folder) if f.endswith('.mp3')]
                total_size = sum(os.path.getsize(os.path.join(page_folder, f)) for f in files)
                logger.info(f"   📄 Page {page_num}: {len(files)} files ({total_size/1024/1024:.1f}MB)")
                
                # Show first few filenames
                for file in files[:3]:
                    logger.info(f"      • {file}")
                if len(files) > 3:
                    logger.info(f"      • ... and {len(files) - 3} more")

def main():
    """Main entry point"""
    scraper = FMAPagewiseScraper()
    scraper.run_pagewise_scrape()

if __name__ == "__main__":
    main() 