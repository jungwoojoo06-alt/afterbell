# Afterbell

A stock rules tracker set in a 3D night landscape. The mountains are the last year of the Nasdaq.

## What you are looking at

- **The front ridge** follows the Nasdaq's daily closes. Apple stands behind it, then the fear index (VIX).
- **Lightning** strikes on every day the Nasdaq fell 3% or more.
- **The hiker and flag** stand on the year's highest close.
- **The northern lights** are red after an up day and blue after a down day.
- **The sailboat, the blossoms, the moon and the lanterns** count down to the next buy day.
- **Simple** opens the same tracker as a plain dashboard.

The money shown is an example. Anything you type stays in your own browser.

## How it was built

- Designed step by step in conversation with Claude, which wrote the code.
- The 3D scene uses [three.js](https://threejs.org). The page is one HTML file.
- `tools/terrain.py` grows the mountains: land is pushed up along the closes, then simulated rivers and rockfall carve it.
- `tools/checker.py` reads the daily closes and applies the trading rules.
- GitHub Actions rebuilds the page after each US close and puts it online.

This is a personal project, not financial advice.
