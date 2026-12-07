# Target Price & Valuation Bridge

## Purpose

The workspace distinguishes **DCF intrinsic value** from a **valuation-derived target price**. A DCF result is not automatically a target price.

## Methods

- Multi-Stage DCF: uses the existing per-share intrinsic value as one optional component.
- Forward P/E: forward EPS multiplied by a peer-supported target P/E.
- Forward P/BV: forward book value per share multiplied by a peer-supported target P/BV.
- EV/EBITDA: converts target enterprise value to equity value by subtracting net debt (negative for net cash), divides by diluted shares, then converts model currency to quote currency using an explicit FX rate.

The target price is the weighted average of selected, valid per-share valuation estimates. Weights are normalized across available methods. Missing or invalid inputs are not imputed. The output records method, value, weight, source and horizon.

## Required interpretation

- DCF Intrinsic Value: output of the cash-flow model.
- Relative Valuation: output of selected peer multiples.
- Target Price: blended valuation estimate from the selected methods.
- Current Price: observed market quote entered or loaded for the analysis.
- Upside/Downside: (Target Price / Current Price - 1) × 100%.
- ML Expected Return: a future supervised-model output, if separately implemented and validated; it must never be silently mixed into the valuation blend.

## Limitations

This page does not claim to forecast the actual market price. Peer multiples and forward financial metrics must be sourced, period-aligned and checked against issuer filings. The horizon is a reporting convention, not a guarantee. Target Price is research support, not investment advice.
