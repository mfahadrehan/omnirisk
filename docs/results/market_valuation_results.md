# Market valuation: leave-one-out check

Listings: 358; scored: 274; no comparables: 84.
Fitted year effect beta = 0.0653 per year (raw 0.0653); mileage effect gamma = -0.0014 per 10,000 km (raw -0.0014); rows used 318, models 45; clamped: none.

Each listing is removed, the model is refitted without it, and its own asking price is estimated from the rest. Errors are against ASKING prices, not sale prices.

- Median absolute % error: 7.0%
- Mean absolute % error: 10.3%
- True price inside the returned range: 64.2%

| comparables | listings | median abs % error | inside range |
|---|---|---|---|
| 1-4 | 130 | 7.9% | 58.5% |
| 5-9 | 118 | 6.5% | 70.3% |
| 10-19 | 26 | 6.8% | 65.4% |

Limits: asking prices, one source, one scrape date, user-entered mileage, duplicates by the same seller are possible, shared year/mileage slopes across models.