# Define here the models for your scraped items
#
# See documentation in:
# https://docs.scrapy.org/en/latest/topics/items.html

import scrapy


class NewsArticleItem(scrapy.Item):
    """
    Item representing a news article snippet containing search terms.
    
    Think of this as a TypeScript interface - it defines the shape of our data:
    interface NewsArticleItem {
        source: string;
        title: string;
        url: string;
        publication_date: string;
        author: string;
        snippets: string[];
        search_term: string;
        scraped_at: string;
    }
    """
    
    # Source website name
    source = scrapy.Field()
    
    # Article title
    title = scrapy.Field()
    
    # Article URL
    url = scrapy.Field()
    
    # Publication date (will be stored as ISO format string)
    publication_date = scrapy.Field()
    
    # Author name(s)
    author = scrapy.Field()
    
    # Paragraphs/snippets containing the search term
    snippets = scrapy.Field()
    
    # The search term that was found
    search_term = scrapy.Field()
    
    # Timestamp when we scraped this
    scraped_at = scrapy.Field()