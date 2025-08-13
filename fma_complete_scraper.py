#!/usr/bin/env python3
"""
FMA Complete Scraper (2025) - Production scraper for ALL pages and tracks
- Dynamically discovers total number of pages
- Downloads ALL available MP3s from freemusicarchive.org
- Saves all files in one main folder (not page-wise)
- Comprehensive logging and progress tracking
- Robust error handling and resumption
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
from contextlib import contextmanager

import requests
from playwright.sync_api import sync_playwright

# ========== PRODUCTION CONFIGURATION ==========
BASE_URL = "https://freemusicarchive.org"
DOWNLOAD_DIR = "fma_complete_downloads"  # Single folder for all MP3s
LOG_FILE = "fma_complete_scraper.log"
PROGRESS_FILE = "fma_complete_progress.json"
FAILED_TRACKS_FILE = "fma_failed_tracks.txt"  # Log failed tracks here

# Production settings - FULL SCALE
SECTIONS_TO_SCRAPE = [
    "music/charts/all",           # All-time charts (most tracks)
    # Add more sections if needed:
    # "music/charts/this-week",
    # "music/charts/this-month", 
    # "music/charts/this-year"
]

# Dynamic pagination settings
TRACKS_PER_PAGE = 20  # FMA shows 20 tracks per page
MAX_PAGES_SAFETY_LIMIT = 10000  # Safety limit to prevent infinite loops

# Robust timeout settings
BROWSER_TIMEOUT = 25000  # 25 seconds for page load
CLICK_TIMEOUT = 2000     # 2 seconds per click
BATCH_WAIT = 2          # Wait between click batches
FINAL_WAIT = 4          # Final wait for network requests

# Download settings
MIN_DELAY = 0.3
MAX_DELAY = 1.0
REQUEST_TIMEOUT = 30  # Reduced from 45 seconds
MAX_RETRIES = 3
DOWNLOAD_TIMEOUT = 45  # Maximum 45 seconds per file download (reduced from 120)
STUCK_THRESHOLD = 15   # If no progress for 15 seconds, consider stuck

# Performance settings
BATCH_SIZE = 5          # Click 5 buttons at a time
MAX_BUTTONS = 15        # Don't click more than 15 buttons per page
SAVE_PROGRESS_EVERY = 50  # Save progress every 50 downloads

USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"

HEADERS = {
    "User-Agent": USER_AGENT,
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.5",
    "Connection": "keep-alive",
}

# ============================

os.makedirs(DOWNLOAD_DIR, exist_ok=True)

# Setup comprehensive logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler(LOG_FILE),
        logging.StreamHandler(sys.stdout)
    ]
)
logger = logging.getLogger(__name__)

@contextmanager
def timeout_context(seconds):
    """Signal-based timeout that works even when code blocks"""
    def timeout_handler(signum, frame):
        raise TimeoutError(f"Operation timed out after {seconds} seconds")
    
    # Set up the signal handler
    old_handler = signal.signal(signal.SIGALRM, timeout_handler)
    signal.alarm(seconds)
    
    try:
        yield
    finally:
        # Clean up
        signal.alarm(0)
        signal.signal(signal.SIGALRM, old_handler)

class FMACompleteScraper:
    """Complete FMA scraper for ALL pages and tracks"""
    
    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update(HEADERS)
        self.running = True
        self.stats = {
            'sections_processed': 0,
            'pages_processed': 0,
            'tracks_discovered': 0,
            'tracks_downloaded': 0,
            'tracks_failed': 0,
            'duplicates_skipped': 0
        }
        self.downloaded_tracks = set()  # Track downloaded files to avoid duplicates
        self.failed_tracks = set()      # Track failed downloads
        
        # Setup signal handlers
        signal.signal(signal.SIGINT, self.signal_handler)
        signal.signal(signal.SIGTERM, self.signal_handler)
        
        # Load existing progress
        self.load_progress()
        
        # Clean up progress data to match actual files
        self.cleanup_progress_data()
        
        logger.info("🚀 FMA Complete Scraper initialized")
        
    def signal_handler(self, signum, frame):
        """Handle shutdown signals gracefully"""
        logger.info("🛑 Shutdown signal received. Saving progress...")
        self.running = False
        self.save_progress()
        sys.exit(0)
    
    def log_failed_track(self, track_info, error_reason):
        """Log failed track to separate file"""
        try:
            with open(FAILED_TRACKS_FILE, 'a', encoding='utf-8') as f:
                timestamp = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
                artist = track_info.get('artist', 'Unknown')
                title = track_info.get('title', 'Unknown')
                page = track_info.get('page_num', 'Unknown')
                f.write(f"[{timestamp}] Page {page}: {artist} - {title} | Error: {error_reason}\n")
        except Exception as e:
            logger.warning(f"⚠️ Could not log failed track: {e}")
    
    def cleanup_progress_data(self):
        """Clean up progress data to match actual files on disk"""
        logger.info("🧹 Cleaning up progress data...")
        
        if not os.path.exists(DOWNLOAD_DIR):
            # No download directory, clear all progress
            self.downloaded_tracks.clear()
            self.failed_tracks.clear()
            logger.info("   📁 No download directory found, cleared all progress")
            return
        
        # Get actual files on disk
        actual_files = set()
        try:
            for file in os.listdir(DOWNLOAD_DIR):
                if file.endswith('.mp3'):
                    file_path = os.path.join(DOWNLOAD_DIR, file)
                    if os.path.getsize(file_path) > 10240:  # Valid size
                        # Convert filename back to track key for comparison
                        title = file[:-4]  # Remove .mp3
                        # Create a simple key from filename
                        clean_title = re.sub(r'[^a-zA-Z0-9\s]', '', title.lower())
                        clean_title = re.sub(r'\s+', ' ', clean_title).strip()
                        actual_files.add(f"unknown|{clean_title}")
        except Exception as e:
            logger.warning(f"   ⚠️ Error reading download directory: {e}")
        
        # Clean up downloaded_tracks cache
        original_count = len(self.downloaded_tracks)
        valid_downloaded = set()
        
        for track_key in self.downloaded_tracks:
            # Check if this track key corresponds to an actual file
            if track_key in actual_files:
                valid_downloaded.add(track_key)
        
        self.downloaded_tracks = valid_downloaded
        removed = original_count - len(self.downloaded_tracks)
        
        logger.info(f"   ✅ Cleanup complete:")
        logger.info(f"     • Actual MP3 files on disk: {len(actual_files)}")
        logger.info(f"     • Valid cache entries: {len(self.downloaded_tracks)}")
        logger.info(f"     • Removed invalid entries: {removed}")
        logger.info(f"     • Failed tracks in memory: {len(self.failed_tracks)}")
        
        # Save cleaned progress
        self.save_progress()
    
    def load_progress(self):
        """Load existing progress to resume downloads"""
        try:
            if os.path.exists(PROGRESS_FILE):
                with open(PROGRESS_FILE, 'r') as f:
                    data = json.load(f)
                
                self.downloaded_tracks = set(data.get('downloaded_tracks', []))
                self.failed_tracks = set(data.get('failed_tracks', []))
                self.stats.update(data.get('stats', {}))
                
                logger.info(f"📂 Loaded progress: {len(self.downloaded_tracks)} downloaded, {len(self.failed_tracks)} failed")
        except Exception as e:
            logger.warning(f"⚠️ Could not load progress: {e}")
    
    def save_progress(self):
        """Save current progress"""
        try:
            data = {
                'downloaded_tracks': list(self.downloaded_tracks),
                'failed_tracks': list(self.failed_tracks),
                'stats': self.stats,
                'last_updated': datetime.now().isoformat()
            }
            
            with open(PROGRESS_FILE, 'w') as f:
                json.dump(data, f, indent=2)
                
        except Exception as e:
            logger.error(f"❌ Failed to save progress: {e}")
    
    def get_dynamic_pagination_info(self, section):
        """Use Playwright to get real pagination info from JavaScript-rendered page"""
        logger.info(f"🔍 Getting dynamic pagination for: {section}")
        
        with sync_playwright() as p:
            try:
                browser = p.chromium.launch(headless=True)
                context = browser.new_context(user_agent=USER_AGENT)
                page = context.new_page()
                
                url = f"{BASE_URL}/{section}"
                logger.info(f"   Loading: {url}")
                
                # Load page and wait for content
                page.goto(url, wait_until="domcontentloaded", timeout=BROWSER_TIMEOUT)
                time.sleep(3)  # Wait for JavaScript to render pagination
                
                # Get page content after JavaScript rendering
                content = page.content()
                
                # Look for pagination patterns in the rendered content
                patterns = [
                    r'(\d+)\s*-\s*(\d+)\s*of\s*(\d+)',  # "1 - 20 of 151764"
                    r'1\s*-\s*\d+\s*of\s*(\d+)',       # Extract just the total
                    r'of\s*(\d{4,})',                   # "of 151764" (4+ digits)
                ]
                
                for pattern in patterns:
                    matches = re.findall(pattern, content, re.IGNORECASE)
                    if matches:
                        if len(matches[0]) == 3:  # Full match (start, end, total)
                            total_tracks = int(matches[0][2])
                        else:  # Just total
                            total_tracks = int(matches[0])
                        
                        total_pages = (total_tracks + TRACKS_PER_PAGE - 1) // TRACKS_PER_PAGE
                        
                        # Apply safety limit
                        if total_pages > MAX_PAGES_SAFETY_LIMIT:
                            logger.warning(f"   ⚠️ Pages ({total_pages:,}) exceeds safety limit ({MAX_PAGES_SAFETY_LIMIT:,})")
                            total_pages = MAX_PAGES_SAFETY_LIMIT
                            total_tracks = total_pages * TRACKS_PER_PAGE
                        
                        logger.info(f"   ✅ Found: {total_tracks:,} tracks = {total_pages:,} pages")
                        return total_pages, total_tracks
                
                logger.warning(f"   ⚠️ Could not find pagination info, using fallback")
                return 1000, 20000  # Conservative fallback
                
            except Exception as e:
                logger.error(f"   ❌ Error getting pagination: {e}")
                return 1000, 20000  # Conservative fallback
            
            finally:
                try:
                    browser.close()
                except:
                    pass
    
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
    
    def discover_tracks_from_page(self, page_url, page_num, section):
        """Discover tracks from a single page with robust error handling"""
        if page_num % 100 == 0:  # Progress update every 100 pages
            logger.info(f"🔍 PAGE {page_num}: {page_url}")
        
        discovered_tracks = []
        
        with sync_playwright() as p:
            browser = None
            try:
                # Launch browser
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
                page.goto(page_url, wait_until="domcontentloaded", timeout=BROWSER_TIMEOUT)
                time.sleep(2)  # Wait for JavaScript
                
                # Find and click buttons
                all_buttons = page.query_selector_all('button')
                buttons_to_try = all_buttons[:MAX_BUTTONS]
                
                clicked_count = 0
                for i in range(0, len(buttons_to_try), BATCH_SIZE):
                    if not self.running:
                        break
                        
                    batch = buttons_to_try[i:i+BATCH_SIZE]
                    
                    for button in batch:
                        try:
                            button.click(timeout=CLICK_TIMEOUT)
                            clicked_count += 1
                            time.sleep(0.2)
                        except:
                            continue
                    
                    time.sleep(BATCH_WAIT)
                
                # Final wait
                time.sleep(FINAL_WAIT)
                
                # Process discovered URLs and deduplicate
                unique_tracks = {}
                
                # Process stream URLs first
                for stream_url in stream_urls:
                    track_info = self.extract_track_info_from_stream_url(stream_url)
                    if track_info:
                        track_key = self.create_track_key(track_info)
                        if track_key not in unique_tracks:
                            track_info['page_num'] = page_num
                            track_info['section'] = section
                            track_info['discovery_method'] = 'stream'
                            unique_tracks[track_key] = track_info
                
                # Process direct MP3 URLs
                for mp3_url in mp3_urls:
                    track_info = self.extract_track_info_from_mp3_url(mp3_url)
                    if track_info:
                        track_key = self.create_track_key(track_info)
                        if track_key not in unique_tracks:
                            track_info['page_num'] = page_num
                            track_info['section'] = section
                            track_info['discovery_method'] = 'direct_mp3'
                            unique_tracks[track_key] = track_info
                        else:
                            # Add direct MP3 URL as backup
                            existing_track = unique_tracks[track_key]
                            if 'mp3_url' not in existing_track and 'mp3_url' in track_info:
                                existing_track['mp3_url'] = track_info['mp3_url']
                
                discovered_tracks = list(unique_tracks.values())
                
                # Limit to 20 per page
                if len(discovered_tracks) > 20:
                    discovered_tracks = discovered_tracks[:20]
                
            except Exception as e:
                if page_num % 100 == 0:  # Only log errors for milestone pages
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
        """Convert stream URL to MP3 URL with timeout protection"""
        for attempt in range(MAX_RETRIES):
            try:
                with timeout_context(REQUEST_TIMEOUT):
                    logger.info(f"     🔄 Stream conversion attempt {attempt+1}/{MAX_RETRIES}")
                    response = self.session.get(
                        stream_url,
                        allow_redirects=True,
                        timeout=REQUEST_TIMEOUT
                    )
                    
                    if response.status_code == 200 and '.mp3' in response.url:
                        logger.info(f"     ✅ Stream converted to: {response.url[:80]}...")
                        return response.url
                    else:
                        logger.warning(f"     ⚠️ Invalid response: status={response.status_code}, url={response.url[:50]}...")
                
            except TimeoutError as e:
                logger.warning(f"     ⏰ Stream conversion timeout: {e}")
                if attempt < MAX_RETRIES - 1:
                    time.sleep(1)
            except Exception as e:
                logger.warning(f"     ❌ Stream conversion error: {str(e)[:50]}")
                if attempt < MAX_RETRIES - 1:
                    time.sleep(1)
        
        return None
    
    def download_track(self, track_info):
        """Download a single track with detailed logging and robust error handling"""
        artist = track_info.get('artist', 'Unknown')
        title = track_info.get('title', 'Unknown')
        page_num = track_info.get('page_num', 'Unknown')
        
        # Overall function timeout - max 2 minutes per track (including retries)
        function_start = time.time()
        FUNCTION_TIMEOUT = 120  # 2 minutes total per track
        
        # Log start of download
        logger.info(f"🎵 [{self.stats['tracks_downloaded']+1}] Downloading: {title} (Page {page_num})")
        
        try:
            # Create unique track key for deduplication
            track_key = self.create_track_key(track_info)
            
            # Generate filename - ONLY use track title (as on website)
            logger.info(f"   📝 Generating filename...")
            mp3_filename = self.sanitize_filename(title) + ".mp3"
            mp3_path = os.path.join(DOWNLOAD_DIR, mp3_filename)
            
            logger.info(f"   💾 Target: {mp3_filename}")
            
            # Check if file actually exists (not just in cache)
            if os.path.exists(mp3_path):
                file_size = os.path.getsize(mp3_path)
                if file_size > 10240:  # At least 10KB for valid MP3
                    logger.info(f"   📁 File exists ({file_size/1024:.1f}KB), skipping")
                    self.downloaded_tracks.add(track_key)  # Add to cache
                    return True
                else:
                    logger.warning(f"   🗑️ File exists but too small ({file_size}B), re-downloading")
                    os.remove(mp3_path)
            
            # Check if we've already tried and failed this track
            if track_key in self.failed_tracks:
                logger.info(f"   ⏭️ Previously failed, skipping")
                return False
            
            # Check if we have this in downloaded cache but file is missing
            if track_key in self.downloaded_tracks:
                logger.warning(f"   🔄 Was in cache but file missing, re-downloading")
                self.downloaded_tracks.remove(track_key)  # Remove from cache
            
            # Get MP3 URL with timeout
            logger.info(f"   🔄 Getting MP3 URL...")
            mp3_url = None
            
            try:
                with timeout_context(30):  # 30 second timeout for URL conversion
                    if 'mp3_url' in track_info:
                        mp3_url = track_info['mp3_url']
                        logger.info(f"   ✅ Using direct MP3 URL")
                    else:
                        logger.info(f"   🔄 Converting stream URL...")
                        mp3_url = self.get_mp3_url_from_stream(track_info['stream_url'])
                        if mp3_url:
                            logger.info(f"   ✅ Stream converted successfully")
                        else:
                            logger.warning(f"   ❌ Stream conversion failed")
            except TimeoutError as e:
                error_msg = f"URL conversion timeout: {str(e)[:100]}"
                logger.error(f"   ⏰ {error_msg}")
                self.log_failed_track(track_info, error_msg)
                self.failed_tracks.add(track_key)
                return False
            except Exception as e:
                error_msg = f"URL conversion error: {str(e)[:100]}"
                logger.error(f"   ❌ {error_msg}")
                self.log_failed_track(track_info, error_msg)
                self.failed_tracks.add(track_key)
                return False
                
            if not mp3_url:
                error_msg = "No MP3 URL available"
                logger.error(f"   ❌ {error_msg}")
                self.log_failed_track(track_info, error_msg)
                self.failed_tracks.add(track_key)
                return False
            
            # Download with detailed progress and timeout
            logger.info(f"   ⬇️ Starting download...")
            download_success = False
            
            for attempt in range(MAX_RETRIES):
                # Check function timeout
                if time.time() - function_start > FUNCTION_TIMEOUT:
                    error_msg = f"Function timeout - abandoning after {FUNCTION_TIMEOUT}s"
                    logger.error(f"   ⏰ {error_msg}")
                    self.log_failed_track(track_info, error_msg)
                    self.failed_tracks.add(track_key)
                    return False
                
                try:
                    logger.info(f"   🔄 Download attempt {attempt+1}/{MAX_RETRIES}")
                    
                    # Make request with timeout
                    with timeout_context(REQUEST_TIMEOUT):
                        response = self.session.get(
                            mp3_url,
                            stream=True,
                            timeout=REQUEST_TIMEOUT
                        )
                        response.raise_for_status()
                    
                    # Check content type
                    content_type = response.headers.get('content-type', '')
                    content_length = response.headers.get('content-length', 'unknown')
                    
                    if 'audio' not in content_type.lower() and 'mpeg' not in content_type.lower():
                        logger.warning(f"   ⚠️ Unexpected content type: {content_type}")
                    
                    logger.info(f"   📊 Size: {content_length} bytes, Type: {content_type}")
                    
                    # Download with FORCED timeout protection
                    logger.info(f"   ⬇️ Starting file download (max {DOWNLOAD_TIMEOUT}s)...")
                    with timeout_context(DOWNLOAD_TIMEOUT):
                        bytes_downloaded = 0
                        start_time = time.time()
                        
                        with open(mp3_path, 'wb') as f:
                            for chunk_num, chunk in enumerate(response.iter_content(chunk_size=8192)):
                                if chunk:
                                    f.write(chunk)
                                    bytes_downloaded += len(chunk)
                                    
                                    # Progress every 200 chunks (1.6MB)
                                    if chunk_num > 0 and chunk_num % 200 == 0:
                                        elapsed = time.time() - start_time
                                        speed = bytes_downloaded / elapsed / 1024 if elapsed > 0 else 0
                                        logger.info(f"   📈 Downloaded: {bytes_downloaded/1024/1024:.1f}MB ({speed:.1f}KB/s)")
                    
                    # Verify download
                    final_size = os.path.getsize(mp3_path)
                    if final_size < 10240:  # Less than 10KB is probably not a valid MP3
                        raise Exception(f"Downloaded file too small: {final_size} bytes")
                    
                    elapsed = time.time() - start_time
                    speed = final_size / elapsed / 1024 if elapsed > 0 else 0
                    logger.info(f"   ✅ Download complete: {final_size/1024/1024:.1f}MB in {elapsed:.1f}s ({speed:.1f}KB/s)")
                    
                    # Track speed for adaptive delays
                    self.last_download_speed = speed
                    
                    self.downloaded_tracks.add(track_key)
                    download_success = True
                    break
                    
                except TimeoutError as e:
                    error_msg = f"Forced timeout: {str(e)[:100]}"
                    logger.error(f"   ⏰ {error_msg}")
                    
                    # Clean up partial file
                    if os.path.exists(mp3_path):
                        try:
                            os.remove(mp3_path)
                            logger.info(f"   🗑️ Removed partial file after timeout")
                        except:
                            pass
                    
                    # Don't retry on timeout - move to next track
                    self.log_failed_track(track_info, error_msg)
                    self.failed_tracks.add(track_key)
                    return False
                    
                except Exception as e:
                    error_msg = f"Download attempt {attempt+1} failed: {str(e)[:100]}"
                    logger.warning(f"   ⚠️ {error_msg}")
                    
                    # Clean up partial file
                    if os.path.exists(mp3_path):
                        try:
                            os.remove(mp3_path)
                            logger.info(f"   🗑️ Removed partial file")
                        except:
                            pass
                    
                    # Wait before retry (shorter waits to avoid getting stuck)
                    if attempt < MAX_RETRIES - 1:
                        wait_time = min(1 + attempt, 3)  # Max 3 seconds wait
                        logger.info(f"   ⏳ Waiting {wait_time}s before retry...")
                        time.sleep(wait_time)
                    else:
                        # All attempts failed
                        self.log_failed_track(track_info, error_msg)
                        self.failed_tracks.add(track_key)
            
            if download_success:
                logger.info(f"   🎉 SUCCESS: {title}")
                return True
            else:
                logger.error(f"   ❌ FAILED after {MAX_RETRIES} attempts: {title}")
                return False
            
        except Exception as e:
            error_msg = f"Unexpected error: {str(e)[:100]}"
            logger.error(f"   💥 {error_msg}")
            self.log_failed_track(track_info, error_msg)
            self.failed_tracks.add(track_key) if 'track_key' in locals() else None
            return False
    
    def sanitize_filename(self, s: str):
        """Create safe filename"""
        s = re.sub(r'[\\/*?:"<>|]', "_", s)
        s = re.sub(r'\s+', ' ', s).strip()
        if len(s) > 200:
            s = s[:200]
        return s
    
    def run_complete_scrape(self):
        """Main scraping function - downloads ALL available tracks"""
        logger.info("🚀 FMA COMPLETE SCRAPER")
        logger.info("=" * 80)
        logger.info("🎯 Dynamically discovers ALL pages and downloads ALL MP3s")
        logger.info(f"📁 All files will be saved to: {DOWNLOAD_DIR}/")
        logger.info("=" * 80)
        
        start_time = datetime.now()
        
        for section in SECTIONS_TO_SCRAPE:
            if not self.running:
                break
            
            logger.info(f"\n🔥 PROCESSING SECTION: {section}")
            logger.info("=" * 60)
            
            # Get dynamic pagination
            total_pages, total_tracks = self.get_dynamic_pagination_info(section)
            
            logger.info(f"📊 SECTION INFO:")
            logger.info(f"   • Total pages: {total_pages:,}")
            logger.info(f"   • Estimated tracks: {total_tracks:,}")
            logger.info(f"   • Processing time estimate: {total_pages * 2 / 60:.1f} hours")
            
            # Process all pages
            logger.info(f"\n🔍 Starting page-by-page processing...")
            
            for page_num in range(1, total_pages + 1):
                if not self.running:
                    break
                
                # Generate page URL
                if page_num == 1:
                    page_url = f"{BASE_URL}/{section}"
                else:
                    page_url = f"{BASE_URL}/{section}?page={page_num}"
                
                # Discover tracks
                discovered_tracks = self.discover_tracks_from_page(page_url, page_num, section)
                self.stats['tracks_discovered'] += len(discovered_tracks)
                
                # Download tracks
                page_downloaded = 0
                page_failed = 0
                
                for i, track in enumerate(discovered_tracks):
                    if not self.running:
                        break
                    
                    logger.info(f"\n📀 TRACK {i+1}/{len(discovered_tracks)} (Page {page_num})")
                    logger.info("-" * 50)
                    
                    success = self.download_track(track)
                    
                    if success:
                        self.stats['tracks_downloaded'] += 1
                        page_downloaded += 1
                        logger.info(f"✅ Page progress: {page_downloaded}/{len(discovered_tracks)} downloaded")
                    else:
                        self.stats['tracks_failed'] += 1
                        page_failed += 1
                        logger.warning(f"❌ Page progress: {page_failed}/{len(discovered_tracks)} failed")
                    
                    # Overall progress every 10 downloads
                    if self.stats['tracks_downloaded'] % 10 == 0:
                        total_processed = self.stats['tracks_downloaded'] + self.stats['tracks_failed']
                        success_rate = (self.stats['tracks_downloaded'] / total_processed * 100) if total_processed > 0 else 0
                        logger.info(f"🎯 OVERALL: {self.stats['tracks_downloaded']} downloaded, {self.stats['tracks_failed']} failed ({success_rate:.1f}% success)")
                    
                    # Polite delay - shorter for failed downloads
                    if success:
                        # Adaptive delay based on download speed
                        if hasattr(self, 'last_download_speed'):
                            if self.last_download_speed < 50:  # Less than 50 KB/s = slow
                                delay = random.uniform(MAX_DELAY * 2, MAX_DELAY * 4)  # Longer delay for slow downloads
                                logger.info(f"   😴 Slow download detected, waiting {delay:.1f}s to avoid throttling")
                            else:
                                delay = random.uniform(MIN_DELAY, MAX_DELAY)
                        else:
                            delay = random.uniform(MIN_DELAY, MAX_DELAY)
                        
                        time.sleep(delay)
                    else:
                        time.sleep(0.1)  # Quick delay for failures
                
                # Page summary
                if len(discovered_tracks) > 0:
                    page_success_rate = (page_downloaded / len(discovered_tracks) * 100)
                    logger.info(f"\n📊 PAGE {page_num} SUMMARY:")
                    logger.info(f"   • Discovered: {len(discovered_tracks)} tracks")
                    logger.info(f"   • Downloaded: {page_downloaded} tracks")
                    logger.info(f"   • Failed: {page_failed} tracks")
                    logger.info(f"   • Page success rate: {page_success_rate:.1f}%")
                
                self.stats['pages_processed'] += 1
                
                # Save progress periodically
                if page_num % SAVE_PROGRESS_EVERY == 0:
                    self.save_progress()
                    logger.info(f"   💾 Progress saved at page {page_num}")
            
            self.stats['sections_processed'] += 1
            logger.info(f"✅ SECTION COMPLETE: {section}")
        
        # Final summary
        self.save_progress()
        end_time = datetime.now()
        duration = end_time - start_time
        
        logger.info(f"\n🎉 COMPLETE SCRAPING FINISHED!")
        logger.info("=" * 80)
        logger.info(f"📊 FINAL RESULTS:")
        logger.info(f"   • Sections processed: {self.stats['sections_processed']}")
        logger.info(f"   • Pages processed: {self.stats['pages_processed']:,}")
        logger.info(f"   • Tracks discovered: {self.stats['tracks_discovered']:,}")
        logger.info(f"   • Tracks downloaded: {self.stats['tracks_downloaded']:,}")
        logger.info(f"   • Failed downloads: {self.stats['tracks_failed']:,}")
        logger.info(f"   • Duplicates skipped: {self.stats['duplicates_skipped']:,}")
        
        if self.stats['tracks_downloaded'] + self.stats['tracks_failed'] > 0:
            success_rate = (self.stats['tracks_downloaded'] / (self.stats['tracks_downloaded'] + self.stats['tracks_failed']) * 100)
            logger.info(f"   • Success rate: {success_rate:.1f}%")
        
        logger.info(f"   • Total runtime: {duration}")
        logger.info(f"   • Files saved to: {DOWNLOAD_DIR}/")
        
        # Check final file count
        if os.path.exists(DOWNLOAD_DIR):
            files = [f for f in os.listdir(DOWNLOAD_DIR) if f.endswith('.mp3')]
            total_size = sum(os.path.getsize(os.path.join(DOWNLOAD_DIR, f)) for f in files)
            logger.info(f"   • Final file count: {len(files)} MP3s")
            logger.info(f"   • Total size: {total_size/1024/1024/1024:.1f}GB")

def main():
    """Main entry point"""
    scraper = FMACompleteScraper()
    scraper.run_complete_scrape()

if __name__ == "__main__":
    main() 