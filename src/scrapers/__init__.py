from src.scrapers.iranhrs import scrape_iranhrs
from src.scrapers.hra import scrape_hra
from src.scrapers.hengaw import scrape_hengaw
from src.scrapers.radiofarda import scrape_radiofarda

SCRAPER_REGISTRY = {
    "iranhrs": scrape_iranhrs,
    "hra": scrape_hra,
    "hengaw": scrape_hengaw,
    "radiofarda": scrape_radiofarda,
}
