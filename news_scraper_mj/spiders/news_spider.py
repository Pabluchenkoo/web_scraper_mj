"""
News Spider for scraping articles containing specific terms from multiple news sources.

This spider searches for 'Sanción Propia' in Colombian and international news sources
within a specific date range (15-19 September 2025).
"""

import scrapy
from datetime import datetime
from news_scraper_mj.items import NewsArticleItem
import re
from urllib.parse import quote


class NewsSpider(scrapy.Spider):
    name = 'news_spider'
    
    # Search configuration
    search_terms = ['Sanción Propia']
    start_date = '2025-09-15'
    end_date = '2025-09-19'
    
    custom_settings = {
        'ROBOTSTXT_OBEY': False,  # Disabled for testing - sites may block if abused
        'CONCURRENT_REQUESTS': 8,
        'DOWNLOAD_DELAY': 2,  # Be polite - 2 seconds between requests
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
        Build search URLs for each news source.
        
        Analogy: This is like creating a list of addresses for our mail carrier.
        Each news site has a different "address format" for their search pages.
        """
        urls = []
        
        # El Tiempo (Colombia) - Using the correct URL format
        for term in self.search_terms:
            # URL encode the search term
            encoded_term = quote(term.replace(" ", "-"))
            urls.append({
                'url': f'https://www.eltiempo.com/buscar/?q={encoded_term}&sort_search=&categories_ids_or=&multiFields=&articleTypes=especial_modular%2Cespecial-tipo-d%2Cdefault%2Cgallery%2Cvideo_detail%2Cplay_video_detail%2Cpremium%2Copinion%2Cobituario%2Ccarta%2Cpodcast%2Ceditorial%2Cforo%2Ccaricatura%2Cinfografia&from=&until=',
                'source': 'El Tiempo',
                'term': term
            })
        
        # Temporarily disabled other sources - focusing on El Tiempo only
        # Uncomment below when ready to add more sources
        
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
        
        This is the trickiest part - each news site structures their search results differently.
        We'll need site-specific logic here.
        """
        source = response.meta['source']
        search_term = response.meta['search_term']
        
        self.logger.info(f'Parsing search results from {source} for term: {search_term}')
        self.logger.info(f'Response status: {response.status}, URL: {response.url}')
        
        # Site-specific parsing logic
        if source == 'El Tiempo':
            # Based on the actual search results page structure from the web search
            # The search results show articles with h3 headings containing links
            # Try to get links from article headings in search results
            article_links = response.css('h3 a::attr(href), article h3 a::attr(href), .result-item h3 a::attr(href), .search-result h3 a::attr(href)').getall()
            
            # If that doesn't work, try broader selectors but filter out category pages
            if not article_links:
                all_links = response.css('article a::attr(href), a[href*="/proceso-de-paz/"]::attr(href), a[href*="/justicia/"]::attr(href), a[href*="/bogota/"]::attr(href), h3 a::attr(href), h2 a::attr(href)').getall()
                # Filter out category/section pages (they usually don't have article IDs in URL)
                article_links = [link for link in all_links if link and any(char.isdigit() for char in link) and '/noticias/' not in link]
        elif source == 'El Espectador':
            article_links = response.css('.search-result h2 a::attr(href), article a::attr(href), a[href*="/noticias/"]::attr(href)').getall()
        elif source == 'Semana':
            article_links = response.css('.article-card a::attr(href), article a::attr(href), a[href*="/noticias/"]::attr(href)').getall()
        elif source == 'BBC':
            article_links = response.css('a[class*="ssrcss"]::attr(href), article a::attr(href)').getall()
        else:
            # Generic fallback - try to find article links
            article_links = response.css('article a::attr(href), .article a::attr(href), a[href*="/noticias/"]::attr(href), a[href*="/articulo/"]::attr(href)').getall()
        
        # Remove duplicates and filter out non-article links
        unique_links = []
        seen = set()
        for link in article_links:
            if link and link not in seen:
                # Filter out common non-article links and category pages
                skip_patterns = ['/buscar', '/tag/', '/author/', '/category/', '#', 'javascript:', 
                               '/noticias/', '/justicia/', '/economia/', '/cultura/', '/colombia/',
                               '/bogota/', '/politica/', '/deportes/', '/vida/', '/salud/']
                
                # Skip if it's a category page (no article ID in URL)
                # Category pages usually end with just the category name
                link_lower = link.lower()
                if any(skip in link_lower for skip in skip_patterns):
                    # But allow if it has an article ID (numbers in the URL path)
                    if not any(char.isdigit() for char in link.split('/')[-1]):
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
        
        Analogy: This is like opening an envelope and extracting the specific
        information we need - title, date, author, and paragraphs with our term.
        """
        source = response.meta['source']
        search_term = response.meta['search_term']
        
        self.logger.info(f'Parsing article from {source}: {response.url}')
        
        # Extract article data (site-specific selectors)
        # Use more specific selectors to avoid navigation/footer text
        if source == 'El Tiempo':
            # Get title - El Tiempo uses h1.c-articulo__titulo
            title = (response.css('h1.c-articulo__titulo::text').get() or
                    response.css('h1::text').get() or
                    response.css('meta[property="og:title"]::attr(content)').get())
            
            date = response.css('time::attr(datetime), meta[property="article:published_time"]::attr(content)').get()
            author = response.css('.c-articulo__autor__nombre::text, meta[name="author"]::attr(content)').get()
            
            # El Tiempo article content is in div.paragraph inside div.c-cuerpo
            # Get all paragraph divs from the article body
            paragraphs = response.css('div.c-cuerpo div.paragraph::text').getall()
            
            # Filter out empty paragraphs and very short ones
            paragraphs = [p.strip() for p in paragraphs if p and len(p.strip()) > 50]
            
            # Additional filtering for navigation/footer text
            skip_phrases = [
                'regístrate', 'boletines', 'google news', 'whatsapp', 
                'compartir', 'guardar', 'ingrese', 'regístrese', 
                'suscripción', 'exclusivo', 'suscriptor', 'sigue toda',
                'redacción política', 'juan pablo', 'penagos ramírez'
            ]
            paragraphs = [
                p for p in paragraphs 
                if not any(phrase in p.lower() for phrase in skip_phrases)
            ]
            
            # If we still don't have enough, try alternative selectors
            if len(paragraphs) < 3:
                # Try getting text from paragraph divs using XPath
                xpath_paras = response.xpath(
                    '//div[@class="c-cuerpo"]//div[contains(@class, "paragraph")]'
                    '[not(contains(@class, "related-links"))]'
                    '[string-length(text()) > 50]'
                    '/text()[normalize-space()]'
                ).getall()
                if xpath_paras:
                    paragraphs = [p.strip() for p in xpath_paras if p.strip()]
            
        elif source == 'El Espectador':
            title = response.css('h1::text, article h1::text').get()
            date = response.css('time::attr(datetime), meta[property="article:published_time"]::attr(content)').get()
            author = response.css('.author::text, [class*="author"]::text, meta[name="author"]::attr(content)').get()
            paragraphs = response.css('.article-content p::text, article .content p::text, article [class*="article"] p::text').getall()
            if len(paragraphs) < 3:
                paragraphs = response.css('article p::text').getall()
            
        elif source == 'BBC':
            title = response.css('h1::text, article h1::text').get()
            date = response.css('time::attr(datetime), meta[property="article:published_time"]::attr(content)').get()
            author = response.css('[class*="Author"]::text, meta[name="author"]::attr(content)').get()
            paragraphs = response.css('article [data-component="text-block"] p::text, article p::text').getall()
            
        elif source == 'Portafolio':
            title = response.css('h1::text, article h1::text, .article-title::text').get()
            date = response.css('time::attr(datetime), meta[property="article:published_time"]::attr(content)').get()
            author = response.css('.author::text, [class*="author"]::text, meta[name="author"]::attr(content)').get()
            paragraphs = response.css('article .article-body p::text, article .content p::text, article [class*="article-content"] p::text').getall()
            if len(paragraphs) < 3:
                paragraphs = response.css('article p::text').getall()
            
        else:
            # Generic extraction - prefer article tag content
            title = response.css('h1::text, article h1::text').get()
            date = response.css('time::attr(datetime), meta[property="article:published_time"]::attr(content)').get()
            author = response.css('.author::text, [class*="author"]::text, meta[name="author"]::attr(content)').get()
            paragraphs = response.css('article .article-body p::text, article .content p::text, article p::text').getall()
            if len(paragraphs) < 3:
                paragraphs = response.css('article p::text').getall()
        
        # Log first few paragraphs for debugging
        sample_paras = [p[:100] for p in paragraphs[:3] if p] if paragraphs else []
        self.logger.info(f'Extracted from {source}: title={title[:80] if title else "None"}, paragraphs={len(paragraphs)}, date={date}, sample={sample_paras}')
        
        # Check if search term is in title (case-insensitive)
        # Handle both singular and plural forms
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
                # Check for both singular and plural - both words must be present
                # This handles: "sanciones propias", "sancion propia", "sanciones propia", etc.
                has_sancion = 'sancion' in title_lower
                has_propia = 'propia' in title_lower
                self.logger.debug(f'Title check: has_sancion={has_sancion}, has_propia={has_propia}')
                if has_sancion and has_propia:
                    title_contains_term = True
                    self.logger.info(f'✓ Title match found (plural/singular variation): "{title[:80]}"')
                else:
                    self.logger.debug(f'✗ Title does not contain both words: sancion={has_sancion}, propia={has_propia}')
        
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