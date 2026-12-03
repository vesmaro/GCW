#!/usr/bin/env python3
"""Minimal scraper template. Use responsibly and obey robots.txt."""
import requests
from bs4 import BeautifulSoup

def fetch(url):
    r = requests.get(url, timeout=10)
    r.raise_for_status()
    return r.text

def extract_text(html):
    doc = BeautifulSoup(html, 'html.parser')
    # Remove scripts/styles
    for s in doc(['script', 'style']):
        s.decompose()
    return ' '.join(p.get_text(strip=True) for p in doc.find_all('p'))

if __name__ == '__main__':
    import sys
    url = sys.argv[1] if len(sys.argv) > 1 else 'https://example.com'
    html = fetch(url)
    print(extract_text(html)[:2000])
