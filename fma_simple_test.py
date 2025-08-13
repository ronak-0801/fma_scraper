#!/usr/bin/env python3
"""
Simple FMA Test - Quick test with better error handling
"""

import os
import time
import re
import logging
import sys
import requests
from playwright.sync_api import sync_playwright

# Simple test config
BASE_URL = "https://freemusicarchive.org"
DOWNLOAD_DIR = "fma_simple_test"
TEST_URL = f"{BASE_URL}/music/charts/all"  # Just test page 1

# Shorter timeouts to avoid getting stuck
BROWSER_TIMEOUT = 15000  # 15 seconds max
CLICK_TIMEOUT = 5000     # 5 seconds per click
WAIT_TIME = 2           # Shorter waits

USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"

os.makedirs(DOWNLOAD_DIR, exist_ok=True)

# Simple logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(message)s',
    handlers=[logging.StreamHandler(sys.stdout)]
)
logger = logging.getLogger(__name__)

def test_page_discovery():
    """Simple test to see if we can find tracks on one page"""
    logger.info("🔍 Testing FMA track discovery...")
    logger.info(f"URL: {TEST_URL}")
    
    with sync_playwright() as p:
        try:
            # Launch browser
            logger.info("🌐 Launching browser...")
            browser = p.chromium.launch(headless=True)
            page = browser.new_page()
            
            # Track what we find
            stream_urls = set()
            mp3_urls = set()
            
            def handle_request(request):
                url = request.url
                if '/track/' in url and '/stream/' in url:
                    stream_urls.add(url)
                    logger.info(f"🎵 Found stream: {url.split('/')[-2]}")
                elif '.mp3' in url and 'files.freemusicarchive.org' in url:
                    mp3_urls.add(url)
                    logger.info(f"🎵 Found MP3: {url.split('/')[-1]}")
            
            page.on('request', handle_request)
            
            # Load page
            logger.info("📄 Loading page...")
            page.goto(TEST_URL, timeout=BROWSER_TIMEOUT)
            time.sleep(3)  # Wait for JS
            
            # Find play buttons with shorter timeout
            logger.info("🎮 Looking for play buttons...")
            play_buttons = page.query_selector_all('button')
            logger.info(f"Found {len(play_buttons)} total buttons")
            
            # Try clicking a few buttons quickly
            clicked = 0
            max_clicks = 10  # Limit to avoid getting stuck
            
            for i, button in enumerate(play_buttons[:max_clicks]):
                try:
                    # Quick check if it might be a play button
                    text = button.inner_text().lower()
                    if 'play' in text or 'listen' in text or text == '':
                        logger.info(f"🖱️ Clicking button {i+1}: '{text}'")
                        button.click(timeout=CLICK_TIMEOUT)
                        clicked += 1
                        time.sleep(0.5)
                except Exception as e:
                    logger.debug(f"   Skip button {i+1}: {str(e)[:50]}...")
                    continue
            
            logger.info(f"✅ Clicked {clicked} buttons")
            
            # Wait for any network requests
            logger.info("⏳ Waiting for network requests...")
            time.sleep(WAIT_TIME)
            
            # Results
            logger.info(f"\n📊 DISCOVERY RESULTS:")
            logger.info(f"   • Stream URLs found: {len(stream_urls)}")
            logger.info(f"   • Direct MP3s found: {len(mp3_urls)}")
            
            if stream_urls:
                logger.info(f"\n🎵 Stream URLs:")
                for url in list(stream_urls)[:3]:  # Show first 3
                    logger.info(f"   • {url}")
            
            if mp3_urls:
                logger.info(f"\n🎵 MP3 URLs:")
                for url in list(mp3_urls)[:3]:  # Show first 3
                    logger.info(f"   • {url}")
            
            # Test downloading one track
            if stream_urls or mp3_urls:
                test_download(stream_urls, mp3_urls)
            else:
                logger.warning("❌ No tracks found - might need different approach")
            
        except Exception as e:
            logger.error(f"❌ Browser error: {e}")
        
        finally:
            try:
                browser.close()
            except:
                pass

def test_download(stream_urls, mp3_urls):
    """Test downloading one track"""
    logger.info(f"\n📥 Testing download...")
    
    session = requests.Session()
    session.headers.update({'User-Agent': USER_AGENT})
    
    # Try direct MP3 first
    if mp3_urls:
        mp3_url = list(mp3_urls)[0]
        logger.info(f"🔄 Testing direct MP3: {mp3_url.split('/')[-1]}")
        
        try:
            response = session.head(mp3_url, timeout=10)
            size = response.headers.get('content-length', 'unknown')
            logger.info(f"   ✅ Direct MP3 accessible, size: {size} bytes")
            
            # Download a small chunk to test
            response = session.get(mp3_url, stream=True, timeout=10)
            filename = os.path.join(DOWNLOAD_DIR, "test_direct.mp3")
            
            with open(filename, 'wb') as f:
                for i, chunk in enumerate(response.iter_content(chunk_size=8192)):
                    if i >= 10:  # Just download first 80KB for testing
                        break
                    if chunk:
                        f.write(chunk)
            
            size = os.path.getsize(filename)
            logger.info(f"   ✅ Downloaded test file: {size} bytes")
            
        except Exception as e:
            logger.error(f"   ❌ Direct MP3 failed: {e}")
    
    # Try stream URL
    if stream_urls:
        stream_url = list(stream_urls)[0]
        logger.info(f"🔄 Testing stream conversion: {stream_url.split('/')[-2]}")
        
        try:
            response = session.get(stream_url, allow_redirects=True, timeout=10)
            if '.mp3' in response.url:
                logger.info(f"   ✅ Stream converts to: {response.url.split('/')[-1]}")
                
                # Test download
                filename = os.path.join(DOWNLOAD_DIR, "test_stream.mp3")
                response = session.get(response.url, stream=True, timeout=10)
                
                with open(filename, 'wb') as f:
                    for i, chunk in enumerate(response.iter_content(chunk_size=8192)):
                        if i >= 10:  # Just first 80KB
                            break
                        if chunk:
                            f.write(chunk)
                
                size = os.path.getsize(filename)
                logger.info(f"   ✅ Downloaded test file: {size} bytes")
                
            else:
                logger.warning(f"   ⚠️ Stream doesn't redirect to MP3: {response.url}")
                
        except Exception as e:
            logger.error(f"   ❌ Stream conversion failed: {e}")

def main():
    logger.info("🚀 FMA SIMPLE TEST")
    logger.info("=" * 40)
    logger.info("Quick test to see if track discovery works")
    logger.info("=" * 40)
    
    test_page_discovery()
    
    # Check what we got
    if os.path.exists(DOWNLOAD_DIR):
        files = os.listdir(DOWNLOAD_DIR)
        logger.info(f"\n📁 Test files created: {len(files)}")
        for file in files:
            path = os.path.join(DOWNLOAD_DIR, file)
            size = os.path.getsize(path)
            logger.info(f"   • {file}: {size} bytes")
    
    logger.info(f"\n🎉 Simple test complete!")

if __name__ == "__main__":
    main() 