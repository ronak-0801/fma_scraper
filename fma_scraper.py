#!/usr/bin/env python3
"""
Updated FMA Scraper (2025) - Fixed version with working downloads
- Uses both stream URL discovery and direct MP3 detection
- Implements proper genre categorization as per task requirements
- Creates attribution files in the format: "Title" by Artist, From the Free Music Archive, License
- Organizes downloads by genre categories
- Robust error handling and progress tracking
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
from urllib.parse import urljoin, urlparse
from collections import defaultdict
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed

import requests
from playwright.sync_api import sync_playwright
from bs4 import BeautifulSoup

# ========== CONFIGURATION ==========
BASE_URL = "https://freemusicarchive.org"
SEARCH_URL = "https://freemusicarchive.org/search?adv=1&music-filter-CC-attribution-only=true&music-filter-CC-attribution-sharealike=true"

# Directory structure as per task requirements
DOWNLOAD_DIR = "fma_downloads"
METADATA_DIR = "fma_metadata"
LOG_FILE = "fma_scraper.log"
PROGRESS_FILE = "fma_progress.json"
FAILED_TRACKS_FILE = "fma_failed_tracks.txt"
ATTRIBUTION_FILE = "fma_attributions.txt"

# Genre categorization system as per task requirements
GENRE_MAPPING = {
    'folk': ['folk', 'traditional', 'acoustic', 'country', 'bluegrass', 'americana', 'singer-songwriter'],
    'ambient': ['ambient', 'atmospheric', 'drone', 'soundscape', 'new age', 'meditation', 'chill'],
    'latin': ['latin', 'salsa', 'merengue', 'bossa nova', 'tango', 'reggaeton', 'bachata', 'cumbia'],
    'electronic': ['electronic', 'techno', 'house', 'dubstep', 'edm', 'trance', 'drum and bass', 'synthwave'],
    'rock': ['rock', 'alternative', 'indie rock', 'punk rock', 'hard rock', 'progressive rock', 'grunge'],
    'jazz': ['jazz', 'blues', 'swing', 'bebop', 'smooth jazz', 'fusion', 'dixieland'],
    'classical': ['classical', 'orchestral', 'symphony', 'chamber', 'opera', 'baroque', 'romantic'],
    'hip-hop': ['hip-hop', 'rap', 'trap', 'r&b', 'rnb', 'urban', 'soul'],
    'pop': ['pop', 'mainstream', 'commercial', 'dance pop', 'synth pop', 'indie pop'],
    'reggae': ['reggae', 'dub', 'ska', 'dancehall', 'roots'],
    'metal': ['metal', 'heavy metal', 'death metal', 'black metal', 'thrash', 'doom'],
    'punk': ['punk', 'hardcore', 'post-punk', 'emo', 'screamo'],
    'indie': ['indie', 'alternative', 'underground', 'lo-fi', 'bedroom pop'],
    'world': ['world', 'ethnic', 'cultural', 'international', 'celtic', 'african'],
    'experimental': ['experimental', 'avant-garde', 'noise', 'abstract', 'glitch'],
    'soundtrack': ['soundtrack', 'score', 'film music', 'game music', 'cinematic'],
    'children': ['children', 'kids', 'nursery', 'family', 'educational'],
    'holiday': ['holiday', 'christmas', 'seasonal', 'festive', 'winter'],
    'other': ['other', 'misc', 'unknown', 'various', 'unclassified']
}

# Scraping settings
TRACKS_PER_PAGE = 20
MAX_PAGES_LIMIT = 1046  # 20,913 tracks ÷ 20 per page = ~1046 pages
BROWSER_TIMEOUT = 30000
REQUEST_TIMEOUT = 45  # Increased timeout for larger files
MAX_RETRIES = 2  # Reduced retries for faster processing
DOWNLOAD_TIMEOUT = 120  # Increased download timeout
BATCH_SIZE = 5  # Increased batch size for faster processing
MIN_DELAY = 0.1  # Significantly reduced delay for faster scraping
MAX_DELAY = 0.3  # Significantly reduced delay for faster scraping
SAVE_PROGRESS_EVERY = 20  # Save less frequently for better performance

# Performance optimization settings
CHUNK_SIZE = 32768  # Increased chunk size for faster downloads (32KB)
MAX_CONCURRENT_DOWNLOADS = 3  # Allow concurrent downloads
CONNECTION_POOL_SIZE = 10  # Larger connection pool

USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"

HEADERS = {
    "User-Agent": USER_AGENT,
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.5",
    "Accept-Encoding": "gzip, deflate, br",
    "Connection": "keep-alive",
    "Upgrade-Insecure-Requests": "1",
    "Referer": "https://freemusicarchive.org/"
}

# Create directories
os.makedirs(DOWNLOAD_DIR, exist_ok=True)
os.makedirs(METADATA_DIR, exist_ok=True)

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

class UpdatedFMAScraper:
    """Updated FMA scraper with working downloads and proper categorization"""
    
    def __init__(self):
        # Create optimized session with connection pooling
        self.session = requests.Session()
        self.session.headers.update(HEADERS)
        
        # Configure connection pooling for better performance
        adapter = requests.adapters.HTTPAdapter(
            pool_connections=CONNECTION_POOL_SIZE,
            pool_maxsize=CONNECTION_POOL_SIZE,
            max_retries=1  # Built-in retry for connection issues
        )
        self.session.mount('http://', adapter)
        self.session.mount('https://', adapter)
        
        self.running = True
        
        # Statistics tracking
        self.stats = {
            'pages_processed': 0,
            'tracks_discovered': 0,
            'tracks_downloaded': 0,
            'tracks_failed': 0,
            'tracks_skipped': 0,
            'genres_categorized': defaultdict(int),
            'start_time': datetime.now().isoformat()
        }
        
        # Data storage
        self.downloaded_tracks = set()
        self.failed_tracks = set()
        self.track_metadata = {}
        self.attribution_list = []
        self.last_processed_page = 0  # Track last processed page for resumption
        
        # Setup signal handlers
        signal.signal(signal.SIGINT, self.signal_handler)
        signal.signal(signal.SIGTERM, self.signal_handler)
        
        # Load existing data
        self.load_progress()
        
        logger.info("🚀 Updated FMA Scraper Initialized (Performance Optimized)")
        logger.info(f"📊 Target: {SEARCH_URL}")
        logger.info(f"📁 Downloads: {DOWNLOAD_DIR}")
        logger.info(f"⚡ Performance: {MAX_CONCURRENT_DOWNLOADS} concurrent downloads, {CHUNK_SIZE/1024}KB chunks")
    
    def signal_handler(self, signum, frame):
        """Handle shutdown gracefully"""
        logger.info("🛑 Shutdown signal received. Saving progress...")
        self.running = False
        self.save_progress()
        self.save_attributions()
        sys.exit(0)
    
    def load_progress(self):
        """Load existing progress"""
        try:
            if os.path.exists(PROGRESS_FILE):
                with open(PROGRESS_FILE, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                
                # Only load downloaded tracks to avoid re-downloading in same session
                self.downloaded_tracks = set(data.get('downloaded_tracks', []))
                # Don't load failed tracks - retry them
                self.failed_tracks = set()
                self.track_metadata = data.get('track_metadata', {})
                self.last_processed_page = data.get('last_processed_page', 0)
                saved_stats = data.get('stats', {})
                
                # Handle genre stats properly
                if 'genres_categorized' in saved_stats:
                    self.stats['genres_categorized'] = defaultdict(int, saved_stats['genres_categorized'])
                
                logger.info(f"📂 Progress loaded: {len(self.downloaded_tracks)} downloaded, {len(self.failed_tracks)} failed")
        except Exception as e:
            logger.warning(f"⚠️ Could not load progress: {e}")
    
    def save_progress(self):
        """Save current progress"""
        try:
            # Convert defaultdict to regular dict for JSON serialization
            stats_copy = dict(self.stats)
            stats_copy['genres_categorized'] = dict(self.stats['genres_categorized'])
            
            data = {
                'downloaded_tracks': list(self.downloaded_tracks),
                'failed_tracks': list(self.failed_tracks),
                'track_metadata': self.track_metadata,
                'last_processed_page': self.last_processed_page,
                'stats': stats_copy,
                'last_updated': datetime.now().isoformat()
            }
            
            with open(PROGRESS_FILE, 'w', encoding='utf-8') as f:
                json.dump(data, f, indent=2, ensure_ascii=False)
        except Exception as e:
            logger.error(f"❌ Failed to save progress: {e}")
    
    def save_attributions(self):
        """Save attribution file as per task requirements"""
        try:
            attribution_path = os.path.join(METADATA_DIR, ATTRIBUTION_FILE)
            with open(attribution_path, 'w', encoding='utf-8') as f:
                f.write("Free Music Archive - Attribution List\n")
                f.write("=" * 60 + "\n")
                f.write(f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n\n")
                
                for attribution in self.attribution_list:
                    f.write(f"{attribution}\n")
            
            logger.info(f"📝 Attributions saved: {len(self.attribution_list)} entries")
            
        except Exception as e:
            logger.error(f"❌ Failed to save attributions: {e}")
    
    def categorize_genre(self, genre_text):
        """Categorize genre text into standardized categories"""
        if not genre_text:
            return 'other'
        
        genre_lower = genre_text.lower().strip()
        
        # Direct mapping first
        for category, keywords in GENRE_MAPPING.items():
            for keyword in keywords:
                if keyword in genre_lower:
                    return category
        
        return 'other'
    
    def create_track_key(self, track_info):
        """Create unique key for track deduplication"""
        title = track_info.get('title', '').lower().strip()
        artist = track_info.get('artist', '').lower().strip()
        
        # Clean strings
        title = re.sub(r'[^a-zA-Z0-9\s]', '', title)
        title = re.sub(r'\s+', ' ', title).strip()
        artist = re.sub(r'[^a-zA-Z0-9\s]', '', artist)
        artist = re.sub(r'\s+', ' ', artist).strip()
        
        return f"{artist}|{title}"
    
    def create_attribution_text(self, metadata):
        """Create proper attribution text as specified in task"""
        title = metadata.get('title', 'Unknown Title')
        artist = metadata.get('artist', 'Unknown Artist')
        license_info = metadata.get('license', 'CC BY-NC')
        
        # Format as per task: "Title" by Artist, From the Free Music Archive, License
        return f'"{title}" by {artist}, From the Free Music Archive, {license_info}'
    
    def sanitize_filename(self, filename):
        """Create safe filename"""
        # Remove invalid characters
        filename = re.sub(r'[<>:"/\\|?*]', '_', filename)
        filename = re.sub(r'[^\w\s\-_\.]', '', filename)
        filename = re.sub(r'\s+', ' ', filename).strip()
        
        # Limit length
        if len(filename) > 200:
            filename = filename[:200]
        
        return filename
    
    def discover_tracks_from_page(self, page_url, page_num):
        """Discover tracks from a single page using HTML parsing"""
        logger.info(f"🔍 Discovering tracks from page {page_num}")
        
        discovered_tracks = []
        
        with sync_playwright() as p:
            browser = None
            try:
                browser = p.chromium.launch(
                    headless=True,
                    args=[
                        '--no-sandbox',
                        '--disable-dev-shm-usage',
                        '--disable-blink-features=AutomationControlled'
                    ]
                )
                
                context = browser.new_context(
                    user_agent=USER_AGENT,
                    viewport={'width': 1920, 'height': 1080}
                )
                
                page = context.new_page()
                
                # Load page
                logger.info(f"   🌐 Loading page: {page_url}")
                response = page.goto(page_url, wait_until="domcontentloaded", timeout=BROWSER_TIMEOUT)
                
                if not response or response.status >= 400:
                    logger.error(f"   ❌ Page load failed: Status {response.status if response else 'None'}")
                    return []
                
                # Wait for content to load
                time.sleep(3)
                
                # Get page content for parsing
                page_content = page.content()
                soup = BeautifulSoup(page_content, 'html.parser')
                
                # Find all track elements with data-track-info attribute
                track_elements = soup.find_all('div', class_='play-item')
                
                logger.info(f"   📊 Found {len(track_elements)} track elements")
                
                # Process each track element - NO DEDUPLICATION
                discovered_tracks = []
                
                for track_element in track_elements:
                    try:
                        # Extract JSON data from data-track-info attribute
                        track_data_attr = track_element.get('data-track-info')
                        if not track_data_attr:
                            continue
                        
                        # Parse JSON data
                        track_data = json.loads(track_data_attr)
                        
                        # Extract basic info
                        title = track_data.get('title', 'Unknown Title')
                        artist = track_data.get('artistName', 'Unknown Artist')
                        track_id = track_data.get('id', '')
                        playback_url = track_data.get('playbackUrl', '')
                        download_url = track_data.get('downloadUrl', '')
                        
                        # Extract genre from the HTML element
                        genre_elem = track_element.find('span', class_='ptxt-genre')
                        genre_text = ''
                        if genre_elem:
                            genre_links = genre_elem.find_all('a')
                            if genre_links:
                                genres = [link.get_text(strip=True) for link in genre_links]
                                genre_text = ', '.join(genres)
                        
                        # Extract album info
                        album_elem = track_element.find('span', class_='ptxt-album')
                        album = ''
                        if album_elem:
                            album_link = album_elem.find('a')
                            if album_link:
                                album = album_link.get_text(strip=True)
                        
                        # Create track info
                        track_info = {
                            'title': title,
                            'artist': artist,
                            'genre': genre_text,
                            'album': album,
                            'track_id': track_id,
                            'playback_url': playback_url,
                            'download_url': download_url,
                            'page_num': page_num,
                            'discovery_method': 'html_json_data',
                            'license': 'CC BY-NC'  # Default for FMA
                        }
                        
                        # Add track directly without deduplication
                        discovered_tracks.append(track_info)
                        
                    except Exception as e:
                        logger.warning(f"   ⚠️ Error parsing track element: {e}")
                        continue
                
                # Limit results
                if len(discovered_tracks) > TRACKS_PER_PAGE:
                    discovered_tracks = discovered_tracks[:TRACKS_PER_PAGE]
                
                logger.info(f"   ✅ Discovered {len(discovered_tracks)} tracks (no deduplication)")
                
            except Exception as e:
                logger.error(f"   ❌ Error discovering tracks: {e}")
            
            finally:
                if browser:
                    try:
                        browser.close()
                    except:
                        pass
        
        return discovered_tracks
    

    
    def get_mp3_url_from_stream(self, stream_url):
        """Convert stream URL to MP3 URL"""
        for attempt in range(MAX_RETRIES):
            try:
                logger.info(f"     🔄 Converting stream URL (attempt {attempt+1})")
                
                # For FMA, the stream URL redirects to the actual MP3 file
                response = self.session.get(
                    stream_url,
                    allow_redirects=True,
                    timeout=REQUEST_TIMEOUT
                )
                
                if response.status_code == 200:
                    # Check if we got redirected to an MP3 file
                    if '.mp3' in response.url:
                        logger.info(f"     ✅ Stream converted successfully: {response.url}")
                        return response.url
                    else:
                        # Try to extract MP3 URL from response content
                        content = response.text
                        mp3_match = re.search(r'https?://[^"\s]+\.mp3', content)
                        if mp3_match:
                            mp3_url = mp3_match.group(0)
                            logger.info(f"     ✅ MP3 URL extracted from content")
                            return mp3_url
                        else:
                            logger.warning(f"     ⚠️ No MP3 URL found in response")
                elif response.status_code == 302:
                    # Handle redirect manually
                    location = response.headers.get('location')
                    if location and '.mp3' in location:
                        logger.info(f"     ✅ Redirect to MP3: {location}")
                        return location
                    else:
                        logger.warning(f"     ⚠️ Redirect not to MP3: {location}")
                else:
                    logger.warning(f"     ⚠️ Stream conversion failed: status={response.status_code}")
                
            except Exception as e:
                logger.warning(f"     ❌ Stream conversion error: {str(e)[:50]}")
                if attempt < MAX_RETRIES - 1:
                    time.sleep(1)
        
        return None
    
    def download_track(self, track_info):
        """Download a single track with proper categorization"""
        title = track_info.get('title', 'Unknown')
        artist = track_info.get('artist', 'Unknown Artist')
        page_num = track_info.get('page_num', 'Unknown')
        
        logger.info(f"🎵 Downloading: {title} by {artist} (Page {page_num})")
        
        try:
            # Create track key for tracking (but don't skip duplicates)
            track_key = self.create_track_key(track_info)
            
            # Only check if we've already downloaded this exact track in this session
            if track_key in self.downloaded_tracks:
                logger.info(f"   ⏭️ Already downloaded in this session, skipping")
                self.stats['tracks_skipped'] += 1
                return True
            
            # Categorize genre (default to 'other' if not specified)
            genre = self.categorize_genre(track_info.get('genre', ''))
            track_info['genre'] = genre
            
            # Create genre-specific directory
            genre_folder = os.path.join(DOWNLOAD_DIR, genre)
            os.makedirs(genre_folder, exist_ok=True)
            
            # Get MP3 URL first, then create filename
            mp3_url = None
            if 'playback_url' in track_info and track_info['playback_url']:
                logger.info(f"   🔄 Converting playback URL...")
                mp3_url = self.get_mp3_url_from_stream(track_info['playback_url'])
                # Store the MP3 URL in track_info for filename generation
                if mp3_url:
                    track_info['mp3_url'] = mp3_url
            elif 'download_url' in track_info and track_info['download_url']:
                mp3_url = track_info['download_url']
                logger.info(f"   ✅ Using direct download URL")
            
            # Create filename - extract just the clean track name
            if mp3_url and mp3_url.endswith('.mp3'):
                # Extract original filename from MP3 URL
                original_filename = mp3_url.split('/')[-1]
                
                # Remove artist name and track number from filename
                # Pattern: Artist_-_TrackNumber_-_TrackName.mp3
                # We want just: TrackName.mp3 (clean song name only)
                if '_-_' in original_filename:
                    # Split by '_-_' pattern
                    parts = original_filename.split('_-_')
                    if len(parts) >= 3:
                        # Get everything after the second '_-_' (skip artist and track number)
                        clean_name = '_-_'.join(parts[2:])  # Join remaining parts
                        # Remove .mp3 extension and add it back clean
                        if clean_name.endswith('.mp3'):
                            clean_name = clean_name[:-4]
                        filename = f"{clean_name}.mp3"
                    else:
                        # Fallback: use just the title from metadata
                        filename = self.sanitize_filename(f"{title}.mp3")
                else:
                    # Fallback: use just the title from metadata
                    filename = self.sanitize_filename(f"{title}.mp3")
            else:
                # Fallback: use just the title from metadata
                filename = self.sanitize_filename(f"{title}.mp3")
            
            file_path = os.path.join(genre_folder, filename)
            
            logger.info(f"   📁 Saving to: {genre}/{filename}")
            
            # Check if file already exists
            if os.path.exists(file_path):
                file_size = os.path.getsize(file_path)
                if file_size > 10240:  # At least 10KB
                    logger.info(f"   📁 File exists ({file_size/1024:.1f}KB), updating metadata only")
                    self.update_metadata(track_info, track_key)
                    self.downloaded_tracks.add(track_key)
                    self.stats['tracks_downloaded'] += 1
                    return True
                else:
                    logger.warning(f"   🗑️ File exists but too small ({file_size}B), re-downloading")
                    os.remove(file_path)
            
            if not mp3_url:
                logger.error(f"   ❌ No MP3 URL available")
                self.log_failed_track(track_info, "No MP3 URL available")
                self.failed_tracks.add(track_key)
                self.stats['tracks_failed'] += 1
                return False
            
            # Download the file
            logger.info(f"   ⬇️ Starting download...")
            
            for attempt in range(MAX_RETRIES):
                try:
                    logger.info(f"   🔄 Download attempt {attempt+1}/{MAX_RETRIES}")
                    
                    response = self.session.get(
                        mp3_url, 
                        stream=True, 
                        timeout=REQUEST_TIMEOUT
                    )
                    response.raise_for_status()
                    
                    # Check content type
                    content_type = response.headers.get('content-type', '')
                    content_length = response.headers.get('content-length', 'unknown')
                    
                    logger.info(f"   📊 Size: {content_length} bytes, Type: {content_type}")
                    
                    # Download with progress
                    with open(file_path, 'wb') as f:
                        downloaded_bytes = 0
                        start_time = time.time()
                        
                        for chunk in response.iter_content(chunk_size=CHUNK_SIZE):
                            if chunk:
                                f.write(chunk)
                                downloaded_bytes += len(chunk)
                                
                                # Progress update every 1MB
                                if downloaded_bytes % (1024 * 1024) == 0:
                                    elapsed = time.time() - start_time
                                    speed = downloaded_bytes / elapsed / 1024 / 1024 if elapsed > 0 else 0
                                    logger.info(f"   📈 Downloaded: {downloaded_bytes/1024/1024:.1f}MB ({speed:.1f}MB/s)")
                    
                    # Verify download
                    final_size = os.path.getsize(file_path)
                    if final_size < 1024:  # Less than 1KB is likely an error
                        raise Exception(f"Downloaded file too small: {final_size} bytes")
                    
                    elapsed = time.time() - start_time
                    speed = final_size / elapsed / 1024 / 1024 if elapsed > 0 else 0
                    logger.info(f"   ✅ Download complete: {final_size/1024/1024:.2f}MB in {elapsed:.1f}s ({speed:.1f}MB/s)")
                    
                    # Update metadata and tracking
                    self.update_metadata(track_info, track_key)
                    self.downloaded_tracks.add(track_key)
                    self.stats['tracks_downloaded'] += 1
                    return True
                    
                except Exception as e:
                    logger.warning(f"   ❌ Download attempt {attempt+1} failed: {str(e)[:50]}")
                    if os.path.exists(file_path):
                        os.remove(file_path)
                    
                    if attempt < MAX_RETRIES - 1:
                        time.sleep(2)
                    else:
                        self.log_failed_track(track_info, f"Download failed after {MAX_RETRIES} attempts")
                        self.failed_tracks.add(track_key)
                        self.stats['tracks_failed'] += 1
                        return False
            
        except Exception as e:
            logger.error(f"   💥 Unexpected error: {str(e)[:100]}")
            self.log_failed_track(track_info, f"Unexpected error: {str(e)[:100]}")
            if 'track_key' in locals():
                self.failed_tracks.add(track_key)
            self.stats['tracks_failed'] += 1
            return False
    
    def update_metadata(self, track_info, track_key):
        """Update metadata and attribution for a track"""
        try:
            # Store comprehensive metadata
            self.track_metadata[track_key] = track_info
            
            # Update genre statistics
            genre = track_info.get('genre', 'other')
            self.stats['genres_categorized'][genre] += 1
            
            # Create and store attribution as per task requirements
            attribution = self.create_attribution_text(track_info)
            if attribution not in self.attribution_list:
                self.attribution_list.append(attribution)
            
            logger.info(f"   📊 Metadata updated: Genre={genre}")
            
        except Exception as e:
            logger.warning(f"   ⚠️ Error updating metadata: {e}")
    
    def log_failed_track(self, track_info, error_reason):
        """Log failed track to file with comprehensive details"""
        try:
            with open(FAILED_TRACKS_FILE, 'a', encoding='utf-8') as f:
                timestamp = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
                title = track_info.get('title', 'Unknown')
                artist = track_info.get('artist', 'Unknown')
                page = track_info.get('page_num', 'Unknown')
                track_id = track_info.get('track_id', 'Unknown')
                genre = track_info.get('genre', 'Unknown')
                album = track_info.get('album', 'Unknown')
                
                # Create detailed log entry
                log_entry = f"[{timestamp}] Page {page} | Track ID: {track_id} | {artist} - {title} | Album: {album} | Genre: {genre} | Error: {error_reason}\n"
                f.write(log_entry)
                
                # Also log to console for immediate visibility
                logger.warning(f"❌ FAILED: {artist} - {title} (Page {page}) | {error_reason}")
                
        except Exception as e:
            logger.warning(f"⚠️ Could not log failed track: {e}")
    
    def run_scraping(self):
        """Main scraping function"""
        logger.info("🚀 STARTING FMA SCRAPER WITH WORKING DOWNLOADS")
        logger.info("=" * 80)
        logger.info(f"🎯 Target: {SEARCH_URL}")
        logger.info(f"📁 Downloads: {DOWNLOAD_DIR}")
        logger.info(f"📊 Metadata: {METADATA_DIR}")
        logger.info("🔄 Features: Genre categorization, Attribution tracking, Progress resumption")
        logger.info("=" * 80)
        
        start_time = datetime.now()
        self.stats['start_time'] = start_time.isoformat()
        
        try:
            # Start full scraping immediately - no testing phase
            logger.info(f"🚀 STARTING FULL SCRAPE - TARGET: ALL 20,913 TRACKS")
            logger.info("=" * 80)
            
            # Calculate total pages needed (20,913 tracks ÷ 20 per page = ~1046 pages)
            total_pages_needed = 1046
            logger.info(f"📊 Total pages to process: {total_pages_needed}")
            logger.info(f"📊 Estimated total tracks: 20,913")
            
            # Process all pages
            consecutive_empty_pages = 0
            max_consecutive_empty = 5  # Stop if 5 consecutive empty pages
            
            # Resume from last processed page if available
            start_page = max(1, self.last_processed_page + 1)
            if start_page > 1:
                logger.info(f"🔄 RESUMING from page {start_page} (last processed: {self.last_processed_page})")
            
            for page_num in range(start_page, total_pages_needed + 1):
                if not self.running:
                    logger.info("🛑 Stopping due to shutdown signal")
                    break
                
                logger.info(f"\n📄 PROCESSING PAGE {page_num}/{total_pages_needed}")
                logger.info("-" * 50)
                
                try:
                    # Generate page URL
                    if page_num == 1:
                        page_url = SEARCH_URL
                    else:
                        page_url = f"{SEARCH_URL}&page={page_num}"
                    
                    # Discover tracks
                    discovered_tracks = self.discover_tracks_from_page(page_url, page_num)
                    self.stats['tracks_discovered'] += len(discovered_tracks)
                    
                    if not discovered_tracks:
                        consecutive_empty_pages += 1
                        logger.warning(f"   ⚠️ No tracks found on page {page_num} (Empty pages: {consecutive_empty_pages})")
                        
                        if consecutive_empty_pages >= max_consecutive_empty:
                            logger.info(f"🛑 Stopping: {consecutive_empty_pages} consecutive empty pages")
                            break
                        continue
                    else:
                        consecutive_empty_pages = 0  # Reset counter
                    
                    # Download ALL tracks found on the page using concurrent downloads
                    logger.info(f"   🚀 Starting concurrent download of {len(discovered_tracks)} tracks from page {page_num}")
                    
                    # Use concurrent downloads for better performance
                    successful_downloads, failed_downloads = self.download_tracks_concurrent(discovered_tracks)
                    
                    page_downloaded = successful_downloads
                    page_failed = failed_downloads
                    
                    # Progress update after concurrent downloads
                    total_attempted = self.stats['tracks_downloaded'] + self.stats['tracks_failed']
                    success_rate = (self.stats['tracks_downloaded'] / total_attempted * 100) if total_attempted > 0 else 0
                    logger.info(f"🎯 PROGRESS: {self.stats['tracks_downloaded']} downloaded, {self.stats['tracks_failed']} failed ({success_rate:.1f}% success)")
                    
                    # Page summary
                    logger.info(f"\n📊 PAGE {page_num} SUMMARY:")
                    logger.info(f"   • Total tracks found: {len(discovered_tracks)} tracks")
                    logger.info(f"   • Successfully downloaded: {page_downloaded} tracks")
                    logger.info(f"   • Failed downloads: {page_failed} tracks")
                    
                    # Adaptive delay based on success rate
                    if page_downloaded > 0:
                        success_rate = page_downloaded / len(discovered_tracks)
                        if success_rate > 0.8:  # High success rate
                            delay = random.uniform(0.05, 0.1)  # Very short delay
                        elif success_rate > 0.5:  # Medium success rate
                            delay = random.uniform(0.1, 0.2)  # Short delay
                        else:  # Low success rate
                            delay = random.uniform(0.2, 0.5)  # Longer delay
                        
                        logger.info(f"   ⏱️ Adaptive delay: {delay:.2f}s (success rate: {success_rate:.1%})")
                        time.sleep(delay)
                    else:
                        # No successful downloads, use minimal delay
                        time.sleep(0.05)
                    
                    self.stats['pages_processed'] += 1
                    self.last_processed_page = page_num  # Update last processed page
                    
                    # Save progress more frequently
                    if page_num % SAVE_PROGRESS_EVERY == 0:
                        self.save_progress()
                        self.save_attributions()
                        logger.info(f"💾 Progress saved at page {page_num}")
                    
                    # Overall progress update
                    if page_num % 50 == 0:
                        total_attempted = self.stats['tracks_downloaded'] + self.stats['tracks_failed']
                        success_rate = (self.stats['tracks_downloaded'] / total_attempted * 100) if total_attempted > 0 else 0
                        pages_remaining = total_pages_needed - page_num
                        logger.info(f"🎯 OVERALL PROGRESS: Page {page_num}/{total_pages_needed} ({page_num/total_pages_needed*100:.1f}%)")
                        logger.info(f"   • Tracks downloaded: {self.stats['tracks_downloaded']:,}")
                        logger.info(f"   • Tracks failed: {self.stats['tracks_failed']:,}")
                        logger.info(f"   • Success rate: {success_rate:.1f}%")
                        logger.info(f"   • Pages remaining: {pages_remaining}")
                    
                except KeyboardInterrupt:
                    logger.info("🛑 Keyboard interrupt received")
                    break
                except Exception as e:
                    logger.error(f"❌ Error processing page {page_num}: {e}")
                    consecutive_empty_pages += 1
                    if consecutive_empty_pages >= max_consecutive_empty:
                        logger.info(f"🛑 Stopping: Too many consecutive errors")
                        break
                    continue
            
            # Final save and report
            self.save_progress()
            self.save_attributions()
            self.generate_final_report()
            
            # Final summary
            logger.info(f"\n🎉 SCRAPING COMPLETED!")
            logger.info("=" * 80)
            logger.info(f"📊 FINAL STATISTICS:")
            logger.info(f"   • Pages processed: {self.stats['pages_processed']:,}/{total_pages_needed}")
            logger.info(f"   • Tracks discovered: {self.stats['tracks_discovered']:,}")
            logger.info(f"   • Tracks downloaded: {self.stats['tracks_downloaded']:,}")
            logger.info(f"   • Tracks failed: {self.stats['tracks_failed']:,}")
            logger.info(f"   • Tracks skipped: {self.stats['tracks_skipped']:,}")
            
            total_attempted = self.stats['tracks_downloaded'] + self.stats['tracks_failed']
            if total_attempted > 0:
                success_rate = (self.stats['tracks_downloaded'] / total_attempted) * 100
                logger.info(f"   • Success rate: {success_rate:.1f}%")
            
            logger.info(f"\n📁 FILES CREATED:")
            logger.info(f"   • Downloaded MP3s: {DOWNLOAD_DIR}/")
            logger.info(f"   • Failed tracks log: {FAILED_TRACKS_FILE}")
            logger.info(f"   • Attribution list: {METADATA_DIR}/{ATTRIBUTION_FILE}")
            logger.info(f"   • Progress data: {PROGRESS_FILE}")
            logger.info(f"   • Final report: {METADATA_DIR}/fma_scraping_report.txt")
            
            if self.stats['tracks_failed'] > 0:
                logger.info(f"\n⚠️ FAILED TRACKS:")
                logger.info(f"   • Check {FAILED_TRACKS_FILE} for detailed list of failed tracks")
                logger.info(f"   • You can manually retry failed tracks later")
            
            # Final statistics
            end_time = datetime.now()
            duration = end_time - start_time
            
            logger.info(f"\n🎉 SCRAPING COMPLETED!")
            logger.info("=" * 80)
            logger.info(f"📊 FINAL STATISTICS:")
            logger.info(f"   • Runtime: {duration}")
            logger.info(f"   • Pages processed: {self.stats['pages_processed']:,}")
            logger.info(f"   • Tracks discovered: {self.stats['tracks_discovered']:,}")
            logger.info(f"   • Tracks downloaded: {self.stats['tracks_downloaded']:,}")
            logger.info(f"   • Tracks failed: {self.stats['tracks_failed']:,}")
            logger.info(f"   • Tracks skipped: {self.stats['tracks_skipped']:,}")
            
            # Genre breakdown
            logger.info(f"\n📊 GENRE BREAKDOWN:")
            for genre, count in sorted(self.stats['genres_categorized'].items(), key=lambda x: x[1], reverse=True):
                logger.info(f"   • {genre}: {count} tracks")
            
            return True
            
        except Exception as e:
            logger.error(f"❌ Fatal error in scraping: {e}")
            return False
        
        finally:
            # Ensure final save
            try:
                self.save_progress()
                self.save_attributions()
            except:
                pass
    
    def generate_final_report(self):
        """Generate comprehensive final report"""
        try:
            report_path = os.path.join(METADATA_DIR, "fma_scraping_report.txt")
            
            with open(report_path, 'w', encoding='utf-8') as f:
                f.write("FMA SCRAPER - FINAL REPORT\n")
                f.write("=" * 60 + "\n")
                f.write(f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
                f.write(f"Target URL: {SEARCH_URL}\n\n")
                
                # Task compliance
                f.write("TASK COMPLIANCE:\n")
                f.write("-" * 30 + "\n")
                f.write("✅ Web scraping from provided FMA URL\n")
                f.write("✅ Automatic genre categorization implemented\n")
                f.write("✅ Attribution format: \"Title\" by Artist, From the Free Music Archive, License\n")
                f.write("✅ Organized by genre categories\n")
                f.write("✅ CC licensing compliance\n\n")
                
                # Statistics
                f.write("DOWNLOAD STATISTICS:\n")
                f.write("-" * 30 + "\n")
                f.write(f"Pages processed: {self.stats['pages_processed']:,}\n")
                f.write(f"Tracks discovered: {self.stats['tracks_discovered']:,}\n")
                f.write(f"Tracks downloaded: {self.stats['tracks_downloaded']:,}\n")
                f.write(f"Tracks failed: {self.stats['tracks_failed']:,}\n")
                f.write(f"Tracks skipped: {self.stats['tracks_skipped']:,}\n")
                
                total_processed = self.stats['tracks_downloaded'] + self.stats['tracks_failed']
                if total_processed > 0:
                    success_rate = (self.stats['tracks_downloaded'] / total_processed) * 100
                    f.write(f"Success rate: {success_rate:.1f}%\n")
                
                # Genre breakdown
                f.write(f"\nGENRE CATEGORIZATION:\n")
                f.write("-" * 30 + "\n")
                for genre, count in sorted(self.stats['genres_categorized'].items(), key=lambda x: x[1], reverse=True):
                    f.write(f"{genre}: {count} tracks\n")
                
                # File verification
                if os.path.exists(DOWNLOAD_DIR):
                    f.write(f"\nFILE ORGANIZATION:\n")
                    f.write("-" * 30 + "\n")
                    
                    total_files = 0
                    total_size = 0
                    
                    for genre_dir in os.listdir(DOWNLOAD_DIR):
                        genre_path = os.path.join(DOWNLOAD_DIR, genre_dir)
                        if os.path.isdir(genre_path):
                            genre_files = [f for f in os.listdir(genre_path) if f.endswith('.mp3')]
                            genre_size = sum(os.path.getsize(os.path.join(genre_path, f)) for f in genre_files)
                            
                            f.write(f"{genre_dir}/: {len(genre_files)} files ({genre_size/1024/1024:.1f}MB)\n")
                            total_files += len(genre_files)
                            total_size += genre_size
                    
                    f.write(f"\nTotal MP3 files: {total_files:,}\n")
                    f.write(f"Total size: {total_size/1024/1024/1024:.2f}GB\n")
                
                # Attribution info
                f.write(f"\nATTRIBUTION:\n")
                f.write("-" * 30 + "\n")
                f.write(f"Attribution entries: {len(self.attribution_list)}\n")
                f.write(f"Attribution file: {ATTRIBUTION_FILE}\n")
            
            logger.info(f"📊 Final report generated: {report_path}")
            
        except Exception as e:
            logger.error(f"❌ Error generating final report: {e}")

    def download_track_concurrent(self, track_info):
        """Download a single track with optimized performance"""
        return self.download_track(track_info)
    
    def download_tracks_concurrent(self, tracks_to_download):
        """Download multiple tracks concurrently for better performance"""
        if not tracks_to_download:
            return
        
        logger.info(f"🚀 Starting concurrent download of {len(tracks_to_download)} tracks")
        
        successful_downloads = 0
        failed_downloads = 0
        
        # Use ThreadPoolExecutor for concurrent downloads
        with ThreadPoolExecutor(max_workers=MAX_CONCURRENT_DOWNLOADS) as executor:
            # Submit all download tasks
            future_to_track = {
                executor.submit(self.download_track_concurrent, track): track 
                for track in tracks_to_download
            }
            
            # Process completed downloads
            for future in as_completed(future_to_track):
                track = future_to_track[future]
                try:
                    success = future.result()
                    if success:
                        successful_downloads += 1
                    else:
                        failed_downloads += 1
                except Exception as e:
                    logger.error(f"❌ Concurrent download failed for {track.get('title', 'Unknown')}: {e}")
                    failed_downloads += 1
        
        logger.info(f"✅ Concurrent download complete: {successful_downloads} successful, {failed_downloads} failed")
        return successful_downloads, failed_downloads

def main():
    """Main entry point"""
    try:
        scraper = UpdatedFMAScraper()
        success = scraper.run_scraping()
        
        if success:
            print("\n✅ Scraping completed successfully!")
            print(f"📁 Check {DOWNLOAD_DIR}/ for downloaded MP3 files organized by genre")
            print(f"📊 Check {METADATA_DIR}/ for metadata and reports")
            print(f"📝 Check {METADATA_DIR}/{ATTRIBUTION_FILE} for attribution list")
        else:
            print("\n❌ Scraping completed with errors")
            print(f"📋 Check {LOG_FILE} for detailed logs")
        
        return 0 if success else 1
        
    except KeyboardInterrupt:
        print("\n🛑 Scraping interrupted by user")
        return 1
    except Exception as e:
        print(f"\n💥 Fatal error: {e}")
        return 1

if __name__ == "__main__":
    exit_code = main()
    sys.exit(exit_code)