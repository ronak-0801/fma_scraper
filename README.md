# FMA Complete Scraper - Enhanced Music Downloader

A comprehensive web scraper for downloading music files from the Free Music Archive (FMA) with advanced metadata extraction, genre categorization, and attribution tracking.

## 🎯 Overview

This enhanced scraper downloads Creative Commons licensed music from the Free Music Archive, automatically categorizes tracks by genre, extracts comprehensive metadata, and generates proper attribution lists. It's designed for production use with robust error handling, progress tracking, and resumption capabilities.

## ✨ Key Features

### 🎵 **Core Functionality**
- **Dynamic Pagination Discovery**: Automatically detects total pages and tracks
- **Comprehensive Download**: Downloads ALL available MP3s from specified sections
- **Resumable Operations**: Can resume interrupted downloads from where it left off
- **Duplicate Prevention**: Avoids downloading the same track multiple times

### 📊 **Enhanced Metadata Extraction**
- **Track Information**: Title, artist, album, duration, description
- **Licensing Details**: Creative Commons license information
- **Genre Classification**: Automatic categorization into 20+ standardized genres
- **Tag Extraction**: Keywords and tags associated with each track
- **Source Attribution**: Proper attribution tracking for compliance

### 🗂️ **File Organization**
- **Genre-Based Structure**: Files organized in genre-specific folders
- **Searchable Taxonomy**: Comprehensive genre mapping system
- **Metadata Storage**: Separate directory for all metadata files
- **Progress Tracking**: JSON-based progress persistence

### 🛡️ **Robust Error Handling**
- **Timeout Protection**: Multiple timeout levels to prevent hanging
- **Retry Mechanisms**: Automatic retry with exponential backoff
- **Graceful Shutdown**: Signal handling for clean interruption
- **Failed Track Logging**: Detailed logging of failed downloads

## 📁 Project Structure

```
FMA_scraper/
├── fma_scraper.py                    # Main enhanced scraper
├── requiremnets.txt                  # Python dependencies
├── README.md                         # This documentation
├── .gitignore                        # Git ignore file
├── fma_progress.json                 # Progress tracking
├── fma_scraper.log                   # Detailed operation logs
├── fma_downloads/                    # Main download directory
│   ├── ambient/                      # Genre-organized folders
│   │   ├── Summer_Tour_Bird_Windows.mp3
│   │   └── 07to08.mp3
│   ├── folk/                         # Other genre folders
│   ├── electronic/
│   ├── jazz/
│   └── ...                           # 20+ genre categories
├── fma_metadata/                     # Metadata storage
│   └── fma_attributions.txt          # Attribution list
├── venv/                             # Virtual environment
└── __pycache__/                      # Python cache files
```

## 🚀 Installation & Setup

### Prerequisites
- Python 3.8 or higher
- pip (Python package installer)
- Virtual environment (recommended)

### Step 1: Clone or Download
```bash
# If using git
git clone <repository-url>
cd FMA_scraper

# Or download and extract the files manually
```

### Step 2: Set Up Virtual Environment
```bash
# Create virtual environment
python3 -m venv venv

# Activate virtual environment
# On Linux/Mac:
source venv/bin/activate
# On Windows:
venv\Scripts\activate
```

### Step 3: Install Dependencies
```bash
pip install -r requiremnets.txt
```

### Step 4: Install Playwright Browsers
```bash
playwright install chromium
```

## ⚡ Performance Optimizations

### 🚀 **Speed Improvements**
The scraper has been optimized for maximum download speed while maintaining stability:

#### **Download Optimizations**
- **Larger Chunk Size**: Increased from 8KB to 32KB chunks for faster downloads
- **Connection Pooling**: 10 concurrent connections for better resource utilization
- **Concurrent Downloads**: Up to 3 tracks downloaded simultaneously
- **Optimized Timeouts**: Increased timeouts for larger files (45s request, 120s download)
- **Reduced Delays**: Adaptive delays based on success rate (0.05s - 0.5s)

#### **Performance Settings**
```python
# Optimized for speed
CHUNK_SIZE = 32768              # 32KB chunks (4x larger)
MAX_CONCURRENT_DOWNLOADS = 3    # 3 simultaneous downloads
CONNECTION_POOL_SIZE = 10       # 10 connection pool
REQUEST_TIMEOUT = 45            # 45 seconds for requests
DOWNLOAD_TIMEOUT = 120          # 120 seconds for downloads
MIN_DELAY = 0.1                 # 0.1s minimum delay
MAX_DELAY = 0.3                 # 0.3s maximum delay
```

#### **Expected Performance Gains**
- **2-4x faster downloads** with optimized chunk sizes
- **3x faster processing** with concurrent downloads
- **50-80% time reduction** for large downloads
- **Adaptive delays** prevent rate limiting while maximizing speed

### 🧪 **Performance Testing**
Run the performance test to see actual speed improvements:

```bash
python3 performance_test.py
```

This will test:
- Default settings vs optimized settings
- Sequential vs concurrent downloads
- Actual speed measurements and time savings

### 📊 **Performance Monitoring**
The scraper provides real-time performance metrics:
- **Download speed** in MB/s for each file
- **Progress updates** every 1MB downloaded
- **Success rates** and adaptive delay adjustments
- **Overall statistics** and time estimates

## 🎮 Usage Scenarios

### Scenario 1: Full Production Scraping
Download ALL available tracks with complete metadata extraction.

```bash
python3 fma_scraper.py
```

**What happens:**
- Discovers total number of pages dynamically
- Downloads all MP3s from the specified FMA URL
- Extracts comprehensive metadata for each track
- Categorizes tracks by genre automatically
- Organizes files in genre-specific folders
- Generates attribution lists
- Saves progress for resumption

**Expected output:**
```
🚀 ENHANCED FMA COMPLETE SCRAPER
================================================================================
🎯 Features: Metadata extraction, Genre categorization, Attribution tracking
📁 Files organized by genre in: fma_downloads/
📊 Metadata stored in: fma_metadata/
================================================================================

🔥 PROCESSING SECTION: search?adv=1&music-filter-CC-attribution-only=true&music-filter-CC-attribution-sharealike=true
============================================================
📊 SECTION INFO:
   • Total pages: 1,000
   • Estimated tracks: 20,000
   • Processing time estimate: 33.3 hours
```

### Scenario 2: Resume Interrupted Download
Continue from where the scraper left off.

```bash
# Simply run the scraper again
python3 fma_scraper.py
```

**What happens:**
- Automatically loads previous progress from `fma_progress.json`
- Skips already downloaded tracks
- Continues from the last processed page
- Maintains all metadata and statistics

### Scenario 3: Monitor Progress
Check the current status of downloads.

```bash
# View progress file
cat fma_progress.json

# View recent logs
tail -f fma_scraper.log

# Check downloaded files
ls -la fma_downloads/
```

## ⚙️ Configuration Options

### URL Configuration
The scraper is configured to use the specific FMA URL from the task:
```python
SECTIONS_TO_SCRAPE = [
    "search?adv=1&music-filter-CC-attribution-only=true&music-filter-CC-attribution-sharealike=true"
]
```

### Genre Categories
The scraper automatically categorizes tracks into 20+ genres:
- **folk**: Folk, traditional, acoustic
- **ambient**: Ambient, atmospheric, drone, soundscape
- **latin**: Latin, salsa, merengue, bossa nova, tango
- **electronic**: Electronic, techno, house, dubstep, edm
- **rock**: Rock, alternative, indie, punk
- **jazz**: Jazz, blues, swing, bebop
- **classical**: Classical, orchestral, symphony, chamber
- **hip-hop**: Hip-hop, rap, trap, r&b
- **country**: Country, bluegrass, americana
- **world**: World, ethnic, traditional, cultural
- **experimental**: Experimental, avant-garde, noise
- **pop**: Pop, mainstream, commercial
- **reggae**: Reggae, dub, ska
- **metal**: Metal, heavy metal, death metal, black metal
- **punk**: Punk, hardcore, post-punk
- **indie**: Indie, alternative, underground
- **soundtrack**: Soundtrack, score, film music
- **children**: Children, kids, nursery
- **holiday**: Holiday, christmas, seasonal
- **other**: Other, misc, unknown

### Performance Settings
```python
# Timeout settings
BROWSER_TIMEOUT = 25000      # 25 seconds for page load
CLICK_TIMEOUT = 2000         # 2 seconds per click
REQUEST_TIMEOUT = 30         # 30 seconds for HTTP requests
DOWNLOAD_TIMEOUT = 45        # 45 seconds per file download

# Delay settings
MIN_DELAY = 0.3              # Minimum delay between downloads
MAX_DELAY = 1.0              # Maximum delay between downloads

# Batch settings
BATCH_SIZE = 5               # Click 5 buttons at a time
MAX_BUTTONS = 15             # Don't click more than 15 buttons per page
SAVE_PROGRESS_EVERY = 50     # Save progress every 50 downloads
```

## 📊 Output Files & Reports

### Download Directory Structure
```
fma_downloads/
├── ambient/
│   ├── Summer_Tour_Bird_Windows.mp3
│   ├── 07to08.mp3
│   └── ...
├── folk/
│   ├── Folk Track 1.mp3
│   ├── Folk Track 2.mp3
│   └── ...
├── electronic/
│   ├── Electronic Track 1.mp3
│   └── ...
└── ... (20+ genre folders)
```

### Metadata Files
- **`fma_attributions.txt`**: Proper attribution list in required format
- **`fma_progress.json`**: Download progress and statistics
- **`fma_scraper.log`**: Comprehensive operation logs

### Progress Tracking
The scraper maintains detailed progress information in `fma_progress.json`:
```json
{
  "downloaded_tracks": [
    "unknown|summer tour bird windows",
    "unknown|07to08"
  ],
  "failed_tracks": [],
  "stats": {
    "sections_processed": 0,
    "pages_processed": 3,
    "tracks_discovered": 118,
    "tracks_downloaded": 74,
    "tracks_failed": 0,
    "duplicates_skipped": 0,
    "metadata_extracted": 74,
    "genres_categorized": 74
  },
  "last_updated": "2025-08-23T10:09:35.168293"
}
```

## 🔧 Troubleshooting

### Issue 1: No Tracks Found
**Symptoms:** Scraper reports "Found 0 track elements for metadata extraction"

**Solutions:**
1. Check the log file: `tail -f fma_scraper.log`
2. Verify the FMA website is accessible
3. Check if the website structure has changed
4. Review the progress file for any errors

### Issue 2: Downloads Failing
**Symptoms:** Tracks discovered but downloads fail

**Solutions:**
1. Check internet connection
2. Verify FMA website is accessible
3. Check disk space availability
4. Review `fma_scraper.log` for specific error messages

### Issue 3: Slow Performance
**Symptoms:** Downloads taking too long

**Solutions:**
1. Adjust timeout settings in the configuration
2. Reduce batch sizes for slower connections
3. Increase delays between downloads
4. Check network bandwidth

### Issue 4: Memory Issues
**Symptoms:** Script crashes with memory errors

**Solutions:**
1. Reduce `MAX_BUTTONS` setting
2. Process fewer pages at a time
3. Increase `SAVE_PROGRESS_EVERY` frequency
4. Monitor system memory usage

### Issue 5: Browser Issues
**Symptoms:** Playwright browser errors

**Solutions:**
1. Reinstall Playwright: `playwright install chromium`
2. Update Playwright: `pip install --upgrade playwright`
3. Check system dependencies
4. Try running in headless mode

## 📈 Performance Optimization

### For Large Downloads
- **Increase delays** between downloads to avoid rate limiting
- **Monitor disk space** - large downloads can consume significant storage
- **Use SSD storage** for better I/O performance
- **Close other applications** to free up system resources

### For Network Issues
- **Reduce batch sizes** for slower connections
- **Increase timeouts** for unreliable networks
- **Use wired connection** instead of WiFi when possible
- **Monitor bandwidth usage**

### For System Resources
- **Monitor CPU usage** during operation
- **Check memory consumption** for large downloads
- **Use dedicated machine** for production scraping
- **Schedule downloads** during off-peak hours

## 🔒 Legal & Ethical Considerations

### Terms of Service Compliance
- **Respect FMA's terms of service**
- **Use appropriate delays** to avoid overwhelming the server
- **Download only Creative Commons licensed content**
- **Provide proper attribution** as required by licenses

### Creative Commons Licensing
- **CC BY**: Attribution required
- **CC BY-NC**: Attribution + Non-commercial use
- **CC BY-SA**: Attribution + Share alike
- **CC BY-NC-SA**: Attribution + Non-commercial + Share alike

### Attribution Requirements
The scraper automatically generates proper attribution in the format:
```
"Track Title" by Artist Name, From the Free Music Archive, License Type
```

## 🛠️ Advanced Customization

### Adding New Genre Categories
Edit the `GENRE_MAPPING` dictionary in `fma_scraper.py`:
```python
GENRE_MAPPING = {
    'your_genre': ['keyword1', 'keyword2', 'keyword3'],
    # ... existing genres
}
```

### Modifying Download Behavior
Adjust settings in the configuration section:
```python
# Change download directory
DOWNLOAD_DIR = "your_custom_directory"

# Modify timeout settings
BROWSER_TIMEOUT = 30000  # 30 seconds

# Adjust delays
MIN_DELAY = 0.5  # 0.5 seconds minimum
MAX_DELAY = 2.0  # 2 seconds maximum
```

### Custom Metadata Extraction
Modify the `extract_track_metadata` method to extract additional fields:
```python
def extract_track_metadata(self, page, track_element):
    # ... existing code ...
    
    # Add custom field extraction
    custom_elem = track_element.query_selector('.custom-field')
    if custom_elem:
        metadata['custom_field'] = custom_elem.inner_text().strip()
    
    return metadata
```

## 📋 Monitoring & Maintenance

### Regular Maintenance Tasks
1. **Monitor log files** for errors and warnings
2. **Check disk space** regularly
3. **Review failed downloads** and investigate patterns
4. **Update dependencies** periodically
5. **Backup metadata files** regularly

### Performance Monitoring
- **Track download speeds** and success rates
- **Monitor system resource usage**
- **Check network connectivity** and bandwidth
- **Review error patterns** and adjust settings

### Data Management
- **Archive old downloads** to free up space
- **Backup metadata** to prevent data loss
- **Clean up temporary files** periodically
- **Validate downloaded files** for integrity

## 🤝 Contributing

### Reporting Issues
1. **Check existing issues** before reporting
2. **Include detailed error messages**
3. **Provide system information** (OS, Python version, etc.)
4. **Attach relevant log files**
5. **Describe steps to reproduce** the issue

### Feature Requests
1. **Describe the desired functionality**
2. **Explain the use case**
3. **Consider implementation complexity**
4. **Check if similar features exist**

### Code Contributions
1. **Follow existing code style**
2. **Add appropriate comments**
3. **Include error handling**
4. **Test thoroughly** before submitting
5. **Update documentation** as needed

## 📄 License

This project is provided as-is for educational and research purposes. Users are responsible for complying with:
- FMA's terms of service
- Creative Commons license requirements
- Applicable copyright laws
- Local regulations regarding web scraping

## 🆘 Support

### Getting Help
1. **Check this README** for common issues
2. **Review log files** for error details
3. **Check progress file** for current status
4. **Search existing issues** for similar problems

### Useful Commands
```bash
# Check Python version
python3 --version

# Verify dependencies
pip list

# Test Playwright installation
playwright --version

# Check disk space
df -h

# Monitor system resources
htop

# View recent logs
tail -f fma_scraper.log

# Check progress
cat fma_progress.json

# List downloaded files
ls -la fma_downloads/
```

### Emergency Stop
To stop the scraper immediately:
```bash
# Press Ctrl+C in the terminal
# Or kill the process
pkill -f fma_scraper.py
```

---

**Note:** This scraper is designed for educational and research purposes. Always respect website terms of service and copyright laws when downloading content.
