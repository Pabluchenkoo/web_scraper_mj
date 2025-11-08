#!/usr/bin/env python3
"""
Google Search URL Generator for Finding Articles

This script generates Google search URLs to help you find articles
containing "Sanción Propia" from specific news sources within your date range.

Usage:
    python find_articles.py

Then open the URLs in your browser and collect article links.
"""

from urllib.parse import quote

# Configuration
SEARCH_TERM = "Sanción Propia"
START_DATE = "2024-09-15"
END_DATE = "2025-09-19"

NEWS_SOURCES = [
    ("eltiempo.com", "El Tiempo"),
    ("elespectador.com", "El Espectador"),
    ("semana.com", "Semana"),
    ("lasillavacia.com", "La Silla Vacía"),
    ("portafolio.co", "Portafolio"),
    ("elcolombiano.com", "El Colombiano"),
    ("cambio.com.co", "Cambio"),
    ("larepublica.co", "La República"),
    ("razonpublica.com", "Razón Pública"),
    ("lasdosorillas.com", "Las Dos Orillas"),
    ("elpais.com.co", "El País Cali"),
    ("voragine.co", "Vorágine"),
    ("elpais.com", "El País España"),
    ("nytimes.com", "The New York Times"),
    ("bbc.com", "BBC"),
    ("cnn.com", "CNN"),
    ("infobae.com", "Infobae"),
    ("economist.com", "The Economist"),
    ("pulzo.com", "Pulzo"),
    ("rtvc.gov.co", "RTVC"),
    ("cuestionpublica.com", "Cuestión Pública"),
    ("raya.com.co", "Raya"),
]


def generate_google_search_url(domain, search_term, start_date, end_date):
    """Generate a Google search URL for a specific domain and term."""
    # Google search query: site:domain "search term" after:YYYY-MM-DD before:YYYY-MM-DD
    query = f'site:{domain} "{search_term}" after:{start_date} before:{end_date}'
    encoded_query = quote(query)
    return f"https://www.google.com/search?q={encoded_query}"


def main():
    print("=" * 80)
    print(f"📰 Google Search URLs for: '{SEARCH_TERM}'")
    print(f"📅 Date Range: {START_DATE} to {END_DATE}")
    print("=" * 80)
    print()
    
    print("INSTRUCTIONS:")
    print("1. Open each URL below in your browser")
    print("2. Look through the Google results")
    print("3. Copy the actual article URLs (not the Google links)")
    print("4. Add them to the article_urls list in news_spider_urls.py")
    print()
    print("=" * 80)
    print()
    
    for domain, source_name in NEWS_SOURCES:
        url = generate_google_search_url(domain, SEARCH_TERM, START_DATE, END_DATE)
        print(f"# {source_name}")
        print(url)
        print()
    
    print("=" * 80)
    print()
    print("ALTERNATIVE: Use DuckDuckGo (less likely to block)")
    print()
    
    for domain, source_name in NEWS_SOURCES[:5]:  # Show first 5 as examples
        query = f'site:{domain} "{SEARCH_TERM}"'
        encoded_query = quote(query)
        url = f"https://duckduckgo.com/?q={encoded_query}"
        print(f"# {source_name}")
        print(url)
        print()
    
    print("=" * 80)
    print()
    print("💡 TIP: You can also search directly on each news site:")
    print("   - Go to the news website")
    print("   - Use their search feature")
    print(f"   - Search for: {SEARCH_TERM}")
    print("   - Filter by date if possible")
    print()


if __name__ == "__main__":
    main()