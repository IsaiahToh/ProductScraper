#!/usr/bin/env python3
"""
GovTech Products Scraper with AI-powered extraction using Ollama
"""

import asyncio
import json
import re
import time
from datetime import datetime
from playwright.async_api import async_playwright
import ollama
import pandas as pd


class GovTechScraper:
    def __init__(self, base_url="https://www.developer.tech.gov.sg/products", headless=True):
        self.base_url = base_url
        self.headless = headless
        self.products_data = []
        
    async def scrape_product_links(self, page):
        print(f"Navigating to {self.base_url}...")
        await page.goto(self.base_url, wait_until="domcontentloaded", timeout=60000)
        
        print("Waiting for products to load...")
        await asyncio.sleep(5)
        
        page_html = await page.content()
        if "sgds-thumbnail-card" in page_html:
            print("Found sgds-thumbnail-card in HTML")
        else:
            print("sgds-thumbnail-card not found, checking for alternatives...")
        
        product_links = await page.evaluate("""
            () => {
                const links = [];
                const cards = document.querySelectorAll('sgds-thumbnail-card');
                console.log('Found cards:', cards.length);
                
                cards.forEach(card => {
                    let link = card.querySelector('a[slot="link"]');
                    if (!link) {
                        link = card.querySelector('a');
                    }
                    if (link && link.href) {
                        links.push({
                            url: link.href,
                            title: link.textContent.trim() || 'Untitled'
                        });
                    }
                });
                
                if (links.length === 0) {
                    const allLinks = document.querySelectorAll('a[href*="/products/"]');
                    allLinks.forEach(link => {
                        if (link.href && link.href.includes('/products/') && !link.href.endsWith('/products')) {
                            links.push({
                                url: link.href,
                                title: link.textContent.trim() || 'Untitled'
                            });
                        }
                    });
                }
                
                return links;
            }
        """)
        
        print(f"Found {len(product_links)} products")
        return product_links
    
    async def scrape_product_details(self, page, product_url):
        print(f"\nScraping: {product_url}")
        
        try:
            await page.goto(product_url, wait_until="domcontentloaded", timeout=60000)
            await asyncio.sleep(2)
            
            try:
                view_features_button = page.locator('button:has-text("View Features"), a:has-text("View Features")')
                if await view_features_button.count() > 0:
                    print("  Clicking 'View Features'...")
                    await view_features_button.first.click()
                    await asyncio.sleep(2)
            except Exception as e:
                print(f"  No 'View Features' button found: {e}")
            
            page_content = await page.evaluate("""
                () => {
                    const elementsToRemove = document.querySelectorAll('script, style, nav, footer, [hidden]');
                    elementsToRemove.forEach(el => el.remove());
                    const mainContent = document.querySelector('main') || document.body;
                    return mainContent.innerText;
                }
            """)
            
            getting_started_content = ""
            try:
                print("  Navigating to 'Getting Started'...")
                getting_started_link = page.locator('a:has-text("Getting Started"), a:has-text("Get Started"), a[href*="getting-started"]')
                
                if await getting_started_link.count() > 0:
                    await getting_started_link.first.click()
                    await asyncio.sleep(2)
                    
                    getting_started_content = await page.evaluate("""
                        () => {
                            const elementsToRemove = document.querySelectorAll('script, style, nav, footer, [hidden]');
                            elementsToRemove.forEach(el => el.remove());
                            const mainContent = document.querySelector('main') || document.body;
                            return mainContent.innerText;
                        }
                    """)
                    print("  Getting Started content extracted")
                else:
                    print("  No 'Getting Started' link found")
            except Exception as e:
                print(f"  Could not access Getting Started page: {e}")
            
            return {
                "url": product_url,
                "raw_content": page_content,
                "getting_started_content": getting_started_content
            }
            
        except Exception as e:
            print(f"  Error scraping {product_url}: {e}")
            return None
    
    def call_ai(self, prompt, max_tokens=500):
        try:
            response = ollama.chat(
                model='llama3.2',
                messages=[{'role': 'user', 'content': prompt}],
                options={'temperature': 0.3, 'num_predict': max_tokens}
            )
            text = response['message']['content'].strip()
            return text
        except Exception as e:
            print(f"    AI call failed: {e}")
            return None
    
    def extract_with_ai(self, product_data):
        if not product_data or not product_data.get("raw_content"):
            return None
        
        url = product_data["url"]
        raw_content = product_data["raw_content"][:8000]
        getting_started_content = product_data.get("getting_started_content", "")[:4000]
        
        print(f"  Processing with AI...")
        
        extracted_data = {"url": url}
        
        print("    Extracting product name...")
        name_prompt = f"""Extract ONLY the product name from this content. Do not include any preamble like "Here is" or "The product name is". Just return the name directly.

Content:
{raw_content[:1000]}

Product name:"""
        
        product_name = self.call_ai(name_prompt, max_tokens=50)
        if product_name:
            extracted_data["product_name"] = product_name.strip('"').strip()
        
        print("    Generating description...")
        desc_prompt = f"""Write a brief 1-2 sentence description explaining what this product is and its main purpose. Be concise and clear.

Do not start with phrases like "Here is", "Based on", or "Sure". Start directly with the description.

Content:
{raw_content}

Description:"""
        
        description = self.call_ai(desc_prompt, max_tokens=150)
        if description:
            extracted_data["description"] = description
        
        print("    Analyzing features...")
        features_prompt = f"""Analyze the key features from this product page. For EACH feature:

1. Identify the feature name
2. Write 3-5 sentences explaining: what the feature does, what problems it solves, and its practical impact on users

Be accurate and true to what the feature actually does. Don't invent statistics - focus on the real functionality and benefits.

Format each feature exactly like this example:
API Integration | This feature allows developers to connect the platform with external applications and services through RESTful APIs. It solves the problem of data silos by enabling seamless data exchange between systems. Users can automate workflows and extend functionality without manual intervention. The impact is improved efficiency and better integration with existing tools in the development workflow.

Do not write "Feature Name | Analysis" as a template. Write actual feature names and actual detailed analysis.
Do not include introductory text. Start directly with the first feature in the format shown above.

Content:
{raw_content}

Features:"""
        
        features_text = self.call_ai(features_prompt, max_tokens=2000)
        if features_text:
            features = []
            for line in features_text.split('\n'):
                line = line.strip()
                if '|' in line and line and not line.lower().startswith('feature'):
                    parts = line.split('|', 1)
                    if len(parts) == 2:
                        name = parts[0].strip().strip('-').strip('*').strip().strip('.')
                        analysis = parts[1].strip()
                        if (name and analysis and 
                            name.lower() != 'feature name' and 
                            analysis.lower() != 'analysis' and
                            len(analysis) > 50):
                            features.append({"name": name, "analysis": analysis})
            extracted_data["features"] = features if features else ["No detailed features found"]
        
        print("    Extracting tech stack...")
        tech_prompt = f"""List the technologies, frameworks, programming languages, and platforms used to build this product. Return as a simple comma-separated list.

Do not include phrases like "Here is the list" or "The technologies are". Just return the comma-separated list directly.

Content:
{raw_content}

Technologies:"""
        
        tech_text = self.call_ai(tech_prompt, max_tokens=200)
        if tech_text:
            tech_stack = [t.strip() for t in tech_text.split(',') if t.strip()]
            extracted_data["tech_stack"] = tech_stack if tech_stack else ["Not specified"]
        
        print("    Extracting prerequisites...")
        prereq_prompt = f"""Extract ONLY the prerequisites and requirements explicitly mentioned in the Getting Started content below. List each requirement clearly and concisely. Do not add extra requirements or assumptions - stick to what is actually stated in the content.

Format: One requirement per line, worded clearly.

Do not include introductory phrases like "Here are the requirements" or "According to". Start directly with the first requirement.

Getting Started Content:
{getting_started_content}

Requirements:"""
        
        prereq_text = self.call_ai(prereq_prompt, max_tokens=250)
        if prereq_text:
            prereqs = []
            for p in prereq_text.split('\n'):
                p = p.strip().strip('-').strip('*').strip()
                p = re.sub(r'^\d+[\.\)]\s*', '', p)
                if p:
                    prereqs.append(p)
            extracted_data["prerequisites"] = prereqs if prereqs else ["No specific prerequisites mentioned"]
        
        print("    Generating business use cases...")
        usecase_prompt = f"""Write 3-5 practical examples of how different project teams or roles would use this product in their daily work.

Format each as: "For [team/role]: [what they would use it for and how it helps them]"

Be realistic and practical. Focus on actual usage scenarios rather than statistics.

Do not include introductory text like "Here are the use cases" or "Based on the product". Start directly with the first use case.

Product Content:
{raw_content}

Use cases:"""
        
        usecase_text = self.call_ai(usecase_prompt, max_tokens=600)
        if usecase_text:
            usecases = []
            for u in usecase_text.split('\n'):
                u = u.strip().strip('-').strip('*').strip()
                u = re.sub(r'^\d+[\.\)]\s*', '', u)
                if u and 'for' in u.lower():
                    usecases.append(u)
            extracted_data["business_use_cases"] = usecases if usecases else ["No specific use cases identified"]
        
        print(f"  AI extraction complete")
        return extracted_data
    
    async def scrape_all(self, limit=None):
        print("Starting GovTech Products Scraper")
        print("=" * 60)
        
        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=self.headless)
            context = await browser.new_context(
                viewport={"width": 1920, "height": 1080},
                user_agent="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36"
            )
            page = await context.new_page()
            
            try:
                product_links = await self.scrape_product_links(page)
                
                if limit:
                    product_links = product_links[:limit]
                    print(f"\nTesting mode: Processing first {limit} products only")
                
                for idx, product in enumerate(product_links, 1):
                    print(f"\n[{idx}/{len(product_links)}] Processing: {product['title']}")
                    
                    product_data = await self.scrape_product_details(page, product['url'])
                    
                    if product_data:
                        extracted = self.extract_with_ai(product_data)
                        
                        if extracted:
                            self.products_data.append(extracted)
                            print(f"  Data saved for: {extracted.get('product_name', 'Unknown')}")
                        else:
                            print(f"  Skipping due to extraction failure")
                    
                    if idx < len(product_links):
                        await asyncio.sleep(1)
                
            finally:
                await browser.close()
        
        print("\n" + "=" * 60)
        print(f"Scraping complete! Processed {len(self.products_data)} products")
        return self.products_data
    
    def save_to_json(self, filename="govtech_products.json"):
        with open(filename, 'w', encoding='utf-8') as f:
            json.dump(self.products_data, f, indent=2, ensure_ascii=False)
        print(f"Data saved to {filename}")
    
    def save_to_csv(self, filename="govtech_products.csv"):
        if not self.products_data:
            print("No data to save")
            return
        
        flattened_data = []
        for product in self.products_data:
            flat_product = product.copy()
            for key, value in flat_product.items():
                if isinstance(value, list):
                    if value and isinstance(value[0], dict):
                        formatted_items = []
                        for idx, item in enumerate(value, 1):
                            name = item.get('name', f'Feature {idx}')
                            analysis = item.get('analysis', '')
                            formatted_items.append(f"{idx}. {name}\n   {analysis}")
                        flat_product[key] = "\n\n".join(formatted_items)
                    else:
                        flat_product[key] = "\n".join([f"{i}. {item}" for i, item in enumerate(value, 1)]) if value else "N/A"
            flattened_data.append(flat_product)
        
        df = pd.DataFrame(flattened_data)
        df.to_csv(filename, index=False, encoding='utf-8')
        print(f"Data saved to {filename}")
    
    def save_to_excel(self, filename="govtech_products.xlsx"):
        if not self.products_data:
            print("No data to save")
            return
        
        flattened_data = []
        for product in self.products_data:
            flat_product = product.copy()
            for key, value in flat_product.items():
                if isinstance(value, list):
                    if value and isinstance(value[0], dict):
                        formatted_items = []
                        for idx, item in enumerate(value, 1):
                            name = item.get('name', f'Feature {idx}')
                            analysis = item.get('analysis', '')
                            formatted_items.append(f"{idx}. {name}\n   {analysis}")
                        flat_product[key] = "\n\n".join(formatted_items)
                    else:
                        flat_product[key] = "\n".join([f"{i}. {item}" for i, item in enumerate(value, 1)]) if value else "N/A"
            flattened_data.append(flat_product)
        
        df = pd.DataFrame(flattened_data)
        
        with pd.ExcelWriter(filename, engine='xlsxwriter') as writer:
            df.to_excel(writer, index=False, sheet_name='Products')
            
            workbook = writer.book
            worksheet = writer.sheets['Products']
            
            header_format = workbook.add_format({
                'bold': True,
                'text_wrap': True,
                'valign': 'top',
                'fg_color': '#4472C4',
                'font_color': 'white',
                'border': 1
            })
            
            cell_format = workbook.add_format({
                'text_wrap': True,
                'valign': 'top',
                'border': 1
            })
            
            column_widths = {
                'product_name': 25,
                'description': 50,
                'features': 80,
                'tech_stack': 30,
                'prerequisites': 40,
                'business_use_cases': 60,
                'url': 50
            }
            
            for idx, col in enumerate(df.columns):
                worksheet.write(0, idx, col, header_format)
                width = column_widths.get(col, 30)
                worksheet.set_column(idx, idx, width, cell_format)
            
            worksheet.set_row(0, 30)
            for row_num in range(1, len(df) + 1):
                worksheet.set_row(row_num, None)
        
        print(f"Data saved to {filename}")


async def main():
    scraper = GovTechScraper(headless=True)
    
    print("FULL SCRAPE MODE: Processing all 85 products")
    print()
    
    await scraper.scrape_all()
    
    if scraper.products_data:
        scraper.save_to_json()
        scraper.save_to_csv()
        scraper.save_to_excel()
        
        print("\nSample data:")
        print(json.dumps(scraper.products_data[0], indent=2))
    else:
        print("\nNo data was scraped")


if __name__ == "__main__":
    asyncio.run(main())
