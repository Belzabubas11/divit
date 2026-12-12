"""Build web/data/etfs.json: 50 of the biggest and best-known US ETFs for the Library.
Ranking: fund assets from Yahoo Finance (Vanguard figures cover all share classes of the fund), top 45 +
5 famous names just outside (TLT, JEPI, IBIT, DIA, TQQQ). Fees, assets, issuer and category are pulled live
when the script runs; the plain-words text below is written by hand. Run: python tools/build_etfs.py"""
import datetime as dt
import json
import os
import sys
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from yf_setup import yf  # noqa: E402

# ticker: (short title, group, what it holds in plain words, who uses it / watch out)
E = {
 "VTI": ("Whole US stock market", "US stock market", "About 3,500+ US companies of every size, weighted by market value. Owning it is owning nearly the entire US market in one share.", "A one-fund core for US stocks. The biggest companies still dominate the weight."),
 "VOO": ("S&P 500", "US stock market", "The 500 largest US companies, weighted by market value (Apple, Microsoft, Nvidia… carry the most weight).", "The classic 'buy the market' fund at 0.03% a year. Same index as SPY and IVV."),
 "IVV": ("S&P 500", "US stock market", "The same S&P 500 index as VOO and SPY, run by BlackRock's iShares.", "Practically interchangeable with VOO; pick by broker or fee."),
 "SPY": ("S&P 500 (the original)", "US stock market", "The first US ETF (1993), tracking the S&P 500.", "The most traded ETF in the world, loved by traders and option users for its liquidity. Its fee is higher than VOO/IVV, so long-term holders often prefer those."),
 "ITOT": ("Whole US stock market", "US stock market", "S&P Total Market index: large, mid and small US companies.", "iShares' answer to VTI."),
 "SCHX": ("US large companies", "US stock market", "About 750 of the largest US companies (Dow Jones US Large-Cap index).", "Very similar to the S&P 500 at 0.03%."),
 "RSP": ("S&P 500, equal weight", "US stock market", "The same 500 companies, but each gets the same 0.2% weight, rebalanced every quarter.", "Less dependent on a few tech giants; has lagged when mega-caps lead."),
 "VT": ("Whole world stock market", "International", "About 9,000+ companies in developed and emerging markets, US included (roughly 60% US).", "The simplest single fund for global stocks."),
 "QQQ": ("Nasdaq-100", "Growth and tech", "The 100 largest non-financial companies listed on the Nasdaq: heavy in tech (Apple, Microsoft, Nvidia, Amazon, Alphabet, Meta).", "The famous tech-growth bet. More concentrated and more volatile than the S&P 500."),
 "QQQM": ("Nasdaq-100 (cheaper share)", "Growth and tech", "The same Nasdaq-100 index as QQQ with a lower fee.", "Built for buy-and-hold investors; QQQ stays the one traders use."),
 "VUG": ("US growth stocks", "Growth and tech", "Large US companies with faster-growing sales and earnings, mostly tech and consumer names.", "Higher expected growth, higher valuations, bigger swings."),
 "IWF": ("Russell 1000 Growth", "Growth and tech", "The growth half of the 1,000 largest US companies.", "Similar to VUG at a higher fee."),
 "IVW": ("S&P 500 Growth", "Growth and tech", "The growth-style half of the S&P 500.", "A growth tilt within the S&P 500."),
 "SCHG": ("US large-cap growth", "Growth and tech", "Large US growth companies (Dow Jones US Large-Cap Growth index).", "Low-cost growth fund, heavy in the biggest tech names."),
 "VGT": ("US technology sector", "Sectors", "US information-technology companies: software, chips, hardware.", "A pure tech bet; a few giants make up a large share."),
 "XLK": ("S&P 500 technology", "Sectors", "The technology companies inside the S&P 500.", "Very concentrated: the top 2–3 names can be over 40%."),
 "SMH": ("Semiconductors", "Sectors", "About 25 of the largest chip companies (Nvidia, TSMC, Broadcom, ASML…).", "The AI-chip cycle in one fund; very volatile."),
 "XLF": ("S&P 500 financials", "Sectors", "Banks, insurers, payment and asset-management companies in the S&P 500.", "Moves with interest rates and the economy."),
 "VNQ": ("US real estate (REITs)", "Sectors", "US real estate investment trusts: offices, flats, warehouses, data centres, towers.", "Pays higher dividends; sensitive to interest rates."),
 "VTV": ("US value stocks", "Dividend and value", "Large US companies priced cheaply relative to earnings and book value: banks, health care, industrials, energy.", "Often the opposite tilt to growth funds."),
 "IWD": ("Russell 1000 Value", "Dividend and value", "The value half of the 1,000 largest US companies.", "Similar to VTV at a higher fee."),
 "SCHD": ("US dividend payers", "Dividend and value", "About 100 US companies with long dividend records, strong cash flow and solid balance sheets.", "A favourite for income investors; less tech than the S&P 500."),
 "VIG": ("Dividend growers", "Dividend and value", "US companies that raised their dividend at least 10 years in a row (top-yielders excluded).", "Quality tilt; lower yield than VYM, steadier growth."),
 "VYM": ("High dividend yield", "Dividend and value", "US companies with above-average dividend yields.", "More income today; tilts to banks, energy, health care."),
 "VO": ("US mid-sized companies", "Size: mid and small", "Medium-sized US companies, the layer below the giants.", "More growth potential and more risk than large caps."),
 "IJH": ("S&P MidCap 400", "Size: mid and small", "The 400 companies of the S&P mid-cap index.", "Mid-caps with a profitability screen."),
 "VB": ("US small companies", "Size: mid and small", "Small US companies.", "Bigger swings; historically rewarded over long periods, with long dry spells."),
 "IJR": ("S&P SmallCap 600", "Size: mid and small", "600 small US companies that pass S&P's profit test.", "Higher-quality small caps than the Russell 2000."),
 "IWM": ("Russell 2000", "Size: mid and small", "The 2,000 smallest companies of the Russell 3000.", "The standard small-cap benchmark and a popular trading ETF; includes many loss-making firms."),
 "VXF": ("US stocks outside the S&P 500", "Size: mid and small", "Every US stock not in the S&P 500: mid and small companies.", "Pairs with VOO to build the whole market."),
 "VBR": ("US small-cap value", "Size: mid and small", "Small US companies priced cheaply.", "Combines two factors that have paid off long-term but can lag for years."),
 "VXUS": ("World stocks outside the US", "International", "About 8,000 companies in developed and emerging markets, excluding the US.", "Pairs with VTI for a global portfolio."),
 "VEA": ("Developed markets ex-US", "International", "Large and mid companies in Europe, Japan, Canada, Australia and other developed countries.", "No emerging markets."),
 "IEFA": ("Developed markets ex-US", "International", "Developed-market companies outside the US and Canada (MSCI EAFE IMI).", "iShares' low-cost version of EFA."),
 "EFA": ("MSCI EAFE", "International", "Large and mid companies in Europe, Australasia and the Far East.", "The older, pricier version of IEFA, still heavily traded."),
 "SCHF": ("International developed", "International", "Large and mid companies in developed countries outside the US.", "Low-fee alternative to VEA."),
 "VWO": ("Emerging markets", "International", "Companies in China, India, Taiwan, Brazil, Saudi Arabia and other emerging markets.", "Higher growth and higher political and currency risk."),
 "IEMG": ("Emerging markets", "International", "Emerging-market companies of all sizes (MSCI EM IMI).", "Includes South Korea, which VWO counts as developed."),
 "BND": ("Whole US bond market", "Bonds and cash", "US government, mortgage and investment-grade corporate bonds: about 11,000 issues.", "The core bond fund. Prices fall when interest rates rise."),
 "AGG": ("US aggregate bonds", "Bonds and cash", "The Bloomberg US Aggregate index: Treasuries, mortgage bonds, corporates.", "iShares' version of BND."),
 "BNDX": ("International bonds, hedged", "Bonds and cash", "Government and corporate bonds outside the US, with the currency risk hedged to dollars.", "Adds bond diversification without currency swings."),
 "BSV": ("Short-term bonds", "Bonds and cash", "US government and corporate bonds maturing in 1–5 years.", "Less sensitive to rate changes than BND."),
 "VCIT": ("Intermediate corporate bonds", "Bonds and cash", "Investment-grade US corporate bonds maturing in 5–10 years.", "Higher yield than Treasuries, with some credit risk."),
 "SGOV": ("0–3 month Treasury bills", "Bonds and cash", "US Treasury bills maturing within three months.", "Works like a cash account: tiny price swings, yield follows the Fed rate."),
 "TLT": ("20+ year Treasuries", "Bonds and cash", "US government bonds with more than 20 years to maturity.", "A big bet on interest rates: rises a lot when rates fall, and fell over 40% from 2020 to 2023 when they rose."),
 "GLD": ("Gold", "Commodities and crypto", "Physical gold bars held in vaults; each share tracks the gold price.", "A hedge against crises and inflation. Pays no income."),
 "IBIT": ("Bitcoin", "Commodities and crypto", "Bitcoin held in custody; the share tracks the bitcoin price.", "The largest spot-bitcoin ETF (launched 2024). Extremely volatile."),
 "JEPI": ("Stocks + option income", "Income and leveraged", "A defensive US stock portfolio plus option-linked notes that sell calls on the S&P 500 to generate monthly income.", "High monthly income, but it gives up much of the upside in strong markets."),
 "DIA": ("Dow Jones 30", "US stock market", "The 30 companies of the Dow Jones Industrial Average, weighted by share price (not size).", "The oldest famous index; narrow and price-weighted, so more a symbol than a portfolio."),
 "TQQQ": ("3x Nasdaq-100, daily", "Income and leveraged", "Uses swaps to deliver three times the Nasdaq-100's move each single day.", "A trading tool, not a holding: daily resetting erodes value in choppy markets and it can fall 80%+ in a bear market."),
}
GROUP_ORDER = ["US stock market", "Growth and tech", "Dividend and value", "Size: mid and small", "International",
               "Sectors", "Bonds and cash", "Commodities and crypto", "Income and leveraged"]


def info(t):
    i = yf().Ticker(t).info
    return t, {"name": i.get("longName"), "assets": i.get("totalAssets"), "fee": i.get("netExpenseRatio"),
               "category": i.get("category"), "issuer": i.get("fundFamily")}


def main():
    with ThreadPoolExecutor(8) as ex:
        live = dict(ex.map(info, E))
    order = sorted(E, key=lambda t: -(live[t]["assets"] or 0))
    today = dt.date.today().isoformat()
    entries = []
    for rank, t in enumerate(order, 1):
        title, group, holds, note = E[t]
        L = live[t]
        fee = (f"{L['fee']:.2f}%" if round(L["fee"], 2) == round(L["fee"], 4) else f"{L['fee']:.4f}".rstrip("0") + "%") if L["fee"] is not None else "n/a"
        aum = f"${L['assets'] / 1e9:,.0f} billion" if L["assets"] else "n/a"
        html = (f"<p><strong>{t}</strong> · {L['name'] or ''}</p>"
                f"<p><strong>What it holds:</strong> {holds}</p>"
                f"<p><strong>Good to know:</strong> {note}</p>"
                f"<table><tr><td>Yearly fee</td><td>{fee} (on $10,000: ${f"{(L['fee'] or 0) * 100:,.2f}".replace('.00', '')} a year)</td></tr>"
                f"<tr><td>Fund assets</td><td>{aum} · rank {rank} of 50</td></tr>"
                f"<tr><td>Issuer</td><td>{L['issuer'] or 'n/a'}</td></tr>"
                f"<tr><td>Category</td><td>{L['category'] or 'n/a'}</td></tr></table>"
                f"<p class='note'>Fees and assets: Yahoo Finance, {today}. Vanguard assets include all share classes of the fund. Not investment advice.</p>")
        entries.append({"id": "etf-" + t.lower(), "num": "", "title": f"{t} · {title}", "subtitle": L["name"] or title,
                        "pillar": group, "project": "etfs", "tags": ["ETF", t, group], "html": html, "source": "etf",
                        "rank": rank})
    entries.sort(key=lambda e: (GROUP_ORDER.index(e["pillar"]), e["rank"]))
    out = os.path.join(ROOT, "web", "data", "etfs.json")
    with open(out, "w", encoding="utf-8") as f:
        json.dump({"source": f"Yahoo Finance {today}", "groups": GROUP_ORDER, "entries": entries}, f, ensure_ascii=False)
    print(len(entries), "ETFs ->", out)


if __name__ == "__main__":
    main()
