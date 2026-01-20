# GovTech Products Scraper

AI-powered web scraper that extracts and analyzes product information from the GovTech Developer Portal using Ollama for local AI processing.

## Features

- Scrapes 85+ GovTech products from developer.tech.gov.sg
- Uses Playwright for JavaScript-rendered content
- Local AI analysis with Ollama (llama3.2)
- Multi-stage extraction for accurate data
- Exports to JSON, CSV, and formatted Excel

## Requirements

- Python 3.8+
- Ollama with llama3.2 model
- Chrome/Chromium browser

## Installation

```bash
# Install Ollama and llama3.2 model
brew install ollama
ollama pull llama3.2

# Create virtual environment
python3 -m venv .venv
source .venv/bin/activate

# Install dependencies
pip install playwright ollama pandas xlsxwriter openpyxl
playwright install chromium
```

## Usage

```bash
# Activate virtual environment
source .venv/bin/activate

# Run scraper
python scrape.py
```

Output files:
- `govtech_products.json` - Raw structured data
- `govtech_products.csv` - Flat CSV format
- `govtech_products.xlsx` - Formatted Excel with text wrapping

## Extracted Data

For each product:
- Product name
- Description (AI-generated summary)
- Features (detailed analysis)
- Tech stack
- Prerequisites (from Getting Started page)
- Business use cases (AI-generated)
- Product URL

## License

MIT
