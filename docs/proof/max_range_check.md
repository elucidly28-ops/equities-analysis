# Max range check

- URL: http://127.0.0.1:3000/?stock=AAPL
- Range line: ▲ Up +350137.09% over this Max range (first price to last price shown)
- First bar: 1980-12-12
- Last bar: 2026-12-29
- First bar x: -0.9592592592592837
- Last bar x: 944.4703703703703
- Plot width: 946
- Visible range from: 1980-12-12
- Visible range to: 2026-12-29
- Dark check: passed
- Sample pixel: (22, 27, 34)
- Last x-axis tick label: 2026
- Rendered price labels (DOM scan): []
- Rendered time labels (DOM scan): ['2026']
- Price scale visible range: [0, 358.5400085449219] (canvas-rendered; LW Charts draws price ticks on canvas, not DOM)
- Zoom-out: done

First bar above is the start of the full history.
Last bar x is within 5% of the right edge of the plot.
Wheel zoom-out was clamped; the chart stayed painted and did not stop early.
