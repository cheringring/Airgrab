"""Default configuration."""
from pathlib import Path

# CDN roots
CDN_PLUGINS = "https://cdn.downloads.dataiku.com/public/dss-plugins/"
CDN_SAMPLES = "https://cdn.downloads.dataiku.com/public/dss-samples/"

# Nexus
NEXUS_HOST = "http://192.168.221.60:8081"
NEXUS_REPO = "shi-proxy"

# Default output dirs
DEFAULT_OUTPUT = {
    "plugins": Path(r"D:\airgrab\plugins"),
    "samples": Path(r"D:\airgrab\samples"),
    "packages": Path(r"D:\airgrab\packages"),
    "generic": Path(r"D:\airgrab\downloads"),
}

# Download
MAX_RETRIES = 3
CHUNK_SIZE = 1024 * 64  # 64 KB
REQUEST_TIMEOUT = 60

# Rate limiting – 서버 차단 방지
DOWNLOAD_DELAY = 0.5      # 다운로드 간 대기 (초)
BACKOFF_FACTOR = 2.0      # 재시도 시 대기 배수 (2s, 4s, 8s)
MAX_CONCURRENT = 5        # 병렬 요청 최대 수
