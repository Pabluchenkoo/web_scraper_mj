"""
El Espectador Spider for scraping articles containing specific terms.

This spider searches for terms in El Espectador within a specific date range.
"""

import scrapy
from datetime import datetime
from news_scraper_mj.items import NewsArticleItem
import re
from urllib.parse import quote
import json


class ElEspectadorSpider(scrapy.Spider):
    name = 'el_espectador_spider'
    
    # Search configuration
    search_terms = ['Sanción Propia']
    start_date = '2025-09-15'
    end_date = '2025-09-19'
    
    custom_settings = {
        'ROBOTSTXT_OBEY': False,
        'CONCURRENT_REQUESTS': 8,
        'DOWNLOAD_DELAY': 2,
        'USER_AGENT': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
        'FEEDS': {
            'output/articles_%(time)s.json': {
                'format': 'json',
                'encoding': 'utf-8',
                'indent': 4,
                'overwrite': False,
            }
        }
    }
    
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.start_urls = self._build_start_urls()
    
    def _build_start_urls(self):
        """
        Build search URLs for El Espectador.
        
        URL format: https://www.elespectador.com/buscador/{term}/
        Terms are converted to lowercase with hyphens (e.g., "Sanción Propia" -> "sancion-propia")
        """
        urls = []
        
        for term in self.search_terms:
            # Convert to lowercase and replace spaces with hyphens
            # Example: "Sanción Propia" -> "sancion-propia"
            encoded_term = term.lower().replace(" ", "-")
            # Remove accents and special characters for URL
            encoded_term = encoded_term.replace("ó", "o").replace("í", "i").replace("é", "e").replace("á", "a").replace("ú", "u").replace("ñ", "n")
            
            urls.append({
                'url': f'https://www.elespectador.com/buscador/{encoded_term}/',
                'source': 'El Espectador',
                'term': term
            })
        
        return urls
    
    def start_requests(self):
        """Generate initial requests for all search URLs."""
        for url_config in self.start_urls:
            yield scrapy.Request(
                url=url_config['url'],
                callback=self.parse_search_results,
                meta={
                    'source': url_config['source'],
                    'search_term': url_config['term']
                },
                errback=self.handle_error
            )
    
    def parse_search_results(self, response):
        """
        Parse search results page and extract article links.
        
        El Espectador uses:
        1. Structured data (JSON-LD) with article URLs
        2. HTML elements with .Card-Title a links
        """
        source = response.meta['source']
        search_term = response.meta['search_term']
        
        self.logger.info(f'Parsing search results from {source} for term: {search_term}')
        self.logger.info(f'Response status: {response.status}, URL: {response.url}')
        
        article_links = []
        
        # Method 1: Extract from structured data (JSON-LD)
        # Look for script tags with type="application/ld+json" containing ItemList
        structured_data_scripts = response.css('script[type="application/ld+json"]::text').getall()
        for script_text in structured_data_scripts:
            try:
                data = json.loads(script_text)
                if isinstance(data, dict) and data.get('@type') == 'ItemList':
                    items = data.get('itemListElement', [])
                    for item in items:
                        if isinstance(item, dict) and 'url' in item:
                            article_links.append(item['url'])
            except (json.JSONDecodeError, KeyError, TypeError):
                continue
        
        # Method 2: Extract from HTML - Card titles with links
        if not article_links:
            # Try CSS selectors for article links
            card_links = response.css('.Card-Title a::attr(href), h2.Card-Title a::attr(href), .Card a::attr(href)').getall()
            article_links.extend(card_links)
        
        # Remove duplicates and filter out non-article links
        unique_links = []
        seen = set()
        for link in article_links:
            if link and link not in seen:
                # Filter out common non-article links
                skip_patterns = ['/buscador', '/tag/', '/author/', '/category/', '#', 'javascript:', 
                               '/login', '/suscripcion', '/terminos', '/ayuda']
                
                link_lower = link.lower()
                if any(skip in link_lower for skip in skip_patterns):
                    continue
                
                # El Espectador article URLs typically have structure like /colombia-20/... or /judicial/...
                # Skip if it's just a section page (no article slug)
                if link.count('/') < 3:
                    continue
                
                unique_links.append(link)
                seen.add(link)
        
        self.logger.info(f'Found {len(unique_links)} article links from {source}')
        
        # Follow article links
        for link in unique_links[:10]:  # Limit to first 10 results per source
            if link:
                # Make absolute URL if relative
                absolute_url = response.urljoin(link)
                self.logger.debug(f'Following link: {absolute_url}')
                yield scrapy.Request(
                    url=absolute_url,
                    callback=self.parse_article,
                    meta={
                        'source': source,
                        'search_term': search_term
                    },
                    errback=self.handle_error
                )
        
        if not unique_links:
            self.logger.warning(f'No article links found on {source} search page. Response length: {len(response.text)}')
            # Save response for debugging
            self.logger.debug(f'First 500 chars of response: {response.text[:500]}')
    
    def parse_article(self, response):
        """
        Parse individual article page and extract relevant data.
        
        El Espectador article structure:
        - Title: h1.Title.ArticleHeader-Title or from structured data
        - Date: div.Datetime.ArticleHeader-Date or from structured data
        - Author: div.ArticleHeader-Author or from structured data
        - Content: p.font--secondary or from structured data articleBody
        """
        source = response.meta['source']
        search_term = response.meta['search_term']
        
        self.logger.info(f'Parsing article from {source}: {response.url}')
        
        # Extract title
        title = (response.css('h1.Title.ArticleHeader-Title::text').get() or
                response.css('h1.ArticleHeader-Title::text').get() or
                response.css('h1::text').get() or
                response.css('meta[property="og:title"]::attr(content)').get())
        
        # Extract date - try multiple sources
        date = None
        # Try from HTML
        date_text = response.css('div.Datetime.ArticleHeader-Date::text, .ArticleHeader-Date::text').get()
        if date_text:
            # Parse date format like "03 de noviembre de 2025 - 08:15 p. m."
            date = self._parse_el_espectador_date(date_text)
        
        # Try from structured data
        if not date:
            structured_data_scripts = response.css('script[type="application/ld+json"]::text').getall()
            for script_text in structured_data_scripts:
                try:
                    data = json.loads(script_text)
                    if isinstance(data, dict) and data.get('@type') == 'NewsArticle':
                        date = data.get('datePublished') or data.get('dateModified')
                        if date:
                            break
                except (json.JSONDecodeError, KeyError, TypeError):
                    continue
        
        # Try meta tags as fallback
        if not date:
            date = response.css('meta[property="article:published_time"]::attr(content)').get()
        
        # Extract author
        author = (response.css('div.ArticleHeader-Author::text').get() or
                 response.css('.ArticleHeader-ContainerAuthor .ArticleHeader-Author::text').get() or
                 response.css('meta[name="author"]::attr(content)').get())
        
        # Extract from structured data if not found
        if not author:
            structured_data_scripts = response.css('script[type="application/ld+json"]::text').getall()
            for script_text in structured_data_scripts:
                try:
                    data = json.loads(script_text)
                    if isinstance(data, dict) and data.get('@type') == 'NewsArticle':
                        authors = data.get('author', [])
                        if authors:
                            if isinstance(authors, list) and len(authors) > 0:
                                author_obj = authors[0]
                                if isinstance(author_obj, dict):
                                    author = author_obj.get('name', '')
                            elif isinstance(authors, dict):
                                author = authors.get('name', '')
                        if author:
                            break
                except (json.JSONDecodeError, KeyError, TypeError):
                    continue
        
        # Extract article content/paragraphs
        paragraphs = []
        
        # Method 1: Try structured data first (most reliable)
        structured_data_scripts = response.css('script[type="application/ld+json"]::text').getall()
        for script_text in structured_data_scripts:
            try:
                data = json.loads(script_text)
                if isinstance(data, dict) and data.get('@type') == 'NewsArticle':
                    article_body = data.get('articleBody', '')
                    if article_body:
                        # Split by paragraphs (double newlines or <p> tags if present)
                        paras = re.split(r'\n\s*\n', article_body)
                        paragraphs = [p.strip() for p in paras if p.strip() and len(p.strip()) > 50]
                        break
            except (json.JSONDecodeError, KeyError, TypeError):
                continue
        
        # Method 2: Extract from HTML if structured data didn't work
        if not paragraphs:
            # El Espectador uses p.font--secondary for article content
            paragraphs = response.css('div.Article-Content p.font--secondary::text, article p.font--secondary::text, .Article-Content p::text').getall()
            
            # Filter out empty and very short paragraphs
            paragraphs = [p.strip() for p in paragraphs if p and len(p.strip()) > 50]
            
            # Additional filtering for navigation/footer text
            skip_phrases = [
                'regístrate', 'boletines', 'google news', 'whatsapp', 
                'compartir', 'guardar', 'ingrese', 'regístrese', 
                'suscripción', 'exclusivo', 'suscriptor', 'sigue toda',
                'redacción', 'comentar', 'relacionadas', 'recomendadas',
                'publicidad', 'cookies', 'política de privacidad'
            ]
            paragraphs = [
                p for p in paragraphs 
                if not any(phrase in p.lower() for phrase in skip_phrases)
            ]
        
        # Log first few paragraphs for debugging
        sample_paras = [p[:100] for p in paragraphs[:3] if p] if paragraphs else []
        self.logger.info(f'Extracted from {source}: title={title[:80] if title else "None"}, paragraphs={len(paragraphs)}, date={date}, sample={sample_paras}')
        
        # Check if search term is in title (case-insensitive)
        title_contains_term = False
        if title:
            title_lower = title.lower()
            search_term_lower = search_term.lower()
            
            self.logger.debug(f'Checking title match: title="{title[:100]}", search_term="{search_term}"')
            
            # Direct match
            if search_term_lower in title_lower:
                title_contains_term = True
                self.logger.info(f'✓ Title direct match: "{title[:80]}"')
            # Handle plural/singular variations for "Sanción Propia" / "Sanciones Propias"
            elif 'sancion' in search_term_lower and 'propia' in search_term_lower:
                has_sancion = 'sancion' in title_lower
                has_propia = 'propia' in title_lower
                self.logger.debug(f'Title check: has_sancion={has_sancion}, has_propia={has_propia}')
                if has_sancion and has_propia:
                    title_contains_term = True
                    self.logger.info(f'✓ Title match found (plural/singular variation): "{title[:80]}"')
        
        # Filter paragraphs containing the search term
        snippets = self._extract_snippets(paragraphs, search_term)
        
        self.logger.info(f'Article from {source}: title={title[:50] if title else None}, title_has_term={title_contains_term}, snippets={len(snippets)}, date={date}')
        
        # Only create item if we found the search term in title OR body
        if title_contains_term or snippets:
            # Check if date is in our range (but be more lenient - if date can't be parsed, include it)
            date_in_range = self._is_date_in_range(date)
            self.logger.info(f'Date check for {source}: date={date}, in_range={date_in_range}, range={self.start_date} to {self.end_date}')
            
            if date_in_range:
                item = NewsArticleItem()
                item['source'] = source
                item['title'] = self._clean_text(title) if title else 'N/A'
                item['url'] = response.url
                item['publication_date'] = date if date else 'N/A'
                item['author'] = self._clean_text(author) if author else 'N/A'
                
                # If found in title but not body, add title as snippet
                if title_contains_term and not snippets:
                    snippets = [f"Found in title: {self._clean_text(title)}"]
                
                item['snippets'] = snippets
                item['search_term'] = search_term
                item['scraped_at'] = datetime.now().isoformat()
                
                self.logger.info(f'✓ Yielding item from {source}: {item["title"][:50]}')
                yield item
            else:
                self.logger.info(f'✗ Article date {date} not in range {self.start_date} to {self.end_date}')
        else:
            # Log first few paragraphs to help debug
            sample_text = ' '.join([p[:100] for p in paragraphs[:3] if p])
            self.logger.info(f'✗ No snippets found containing "{search_term}" in article from {source}. Sample text: {sample_text[:200]}')
    
    def _parse_el_espectador_date(self, date_text):
        """
        Parse El Espectador date format: "03 de noviembre de 2025 - 08:15 p. m."
        Returns ISO format string or None if parsing fails.
        """
        if not date_text:
            return None
        
        try:
            # Spanish month names mapping
            months = {
                'enero': '01', 'febrero': '02', 'marzo': '03', 'abril': '04',
                'mayo': '05', 'junio': '06', 'julio': '07', 'agosto': '08',
                'septiembre': '09', 'octubre': '10', 'noviembre': '11', 'diciembre': '12'
            }
            
            # Clean the date text
            date_text = date_text.strip()
            
            # Extract date part (before the dash)
            if ' - ' in date_text:
                date_part = date_text.split(' - ')[0].strip()
            else:
                date_part = date_text
            
            # Parse format: "03 de noviembre de 2025"
            parts = date_part.split(' de ')
            if len(parts) == 3:
                day = parts[0].strip().zfill(2)
                month_name = parts[1].strip().lower()
                year = parts[2].strip()
                
                month = months.get(month_name)
                if month:
                    return f'{year}-{month}-{day}'
        except Exception as e:
            self.logger.warning(f'Could not parse El Espectador date format: {date_text}. Error: {e}')
        
        return None
    
    def _extract_snippets(self, paragraphs, search_term):
        """
        Extract paragraphs containing the search term (case-insensitive).
        Handles plural/singular variations.
        
        Returns a list of cleaned paragraph texts.
        """
        snippets = []
        search_term_lower = search_term.lower()
        
        # Filter out common non-content text patterns
        skip_patterns = [
            'cookie', 'navegación', 'datos', 'portal', 'temas del día',
            'suscríbete', 'iniciar sesión', 'política de privacidad',
            'términos', 'condiciones', 'siguiente', 'anterior', 'compartir',
            'comentar', 'relacionadas', 'recomendadas', 'publicidad'
        ]
        
        # Check if we need to handle plural/singular variations
        check_plural = 'sancion' in search_term_lower and 'propia' in search_term_lower
        
        for para in paragraphs:
            if para:
                para_lower = para.lower()
                # Skip if it's clearly navigation/footer text
                if any(pattern in para_lower for pattern in skip_patterns):
                    continue
                # Skip very short paragraphs (likely navigation)
                if len(para.strip()) < 50:
                    continue
                
                # Check if search term is in paragraph
                found = False
                if search_term_lower in para_lower:
                    found = True
                # Handle plural/singular variations for "Sanción Propia" / "Sanciones Propias"
                elif check_plural and 'sancion' in para_lower and 'propia' in para_lower:
                    found = True
                
                if found:
                    cleaned = self._clean_text(para)
                    if cleaned and len(cleaned) > 50:  # Only keep substantial snippets
                        snippets.append(cleaned)
        
        return snippets
    
    def _clean_text(self, text):
        """Remove extra whitespace and clean text."""
        if not text:
            return ''
        # Remove multiple spaces and newlines
        cleaned = re.sub(r'\s+', ' ', text)
        return cleaned.strip()
    
    def _is_date_in_range(self, date_string):
        """
        Check if the article date falls within our target range.
        Returns True if in range or if date cannot be parsed (to be safe).
        """
        if not date_string:
            return True  # Include if we can't determine date
        
        try:
            # Try multiple date formats
            article_date = None
            
            # Try ISO format with time
            if 'T' in date_string:
                try:
                    article_date = datetime.fromisoformat(date_string.replace('Z', '+00:00'))
                except:
                    pass
            
            # Try various date formats
            date_formats = [
                '%Y-%m-%d',
                '%Y-%m-%d %H:%M:%S',
                '%d/%m/%Y',
                '%m/%d/%Y',
                '%Y-%m-%dT%H:%M:%S',
                '%Y-%m-%dT%H:%M:%S%z',
                '%d-%m-%Y',
            ]
            
            if not article_date:
                for fmt in date_formats:
                    try:
                        article_date = datetime.strptime(date_string[:19], fmt)
                        break
                    except:
                        continue
            
            if not article_date:
                self.logger.warning(f'Could not parse date format: {date_string}')
                return True  # Include if we can't parse
            
            start = datetime.strptime(self.start_date, '%Y-%m-%d')
            end = datetime.strptime(self.end_date, '%Y-%m-%d')
            
            # Normalize to date only for comparison
            article_date_only = article_date.date()
            start_date_only = start.date()
            end_date_only = end.date()
            
            return start_date_only <= article_date_only <= end_date_only
        except Exception as e:
            self.logger.warning(f'Could not parse date: {date_string}. Error: {e}')
            return True  # Include if we can't parse
    
    def handle_error(self, failure):
        """Handle request errors gracefully."""
        self.logger.error(f'Request failed: {failure.request.url}')
        self.logger.error(f'Error: {failure.value}')

